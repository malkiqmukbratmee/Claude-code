"""compact.py - compact scene language -> youtube-motion-intro shots.json (see README-motion.md for the grammar).

  compact.py <scenes.txt> <block dir> --words <timeline_words.json> [--project <dir>] [--history <tsv>] [--seed N]
             [--skip a-b,c-d] [--name bNN]
  compact.py --log <project dir> --history <tsv>        upsert this project's line in motion_history.tsv

scenes.txt times are ABSOLUTE seconds on the cut timeline; shots.json gets times relative to the first scene.
Writes <block dir>/shots.json (+ img/ with face-aware crops, sig.txt with the used variants/cameras/backdrops).
"""
import argparse, datetime, difflib, hashlib, json, math, os, random, re, shutil, subprocess, sys
from pathlib import Path

K = 1.15                                   # the skill's polish step (labels/titles/photos x1.15 at the end)
SKILL = Path.home() / '.claude/skills/youtube-motion-intro'
ACCENTS = {'blue': '#6271ff', 'teal': '#0f9d8a', 'violet': '#7b5cff', 'azure': '#1e88e5', 'magenta': '#c2255c',
           'green': '#2f9e44', 'indigo': '#3b5bdb', 'cobalt': '#2b6cb0'}
PAPERS = {'paper': '#f3f3f0', 'warm': '#f2efe8', 'cool': '#eef1f4', 'stone': '#ecebe7'}
INK_L, INK_D = '#16181c', '#c9ccd3'
BAD_TEXT = re.compile(r'[·•|]')
WARN = []


def warn(msg): WARN.append(msg)


class Fail(Exception): pass


# ----------------------------------------------------------------------------------------------- words / anchors
def norm(s): return re.sub(r'[^\w]+', '', s.lower().replace('ё', 'е'))


class Words:
    def __init__(self, path):
        self.w = [(norm(x['w']), x['s'], x['e'], x['w']) for x in json.load(open(path, encoding='utf-8'))] if path else []

    @staticmethod
    def lev(a, b, cap=3):
        if abs(len(a) - len(b)) >= cap: return cap
        prev = list(range(len(b) + 1))
        for i, ca in enumerate(a, 1):
            cur = [i] + [0] * len(b)
            for j, cb in enumerate(b, 1): cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb))
            if min(cur) >= cap: return cap
            prev = cur
        return min(prev[-1], cap)

    LAT = dict(zip('abvgdezijklmnoprstufhcywx', 'абвгдезийклмнопрстуфхцуйкс'))

    @classmethod
    def sim(cls, a, b):
        """tolerant of Whisper misspellings: same stem (first 4-5 letters) or edit distance <= 2; Latin vs Cyrillic"""
        if not a or not b: return 0
        if a.isascii() != b.isascii(): a, b = (''.join(cls.LAT.get(c, c) for c in x) if x.isascii() else x for x in (a, b))
        if a == b: return 1
        if min(len(a), len(b)) >= 4 and (a.startswith(b) or b.startswith(a)): return .92
        if len(a) >= 5 and len(b) >= 5 and a[:5] == b[:5]: return .88
        d = cls.lev(a, b)
        if d <= 1 and min(len(a), len(b)) >= 3: return .87
        if d <= 2 and min(len(a), len(b)) >= 5: return .84
        if len(a) >= 4 and len(b) >= 4 and a[:4] == b[:4]: return .8
        return difflib.SequenceMatcher(None, a, b).ratio()

    def sentence(self, text, lo, hi, pad=2.0):
        """true (start, end) of a script sentence in timeline_words.json, searched near lo..hi; None if not found"""
        toks = [norm(t) for t in text.split() if norm(t)]
        if len(toks) < 2: return None
        span = 0.45 * len(toks) + pad   # the slot lies somewhere inside the sentence
        cand = [i for i, (w, s, e, r) in enumerate(self.w) if lo - span <= s <= hi + span]
        def best(seq, end):
            for k in (3, 2, 1):   # Whisper may drop/merge a word: fall back to fewer edge words
                sub = seq[-k:] if end else seq[:k]
                if k == 1 and len(sub[0]) < 5: break
                top = None
                for i in cand:
                    j = i - k + 1 if end else i
                    if j < 0 or j + k > len(self.w): continue
                    sc = sum(self.sim(sub[q], self.w[j + q][0]) for q in range(k)) / k
                    if top is None or sc > top[0]: top = (sc, self.w[i][2] if end else self.w[i][1])
                if top and top[0] >= .72: return top[1]
            return None
        a, b = best(toks[:3], False), best(toks[-3:], True)
        return (a, b) if a is not None and b is not None and b > a else None

    def find(self, phrase, lo, hi):
        toks = [norm(t) for t in phrase.split() if norm(t)]
        if not toks: raise Fail(f'empty anchor')
        best, first = None, None
        for i, (w, s, e, raw) in enumerate(self.w):
            if s < lo - 0.3 or s > hi + 0.05 or i + len(toks) > len(self.w): continue
            sc = sum(self.sim(toks[j], self.w[i + j][0]) for j in range(len(toks))) / len(toks)
            if sc >= .8 and first is None: first = s
            if best is None or sc > best[0]: best = (sc, s)
        if first is not None: return first
        if best and best[0] >= .6: return best[1]
        near = ' '.join(f'{r}@{s:.1f}' for w, s, e, r in self.w if lo - 0.3 <= s <= hi)
        raise Fail(f'anchor "{phrase}" not spoken in {lo:.2f}-{hi:.2f}. Words there: {near[:300]}')


# ----------------------------------------------------------------------------------------------- tokens
TOK = re.compile(r'(?:[^\s"]*"[^"]*")+[^\s"]*|\S+')
IMG_EXT = re.compile(r'\.(jpe?g|png|webp)$', re.I)


def unq(s): return s[1:-1] if len(s) >= 2 and s[0] == '"' and s[-1] == '"' else s


def split_at(s, ch):
    """split on ch outside quotes"""
    out, cur, q = [], '', False
    for c in s:
        if c == '"': q = not q
        if c == ch and not q: out.append(cur); cur = ''
        else: cur += c
    out.append(cur); return out


def head_anchor(s):
    """'x@"a b"' -> ('x', 'a b');  '"T"@w' -> ('"T"', 'w')"""
    parts = split_at(s, '@')
    return parts[0], (unq('@'.join(parts[1:])) if len(parts) > 1 else None)


class Item:
    def __init__(self): self.key = self.img = self.cap = None; self.anc = {}; self.mods = {}; self.role = None; self.flags = set(); self.t = None

    def __repr__(self): return f'Item({self.key},{self.img},{self.cap},{self.anc},{self.mods})'


ORDER = {'key': 0, 'img': 1, 'cap': 2}


def parse_items(tokens):
    items, cur, last = [], None, -1
    for tok in tokens:
        role = None
        m = re.match(r'^([A-Z][A-Z0-9]?)=(.*)$', tok)
        if m: role, tok = m.group(1), m.group(2)
        segs = split_at(tok, '!')
        head, anc = head_anchor(segs[0])
        if head.startswith('"'): slot, val = 'cap', unq(head)
        elif IMG_EXT.search(head): slot, val = 'img', head
        else: slot, val = 'key', head
        if cur is None or role or getattr(cur, slot) is not None or ORDER[slot] <= last:
            cur = Item(); items.append(cur); last = -1
        if role: cur.role = role
        setattr(cur, slot, val); last = ORDER[slot]
        if anc: cur.anc[slot] = anc
        for sg in segs[1:]:
            mk, ma = head_anchor(sg)
            if mk in ('w', 'p', 's'): cur.flags.add(mk)
            else: cur.mods[mk] = ma
    return items


# ----------------------------------------------------------------------------------------------- images
_CASC = None


def faces(im):
    global _CASC
    try:
        import cv2, numpy as np
    except ImportError:
        return []
    if _CASC is None: _CASC = cv2.CascadeClassifier(cv2.data.haarcascades + 'haarcascade_frontalface_default.xml')
    g = np.array(im.convert('L')); s = 700 / max(g.shape)
    if s < 1: g = cv2.resize(g, (int(g.shape[1] * s), int(g.shape[0] * s)))
    else: s = 1
    mn = int(min(g.shape) * 0.06)
    f = _CASC.detectMultiScale(g, 1.1, 6, minSize=(mn, mn))
    return [(x / s, y / s, w / s, h / s) for x, y, w, h in f]


class Imgs:
    def __init__(self, block, project):
        self.block, self.project = Path(block), Path(project) if project else None
        (self.block / 'img').mkdir(parents=True, exist_ok=True)
        self.cache = {}

    def path(self, p):
        for base in [self.block, self.project, Path('.')]:
            if base is None: continue
            q = (base / p) if not os.path.isabs(p) else Path(p)
            if q.exists(): return q.resolve()
        # copies of projects: absolute paths that point into another project -> same relative path here
        m = re.search(r'[\\/](photos|cards|img|clips)[\\/](.*)$', p)
        if m and self.project and (self.project / m.group(1) / m.group(2)).exists(): return (self.project / m.group(1) / m.group(2)).resolve()
        raise Fail(f'file not found: {p}')

    def size(self, p):
        from PIL import Image
        q = self.path(p)
        if q not in self.cache: self.cache[q] = Image.open(q).size
        return self.cache[q]

    def ar(self, p):
        w, h = self.size(p); return w / h

    def crop(self, p, ar):
        """face-aware crop to aspect ar (w/h) -> block-relative path img/<hash>.jpg"""
        from PIL import Image, ImageOps
        q = self.path(p)
        name = 'img/c_' + hashlib.sha1(f'{q}|{ar:.3f}'.encode()).hexdigest()[:12] + '.jpg'
        out = self.block / name
        if out.exists(): return name
        im = ImageOps.exif_transpose(Image.open(q)).convert('RGB'); W, H = im.size
        fs = faces(im)
        if fs:
            big = max(fs, key=lambda f: f[2] * f[3]); keep = [f for f in fs if f[2] * f[3] > 0.45 * big[2] * big[3]]
            fx0, fy0 = min(f[0] for f in keep), min(f[1] for f in keep)
            fx1, fy1 = max(f[0] + f[2] for f in keep), max(f[1] + f[3] for f in keep)
            fx, fy = (fx0 + fx1) / 2, (fy0 + fy1) / 2
        else:
            fx, fy = W / 2, H * 0.36
        if W / H > ar:
            cw, ch = H * ar, H
            if fs and (fx1 - fx0) > cw * 0.9: fx = (big[0] + big[2] / 2)
            x0 = min(max(0, fx - cw / 2), W - cw); y0 = 0
        else:
            cw, ch = W, W / ar
            x0 = 0; y0 = min(max(0, fy - ch * 0.36), H - ch) if fs else (H - ch) * 0.18
        im = im.crop((round(x0), round(y0), round(x0 + cw), round(y0 + ch)))
        if max(im.size) > 1600: im.thumbnail((1600, 1600), Image.LANCZOS)
        im.save(out, quality=92)
        return name


# ----------------------------------------------------------------------------------------------- camera
def eio(x): return 4 * x ** 3 if x < .5 else 1 - (-2 * x + 2) ** 3 / 2


def cam_at(c, t):
    if t <= c[0][0]: return c[0][1:]
    for a, b in zip(c, c[1:]):
        if t <= b[0]:
            p = eio(max(0, min(1, (t - a[0]) / max(1e-6, b[0] - a[0]))))
            return [a[i] + (b[i] - a[i]) * p for i in (1, 2, 3)]
    return c[-1][1:]


def clean_cam(keys, t0, t1):
    out = []
    for k in keys:
        k = [round(max(t0, min(t1, k[0])), 3), round(k[1], 1), round(k[2], 1), round(k[3], 3)]
        if out and k[0] <= out[-1][0] + 0.02:
            if k[0] >= t1 - 0.02: continue
            k[0] = out[-1][0] + 0.03
        out.append(k)
    if out[-1][0] < t1 - 0.02: out.append([t1, out[-1][1], out[-1][2], out[-1][3]])
    return out


def cam_simple(name, t0, t1, cx=960, cy=540, z=1.0):
    d = {'still': [[t0, cx, cy, z], [t1, cx, cy, z * 1.01]],
         'push': [[t0, cx, cy, z], [t1, cx, cy, z * 1.06]],
         'pull': [[t0, cx, cy, z * 1.07], [t1, cx, cy, z]],
         'drift-l': [[t0, cx + 40, cy, z * 1.03], [t1, cx - 40, cy, z * 1.04]],
         'drift-r': [[t0, cx - 40, cy, z * 1.03], [t1, cx + 40, cy, z * 1.04]],
         'rise': [[t0, cx, cy + 32, z * 1.03], [t1, cx, cy - 32, z * 1.04]],
         'sink': [[t0, cx, cy - 32, z * 1.03], [t1, cx, cy + 32, z * 1.04]]}
    return d.get(name, d['push'])


