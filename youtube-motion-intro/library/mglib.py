"""MG LIBRARY - ready motion-graphics templates for the YouTube intro engine.

Usage inside a project's gen.py (the project folder has engine.html, fonts/, img/, clips/):
    import sys; sys.path.insert(0, r'<skill>/library'); from mglib import *
    S = []
    S += T01_clip_tag('c1', 0, 3.2, 'clips/x.mp4', 12.0, tag='bTV, 19.02.2022', crop=[.12,.12,.76,.76])
    S += T05_photo_name('p1', 3.2, 5.0, 'img/eva.jpg', 'ЕВА ГЕОРГИЕВА', role='ПЕВИЦА')
    save(S, duration=5.0)            # -> shots.json, checks gaps / text rules

Every template: (id, t0, t1, ...content...) -> list of shots. Times are seconds on the final voice timeline.
`at` = optional list of beat times (when each piece appears) - put them on the spoken key words.
If omitted, beats are spread evenly inside the shot. All sizes are final (1920x1080 design canvas).
Only REAL photos / real footage / real logos go in. Never AI people. See ИНДЕКС.md for when to use what.
"""
import json, math

LBL = 36      # small label size
TAGS = 34     # tag size
NAME = 36     # name under a photo


def _beats(t0, t1, n, at=None, lead=0.15, tail=0.35):
    if at:
        assert len(at) >= n, f'need {n} beat times, got {len(at)}'
        return list(at)
    if n <= 0:
        return []
    span = max(0.01, (t1 - tail) - (t0 + lead))
    return [round(t0 + lead + span * i / max(1, n), 3) for i in range(n)]


def L(t, x, y, text, **k):  return dict(k='label', t=t, x=x, y=y, text=text, **{'size': LBL, **k})
def TAG(t, x, y, text, **k): return dict(k='label', t=t, x=x, y=y, text=text, style='tag', **{'size': TAGS, **k})
def PH(t, x, y, w, h, src, **k): return dict(k='photo', t=t, x=x, y=y, w=w, h=h, src=src, **k)
def LN(t, pts=None, d=None, **k): return dict(k='line', t=t, **({'d': d} if d else {'pts': pts}), **k)
def AR(t, pts=None, d=None, **k): return dict(k='arrow', t=t, **({'d': d} if d else {'pts': pts}), **k)
def ND(t, x, y, **k): return dict(k='node', t=t, x=x, y=y, **k)
def HAND(t, x, y, text, **k): return dict(k='hand', t=t, x=x, y=y, text=text, **k)
def BADGE(t, x, y, r, src=None, text=None, **k): return dict(k='badge', t=t, x=x, y=y, r=r, src=src, text=text, **k)


def scene(id, t0, t1, els, theme='light', cam=None, **k):
    return dict(id=id, type='scene', t0=t0, t1=t1, theme=theme, els=els,
                cam=cam or [[t0, 960, 540, 1.0], [t1, 960, 540, 1.04]], **k)


def clip(id, t0, t1, src, ss, crop=None, els=None, **k):
    return dict(id=id, type='clip', t0=t0, t1=t1, src=src, ss=ss, crop=crop, els=els or [], **{'kb': [1.0, 1.05], **k})


def curve(a, b, bend=0.25):
    """hand-drawn style curved path from a to b (svg d)."""
    (x1, y1), (x2, y2) = a, b
    mx, my = (x1 + x2) / 2, (y1 + y2) / 2
    dx, dy = x2 - x1, y2 - y1
    cx, cy = mx - dy * bend, my + dx * bend
    return f'M{x1:.0f} {y1:.0f} Q{cx:.0f} {cy:.0f} {x2:.0f} {y2:.0f}'


# =========================== A. REAL VIDEO (how B-roll is delivered) ===========================

def T01_clip_tag(id, t0, t1, src, ss, tag=None, crop=None, at=None):
    """Full-frame real clip, very slow push. Optional small tag bottom-left: place / date / name / source."""
    b = _beats(t0, t1, 1, at, lead=0.5)
    els = [TAG(b[0], 110, 960, tag, anchor='l', cps=40, size=32)] if tag else []
    return [clip(id, t0, t1, src, ss, crop, els)]


def T02_clip_bigword(id, t0, t1, src, ss, word, crop=None, at=None, bw=True, y=540):
    """Interview / news clip in black & white, ONE big word on the key word (counts as the big text of the minute)."""
    b = _beats(t0, t1, 1, at, lead=0.3)
    f = 'grayscale(1) brightness(.62) contrast(1.12)' if bw else 'brightness(.6) contrast(1.08)'
    return [clip(id, t0, t1, src, ss, crop, [dict(k='word', t=b[0], x=960, y=y, text=word, size=150)], filter=f)]


def T03_clip_subtitle(id, t0, t1, src, ss, text, hl=None, crop=None, at=None):
    """Real interview with its subtitle line at the bottom; the key words get a yellow marker. hl = word indexes."""
    b = _beats(t0, t1, 2, at, lead=0.1)
    hls = [dict(j=hl, t=b[1], c='yel')] if hl is not None else []
    return [clip(id, t0, t1, src, ss, crop, [dict(k='sub', t=b[0], x=960, y=965, text=text, size=40, hl=hls)])]


