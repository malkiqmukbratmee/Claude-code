"""Shorts for every video in plan.json, each a NEW CapCut project "<short name> N" at 9:16; the long drafts
are not touched. Recipe = memory shorts-from-long-video (the user's corrections on "шо", "левски", "волята"):
white 1080x1920 still on the main track, the 16:9 long video above it at scale 1.25; title in the red box with a
blank line between lines, Slide Down / Fade Out (copied from "шо 3"), 0..half-time; "АБОНИРАЙ СЕ / ЗА КАНАЛА" in
the last 4 s; one-line CAPS subtitles (Montserrat Black, white, black stroke) continuous; cuts on the quietest
10 ms in the pause before the first and after the last word.
New here: each short is re-transcribed by itself (names from the script as the prompt) and the words take the
script's spelling where whisper misheard, so no hand FIX table is needed.
  uv run --with mlx-whisper --with numpy python shorts.py stt          # transcribe every short (one model load)
  (not on an Apple Silicon Mac: --with faster-whisper instead of --with mlx-whisper; see voice-cut/ytf_common.py)
  uv run --with numpy --with pillow ... python shorts.py build [--dry-run] [--only c2]"""
import copy, difflib, importlib.util, json, re, subprocess, sys, time, wave
from pathlib import Path
sys.path.append(str(Path(__file__).resolve().parents[1] / "voice-cut"))
import ytf_common
import numpy as np

HERE = Path(__file__).resolve().parent
P = json.load(open(HERE / "plan.json"))
STT = HERE / "stt"; STT.mkdir(exist_ok=True)
_LAT = str.maketrans("abcdefghijklmnopqrstuvwxyz", "абцдефгхийклмнопкрстуввксз")
norm = lambda w: re.sub(r"[^0-9а-яё]", "", w.lower().replace("ѝ", "и").translate(_LAT))
only = sys.argv[sys.argv.index("--only") + 1].split(",") if "--only" in sys.argv else None


def plan():
    n = {}
    for v, a, b, title in P["shorts"]:
        if only and v not in only: continue
        n[v] = n.get(v, 0) + 1
        V = P["videos"][v]; S = json.load(open(HERE / f"{v}.json"))["sentences"]
        s0 = S[a]["start"] if S[a]["start"] is not None else next(S[k]["end"] for k in range(a - 1, -1, -1) if S[k]["end"] is not None)
        e0 = S[b]["end"] if S[b]["end"] is not None else next(S[k]["start"] for k in range(b + 1, len(S)) if S[k]["start"] is not None)
        prv = next((S[k]["end"] for k in range(a - 1, -1, -1) if S[k]["end"] is not None), max(0, s0 - 0.6))
        nxt = next((S[k]["start"] for k in range(b + 1, len(S)) if S[k]["start"] is not None), e0 + 0.6)
        yield dict(key=v, name=f"{V['short']} {n[v]}", draft=f"{V['short']} шорт {n[v]}", title=title, video=V, text=" ".join(S[k]["text"] for k in range(a, b + 1)),
                   pre=S[a - 1]["text"] if a > 0 else "", post=S[b + 1]["text"] if b + 1 < len(S) else "",
                   win=(max(prv - 0.15, s0 - 1.0), min(nxt + 0.15, e0 + 1.0)), prv=prv, nxt=nxt, s0=s0, e0=e0)


_pcm = {}
def pcm(path):
    if path not in _pcm:
        w = wave.open(path); _pcm[path] = (np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32), w.getframerate())
    return _pcm[path]


def quality(text, ws):
    A = [norm(t) for t in text.split()]; B = [norm(w[0]) for w in ws if norm(w[0])]
    sm = difflib.SequenceMatcher(None, A, B, autojunk=False)
    bad = sum(1 for w in ws if w[2] - w[1] < 0.02)
    return sum(m.size for m in sm.get_matching_blocks()) / max(1, len(A)) - 0.02 * bad


