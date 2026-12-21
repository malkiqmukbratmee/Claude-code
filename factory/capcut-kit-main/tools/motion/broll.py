"""broll.py - find SHORT, EXACT b-roll excerpts on YouTube for spoken words (agent tool, terse output).

  search "<query>" [--n 8] [--raw]                    ranked videos: id | m:ss | channel | title | age | flags
  find <id> "<keywords>" [--max 12] [--asr --from S --to E --lang bg]   where the keywords are SPOKEN (subs; no video)
  probe <id> --at <sec> [--span 20] [--out DIR]       360p section -> cuts, shots, contact sheet, logo crop
  fetch <id> <ss> <dur> --out <clips> [--crop x,y,w,h|auto|none] [--desc "..."] [--kw "..."]
  lib "<keywords>"                                    search the reusable library first
  clean                                               move broll_library/tmp/* to the Recycle Bin

Run:  uv run --quiet --with numpy python broll.py <cmd> ...
"""
import sys, os, re, json, math, time, shutil, subprocess, urllib.request, urllib.parse, argparse, glob

sys.stdout.reconfigure(encoding='utf-8')
sys.stderr.reconfigure(encoding='utf-8')

LIB = r'C:\Users\Ink\Desktop\za edit\broll_library'
TMP = os.path.join(LIB, 'tmp')
INDEX = os.path.join(LIB, 'index.tsv')
COLS = ['id', 'ss', 'dur', 'crop', 'kw', 'file', 'desc', 'added']
TOOLS = os.path.join(os.path.expanduser('~'), '.youtube-motion-intro', 'venv', 'Scripts')
VPY = os.path.join(TOOLS, 'python.exe')        # yt-dlp.exe is blocked by Windows App Control -> python -m yt_dlp
DENO = os.path.join(TOOLS, 'deno.exe')
FONT = 'C\\:/Windows/Fonts/arialbd.ttf'
UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36'
MAXDUR = 5.0


def die(msg):
    print(msg); sys.exit(1)


def ytdlp(args, capture=False):
    py = VPY if os.path.exists(VPY) else sys.executable
    cmd = [py, '-m', 'yt_dlp', '--no-warnings', '--quiet', '--no-progress']
    if os.path.exists(DENO):
        cmd += ['--js-runtimes', f'deno:{DENO}']
    r = subprocess.run(cmd + args, capture_output=True, text=True, encoding='utf-8', errors='replace')
    if r.returncode and not capture:
        print('yt-dlp error:', (r.stderr or '').strip().splitlines()[-1:] or r.returncode)
    return r


def ff(args, **kw):
    return subprocess.run(['ffmpeg', '-hide_banner', '-nostdin', '-y'] + args, capture_output=True, **kw)


def url(i):
    return i if i.startswith('http') else f'https://www.youtube.com/watch?v={i}'


def recycle(paths):
    paths = [p for p in paths if os.path.exists(p)]
    if not paths:
        return 0
    lst = ','.join("'" + p.replace("'", "''") + "'" for p in paths)
    ps = ("Add-Type -AssemblyName Microsoft.VisualBasic; foreach($p in @(" + lst + ")){"
          "if(Test-Path -LiteralPath $p -PathType Container){[Microsoft.VisualBasic.FileIO.FileSystem]::DeleteDirectory($p,'OnlyErrorDialogs','SendToRecycleBin')}"
          "else{[Microsoft.VisualBasic.FileIO.FileSystem]::DeleteFile($p,'OnlyErrorDialogs','SendToRecycleBin')}}")
    subprocess.run(['powershell', '-NoProfile', '-NonInteractive', '-Command', ps], capture_output=True)
    return len(paths)


def tmp_housekeeping():
    os.makedirs(TMP, exist_ok=True)
    old = [p for p in glob.glob(os.path.join(TMP, '*')) if time.time() - os.path.getmtime(p) > 24 * 3600]
    recycle(old)


# ---------------- text matching (Cyrillic-aware, stem-tolerant) ----------------
TR = dict(zip('абвгдезийклмнопрстуфхц', 'abvgdeziiklmnoprstufhc'))
TR.update({'ж': 'zh', 'ч': 'ch', 'ш': 'sh', 'щ': 'sht', 'ъ': 'a', 'ь': '', 'ю': 'yu', 'я': 'ya', 'ё': 'e', 'э': 'e', 'ы': 'i'})
LAT2CYR = [('sht', 'щ'), ('zh', 'ж'), ('ch', 'ч'), ('sh', 'ш'), ('yu', 'ю'), ('ya', 'я'), ('ts', 'ц')] + \
          list(zip('abvgdeziyklmnoprstufhcjwqx', 'абвгдезийклмнопрстуфхцжвкх'))


def norm(s):
    return re.sub(r'[^\w]+', ' ', s.lower().replace('ё', 'е')).strip()


def translit(w):
    if re.search('[а-я]', w):
        return ''.join(TR.get(c, c) for c in w)
    out = w
    for a, b in LAT2CYR:
        out = out.replace(a, b)
    return out


