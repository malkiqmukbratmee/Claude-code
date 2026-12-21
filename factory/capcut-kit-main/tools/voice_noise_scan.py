"""voice_noise_scan.py: find burps, coughs, throat clearing, sniffs, lip smacks/clicks, loud breaths and other
non-speech mouth noises in a narrator voice (Whisper ignores them, so the transcript-based cut QA misses them).

Run (CPU only, ~2 GB RAM, torch from the uv cache):
  NS() { uv run --quiet --with "torch==2.14.1" --with numpy python "$CAPCUT_KIT/tools/voice_noise_scan.py" "$@"; }
  NS <project>/cut_preview.mp3                 # words: <project>/timeline_words.json is picked up automatically
  NS final.mp4 --words <project>/timeline_words.json [--offset 0] [--json out.json]
  NS raw.wav --words words.json                # any [{w,s,e}] or whisper-style [{word,start,end}] list
  NS <file> --confirm                          # severe events: re-classify the event alone + spectrum check
  NS <file> --all                              # also print the mild list (default: severe + top mild)

Model: PANNs CNN14 DecisionLevelMax (AudioSet, 527 classes, 0.32 s segments, ~/panns_data/*.pth, zenodo
3987831). The torchlibrosa front end is rebuilt here from the checkpoint's own STFT/mel weights, so no
librosa/numba is needed (librosa init costs ~45 s on this PC). Two passes shifted by 0.16 s -> 0.16 s grid.
Plus a word-gap check: energy above the gap noise floor for >=60 ms outside words (+-40 ms), and short
transients (clicks/smacks) in gaps.

Output: lines `start-end | class | score | gap/edge/inside | context` sorted by severity (SEVERE first),
and JSON (default <project>/qa/noise_events.json) with every event: start, end, cut_start, cut_end
(the span to remove; never inside a word unless where=="inside"), cls, prob, sev, where, level_db, words.
Exit code 1 when a severe event exists (for stage A loops). "SEVERE!" = burp/cough/throat/hiccup heard in
context AND alone: cut it. "SEVERE?" (verify=true): before cutting, check with tx_range that silencing the span
leaves the words unchanged -- on 43 real voices 5 of 14 such lines were word fragments (onset/tail of a word).
"""
import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

SR = 32000
HOP = 320                     # 10 ms frames
SEG = 32 * HOP                # 0.32 s model segment
CKPT = Path(os.path.expanduser("~/panns_data/Cnn14_DecisionLevelMax_mAP=0.385.pth"))
LABELS = Path(os.path.expanduser("~/panns_data/class_labels_indices.csv"))

# class -> (threshold to report, weight for severity, severe?)  -- tuned 05.12 on real burps/coughs/smacks
CLASSES = {
    "Burping, eructation": (0.02, 1.00, True),
    "Hiccup":              (0.04, 0.90, True),
    "Cough":               (0.06, 0.90, True),
    "Throat clearing":     (0.04, 0.90, True),
    "Sneeze":              (0.06, 0.90, True),
    "Gargling":            (0.05, 0.80, True),
    "Stomach rumble":      (0.04, 0.80, True),
    "Chewing, mastication": (0.05, 0.80, True),
    "Biting":              (0.05, 0.60, True),
    "Snort":               (0.06, 0.70, True),
    "Sniff":               (0.06, 0.70, True),
    "Slap, smack":         (0.06, 0.60, True),
    "Clicking":            (0.08, 0.50, True),
    "Gasp":                (0.08, 0.60, True),
    "Snoring":             (0.06, 0.70, True),
    "Wheeze":              (0.08, 0.50, True),
    "Groan":               (0.10, 0.50, True),
    "Grunt":               (0.10, 0.50, True),
    "Sigh":                (0.10, 0.50, True),
    "Pant":                (0.10, 0.40, False),
    "Breathing":           (0.10, 0.30, False),
    "Tick":                (0.10, 0.30, False),
    "Tap":                 (0.10, 0.30, False),
}
HARD = ("Burping, eructation", "Hiccup", "Cough", "Throat clearing", "Sneeze", "Gargling")
# classes the model gives these noises when heard alone (cough -> laugh family, smack -> typing, burp -> oink)
EXTRA = {"Laughter": (0.05, 0.7, True), "Snicker": (0.05, 0.7, True), "Chuckle, chortle": (0.05, 0.7, True),
         "Giggle": (0.05, 0.6, True), "Oink": (0.05, 0.7, True), "Grunt": (0.05, 0.6, True),
         "Computer keyboard": (0.08, 0.5, True), "Typing": (0.08, 0.5, True), "Squish": (0.08, 0.5, True)}