if sys.argv[1] == "stt":
    from ytf_common import transcribe
    for sh in plan():
        out = STT / f"{sh['name']}.json"
        if out.exists() and "--force" not in sys.argv: continue
        x, sr = pcm(sh["video"]["wav"]); a, b = sh["win"]
        cands = []
        for prompt in (None, " ".join(sh["text"].split()[:20])):
            r = transcribe(x[int(a * sr):int(b * sr)] / 32768.0,
                                       language="bg", word_timestamps=True, temperature=0, condition_on_previous_text=False,
                                       initial_prompt=prompt)
            ws = [[w["word"].strip(), round(w["start"] + a, 3), round(w["end"] + a, 3)] for s in r["segments"] for w in s.get("words", [])]
            cands.append((quality(sh["text"], ws), "whisper" + ("+prompt" if prompt else ""), ws))
            if cands[-1][0] >= 0.85: break
        lw = json.load(open(HERE / f"{sh['key']}.json"))["words"]  # the long video's own whisper, as a last resort
        ws = [[w[0], w[1], w[2]] for w in lw if a <= w[1] < b]
        cands.append((quality(sh["text"], ws), "long", ws))
        wh = [c for c in cands if c[1] != "long"]
        best = max(wh, key=lambda c: c[0])
        q, how, ws = best if best[0] >= 0.85 else max(cands, key=lambda c: c[0])  # the long words carry script spelling, so their score is inflated
        json.dump({"offset": a, "words": ws, "how": how, "q": round(q, 3)}, open(out, "w"), ensure_ascii=False)
        print(f"{sh['name']}: {len(ws)} words, {how}, match {q:.2f}", flush=True)
    sys.exit()


def align(text, ww, pre="", post=""):
    """script words get the whisper timings and the script's spelling. The neighbouring sentences are aligned too and then
    dropped: a spoken heading often repeats the first words ("Трифон Иванов. Трифон Иванов е ..."), and without its own
    script words those words would take the short's first slots. Script words whisper did not return are placeholders
    (None times), filled later if there is room."""
    ww = [w for w in ww if norm(w[0])]
    lo, hi = len(pre.split()), len(pre.split()) + len(text.split())
    sw = (pre + " " + text + " " + post).split(); A = [norm(t) for t in sw]
    B = [norm(w[0]) for w in ww]
    sim = lambda i1, i2, j1, j2: difflib.SequenceMatcher(None, " ".join(A[i1:i2]), " ".join(B[j1:j2])).ratio()
    out = []  # [text, start, end, script index]
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, A, B, autojunk=False).get_opcodes():
        if op == "equal":
            out += [[sw[i], ww[j][1], ww[j][2], i] for i, j in zip(range(i1, i2), range(j1, j2))]
        elif op == "replace" and (sim(i1, i2, j1, j2) >= 0.6 or lo <= i1 and i2 <= hi):
            # misheard (the voice was cut to follow the script): script words, whisper timing spread by length
            t0, t1 = ww[j1][1], ww[j2 - 1][2]; L = [len(A[i]) + 1 for i in range(i1, i2)]; acc = 0
            for i, l in zip(range(i1, i2), L):
                st = t0 + (t1 - t0) * acc / sum(L); acc += l
                out.append([sw[i], round(st, 3), round(t0 + (t1 - t0) * acc / sum(L), 3), i])
        elif op == "replace":  # across a short's edge: its script words become placeholders, filled from the pauses
            out += [[sw[i], None, None, i] for i in range(i1, i2)]
        elif op == "insert":
            if lo < i1 < hi:  # extra words inside the short only; a lone 1-2 letter "word" is whisper noise
                out += [list(ww[j][:3]) + [i1, "extra"] for j in range(j1, j2) if not (j2 - j1 == 1 and len(norm(ww[j][0])) <= 2)]
        else:
            out += [[sw[i], None, None, i] for i in range(i1, i2)]
    return out, lo, hi


def _rms(x, sr, t0, t1):
    t = np.arange(max(0.0, t0), t1, 0.01)
    return t, np.array([np.sqrt(np.mean(x[int(u * sr):int((u + 0.02) * sr)] ** 2)) for u in t])  # 20 ms windows, 10 ms hop


def _thr(x, sr, t):
    _, r = _rms(x, sr, max(0.0, t - 3), max(6.0, t + 3)); return max(np.percentile(r, 90) * 0.025, 25.0)


def _quiet_runs(x, sr, t0, t1, th, need=10):
    """[(start, end)] of runs >= need x 10 ms below th, in time order"""
    t, r = _rms(x, sr, t0, t1); runs, s0 = [], None
    for k, v in enumerate(r):
        if v < th and s0 is None: s0 = k
        if (v >= th or k == len(r) - 1) and s0 is not None:
            e0 = k if v >= th else k + 1
            if e0 - s0 >= need: runs.append((t[s0], t[e0 - 1] + 0.02))
            s0 = None
    return runs