def stems(text):
    """'Кубрат Пулев' -> [{'кубра','kubra'}, {'пулев','pulev'}]"""
    res = []
    for w in norm(text).split():
        st = {w[:5]}
        t = translit(w)
        if t and t != w:
            st.add(t[:5])
        res.append(st)
    return res


def word_hit(word, stemset):
    return any(word.startswith(s) for s in stemset)


# ---------------- search ----------------
OFFICIAL = ['btv', 'бтв', 'nova', 'нова тв', 'бнт', 'bnt', 'news', 'новини', 'bulgaria on air', 'tv+', 'tv1', ' tv', 'тв ',
            'тв', 'телевизия', 'dnevnik', 'mediapool', 'offnews', 'blitz', 'sportal', 'gong', 'diema', 'max sport', 'ринг',
            'ring', 'пфк', 'фк ', 'fc ', 'cska', 'цска', 'levski', 'левски', 'ludogorets', 'лудогорец', 'efbet', 'uefa',
            'fifa', 'бфс', 'bfunion', 'champions league', 'ufc', 'one championship', 'bellator', 'pfl', 'dazn', 'matchroom',
            'top rank', 'queensberry', 'espn', 'sky sports', 'tnt sports', 'bt sport', 'payner', 'пайнер', 'planeta',
            'планета', 'ara music', 'арамюзик', 'sunrise', 'official', 'vevo', 'parliament', 'парламент', 'народно събрание',
            'president', 'президент', 'government', 'правителство', 'reuters', 'associated press', 'euronews', 'bbc',
            'cnn', 'al jazeera', 'bloomberg', 'top gear', 'carwow', 'formula 1', 'olympics']
BAD = re.compile(r'(compilation|компилация|reaction|реакция|reacts?\b|реагира|\btop ?\d{1,2}\b|\bтоп ?\d{1,2}\b|best of|'
                 r'\bmix\b|\bмикс\b|\bai\b|\(ai\)|a\.i\.|tribute|fan ?made|fanmade|\bedit\b|#shorts?|karaoke|караоке|lyrics?|'
                 r'с текст|\bcover\b|кавър|\b8d\b|slowed|sped up|nightcore|remix|ремикс|\bmeme|\bмеме|ps5|fifa 2\d|ea fc|'
                 r'gameplay|simulation|симулация|tiktok|тикток|vlog|влог)', re.I)


def yt_search_page(q, sp='EgIQAQ%3D%3D'):
    u = 'https://www.youtube.com/results?' + urllib.parse.urlencode({'search_query': q, 'hl': 'en', 'gl': 'BG'}) + '&sp=' + sp
    h = urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': UA, 'Accept-Language': 'en'}), timeout=20).read().decode('utf-8')
    m = re.search(r'var ytInitialData = (\{.*?\});</script>', h)
    data = json.loads(m.group(1))
    out = []

    def walk(o):
        if isinstance(o, dict):
            if 'videoRenderer' in o:
                out.append(o['videoRenderer']); return
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk(data)
    res = []
    for v in out:
        txt = lambda k: (v.get(k) or {}).get('simpleText') or ''.join(r.get('text', '') for r in (v.get(k) or {}).get('runs', []))
        ln = txt('lengthText')
        secs = None
        if ln:
            p = [int(x) for x in ln.split(':')]
            secs = sum(x * 60 ** i for i, x in enumerate(reversed(p)))
        badges = [b.get('metadataBadgeRenderer', {}).get('style', '') for b in v.get('ownerBadges', [])]
        vb = ' '.join(b.get('metadataBadgeRenderer', {}).get('label', '') for b in v.get('badges', []))
        res.append(dict(id=v['videoId'], dur=secs, title=txt('title'), channel=txt('ownerText') or txt('longBylineText'),
                        age=txt('publishedTimeText').replace(' ago', ''), verified='VERIFIED' in ' '.join(badges),
                        artist='ARTIST' in ' '.join(badges), cc='CC' in vb, live=bool(v.get('badges')) and 'LIVE' in vb.upper()))
    return res


def yt_search_flat(q, n):
    r = ytdlp(['--flat-playlist', '-J', f'ytsearch{n}:{q}'], capture=True)
    d = json.loads(r.stdout)
    return [dict(id=e['id'], dur=e.get('duration'), title=e.get('title') or '', channel=e.get('channel') or '', age='',
                 verified=bool(e.get('channel_is_verified')), artist=False, cc=False, live=False) for e in d.get('entries', [])]


