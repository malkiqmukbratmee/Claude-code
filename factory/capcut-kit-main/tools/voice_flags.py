"""voice_flags.py: automatic voice-cut QA. Stage A reads only the flagged spots instead of the whole transcript.

  uv run --quiet --with numpy python "$CAPCUT_KIT/tools/voice_flags.py" <project> [--cut | --raw] [--all] [--json out.json]
  ... <project> --words qa/readthrough.json   # check the mandatory read-through transcription of cut_preview.mp3

--cut (default): checks the CUT voice: timeline_words.json (+ pauses/new_segments2.json, pauses/src_words.json,
      whisper/raw.wav for the audio checks, qa/noise_events.json if present) against script.txt.
--raw: checks the RAW voice before cutting (pauses/src_words.json, else chunks/utterances_tx.json / utterances.json)
      against script.txt: a list of the retakes/false starts to remove (times = source seconds, with utt numbers).

Flags (sorted by time):
  retake    a phrase said twice within ~30 s (fuzzy n-grams + alignment to script.txt); action keeps the LAST complete take
  falsestart a short fragment followed by the full word ("Пре- През")
  stutter   the same word twice in a row where the script has it once
  differs   the voice has other word(s) where script.txt has words: a slip (cut to the correct take), a whisper
            mishearing (ignore) or the reader's wording; numbers read differently are always shown; the same pair seen
            several times is shown once ("SAME ×N": systematic, check once)
  extra     words in the voice that are not in script.txt (slip, leftover, or script.txt needs the reader's wording)
  missing   script words not in the voice (over-cut, or a word the reader skipped)
  glued     pause at a cut point too short (<0.10 s at a comma/sentence join, <0.04 s mid-phrase)
  longgap   silence > 0.6 s anywhere in the cut
  clip      a cut point lands on sound / a word starts or ends within 20 ms of a cut point
  noise     severe event from qa/noise_events.json (tools/voice_noise_scan.py)
Output lines: `time | type | context (±6 words) | suggested action`, and qa/voice_flags.json. Nothing found -> CLEAN.
Exit code 1 when any flag is printed (for stage A loops).
Times: cut seconds (and src seconds + utt numbers for editing build_edl.py) in --cut; src seconds in --raw.
Whisper misspells Bulgarian (Балгария/шемпиони/Хасян): all word matching is fuzzy (transliterated consonant skeletons);
foreign terms (K-1 World, MAX FIGHT), split/merged words (Али Раза = Алиреза), "3" = "три", "г." = "година" are not flagged.
Weak flags (single short words, whisper renderings) are hidden; --all shows them. Runs in ~2 s, no GPU, numpy only.
"""
import argparse
import difflib
import json
import re
import subprocess
import sys
from pathlib import Path

# ---------------------------------------------------------------- text normalisation
CYR = {'а': 'a', 'б': 'b', 'в': 'v', 'г': 'g', 'д': 'd', 'е': 'e', 'ж': 'zh', 'з': 'z', 'и': 'i', 'й': 'y', 'к': 'k',
       'л': 'l', 'м': 'm', 'н': 'n', 'о': 'o', 'п': 'p', 'р': 'r', 'с': 's', 'т': 't', 'у': 'u', 'ф': 'f', 'х': 'h',
       'ц': 'ts', 'ч': 'ch', 'ш': 'sh', 'щ': 'sht', 'ъ': 'a', 'ь': '', 'ю': 'yu', 'я': 'ya', 'ё': 'e', 'ѝ': 'i',
       'ы': 'i', 'э': 'e', 'є': 'e', 'і': 'i', 'ї': 'i'}
LATFIX = (("gh", ""), ("ck", "k"), ("c", "k"), ("q", "k"), ("x", "ks"), ("w", "v"), ("ph", "f"), ("th", "t"), ("j", "y"))
VOW = set("aeiouy")


def norm(w):
    return re.sub(r"[^0-9a-zа-яёѝ]", "", w.lower()).replace("ё", "е").replace("ѝ", "и")


# abbreviations in script.txt vs words whisper writes out (and back)
CANON = {"г": "година", "год": "година", "гн": "господин", "кг": "килограма", "км": "километра", "млн": "милиона",
         "млрд": "милиарда", "хил": "хиляди", "лв": "лева", "ул": "улица", "др": "други", "св": "свети"}