def pause_after(x, sr, l_start, l_end):
    """the first pause after the last word: scanning starts at the word's START (whisper ends drift late too)"""
    th = _thr(x, sr, l_end); runs = [r for r in _quiet_runs(x, sr, l_start - 0.5, l_end + 1.5, th) if r[1] > l_start + 0.05]
    if runs: s0, e0 = runs[0]; return s0 + min(0.15, (e0 - s0) / 2)
    return quiet(x, sr, l_end, l_end + 0.3)


def pause_before(x, sr, f_start, f_end):
    """the last pause before the first word: scanning back from the word's END (whisper starts drift early, into a heading)"""
    th = _thr(x, sr, f_start); runs = [r for r in _quiet_runs(x, sr, f_start - 1.5, f_end + 0.5, th) if r[0] < f_end - 0.05]
    if runs: s0, e0 = runs[-1]; return e0 - min(0.15, (e0 - s0) / 2)
    return quiet(x, sr, max(0.0, f_start - 0.3), f_start)


def quiet(x, sr, a, b):
    ts = np.arange(a, max(a + 0.011, b - 0.01), 0.005)
    return min(ts, key=lambda t: np.sqrt(np.mean(x[int(t * sr):int((t + 0.01) * sr)] ** 2))) + 0.005


FIX = {
    "ЦСКА легенди 4": [("нападател и криво и се", "нападател и крило и се")],
    "Под прикритие 4": [("А от колегите му. колеги.", "А от собствените си колеги.")],
    "Ергенът 2": [("по време да конкурсът на конкурса Miss Paradise,", "по време на конкурса Miss Paradise,")],
    "Ергенът 3": [("Радослав поще се", "Радослав се")],
    "Ергенът 4": [("отношенията ѝ се разсула под", "отношенията ѝ под")],
}
SH = []
for sh in plan():
    st = json.load(open(STT / f"{sh['name']}.json"))
    out, lo, hi = align(sh["text"], st["words"], sh["pre"], sh["post"])
    x, sr = pcm(sh["video"]["wav"])
    mid = [w for w in out if lo <= w[3] < hi]; tw = [w for w in mid if w[1] is not None]
    a = pause_before(x, sr, tw[0][1], tw[0][2]) if mid[0][1] is not None else pause_before(x, sr, sh["s0"] - 0.2, sh["s0"] + 0.3)
    b = pause_after(x, sr, tw[-1][1], tw[-1][2]) if mid[-1][1] is not None else pause_after(x, sr, sh["e0"] - 0.3, sh["e0"] + 0.2)
    # words whisper gave to the neighbouring sentence but that lie inside the cut (a heading repeating the first words)
    # go to the short's untimed first/last words with the same spelling
    lead = [w for w in out if w[3] < lo and w[1] is not None and w[2] > a + 0.1]
    k = 0
    for w in lead:
        while k < len(mid) and mid[k][1] is None and norm(mid[k][0]) != norm(w[0]): k += 1
        if k < len(mid) and mid[k][1] is None: mid[k][1], mid[k][2] = w[1], w[2]; k += 1
    tail = [w for w in out if w[3] >= hi and w[1] is not None and w[1] < b - 0.1]
    k = len(mid) - 1
    for w in reversed(tail):
        while k >= 0 and mid[k][1] is None and norm(mid[k][0]) != norm(w[0]): k -= 1
        if k >= 0 and mid[k][1] is None: mid[k][1], mid[k][2] = w[1], w[2]; k -= 1
    missing = [w[0] for w in mid if w[1] is None]
    words = [w[:3] for w in mid]
    # placeholders (script words whisper did not return) get the time between their neighbours, if there is room
    k = 0
    while k < len(words):
        if words[k][1] is not None: k += 1; continue
        m = k
        while m < len(words) and words[m][1] is None: m += 1
        p = words[k - 1][2] if k > 0 else a; q = words[m][1] if m < len(words) else b
        n = m - k
        q = max(q, p)  # the voice follows the script: keep the word even when whisper left it no room
        for i in range(n): words[k + i][1] = round(p + (q - p) * i / n, 3); words[k + i][2] = round(p + (q - p) * (i + 1) / n, 3)
        k = m
    for old, new in FIX.get(sh["name"], []):  # where the reader left the script (checked against both transcripts)
        o = old.split()
        for k in range(len(words) - len(o) + 1):
            if [w[0] for w in words[k:k + len(o)]] == o:
                t0, t1, nw = words[k][1], words[k + len(o) - 1][2], new.split()
                words[k:k + len(o)] = [[t, round(t0 + (t1 - t0) * i / len(nw), 3), round(t0 + (t1 - t0) * (i + 1) / len(nw), 3)]
                                       for i, t in enumerate(nw)]
                break
        else:
            print("FIX NOT APPLIED:", sh["name"], old)
    def snap(t):  # the quietest of the three nearest frame boundaries (cuts are on the 30 fps grid)
        c = [(round(t * 30) + k) / 30 for k in (-1, 0, 1)]
        return min(c, key=lambda u: (np.sqrt(np.mean(x[int((u - 0.012) * sr):int((u + 0.012) * sr)] ** 2)), abs(u - t)))
    sh.update(words=words, missing=missing, a=snap(a), b=snap(b)); SH.append(sh)

