"""align.py <timeline.json> <script> <out.json> [--dump]
Aligns whisper word timings (timeline.json from the long video) to the script text:
every script sentence gets start/end in the long video's time, and words carry the
script's spelling where whisper misheard ("ЦСК" -> "ЦСКА"). Script format: '# Heading | query'
lines start sections, other lines are sentences followed by [photo|n] tags."""
import json, re, sys, difflib

tl, sc, out = sys.argv[1:4]
norm = lambda w: re.sub(r"[^0-9a-zа-яёѝ]", "", w.lower().replace("ѝ", "и"))
ww = [(w["word"].strip(), w["start"], w["end"]) for s in json.load(open(tl))["segments"] for w in s.get("words", [])]
ww = [w for w in ww if norm(w[0])]

sents, sec, first = [], "Интро", False  # (section, kind, text)
raw = open(sc, encoding="utf-8").read()
if not re.search(r"^#", raw, re.M):  # the user's format: "N. Heading" line, then a paragraph
    out_l = []
    for line in raw.splitlines():
        line = line.strip()
        m = re.match(r"^\d+\.\s+(.{1,60})$", line)
        if m and not re.search(r"[.!?]$", m.group(1)): out_l.append("# " + m.group(1)); continue
        out_l += re.split(r"(?<=[.!?…])\s+(?=[А-ЯA-Z0-9„\"])", line)
    raw = "\n".join(out_l)
for line in raw.splitlines():
    line = line.strip()
    if not line: continue
    if line.startswith("#"):
        sec = line[1:].split("|")[0].strip(); first = True; continue
    text = re.sub(r"\s*\[[^\]]*\]", "", line).strip()
    if first:
        first = False
        if norm(text.split()[0]) != norm(sec.split()[0]) or len(text.split()) > len(sec.split()) + 1:
            sents.append((sec, "heading", sec + "."))
        else:
            sents.append((sec, "heading", text)); continue
    sents.append((sec, "body", text))

sw = [(t, k) for k, (_, _, s) in enumerate(sents) for t in s.split()]
A, B = [norm(t) for t, _ in sw], [norm(w[0]) for w in ww]
B = ["цска" if b == "цск" else b for b in B]
sm = difflib.SequenceMatcher(None, A, B, autojunk=False)
words = []  # [text, start, end, sentence index]
for op, i1, i2, j1, j2 in sm.get_opcodes():
    if op == "equal":
        for a, b in zip(range(i1, i2), range(j1, j2)): words.append([sw[a][0], ww[b][1], ww[b][2], sw[a][1]])
    elif op == "replace":
        sa, sb = " ".join(A[i1:i2]), " ".join(B[j1:j2])
        if difflib.SequenceMatcher(None, sa, sb).ratio() >= 0.6:  # whisper misspelt the script words
            t0, t1, n = ww[j1][1], ww[j2 - 1][2], i2 - i1
            L = [len(A[a]) + 1 for a in range(i1, i2)]; acc = 0
            for a, l in zip(range(i1, i2), L):
                s0 = t0 + (t1 - t0) * acc / sum(L); acc += l
                words.append([sw[a][0], round(s0, 3), round(t0 + (t1 - t0) * acc / sum(L), 3), sw[a][1]])
        else:  # the reader said something else: keep what was said, give it the sentence of the script word nearest
            for b in range(j1, j2): words.append([ww[b][0], ww[b][1], ww[b][2], sw[min(i1, len(sw) - 1)][1]])
    elif op == "insert":
        k = sw[i1 - 1][1] if i1 > 0 else 0
        for b in range(j1, j2): words.append([ww[b][0], ww[b][1], ww[b][2], k])
    # delete: script words not spoken are dropped
words.sort(key=lambda w: w[1])
S = []
for k, (sec, kind, text) in enumerate(sents):
    ws = [w for w in words if w[3] == k]
    S.append({"i": k, "section": sec, "kind": kind, "text": text,
              "start": ws[0][1] if ws else None, "end": ws[-1][2] if ws else None, "n": len(ws)})
json.dump({"sentences": S, "words": words}, open(out, "w"), ensure_ascii=False)
if "--dump" in sys.argv:
    cur = None
    for s in S:
        if s["section"] != cur: cur = s["section"]; print(f"\n## {cur}")
        st = f"{s['start']:7.2f}-{s['end']:7.2f}" if s["start"] is not None else "   --   "
        print(f"{s['i']:3d} {st} {'H' if s['kind']=='heading' else ' '} {s['text'][:150]}")