# ---------------------------------------------------------------- audio
def load_audio(path):
    r = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-i", str(path), "-map", "0:a:0", "-ac", "1",
                        "-ar", str(SR), "-f", "f32le", "-"], capture_output=True)
    if r.returncode or not r.stdout:
        sys.exit(f"ffmpeg failed: {r.stderr.decode(errors='replace')[-300:]}")
    return np.frombuffer(r.stdout, np.float32).copy()


def frame_db(x, hop=HOP):
    n = len(x) // hop
    f = x[: n * hop].reshape(n, hop)
    return 10 * np.log10(np.mean(f * f, axis=1) + 1e-10)


def hp_db(x, hop=160):
    """5 ms energy of the high-passed signal (clicks / smacks live > 2 kHz)."""
    y = np.diff(x, prepend=x[:1])
    y = y - 0.9 * np.concatenate([[0], y[:-1]])
    n = len(y) // hop
    f = y[: n * hop].reshape(n, hop)
    return 10 * np.log10(np.mean(f * f, axis=1) + 1e-12)


def smack_like(x, a, b):
    """Lip smack / mouth click: impulsive (crest >= 11.5 dB on 2 ms energy), broadband-high (centroid >= 3.5 kHz,
    <5 % energy below 500 Hz, 40-90 % above 4 kHz: sibilants are >90 %), not periodic (voiced fragments are)."""
    y = x[int(a * SR): int(b * SR)].astype(np.float64)
    if len(y) < 256:
        y = np.pad(y, (0, 256 - len(y)))
    f = np.abs(np.fft.rfft(y * np.hanning(len(y)))) ** 2
    fr = np.fft.rfftfreq(len(y), 1 / SR)
    tot = f.sum() + 1e-20
    cen, low, hi = (f * fr).sum() / tot, f[fr < 500].sum() / tot, f[fr > 4000].sum() / tot
    e = np.convolve(y ** 2, np.ones(64) / 64, "same")
    crest = 10 * np.log10(e.max() / (e.mean() + 1e-20) + 1e-20)
    ac = np.correlate(y, y, "full")[len(y) - 1:]
    per = ac[64:400].max() / ac[0] if len(ac) > 400 and ac[0] > 0 else 0.0
    return cen >= 3500 and low < 0.05 and 0.4 <= hi <= 0.9 and crest >= 11.5 and per < 0.4


# ---------------------------------------------------------------- model
def build_model():
    import torch
    import torch.nn as nn
    import torch.nn.functional as F

    class Block(nn.Module):
        def __init__(self, i, o):
            super().__init__()
            self.conv1 = nn.Conv2d(i, o, 3, 1, 1, bias=False)
            self.conv2 = nn.Conv2d(o, o, 3, 1, 1, bias=False)
            self.bn1 = nn.BatchNorm2d(o)
            self.bn2 = nn.BatchNorm2d(o)

        def forward(self, x, pool):
            x = F.relu_(self.bn1(self.conv1(x)))
            x = F.relu_(self.bn2(self.conv2(x)))
            return F.avg_pool2d(x, pool) if pool != (1, 1) else x

    class Stft(nn.Module):
        def __init__(self):
            super().__init__()
            self.conv_real = nn.Conv1d(1, 513, 1024, HOP, bias=False)
            self.conv_imag = nn.Conv1d(1, 513, 1024, HOP, bias=False)

    class Spec(nn.Module):
        def __init__(self):
            super().__init__()
            self.stft = Stft()

    class Mel(nn.Module):
        def __init__(self):
            super().__init__()
            self.melW = nn.Parameter(torch.zeros(513, 64))

    class CNN14(nn.Module):
        def __init__(self):
            super().__init__()
            self.spectrogram_extractor = Spec()
            self.logmel_extractor = Mel()
            self.bn0 = nn.BatchNorm2d(64)
            ch = [1, 64, 128, 256, 512, 1024, 2048]
            for k in range(6):
                setattr(self, f"conv_block{k + 1}", Block(ch[k], ch[k + 1]))
            self.fc1 = nn.Linear(2048, 2048)
            self.fc_audioset = nn.Linear(2048, 527)
            self.emb = False

        def forward(self, wav):                       # (B, N) -> (B, N/SEG, 527) segment probabilities
            x = F.pad(wav[:, None, :], (512, 512), mode="reflect")
            st = self.spectrogram_extractor.stft
            re, im = st.conv_real(x), st.conv_imag(x)
            p = (re * re + im * im).transpose(1, 2)    # (B, T, 513)
            x = 10 * torch.log10(torch.clamp(p @ self.logmel_extractor.melW, min=1e-10))[:, None]
            x = self.bn0(x.transpose(1, 3)).transpose(1, 3)
            for k in range(5):
                x = getattr(self, f"conv_block{k + 1}")(x, (2, 2))
            x = self.conv_block6(x, (1, 1))
            x = torch.mean(x, dim=3)
            x = F.max_pool1d(x, 3, 1, 1) + F.avg_pool1d(x, 3, 1, 1)
            x = F.relu_(self.fc1(x.transpose(1, 2)))
            if self.emb:
                return torch.cat([torch.sigmoid(self.fc_audioset(x)), x], 2)
            return torch.sigmoid(self.fc_audioset(x))

    if not CKPT.exists():
        sys.exit(f"missing {CKPT}: curl -L -o '{CKPT}' "
                 "'https://zenodo.org/record/3987831/files/Cnn14_DecisionLevelMax_mAP%3D0.385.pth?download=1'")
    m = CNN14()
    m.load_state_dict(torch.load(CKPT, map_location="cpu", weights_only=True)["model"], strict=True)
    m.eval()
    return m