def cmd_search(a):
    try:
        res = yt_search_page(a.query)
    except Exception:
        res = []
    if not res:  # layout change / consent page -> yt-dlp flat search (no age, no badges)
        res = yt_search_flat(a.query, 25)
    qst = [st for st, w in zip(stems(a.query), norm(a.query).split()) if len(w) >= 3]
    kept, drop = [], 0
    for i, v in enumerate(res):
        t, c = v['title'], v['channel']
        if not a.raw and (v['dur'] is None or v['dur'] < 60 or v['dur'] > 3 * 3600 or v['live'] or BAD.search(t) or BAD.search(c)):
            drop += 1; continue
        cl = ' ' + c.lower() + ' '
        sc = min(4, 2 * v['verified'] + 2 * v['artist'] + 2 * any(o in cl for o in OFFICIAL))
        tw = norm(t + ' ' + c).split()
        rel = sum(1 for st in qst if any(word_hit(w, st) for w in tw))
        sc += 2.5 * rel - (3 if rel == 0 else 0)
        sc -= i * 0.05  # keep YouTube relevance as tie-break
        v['sc'] = sc; kept.append(v)
    kept.sort(key=lambda v: -v['sc'])
    if not kept:
        print(f'NO RESULTS (filtered {drop}) -> try other words, or use a motion graphic'); return
    for v in kept[:a.n]:
        d = v['dur'] or 0
        dur = f'{d // 3600}:{d % 3600 // 60:02d}:{d % 60:02d}' if d >= 3600 else f'{d // 60}:{d % 60:02d}'
        fl = ''.join(f for f, ok in (('V', v['verified']), ('A', v['artist']), ('cc', v['cc'])) if ok)
        print(f"{v['id']} | {dur} | {v['channel'][:28]} | {v['title'][:80]} | {v['age']}" + (f' | {fl}' if fl else ''))
    print(f'(filtered {drop}; V=verified A=artist cc=manual subs)')


# ---------------- info / subtitles ----------------
def get_info(vid, fresh=False):
    p = os.path.join(TMP, f'info_{vid}.json')
    if not fresh and os.path.exists(p) and time.time() - os.path.getmtime(p) < 4 * 3600:
        return json.load(open(p, encoding='utf-8')), p
    r = ytdlp(['-J', '--skip-download', url(vid)], capture=True)
    if r.returncode or not r.stdout.strip():
        die('ERROR info: ' + ((r.stderr or '').strip().splitlines() or ['?'])[-1][:200])
    info = json.loads(r.stdout)
    with open(p, 'w', encoding='utf-8') as f:
        f.write(r.stdout)
    return info, p


def pick_track(info):
    subs, auto = info.get('subtitles') or {}, info.get('automatic_captions') or {}
    orig = [k[:-5] for k in auto if k.endswith('-orig')]
    order = [('manual', subs, 'bg'), ('auto', auto, 'bg-orig'), ('manual', subs, 'en'), ('auto', auto, 'en-orig')]
    order += [('auto', auto, o + '-orig') for o in orig]
    order += [('auto', auto, 'bg'), ('auto', auto, 'en')]
    order += [('manual', subs, k) for k in subs if k != 'live_chat']
    for kind, d, lang in order:
        if lang in d:
            fm = {f.get('ext'): f.get('url') for f in d[lang]}
            if fm.get('json3'):
                return kind, lang, 'json3', fm['json3']
            if fm.get('vtt'):
                return kind, lang, 'vtt', fm['vtt']
    return None


def load_words(fmt, txt):
    """-> list of (sec, word) in spoken order"""
    words = []
    if fmt == 'json3':
        for ev in json.loads(txt).get('events', []):
            segs = ev.get('segs')
            if not segs:
                continue
            t0, dd = ev.get('tStartMs', 0), ev.get('dDurationMs', 0)
            if len(segs) == 1 and ' ' in segs[0].get('utf8', '').strip():  # whole line, spread words over duration
                ws = segs[0]['utf8'].split()
                for k, w in enumerate(ws):
                    words.append(((t0 + dd * k / max(1, len(ws))) / 1000, w))
            else:
                for s in segs:
                    for w in s.get('utf8', '').split():
                        words.append(((t0 + s.get('tOffsetMs', 0)) / 1000, w))
    else:
        cur = None
        for line in txt.splitlines():
            m = re.match(r'(\d+):(\d+):([\d.]+) --> ', line)
            if m:
                cur = int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3]); continue
            if cur is not None and line.strip() and '-->' not in line:
                clean = re.sub(r'<[^>]+>', '', line)
                for w in clean.split():
                    words.append((cur, w))
    words.sort(key=lambda x: x[0])
    # rolling auto-captions repeat words: drop exact consecutive duplicates
    ded = []
    for t, w in words:
        if ded and ded[-1][1] == w and t - ded[-1][0] < 3:
            continue
        ded.append((t, w))
    return ded


WHISPER = r"""
import sys, subprocess, numpy as np
from faster_whisper import WhisperModel
pcm = subprocess.run(['ffmpeg', '-v', 'error', '-i', sys.argv[1], '-f', 's16le', '-ac', '1', '-ar', '16000', '-'], capture_output=True).stdout
aud = np.frombuffer(pcm, np.int16).astype(np.float32) / 32768
m = WhisperModel(sys.argv[2], device='cpu', compute_type='int8', cpu_threads=8)
segs, _ = m.transcribe(aud, language=sys.argv[3], beam_size=1, word_timestamps=True, vad_filter=True)
off = float(sys.argv[4])
for sg in segs:
    for w in sg.words or []:
        print(f'{w.start + off:.2f}	{w.word.strip()}', flush=True)
"""