def T04_clip_inset(id, t0, t1, src, ss, crop=None, caption=None, theme='slate', frame='card', rot=-2.0, at=None, from_full=True):
    """Clip starts full screen and settles into a framed card (or a TV) on a calm background; caption under it."""
    b = _beats(t0, t1, 1, at, lead=0.9)
    els = [TAG(b[0], 960, 925, caption, cps=40, size=32)] if caption else []
    ins = dict(x=960, y=470, w=1180, h=664, frame=frame, rot=rot, dur=0.8, **({'from': 'full'} if from_full else {}))
    return [scene(id, t0, t1, els, theme=theme, src=src, ss=ss, crop=crop, inset=ins,
                  cam=[[t0, 960, 540, 1.0], [t1, 960, 540, 1.03]])]


# =========================== B. PHOTOS & PEOPLE ===========================

def T05_photo_name(id, t0, t1, img, name, role=None, backdrop='photo', src=None, ss=None, crop=None, at=None):
    """Person introduced: framed real photo (pixel reveal) + name label (+ small role). Backdrop: 'photo' = own photo
    blurred, 'video' = blurred clip (src, ss), 'light' / 'slate' = plain theme."""
    b = _beats(t0, t1, 3 if role else 2, at)
    els = [PH(b[0], 960, 470, 345, 430, img), L(b[1], 960, 735, name, size=NAME)]
    if role:
        els.append(L(b[2], 960, 795, role, style='plain', size=26))
    k = {}
    theme = 'dark'
    if backdrop == 'photo': k['bgimg'] = img
    elif backdrop == 'video': k.update(src=src, ss=ss, crop=crop)
    else: theme = backdrop
    return [scene(id, t0, t1, els, theme=theme, cam=[[t0, 960, 540, 1.06], [t1, 960, 540, 1.0]], **k)]


def T06_photo_out(id, t0, t1, img, tag='ОТПАДА', at=None, theme='dark'):
    """Someone loses / is removed: photo gets a red tint, a drawn X and a red tag."""
    b = _beats(t0, t1, 2, at, lead=0.1)
    return [scene(id, t0, t1, [PH(t0, 960, 470, 345, 430, img, rv=0.01, red=b[1]),
                               TAG(b[1], 960, 735, tag, red=b[1], size=TAGS)], theme=theme,
                  cam=[[t0, 960, 540, 1.0], [t1, 960, 540, 1.07]])]


def T07_then_now(id, t0, t1, img_then, img_now, lab_then, lab_now, at=None, gray_then=True):
    """Before / after split: two framed photos with labels."""
    b = _beats(t0, t1, 4, at)
    return [scene(id, t0, t1, [
        PH(b[0], 620, 480, 390, 490, img_then, **({'bw': True} if gray_then else {})), L(b[1], 620, 765, lab_then, size=NAME),
        PH(b[2], 1300, 480, 390, 490, img_now), L(b[3], 1300, 765, lab_now, size=NAME)], theme='light')]


def T08_group_names(id, t0, t1, img, names, at=None, color='#ffffff'):
    """Group photo full screen; handwritten names appear with curved arrows pointing at the people.
    names = [(text, (text_x, text_y), (target_x, target_y)), ...] in 1920x1080 screen coords."""
    b = _beats(t0, t1, len(names), at, lead=0.6)
    els = [PH(t0, 960, 540, 1920, 1080, img, rv=0.01, frame='none')]
    for (txt, (tx, ty), (px, py)), bt in zip(names, b):
        els.append(HAND(bt, tx, ty, txt, size=72, color=color))
        sy = ty + 45 if py > ty else ty - 45
        els.append(AR(bt + 0.25, d=curve((tx, sy), (px, py), 0.18 if px > tx else -0.18), dur=0.5, color=color, wd=5))
    return [scene(id, t0, t1, els, theme='dark', cam=[[t0, 960, 540, 1.0], [t1, 960, 540, 1.06]])]


def T09_postcard_quote(id, t0, t1, img, quote, theme='sunset', rot=-4, at=None):
    """Real photo as a tilted white-border card on a warm background; a real quote handwritten above it."""
    b = _beats(t0, t1, 2, at, lead=0.1)
    return [scene(id, t0, t1, [PH(b[0], 1000, 610, 900, 560, img, frame='card', rot=rot, pop=True),
                               HAND(b[1], 960, 190, quote, size=78, color='#ffffff' if theme == 'sunset' else '#1b1d22')],
                  theme=theme, cam=[[t0, 960, 540, 1.0], [t1, 960, 520, 1.05]])]


def T10_portrait_row(id, t0, t1, people, target, stamp='УВОЛНЕН', at=None, qmark_at=None, theme='slate'):
    """Row of real portraits with names (board, team, cast); one of them gets a stamp (УВОЛНЕН / ОТСТРАНЕН / ПОДАДЕ
    ОСТАВКА). qmark_at = later the photo turns into '?' (replacement unknown)."""
    n = len(people)
    b = _beats(t0, t1, n + 1, at, lead=0.1)
    w, h = (270, 340) if n <= 5 else (220, 280)
    gap = w + 60
    x0 = 960 - gap * (n - 1) / 2
    els = []
    for i, ((img, name), bt) in enumerate(zip(people, b)):
        x = x0 + i * gap
        big = i == target
        k = dict(bw=True)
        if qmark_at and big: k['qmark'] = qmark_at
        els += [PH(bt, x, 500, w * (1.12 if big else 1), h * (1.12 if big else 1), img, **k),
                L(bt + 0.1, x, 500 + h * (0.62 if big else 0.56) + 30, name, size=28)]
    els.append(dict(k='stamp', t=b[n], x=x0 + target * gap, y=500, text=stamp, size=46, rot=-8))
    return [scene(id, t0, t1, els, theme=theme)]