def labels():
    import csv
    with open(LABELS, encoding="utf-8") as f:
        return [r["display_name"] for r in csv.DictReader(f)]


def run_model(m, x, chunk_s=40.0, ctx_seg=3, batch=4):
    """Segment probabilities on a 0.16 s grid: (len(x)/(SEG/2), 527). Long chunks with 3-segment context."""
    import torch
    torch.set_num_threads(int(os.environ.get("NS_THREADS", "8")))
    half = SEG // 2
    out = []
    for shift in (0, half):
        y = x[shift:]
        nseg = int(np.ceil(len(y) / SEG))
        y = np.pad(y, (0, nseg * SEG - len(y)))
        per = int(chunk_s * SR) // SEG
        pieces, keep = [], []
        for s0 in range(0, nseg, per):
            a, b = max(0, s0 - ctx_seg), min(nseg, s0 + per + ctx_seg)
            pieces.append(y[a * SEG: b * SEG])
            keep.append((s0 - a, min(per, nseg - s0)))
        res = [None] * len(pieces)
        order = sorted(range(len(pieces)), key=lambda i: -len(pieces[i]))
        with torch.inference_mode():
            for k in range(0, len(order), batch):
                idx = order[k: k + batch]
                L = max(len(pieces[i]) for i in idx)
                if L < 2 * SEG:
                    L = 2 * SEG
                bt = torch.from_numpy(np.stack([np.pad(pieces[i], (0, L - len(pieces[i]))) for i in idx]))
                pr = m(bt).numpy()
                for j, i in enumerate(idx):
                    o, n = keep[i]
                    res[i] = pr[j, o: o + n]
        out.append(np.concatenate(res))
    # interleave: grid point g covers [g*half, g*half+SEG)
    n0, n1 = len(out[0]), len(out[1])
    grid = np.zeros((n0 + n1, out[0].shape[1]), np.float32)
    grid[0::2][:n0] = out[0]
    grid[1::2][:n1] = out[1]
    return grid  # row g -> segment starting at g*0.16 s, 0.32 s long


def classify_alone(m, x, spans, batch=32):
    """Clip-level probabilities of each span played ALONE (0.4 s of silence each side): speech context cannot
    drive the score, so a syllable reads as Speech and a burp/smack/cough as itself. (n, 527)."""
    import torch
    pad = np.zeros(int(0.4 * SR), np.float32)
    clips = []
    for a, b in spans:
        c = x[max(0, int((a - 0.02) * SR)): int((b + 0.02) * SR)][: int(2.0 * SR)]
        c = np.concatenate([pad, c, pad])
        L = max(2 * SEG, int(np.ceil(len(c) / SEG)) * SEG)
        clips.append(np.pad(c, (0, L - len(c))))
    out = np.zeros((len(spans), 527), np.float32)
    order = sorted(range(len(clips)), key=lambda i: len(clips[i]))
    with torch.inference_mode():
        for k in range(0, len(order), batch):
            idx = order[k: k + batch]
            L = max(len(clips[i]) for i in idx)
            bt = torch.from_numpy(np.stack([np.pad(clips[i], (0, L - len(clips[i]))) for i in idx]))
            pr = m(bt).numpy()[:, :, :527].max(1)
            for j, i in enumerate(idx):
                out[i] = pr[j]
    return out