NUMW = [("единадесет", 11), ("дванадесет", 12), ("тринадесет", 13), ("четиринадесет", 14), ("петнадесет", 15),
        ("шестнадесет", 16), ("седемнадесет", 17), ("осемнадесет", 18), ("деветнадесет", 19), ("двадесет", 20),
        ("тридесет", 30), ("четиридесет", 40), ("петдесет", 50), ("шестдесет", 60), ("седемдесет", 70),
        ("осемдесет", 80), ("деветдесет", 90), ("стоте", 100), ("сто", 100), ("хиляда", 1000), ("десет", 10),
        ("един", 1), ("една", 1), ("едно", 1), ("първ", 1), ("два", 2), ("две", 2), ("втор", 2), ("три", 3),
        ("трет", 3), ("четири", 4), ("четвърт", 4), ("пет", 5), ("шест", 6), ("седем", 7), ("седм", 7),
        ("осем", 8), ("осм", 8), ("девет", 9)]


def numval(w):
    """3 / три / третия / 6-я / шестия -> int, else None."""
    n = norm(w)
    m = re.match(r"^(\d+)", n)
    if m:
        return int(m.group(1))
    for stem, v in NUMW:
        if n.startswith(stem) and len(n) - len(stem) <= 4:
            return v
    return None


def lat(n):
    n = CANON.get(n, n)
    s = "".join(CYR.get(c, c) for c in n)
    for a, b in LATFIX:
        s = s.replace(a, b)
    return s


def skel(w):
    """Consonant skeleton of the transliterated word: Балгария/България -> blgr, MMA/ММА -> mm."""
    n = lat(norm(w))
    if not n:
        return ""
    out = n[0]
    for c in n[1:]:
        if c in VOW:
            continue
        if out[-1] != c:
            out += c
    return out


def sim(a, b):
    """0..1 similarity of two words (normalised + transliterated)."""
    a, b = lat(norm(a)), lat(norm(b))
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    return difflib.SequenceMatcher(None, a, b, autojunk=False).ratio()


def short(w):
    return len(norm(w)) <= 2


# ---------------------------------------------------------------- inputs
def read_script(P):
    """Spoken tokens of script.txt with the punctuation after each (sentence/comma/mid). `N. ` heading numbers dropped."""
    f = P / "script.txt"
    if not f.exists():
        return []
    toks = []
    for ln, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        line = re.sub(r"\[[^\]]*\|\d+\]", "", line)  # script_tags style tags, just in case
        m = re.match(r"^\d+\.\s+(.*)$", line)
        head = bool(m)
        parts = [q for p in (m.group(1) if m else line).split() for q in HYPH.split(p)]
        for i, p in enumerate(parts):
            if not norm(p):
                if toks and p in ("–", "-", "—"):
                    toks[-1]["p"] = max(toks[-1]["p"], 1)
                continue
            p_end = 2 if re.search(r"[.!?…][“”\"»)]*$", p) else 1 if re.search(r"[,;:][“”\"»)]*$", p) else 0
            if head and i == len(parts) - 1:
                p_end = 2
            toks.append({"w": p, "p": p_end, "line": ln})
        if toks:
            toks[-1]["p"] = 2  # line end = sentence/heading end
    return toks


HYPH = re.compile(r"(?<=[^\W\d_]{2})-(?=[^\W\d_]{2})")


def split_hyphen(W):
    """"кикбокс-чампион" -> two words (script.txt is split the same way), times shared by length."""
    out = []
    for w in W:
        parts = HYPH.split(w["w"])
        if len(parts) == 1:
            out.append(w)
            continue
        tot = sum(len(p) for p in parts)
        t = w["s"]
        for p in parts:
            d = (w["e"] - w["s"]) * len(p) / tot
            out.append(dict(w, w=p, s=round(t, 3), e=round(t + d, 3)))
            t += d
    return out


def utterances_words(P):
    """Raw words from utterance texts when no word timing exists (times interpolated by character count)."""
    for name in ("chunks/utterances_tx.json", "chunks/utterances.json"):
        f = P / name
        if f.exists():
            U = json.loads(f.read_text(encoding="utf-8"))
            out = []
            for u in U:
                ws = u.get("text", "").split()
                if not ws:
                    continue
                tot = sum(len(w) + 1 for w in ws)
                t = u["start"]
                for w in ws:
                    d = (u["end"] - u["start"]) * (len(w) + 1) / tot
                    out.append({"w": w, "s": round(t, 3), "e": round(t + d, 3), "utt": u.get("i", 0)})
                    t += d
            return out
    return []