# subtitles
from PIL import ImageFont
FONT = ytf_common.find_font("Montserrat-Black.ttf")
CAP_SIZE, CAP_WRAP, CAP_Y = 24.10869026184082 * 0.6870620286466051, 0.96, -0.4237762237762235
clean = lambda t: re.sub(r"[.,!?:;„“\"…]+(?=\s|$)|^[„“\"]+|[„“\"]", "", t)
_F = ImageFont.truetype(FONT, 100)
width = lambda ws: _F.getlength(" ".join(clean(x[0]) for x in ws).upper())
LIM = 900


def merged(ws):
    out = []
    for t, s, e in ws:
        if out and (t[0] in "-,%" or t == "%"): out[-1][0] += t; out[-1][2] = e; continue
        out.append([t, s, e])
    return out


def chunks(ws):
    cur, out = [], []
    for w in ws:
        if cur and width(cur + [w]) > LIM: out.append(cur); cur = []
        cur.append(w)
        if w[0][-1] in ".?!,:;…": out.append(cur); cur = []
    if cur: out.append(cur)
    ends = lambda ch: ch[-1][0][-1] in ".?!…"
    k = 0
    while k < len(out):  # a lone short word joins a neighbour inside the same sentence
        c = out[k]
        if len(c) == 1 and len(clean(c[0][0])) <= 3 and len(out) > 1:
            if k > 0 and not ends(out[k - 1]) and width(out[k - 1] + c) <= LIM: out[k - 1] += c; out.pop(k); continue
            if k + 1 < len(out) and not ends(c) and width(c + out[k + 1]) <= LIM: out[k + 1] = c + out[k + 1]; out.pop(k); continue
        k += 1
    return out


for sh in SH:
    sh["chunks"] = chunks(merged(sh["words"]))
    print(f"{sh['name']}: {sh['a']:.3f}-{sh['b']:.3f} ({sh['b'] - sh['a']:.1f} s) {sh['title']!r} words {len(sh['words'])}"
          f"{'  NOT SPOKEN/UNHEARD: ' + ' '.join(sh['missing']) if sh['missing'] else ''}")
if "--peek" in sys.argv:
    for sh in SH:
        if sh["name"] in sys.argv[sys.argv.index("--peek") + 1].split(","):
            W = sh["words"]; pat = sys.argv[sys.argv.index("--peek") + 2]
            print(sh["name"], "FIRST:", " ".join(w[0] for w in W[:6]), "| LAST:", " ".join(w[0] for w in W[-5:]))
            for k, w in enumerate(W):
                if re.search(pat, w[0], re.I): print("   ", " ".join(x[0] for x in W[max(0, k - 6):k + 6]))
    sys.exit()
if "--odd" in sys.argv:  # subtitle words that are not the script's: what whisper heard where the reader went off-script
    for sh in SH:
        ok = {norm(t) for t in sh["text"].split()}
        W = sh["words"]
        odd = [" ".join(x[0] for x in W[max(0, k - 4):k]) + " [" + W[k][0] + "] " + " ".join(x[0] for x in W[k + 1:k + 4])
               for k in range(len(W)) if norm(W[k][0]) not in ok]
        print(f"{sh['name']}: missing {' '.join(sh['missing']) or '-'}"); [print("     ", o) for o in odd]
    sys.exit()