# ---------------------------------------------------------------- words
def load_words(path, offset=0.0):
    if not path:
        return []
    d = json.loads(Path(path).read_text(encoding="utf-8"))
    if isinstance(d, dict):
        d = d.get("words") or [w for s in d.get("segments", []) for w in s.get("words", [])]
    ws = []
    for w in d:
        s = w.get("s", w.get("start"))
        e = w.get("e", w.get("end"))
        t = w.get("w", w.get("word", ""))
        if s is None or e is None:
            continue
        ws.append((float(s) + offset, float(e) + offset, str(t).strip()))
    ws.sort()
    return ws


def context(ws, a, b, n=3):
    if not ws:
        return ""
    st = np.array([w[0] for w in ws])
    i = int(np.searchsorted(st, a))
    left = " ".join(w[2] for w in ws[max(0, i - n): i])
    j = int(np.searchsorted(st, b))
    mid = " ".join(w[2] for w in ws[i:j])
    right = " ".join(w[2] for w in ws[j: j + n])
    return f"{left} [{mid}] {right}".strip()


def runs(on, join=0):
    """(i, j) frame runs of True, joining runs separated by < join False frames."""
    out, k, n = [], 0, len(on)
    while k < n:
        if not on[k]:
            k += 1
            continue
        j = k
        while j + 1 < n and (on[j + 1] or (join and on[j + 1: j + 1 + join].any())):
            j += 1
        out.append((k, j + 1))
        k = j + 1
    return out