def asr_words(vid, frm, to, lang):
    """audio-only section -> faster-whisper (CPU, cached 'medium' model) -> [(sec, word)]"""
    _, ip = get_info(vid)
    au = os.path.join(TMP, 'asr.m4a')
    r = ytdlp(['--load-info-json', ip, '-f', 'ba[ext=m4a]/ba', '--download-sections', f'*{frm:.1f}-{to:.1f}',
               '--force-overwrites', '-o', au], capture=True)
    if not os.path.exists(au):
        die('ERROR audio download')
    r = subprocess.run([VPY, '-c', WHISPER, au, os.environ.get('BROLL_WHISPER', 'medium'), lang, str(frm)],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    out = []
    for ln in r.stdout.splitlines():
        t, _, w = ln.partition('	')
        if w:
            out.append((float(t), w))
    if not out and r.returncode:
        die('ERROR asr: ' + (r.stderr.strip().splitlines() or ['?'])[-1][:200])
    return out


def mmss(t):
    t = int(t); return f'{t // 60}:{t % 60:02d}' if t < 3600 else f'{t // 3600}:{t % 3600 // 60:02d}:{t % 60:02d}'


def cmd_find(a):
    t0 = time.time()
    info, _ = get_info(a.id)
    kws = a.keywords.split()
    st = stems(a.keywords)
    print(f"{a.id} | {mmss(info.get('duration') or 0)} | {(info.get('channel') or '')[:28]} | {(info.get('title') or '')[:70]}")
    for ch in info.get('chapters') or []:
        if any(word_hit(w, s) for s in st for w in norm(ch.get('title', '')).split()):
            print(f"chapter {mmss(ch['start_time'])}-{mmss(ch['end_time'])} ({ch['start_time']:.0f}s) {ch['title'][:60]}")
    tr = pick_track(info)
    dur = info.get('duration') or 0
    cyr = bool(re.search('[а-яА-Я]', info.get('title') or ''))
    bad = None
    if not tr:
        bad = 'no subtitles'
    elif tr[0] == 'auto' and cyr and tr[1].split('-')[0] not in ('bg', 'ru', 'uk', 'mk', 'sr'):
        bad = f'auto subs detected as "{tr[1]}" for a Cyrillic title (garbage)'
    if a.asr or bad:
        frm, to = a.frm or 0, a.to or dur
        if not a.asr and to - frm > 600:
            print(f'{bad.upper()} -> run again with --asr --from S --to E (<=10 min, ~1/2 realtime) or pick another video'); return
        if bad:
            print(f'{bad} -> local ASR {frm:.0f}-{to:.0f}s')
        words, kind, lang = asr_words(a.id, frm, to, a.lang), 'whisper', a.lang
    else:
        kind, lang, fmt, u = tr
        try:
            txt = urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': UA}), timeout=30).read().decode('utf-8')
        except Exception as e:
            r = ytdlp(['--skip-download', '--write-subs' if kind == 'manual' else '--write-auto-subs', '--sub-langs', lang,
                       '--sub-format', fmt, '-o', os.path.join(TMP, 'sub_%(id)s.%(ext)s'), url(a.id)], capture=True)
            fs = glob.glob(os.path.join(TMP, f'sub_{a.id}*.{fmt}'))
            if not fs:
                die(f'ERROR subtitles {lang}: {e}')
            txt = open(fs[0], encoding='utf-8').read(); recycle(fs)
        words = load_words(fmt, txt)
    hits = []
    for t, w in words:
        nw = norm(w)
        for k, s in enumerate(st):
            if any(word_hit(x, s) for x in nw.split()):
                hits.append((t, k))
    print(f'subs: {kind} {lang} ({len(words)} words)')
    if not hits:
        print(f'NO MATCH for "{a.keywords}" -> not spoken here; other video or motion graphic'); return
    # cluster hits within 6 s
    cl = []
    for t, k in hits:
        if cl and t - cl[-1]['t1'] <= 6:
            cl[-1]['t1'] = t; cl[-1]['k'].add(k)
        else:
            cl.append({'t0': t, 't1': t, 'k': {k}})
    best = sorted(cl, key=lambda c: (-len(c['k']), c['t0']))[:a.max]
    best.sort(key=lambda c: c['t0'])
    print(f'{len(hits)} hits, {len(cl)} places (all {len(st)} words in {sum(len(c["k"]) == len(st) for c in cl)}):')
    for c in best:
        ctx = ' '.join(w for t, w in words if c['t0'] - 2.5 <= t <= c['t1'] + 2.5)
        kk = ','.join(kws[k] for k in sorted(c['k']))
        print(f"{c['t0']:.1f}s {mmss(c['t0'])} [{kk}] {ctx[:110]}")
    print(f'({time.time() - t0:.0f}s) next: probe {a.id} --at <sec>')


# ---------------- probe ----------------
def read_gray(path, w=384, h=216, fps=4):
    import numpy as np
    r = subprocess.run(['ffmpeg', '-v', 'error', '-i', path, '-vf', f'fps={fps},scale={w}:{h},format=gray',
                        '-f', 'rawvideo', '-'], capture_output=True)
    a = np.frombuffer(r.stdout, np.uint8)
    n = a.size // (w * h)
    return a[:n * w * h].reshape(n, h, w).astype(np.float32)


def detect_logo(F, src_aspect=16 / 9):
    """F: (T,H,W) gray frames. -> (crop or None, boxes, note). boxes normalised [x0,y0,x1,y1]."""
    import numpy as np
    T, H, W = F.shape
    M, S = F.mean(0), F.std(0)
    # letterbox / pillarbox: dark and static rows/cols
    rowdark = (M.mean(1) < 18) & (S.mean(1) < 4)
    coldark = (M.mean(0) < 18) & (S.mean(0) < 4)
    def span(b):
        idx = np.where(~b)[0]
        return (idx[0], idx[-1] + 1) if len(idx) else (0, len(b))
    y0, y1 = span(rowdark); x0, x1 = span(coldark)
    content = [x0 / W, y0 / H, x1 / W, y1 / H]
    note = ''
    if T < 4:
        return None, [], 'too few frames'
    inner = S[y0:y1, x0:x1]
    med = float(np.median(inner))
    gx = np.abs(np.diff(M, axis=1, prepend=M[:, :1])); gy = np.abs(np.diff(M, axis=0, prepend=M[:1]))
    E = gx + gy
    if med < 5:
        note = 'static footage: logo detection weak, check sheet'
    sthr = max(2.5, min(8.0, med * 0.25))
    mask = (S < sthr) & (E > 18)
    if med >= 12:  # sharp in the MEAN image although the picture moves = overlay (scoreboards, semi-transparent bugs)
        mask |= (E > 40) & (S < 0.6 * med)
    mask[:y0] = mask[y1:] = False; mask[:, :x0] = mask[:, x1:] = False
    # 8x8 cells
    cs = 8
    gh, gw = H // cs, W // cs
    cell = mask[:gh * cs, :gw * cs].reshape(gh, cs, gw, cs).mean((1, 3)) > 0.10
    # weak: corner patches much calmer than the picture (blurred-out bugs, flat logos) - only with real motion
    if med >= 12:
        Sg = S[:gh * cs, :gw * cs].reshape(gh, cs, gw, cs).mean((1, 3))
        Mg = M[:gh * cs, :gw * cs].reshape(gh, cs, gw, cs).mean((1, 3))
        yy, xx = np.mgrid[0:gh, 0:gw]
        corner = ((xx < gw * 0.25) | (xx >= gw * 0.75)) & ((yy < gh * 0.25) | (yy >= gh * 0.75))
        cy0, cy1, cx0, cx1 = y0 // cs, -(-y1 // cs), x0 // cs, -(-x1 // cs)
        inside = (yy >= cy0) & (yy < cy1) & (xx >= cx0) & (xx < cx1)
        weak = corner & inside & (Sg < 0.45 * med) & (Mg > 25) & ~cell
    else:
        weak = np.zeros_like(cell)
    boxes = cell_boxes(cell, 2) + cell_boxes(weak, 3)  # separate: a calm patch must not glue a bug to a band
    area = sum((b[2] - b[0]) * (b[3] - b[1]) for b in boxes)
    if area > 0.30:
        return None, boxes, 'static background (not only logos): no reliable crop, check sheet'
    # biggest 16:9 crop inside content, avoiding boxes, side >= 0.7
    k = (16 / 9) / src_aspect  # w_n = h_n * k
    best = None
    s = 1.0
    while s >= 0.699 and best is None:
        h, w = s, s * k
        if w <= content[2] - content[0] + 1e-6 and h <= content[3] - content[1] + 1e-6 and w >= 0.7:
            cands = []
            xs = np.arange(content[0], content[2] - w + 1e-6, 0.01)
            ys = np.arange(content[1], content[3] - h + 1e-6, 0.01)
            for X in xs:
                for Y in ys:
                    if all(X >= b[2] or X + w <= b[0] or Y >= b[3] or Y + h <= b[1] for b in boxes):
                        ccx, ccy = (content[0] + content[2]) / 2, (content[1] + content[3]) / 2
                        cands.append(((X + w / 2 - ccx) ** 2 + (Y + h / 2 - ccy) ** 2, X, Y))
            if cands:
                _, X, Y = min(cands)
                best = [round(float(X), 3), round(float(Y), 3), round(w, 3), round(h, 3)]
        s -= 0.01
    if best is None:
        return None, boxes, 'no 16:9 crop >=0.7 avoids all logos -> other shot or blurs'
    if best == [0.0, 0.0, 1.0, 1.0]:
        best = None
    return best, boxes, note


def cell_boxes(cell, min_cells):
    """connected groups of flagged cells (letters merged horizontally) -> normalised boxes, centre ignored"""
    import numpy as np
    gh, gw = cell.shape
    d = cell.copy()
    d[:, 1:] |= cell[:, :-1]; d[:, :-1] |= cell[:, 1:]
    seen = np.zeros_like(d)
    boxes = []
    for i in range(gh):
        for j in range(gw):
            if not d[i, j] or seen[i, j]:
                continue
            st, comp = [(i, j)], []
            seen[i, j] = True
            while st:
                y, x = st.pop(); comp.append((y, x))
                for dy in (-1, 0, 1):
                    for dx in (-1, 0, 1):
                        yy, xx = y + dy, x + dx
                        if 0 <= yy < gh and 0 <= xx < gw and d[yy, xx] and not seen[yy, xx]:
                            seen[yy, xx] = True; st.append((yy, xx))
            core = [c for c in comp if cell[c]]
            if len(core) < min_cells:
                continue
            ys, xs = [c[0] for c in core], [c[1] for c in core]
            b = [max(0, min(xs) / gw - .01), max(0, min(ys) / gh - .01), min(1, (max(xs) + 1) / gw + .01), min(1, (max(ys) + 1) / gh + .01)]
            cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
            if not (0.3 < cx < 0.7 and 0.3 < cy < 0.7):
                boxes.append(b)
    return boxes


def scene_cuts(path, thr=0.3):
    r = subprocess.run(['ffmpeg', '-hide_banner', '-nostdin', '-i', path, '-vf', f"select='gt(scene,{thr})',showinfo",
                        '-an', '-f', 'null', '-'], capture_output=True, text=True, encoding='utf-8', errors='replace')
    return [float(m) for m in re.findall(r'pts_time:([\d.]+)', r.stderr)]


def soft_cuts(F4, fps=4):
    """dissolves / fades from 4-fps gray frames: local peaks of the 0.5 s frame difference"""
    import numpy as np
    if len(F4) < 12:
        return []
    d = np.abs(F4[2:] - F4[:-2]).mean((1, 2))
    out = []
    for k in range(len(d)):
        w = d[max(0, k - 3):k + 4]
        if d[k] < 25 or d[k] < w.max():
            continue
        b, a = d[max(0, k - 8):max(0, k - 3)], d[k + 4:k + 9]
        ref = max(np.median(b) if len(b) else 0, np.median(a) if len(a) else 0)
        if d[k] >= 1.35 * ref and d[k] - ref > 15:
            out.append((k + 1) / fps)
    return out


def probe_dur(path):
    r = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration:stream=width,height', '-of', 'json', path],
                       capture_output=True, text=True)
    d = json.loads(r.stdout)
    st = [s for s in d.get('streams', []) if s.get('width')]
    return float(d['format']['duration']), (st[0]['width'], st[0]['height']) if st else (16, 9)