def T11_teams(id, t0, t1, left, right, at=None, theme='slate'):
    """Two sides: a group of real portraits each with a title (СТРАНА А vs СТРАНА Б).
    left/right = (title, [img, img, ...]) - up to 6 each."""
    b = _beats(t0, t1, 4, at, lead=0.1)
    els = []
    W, H = 220, 275
    for side, (title, imgs), bt in ((0, left, b[0]), (1, right, b[2])):
        cx = 540 if side == 0 else 1380
        cols = 3 if len(imgs) > 2 else len(imgs)
        rows = math.ceil(len(imgs) / cols)
        y0 = 540 - (rows - 1) * (H + 30) / 2 - 50
        for i, img in enumerate(imgs):
            r, c = divmod(i, cols)
            els.append(PH(bt + i * 0.08, cx + (c - (cols - 1) / 2) * (W + 25), y0 + r * (H + 30), W, H, img, bw=True, rv=0.3))
        ty = y0 + (rows - 1) * (H + 30) + H / 2 + 75
        els.append(TAG(b[1] if side == 0 else b[3], cx, ty, title, size=42, acc=b[1] if side == 0 else b[3]))
    els.append(LN(b[0], [[960, 200], [960, 880]], color='#3a4a52', wd=3, dur=0.6))
    return [scene(id, t0, t1, els, theme=theme)]


def T12_people_grid(id, t0, t1, n=40, cols=10, word=None, xs=None, hi=None, at=None, theme='slate'):
    """Crowd as icons. xs = indexes that get a red X (lost jobs, victims...), hi = indexes coloured ('acc'/'red'/'grn').
    word = optional short word in the middle (on a dark plate)."""
    b = _beats(t0, t1, 3, at, lead=0.1)
    s, gap, gapy = 60, 120, 140
    rows = math.ceil(n / cols)
    x0, y0 = 960 - (cols - 1) * gap / 2 - s / 2, 540 - (rows - 1) * gapy / 2 - s * 0.6
    p = dict(k='people', t=b[0], x=x0, y=y0, n=n, cols=cols, s=s, gap=gap, gapy=gapy, stagger=0.02, color='#9aa3ab')
    if xs: p['xs'] = [dict(j=xs, t=b[1])]
    if hi: p['hi'] = [dict(j=hi, t=b[1], c='acc')]
    els = [p]
    if word:
        els.append(dict(k='rect', t=b[2], x=960, y=540, w=440, h=190, fill='#131c21', color='#131c21'))
        els.append(dict(k='word', t=b[2], x=960, y=540, text=word, size=120))
    return [scene(id, t0, t1, els, theme=theme, cam=[[t0, 960, 540, 1.0], [t1, 960, 540, 1.06]])]


def T13_people_ring(id, t0, t1, center_img=None, center_text=None, label=None, n=10, at=None, theme='dark', src=None, ss=None, crop=None):
    """Everyone looks at / talks about one thing: ring of people with arrows pointing to a centre (photo or word)."""
    b = _beats(t0, t1, 3, at, lead=0.05)
    els = []
    if center_img: els.append(BADGE(b[0], 960, 540, 140, src=center_img, cover=True))
    else: els.append(BADGE(b[0], 960, 540, 140, text=center_text or '', fill='#6271ff', color='#fff', size=40))
    for i in range(n):
        a = -math.pi / 2 + i * 2 * math.pi / n
        px, py = 960 + 400 * math.cos(a), 540 + 330 * math.sin(a)
        els.append(dict(k='people', t=b[1] + i * 0.04, x=px - 24, y=py - 29, n=1, s=48, color='#c9ccd3'))
        els.append(AR(b[1] + 0.3 + i * 0.05, [[px - 34 * math.cos(a), py - 34 * math.sin(a)], [960 + 175 * math.cos(a), 540 + 175 * math.sin(a)]], dur=0.45, color='#c9ccd3'))
    if label: els.append(L(b[2], 960, 960, label, size=LBL, hud=True))
    k = dict(src=src, ss=ss, crop=crop) if src else {}
    return [scene(id, t0, t1, els, theme=theme, cam=[[t0, 960, 540, 0.92], [t1, 960, 540, 1.0]], **k)]


# =========================== C. DIAGRAMS & LOGIC ===========================