# ---------------------------------------------------------------- detection
def detect(x, grid, names, ws, args, model):
    """Whisper word times are glued (no gaps), so pauses come from energy: islands = runs >10 dB above the
    floor (dips <40 ms joined); a word island holds a word centre, every other island is a non-word sound."""
    dur = len(x) / SR
    fps = SR / HOP
    db = frame_db(x)                                   # 100 fps
    floor = float(np.percentile(db, 10))
    isl = runs(db > floor + 10, 4)
    cen = np.array(sorted((s + e) / 2 for s, e, _ in ws)) if ws else np.array([])

    def nwords(i, j):
        if not len(cen):
            return -1
        return int(np.searchsorted(cen, j / fps + 0.02) - np.searchsorted(cen, i / fps - 0.02))

    isl = [(i, j, nwords(i, j)) for i, j in isl]
    iid = np.full(len(db), -1)
    for k, (i, j, _) in enumerate(isl):
        iid[i:j] = k
    wfr = np.concatenate([db[i:j] for i, j, n in isl if n != 0] or [db])
    speech = float(np.median(wfr))
    idx = {n: names.index(n) for n in CLASSES}
    events = []
    G = SEG // 2 / SR                                   # 0.16 s grid

    def level(a, b):
        seg = db[int(a * fps): max(int(a * fps) + 1, int(b * fps))]
        return float(seg.max()) if len(seg) else -100.0

    def touching(a, b):
        return [k for k, (i, j, n) in enumerate(isl) if i / fps < b and j / fps > a]

    def refine(pa, pb):
        """Islands touching the peak rows [pa,pb]; prefer non-word ones; long (speech) islands clipped."""
        ks = touching(pa, pb)
        if not ks:
            return pa, pb
        free = [k for k in ks if isl[k][2] == 0]
        ks = free or ks
        s, e = isl[ks[0]][0] / fps, isl[ks[-1]][1] / fps
        if e - s > 0.8:
            s, e = max(s, pa), min(e, pb)
        return s, e

    # 1) classifier events: contiguous grid rows over the class threshold
    for n, (thr, wgt, sev_ok) in CLASSES.items():
        p = grid[:, idx[n]]
        for g, h in runs(p >= thr):
            pk = float(p[g:h].max())
            top = np.where(p[g:h] >= 0.6 * pk)[0] + g
            pa, pb = top[0] * G + 0.5 * G, min(dur, top[-1] * G + 1.5 * G)
            ra, rb = refine(pa, pb)
            events.append(dict(start=ra, end=rb, cls=n, prob=pk, src="model"))

    # 1b) speech dip: the model's Speech score collapses while the voice track is loud -> a non-speech sound
    sp_row = grid[:, names.index("Speech")]
    lvl_row = np.array([db[int((g * G + 0.08) * fps): int((g * G + 0.24) * fps)].max(initial=-120.0)
                        for g in range(len(grid))])
    for g, h in runs((sp_row < 0.25) & (lvl_row >= speech - 10)):
        a, b = g * G + 0.08, min(dur, (h - 1) * G + 0.24)
        ra, rb = refine(a, b)
        events.append(dict(start=ra, end=rb, cls="speech dip", prob=0.0, src="dip"))

    if ws:
        # 2) non-word islands >= 60 ms (energy in a pause: breath, burp, smack, cough...)
        # also short isolated islands that hold a word centre (a burp between glued Whisper words)
        for k, (i, j, n) in enumerate(isl):
            if j - i < 6:
                continue
            pg = i - isl[k - 1][1] if k else 99
            ng = isl[k + 1][0] - j if k + 1 < len(isl) else 99
            if n == 0 or (j - i <= 30 and pg >= 5 and ng >= 5):
                events.append(dict(start=i / fps, end=j / fps, cls="gap energy", prob=0.0, src="gap", word=n != 0))
        # 3) clicks / smacks: short high-pass transients in pauses or in tiny non-word islands
        hd = hp_db(x)                                   # 200 fps
        f100 = np.minimum(np.arange(len(hd)) // 2, len(db) - 1)
        k100 = iid[f100]
        quiet = (k100 < 0) | np.array([k >= 0 and isl[k][2] == 0 and isl[k][1] - isl[k][0] < 6 for k in k100])
        hfl = float(np.percentile(hd[quiet], 30)) if quiet.sum() > 100 else float(np.percentile(hd, 10))
        for i, j in runs((hd > hfl + 18) & quiet, 2):
            if j - i <= 12:
                events.append(dict(start=i / 200, end=j / 200, cls="click/smack", prob=0.0, src="click",
                                   hp=float(hd[i:j].max() - hfl)))

    def where_of(a, b):
        ks = touching(a, b)
        wk = [k for k in ks if isl[k][2] != 0]
        if not ws:
            return "?"
        if not wk:
            return "gap"
        s, e = isl[wk[0]][0] / fps, isl[wk[-1]][1] / fps
        return "edge" if (a - s < 0.2 or e - b < 0.2) else "inside"

    def cut_span(a, b, where):
        """gap: the whole non-word island(s), kept >=20 ms off the neighbouring word islands.
        edge: the event span (tighten the boundary; verify by transcribing). inside: none."""
        if where == "inside":
            return None, None
        ks = touching(a, b)
        if where == "gap" and ks:
            a, b = min(a, isl[ks[0]][0] / fps), max(b, isl[ks[-1]][1] / fps)
        lo = max([isl[k][1] / fps + 0.02 for k in range(len(isl)) if isl[k][2] != 0 and isl[k][1] / fps <= a + 0.005]
                 or [0.0])
        hi = min([isl[k][0] / fps - 0.02 for k in range(len(isl)) if isl[k][2] != 0 and isl[k][0] / fps >= b - 0.005]
                 or [dur])
        ca, cb = max(a - 0.01, lo), min(b + 0.01, hi)
        return (round(ca, 3), round(cb, 3)) if cb - ca >= 0.03 else (None, None)

    # merge overlapping events of any source: keep the best class, remember the others
    events.sort(key=lambda e: e["start"])
    merged = []
    for e in events:
        if merged and e["start"] <= merged[-1]["end"] + 0.05:
            m = merged[-1]
            m["end"] = max(m["end"], e["end"])
            m["parts"].append(e)
        else:
            e = dict(e)
            e["parts"] = [dict(e)]
            merged.append(e)

    pre = []
    for m in merged:
        parts = m["parts"]
        a, b = m["start"], m["end"]
        lv = level(a, b)
        mp = [p for p in parts if p["src"] == "model"]
        ctx, ctx_p = 0.0, None
        for p in mp:
            thr, wgt, _ = CLASSES[p["cls"]]
            s = wgt * min(1.0, p["prob"] / (thr * 4))
            if s > ctx:
                ctx, ctx_p = s, p
        srcs = {p["src"] for p in parts}
        src = "model" if ctx_p else ("dip" if "dip" in srcs else ("gap" if "gap" in srcs else "click"))
        need = bool(mp) or src == "dip" or (src == "gap" and lv >= speech - 30) or (src == "click" and lv >= speech - 22)
        pre.append((m, a, b, lv, ctx, ctx_p, src, need))

    # second opinion for every candidate that could matter: the span classified ALONE
    cand = [k for k, r in enumerate(pre) if r[7]]
    PA = classify_alone(model, x, [(pre[k][1], pre[k][2]) for k in cand]) if cand else np.zeros((0, 527))
    alone = {k: PA[j] for j, k in enumerate(cand)}
    sp_i = names.index("Speech")

    out = []
    for k, (m, a, b, lv, ctx, ctx_p, src, need) in enumerate(pre):
        parts = m["parts"]
        where = where_of(a, b)
        pa = alone.get(k)
        ar, acls, sp = 0.0, "", 1.0
        if pa is not None:
            sp = float(pa[sp_i])
            for n, (thr, _w, _s) in list(CLASSES.items()) + list(EXTRA.items()):
                r = float(pa[names.index(n)]) / thr
                if r > ar:
                    ar, acls = r, n
        rel = lv - speech
        cls = ctx_p["cls"] if ctx_p else {"dip": "speech dip", "gap": "gap energy"}.get(src, "click/smack")
        if not ctx_p and ar >= 1:
            cls = f"{cls}~{acls}"
        prob = ctx_p["prob"] if ctx_p else 0.0
        sev_alone = min(1.0, 0.45 + 0.05 * ar) if (ar >= 1 and sp < 0.3) else 0.0
        sev = max(ctx, sev_alone)
        breath = (ctx_p and ctx_p["cls"] in ("Breathing", "Pant")) or acls in ("Breathing", "Pant")
        # pause before / after the event (frames). Word tails ("-та" after a stop closure) sit 20-80 ms after
        # their word and read as burp/oink alone; a real noise between phrases has a real pause before it.
        i0, i1 = int(round(a * fps)), int(round(b * fps))
        big = [(i, j) for i, j, n in isl if j - i >= 8 and db[i:j].max() >= speech - 15]   # speech-like islands
        pg = i0 - max([j for i, j in big if j <= i0 + 1] or [-999])
        ng = min([i for i, j in big if i >= i1 - 1] or [10 ** 9]) - i1
        iso = pg >= 9
        strong_alone = ar >= 10 and sp < 0.1
        if ctx_p and ctx_p["cls"] in HARD and ctx_p["prob"] >= 3 * CLASSES[ctx_p["cls"]][0]:
            severe = True                         # burp / cough / throat / hiccup in context: never drop
        elif ctx_p and ctx >= args.severe and CLASSES[ctx_p["cls"]][2]:
            severe = (ar >= 1 or sp < 0.3) and (iso or strong_alone or ctx_p["prob"] >= 3 * CLASSES[ctx_p["cls"]][0])
        else:
            lim = speech - (20 if src == "gap" else 16)
            wordy = any(p.get("word") for p in parts)
            loud_unknown = not wordy and b - a >= 0.3 and sp < 0.1 and lv >= speech - 10 and iso and ng >= 9
            wstart = any(a - 0.03 <= s_ <= b - 0.02 for s_, e_, t_ in ws)    # a word begins inside: likely its onset
            severe = lv >= lim and ((ar >= (3 if (wstart or wordy) else 1) and sp < 0.3 and iso) or strong_alone or loud_unknown)
            if not severe and iso and sp < 0.1 and b - a <= 0.25 and lv >= speech - 14 and smack_like(x, a, b):
                severe, cls = True, "lip smack/click"
            if severe:
                sev = max(sev, 0.5)
        if breath and rel < -12 and not (ctx_p and ctx_p["cls"] in HARD):
            severe = False
        if where == "inside" and not (ctx_p and ctx_p["cls"] in HARD):
            sev *= 0.5
            severe = severe and sp < 0.2
        ca, cb = cut_span(a, b, where)
        out.append(dict(start=round(a, 3), end=round(b, 3), cut_start=ca, cut_end=cb, cls=cls, prob=round(prob, 3),
                        sev=round(sev, 3), severe=bool(severe), where=where, level_db=round(rel, 1),
                        verify=not (ctx_p and ctx_p["cls"] in HARD and ctx_p["prob"] >= 3 * CLASSES[ctx_p["cls"]][0]
                                    and ar >= 3),
                        alone=acls, alone_ratio=round(ar, 1), speech_alone=round(sp, 2), pause_before=pg / fps,
                        pause_after=ng / fps,
                        words=context(ws, a, b), all=sorted({p["cls"] for p in parts})))
    out.sort(key=lambda e: (-e["severe"], -e["sev"]))
    return out, dict(floor_db=round(floor, 1), speech_db=round(speech, 1), islands=len(isl))


# ---------------------------------------------------------------- confirmation
def confirm(m, x, names, ev, snip_dir=None, tag=""):
    """Second method for a severe event, on a 2 s snippet around it: (1) the snippet re-classified on its own
    (clip level), (2) the event core alone (silence-padded) re-classified, (3) spectrum: periodicity (HNR) of
    the core -- vowels are periodic (>0.6), burps/coughs/smacks are not, plus the lip-smack test.
    Confirmed when any non-speech class wins on (1) or (2), or the core is aperiodic and not speech."""
    a, b = ev["start"], ev["end"]
    c = (a + b) / 2
    s0 = max(0.0, c - 1.0)
    seg = x[int(s0 * SR): int((c + 1.0) * SR)]
    P = classify_alone(m, x, [(s0, c + 1.0), (a, b)])
    p_snip, p_core = P[0], P[1]
    allc = list(CLASSES.items()) + list(EXTRA.items())

    def best(p):
        r, n = max((float(p[names.index(k)]) / v[0], k) for k, v in allc)
        return r, n
    rs, ns = best(p_snip)
    rc, nc = best(p_core)
    spc = float(p_core[names.index("Speech")])
    core = x[max(0, int((a - 0.02) * SR)): int((b + 0.02) * SR)][::2].astype(np.float64)
    hnr = 0.0
    if len(core) > 800:
        core = core - core.mean()
        ac = np.correlate(core, core, "full")[len(core) - 1:]
        if ac[0] > 0:
            hnr = float(ac[40:200].max() / ac[0])
    sm = b - a <= 0.25 and smack_like(x, a, b)
    ok = (rs >= 2) or (rc >= 1 and spc < 0.5) or sm or (spc < 0.1 and hnr < 0.5)
    out = dict(confirmed=bool(ok), snip_cls=ns, snip_ratio=round(rs, 1), core_cls=nc, core_ratio=round(rc, 1),
               core_speech=round(spc, 2), hnr=round(hnr, 2), smack=bool(sm))
    if snip_dir:
        snip_dir.mkdir(parents=True, exist_ok=True)
        f = snip_dir / f"{tag}{a:08.2f}_{ev['cls'].split('~')[-1].split(',')[0].replace('/', '-').replace(' ', '_')}.wav"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "-", str(f)],
                       input=seg.astype(np.float32).tobytes())
        out["snippet"] = str(f)
    return out