def section(vid, a, b, fmt, out, oargs, fresh=False):
    _, ip = get_info(vid, fresh)
    args = ['--load-info-json', ip, '-f', fmt, '--download-sections', f'*{a:.2f}-{b:.2f}', '--force-keyframes-at-cuts',
            '--force-overwrites', '--merge-output-format', 'mp4', '--downloader-args', f'ffmpeg_o:{oargs}', '-o', out]
    r = ytdlp(args, capture=True)
    if (r.returncode or not os.path.exists(out)) and not fresh:  # stale stream URLs -> fresh info
        return section(vid, a, b, fmt, out, oargs, True)
    if r.returncode or not os.path.exists(out):
        die('ERROR download: ' + ((r.stderr or '').strip().splitlines() or ['?'])[-1][:200])
    return out


def fmt_crop(c):
    return ','.join(f'{v:g}' for v in c) if c else 'none'


def cmd_probe(a):
    t0 = time.time()
    out_dir = a.out or TMP
    os.makedirs(out_dir, exist_ok=True)
    A = max(0.0, a.at - a.span / 2); B = A + a.span
    clip = os.path.join(TMP, 'probe.mp4')
    section(a.id, A, B, 'bv*[height<=360][ext=mp4]/bv*[height<=360]/b[height<=360]', clip,
            '-an -c:v libx264 -preset ultrafast -crf 26 -threads 4')
    td = time.time() - t0
    dur, (vw, vh) = probe_dur(clip)
    cuts = scene_cuts(clip, 0.25)
    F = read_gray(clip)
    soft = [c for c in soft_cuts(F) if all(abs(c - h) > 0.8 for h in cuts)]
    crop, boxes, note = detect_logo(F, vw / vh)
    # shots
    bnd = [0.0] + sorted(c for c in cuts + soft if 0.2 < c < dur - 0.2) + [dur]
    shots = [(A + bnd[i], A + bnd[i + 1]) for i in range(len(bnd) - 1) if bnd[i + 1] - bnd[i] > 0.3]
    # contact sheet with crop box and absolute-second labels
    fps = min(2.0, 60 / max(dur, 1))
    n = max(1, int(math.ceil(dur * fps)))
    cols = 8; rows = int(math.ceil(n / cols))
    vf = []
    if crop:
        x, y, w, h = crop
        vf.append(f'drawbox=x=iw*{x}:y=ih*{y}:w=iw*{w}:h=ih*{h}:color=yellow@0.9:t=3')
    lab = f"%{{eif\\:floor(t+{A:.2f})\\:d}}.%{{eif\\:mod(floor((t+{A:.2f})*10)\\,10)\\:d}}"
    vf += [f'fps={fps:g}', 'scale=240:-2',
           f"drawtext=fontfile='{FONT}':text='{lab}':x=4:y=4:fontsize=18:fontcolor=white:box=1:boxcolor=black@0.6:boxborderw=2",
           f'tile={cols}x{rows}:padding=2']
    sheet = os.path.join(out_dir, f'cs_{a.id}_{a.at:g}.jpg')
    r = ff(['-i', clip, '-vf', ','.join(vf), '-frames:v', '1', '-q:v', '5', sheet])
    if r.returncode:
        print('sheet error:', r.stderr.decode(errors='replace').strip().splitlines()[-1:])
    json.dump({'A': A, 'B': B, 'crop': crop, 'boxes': boxes, 'note': note},
              open(os.path.join(TMP, f'probe_{a.id}.json'), 'w'))
    allc = sorted([(c, '') for c in cuts] + [(c, '~') for c in soft])
    print(f'section {A:.1f}-{B:.1f}s  cuts: ' + (' '.join(f'{A + c:.1f}{m}' for c, m in allc) or 'none') + ('  (~=dissolve/fast move)' if soft else ''))
    print('shots: ' + ' '.join(f"{s:.1f}-{e:.1f}({e - s:.1f}){'*' if e - s >= 1.5 else ''}" for s, e in shots) + '   *=usable >=1.5s')
    bx = ' '.join('[' + ','.join(f'{v:.2f}' for v in b) + ']' for b in boxes[:4]) + (f' +{len(boxes) - 4}' if len(boxes) > 4 else '')
    if crop:
        print(f'logo: {bx} -> crop {fmt_crop(crop)} (yellow box on sheet)' + (f'  NOTE {note}' if note else ''))
    elif boxes:
        print(f'logo: {bx} -> {note or "?"}')
    else:
        print('no logo' + (f'  NOTE {note}' if note else ''))
    print(f'sheet: {sheet}  ({len(F)} fr, {n} cells @{fps:g}fps, labels=abs sec)  dl {td:.0f}s total {time.time() - t0:.0f}s')