if "--edges" in sys.argv:  # speech inside the short but outside its subtitled words = a heading or a neighbour leaked in
    for sh in SH:
        x, sr = pcm(sh["video"]["wav"]); th = _thr(x, sr, sh["a"] + 1)
        t, r = _rms(x, sr, sh["a"], sh["words"][0][1]); pre = sum(r > th) * 0.01
        t2, r2 = _rms(x, sr, sh["words"][-1][2], sh["b"]); post = sum(r2 > th) * 0.01
        e = lambda u: np.sqrt(np.mean(x[int((u - 0.015) * sr):int((u + 0.015) * sr)] ** 2))
        flag = "  <<<" if pre > 0.25 or post > 0.25 or e(sh["a"]) > th or e(sh["b"]) > th else ""
        print(f"{sh['name']:22s} a={sh['a']:.3f} first={sh['words'][0][1]:.3f} {sh['words'][0][0]!r:14s} pre-speech {pre:.2f}s cut-rms {e(sh['a']):.0f} | "
              f"last={sh['words'][-1][2]:.3f} {sh['words'][-1][0]!r:16s} b={sh['b']:.3f} post-speech {post:.2f}s cut-rms {e(sh['b']):.0f} thr {th:.0f}{flag}")
    sys.exit()
if "--dry-run" in sys.argv:
    for sh in SH:
        print("==", sh["name"]); print(" | ".join(" ".join(clean(w[0]) for w in c).upper() for c in sh["chunks"]))
    sys.exit()

cb = ytf_common.load_bridge("cb")
WHITE = ytf_common.white_png()
SUB, SUB_LEN, VIDEO_SCALE = "АБОНИРАЙ СЕ\n\nЗА КАНАЛА", 4.0, 1.25
T = cb.TEMPLATES
CAP_MAT, CAP_SEG = json.loads((T / "text-material.json").read_text()), json.loads((T / "text-segment.json").read_text())
CAP_ANIM = json.loads((T / "text-ref-material_animations.json").read_text())
_TF = ImageFont.truetype(ytf_common.find_font("Arial Black.ttf", "ariblk.ttf", "Arial_Black.ttf"), 100)
REF_DRAFT = cb.DRAFT_ROOT / "шо 3"  # заглавието и анимацията му се копират от този проект в CapCut
if not (REF_DRAFT / "draft_info.json").exists(): sys.exit(f"Няма референтния проект {REF_DRAFT}: копирай го от стария Мак в папката с проектите на CapCut.")
ref = json.loads((REF_DRAFT / "draft_info.json").read_text())
REF_ALL = {m["id"]: (k, m) for k, l in ref["materials"].items() if isinstance(l, list) for m in l if isinstance(m, dict) and "id" in m}
T_SEG = next(s for tr in ref["tracks"] if tr["type"] == "text" for s in tr["segments"] if s["target_timerange"]["start"] == 0
             and json.loads(REF_ALL[s["material_id"]][1]["content"])["text"].startswith("ЗАЩО"))
T_MAT = REF_ALL[T_SEG["material_id"]][1]


def title(d, txt, start, dur):
    widest = max(_TF.getlength(l) for l in txt.split("\n"))
    size = min(15.0, 15.0 * 880 / widest)
    m = copy.deepcopy(T_MAT); c = json.loads(m["content"]); c["text"] = txt
    for st in c["styles"]: st["range"] = [0, len(txt)]; st["size"] = size
    m.update(id=cb.uid(), content=json.dumps(c, ensure_ascii=False), font_size=size); d["materials"]["texts"].append(m)
    refs = []
    for r in T_SEG["extra_material_refs"]:
        k, x = REF_ALL[r]; x = copy.deepcopy(x); x["id"] = cb.uid(); d["materials"].setdefault(k, []).append(x); refs.append(x["id"])
    s = copy.deepcopy(T_SEG)
    s.update(id=cb.uid(), material_id=m["id"], extra_material_refs=refs, source_timerange={"start": 0, "duration": dur},
             target_timerange={"start": start, "duration": dur})
    sc = T_SEG["clip"]["scale"]["x"] * 15.0 / size; s["clip"]["scale"] = {"x": sc, "y": sc}
    return s