# ---------------------------------------------------------------- main
def fmt_t(t):
    return f"{int(t // 60)}:{t % 60:05.2f}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("audio", nargs="+", help="one or more files (the model loads once)")
    ap.add_argument("--words", help="timeline_words.json / transcript words (auto for <project>/cut_preview.mp3)")
    ap.add_argument("--offset", type=float, default=0.0, help="add to word times (voice start in the file)")
    ap.add_argument("--json", help="output JSON (default <project>/qa/noise_events.json or next to audio)")
    ap.add_argument("--severe", type=float, default=0.5, help="severity threshold for SEVERE")
    ap.add_argument("--confirm", action="store_true", help="second-method check of every severe event")
    ap.add_argument("--snips", action="store_true", help="with --confirm: save 2 s wavs to <project>/qa/noise_snips")
    ap.add_argument("--all", action="store_true", help="print every event")
    ap.add_argument("--quiet", action="store_true", help="print only the summary and SEVERE lines")
    ap.add_argument("--start", type=float, default=0.0)
    ap.add_argument("--end", type=float, default=0.0)
    ap.add_argument("--dump", help="save the model grid (.npy) for tuning")
    args = ap.parse_args()
    names = labels()
    t0 = time.time()
    m = build_model()
    print(f"model loaded {time.time() - t0:.0f} s")
    total_sev = 0
    for f in args.audio:
        total_sev += scan(Path(f).resolve(), args, m, names)
    sys.exit(1 if total_sev else 0)