def T14_diagram(id, t0, t1, nodes, links, at=None, theme='light'):
    """Build-up diagram (Fern style). nodes = [dict(x, y, text, img=None)], links = [(i, j, 'arrow'|'line'|'dash')].
    Each node appears on its beat, then the links draw. Camera slowly settles."""
    b = _beats(t0, t1, len(nodes) + 1, at, lead=0.1)
    els = []
    below = {i: [] for i in range(len(nodes))}
    for (i, j, _) in links:
        below[i].append(nodes[j]['y'] > nodes[i]['y'] + 80); below[j].append(nodes[i]['y'] > nodes[j]['y'] + 80)
    for i, (nd, bt) in enumerate(zip(nodes, b)):
        up = any(below[i])          # a link leaves downward -> put the label above the node
        if nd.get('img'):
            els += [PH(bt, nd['x'], nd['y'], 220, 275, nd['img']), L(bt + 0.15, nd['x'], nd['y'] + (-175 if up else 175), nd['text'], size=32)]
        else:
            els += [ND(bt, nd['x'], nd['y'], s=86), L(bt + 0.12, nd['x'], nd['y'] + (-95 if up else 95), nd['text'], size=32)]
    for k_, (i, j, kind) in enumerate(links):
        a, c = nodes[i], nodes[j]
        dx, dy = c['x'] - a['x'], c['y'] - a['y']
        dl = math.hypot(dx, dy) or 1
        ra = 150 if a.get('img') else 60
        rc = 150 if c.get('img') else 60
        p = [[a['x'] + dx / dl * ra, a['y'] + dy / dl * ra], [c['x'] - dx / dl * rc, c['y'] - dy / dl * rc]]
        tt = max(b[max(i, j)] + 0.25, b[-1] if k_ == 0 else b[max(i, j)] + 0.25)
        els.append((AR if kind == 'arrow' else LN)(tt, p, dur=0.5, **({'dash': '10 8'} if kind == 'dash' else {})))
    xs = [n['x'] for n in nodes]; ys = [n['y'] for n in nodes]
    cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    return [scene(id, t0, t1, els, theme=theme, cam=[[t0, nodes[0]['x'] * 0.3 + cx * 0.7, nodes[0]['y'] * 0.3 + cy * 0.7, 1.12], [t1, cx, cy + 20, 1.0]])]


def T15_hub(id, t0, t1, center_img=None, center_text=None, spokes=(), at=None, theme='slate'):
    """One thing connects to many: centre badge (logo / photo) with lines drawing out to points / small badges.
    spokes = [dict(text=..., img=None)] - up to 8."""
    n = len(spokes)
    b = _beats(t0, t1, n + 1, at, lead=0.1)
    els = [BADGE(b[0], 960, 540, 125, src=center_img, text=center_text, size=40)]
    for i, (sp, bt) in enumerate(zip(spokes, b[1:])):
        a = -math.pi / 2 + i * 2 * math.pi / n + 0.3
        px, py = 960 + 560 * math.cos(a), 540 + 340 * math.sin(a)
        els.append(LN(bt, [[960 + 135 * math.cos(a), 540 + 135 * math.sin(a)], [px - 70 * math.cos(a), py - 70 * math.sin(a)]], dur=0.45, color='#c9ccd3', wd=3))
        if sp.get('img'): els.append(BADGE(bt + 0.3, px, py, 62, src=sp['img'], cover=sp.get('cover', False)))
        else: els.append(dict(k='pin', t=bt + 0.3, x=px, y=py))
        if sp.get('text'): els.append(L(bt + 0.4, px, py + 105, sp['text'], size=28))
    return [scene(id, t0, t1, els, theme=theme, cam=[[t0, 960, 540, 1.1], [t1, 960, 540, 1.0]])]


def T16_logo_row(id, t0, t1, logos, at=None, theme='dark'):
    """Players / competitors / platforms: round badges pop in one after another, name under each.
    logos = [dict(img=None, text=None, label='...')] - official logos only, verified."""
    n = len(logos)
    b = _beats(t0, t1, n, at, lead=0.1)
    gap = min(330, 1500 / max(1, n - 1)) if n > 1 else 0
    x0 = 960 - gap * (n - 1) / 2
    els = []
    for i, (lg, bt) in enumerate(zip(logos, b)):
        x = x0 + i * gap
        els += [BADGE(bt, x, 500, 110, src=lg.get('img'), text=lg.get('text'), size=40),
                L(bt + 0.15, x, 680, lg.get('label', ''), size=30)] if lg.get('label') else [BADGE(bt, x, 500, 110, src=lg.get('img'), text=lg.get('text'), size=40)]
    return [scene(id, t0, t1, els, theme=theme)]


def T17_whiteboard(id, t0, t1, title, branches, at=None):
    """Plan / problem sketched by hand on a whiteboard: title in a hand-drawn box, arrows to 2-4 handwritten points."""
    n = len(branches)
    b = _beats(t0, t1, n + 1, at, lead=0.1)
    els = [dict(k='rect', t=b[0], x=960, y=250, w=max(500, len(title) * 34), h=130, color='#1b1d22', wd=4, radius=60, rough=True),
           HAND(b[0], 960, 250, title, size=70)]
    for i, (txt, bt) in enumerate(zip(branches, b[1:])):
        x = 960 + (i - (n - 1) / 2) * min(520, 1500 / max(1, n))
        els.append(AR(bt, d=curve((960 + (x - 960) * 0.25, 330), (x, 560), 0.1 if x < 960 else -0.1), dur=0.5, color='#1b1d22', wd=4, rough=True))
        els.append(HAND(bt + 0.35, x, 650, txt, size=60))
    return [scene(id, t0, t1, els, theme='board', cam=[[t0, 960, 500, 1.05], [t1, 960, 540, 1.0]])]