def load_words_file(f):
    """Words of a read-through transcription of cut_preview.mp3: [{w|word, s|start, e|end}], whisper JSON with
    segments[].words[], or tx_file.py lines `a-b: text | word[s-e] word[s-e] ...`."""
    txt = Path(f).read_text(encoding="utf-8")
    out = []
    try:
        d = json.loads(txt)
        if isinstance(d, dict):
            d = [w for sg in d.get("segments", []) for w in sg.get("words", [])] or d.get("words", [])
        for w in d:
            out.append({"w": str(w.get("w", w.get("word", ""))).strip(), "s": float(w.get("s", w.get("start", 0))),
                        "e": float(w.get("e", w.get("end", 0))), "utt": w.get("utt")})
        return out
    except ValueError:
        pass
    for m in re.finditer(r"(\S+)\[(-?[\d.]+)-(-?[\d.]+)\]", txt):
        out.append({"w": m.group(1), "s": float(m.group(2)), "e": float(m.group(3)), "utt": None})
    return out


def load_segments(P):
    f = P / "pauses/new_segments2.json"
    if not f.exists():
        return []
    return [(float(s[0]), float(s[1])) for s in json.loads(f.read_text(encoding="utf-8"))]


class TimeMap:
    def __init__(self, segs):
        self.m, t = [], 0.0
        for s, e in segs:
            self.m.append((t, s, e))
            t += e - s
        self.total = t

    def o2s(self, o):
        for t0, s, e in self.m:
            if t0 - 1e-6 <= o <= t0 + (e - s) + 1e-6:
                return s + (o - t0)
        return None


# ---------------------------------------------------------------- alignment
def align(W, S):
    """Fuzzy alignment of voice words W to script tokens S. Returns cut->script map (or None) and script matched flags."""
    ck = [skel(w["w"]) for w in W]
    sk = [skel(t["w"]) for t in S]
    m_ws = [None] * len(W)
    hit_s = [False] * len(S)
    sm = difflib.SequenceMatcher(None, ck, sk, autojunk=False)
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == "equal":
            for k in range(i2 - i1):
                m_ws[i1 + k] = j1 + k
                hit_s[j1 + k] = True
        elif op == "replace":
            # small Needleman-Wunsch inside the block with fuzzy word similarity (misspellings pair up)
            a, b = W[i1:i2], S[j1:j2]
            n, m = len(a), len(b)
            if n * m > 40000:
                continue
            G = -0.45
            D = [[0.0] * (m + 1) for _ in range(n + 1)]
            B = [[0] * (m + 1) for _ in range(n + 1)]
            for i in range(1, n + 1):
                D[i][0] = D[i - 1][0] + G; B[i][0] = 1
            for j in range(1, m + 1):
                D[0][j] = D[0][j - 1] + G; B[0][j] = 2
            for i in range(1, n + 1):
                for j in range(1, m + 1):
                    s_ = sim(a[i - 1]["w"], b[j - 1]["w"])
                    best, bk = D[i - 1][j - 1] + (s_ - 0.5) * 2, 0
                    if D[i - 1][j] + G > best:
                        best, bk = D[i - 1][j] + G, 1
                    if D[i][j - 1] + G > best:
                        best, bk = D[i][j - 1] + G, 2
                    D[i][j], B[i][j] = best, bk
            i, j = n, m
            while i > 0 or j > 0:
                bk = B[i][j]
                if i > 0 and j > 0 and bk == 0:
                    if sim(a[i - 1]["w"], b[j - 1]["w"]) >= 0.45:
                        m_ws[i1 + i - 1] = j1 + j - 1
                        hit_s[j1 + j - 1] = True
                    i, j = i - 1, j - 1
                elif i > 0 and (bk == 1 or j == 0):
                    i -= 1
                else:
                    j -= 1
    return m_ws, hit_s


def runs(flags):
    """[(a, b)] index runs where flags[i] is True."""
    out, a = [], None
    for i, f in enumerate(list(flags) + [False]):
        if f and a is None:
            a = i
        elif not f and a is not None:
            out.append((a, i - 1)); a = None
    return out


# ---------------------------------------------------------------- audio
def load_audio(P):
    try:
        import numpy as np
    except ImportError:
        return None
    wav = P / "whisper/raw.wav"
    if not wav.exists():
        return None
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(wav), "-ac", "1", "-ar", "16000", "-f", "s16le", "-"],
                       capture_output=True)
    if r.returncode or not r.stdout:
        return None
    return np.frombuffer(r.stdout, dtype=np.int16).astype(np.float32) / 32768