def scan(src, args, m, names):
    proj = src.parent
    wpath = args.words if len(args.audio) == 1 else None
    if not wpath and (proj / "timeline_words.json").exists() and src.name.startswith(("cut_preview", "voice")):
        wpath = str(proj / "timeline_words.json")
    t0 = time.time()
    x = load_audio(src)
    ws = load_words(wpath, args.offset)
    if args.start or args.end:
        a = int(args.start * SR)
        b = int(args.end * SR) if args.end else len(x)
        x = x[a:b]
        ws = [(s - args.start, e - args.start, t) for s, e, t in ws if e > args.start and (not args.end or s < args.end)]
    t1 = time.time()
    grid = run_model(m, x)
    if args.dump:
        np.save(args.dump, grid)
    ev, stats = detect(x, grid, names, ws, args, m)
    sh = args.start
    if args.confirm:
        sd = (proj / "qa" / "noise_snips") if args.snips else None
        for e in ev:
            if e["severe"]:
                e.update(confirm(m, x, names, e, sd))
    for e in ev:
        for k in ("start", "end", "cut_start", "cut_end"):
            if e[k] is not None:
                e[k] = round(e[k] + sh, 3)
    seg_f = proj / "pauses" / "new_segments2.json"
    if src.name.startswith("cut_preview") and seg_f.exists():
        # cut-timeline -> source (whisper/raw.wav) time, for removing the span in pauses/new_segments2.json
        segs, o, omap = json.loads(seg_f.read_text(encoding="utf-8")), 0.0, []
        for sg in segs:
            omap.append((o, o + sg[1] - sg[0], sg[0]))
            o += sg[1] - sg[0]

        def to_src(t):
            for a0, b0, s0 in omap:
                if a0 - 1e-6 <= t <= b0 + 1e-6:
                    return round(s0 + t - a0, 3)
            return None
        for e in ev:
            if e["cut_start"] is not None:
                e["src_start"], e["src_end"] = to_src(e["cut_start"]), to_src(e["cut_end"])
    t2 = time.time()
    dur = len(x) / SR
    nsev = sum(e["severe"] for e in ev)
    print(f"{proj.name}/{src.name}: {dur / 60:.1f} min, words {len(ws)}, {t2 - t0:.0f} s, floor {stats['floor_db']} dB, "
          f"speech {stats['speech_db']} dB, SEVERE {nsev}, mild {len(ev) - nsev}")
    shown = 0
    for e in ev:
        if not e["severe"] and (args.quiet or (not args.all and shown >= nsev + 10)):
            break
        shown += 1
        tag = ("SEVERE" + ("?" if e.get("verify") else "!")) if e["severe"] else "mild   "
        conf = ""
        if "confirmed" in e:
            conf = (f" | {'CONFIRMED' if e['confirmed'] else 'NOT confirmed'}: snip {e['snip_cls'][:14]}x{e['snip_ratio']:.0f}"
                    f" core {e['core_cls'][:14]}x{e['core_ratio']:.0f} sp={e['core_speech']} hnr={e['hnr']}")
        print(f"{tag} {fmt_t(e['start'])}-{fmt_t(e['end'])} ({e['start']:.2f}-{e['end']:.2f}) | {e['cls']} | "
              f"p={e['prob']:.3f} alone:{e['alone'][:12] or '-'}x{e['alone_ratio']:.0f} sp={e['speech_alone']:.2f} "
              f"sev={e['sev']:.2f} {e['level_db']:+.0f}dB | {e['where']} | {e['words']}{conf}")
    if args.json and len(args.audio) == 1:
        out = Path(args.json)
    elif (proj / "qa").is_dir():
        out = proj / "qa" / ("noise_events.json" if src.name.startswith(("cut_preview", "voice"))
                             else f"noise_events_{src.stem}.json")
    else:
        out = src.with_suffix(".noise_events.json")
    out.write_text(json.dumps(dict(file=str(src), words=wpath, offset=args.offset, duration=round(dur, 2),
                                   stats=stats, events=ev), ensure_ascii=False, indent=1), encoding="utf-8")
    print("json:", out)
    return nsev


if __name__ == "__main__":
    main()