def T18_chalkboard(id, t0, t1, items, at=None):
    """Simple cause -> effect chain drawn in chalk: A -> B -> C (words or short formulas, e.g. 'ИДЕЯ', '$', '?')."""
    n = len(items)
    b = _beats(t0, t1, n, at, lead=0.1)
    gap = 1300 / max(1, n - 1) if n > 1 else 0
    x0 = 960 - gap * (n - 1) / 2
    els = []
    for i, (txt, bt) in enumerate(zip(items, b)):
        x = x0 + i * gap
        els.append(HAND(bt, x, 520, txt, size=150 if len(txt) <= 4 else 96, color='#eef0e6'))
        if i:
            hw = lambda t_: len(t_) * (150 if len(t_) <= 4 else 96) * 0.3 + 40
            els.append(AR(bt - 0.3, [[x - gap + hw(items[i - 1]), 540], [x - hw(txt), 540]], dur=0.4, color='#eef0e6', wd=6, rough=True))
    return [scene(id, t0, t1, els, theme='chalk')]


# =========================== D. TIME & NUMBERS ===========================

def T19_year(id, t0, t1, to, frm=None, label=None, at=None, theme='dark', bgimg=None):
    """Big year rolls to the target (the jump in time). Optional small label under it."""
    b = _beats(t0, t1, 2, at, lead=0.05)
    els = [dict(k='count', t=b[0], x=960, y=500, to=to, size=260, sep=False, dur=0.9, **{'from': frm if frm is not None else to - 12})]
    if label: els.append(L(b[1], 960, 690, label, style='plain', size=34))
    k = {'bgimg': bgimg} if bgimg else {}
    return [scene(id, t0, t1, els, theme=theme, **k)]


def T20_number(id, t0, t1, value, pre='', suf='', label=None, frm=0, dec=0, at=None, theme='dark', bgimg=None):
    """Big number counts up (money, users, %, km). label = what it is (≤4 words)."""
    b = _beats(t0, t1, 2, at, lead=0.05)
    els = [dict(k='count', t=b[0], x=960, y=500, to=value, pre=pre, suf=suf, dec=dec, size=210, dur=1.4, **{'from': frm})]
    if label: els.append(L(b[1], 960, 680, label, size=LBL))
    k = {'bgimg': bgimg} if bgimg else {}
    return [scene(id, t0, t1, els, theme=theme, **k)]


def T21_timeline(id, t0, t1, items, at=None, lens_at=None):
    """Light timeline: [(year, img or None, name or None)]. Without lens the camera travels along it;
    with lens_at the whole line fits on screen and a magnifier passes over the photos ("look closer...")."""
    n = len(items)
    b = _beats(t0, t1, n, at, lead=0.2, tail=0.8)
    AY = 700
    if lens_at:
        step = min(820, 1400 / max(1, n - 1))
        X = [960 - step * (n - 1) / 2 + i * step for i in range(n)]
    else:
        step = 820
        X = [500 + i * step for i in range(n)]
    els = [LN(t0, [[X[0] - 350, AY], [X[-1] + 350, AY]], dur=1.2, wd=4)]
    for (yr, img, name), x, bt in zip(items, X, b):
        els += [ND(bt, x, AY, s=40), L(bt + 0.1, x, AY + 62, yr, style='plain', size=32)]
        if img: els.append(PH(bt + 0.15, x, 445, 250, 315, img))
        if name: els.append(L(bt + 0.4, x, 640, name, size=30))
    if lens_at:
        els.append(dict(k='lens', t=lens_at, r=190, path=[[lens_at + i * 0.7, x, 445] for i, x in enumerate(X)], out=lens_at + 0.7 * n + 0.3))
        cam = [[t0, 960, 540, 1.08], [t1, 960, 540, 1.0]]
    else:
        cam = [[t0, X[0] + 200, 540, 1.12]] + [[bt + 0.1, x + 150, 530, 1.12] for x, bt in zip(X[1:], b[1:])] + [[t1, X[-1], 520, 1.16]]
    return [scene(id, t0, t1, els, theme='light', cam=cam)]


def T22_days(id, t0, t1, start, end, center, n=5, at=None, theme='slate'):
    """Short span of days between two events: red start tag -> dots -> green end tag, big centre text ('5 ДНИ')."""
    b = _beats(t0, t1, 3, at, lead=0.1)
    x0, x1, y = 520, 1400, 560
    els = [TAG(b[0], x0, y - 70, start, size=30, red=b[0]), LN(b[0] + 0.1, [[x0, y], [x1, y]], dur=1.0, color='#c9ccd3', wd=4)]
    for i in range(n):
        els.append(ND(b[0] + 0.2 + i * 0.15, x0 + (x1 - x0) * i / (n - 1), y, s=26))
    els += [dict(k='word', t=b[1], x=960, y=400, text=center, size=96), TAG(b[2], x1, y - 70, end, size=30, acc=b[2])]
    return [scene(id, t0, t1, els, theme=theme)]


def T23_bars(id, t0, t1, items, title=None, at=None, theme='light'):
    """Compare quantities: bars grow one after another. items = [dict(label, value, suf='', pre='', color=None, text=None)]."""
    n = len(items)
    b = _beats(t0, t1, n + (1 if title else 0), at, lead=0.1)
    bw, gap = 190, 200
    W = n * bw + (n - 1) * gap
    cols = ['#6271ff', '#ff4d4f', '#3ddc84', '#f5a623']
    it = [dict(i, color=i.get('color') or cols[k % 4]) for k, i in enumerate(items)]
    els = [dict(k='bars', t=b[0], x=960 - W / 2, y=820, items=it, bw=bw, gap=gap, h=520, stagger=(b[1] - b[0]) if n > 1 else 0.5, dur=0.9)]
    if title: els.append(L(b[-1], 960, 140, title, size=LBL))
    return [scene(id, t0, t1, els, theme=theme)]