# ---------------------------------------------------------------- main analysis
def fmt_t(t):
    return f"{t:7.2f}s ({int(t // 60)}:{t % 60:04.1f})"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("project")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--cut", action="store_true", help="check the cut voice (default)")
    g.add_argument("--raw", action="store_true", help="check the raw voice before cutting")
    ap.add_argument("--json", help="output JSON (default <project>/qa/voice_flags.json, raw: qa/voice_flags_raw.json)")
    ap.add_argument("--words", help="cut mode: words of the read-through transcription of cut_preview.mp3 instead of "
                    "timeline_words.json (JSON [{w,s,e}] / whisper JSON / tx_file.py output)")
    ap.add_argument("--window", type=float, default=30.0, help="retake search window, s")
    ap.add_argument("--all", action="store_true", help="also print weak flags (single short extra/missing words)")
    a = ap.parse_args()
    P = Path(a.project).resolve()
    raw = a.raw
    S = read_script(P)
    segs = load_segments(P)
    tm = TimeMap(segs) if segs else None

    if raw:
        f = P / "pauses/src_words.json"
        W = json.loads(f.read_text(encoding="utf-8")) if f.exists() else utterances_words(P)
    elif a.words:
        W = load_words_file(a.words)
    else:
        f = P / "timeline_words.json"
        if not f.exists():
            sys.exit("no timeline_words.json (run tools/timeline_words.py after the cut) — or use --raw")
        W = json.loads(f.read_text(encoding="utf-8"))
    W = [w for w in W if norm(w["w"])]
    W.sort(key=lambda w: w["s"])
    W = split_hyphen(W)
    if not W:
        sys.exit("no words")

    def src(t):  # cut time -> source time (cut mode)
        if raw or tm is None:
            return None
        return tm.o2s(t)

    utt_count = {}
    for w in W:
        utt_count[w.get("utt")] = utt_count.get(w.get("utt"), 0) + 1

    def ctx(i, j, k=6):
        L = " ".join(x["w"] for x in W[max(0, i - k):i])
        mid = W[i:j + 1]
        M = " ".join(x["w"] for x in mid) if len(mid) <= 12 else " ".join(x["w"] for x in mid[:6]) + " … " + " ".join(x["w"] for x in mid[-4:])
        R = " ".join(x["w"] for x in W[j + 1:j + 1 + k])
        return f"{L} [{M}] {R}".strip()

    def span(i, j):
        """Removal span words i..j: from the word start to the next kept word start (takes the pause with it)."""
        A = W[i]["s"]
        B = W[j + 1]["s"] if j + 1 < len(W) else W[j]["e"]
        utts = sorted({W[k].get("utt") for k in range(i, j + 1)})
        whole = [u for u in utts if u is not None and sum(1 for k in range(i, j + 1) if W[k].get("utt") == u) == utt_count.get(u)]
        part = [u for u in utts if u not in whole]
        u_txt = ""
        if whole:
            u_txt += " utt " + ",".join(map(str, whole)) + " whole"
        if part:
            u_txt += (";" if whole else "") + " part of utt " + ",".join(map(str, part))
        if raw:
            return f"src {A:.2f}–{B:.2f}" + (f" ({u_txt.strip()})" if u_txt else "")
        sa, sb = src(A), src(B)
        s_txt = f" = src {sa:.2f}–{sb:.2f}" if sa is not None and sb is not None else ""
        return f"{A:.2f}–{B:.2f}{s_txt}" + (f" ({u_txt.strip()})" if u_txt else "")

    flags = []

    def add(t, typ, c, act, **kw):
        flags.append(dict(t=round(t, 2), type=typ, ctx=c, action=act, **kw))

    # ---- 1. alignment with the script
    if S:
        m_ws, hit_s = align(W, S)
    else:
        m_ws, hit_s = [0] * len(W), []
    extra = [m is None for m in m_ws]
    used = [False] * len(W)
    sk = [skel(w["w"]) for w in W]
    LATIN = re.compile(r"[A-Za-z]")
    DIG = re.compile(r"\d+")

    def partner(i, j):
        """Best fuzzy repeat of words i..j within the window, outside i..j. -> (ratio, a, b)."""
        n = j - i + 1
        seq = sk[i:j + 1]
        t0, t1 = W[i]["s"] - a.window, W[j]["e"] + a.window
        best = (0.0, None, None)
        lo = i
        while lo > 0 and W[lo - 1]["s"] >= t0:
            lo -= 1
        hi = j
        while hi + 1 < len(W) and W[hi + 1]["s"] <= t1:
            hi += 1
        for L_ in range(max(1, n - 3), n + 4):
            for s0 in range(lo, hi - L_ + 2):
                e0 = s0 + L_ - 1
                if not (e0 < i or s0 > j):
                    continue
                r = difflib.SequenceMatcher(None, seq, sk[s0:e0 + 1], autojunk=False).ratio()
                if r > best[0] + 1e-9 or (abs(r - best[0]) < 1e-9 and best[1] is not None and abs(s0 - i) < abs(best[1] - i)):
                    best = (r, s0, e0)
        return best

    # script words not heard: runs + where they would sit in the voice (index of the last aligned voice word before)
    after, jmap, prev_i = {}, {}, -1
    for i, m in enumerate(m_ws):
        if m is not None and S:
            jmap[m] = i
    for jj in range(len(S)):
        if jj in jmap:
            prev_i = jmap[jj]
        after[jj] = prev_i
    miss_runs = runs([not h for h in hit_s]) if S else []
    miss_at = {after[j1]: (j1, j2) for j1, j2 in miss_runs}
    paired_miss = set()

    def nums(ws):
        return [norm(w) for w in ws if re.fullmatch(r"\d+", norm(w))]

    def foreign(ws):
        return all(LATIN.search(w) or (DIG.search(w) and not re.search(r"[а-яА-Я]", w)) for w in ws)

    for i, j in runs(extra):
        n = j - i + 1
        words = [W[k]["w"] for k in range(i, j + 1)]
        content = [w for w in words if not short(w)]
        mr = miss_at.get(i - 1)
        # 1a. the voice has other words where the script has words: whisper rendering, reader's wording, or a slip
        if mr is not None and n <= (mr[1] - mr[0] + 1) + 2:
            j1, j2 = mr
            paired_miss.add(mr)
            sw = [S[q]["w"] for q in range(j1, j2 + 1)]
            r = sim(" ".join(words), " ".join(sw))
            r2 = sim("".join(words), "".join(sw))
            dv, ds = nums(words), nums(sw)
            vv = {numval(x) for x in words} - {None}
            vs = {numval(x) for x in sw} - {None}
            if vv and vv == vs:
                continue  # "3" read for "три", "6-я" for "шестия"
            weak = foreign(sw) or max(r, r2) >= 0.5 or (n == 1 and len(sw) == 1 and min(len(norm(words[0])), len(norm(sw[0]))) <= 2)
            if dv != ds and (dv or ds) and not foreign(sw):
                weak = False  # a number read differently is never ignored
            add(W[i]["s"], "differs", ctx(i, j), f"voice '{' '.join(words)}' ≠ script '{' '.join(sw)}' (l.{S[j1]['line']}): "
                f"slip→cut {span(i, j)}; whisper→ignore", s=W[i]["s"], e=W[j]["e"], weak=weak,
                similarity=round(max(r, r2), 2), pair=(norm(" ".join(words)), norm(" ".join(sw))))
            continue
        # doubled word(s): the run repeats the words right before or after it ("Раза Раза", "на на")
        if n <= 4 and (i - n >= 0 and [norm(W[k]["w"]) for k in range(i - n, i)] == [norm(x) for x in words]
                       or j + n < len(W) and [norm(W[k]["w"]) for k in range(j + 1, j + 1 + n)] == [norm(x) for x in words]):
            add(W[i]["s"], "stutter", ctx(i, j), f"doubled '{' '.join(words)}': cut {span(i, j)}", s=W[i]["s"], e=W[j]["e"])
            continue
        # single-word extras: stutter / false start / split word / slip
        if n == 1:
            w = W[i]["w"]
            nxt = [W[k] for k in range(i + 1, min(len(W), i + 4))]
            prv = W[i - 1] if i > 0 else None
            nw = norm(w)
            fs = next((x for x in nxt if len(norm(x["w"])) > len(nw) and
                       (norm(x["w"]).startswith(nw[:max(2, len(nw) - 1)]) or w.endswith("-"))), None)
            # whisper split one script word in two ("Али Раза" = "Алиреза", "за това" = "затова")
            split = False
            for q, joined in ((i - 1, (prv or {}).get("w", "") + w), (i + 1, w + (nxt[0]["w"] if nxt else ""))):
                if 0 <= q < len(W) and m_ws[q] is not None and S:
                    tgt = S[m_ws[q]]["w"]
                    if sim(joined, tgt) >= 0.75 and sim(joined, tgt) > sim(W[q]["w"], tgt):
                        split = True
            if split:
                continue
            same = lambda o: o is not None and (norm(o["w"]) == nw or (len(nw) >= 4 and sk[i] == skel(o["w"])))
            if same(prv) or (nxt and same(nxt[0])):
                add(W[i]["s"], "stutter", ctx(i, j), f"doubled '{w}': cut {span(i, j)}", s=W[i]["s"], e=W[i]["e"])
            elif fs is not None and (len(nw) <= 5 or w.endswith("-")):
                add(W[i]["s"], "falsestart", ctx(i, j), f"fragment '{w}': cut {span(i, j)}", s=W[i]["s"], e=W[i]["e"])
            else:
                add(W[i]["s"], "extra", ctx(i, j), f"'{w}' not in script: slip→cut {span(i, j)}; whisper→ignore",
                    s=W[i]["s"], e=W[i]["e"],
                    weak=len(nw) < 4 and nw != "не")
            continue
        r, s0, e0 = partner(i, j)
        if r >= 0.6 and len(content) >= 1:
            # a repeated take: keep the LAST complete one
            later_partner = s0 > j
            partial = n < 0.75 * (e0 - s0 + 1)
            if later_partner or partial:
                act = f"keep last take: cut {span(i, j)}"
                rm = (i, j)
            else:
                act = f"keep last take: cut the EARLIER take {span(s0, e0)}"
                rm = (s0, e0)
            for k in range(i, j + 1):
                used[k] = True
            add(W[min(i, s0)]["s"], "retake", ctx(min(i, s0), max(j, e0), 4), act, s=W[rm[0]]["s"], e=W[rm[1]]["e"],
                similarity=round(r, 2))
        else:
            add(W[i]["s"], "extra", ctx(i, j), f"{n} words not in script: leftover→cut {span(i, j)}; whisper→ignore",
                s=W[i]["s"], e=W[j]["e"], weak=n <= 2 and not content)

    # ---- 2. n-gram repeats the alignment did not explain (e.g. both takes ended up in script.txt)
    N = 3
    pos = {}
    for k in range(len(W) - N + 1):
        g = tuple(sk[k:k + N])
        if not all(g) or sum(len(x) >= 3 for x in g) < 2:
            continue
        pos.setdefault(g, []).append(k)
    seen_pairs = set()
    for g, ks in pos.items():
        for x, y in zip(ks, ks[1:]):
            if W[y]["s"] - W[x]["e"] > a.window or y - x < N:
                continue
            if any(used[k] for k in range(x, y + N)):
                continue
            mx = [m_ws[k] for k in range(x, x + N)]
            my = [m_ws[k] for k in range(y, y + N)]
            if S:
                # the script itself says it twice in this stretch -> not a retake
                lo_ = max([m_ws[q] for q in range(0, x) if m_ws[q] is not None][-1:] + [0])
                hi_ = min([m_ws[q] for q in range(y + N, len(W)) if m_ws[q] is not None][:1] + [len(S) - 1])
                ssk = [skel(S[q]["w"]) for q in range(lo_, hi_ + 1)]
                gj = "".join(g)
                occ, q = 0, 0
                while q < len(ssk):
                    if max(difflib.SequenceMatcher(None, gj, "".join(ssk[q:q + L_]), autojunk=False).ratio()
                           for L_ in (N - 1, N, N + 1)) >= 0.75:
                        occ += 1; q += N
                    else:
                        q += 1
                if occ >= 2:
                    continue
            key = (x // 5, y // 5)
            if key in seen_pairs:
                continue
            seen_pairs.add(key)
            # extend the first take back and forward along the second
            x0, y0 = x, y
            while x0 > 0 and y0 - 1 > x + N - 1 and sim(W[x0 - 1]["w"], W[y0 - 1]["w"]) >= 0.5:
                x0 -= 1; y0 -= 1
            xe = x + N - 1
            while xe + 1 < y0 and y + (xe + 1 - x) < len(W) and sim(W[xe + 1]["w"], W[y + (xe + 1 - x)]["w"]) >= 0.5:
                xe += 1
            for k in range(x0, xe + 1):
                used[k] = True
            add(W[x0]["s"], "retake", ctx(x0, y + (xe - x), 4),
                f"said twice, keep last take: cut {span(x0, max(xe, y0 - 1))}", s=W[x0]["s"], e=W[xe]["e"])

    # ---- 3. words whisper marks as cut off ("Прези-")
    for k, w in enumerate(W):
        if w["w"].rstrip(",.").endswith("-") and not extra[k] and len(norm(w["w"])) >= 2:
            add(w["s"], "falsestart", ctx(k, k), f"'{w['w']}' cut off? listen; half word→cut {span(k, k)}")

    # ---- 4. script words missing in the voice (not paired with other words said instead)
    for j1, j2 in miss_runs:
        if (j1, j2) in paired_miss:
            continue
        ws = [S[q]["w"] for q in range(j1, j2 + 1)]
        nn = [norm(x) for x in ws]
        i = after[j1]
        weak = len(ws) == 1 and len(nn[0]) < 4 and nn[0] != "не"
        nb = [W[q]["w"] for q in (i, i + 1) if 0 <= q < len(W)]
        if foreign(ws) and any(LATIN.search(x) or DIG.search(x) for x in nb):
            weak = True  # "MAX FIGHT 65" heard as one word "MaxFy65"
        if len(ws) <= 2:  # whisper merged script words into one ("Сред тях е" -> "Стретяхе")
            for q in (i, i + 1):
                if 0 <= q < len(W):
                    for a0 in range(max(0, j1 - 2), j1 + 1):
                        for b0 in range(j2, min(len(S), j2 + 3)):
                            if b0 - a0 >= 1 and sim(W[q]["w"], "".join(S[z]["w"] for z in range(a0, b0 + 1))) >= 0.6:
                                weak = True
        t = W[i]["e"] if i >= 0 else 0.0
        L_ = " ".join(x["w"] for x in W[max(0, i - 5):i + 1])
        R_ = " ".join(x["w"] for x in W[i + 1:i + 7])
        c = f"{L_} [+{' '.join(ws[:10])}{' …' if len(ws) > 10 else ''}] {R_}"
        st = src(t)
        where = f"at {t:.2f}" + (f" = src {st:.2f}" if st is not None else "")
        add(t, "missing", c, f"script l.{S[j1]['line']} not heard {where}: over-cut→restore; skipped→fix script", weak=weak)

    # ---- 5. audio checks at the cut points (cut mode only)
    stats = {"words": len(W), "script_words": len(S)}
    if not raw and segs:
        x = load_audio(P)
        if x is not None:
            import numpy as np
            SR = 16000
            mean = 20 * np.log10(np.sqrt((x ** 2).mean()) + 1e-9)
            HI, LO = mean - 9, mean - 19
            H = 16
            db1 = 20 * np.log10(np.sqrt((x[:len(x) // H * H].reshape(-1, H) ** 2).mean(1)) + 1e-9)  # 1 ms, source
            # cut audio at 5 ms, speech mask like pausemap2 (>=HI for >=20 ms)
            y = np.concatenate([x[int(round(s * SR)):int(round(e * SR))] for s, e in segs])
            H5 = 80
            db5 = 20 * np.log10(np.sqrt((y[:len(y) // H5 * H5].reshape(-1, H5) ** 2).mean(1)) + 1e-9)
            loud = db5 >= HI
            sp = np.zeros(len(db5), bool)
            run = 0
            for k in range(len(db5)):
                run = run + 1 if loud[k] else 0
                if run >= 4:
                    sp[k - run + 1:k + 1] = True
            FR = 0.005
            sil = runs(~sp)
            # silence run containing each frame
            sil_of = {}
            for s0, s1 in sil:
                sil_of.update({k: (s0, s1) for k in range(s0, s1 + 1)})
            # punctuation at each cut word (from the aligned script token)
            def punct_before(t):
                k = max((q for q in range(len(W)) if W[q]["e"] <= t + 0.06), default=None)
                if k is None or m_ws[k] is None or not S:
                    return 0, k
                return S[m_ws[k]]["p"], k
            bounds = []
            o = 0.0
            for k, (s, e) in enumerate(segs):
                o += e - s
                if k < len(segs) - 1:
                    bounds.append((k, o, e, segs[k + 1][0]))
            n_glued = n_long = n_clip = 0
            for k, o, e_src, s_next in bounds:
                f = int(round(o / FR))
                rng = [q for q in range(max(0, f - 6), min(len(db5), f + 7)) if q in sil_of]
                if rng:
                    s0, s1 = sil_of[min(rng, key=lambda q: abs(q - f))]
                    gap = (s1 - s0 + 1) * FR
                else:
                    gap = 0.0
                p, kw = punct_before(o)
                need = 0.10 if p >= 1 else 0.04
                ci = kw if kw is not None else 0
                if gap < need:
                    n_glued += 1
                    add(o, "glued", ctx(ci, ci, 5) if kw is not None else "",
                        f"pause at cut {o:.2f} (src {e_src:.2f}|{s_next:.2f}) is {gap:.2f} s "
                        f"({['mid-phrase', 'comma', 'sentence'][p]} join) — widen to ≥{[0.10, 0.22, 0.36][p]:.2f} s",
                        gap=round(gap, 3))
                # clipped edges: kept side has sound in the 20 ms next to the cut, or a word starts/ends within 20 ms of it
                tail = float(db1[max(0, int((e_src - 0.02) * 1000)):max(int(e_src * 1000), int((e_src - 0.02) * 1000) + 1)].max())
                head = float(db1[int(s_next * 1000):int((s_next + 0.02) * 1000) + 1].max())
                ww_t = [w for w in W if abs(w["e"] - o) <= 0.02 and w["s"] < o - 0.03]
                ww_h = [w for w in W if abs(w["s"] - o) <= 0.02 and w["e"] > o + 0.03]
                why = []
                if tail >= LO:
                    why.append(f"tail on sound ({tail:.0f} dB ≥ {LO:.0f})")
                if head >= LO:
                    why.append(f"onset on sound ({head:.0f} dB ≥ {LO:.0f})")
                if why or ((ww_t or ww_h) and gap < 0.06):
                    if not why:
                        why.append("word edge within 20 ms of the cut and no pause")
                    n_clip += 1
                    add(o, "clip", ctx(ci, min(ci + 1, len(W) - 1), 5) if kw is not None else "",
                        f"cut {o:.2f} (src {e_src:.2f}|{s_next:.2f}): {'; '.join(why)} — move the edge 1–3 frames into the removed gap, listen")
            # long silences anywhere
            for s0, s1 in sil:
                d = (s1 - s0 + 1) * FR
                if d > 0.6 and s0 > 0 and s1 < len(db5) - 1:
                    t = s0 * FR
                    k = max((q for q in range(len(W)) if W[q]["e"] <= t + 0.1), default=0)
                    n_long += 1
                    st = src(t)
                    add(t, "longgap", ctx(k, k, 5), f"silence {d:.2f} s at {t:.2f}" + (f" (src {st:.2f})" if st else "")
                        + " — shorten to ≤0.45 s", gap=round(d, 3))
            stats.update(cut_points=len(bounds), glued=n_glued, long=n_long, clip=n_clip)

    # ---- 6. noise events from tools/voice_noise_scan.py
    nf = P / "qa/noise_events.json"
    if nf.exists():
        try:
            N_ = json.loads(nf.read_text(encoding="utf-8"))
            fname = Path(str(N_.get("file", ""))).name.lower()
            is_cut = "cut_preview" in fname or "final" in fname or fname.endswith(".mp4")
            off = float(N_.get("offset", 0) or 0)
            if is_cut != raw:
                stale = (P / "timeline_words.json").exists() and nf.stat().st_mtime < (P / "timeline_words.json").stat().st_mtime
                for ev in N_.get("events", []):
                    if not ev.get("severe") or ev.get("confirmed") is False:
                        continue
                    t = float(ev["start"]) - off
                    cs, ce = ev.get("cut_start"), ev.get("cut_end")
                    rm = f"remove {cs - off:.2f}–{ce - off:.2f}" if cs is not None and ce is not None else "listen; remove if audible"
                    add(t, "noise", ev.get("words", ""), f"{ev.get('cls')} ({ev.get('where')}, sev {ev.get('sev')}): {rm}"
                        + (" [noise_events.json is OLDER than the cut — re-run voice_noise_scan]" if stale else ""))
        except Exception as ex:  # the scanner is still evolving: never fail on its JSON
            print(f"(noise_events.json not read: {ex})", file=sys.stderr)

    # ---- output
    flags.sort(key=lambda f: f["t"])
    # merge exact duplicates (same type within 0.3 s)
    out = []
    for f in flags:
        if out and out[-1]["type"] == f["type"] and abs(out[-1]["t"] - f["t"]) < 0.3:
            continue
        out.append(f)
    grp = {}
    for f in out:
        if f["type"] == "differs" and f.get("pair"):
            grp.setdefault(tuple(f["pair"]), []).append(f)
    for fs in grp.values():
        if len(fs) >= 2:
            fs[0]["action"] += f" — SAME ×{len(fs)} at " + ", ".join(f"{x['t']:.1f}" for x in fs) + " (systematic: check once)"
            for x in fs[1:]:
                x["weak"] = True; x["merged"] = True
    for f in out:
        f.pop("pair", None)
    shown = [f for f in out if a.all or not f.get("weak")]
    stats["flags"] = len(shown)
    stats["weak_hidden"] = len(out) - len(shown)
    stats["by_type"] = {}
    for f in shown:
        stats["by_type"][f["type"]] = stats["by_type"].get(f["type"], 0) + 1
    js = Path(a.json) if a.json else P / "qa" / ("voice_flags_raw.json" if raw else "voice_flags.json")
    js.parent.mkdir(parents=True, exist_ok=True)
    js.write_text(json.dumps({"project": P.name, "mode": "raw" if raw else "cut", "stats": stats, "flags": out},
                             ensure_ascii=False, indent=1), encoding="utf-8")
    if not shown:
        print(f"CLEAN ({P.name}, {'raw' if raw else 'cut'}: {len(W)} words vs {len(S)} script words"
              + (f", {stats.get('cut_points')} cut points" if 'cut_points' in stats else "") + ")")
        return 0
    for f in shown:
        print(f"{fmt_t(f['t'])} | {f['type']:<10} | {f['ctx']} | {f['action']}")
    print(f"-- {len(shown)} flags {stats['by_type']}" + (f" (+{stats['weak_hidden']} weak, --all)" if stats['weak_hidden'] else "")
          + f" -> {js}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
