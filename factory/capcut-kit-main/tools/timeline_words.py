"""Думите от src_words.json, преместени върху нарязания войс: <проект>/timeline_words.json."""
import json
import sys
from pathlib import Path

P = Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
segs = json.loads((P / "pauses/new_segments2.json").read_text(encoding="utf-8"))
sw = json.loads((P / "pauses/src_words.json").read_text(encoding="utf-8"))
out_map, t = [], 0.0
for s, e, *_ in segs:
    out_map.append((s, e, t))
    t += e - s
res = []
for w in sw:
    c = (w["s"] + w["e"]) / 2
    for s, e, o in out_map:
        if s - 1e-6 <= c <= e + 1e-6:
            res.append({"w": w["w"], "s": round(o + max(w["s"], s) - s, 3), "e": round(o + min(w["e"], e) - s, 3), "utt": w["utt"]})
            break
res.sort(key=lambda x: x["s"])
(P / "timeline_words.json").write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
print("думи", len(res), "от", len(sw), "| дължина", round(t, 2))