# =========================== E. DOCUMENTS & SOCIAL (proof) ===========================

def T24_article(id, t0, t1, img, hl, w=1100, at=None, yellow=False, theme='light'):
    """Real article screenshot (cropped, no site logo) slides up; marker sweeps over the key line(s).
    hl = [[x, y, w, h], ...] in DISPLAY pixels of the article (image scaled to width w)."""
    b = _beats(t0, t1, len(hl), at, lead=0.5)
    return [scene(id, t0, t1, [dict(k='article', t=t0, x=960, y=110, w=w, src=img, yellow=yellow, hl=[h + [bt] for h, bt in zip(hl, b)])],
                  theme=theme, cam=[[t0, 960, 520, 1.0], [t1, 960, 470, 1.1]])]


def T25_post(id, t0, t1, name, handle, text, avatar=None, hl=None, foot=None, at=None, theme='slate', light=False):
    """Real social post (X / Instagram / Facebook) rebuilt as a clean card; key words get a yellow marker.
    Text must be the REAL post (verified). hl = word indexes."""
    b = _beats(t0, t1, 2, at, lead=0.05)
    hls = [dict(j=hl, t=b[1], c='yel')] if hl else []
    return [scene(id, t0, t1, [dict(k='post', t=b[0], x=960, y=540, w=1150, name=name, handle=handle, text=text, avatar=avatar, foot=foot, light=light, hl=hls)],
                  theme=theme, cam=[[t0, 960, 540, 1.0], [t1, 960, 540, 1.07]])]


def T26_chat(id, t0, t1, msgs, head=None, headav=None, at=None, theme='light'):
    """A real exchange shown as phone messages. msgs = [('r'|'l', text), ...] - right = asker, left = answer."""
    b = _beats(t0, t1, len(msgs) + (1 if head else 0), at, lead=0.1)
    tm = b[1:] if head else b
    h = 165 * len(msgs)
    return [scene(id, t0, t1, [dict(k='chat', t=b[0], x=960, y=540 - h / 2 + 40, w=1100, head=head, headav=headav,
                                    msgs=[dict(side=s, text=tx, t=t) for (s, tx), t in zip(msgs, tm)])], theme=theme)]


def T27_voice(id, t0, t1, avatar, name, quote=None, hl=None, at=None, theme='slate'):
    """A recorded voice / phone call / leaked audio: card with real photo + mic + moving waveform, typed quote under it."""
    b = _beats(t0, t1, 2, at, lead=0.05)
    els = [dict(k='voice', t=b[0], x=960, y=340, avatar=avatar, n=34, stop=t1 - 0.2),
           dict(k='label', t=b[0] + 0.2, x=960, y=190, text=name, style='plain', size=30)]
    if quote:
        els.append(dict(k='quote', t=b[1], x=360, y=520, w=1200, text=quote, size=52, color='#eef0f2', cps=34, hl=[dict(j=hl, t=b[1] + 0.8, c='acc')] if hl else []))
    return [scene(id, t0, t1, els, theme=theme)]


def T28_quote_photo(id, t0, t1, img, quote, author, hl=None, at=None, theme='dark'):
    """A real quote typed word by word next to a big black & white photo of the person who said it."""
    b = _beats(t0, t1, 3, at, lead=0.05)
    return [scene(id, t0, t1, [PH(b[0], 1420, 540, 640, 800, img, bw=True, frame='none', rv=0.4),
                               dict(k='quote', t=b[1], x=170, y=330, w=900, text=f'„{quote}“', size=54, cps=32, hl=[dict(j=hl, t=b[2], c='acc')] if hl else []),
                               L(b[2], 170, 800, author, anchor='l', size=32)], theme=theme,
                  cam=[[t0, 960, 540, 1.0], [t1, 960, 540, 1.05]])]


# =========================== F. PLACES & STRUCTURE ===========================

def T29_map_pin(id, t0, t1, map_key, pin, label, at=None, theme='light'):
    """Country shape (from map.py, stored in meta.maps[map_key]) + pin on the city + label. Camera pushes to the pin."""
    b = _beats(t0, t1, 2, at, lead=0.3)
    px, py = pin
    return [scene(id, t0, t1, [dict(k='map', t=t0, map=map_key, land='#dcdcd6' if theme == 'light' else '#1d2227'),
                               dict(k='pin', t=b[0], x=px, y=py), L(b[1], px, py + 80, label, size=LBL)],
                  theme=theme, cam=[[t0, 960, 540, 1.0], [t1, px * 0.6 + 960 * 0.4, py * 0.6 + 540 * 0.4, 1.6]])]


def T30_chapter(id, t0, t1, num, title, at=None, theme='blue', bgimg=None, src=None, ss=None, crop=None):
    """Chapter card - THE big text of its minute: small tag ('ЧАСТ 2') + the title typing out. Calm, no flashes."""
    b = _beats(t0, t1, 2, at, lead=0.05)
    els = [TAG(b[0], 960, 400, num, size=32, cps=30), dict(k='title', t=b[1], x=960, y=530, text=title, size=84, cps=36)]
    k = {}
    if bgimg: k['bgimg'] = bgimg
    if src: k.update(src=src, ss=ss, crop=crop)
    return [scene(id, t0, t1, els, theme=theme, cam=[[t0, 960, 540, 1.0], [t1, 960, 540, 1.05]], **k)]