# ---------------- library ----------------
def lib_rows():
    if not os.path.exists(INDEX):
        return []
    rows = []
    for ln in open(INDEX, encoding='utf-8').read().splitlines()[1:]:
        p = ln.split('\t')
        if len(p) >= len(COLS) - 1:
            rows.append(dict(zip(COLS, p + [''] * (len(COLS) - len(p)))))
    return rows


def lib_write(rows):
    with open(INDEX, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\t'.join(COLS) + '\n')
        for r in rows:
            f.write('\t'.join(str(r.get(c, '')).replace('\t', ' ').replace('\n', ' ') for c in COLS) + '\n')


def cmd_lib(a):
    st = stems(a.keywords)
    out = []
    for r in lib_rows():
        ws = norm(r['kw'] + ' ' + r['desc'] + ' ' + r['id']).split()
        k = sum(1 for s in st if any(word_hit(w, s) for w in ws))
        if k:
            out.append((k, r))
    if not out:
        print(f'LIB: nothing for "{a.keywords}" -> search YouTube'); return
    out.sort(key=lambda x: -x[0])
    for k, r in out[:a.n]:
        print(f"{k}/{len(st)} | {r['file']} | {r['id']} {r['ss']}+{r['dur']}s | crop {r['crop']} | {r['desc'][:70]} | kw: {r['kw'][:50]}")


def check_strip(path, crop, dur, out):
    vf = (f'crop=iw*{crop[2]}:ih*{crop[3]}:iw*{crop[0]}:ih*{crop[1]},' if crop else '') + \
        f'fps={3 / max(dur, 0.5):.4f},scale=320:-2,tile=3x1:padding=2'
    r = ff(['-ss', '0.05', '-i', path, '-vf', vf, '-frames:v', '1', '-q:v', '4', out])
    return r.returncode == 0


def cmd_fetch(a):
    t0 = time.time()
    if a.dur > MAXDUR:
        die(f'REFUSED: dur {a.dur} > {MAXDUR:g}s (b-roll max 5 s; use 1.5-4 s)')
    if a.dur < 0.5:
        die('REFUSED: dur < 0.5 s')
    a.out = os.path.normpath(os.path.abspath(a.out))
    os.makedirs(a.out, exist_ok=True)
    name = f'{a.id}_{a.ss:g}.mp4'
    dst = os.path.join(a.out, name)
    libf = os.path.join(LIB, name)
    rows = lib_rows()
    crop = None
    if a.crop and a.crop not in ('auto', 'none'):
        crop = [float(x) for x in a.crop.split(',')]
        if len(crop) != 4 or min(crop[2], crop[3]) < 0.7 - 1e-6:
            die('crop must be x,y,w,h with w,h >= 0.7')
    reused = False
    old = next((r for r in rows if r['id'] == a.id and float(r['ss']) == a.ss and float(r['dur']) >= a.dur - 0.01), None)
    if old and os.path.exists(libf):
        shutil.copy2(libf, dst); reused = True
        if a.crop in (None, 'auto') and old['crop'] not in ('', 'none'):
            crop = [float(x) for x in old['crop'].split(',')]
    else:
        part = os.path.join(TMP, 'fetch.mp4')
        section(a.id, a.ss, a.ss + a.dur, 'bv*[height<=1080][ext=mp4]+ba[ext=m4a]/b[height<=1080]', part,
                '-c:v libx264 -preset veryfast -crf 18 -pix_fmt yuv420p -threads 6 -c:a aac -b:a 160k')
        shutil.move(part, dst)
        shutil.copy2(dst, libf)
    if a.crop == 'auto' and not reused:
        pj = os.path.join(TMP, f'probe_{a.id}.json')
        pr = json.load(open(pj)) if os.path.exists(pj) else None
        if pr and pr['A'] - 0.5 <= a.ss <= pr['B'] and pr.get('crop') is not None:
            crop = pr['crop']; src = 'probe'
        elif pr and pr['A'] - 0.5 <= a.ss <= pr['B'] and not pr.get('boxes'):
            crop = None; src = 'probe'
        else:
            dur, (vw, vh) = probe_dur(dst)
            crop, boxes, note = detect_logo(read_gray(dst, fps=8), vw / vh); src = 'clip' + (f' ({note})' if note else '')
        print(f'auto crop from {src}: {fmt_crop(crop)}')
    dur, (vw, vh) = probe_dur(dst)
    chk = os.path.join(TMP, f'chk_{a.id}_{a.ss:g}.jpg')
    check_strip(dst, crop, dur, chk)
    row = dict(id=a.id, ss=f'{a.ss:g}', dur=f'{dur:.2f}', crop=fmt_crop(crop), kw=a.kw or '', file=libf,
               desc=a.desc or '', added=time.strftime('%Y-%m-%d'))
    if old:
        if a.desc: old['desc'] = a.desc
        if a.kw: old['kw'] = a.kw
        if a.crop: old['crop'] = fmt_crop(crop)
        lib_write(rows)
    else:
        lib_write(rows + [row])
    print(f'{"REUSED lib" if reused else "OK"} {dst} {vw}x{vh} {dur:.2f}s ({time.time() - t0:.0f}s)' + ('  LOW-RES source' if vh < 700 else ''))
    print(f'check (crop applied, start/mid/end): {chk}')
    shot = {'src': os.path.relpath(dst, os.path.dirname(os.path.abspath(a.out))).replace('\\', '/'), 'ss': 0}
    if crop:
        shot['crop'] = crop
    print('shot: ' + json.dumps(shot))


def cmd_clean(a):
    n = recycle(glob.glob(os.path.join(TMP, '*')))
    print(f'recycled {n} tmp files')


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = p.add_subparsers(dest='cmd', required=True)
    s = sp.add_parser('search'); s.add_argument('query'); s.add_argument('--n', type=int, default=8); s.add_argument('--raw', action='store_true')
    s = sp.add_parser('find'); s.add_argument('id'); s.add_argument('keywords'); s.add_argument('--max', type=int, default=12)
    s.add_argument('--asr', action='store_true'); s.add_argument('--from', dest='frm', type=float); s.add_argument('--to', type=float)
    s.add_argument('--lang', default='bg')
    s = sp.add_parser('probe'); s.add_argument('id'); s.add_argument('--at', type=float, required=True)
    s.add_argument('--span', type=float, default=20); s.add_argument('--out')
    s = sp.add_parser('fetch'); s.add_argument('id'); s.add_argument('ss', type=float); s.add_argument('dur', type=float)
    s.add_argument('--out', required=True); s.add_argument('--crop'); s.add_argument('--desc'); s.add_argument('--kw')
    s = sp.add_parser('lib'); s.add_argument('keywords'); s.add_argument('--n', type=int, default=10)
    sp.add_parser('clean')
    a = p.parse_args()
    if a.cmd != 'clean':
        tmp_housekeeping()
    if getattr(a, 'id', None):
        m = re.search(r'(?:v=|youtu\.be/|shorts/)([\w-]{11})', a.id)
        if m:
            a.id = m.group(1)
    {'search': cmd_search, 'find': cmd_find, 'probe': cmd_probe, 'fetch': cmd_fetch, 'lib': cmd_lib, 'clean': cmd_clean}[a.cmd](a)


if __name__ == '__main__':
    main()