def captions(d, cs, a0, total):
    segs = []
    for k, c in enumerate(cs):
        st = max(0, round((c[0][1] - a0) * 30))
        en = round(((cs[k + 1][0][1] if k + 1 < len(cs) else c[-1][2] + 0.3) - a0) * 30)
        en = min(en, total * 30 // 1_000_000)
        if en <= st: continue
        txt = " ".join(clean(w[0]) for w in c).upper()
        size = CAP_SIZE * min(1.0, 0.88 / (width(c) * 0.0008))
        m = copy.deepcopy(CAP_MAT); m["id"] = cb.uid()
        con = json.loads(m["content"]); con["text"] = txt
        for sty in con["styles"]: sty["range"] = [0, len(txt)]; sty["size"] = size; sty["font"]["path"] = FONT
        m.update(content=json.dumps(con, ensure_ascii=False), font_size=size, font_path=FONT, line_max_width=CAP_WRAP)
        m["fonts"] = [dict(f, path=FONT) for f in m["fonts"]]
        an = copy.deepcopy(CAP_ANIM); an["id"] = cb.uid()
        d["materials"]["texts"].append(m); d["materials"].setdefault("material_animations", []).append(an)
        s = copy.deepcopy(CAP_SEG); du = (en - st) * 1_000_000 // 30
        s.update(id=cb.uid(), material_id=m["id"], extra_material_refs=[an["id"]], render_index=14001,
                 source_timerange={"start": 0, "duration": du}, target_timerange={"start": st * 1_000_000 // 30, "duration": du})
        s["clip"]["scale"] = {"x": 1.0, "y": 1.0}; s["clip"]["transform"] = {"x": 0.0, "y": CAP_Y}
        segs.append(s)
    return segs


for sh in SH:
    if (cb.DRAFT_ROOT / sh["draft"]).exists(): sys.exit(f"draft folder already exists: {sh['draft']}")
was_running = cb.app_pid() is not None
cb.quit_app()
root_path = cb.DRAFT_ROOT / "root_meta_info.json"
root = json.loads(root_path.read_text())
for sh in SH:
    name, a, b = sh["draft"], sh["a"], sh["b"]
    SRC = Path(sh["video"]["src"]) if sh["video"]["src"].startswith("/") else HERE / sh["video"]["src"]
    folder = cb.DRAFT_ROOT / name
    (folder / "Resources").mkdir(parents=True)
    raw, white = folder / "Resources" / SRC.name, folder / "Resources" / WHITE.name
    raw.hardlink_to(SRC); white.hardlink_to(WHITE)
    sft = sh["video"].get("shift", 0.0)  # a CapCut export's sound lags its timeline by ~47 ms
    d, raw_dur, w, h = cb.build_draft(name, raw, {"segments": [{"start": a + sft, "end": b + sft}]}, 1080, 1920)
    d["canvas_config"]["ratio"] = "9:16"
    d["materials"].setdefault("material_animations", [])
    total = d["duration"]
    vid = d["tracks"][0]["segments"][0]
    vid["clip"]["scale"] = {"x": VIDEO_SCALE, "y": VIDEO_SCALE}; vid["uniform_scale"]["value"] = VIDEO_SCALE
    vid["render_index"] = vid["track_render_index"] = 1
    pid = cb.uid(); d["materials"]["videos"].append(cb.photo_material(pid, white, 1080, 1920))
    bg = cb.segment(pid, 0, total, 0, cb.segment_extras(d["materials"]))
    half = round(total / 2 * 30 / 1e6) * 1_000_000 // 30
    sub = int(SUB_LEN * 1e6)
    caps = captions(d, sh["chunks"], a, total)
    d["tracks"] = [{"id": cb.uid(), "type": "video", "segments": [bg], "flag": 0, "attribute": 0, "name": "", "is_default_name": True},
                   {"id": cb.uid(), "type": "video", "segments": [vid], "flag": 2, "attribute": 0, "name": "", "is_default_name": True},
                   {"id": cb.uid(), "type": "text", "flag": 1, "attribute": 0, "name": "", "is_default_name": True,
                    "segments": [title(d, sh["title"], 0, half), title(d, SUB, total - sub, sub)]},
                   {"id": cb.uid(), "type": "text", "flag": 1, "attribute": 0, "name": "", "is_default_name": True, "segments": caps}]
    now = time.time_ns() // 1000; did = cb.uid()
    (folder / "draft_info.json").write_text(json.dumps(d, ensure_ascii=False, separators=(",", ":")))
    (folder / "draft_meta_info.json").write_text(json.dumps(
        cb.meta_entry(name, folder, did, raw, raw_dur, w, h, total, now), ensure_ascii=False, separators=(",", ":")))
    subprocess.run(["ffmpeg", "-v", "error", "-ss", str(a + sft + 1), "-i", str(raw), "-frames:v", "1", "-vf", "scale=480:-2",
                    str(folder / "draft_cover.jpg")], check=False)
    root["all_draft_store"].insert(0, cb.registry_entry(name, folder, did, total, now))
    root["draft_ids"] = root.get("draft_ids", 0) + 1
    print(f"{name}: {total / 1e6:.2f} s, {len(caps)} subtitles", flush=True)
root_path.write_text(json.dumps(root, ensure_ascii=False, separators=(",", ":")))
if was_running:
    try: cb.launch_app()
    except Exception: subprocess.run(["open", "-a", "CapCut"], check=False)