# =========================== G. CINEMATIC FLOW (idea from MagnatesMedia - Edison intro, no AI people) ===========================
# The idea: one unbroken story with no hard cuts. A real clip turns out to be a picture in a frame (camera pulls back),
# one word builds letter by letter INSIDE the scene, the mood changes by colour (cold -> warm) through a slow dip to black,
# a visual metaphor of the sentence falls and its closest piece wipes to the next scene, a pile of real proof arrives
# faster and faster, and light particles gather around the main thing. Calm: no flashes, no whooshes.

GRADES = {
    'cold':  dict(filter='saturate(.7) brightness(.8) contrast(1.1)', tint=dict(c='#1d7488', o=.6)),
    'warm':  dict(filter='saturate(.95) brightness(.95) contrast(1.05)', tint=dict(c='#e08a2c', o=.45)),
    'rose':  dict(filter='saturate(.9) brightness(.85) contrast(1.06)', tint=dict(c='#b0283c', o=.35)),
    'none':  dict(filter=None, tint=None),
}


def _grade(g):
    g = GRADES[g or 'none']
    return ({'tint': g['tint']} if g['tint'] else {}), g['filter']


def T31_frame_pullback(id, t0, t1, src, ss, crop=None, word=None, word_at=None, pull_at=None, pull_dur=1.5,
                       frame='wood', theme='den', grade='cold', w=1000, h=562, x=960, y=540, rot=0, els=None, cam=None,
                       word_size=86, fin=0, fout=0):
    """Real clip full screen -> camera pulls back and it is a picture in a frame (wood / tv / card) in a dark room.
    Optional ONE word built letter by letter inside the clip (moves and shrinks with it) - the big text of the minute.
    els = extra elements in the room (e.g. a second frame further right); cam = camera after the pull-back (keep it
    still until pull_at + pull_dur)."""
    k, filt = _grade(grade)
    pa = pull_at if pull_at is not None else t0 + 1.2
    ins = dict(x=x, y=y, w=w, h=h, frame=frame, rot=rot, dur=pull_dur, at=pa, **{'from': 'full'})
    if filt: ins['filter'] = filt
    E = []
    if word:
        E.append(dict(k='letters', t=word_at if word_at is not None else t0 + 0.1, x=w / 2, y=h / 2, text=word,
                      size=word_size, inbox=True, stg=0.07))
    E += els or []
    if fin: k['fin'] = fin
    if fout: k['fout'] = fout
    return [scene(id, t0, t1, E, theme=theme, src=src, ss=ss, crop=crop, inset=ins,
                  cam=cam or [[t0, 960, 540, 1.0], [t1, 960, 540, 1.0]], **k)]


def T32_postcard_map(id, t0, t1, src, ss, map_key, pin, place, tag=None, crop=None, pull_at=None, at=None,
                     grade='warm', theme='sunset', card=(1150, 420, 620, 349), fin=0.5):
    """Same pull-back motif, second time: the clip shrinks into a postcard lying on the map, a line to the pin, place name."""
    b = _beats(t0, t1, 2, at, lead=0.4)
    k, filt = _grade(grade)
    cx, cy, cw, ch = card
    pa = pull_at if pull_at is not None else (t0 + t1) / 2
    ins = dict(x=cx, y=cy, w=cw, h=ch, frame='card', rot=-4, dur=1.2, at=pa, **{'from': 'full'})
    if filt: ins['filter'] = filt
    px, py = pin
    E = [dict(k='map', t=t0, map=map_key, land='rgba(255,244,228,.55)', under=True),
         dict(k='pin', t=pa + 1.0, x=px, y=py),
         LN(pa + 1.0, d=curve((cx - cw / 2 + 40, cy + ch / 2), (px + 20, py - 20), 0.2), wd=4, rough=True, color='#3a2a1c'),
         L(max(b[1], pa + 1.3), px, py + 80, place, size=LBL)]
    if tag:
        E.append(dict(k='label', t=b[0], x=24, y=ch - 30, text=tag, style='tag', size=14, anchor='l', cps=40, inbox=True, out=pa))
    if fin: k['fin'] = fin
    return [scene(id, t0, t1, E, theme=theme, src=src, ss=ss, crop=crop, inset=ins,
                  cam=[[t0, 960, 540, 1.0], [pa + 1.2, 960, 540, 1.0], [t1, 900, 560, 1.06]], **k)]


def T33_fall_wipe(id, t0, t1, n=22, kind='rose', label=None, label_at=None, wipe_at=None, before=None, theme='ember',
                  src=None, ss=None, crop=None, bgimg=None, grade='rose', fall_at=None, seed=7, speed=760):
    """Visual metaphor of the sentence falls (roses / petals - drawn, not AI). The closest one grows over the camera
    and becomes the cut into the next shot (start the next template with wipe_in=True).
    before = elements shown first in the same scene (e.g. a person photo that fades out when the fall starts)."""
    k, _ = _grade(grade)
    fa = fall_at if fall_at is not None else t0
    wa = wipe_at if wipe_at is not None else t1 - 0.55
    E = list(before or [])
    E.append(dict(k='fall', t=fa, n=n, kind=kind, seed=seed, spread=0.6, speed=speed, hud=True))
    if label:
        E.append(L(label_at if label_at is not None else fa + 0.3, 960, 540, label, size=44, hud=True, out=wa))
    E.append(dict(k='rosewipe', t=wa, dur=t1 - wa, x=1300, y=300, s=0.04, hud=True))
    if src: k.update(src=src, ss=ss, crop=crop)
    if bgimg: k['bgimg'] = bgimg
    return [scene(id, t0, t1, E, theme=theme, cam=[[t0, 960, 540, 1.04], [t1, 960, 540, 1.0]], **k)]


