"""Глави = началото на картите в plan_build.json (закръглено надолу). sync_chapters.py <Папка>"""
import json, re, sys
from pathlib import Path
P = Path(sys.argv[1])
d = json.loads((P / "plan_build.json").read_text(encoding="utf-8"))
items = d.get("items", d) if isinstance(d, dict) else d
cards = ["%d:%02d" % (it["start"] // 60, it["start"] % 60) for it in items if it.get("type") == "card" or it.get("kind") == "card"]
def fix(text):
    lines = text.split("\n"); k = 0
    idx = [i for i, l in enumerate(lines) if re.match(r"^\d+:\d{2} ", l)]
    # първата глава 0:00 (Увод) остава, освен ако първата карта е на 0:00 (тогава всяка глава си има карта)
    if idx and lines[idx[0]].startswith("0:00 ") and not (cards and cards[0] == "0:00"):
        idx = idx[1:]
    for i in idx:
        if k >= len(cards):
            break
        old = re.match(r"^(\d+:\d{2}) ", lines[i]).group(1)
        lines[i] = cards[k] + lines[i][len(old):]; k += 1
    return "\n".join(lines), k
t, k = fix((P / "desc_long.txt").read_text(encoding="utf-8")); (P / "desc_long.txt").write_text(t, encoding="utf-8")
pl = json.loads((P / "plan_long.json").read_text(encoding="utf-8")); its = pl if isinstance(pl, list) else [pl]
for it in its: it["description"], _ = fix(it["description"])
(P / "plan_long.json").write_text(json.dumps(pl, ensure_ascii=False, indent=2), encoding="utf-8")
print("карти:", " ".join(cards), "| сменени глави:", k)