def cam_follow(pts, t0, t1, z=1.0, fit=None, mode='follow'):
    """pts = [(t, x, y[, z])]: the camera eases to each point so it arrives just as the element appears.
    mode reveal: pull back to `fit`=(cx,cy,z) at the end if there is time. sweep: one long move first->last."""
    pts = sorted(pts)
    zz = lambda p: p[3] if len(p) > 3 else z
    if mode == 'sweep':
        return [[t0, pts[0][1], pts[0][2], zz(pts[0])], [t1, pts[-1][1], pts[-1][2], zz(pts[-1]) * 1.02]]
    keys = [[t0, pts[0][1], pts[0][2], zz(pts[0])]]; lt = t0; prev = keys[0][1:]
    for p in pts[1:]:
        if abs(p[1] - prev[0]) < 5 and abs(p[2] - prev[1]) < 5 and abs(zz(p) - prev[2]) < .01: continue
        dist = math.hypot(p[1] - prev[0], p[2] - prev[1])
        mv = max(0.5, min(0.9, 0.45 + dist / 2400))
        ms = max(lt, p[0] - mv + 0.12); me = max(ms + 0.4, p[0] + 0.12)
        if me > t1 - 0.05: me = t1 - 0.05
        if me - ms < 0.3: continue
        if ms > lt + 0.02: keys.append([ms] + list(prev))
        keys.append([me, p[1], p[2], zz(p)]); lt = me; prev = [p[1], p[2], zz(p)]
    if mode == 'reveal' and fit and t1 - lt >= 1.0:
        ms = lt + 0.15; me = min(t1, ms + 1.25); keys.append([ms] + list(prev)); keys.append([me, fit[0], fit[1], fit[2]])
        lt = me; prev = list(fit)
    keys.append([t1, prev[0], prev[1], prev[2] * 1.02])
    return keys


# ----------------------------------------------------------------------------------------------- scene builder
class Scene:
    def __init__(self, cx, line_no, t0, t1, kind, items, opts):
        self.cx, self.no, self.t0, self.t1, self.kind, self.items, self.o = cx, line_no, t0, t1, kind, items, opts
        self.els, self.cam, self.extra, self.focus, self.bbox = [], None, {}, [], None
        self.look = cx.look

    # --- time helpers
    def at(self, anc, default=None):
        if anc is None: return default
        a = str(anc)
        if a.startswith('+'): return self.t0 + float(a[1:])
        if a.startswith('='): return float(a[1:]) - self.cx.S
        return self.cx.words.find(a, self.t0 + self.cx.S, self.t1 + self.cx.S) - self.cx.S

    def timing(self):
        """item appear times: anchors first, the rest spread evenly over the scene"""
        n = len(self.items)
        for it in self.items:
            # a photo is pinned by its own anchor only: a caption word never delays the photo (no empty scene start)
            ts = [self.at(a) for s, a in it.anc.items() if not (it.img and s == 'cap')]
            it.t = min(ts) if ts else None
        span = max(0.4, (self.t1 - self.t0) * 0.72)
        step = min(1.3, span / max(1, n))
        for i, it in enumerate(self.items):
            if it.t is None:
                prev = max([x.t for x in self.items[:i] if x.t is not None] + [self.t0 + 0.04 - step])
                it.t = max(self.t0 + 0.04 + i * step, prev + 0.35) if i else self.t0 + 0.04
            it.t = max(self.t0 + 0.02, min(self.t1 - 0.25, it.t))
        first = next((it for it in self.items if it.img), None)   # the first photo is on screen from the scene start
        if first and 'img' not in first.anc and not any(it.t <= self.t0 + 0.3 for it in self.items): first.t = self.t0 + 0.02
        for it in self.items:
            it.tc = self.at(it.anc.get('cap'), it.t + (0.3 if it.img else 0.1))
            it.tc = max(it.t, min(self.t1 - 0.2, it.tc))
            it.m = {k: (self.at(a, None) if a else None) for k, a in it.mods.items()}

    # --- element helpers (sizes in FINAL px; the polish step multiplies by K at the end)
    def ink(self): return INK_L if self.theme == 'light' else INK_D

    def label(self, t, x, y, text, size=38, style=None, **k):
        text = str(text).upper() if k.pop('upper', True) else str(text)
        e = dict(k='label', t=round(t, 3), x=round(x), y=round(y), text=text, size=size / K, style=style or 'box', cps=k.pop('cps', 34))
        e.update(k); self.els.append(e); return e

    def title(self, t, x, y, text, size=80, **k):
        e = dict(k='title', t=round(t, 3), x=round(x), y=round(y), text=str(text).upper(), size=size / K, cps=k.pop('cps', 40)); e.update(k)
        self.els.append(e); return e

    def photo(self, it, x, y, w, h, t=None, **k):
        src = self.cx.imgs.crop(it.img, w / h)
        e = dict(k='photo', t=round(it.t if t is None else t, 3), x=round(x), y=round(y), w=w / K, h=h / K, src=src, rv=k.pop('rv', self.look['rv']))
        for m in ('gray', 'red'):
            if m in it.m: e[m] = it.m[m] if it.m[m] is not None else round(self.t1 - 0.6, 3)
        if 'out' in it.m and it.m['out'] is not None: e['out'] = it.m['out']
        e.update(k); self.els.append(e); return e

    def node(self, t, x, y, s=80, **k):
        e = dict(k='node', t=round(t, 3), x=round(x), y=round(y), s=s); e.update(k); self.els.append(e); return e

    def line(self, t, pts, arrow=False, **k):
        e = dict(k='arrow' if arrow else 'line', t=round(t, 3), pts=[[round(a), round(b)] for a, b in pts], dur=k.pop('dur', .45)); e.update(k)
        self.els.append(e); return e

    def mods_to(self, e, it, which=('acc', 'red')):
        for m in which:
            if m in it.m: e[m] = it.m[m] if it.m[m] is not None else round(self.t1 - 0.6, 3)
        if 'out' in it.m and it.m['out'] is not None: e['out'] = it.m['out']

    def cap(self, it, x, y, anchor=None, style=None, size=40):
        if not it.cap: return None
        k = {'anchor': anchor} if anchor else {}
        e = self.label(it.tc, x, y, it.cap, size=size, style=style or self.look['cap'], **k)
        self.mods_to(e, it); return e

    def keylabel(self, it, x, y, style='plain', size=36, t=None, anchor=None):
        if not it.key or it.key == '*': return None
        k = {'anchor': anchor} if anchor else {}
        e = self.label(it.t if t is None else t, x, y, it.key, size=size, style=style, **k); self.mods_to(e, it); return e

    def shape(self, it, pref='p'):
        if 'w' in it.flags: return 'l'
        if 'p' in it.flags: return 'p'
        if 's' in it.flags: return 's'
        if pref == 'auto': return 'l' if self.cx.imgs.ar(it.img) >= 1.3 else 'p'
        return pref

    def imgs(self): return [it for it in self.items if it.img]

    def need(self, n, what='items'):
        if len(self.items) < n: raise Fail(f'{self.kind} needs at least {n} {what}')


def dims(shape, size):
    return {('p', 'xl'): (520, 650), ('p', 'm'): (460, 575), ('p', 's'): (440, 550), ('p', 'xs'): (380, 475),
            ('l', 'xl'): (900, 600), ('l', 'm'): (780, 520), ('l', 's'): (620, 413), ('l', 'xs'): (540, 360),
            ('s', 'xl'): (600, 600), ('s', 'm'): (520, 520), ('s', 's'): (440, 440), ('s', 'xs'): (380, 380),
            # photo-led scenes (photo/split/row/lens): the photo carries the frame, 55-70 % of the height
            ('p', 'hero'): (560, 700), ('p', 'pair'): (480, 600), ('p', 'trio'): (420, 525),
            ('l', 'hero'): (1040, 693), ('l', 'pair'): (800, 533), ('l', 'trio'): (640, 427),
            ('s', 'hero'): (660, 660), ('s', 'pair'): (540, 540), ('s', 'trio'): (440, 440)}[(shape, size)]


def _cam_at(cam, t):
    if t <= cam[0][0]: return cam[0][1:]
    for a, b in zip(cam, cam[1:]):
        if t <= b[0]:
            p = min(1.0, max(0.0, (t - a[0]) / ((b[0] - a[0]) or 1e-6))); p = 4 * p ** 3 if p < .5 else 1 - (-2 * p + 2) ** 3 / 2
            return [a[i] + (b[i] - a[i]) * p for i in (1, 2, 3)]
    return cam[-1][1:]


def gather_focus(sc):
    """photo-led scenes: the camera keeps the photos shown so far centred (first photo alone is centred, then the
    view eases to the centre of the group as each new photo appears) - balanced at every moment, never cuts."""
    ph = sorted((e for e in sc.els if e['k'] == 'photo'), key=lambda e: e['t']); pts = []
    for e in ph:
        vis = [o for o in ph if o['t'] <= e['t'] + 0.01]
        l = min(o['x'] - o['w'] * K / 2 for o in vis); r = max(o['x'] + o['w'] * K / 2 for o in vis)
        tp = min(o['y'] - o['h'] * K / 2 for o in vis); bt = max(o['y'] + o['h'] * K / 2 for o in vis)
        cy = (tp + bt) / 2 if sc.kind == 'split' else 540
        c = (round(e['t'], 3), (l + r) / 2, cy, 1.0)
        if pts and abs(c[1] - pts[-1][1]) < 30 and abs(c[2] - pts[-1][2]) < 30: continue
        if pts and c[0] - pts[-1][0] < 0.5: pts[-1] = c; continue
        pts.append(c)
    return pts


def content_box(els):
    """approximate extent (final px) of what a scene shows; None if it holds a full-frame element"""
    xs, ys = [], []
    def add(x0, y0, x1, y1): xs.extend((x0, x1)); ys.extend((y0, y1))
    for e in els:
        k = e['k']
        if k in ('map', 'article', 'quote', 'clip') or e.get('hud'): return None
        if k == 'photo': W, H = e['w'] * K, e['h'] * K; add(e['x'] - W / 2, e['y'] - H / 2, e['x'] + W / 2, e['y'] + H / 2)
        elif k in ('label', 'title'):
            sz = e['size'] * K; W = len(e['text']) * sz * (0.6 if k == 'label' else 0.62) + 24; H = sz * 1.5
            x0 = e['x'] - (0 if e.get('anchor') == 'l' else W if e.get('anchor') == 'r' else W / 2); add(x0, e['y'] - H / 2, x0 + W, e['y'] + H / 2)
        elif k == 'node': r = e.get('s', 70) / 2; add(e['x'] - r, e['y'] - r, e['x'] + r, e['y'] + r)
        elif k == 'rect': add(e['x'] - e['w'] / 2, e['y'] - e['h'] / 2, e['x'] + e['w'] / 2, e['y'] + e['h'] / 2)
        elif k in ('line', 'arrow'):
            for px, py in e['pts']: add(px, py, px, py)
        elif k == 'people':
            c = max(1, min(e['n'], e.get('cols', e['n']))); rows = math.ceil(e['n'] / c); g = e.get('gap', e['s'] * 1.6)
            add(e['x'], e['y'], e['x'] + (c - 1) * g + e['s'], e['y'] + (rows - 1) * e.get('gapy', e['s'] * 1.3) + e['s'] * 1.2)
        elif k == 'lens':
            for _, px, py in e['path']: add(px - e['r'], py - e['r'], px + e['r'], py + e['r'])
    if not xs: return None
    return min(xs), min(ys), max(xs), max(ys)


def fit_sparse(sc, kind):
    """small diagrams are framed bigger (camera fits the content, max x1.6); still mostly empty -> refused"""
    b = content_box(sc.els)
    if not b or kind in ('hold', 'clip'): return
    bw, bh = max(60, b[2] - b[0]), max(40, b[3] - b[1]); z = min(1.6, 1700 / bw, 930 / bh)
    old = sc.bbox[2] if sc.bbox else 1.0
    if z > old * 1.05 and (bw * old / 1920) * (bh * old / 1080) < 0.3: sc.bbox = ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2, z)
    zz = sc.bbox[2] if sc.bbox else 1.0; fw, fh = bw * zz / 1920, bh * zz / 1080
    if not (fw * fh >= 0.16 or (fw >= 0.55 and fh >= 0.18)):
        raise Fail(f'{kind} would render mostly empty ({fw * 100:.0f}% x {fh * 100:.0f}% of the frame): add a photo or more items, or use another kind')


def fade_cut(els, cam, t1):
    """a photo that has been fully in view fades out (with its caption / connector) just before a camera move would cut it
    at the frame edge: no slivers of photos during pans and scrolls."""
    if len(cam) < 2 or all(abs(c[1] - cam[0][1]) < 60 and abs(c[2] - cam[0][2]) < 60 for c in cam): return
    for e in [e for e in els if e['k'] == 'photo']:
        x, y, W, H = e['x'], e['y'], e['w'] * K / 2, e['h'] * K / 2; seen = False; t = e['t'] + 0.05; cut = None
        while t < t1 - 0.05:
            cx_, cy_, z = _cam_at(cam, t); hw, hh = 960 / z, 540 / z
            inside = x - W >= cx_ - hw and x + W <= cx_ + hw and y - H >= cy_ - hh and y + H <= cy_ + hh
            outside = x + W <= cx_ - hw or x - W >= cx_ + hw or y + H <= cy_ - hh or y - H >= cy_ + hh
            if inside: seen = True
            elif seen and not outside: cut = t; break
            t += 1 / 30
        if cut is None or e.get('out', 1e9) <= cut: continue
        out = round(max(e['t'] + 0.6, cut - 0.3), 3); e['out'] = min(e.get('out', 1e9), out)
        for o in els:
            if o is e or o['k'] == 'photo': continue
            if o['k'] in ('line', 'arrow'): near = all(abs(px - x) < 12 for px, py in o['pts'])
            elif 'x' in o: near = (abs(o['x'] - x) < 12) or (abs(o['x'] - x) <= W + 60 and abs(o['y'] - y) <= H + 100 and o['k'] == 'label')
            else: near = False
            if near and o['t'] < out: o['out'] = min(o.get('out', 1e9), out)