def WIPE_IN(t0, dur=0.6):
    """first element of the shot after T33: the covering rose flies away and reveals the new shot."""
    return dict(k='rosewipe', t=t0, dur=dur, dir='out', x2=-300, y2=-250, s=0.05, hud=True)


def T34_proof_stack(id, t0, t1, imgs, at=None, label=None, label_at=None, role=None, role_at=None, theme='ember',
                    grade=None, w=600, h=760, x=960, y=500, wipe_in=False, bokeh=True, accel=0.72, out=None):
    """Pile of real proof (photos / covers / headlines / documents) - each one turns in like a page, every next one
    comes faster (accel = ratio between gaps). Older ones darken under the new one. Label + role at the end."""
    n = len(imgs)
    if at:
        T = list(at)
    else:
        g = [accel ** i for i in range(n - 1)]
        span = (t1 - 0.9) - (t0 + 0.1)
        T = [t0 + 0.1]
        for gi in g:
            T.append(round(T[-1] + span * gi / sum(g), 3))
    k = {}
    if grade:
        k.update(_grade(grade)[0])
    E = [WIPE_IN(t0)] if wipe_in else []
    if bokeh:
        E.insert(0, dict(k='bokeh', t=t0, n=34, seed=11))
    E.append(dict(k='stack', t=t0, x=x, y=y, w=w, h=h, items=[dict(src=s, t=t) for s, t in zip(imgs, T)], out=out, settle=True))
    if label:
        E.append(L(label_at if label_at is not None else T[0] + 0.5, x, y + h / 2 + 70, label, size=NAME))
    if role:
        E.append(L(role_at if role_at is not None else T[-1] + 0.2, x, y + h / 2 + 128, role, style='plain', size=28))
    return [scene(id, t0, t1, E, theme=theme, cam=[[t0, 960, 540, 1.06], [t1, 960, 540, 1.0]], **k)]


def T35_gather(id, t0, t1, img, name, role=None, at=None, theme='ember', grade=None, prev=None, w=420, h=525, shift=840):
    """Ending beat: warm light particles drift, then gather around the main person / object (the 'theme' moment).
    prev = dict(src, x, y, w, h) - the card left on screen by the previous shot, drawn at the same place, so the camera
    simply travels right from it to the new person (continuity, no cut feeling)."""
    b = _beats(t0, t1, 3 if role else 2, at, lead=0.15)
    k = _grade(grade)[0] if grade else {}
    px, py = 960 + shift, 490
    E = [dict(k='bokeh', t=t0, n=46, seed=21, gather=dict(t=b[0], dur=1.3, x=px, y=py, r=330, ry=0.85))]
    if prev:
        E.append(dict(k='photo', t=t0, x=prev.get('x', 960), y=prev.get('y', 470), w=prev['w'], h=prev['h'], src=prev['src'],
                      frame='card', rv=0.01, fade=0.01, gray=b[0]))
    E += [PH(b[0], px, py, w, h, img, frame='card', rot=2, pop=True), L(b[1], px, py + h / 2 + 70, name, size=NAME)]
    if role:
        E.append(L(b[2], px, py + h / 2 + 128, role, style='plain', size=28))
    return [scene(id, t0, t1, E, theme=theme, cam=[[t0, 960, 540, 1.0], [b[0] + 0.5, px - 80, 540, 1.0], [t1, px - 60, 530, 1.05]], **k)]


# =========================== save ===========================

def save(shots, duration, maps=None, path='shots.json'):
    """Sort, check (back to back, no separator dots, ≤5 s clips), write shots.json."""
    shots = sorted(shots, key=lambda s: s['t0'])
    assert abs(shots[0]['t0']) < 1e-6, 'first shot must start at 0'
    for a, b in zip(shots, shots[1:]):
        assert abs(a['t1'] - b['t0']) < 1e-6, f"gap/overlap: {a['id']} {a['t1']} -> {b['id']} {b['t0']}"
    assert abs(shots[-1]['t1'] - duration) < 0.05, f"last shot ends {shots[-1]['t1']} != duration {duration}"
    big = 0
    for s in shots:
        if s.get('src') and s['type'] == 'clip':
            assert s['t1'] - s['t0'] <= 5.0, f"{s['id']}: clip longer than 5 s"
        for e in s.get('els', []):
            for key in ('text', 'name'):
                assert '·' not in str(e.get(key, '')) and '•' not in str(e.get(key, '')), f"{s['id']}: no separator dots"
            if e.get('k') in ('title', 'word', 'letters'): big += 1
    mins = max(1.0, duration / 60)
    if big > math.ceil(mins) + 1:
        print(f'WARNING: {big} big texts in {duration:.0f} s - the rule is about one per minute')
    json.dump(dict(meta=dict(duration=duration, maps=maps or {}), blurs={}, shots=shots), open(path, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(len(shots), 'shots;', 'video seconds:', round(sum(s['t1'] - s['t0'] for s in shots if s['type'] == 'clip'), 1), 'of', duration)