# ----------------------------------------------------------------------------------------------- kinds
# each kind: fn(sc) fills sc.els and sc.focus (camera points) / sc.bbox, returns nothing.  NV = number of variants.
def k_photo(sc):
    sc.need(1); it = sc.items[0]; v = sc.v
    if v in (2, 3, 5) and not it.cap: v = sc.v = {2: 1, 3: 4, 5: 6}[v]        # off-centre layouts need a caption
    sh = sc.shape(it, 'l' if v == 4 else ('auto' if v in (1, 6) else 'p'))
    w, h = dims(sh, 'hero'); yc = 500 if it.cap else 540      # the group (photo + caption) is centred
    if v in (1, 4):
        x, y = 960, yc
        sc.photo(it, x, y, w, h); sc.cap(it, x, y + h / 2 + 48)
    elif v in (2, 3):
        s = 1 if v == 2 else -1; x, y = 960 - s * 330, 540
        sc.photo(it, x, y, w, h)
        ex = x + s * (w / 2 + 14)
        sc.line(it.tc - 0.25, [[ex, y], [ex + s * 150, y]], color=sc.look['acc'], wd=4, dur=.3)
        sc.cap(it, ex + s * 170, y, anchor='l' if s == 1 else 'r')
    elif v == 5:
        x, y = 960, 540; sc.photo(it, x, y, w, h)
        sc.cap(it, x - w / 2 + 18, y + h / 2 - 4, anchor='l', style='tag')
    elif v == 6:
        x, y = 960, yc - 10
        sc.els.append(dict(k='rect', t=round(it.t, 3), x=x, y=y, w=w + 64, h=h + 64, dashed=True, color=sc.look['acc']))
        sc.photo(it, x, y, w, h, t=it.t + 0.2); sc.cap(it, x, y + h / 2 + 32 + 48)
    elif v == 7:     # solid accent block offset behind the frame
        x, y = 945, yc - 14
        sc.els.append(dict(k='rect', t=round(it.t, 3), x=x + 26, y=y + 26, w=w, h=h, color=sc.look['acc'], fill=sc.look['acc']))
        sc.photo(it, x, y, w, h, t=it.t + 0.12); sc.cap(it, x, y + h / 2 + 26 + 50)
    else:            # viewfinder corner brackets drawn around the frame
        x, y = 960, yc - 10; m, L = 30, 70; col = sc.look['acc']
        sc.photo(it, x, y, w, h)
        for sx in (-1, 1):
            for sy in (-1, 1):
                cx_, cy_ = x + sx * (w / 2 + m), y + sy * (h / 2 + m)
                sc.line(it.t + 0.3, [[cx_ - sx * L, cy_], [cx_, cy_], [cx_, cy_ - sy * L]], wd=4, color=col, dur=.35)
        sc.cap(it, x, y + h / 2 + m + 50)
    yy = 960
    for ex in sc.items[1:]:   # extra small labels (a year, a place)
        txt = ex.cap or ex.key
        if txt:
            if v in (2, 3): sc.label(ex.t, 960 + (330 if v == 2 else -330), 640, txt, size=32, style='plain')
            else: sc.label(ex.t, 960, yy if sh == 'p' else 120, txt, size=32, style='plain'); yy -= 56
    if sc.bg is None: sc.bg_default = 'blur'


def k_split(sc):
    sc.need(2); a, b = sc.items[0], sc.items[1]; v = sc.v; acc = sc.look['acc']
    if v == 1:
        w, h = dims('p', 'pair'); xa, xb, y = 620, 1300, (500 if a.cap or b.cap else 540)
        sc.photo(a, xa, y, w, h); sc.cap(a, xa, y + h / 2 + 48)
        sc.line(max(a.t + 0.3, b.t - 0.45), [[xa + w / 2 + 14, y], [xb - w / 2 - 14, y]], wd=4, color=acc, dur=.4)
        sc.photo(b, xb, y, w, h); sc.cap(b, xb, y + h / 2 + 48)
    elif v == 2:
        w, h = dims('p', 'pair'); pa, pb = (660, 400), (1260, 620); ly = pa[1] - 160
        sc.photo(a, *pa, w, h); sc.cap(a, pa[0], pa[1] + h / 2 + 46)
        sc.line(max(a.t + 0.3, b.t - 0.45), [[pa[0] + w / 2 + 12, ly], [pb[0], ly], [pb[0], pb[1] - h / 2 - 12]], dash='10 8', wd=3, dur=.5)
        sc.photo(b, *pb, w, h); sc.cap(b, pb[0], pb[1] + h / 2 + 46)
    elif v == 3:      # small -> big (emphasis on the second), neutral line, no state change
        wa, ha = dims('p', 'trio'); wb, hb = dims('p', 'hero'); y = 500 if a.cap or b.cap else 540
        sc.photo(a, 600, y + 30, wa, ha); sc.cap(a, 600, y + 30 + ha / 2 + 50)
        sc.line(max(a.t + 0.3, b.t - 0.5), [[600 + wa / 2 + 16, y + 30], [1300 - wb / 2 - 16, y + 30]], wd=3, dur=.45, color=acc)
        sc.photo(b, 1300, y, wb, hb); sc.cap(b, 1300, y + hb / 2 + 50)
    elif v == 4:
        w, h = dims('p', 'pair'); pa, pb = (820, 480), (1100, 600)
        sc.photo(a, *pa, w, h); sc.cap(a, pa[0] - w / 2 - 24, pa[1] - h / 2 + 40, anchor='r')
        sc.photo(b, *pb, w, h); sc.cap(b, pb[0] + w / 2 + 24, pb[1] + h / 2 - 40, anchor='l')
    elif v == 5:
        w, h = dims('p', 'pair'); xa, xb = 715, 1205; ya, yb = 490, 560     # edge to edge, stepped, captions outside
        sc.photo(a, xa, ya, w, h); sc.cap(a, xa, ya - h / 2 - 40)
        sc.photo(b, xb, yb, w, h); sc.cap(b, xb, yb + h / 2 + 50)
    else:
        w, h = dims('l', 'trio'); pa, pb = (760, 300), (1160, 780)
        sc.photo(a, *pa, w, h); sc.cap(a, pa[0] + w / 2 + 28, pa[1], anchor='l')
        sc.line(max(a.t + 0.3, b.t - 0.45), [[pa[0], pa[1] + h / 2 + 12], [pa[0], pb[1]], [pb[0] - w / 2 - 14, pb[1]]], wd=3, dash='10 8', dur=.5)
        sc.photo(b, *pb, w, h); sc.cap(b, pb[0] - w / 2 - 28, pb[1], anchor='r')
    for it in sc.items[2:]: warn(f'line {sc.no}: split uses 2 items, extra ignored')


def k_row(sc):
    sc.need(2); its = sc.items; v = sc.v; n = len(its)
    if n <= 3:   # everything in view (no pan, no slivers): photo-led sizes, the group centred on the frame
        w, h = dims('p', 'trio'); g = 540; X = [960 + (i - (n - 1) / 2) * g for i in range(n)]
        caps = any(it.cap for it in its); yc = 500 if caps else 540
        if v == 1:
            for i, it in enumerate(its): sc.photo(it, X[i], yc, w, h); sc.cap(it, X[i], yc + h / 2 + 50)
        elif v == 2:     # zigzag joined by lines
            prev = None
            for i, it in enumerate(its):
                y = 420 if i % 2 == 0 else 660
                if prev: sc.line(it.t - 0.3, [prev, [X[i], y]], wd=3, dur=.35)
                sc.photo(it, X[i], y, w, h); prev = [X[i], y]
                sc.cap(it, X[i], y - h / 2 - 40 if i % 2 == 0 else y + h / 2 + 46)
            sc.els.sort(key=lambda e: 0 if e['k'] == 'line' else 1)
        elif v == 3 and n == 3:   # big centre, the other two smaller at the sides
            wb, hb = dims('p', 'pair'); P = [(400, yc + 40), (960, yc), (1520, yc + 40)]
            for i, it in enumerate(its):
                ww, hh = (wb, hb) if i == 1 else (w, h); sc.photo(it, *P[i], ww, hh); sc.cap(it, P[i][0], P[i][1] + hh / 2 + 50)
        elif v == 3:     # two, the second bigger and lower
            wb, hb = dims('p', 'pair'); P = [(700, yc - 30, w, h), (1240, yc + 20, wb, hb)]
            for i, it in enumerate(its): sc.photo(it, *P[i]); sc.cap(it, P[i][0], P[i][1] + P[i][3] / 2 + 50)
        elif v == 4:     # rising stairs
            r = 120
            for i, it in enumerate(its):
                y = yc + (n - 1) * r / 2 - i * r; sc.photo(it, X[i], y, w, h); sc.cap(it, X[i], y + h / 2 + 50)
        elif v == 5:     # overlapping prints, later ones on top
            st = 400; XX = [960 + (i - (n - 1) / 2) * st for i in range(n)]
            for i, it in enumerate(its):
                y = yc + (-30 if i % 2 == 0 else 30); sc.photo(it, XX[i], y, w, h)
                sc.cap(it, XX[i], y + h / 2 + 50 if i % 2 else y - h / 2 - 40)
        else:            # strip on an axis
            ay = 860; y = 430
            sc.line(sc.t0 + 0.02, [[X[0] - 320, ay], [X[-1] + 320, ay]], wd=4, dur=.9)
            for i, it in enumerate(its):
                sc.node(it.t, X[i], ay, s=40); sc.line(it.t, [[X[i], ay - 24], [X[i], y + h / 2 + 10]], wd=2, dash='6 6', dur=.3)
                sc.photo(it, X[i], y, w, h, t=it.t if i == 0 else it.t + 0.1); sc.cap(it, X[i], ay + 62)
        sc.bbox = (960, 540, 1.0); sc.mode_default = 'still'; return
    # 4+ photos: the camera travels; photos that would be cut by the frame edge fade out first (fade_cut)
    w, h = dims('p', 's'); pts = []
    if v == 1:
        g = 620
        for i, it in enumerate(its):
            x, y = 700 + i * g, 500; sc.photo(it, x, y, w, h); sc.cap(it, x, y + h / 2 + 50); pts.append((it.t, x, 540))
        sc.fit_row(700, 700 + (n - 1) * g, 540, h + 180)
    elif v == 2:
        w, h = dims('p', 'xs'); prev = None; g = 500
        for i, it in enumerate(its):
            x, y = 640 + i * g, (360 if i % 2 == 0 else 700)
            if prev: sc.line(it.t - 0.3, [prev, [x, y]], wd=3, dur=.35)
            sc.photo(it, x, y, w, h); prev = [x, y]
            sc.cap(it, x, y - h / 2 - 40 if i % 2 == 0 else y + h / 2 + 46); pts.append((it.t, x, 530))
        sc.els.sort(key=lambda e: 0 if e['k'] == 'line' else 1)
        sc.fit_row(640, 640 + (n - 1) * g, 530, 340 + h + 140)
    elif v == 3:
        g = 640
        for i, it in enumerate(its):
            s = 1 if i % 2 == 0 else -1; x, y = 960 - s * 150, 540 + i * g
            sc.photo(it, x, y, w, h)
            sc.cap(it, x + s * (w / 2 + 28), y, anchor='l' if s == 1 else 'r'); pts.append((it.t, 960, y))
        sc.mode_default = 'follow'
    elif v == 4:
        w, h = dims('p', 'xs'); g, r = 560, 140
        for i, it in enumerate(its):
            x, y = 620 + i * g, 650 - i * r; sc.photo(it, x, y, w, h); sc.cap(it, x, y + h / 2 + 46); pts.append((it.t, x, y - 20))
        sc.mode_default = 'follow'
    elif v == 5:     # board: the whole grid in view, photos fill it one by one
        w, h = dims('p', 'xs'); cols = {4: 2, 5: 3, 6: 3}.get(n, 4); rows = math.ceil(n / cols); cw, ch = 480, 590
        ox, oy = 960 - (cols - 1) * cw / 2, 520 - (rows - 1) * ch / 2
        for i, it in enumerate(its):
            x, y = ox + (i % cols) * cw, oy + (i // cols) * ch
            sc.photo(it, x, y, w, h); sc.cap(it, x, y + h / 2 + 44)
        sc.bbox = (960, 540, min(1.0, 1800 / (cols * cw + 100), 1040 / (rows * ch + 40))); sc.mode_default = 'still'
    else:
        ay, x0, g = 820, 700, 620
        sc.line(sc.t0 + 0.02, [[x0 - 440, ay], [x0 + (n - 1) * g + 440, ay]], wd=4, dur=.9)
        for i, it in enumerate(its):
            x = x0 + i * g
            sc.node(it.t, x, ay, s=40); sc.line(it.t, [[x, ay - 24], [x, 420 + h / 2 + 10]], wd=2, dash='6 6', dur=.3)
            sc.photo(it, x, 420, w, h, t=it.t if i == 0 else it.t + 0.1); sc.cap(it, x, ay + 62); pts.append((it.t, x, 560))
        sc.fit_row(x0, x0 + (n - 1) * g, 560, 820)
    sc.focus = pts


def k_chain(sc):
    sc.need(2); its = sc.items; v = sc.v; n = len(its); acc = sc.look['acc']
    big = any(it.img for it in its); w, h = dims('p', 'xs')
    half = (lambda it: (w / 2, h / 2) if it.img else (40, 40))

    def put(it, x, y, cap_side='below'):
        if it.img: sc.photo(it, x, y, w, h)
        else:
            e = sc.node(it.t, x, y, s=80); sc.mods_to(e, it)
        hw, hh = half(it)
        txt_it = it
        if it.cap is None and it.key and it.key != '*': it.cap, it.tc = it.key, it.t + 0.1
        if cap_side == 'below': sc.cap(txt_it, x, y + hh + 46)
        elif cap_side == 'right': sc.cap(txt_it, x + hw + 26, y, anchor='l')
        elif cap_side == 'left': sc.cap(txt_it, x - hw - 26, y, anchor='r')
        else: sc.cap(txt_it, x, y - hh - 40)

    def link(a, pa, b, pb, arrow=True, **k):
        (ax, ay), (bx, by) = pa, pb; d = math.hypot(bx - ax, by - ay) or 1; ux, uy = (bx - ax) / d, (by - ay) / d
        ra = max(half(a)) if a.img else 50; rb = max(half(b)) if b.img else 50
        ra = min(ra, abs(half(a)[0] / ux) if ux else 1e9, abs(half(a)[1] / uy) if uy else 1e9) + 16
        rb = min(rb, abs(half(b)[0] / ux) if ux else 1e9, abs(half(b)[1] / uy) if uy else 1e9) + 22
        sc.line(max(a.t + 0.2, b.t - 0.4), [[ax + ux * ra, ay + uy * ra], [bx - ux * rb, by - uy * rb]], arrow=arrow, wd=3, dur=.38, **k)

    P = []
    if v == 1:
        gap = 600 if big else 400; x0 = 960 - (n - 1) * gap / 2 if (n - 1) * gap <= 1300 else 700
        P = [(x0 + i * gap, 520) for i in range(n)]
        for i, it in enumerate(its): put(it, *P[i])
        sc.fit_row(P[0][0], P[-1][0], 540, (h if big else 80) + 200)
        if (n - 1) * gap <= 1300: sc.mode_default = 'still'
    elif v == 2:
        gap = 520 if big else 250; P = [(860, 330 + i * gap) for i in range(n)]
        for i, it in enumerate(its): put(it, *P[i], cap_side='right')
        sc.bbox = (960, (P[0][1] + P[-1][1]) / 2, min(1.0, 950 / ((n - 1) * gap + (h if big else 100) + 80)))
    elif v == 3:
        if big:   # centre photo, the others in two side columns
            L = [i for i in range(n - 1) if i % 2 == 0]; Rr = [i for i in range(n - 1) if i % 2 == 1]; P = [(960, 540)] + [None] * (n - 1)
            for col, x in ((L, 320), (Rr, 1600)):
                for k, i in enumerate(col): P[i + 1] = (x, 540 - (len(col) - 1) * 520 / 2 + k * 520)
            rows = max(len(L), len(Rr)); sc.bbox = (960, 540, min(1.0, 1000 / ((rows - 1) * 520 + h + 120), 1800 / (1280 + w + 120)))
            for i in range(1, n): link(its[0], P[0], its[i], P[i], arrow=False)
        else:
            P = [(960, 540)] + [(960 + 600 * math.cos(-math.pi / 2 + 2 * math.pi * i / (n - 1)), 540 + 330 * math.sin(-math.pi / 2 + 2 * math.pi * i / (n - 1))) for i in range(n - 1)]
            for i in range(1, n): link(its[0], P[0], its[i], P[i], arrow=False)
            sc.bbox = (960, 540, 1.0)
        for i, it in enumerate(its): put(it, *P[i])
        sc.els.sort(key=lambda e: 0 if e['k'] == 'line' else 1)
    elif v == 4:
        top = (960, 300 if not big else 275); kids = n - 1; gap = min(600 if big else 560, 1500 / max(1, kids - 1)) if kids > 1 else 0
        P = [top] + [(960 - (kids - 1) * gap / 2 + i * gap, 760 if big else 680) for i in range(kids)]
        put(its[0], *top, cap_side='right' if big else 'above')
        mid = (P[0][1] + P[1][1]) / 2 - (40 if big else 0)
        for i, it in enumerate(its[1:], 1):
            sc.line(max(its[0].t + 0.2, it.t - 0.45), [[top[0], top[1] + half(its[0])[1] + 10], [top[0], mid], [P[i][0], mid], [P[i][0], P[i][1] - half(it)[1] - 14]], wd=3, dur=.45)
            put(it, *P[i])
        sc.bbox = (960, 540, min(0.88 if big else 1.0, 1750 / ((kids - 1) * gap + w + 120)) if kids > 1 else (0.88 if big else 1.0))
    elif v == 5:
        rx, ry = (560, 320) if not big else (680, 340)
        P = [(960 + rx * math.cos(-math.pi / 2 + 2 * math.pi * i / n), 540 + ry * math.sin(-math.pi / 2 + 2 * math.pi * i / n)) for i in range(n)]
        for i, it in enumerate(its):
            put(it, *P[i], cap_side='right' if P[i][0] > 1000 else ('left' if P[i][0] < 920 else 'below'))
            if i: link(its[i - 1], P[i - 1], it, P[i])
        link(its[-1], P[-1], its[0], P[0]) if n > 2 else None
        if n > 2: sc.els[-1]['t'] = round(max(its[-1].t + 0.4, sc.t1 - 0.9), 3)
        sc.bbox = (960, 540, 0.7 if big else 1.0)
    else:
        last = its[-1]; srcs = its[:-1]; m = len(srcs); gap = 500 if big else 210
        P = [(560, 540 - (m - 1) * gap / 2 + i * gap) for i in range(m)] + [(1340, 540)]
        for i, it in enumerate(srcs): put(it, *P[i], cap_side='left')
        put(last, *P[-1], cap_side='right')
        for i, it in enumerate(srcs):
            sc.line(max(it.t + 0.2, last.t - 0.5 + 0.08 * i), [[P[i][0] + half(it)[0] + 16, P[i][1]], [P[-1][0] - half(last)[0] - 22, P[-1][1]]], arrow=True, wd=3, dur=.4)
        sc.bbox = (960, 540, min(1.0, 1000 / ((m - 1) * gap + (h if big else 100) + 120)))
    if v in (1, 2): [link(its[i - 1], P[i - 1], its[i], P[i]) for i in range(1, n)]
    sc.focus = [(it.t, P[i][0] if v in (1,) else 960, P[i][1] if v == 2 else 540) for i, it in enumerate(its)]


def k_timeline(sc):
    sc.need(2); its = sc.items; v = sc.v; n = len(its); w, h = dims('p', 'xs')
    pts = []
    if v == 4 and n > 4: v = sc.v = 1
    if v in (1, 4):
        gap = 700 if v == 1 else min(560, 1600 / max(1, n - 1)); x0 = 600 if v == 1 else 960 - (n - 1) * gap / 2; ay = 770
        sc.line(sc.t0 + 0.02, [[x0 - 450, ay], [x0 + (n - 1) * gap + 450, ay]], wd=4, dur=1.0)
        for i, it in enumerate(its):
            x = x0 + i * gap; sc.node(it.t, x, ay, s=44); sc.keylabel(it, x, ay + 62)
            if it.img: sc.photo(it, x, 410, w, h, t=it.t + 0.08); sc.cap(it, x, 410 + h / 2 + 46)
            elif it.cap: sc.cap(it, x, ay - 70)
            pts.append((it.t, x, 560))
        if v == 1: sc.fit_row(x0, x0 + (n - 1) * gap, 560, 760)
        else: sc.bbox = (960, 560, 1.0); sc.mode_default = 'still'
    elif v == 2:
        ax = 960; gap = 530 if any(it.img for it in its) else 260; y0 = 420
        sc.line(sc.t0 + 0.02, [[ax, y0 - 300], [ax, y0 + (n - 1) * gap + 300]], wd=4, dur=1.0)
        for i, it in enumerate(its):
            y = y0 + i * gap; s = 1 if i % 2 == 0 else -1
            sc.node(it.t, ax, y, s=44); sc.keylabel(it, ax - s * 60, y, anchor='r' if s == 1 else 'l')
            if it.img:
                px = ax + s * (70 + w / 2); sc.photo(it, px, y, w, h, t=it.t + 0.08); sc.cap(it, px + s * (w / 2 + 26), y, anchor='l' if s == 1 else 'r')
            elif it.cap: sc.cap(it, ax + s * 60, y, anchor='l' if s == 1 else 'r')
            pts.append((it.t, ax, y))
        sc.bbox = (960, y0 + (n - 1) * gap / 2, min(1.0, 1000 / ((n - 1) * gap + 500)))
    elif v == 3:
        gap, rise = 620, 120; x0, y0 = 560, 820
        for i, it in enumerate(its):
            x, y = x0 + i * gap, y0 - i * rise
            if i == 0: sc.line(sc.t0 + 0.02, [[x - 300, y], [x, y]], wd=4, dur=.4)
            else: sc.line(it.t - 0.45, [[x - gap, y + rise], [x - gap / 2, y + rise], [x - gap / 2, y], [x, y]], wd=4, dur=.45)
            sc.node(it.t, x, y, s=44); sc.keylabel(it, x, y + 62)
            if it.img: sc.photo(it, x, y - 70 - h / 2, w, h, t=it.t + 0.08); sc.cap(it, x + w / 2 + 24, y - 70 - h / 2, anchor='l')
            elif it.cap: sc.cap(it, x, y - 70)
            pts.append((it.t, x, y - 200))
        sc.bbox = (x0 + (n - 1) * gap / 2, y0 - (n - 1) * rise / 2 - 200, min(1.0, 1700 / ((n - 1) * gap + 700), 980 / ((n - 1) * rise + h + 260)))
    else:
        gap = 640; x0 = 640; ty = 260
        sc.line(sc.t0 + 0.02, [[x0 - 420, ty], [x0 + (n - 1) * gap + 420, ty]], wd=3, dur=1.0)
        for i, it in enumerate(its):
            x = x0 + i * gap; sc.keylabel(it, x, ty - 50, style='box', size=34)
            sc.line(it.t, [[x, ty], [x, 430]], wd=2, dash='6 6', dur=.3); sc.node(it.t, x, ty, s=30)
            if it.img: sc.photo(it, x, 430 + h / 2, w, h, t=it.t + 0.12); sc.cap(it, x, 430 + h + 46)
            elif it.cap: sc.cap(it, x, 480)
            pts.append((it.t, x, 540))
        sc.fit_row(x0, x0 + (n - 1) * gap, 560, 860)
    sc.focus = pts


def k_people(sc):
    o, v = sc.o, sc.v; n = int(o.get('n', 20)); col = sc.look['acc']
    base = '#41454d' if sc.theme == 'light' else '#c9ccd3'
    hi, hide = [], None
    for spec in sc.opt_list('hi'):
        sel, _, c = spec.partition(':'); sel, anc = head_anchor(sel)
        t = sc.at(anc, sc.t0 + (sc.t1 - sc.t0) * .6)
        js = ['all'] if sel == 'all' else sum([list(range(int(a), int(b) + 1)) if '-' in s else [int(s)] for s in sel.split(',') for a, _, b in [s.partition('-')]], [])
        hi += [dict(j=j, t=round(t, 3), c={'red': 'red', 'acc': col, '': col}.get(c, c)) for j in js]
    t0 = sc.items[0].t if sc.items else sc.t0 + 0.05
    if v == 1:
        cols = int(o.get('cols', min(12, max(4, round(math.sqrt(n * 2.2)))))); s, gx, gy = 58, 96, 132
        rows = math.ceil(n / cols); x0 = 960 - ((cols - 1) * gx + s) / 2; y0 = 520 - ((rows - 1) * gy + s * 1.2) / 2
        sc.els.append(dict(k='people', t=t0, x=x0, y=y0, n=n, cols=cols, s=s, gap=gx, gapy=gy, stagger=min(.05, 1.2 / n), color=base, hi=hi))
        capy = y0 + (rows - 1) * gy + s * 1.2 + 70
    elif v == 2:
        n = min(n, 14); s, gx = 76, 118; x0 = 960 - ((n - 1) * gx + s) / 2; y0 = 470
        sc.els.append(dict(k='people', t=t0, x=x0, y=y0, n=n, cols=n, s=s, gap=gx, stagger=.06, color=base, hi=hi)); capy = 640
    elif v == 3:
        ctr = sc.imgs()[0] if sc.imgs() else None
        if ctr: sc.photo(ctr, 960, 540, *dims('p', 'trio'))
        else: sc.node(t0, 960, 540, s=130)
        for i in range(n):
            a = -math.pi / 2 + 2 * math.pi * i / n; px, py = 960 + 600 * math.cos(a), 540 + 400 * math.sin(a)
            hh = [dict(h, j=0) for h in hi if h['j'] in ('all', i)]
            sc.els.append(dict(k='people', t=round(t0 + 0.3 + i * 0.05, 3), x=px - 34, y=py - 40, n=1, s=68, color=base, hi=hh))
        capy = None
    elif v == 4:
        rows, cnt, k = [], 0, 1
        while cnt < n: rows.append(min(k, n - cnt)); cnt += rows[-1]; k += 2
        s, gx, gy = 56, 92, 118; y0 = 540 - (len(rows) - 1) * gy / 2 - 40; j0 = 0
        for r, m in enumerate(rows):
            hh = [dict(h, j=h['j'] - j0) for h in hi if h['j'] == 'all' or j0 <= h['j'] < j0 + m]
            sc.els.append(dict(k='people', t=round(t0 + r * 0.18, 3), x=960 - ((m - 1) * gx + s) / 2, y=y0 + r * gy, n=m, cols=m, s=s, gap=gx, stagger=.04, color=base, hi=hh)); j0 += m
        capy = y0 + len(rows) * gy + 50
    else:
        m1 = int(o.get('n1', n // 2)); m2 = n - m1; s, gx, gy, cols = 56, 90, 120, 4
        for g, (m, cx) in enumerate([(m1, 560), (m2, 1360)]):
            rows = math.ceil(m / cols); off = 0 if g == 0 else m1
            hh = [dict(h, j=h['j'] - off) for h in hi if h['j'] == 'all' or off <= h['j'] < off + m]
            tt = sc.items[g].t if len(sc.items) > g else t0 + g * .6
            sc.els.append(dict(k='people', t=round(tt, 3), x=cx - ((cols - 1) * gx + s) / 2, y=520 - (rows - 1) * gy / 2 - 40, n=m, cols=cols, s=s, gap=gx, gapy=gy, stagger=.04, color=base, hi=hh))
            if len(sc.items) > g: sc.cap(sc.items[g], cx, 520 + (rows - 1) * gy / 2 + 110)
        sc.line(t0 + 0.2, [[960, 300], [960, 780]], wd=2, dash='8 8', dur=.5); capy = None
    if capy is not None:
        for it in sc.items:
            if it.cap and not it.img: sc.cap(it, 960, capy); capy += 64


def k_quote(sc):
    sc.need(1); v = sc.v
    q = next((it for it in sc.items if it.cap and not it.img), None) or sc.items[0]
    who = next((it for it in sc.items if it.img), None)
    hl = []
    for spec in sc.opt_list('hl'):
        sel, anc = head_anchor(spec); words = q.cap.split()
        j = int(sel) if sel.isdigit() else next((i for i, w in enumerate(words) if Words.sim(norm(sel), norm(w)) > .8), 0)
        hl.append(dict(j=j, t=round(sc.at(anc, q.t + 1.0), 3), c='acc'))
    size = 46 if len(q.cap) < 90 else 40
    if v == 2 and who:
        sc.photo(who, 560, 520, *dims('p', 'm')); wq = 860; qx, qy = 860, 330
        if who.cap: sc.cap(who, 560, 520 + 475 / 2 + 48)
    else:
        wq = 1300 if v == 1 else 1100; qx, qy = 960 - wq / 2, 360 if v == 1 else 400
        if who and v == 3: sc.bg_default = 'blur'
    sc.els.append(dict(k='quote', t=round(q.t, 3), x=qx, y=qy, w=wq, text='„' + q.cap + '“', size=size, cps=float(sc.o.get('cps', 30)), hl=hl))
    if who and who.cap and v != 2:
        sc.label(who.tc, qx, 860, who.cap, size=32, style='tag', anchor='l')


def k_map(sc):
    mp = sc.o.get('map')
    if not mp: raise Fail('map needs map=ISO:lat,lon (e.g. BGR:42.69,23.32) or map=img/map.json')
    data = sc.cx.get_map(mp); key = 'm' + hashlib.sha1(mp.encode()).hexdigest()[:6]; sc.cx.maps[key] = data
    sc.theme, sc.bg, sc.bg_default = 'light', None, 'light'      # maps only on light paper
    land = '#d9dbe0'
    # never a near-empty map: pin at once, place name and photo right after it
    px, py = data['pin']; pin_it = sc.items[0] if sc.items else None; t = sc.t0 + 0.25
    sc.els.append(dict(k='map', t=round(sc.t0 + 0.02, 3), map=key, land=land))
    sc.els.append(dict(k='pin', t=round(t, 3), x=px, y=py))
    v = sc.v
    if pin_it and pin_it.cap: pin_it.tc = min(pin_it.tc, t + 0.3); sc.cap(pin_it, px + 54, py, anchor='l', style='tag')
    ph = next((it for it in sc.items if it.img), None)
    if ph: ph.t = min(ph.t, t + 0.35); ph.tc = max(ph.t, min(ph.tc, ph.t + 0.4))
    if v == 1:
        sc.cam = [[sc.t0, 960, 540, 1.0], [max(sc.t0 + 0.6, t - 0.1), 960, 540, 1.02], [sc.t1, (960 + px) / 2, (540 + py) / 2, 1.22]]
    elif v == 2:
        sc.cam = [[sc.t0, 960, 540, 0.95], [sc.t1, px, py, 1.55]]
        if ph:
            w, h = dims('p', 'pair'); e = sc.photo(ph, 1460, 510, w, h); e['hud'] = True
            if ph.cap: c = sc.label(ph.tc, 1460, 510 + h / 2 + 50, ph.cap, size=40, style=sc.look['cap']); c['hud'] = True
    else:
        sc.cam = [[sc.t0, 960, 540, 1.0], [sc.t1, 960, 540, 1.05]]
        if ph:
            w, h = dims('p', 'pair'); qx = min(1640, max(280, px + 560 if px < 1100 else px - 560)); qy = min(max(py, 330), 720)
            sc.line(ph.t - 0.35, [[px, py], [qx - (w / 2 + 12) * (1 if qx > px else -1), qy]], wd=3, dash='8 8', dur=.35)
            sc.photo(ph, qx, qy, w, h); sc.cap(ph, qx, qy + h / 2 + 46)


def k_article(sc):
    sc.need(1); it = sc.imgs()[0] if sc.imgs() else None
    if not it: raise Fail('article needs an image (screenshot)')
    v = sc.v; w = float(sc.o.get('w', 1100 if v != 3 else 880))
    iw, ih = sc.cx.imgs.size(it.img); dh = w * ih / iw
    src = sc.cx.imgs.copy(it.img)
    x = 960 if v != 3 else 690; y = max(90, 540 - dh / 2) if dh < 900 else 110
    hl = []
    for spec in sc.opt_list('hl'):
        box, anc = head_anchor(spec); bx, by, bw, bh = [float(z) for z in box.split(',')]
        hl.append([bx, by, bw, bh, round(sc.at(anc, it.t + 0.8), 3)])
    sc.els.append(dict(k='article', t=round(it.t, 3), x=x, y=round(y), w=w, src=src, hl=hl))
    if hl:
        hx, hy = x - w / 2 + hl[0][0] + hl[0][2] / 2, y + hl[0][1] + hl[0][3] / 2; th = hl[0][4]
    else:
        hx, hy, th = x, y + min(dh, 400) / 2, sc.t0 + 1.0
    if v == 1: sc.cam = [[sc.t0, x, 540, 1.0], [max(sc.t0 + 0.5, th - 0.2), x, 540, 1.02], [sc.t1, (x + hx) / 2, (540 + hy) / 2, 1.14]]
    elif v == 2: sc.cam = [[sc.t0, hx, hy, 1.4], [max(sc.t0 + 0.6, th + 0.5), hx, hy, 1.42], [sc.t1, 960, min(540, y + dh / 2), 1.0]]
    else:
        sc.cam = cam_simple('drift-r', sc.t0, sc.t1)
        ph = next((p for p in sc.imgs()[1:]), None)
        if ph: sc.photo(ph, 1500, 500, *dims('p', 's')); sc.cap(ph, 1500, 500 + 375 / 2 + 46)


def k_lens(sc):
    its = sc.imgs(); sc.need(2); n = len(its); v = sc.v
    w, h = dims('p', 'trio' if n <= 3 else 'xs'); g3 = n <= 3
    cols = n if v == 1 or g3 else (2 if n == 4 else min(3, n)); rows = math.ceil(n / cols); gx, gy = (540 if g3 else 440), 520
    yc = 510 if any(it.cap for it in its) else 540
    P = [(960 - (cols - 1) * gx / 2 + (i % cols) * gx, yc - (rows - 1) * gy / 2 + (i // cols) * gy) for i in range(n)]
    # anchored photos appear at their own time (photo slots never move); the lens arrives just after
    t_in = sc.t0 + 0.05
    for i, it in enumerate(its): sc.photo(it, *P[i], w, h, t=it.t if it.anc else t_in + i * 0.12, rv=.3 if not it.anc else sc.look['rv'])
    path, lt = [], sc.t0 + 0.5
    for i, it in enumerate(its):
        t = max(lt + 0.35, it.t + 0.25 if it.anc else sc.t0 + 0.9 + i * 0.9); lt = t
        if path and t - path[-1][0] > 0.9: path.append([round(t - 0.6, 3), path[-1][1], path[-1][2]])   # hold, then glide
        path.append([round(t, 3), P[i][0], P[i][1]])
        if it.cap: it.tc = max(it.tc, t + 0.15); sc.cap(it, P[i][0], P[i][1] + h / 2 + 46)
    sc.els.append(dict(k='lens', t=round(path[0][0] - 0.25, 3), r=230, path=path, out=round(min(sc.t1 - 0.3, lt + 1.2), 3)))
    sc.bbox = (960, 540, min(1.0, 1760 / (cols * gx + 120), 1040 / (rows * gy + 40)))


def k_focus(sc):
    it = sc.imgs()[0] if sc.imgs() else None
    if not it: raise Fail('focus needs a photo')
    sh = sc.shape(it, 'auto'); w, h = (1000, 667) if sh == 'l' else (560, 700); x, y = 960, 520
    sc.photo(it, x, y, w, h)
    pts = [(it.t, x, 540, 1.0)]
    for spec in sc.opt_list('box'):
        b, anc = head_anchor(spec); bx, by, bw, bh = [float(z) for z in b.split(',')]
        t = sc.at(anc, it.t + 1.0); cx_, cy_ = x - w / 2 + (bx + bw / 2) * w, y - h / 2 + (by + bh / 2) * h
        sc.els.append(dict(k='rect', t=round(t, 3), x=round(cx_), y=round(cy_), w=round(bw * w), h=round(bh * h), color=sc.look['acc']))
        pts.append((t + 0.35, cx_ if sc.v == 1 else x, cy_ if sc.v == 1 else 540, 1.35 if sc.v == 1 else 1.0))
    for ex in sc.items[1:]:
        if ex.cap or ex.key:
            sc.label(ex.tc if ex.cap else ex.t, x + w / 2 + 30, y - h / 2 + 40, ex.cap or ex.key, style='tag', size=32, anchor='l')
    if it.cap: sc.cap(it, x, y + h / 2 + 46)
    sc.focus = pts
    if sc.v == 2: sc.mode_default = 'still'


def k_state(sc):
    its = sc.imgs(); sc.need(1); n = len(its); v = sc.v
    w, h = dims('p', 'm' if n <= 2 else 's')
    if v == 2 and n > 2:
        cols = 2 if n <= 4 else 3; P = [(960 - (cols - 1) * 230 + (i % cols) * 460, 300 + (i // cols) * 490) for i in range(n)]; w, h = dims('p', 'xs')
    elif v == 3:
        P = [(960 - (n - 1) * 130 + i * 260, 520 + (i % 2) * 40) for i in range(n)]
    else:
        gap = min(520, 1600 / max(1, n)); P = [(960 - (n - 1) * gap / 2 + i * gap, 500) for i in range(n)]
    for i, it in enumerate(its):
        sc.photo(it, *P[i], w, h); sc.cap(it, P[i][0], P[i][1] + h / 2 + 46)
    zf = 1.0 if v != 2 else min(1.0, 1000 / (math.ceil(n / (2 if n <= 4 else 3)) * 490 + 60))
    sc.bbox = (960, 540 if v != 2 else (300 + 490 * (math.ceil(n / (2 if n <= 4 else 3)) - 1) / 2), zf)


def k_rank(sc):
    its = sc.items; sc.need(2); n = len(its); v = sc.v; acc = sc.look['acc']
    w, h = dims('p', 'xs'); pts = []
    if v == 1:
        gap = 520 if any(it.img for it in its) else 150
        for i, it in enumerate(its):
            y = 400 + i * gap; sc.keylabel(it, 640, y, style='plain', size=40)
            if it.img: sc.photo(it, 860, y, w, h, t=it.t + 0.05); sc.cap(it, 860 + w / 2 + 30, y, anchor='l')
            else: sc.cap(it, 760, y, anchor='l')
            pts.append((it.t, 960, y))
        sc.bbox = (960, 400 + (n - 1) * gap / 2, min(1.0, 1000 / ((n - 1) * gap + 500)))
    elif v == 2:
        order = [1, 0, 2] if n >= 3 else [1, 0]; hs = [300, 210, 140]
        for r, it in enumerate(its[:3]):
            pos = order[r] if r < len(order) else r; x = 960 + (pos - 1) * 480 if n >= 3 else 960 + (pos - 0.5) * 520
            base = 930; top = base - hs[r]
            sc.line(it.t, [[x, base], [x, top]], wd=170, color=acc if r == 0 else ('#d4d6db' if sc.theme == 'light' else '#3a3e48'), dur=.6)
            sc.keylabel(it, x, base + 42, style='plain', size=36)
            if it.img: sc.photo(it, x, top - 20 - h / 2, w, h, t=it.t + 0.45)
            if it.cap: it.tc = max(it.tc, it.t + 0.6); sc.cap(it, x, top - 40 - h - 34 if it.img else top - 40)
        sc.bbox = (960, 500, 0.92 if any(it.img for it in its) else 1.0)
    elif v == 3:
        gap = 440; x0 = 960 - (n - 1) * gap / 2
        for i, it in enumerate(its):
            x = x0 + i * gap; hb = 80 + 220 * (i + 1) / n
            sc.line(it.t, [[x, 960], [x, 960 - hb]], wd=min(150, gap * 0.6), color=acc if i == n - 1 else ('#d4d6db' if sc.theme == 'light' else '#3a3e48'), dur=.5)
            sc.keylabel(it, x, 1000, style='plain', size=32)
            if it.img: sc.photo(it, x, 960 - hb - 20 - h / 2, w, h, t=it.t + 0.35)
            if it.cap: sc.cap(it, x, 960 - hb - 30 - (h if it.img else 0) - 30, size=32)
        sc.bbox = (960, 560, min(0.92, 1760 / ((n - 1) * gap + w + 120)))
    else:
        gap = 112; y0 = 540 - (n - 1) * gap / 2
        for i, it in enumerate(its):
            y = y0 + i * gap; sc.node(it.t, 700, y, s=34)
            sc.keylabel(it, 760, y, style='plain', size=34, anchor='l')
            if it.cap: sc.cap(it, 860, y, anchor='l', size=36)
        sc.bbox = (960, 540, min(1.0, 1000 / (n * gap + 80)))
    sc.focus = pts


def k_score(sc):
    its = sc.items; sc.need(1); v = sc.v; acc = sc.look['acc']; n = len(its)
    if v == 1:
        gy = 280; y0 = 520 - (n - 1) * gy / 2
        for r, it in enumerate(its):
            m = int(re.sub(r'\D', '', it.key or '') or 0); m = max(1, min(m, 24)); gap = min(260, 1300 / m); ns = max(46, min(130, gap * 0.5))
            x0 = 960 - (m - 1) * gap / 2
            for i in range(m): sc.node(it.t + i * min(.12, 1.0 / m), x0 + i * gap, y0 + r * gy, s=ns)
            if n == 1 and it.key: sc.label(it.t + m * min(.12, 1.0 / m), 960, y0 - ns / 2 - 120, it.key, size=120, style='plain')   # the number itself, big
            sc.cap(it, 960, y0 + r * gy + ns / 2 + 60, size=48)
            if not it.cap and it.key: sc.keylabel(it, 960, y0 + r * gy + ns / 2 + 60, style='box', size=48, t=it.t + m * .1)
    elif v == 2:
        vals = [float(re.sub(r'[^\d.]', '', it.key or '0') or 0) for it in its]; mx = max(vals) or 1; gy = 130; y0 = 540 - (n - 1) * gy / 2
        for i, it in enumerate(its):
            y = y0 + i * gy; L = 900 * vals[i] / mx
            sc.line(it.t, [[700, y], [700 + max(8, L), y]], wd=56, color=acc if vals[i] == mx else ('#c5c8cf' if sc.theme == 'light' else '#4a4f5a'), dur=.7)
            sc.keylabel(it, 700 + max(8, L) + 30, y, style='plain', size=34, anchor='l', t=it.t + 0.6)
            sc.cap(it, 670, y, anchor='r', size=32)
    elif v == 3:
        a = its[0]; b = its[1] if n > 1 else None
        sc.els.append(dict(k='rect', t=round(a.t, 3), x=960, y=470, w=840, h=300, color=sc.look['acc']))
        sc.label(a.t + 0.1, 760, 470, a.key or '', size=40, style='box'); sc.cap(a, 760, 680)
        if b: sc.label(b.t, 1160, 470, b.key or '', size=40, style='box'); sc.cap(b, 1160, 680)
        sc.line(a.t + 0.2, [[960, 360], [960, 580]], wd=2, dur=.3)
    else:
        gy = 150; y0 = 540 - (n - 1) * gy / 2
        for i, it in enumerate(its):
            y = y0 + i * gy; sc.label(it.t, 860, y, it.key or '', size=40, style='box', anchor='r')
            if it.cap: sc.cap(it, 900, y, anchor='l', style='plain', size=32)
    sc.bbox = (960, 540, 1.0)


def k_versus(sc):
    sc.need(2); a, b = sc.items[0], sc.items[1]; v = sc.v
    w, h = dims('p', 'm'); mid = sc.o.get('mid')
    if v == 1:
        for seg in ([[[960, 160], [960, 480]], [[960, 600], [960, 900]]] if mid else [[[960, 160], [960, 900]]]): sc.line(sc.t0 + 0.05, seg, wd=3, dur=.6)
        sc.photo(a, 560, 500, w, h); sc.cap(a, 560, 500 + h / 2 + 48); sc.photo(b, 1360, 500, w, h); sc.cap(b, 1360, 500 + h / 2 + 48)
    elif v == 2:
        dx = lambda y: 1080 - 240 * (y - 110) / 860
        for seg in ([[[1080, 110], [dx(475), 475]], [[dx(605), 605], [840, 970]]] if mid else [[[1080, 110], [840, 970]]]): sc.line(sc.t0 + 0.05, seg, wd=3, dur=.6)
        sc.photo(a, 560, 430, w, h); sc.cap(a, 560, 430 + h / 2 + 46)
        sc.photo(b, 1360, 600, w, h); sc.cap(b, 1360, 600 + h / 2 + 46)
    else:
        w, h = dims('p', 'xl')
        sc.photo(a, 660, 570, w, h); sc.cap(a, 660, 570 - h / 2 - 40); sc.photo(b, 1260, 570, w, h); sc.cap(b, 1260, 570 - h / 2 - 40)
    if mid: sc.label(sc.at(sc.o.get('mid@'), a.t + 0.3), 960, 540 if v != 3 else 900, unq(mid), size=32, style='tag')


def k_tree(sc):
    sc.need(2); its = sc.items; v = sc.v; w, h = dims('p', 'xs')
    def put(it, x, y, side='below'):
        if it.img: sc.photo(it, x, y, w, h); hh = h / 2
        else: e = sc.node(it.t, x, y, s=70); sc.mods_to(e, it); hh = 35
        if it.cap is None and it.key: it.cap, it.tc = it.key, it.t + 0.1
        if side == 'below': sc.cap(it, x, y + hh + 44)
        else: sc.cap(it, x + (w / 2 if it.img else 35) + 26, y, anchor='l')
        return hh
    if v == 1 or v == 3:
        roots = its[:2] if v == 3 else its[:1]; kids = its[len(roots):]
        rx = [960] if len(roots) == 1 else [720, 1200]; ry = 275
        for x, it in zip(rx, roots): put(it, x, ry, 'right' if len(roots) == 1 else 'below')
        if len(roots) == 2: sc.line(roots[1].t, [[720 + w / 2 + 10, ry], [1200 - w / 2 - 10, ry]], wd=3, dur=.4)
        k = len(kids); gap = min(520, 1600 / max(1, k)); ky = 770; my = 535
        for i, it in enumerate(kids):
            x = 960 - (k - 1) * gap / 2 + i * gap
            sc.line(it.t - 0.4, [[960, ry + (h / 2 + 10 if len(roots) == 1 else 0)], [960, my], [x, my], [x, ky - h / 2 - 12]], wd=3, dur=.4)
            put(it, x, ky)
        sc.bbox = (960, 540, min(0.88, 1700 / ((k - 1) * gap + w + 200)) if k > 1 else 0.88)
    else:
        root = its[0]; kids = its[1:]; k = len(kids); gap = 440 if any(i.img for i in kids) else 200
        put(root, 520, 540, 'below'); y0 = 540 - (k - 1) * gap / 2
        for i, it in enumerate(kids):
            y = y0 + i * gap; sc.line(it.t - 0.4, [[520 + w / 2 + 10, 540], [900, 540], [900, y], [1240 - w / 2 - 14, y]], wd=3, dur=.4)
            put(it, 1240, y, 'right')
        sc.bbox = (960, 540, min(1.0, 1000 / ((k - 1) * gap + h + 80)))


def k_ba(sc):
    sc.need(2); a, b = sc.items[0], sc.items[1]; v = sc.v
    if 'gray' not in a.m: a.m['gray'] = b.t
    if v == 1:
        w, h = dims('p', 'm'); sc.photo(a, 640, 500, w, h); sc.cap(a, 640, 500 + h / 2 + 48)
        sc.line(max(a.t + 0.3, b.t - 0.45), [[640 + w / 2 + 16, 500], [1280 - w / 2 - 22, 500]], arrow=True, wd=4, dur=.4)
        sc.photo(b, 1280, 500, w, h); sc.cap(b, 1280, 500 + h / 2 + 48)
    elif v == 2:
        w, h = dims('p', 'xl'); a.m['out'] = b.t + 0.6
        sc.photo(a, 960, 500, w, h)
        if a.cap: e = sc.cap(a, 960, 500 + h / 2 + 48); e['out'] = round(b.t - 0.2, 3)
        sc.photo(b, 960, 500, w, h); b.tc = max(b.tc, b.t + 0.1); sc.cap(b, 960, 500 + h / 2 + 48)
    else:
        w, h = dims('l', 'xs'); sc.photo(a, 640, 330, w, h); sc.cap(a, 640, 330 + h / 2 + 44)
        w2, h2 = dims('l', 's')
        sc.line(max(a.t + 0.3, b.t - 0.45), [[640 + w / 2 + 14, 330], [1240, 330], [1240, 700 - h2 / 2 - 22]], arrow=True, wd=3, dur=.5)
        sc.photo(b, 1240, 700, w2, h2); sc.cap(b, 1240, 700 + h2 / 2 + 44)


def k_title(sc):
    sc.need(1); it = sc.items[0]; txt = it.cap or it.key; v = sc.v
    size = 80 if len(txt) <= 26 else 70; tag = sc.o.get('tag')
    if v == 2:
        sc.title(it.t, 180, 470, txt, size=size, anchor='l'); sc.line(it.t + 0.5, [[180, 560], [180 + min(1500, len(txt) * size * .62), 560]], wd=5, color=sc.look['acc'], dur=.6)
        if tag: sc.label(sc.at(sc.o.get('tag@'), it.t + 0.9), 180, 640, unq(tag), size=32, style='plain', anchor='l')
    else:
        sc.title(it.t, 960, 500, txt, size=size)
        if tag: sc.label(sc.at(sc.o.get('tag@'), it.t + 0.9), 960, 625, unq(tag), size=34, style='tag')
        if v == 3 and sc.imgs(): sc.bg_default = 'blur'
    sc.big = True


def k_card(sc):
    sc.need(1); it = sc.items[0]; txt = it.cap or it.key; tag = sc.o.get('tag'); ph = next((x for x in sc.items if x.img), None)
    allowed = sc.cx.title_ok(sc.t0)
    if allowed and 'v' not in sc.o: sc.v = 2 if ph else 1   # chapter = the big text when allowed (with its photo if any)
    v = sc.v if allowed else 3
    if v == 3 or not allowed:
        sc.v = 3
        if ph:
            w, h = dims('p', 'pair'); sc.photo(ph, 640, 540, w, h)
            sc.label(it.t + 0.2, 920, 500, txt, size=44, style='box', anchor='l')
            if tag: sc.label(it.t + 0.9, 920, 580, unq(tag), size=36, style='plain', anchor='l')
        else:
            sc.node(it.t, 960, 420, s=90, acc=round(it.t + 0.4, 3))
            sc.label(it.t + 0.2, 960, 540, txt, size=40, style='box')
            if tag: sc.label(it.t + 0.9, 960, 620, unq(tag), size=32, style='plain')
        if sc.bg is None: sc.bg_default = 'blue' if not ph else 'blur'
        return
    sc.title(it.t, 960, 500 if v == 1 else 690, txt, size=80 if len(txt) <= 26 else 70)
    if tag: sc.label(it.t + 0.9, 960, 625 if v == 1 else 810, unq(tag), size=36, style='tag')
    if v == 2 and ph:
        sc.photo(ph, 960, 370, 320, 400, t=it.t + 0.5, rv=.4)
    sc.big = True
    if sc.bg is None: sc.bg_default = 'blue'


def k_say(sc):
    sc.need(1); n = len(sc.items); y0 = 540 - (n - 1) * 80
    for i, it in enumerate(sc.items):
        L = len(str(it.cap or it.key)); sz = max(56, min(90, 1400 / (max(1, L) * 0.69)))   # the statement fills the width
        e = sc.label(it.t, 960, y0 + i * 160, it.cap or it.key, size=sz, style='box'); sc.mods_to(e, it)
        if 'red' in it.m and sc.v == 2:
            sc.line(it.m['red'], [[960 - L * sz * 0.36, y0 + i * 160], [960 + L * sz * 0.36, y0 + i * 160]], wd=6, color='#ff4d4f', dur=.3)
    if sc.bg is None: sc.bg_default = 'blue'


def k_clip(sc):
    it = sc.items[0] if sc.items else None
    if not it or not (it.key or it.img): raise Fail('clip needs a video path')
    sc.clip_src = it.key


def k_hold(sc): pass


KINDS = {  # name: (fn, variants, backdrops it may get, cameras it may get)
    'photo': (k_photo, 8, ['blur', 'blur2', 'dark'], ['push', 'pull', 'drift-l', 'drift-r', 'rise']),
    'split': (k_split, 6, ['blur', 'blur2', 'dark'], ['push', 'pull', 'drift-r', 'drift-l', 'still']),
    'row': (k_row, 6, ['blur', 'blur2', 'dark'], ['follow', 'reveal', 'sweep', 'push', 'pull', 'drift-l', 'drift-r', 'rise']),
    'chain': (k_chain, 6, ['light', 'dark', 'light'], ['push', 'pull', 'drift-r', 'follow']),
    'timeline': (k_timeline, 5, ['light', 'light', 'dark'], ['follow', 'reveal', 'sweep']),
    'people': (k_people, 5, ['light', 'dark'], ['push', 'pull', 'rise']),
    'quote': (k_quote, 3, ['light', 'dark', 'blur'], ['push', 'drift-r', 'rise']),
    'map': (k_map, 3, ['light'], ['push']),
    'article': (k_article, 3, ['light', 'dark'], ['push']),
    'lens': (k_lens, 2, ['blur2', 'blur', 'dark'], ['push', 'still']),
    'focus': (k_focus, 2, ['dark', 'light', 'blur'], ['follow']),
    'state': (k_state, 3, ['blur', 'blur2', 'dark'], ['push', 'pull', 'still']),
    'rank': (k_rank, 4, ['light', 'dark'], ['follow', 'push', 'pull']),
    'score': (k_score, 4, ['light', 'dark'], ['push', 'pull', 'drift-r']),
    'versus': (k_versus, 3, ['dark', 'light', 'blur'], ['push', 'pull', 'still']),
    'tree': (k_tree, 3, ['light', 'dark'], ['push', 'pull', 'rise']),
    'ba': (k_ba, 3, ['light', 'dark', 'blur'], ['push', 'pull', 'drift-r']),
    'title': (k_title, 3, ['blue', 'light'], ['push', 'pull']),
    'card': (k_card, 3, ['blue'], ['push', 'pull']),
    'say': (k_say, 2, ['blue', 'dark'], ['push', 'pull']),
    'clip': (k_clip, 1, ['clip'], ['push', 'pull', 'drift-l', 'drift-r']),
    'hold': (k_hold, 1, ['light'], ['still']),
}
SEQ_CAMS = ('follow', 'reveal', 'sweep')


# ----------------------------------------------------------------------------------------------- context
class Ctx:
    def __init__(self, a):
        self.a = a; self.block = Path(a.block).resolve(); self.project = Path(a.project).resolve() if a.project else None
        self.words = Words(a.words); self.imgs = Imgs(self.block, self.project); self.maps = {}
        self.history = read_history(a.history, self.project.name if self.project else None)
        self.rng = random.Random(a.seed if a.seed is not None else int(hashlib.sha1(str(self.project or self.block).encode()).hexdigest()[:8], 16))
        self.used = []; self.titles = []; self.prev_titles = prev_titles(self.block); self.prev_img = None
        self.look = self.pick_look()

    def pick_look(self):
        lf = (self.project / 'motion' / 'look.json') if self.project else None
        if lf and lf.exists(): return json.load(open(lf, encoding='utf-8'))
        H = self.history['look']
        acc = min(ACCENTS, key=lambda k: (H.get('acc:' + k, 0), self.rng.random()))
        pap = min(PAPERS, key=lambda k: (H.get('paper:' + k, 0), self.rng.random()))
        cap = min(['box', 'tag'], key=lambda k: (H.get('cap:' + k, 0), self.rng.random()))
        rv = self.rng.choice([.45, .55, .65])
        c = ACCENTS[acc]; mix = lambda f: '#%02x%02x%02x' % tuple(int(int(c[i:i + 2], 16) * f + n * (1 - f)) for i, n in ((1, 11), (3, 13), (5, 34)))
        L = dict(name=acc, acc=c, paper_name=pap, paper=PAPERS[pap], deep=[mix(.42), mix(.22), mix(.11)], cap=cap, rv=rv)
        if lf: lf.parent.mkdir(parents=True, exist_ok=True); json.dump(L, open(lf, 'w', encoding='utf-8'), indent=1)
        return L

    def choose(self, cat, options, avoid_last=1):
        """least used in recent videos + not equal to the last choices in this video"""
        recent = [u for u in self.used if u.startswith(cat)][-avoid_last:] if avoid_last else []
        H = self.history['tok']
        def score(o):
            tok = f'{cat}{o}'
            base = {'bg:dark': 2.5}.get(tok, 0) + (10 if tok == 'bg:dark' and tok in [u for u in self.used if u.startswith('bg:')][-4:] else 0)
            return base + (tok in recent) * 10 + H.get(tok, 0) * 2 + sum(1 for u in self.used if u == tok) * 0.7 + self.rng.random() * 1.5
        return min(options, key=score)

    def title_ok(self, t0):
        ta = t0 + self.S
        return all(abs(ta - x) >= 60 for x in self.titles + self.prev_titles)

    def get_map(self, spec):
        if spec.endswith('.json'): return json.load(open(self.imgs.path(spec), encoding='utf-8'))
        iso, _, ll = spec.partition(':'); lat, lon = [float(z) for z in ll.split(',')]
        out = self.block / 'img' / f'map_{iso}_{lat}_{lon}.json'
        if not out.exists():
            subprocess.run([sys.executable, str(SKILL / 'scripts/ymi.py'), 'py', 'map.py', iso, str(lat), str(lon)], cwd=self.block, check=True)
            shutil.move(str(self.block / 'img' / 'map.json'), str(out))
        return json.load(open(out, encoding='utf-8'))


def Imgs_copy(self, p):
    q = self.path(p); name = 'img/a_' + hashlib.sha1(str(q).encode()).hexdigest()[:10] + q.suffix.lower()
    if not (self.block / name).exists(): shutil.copy(q, self.block / name)
    return name


Imgs.copy = Imgs_copy


def read_history(path, me):
    """counts of signature tokens (kind.vN, cam:x, bg:x) and look tokens in the last 8 OTHER videos"""
    tok, look = {}, {}
    if path and os.path.exists(path):
        lines = [l for l in open(path, encoding='utf-8').read().splitlines()[1:] if l.strip() and not l.startswith(f'{me}|')][-8:]
        for age, l in enumerate(reversed(lines)):
            w = 1.0 / (1 + age * 0.25)
            for m in re.findall(r'\b([a-z]+\.v\d+|cam:[a-z-]+|bg:[a-z]+)\b', l): tok[m] = tok.get(m, 0) + w
            for m in re.findall(r'\b((?:acc|paper|cap):[a-z]+)\b', l): look[m] = look.get(m, 0) + w
    return {'tok': tok, 'look': look}


def prev_titles(block):
    out = []
    for f in block.parent.glob('*/sig.txt'):
        if f.parent == block: continue
        m = re.search(r'^titles=(.*)$', f.read_text(encoding='utf-8'), re.M)
        if m and m.group(1).strip(): out += [float(x) for x in m.group(1).split(',')]
    return out


# ----------------------------------------------------------------------------------------------- compile
def opt_list(self, key):
    v = self.o.get(key)
    return [] if v is None else (v if isinstance(v, list) else [v])


Scene.opt_list = opt_list


def fit_row(self, x0, x1, cy, h):
    self.bbox = ((x0 + x1) / 2, cy, min(1.0, 1720 / (x1 - x0 + 640), 980 / h))


Scene.fit_row = fit_row


def parse_line(line):
    toks = TOK.findall(line)
    m = re.match(r'^(\d+(?:\.\d+)?)?-(\S+)$', toks[0])
    if not m: raise Fail('a scene line starts with T0-T1 (or -T1 = from the previous end)')
    t0 = float(m.group(1)) if m.group(1) else None
    t1 = m.group(2)
    kind = toks[1]
    if kind not in KINDS: raise Fail(f'unknown kind "{kind}". Kinds: {", ".join(KINDS)}')
    opts, itoks = {}, []
    for t in toks[2:]:
        mm = re.match(r'^([a-z][a-z0-9_]*)=(.*)$', t)
        if mm:
            k, v = mm.group(1), mm.group(2); val, anc = head_anchor(v) if k in ('tag', 'mid') else (v, None)
            val = unq(val) if k not in ('hi', 'hl', 'box') else v
            if anc: opts[k + '@'] = anc
            if k in ('hi', 'hl', 'box'): opts.setdefault(k, []).append(val)
            else: opts[k] = val
        else: itoks.append(t)
    return t0, t1, kind, opts, itoks


def compile_scenes(a):
    cx = Ctx(a)
    lines = [(i + 1, l.strip()) for i, l in enumerate(open(a.scenes, encoding='utf-8').read().splitlines())]
    lines = [(i, l) for i, l in lines if l and not l.startswith('#')]
    raw = []
    for no, l in lines:
        if l.startswith('look '):
            for kv in l.split()[1:]:
                k, _, v = kv.partition('=')
                if k == 'accent': cx.look['acc'] = ACCENTS.get(v, v); cx.look['name'] = v
                elif k == 'paper': cx.look['paper'] = PAPERS.get(v, v); cx.look['paper_name'] = v
                elif k == 'cap': cx.look['cap'] = v
            continue
        try: raw.append((no, l) + parse_line(l))
        except Fail as e: raise Fail(f'line {no}: {e}')
    # absolute times
    prev = None; S = None; parsed = []
    for no, l, t0, t1, kind, opts, itoks in raw:
        if t0 is None:
            if prev is None: raise Fail(f'line {no}: the first scene needs T0')
            t0 = prev
        if prev is not None and abs(t0 - prev) > 0.02:
            raise Fail(f'line {no}: starts at {t0} but the previous scene ends at {prev} (shots must be back to back)')
        if prev is not None: t0 = prev
        if t1.startswith('@'): t1 = cx.words.find(unq(t1[1:]), t0 + 0.3, t0 + 30)
        t1 = float(t1)
        if t1 <= t0 + 0.2: raise Fail(f'line {no}: scene shorter than 0.2 s')
        parsed.append((no, l, t0, t1, kind, opts, parse_items(itoks))); prev = t1
        if S is None: S = t0
    cx.S = S if a.start is None else a.start
    if abs(cx.S - parsed[0][2]) > 0.02: raise Fail(f'first scene starts at {parsed[0][2]}, block start is {cx.S}')
    shots = []; last_bg = None
    for no, l, t0, t1, kind, opts, items in parsed:
        sc = Scene(cx, no, t0 - cx.S, t1 - cx.S, kind, items, opts)
        fn, nv, bgs, cams = KINDS[kind]
        try:
            allowed = [str(i) for i in range(1, nv + 1)]
            if kind == 'photo' and items and not items[0].cap: allowed = ['1', '4', '6', '7', '8']
            if 'v' in opts and '|' in opts['v']: allowed = [x for x in opts['v'].split('|') if x in allowed] or allowed
            sc.v = int(opts['v']) if 'v' in opts and '|' not in opts['v'] else int(cx.choose(kind + '.v', allowed, 2))
            sc.v = max(1, min(nv, sc.v))
            sc.bg = opts.get('bg'); sc.bg_default = None; sc.mode_default = None; sc.big = False
            # theme first (layouts need ink colours)
            has_img = any(i.img for i in items)
            if has_img and kind not in ('map', 'article'):   # photos never sit small on light paper: blurred photo / dark instead
                bgs = [b for b in bgs if b != 'light'] + [b for b in ('blur', 'blur2') if b not in bgs]
                if sc.bg == 'light': warn(f'line {no}: bg=light with photos -> blurred backdrop (photos never on light paper)'); sc.bg = opts['bg'] = None
            bgc = sc.bg or cx.choose('bg:', [b for b in bgs if not (b in ('dark', 'blur', 'blur2') and last_bg == b) and not (b.startswith('blur') and not has_img)] or bgs, 1)
            sc.theme = 'blue' if bgc == 'blue' else ('light' if bgc == 'light' or bgc == 'hold' else 'dark')
            sc.timing(); fn(sc)
            vis = [e for e in sc.els if e['k'] not in ('lens',)]
            if vis and kind not in ('hold', 'clip'):   # a scene never opens empty: its first element is there from the start
                t_first = min(e['t'] for e in vis)
                if t_first > sc.t0 + 0.35:   # the first burst (elements within 0.8 s) moves to the start together
                    d = t_first - sc.t0 - 0.05
                    for e in vis:
                        if e['t'] <= t_first + 0.8: e['t'] = round(e['t'] - d, 3)
            if sc.bg is None and sc.bg_default and (sc.bg_default != 'blur' or sc.imgs()):
                if not (sc.bg_default == 'blur' and bgc.startswith('blur')) and not (sc.bg_default == 'blur' and last_bg == 'blur' and kind != 'card'): bgc = sc.bg_default
                sc.theme = 'blue' if bgc == 'blue' else ('light' if bgc == 'light' else 'dark')
            shot = dict(id=f's{len(shots):02d}', type='scene', t0=round(sc.t0, 3), t1=round(sc.t1, 3), theme=sc.theme, els=sc.els)
            if bgc.startswith('blur'):
                own = [i.img for i in sc.imgs()]
                if ':' in bgc: src = bgc.split(':', 1)[1]
                elif bgc == 'blur2':   # a related photo: another one of this scene, else the previous scene's
                    src = own[-1] if len(own) > 1 else (cx.prev_img or (own[0] if own else None))
                else: src = own[0] if own else None
                if src: shot['bgimg'] = cx.imgs.crop(src, 16 / 9)
                else: shot['theme'] = sc.theme = 'dark'
            if bgc.startswith('video:') or opts.get('video'):
                vs = bgc.split(':', 1)[1] if bgc.startswith('video:') else opts['video']
                vp, _, ss = vs.partition('@'); shot['src'] = str(cx.imgs.path(vp)); shot['ss'] = float(ss or opts.get('ss', 0))
                if opts.get('vcrop'): shot['crop'] = [float(z) for z in opts['vcrop'].split(',')]
            # camera
            camn = opts.get('cam')
            if kind == 'clip':
                camn = camn or cx.choose('cam:', ['push', 'pull'], 1)
                shot = make_clip(sc, shot, opts, camn, cx)
            elif sc.cam is None:
                if kind in ('split', 'lens') or (kind == 'row' and len(items) <= 3):
                    g = gather_focus(sc)
                    if len(g) > 1 and not camn: sc.focus, sc.mode_default = g, 'follow'
                seq = bool(sc.focus) and (sc.mode_default != 'still') and len(sc.focus) > 1
                if camn is None:
                    pool = [c for c in cams if (c in SEQ_CAMS) == seq] or (['follow'] if seq else ['push'])
                    camn = sc.mode_default if sc.mode_default and sc.mode_default != 'still' else cx.choose('cam:', pool, 1)
                if not (seq and camn in SEQ_CAMS): fit_sparse(sc, kind)
                bx = sc.bbox or (960, 540, 1.0)
                if seq and camn in SEQ_CAMS:
                    pts = [(p[0], p[1], p[2], p[3] if len(p) > 3 else 1.0) for p in sc.focus]
                    sc.cam = cam_follow(pts, sc.t0, sc.t1, 1.0, fit=bx, mode=camn)
                else:
                    if camn in SEQ_CAMS: camn = 'push'
                    sc.cam = cam_simple(camn, sc.t0, sc.t1, bx[0], bx[1], bx[2])
            if kind != 'clip': shot['cam'] = clean_cam(sc.cam, sc.t0, sc.t1); fade_cut(sc.els, shot['cam'], sc.t1)
            last_bg = 'dark' if shot.get('theme') == 'dark' and not shot.get('bgimg') and not shot.get('src') else ((bgc if bgc in ('blur', 'blur2') else 'blur') if shot.get('bgimg') else shot.get('theme'))
            if sc.imgs(): cx.prev_img = sc.imgs()[0].img
            sig = [f'{kind}.v{sc.v}', f'cam:{camn}', f'bg:{bgc.split(":")[0]}']
            if kind != 'hold': cx.used += sig
            if sc.big or any(e['k'] == 'title' for e in sc.els): cx.titles.append(round(sc.t0 + cx.S, 2))
            shot['_sig'] = sig; shot['_no'] = no
            shots.append(shot)
        except Fail as e:
            raise Fail(f'line {no} ({kind}): {e}')
    return cx, shots


def make_clip(sc, shot, opts, camn, cx):
    it = sc.items[0]
    shot.update(type='clip', src=str(cx.imgs.path(it.key)), ss=float(opts.get('ss', 0)))
    shot.pop('theme', None); shot.pop('els', None)
    cr = opts.get('crop')
    if cr == 'auto': shot['crop'] = auto_crop(shot['src'], shot['ss'], sc.t1 - sc.t0)
    elif cr: shot['crop'] = [float(z) for z in cr.split(',')]
    shot['kb'] = {'push': [1.0, 1.06], 'pull': [1.06, 1.0]}.get(camn, [1.0, 1.04])
    els = []
    if opts.get('tag'):
        t = sc.at(opts.get('tag@'), sc.t0 + 0.4)
        els.append(dict(k='label', t=round(t, 3), x=110, y=950, text=unq(opts['tag']).upper(), style='tag', size=30, anchor='l', cps=40))
    shot['els'] = els
    return shot


def auto_crop(src, ss, dur):
    """find static logos/tickers near the borders (low temporal variance + edges) and return the largest
    16:9 crop [x,y,w,h] that excludes them"""
    import numpy as np
    W, H = 192, 108; n = 10
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-ss', str(ss), '-t', f'{max(1, dur):.2f}', '-i', src, '-vf', f'fps={n / max(1, dur):.3f},scale={W}:{H},format=gray',
                          '-f', 'rawvideo', '-'], capture_output=True).stdout
    fr = np.frombuffer(raw, np.uint8).reshape(-1, H, W).astype(np.float32)
    if len(fr) < 3: return [0.06, 0.06, 0.88, 0.88]
    sd = fr.std(0); mean = fr.mean(0)
    gx = np.abs(np.diff(mean, axis=1, prepend=mean[:, :1])); gy = np.abs(np.diff(mean, axis=0, prepend=mean[:1]))
    mask = (sd < 6) & ((gx + gy) > 28)
    border = np.zeros_like(mask); bw, bh = int(W * .25), int(H * .22)
    border[:bh, :] = border[-bh:, :] = True; border[:, :bw] = border[:, -bw:] = True
    mask &= border
    if mask.sum() < 6: return [0.03, 0.03, 0.94, 0.94]
    ys, xs = np.nonzero(mask)
    best = None
    for s in np.arange(0.96, 0.62, -0.02):
        cw, ch = W * s, H * s
        for ox in np.linspace(0, W - cw, 9):
            for oy in np.linspace(0, H - ch, 9):
                inside = ((xs >= ox) & (xs < ox + cw) & (ys >= oy) & (ys < oy + ch)).sum()
                if inside <= 2:
                    d = abs(ox + cw / 2 - W / 2) + abs(oy + ch / 2 - H / 2)
                    if best is None or d < best[0]: best = (d, ox / W, oy / H, s)
        if best: break
    if not best: warn(f'auto crop: logos everywhere in {os.path.basename(src)}; using 0.62 centre crop'); return [0.19, 0.19, 0.62, 0.62]
    return [round(best[1], 3), round(best[2], 3), round(best[3], 3), round(best[3], 3)]


def polish_and_validate(cx, shots, a):
    errs = []
    for sh in shots:
        no = sh.pop('_no'); sh.pop('_sig', None)
        if sh['type'] == 'clip' and sh['t1'] - sh['t0'] > 5.0 + 1e-6: errs.append(f'line {no}: clip {sh["t1"] - sh["t0"]:.2f} s > 5 s - split it')
        for e in sh.get('els', []):
            if e['k'] in ('label', 'title'):
                e['size'] = round(e.get('size', 30) * K)
                txt = e.get('text', '')
                if BAD_TEXT.search(txt): errs.append(f'line {no}: no separator dots in "{txt}"')
                if e['k'] == 'label' and len(txt.split()) > 4: errs.append(f'line {no}: label "{txt}" has >4 words')
                if e['k'] == 'label' and not 29 <= e['size'] <= 46: warn(f'line {no}: label size {e["size"]}')
            if e['k'] == 'photo':
                e['w'] = round(e['w'] * K); e['h'] = round(e['h'] * K)
                lo, hi = sorted((e['w'], e['h']))
                if (lo < 275 or hi < 345) and sh['type'] != 'clip': errs.append(f'line {no}: photo {e["w"]}x{e["h"]} smaller than 275x345')
        # in-frame check: element centre on screen when it appears (+0.4 s)
        if sh['type'] == 'scene':
            for e in sh['els']:
                if e.get('hud') or 'x' not in e or e['k'] in ('people', 'map', 'lens'): continue
                cxz = cam_at(sh['cam'], min(sh['t1'], e['t'] + 0.4)); z = cxz[2]
                sx, sy = 960 + (e['x'] - cxz[0]) * z, 540 + (e['y'] - cxz[1]) * z
                if e['t'] < sh['t1'] - 0.3 and not (-20 <= sx <= 1940 and -20 <= sy <= 1100):
                    warn(f'line {no}: {e["k"]} "{e.get("text", e.get("src", ""))}" off screen at {e["t"]:.2f} ({sx:.0f},{sy:.0f})')
            if not sh['els'] and sh['t1'] - sh['t0'] > 0.6 and not sh.get('bgimg') and not sh.get('_hold'): pass
    for a_, b_ in zip(shots, shots[1:]):
        if abs(a_['t1'] - b_['t0']) > 1e-6: errs.append(f'gap {a_["id"]} {a_["t1"]} -> {b_["id"]} {b_["t0"]}')
    tt = sorted(cx.titles + cx.prev_titles)
    for x, y in zip(tt, tt[1:]):
        if y - x < 60 and not a.allow_titles: errs.append(f'two big texts {x:.1f} s and {y:.1f} s are under 60 s apart (max 1 per minute)')
    # rhythm: a new element or camera key at least every 2.5 s
    for sh in shots:
        if sh['type'] != 'scene' or sh['t1'] - sh['t0'] < 2.6 or not sh['els']: continue
        ts = sorted({sh['t0']} | {e['t'] for e in sh['els']} | {k[0] for k in sh['cam']} | {sh['t1']})
        gaps = [y - x for x, y in zip(ts, ts[1:])]
        if max(gaps) > 2.6: warn(f'{sh["id"]}: {max(gaps):.1f} s without a new element or camera move')
    return errs


def write_out(cx, shots, a):
    meta = dict(duration=round(shots[-1]['t1'], 3), maps=cx.maps, start=round(cx.S, 3),
                look=dict(acc=cx.look['acc'], paper=cx.look['paper'], deep=cx.look['deep']))
    if True:   # always name the pieces (no subscribe span -> one piece called <name>)
        cuts = sorted([[float(x) - cx.S for x in s.split('-')] for s in (a.skip or '').split(',') if s.strip()])
        pieces, cur = [], 0.0
        for s, e in cuts:
            if s > cur + 0.05: pieces.append([round(cur, 3), round(min(s, meta['duration']), 3)])
            cur = max(cur, e)
        if cur < meta['duration'] - 0.05: pieces.append([round(cur, 3), meta['duration']])
        nm = a.name or cx.block.name
        meta['pieces'] = [[p[0], p[1], f'{nm}_p{i + 1}' if len(pieces) > 1 else nm] for i, p in enumerate(pieces)]
    json.dump(dict(meta=meta, blurs={}, shots=shots), open(cx.block / 'shots.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    sig = sorted(set(cx.used))
    (cx.block / 'sig.txt').write_text(f'sig={" ".join(sig)}\ntitles={",".join(str(t) for t in cx.titles)}\n'
                                      f'look=acc:{cx.look["name"]} paper:{cx.look["paper_name"]} cap:{cx.look["cap"]}\n'
                                      f'kinds={",".join(sorted({s.split(".v")[0] for s in cx.used if ".v" in s}))}\n', encoding='utf-8')
    clip_s = sum(s['t1'] - s['t0'] for s in shots if s['type'] == 'clip')
    print(f'{len(shots)} shots, {meta["duration"]:.2f} s, clips {clip_s:.1f} s, look {cx.look["name"]}/{cx.look["paper_name"]}/{cx.look["cap"]} -> {cx.block / "shots.json"}')


def log_history(project, hist):
    project = Path(project); sigs, kinds, looks = set(), set(), set()
    for f in sorted((project / 'motion').glob('*/sig.txt')):
        d = dict(l.split('=', 1) for l in f.read_text(encoding='utf-8').splitlines() if '=' in l)
        sigs |= set(d.get('sig', '').split()); kinds |= set(x for x in d.get('kinds', '').split(',') if x); looks |= set(d.get('look', '').split())
    bgs = sorted(s for s in sigs if s.startswith('bg:')); moves = sorted(s for s in sigs if not s.startswith('bg:'))
    line = f'{project.name}|{datetime.date.today():%d.%m.%Y}|auto: {"; ".join(sorted(kinds))}|{" ".join(bgs)} {" ".join(sorted(looks))}|{" ".join(moves)}'
    rows = open(hist, encoding='utf-8').read().splitlines() if os.path.exists(hist) else ['Папка|дата|идеи на сцените|фонове/акцент|характерни ходове']
    rows = [r for r in rows if not (r.startswith(project.name + '|') and '|auto: ' in r)] + [line]
    open(hist, 'w', encoding='utf-8').write('\n'.join(rows) + '\n'); print('history:', line)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('scenes', nargs='?'); ap.add_argument('block', nargs='?')
    ap.add_argument('--words'); ap.add_argument('--project'); ap.add_argument('--history'); ap.add_argument('--seed', type=int)
    ap.add_argument('--start', type=float); ap.add_argument('--skip', default=''); ap.add_argument('--name')
    ap.add_argument('--allow-titles', action='store_true'); ap.add_argument('--log')
    a = ap.parse_args()
    if a.log: return log_history(a.log, a.history)
    try:
        cx, shots = compile_scenes(a)
        errs = polish_and_validate(cx, shots, a)
    except Fail as e:
        print('ERROR', e); sys.exit(2)
    for w in WARN: print('warn:', w)
    if errs:
        for e in errs: print('ERROR', e)
        sys.exit(2)
    write_out(cx, shots, a)


if __name__ == '__main__':
    main()
