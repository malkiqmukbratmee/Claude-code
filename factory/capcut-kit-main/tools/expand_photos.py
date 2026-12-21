"""Добавя снимки там, където след plan_build.json слотовете излизат твърде дълги.

    uv run --with pillow --with requests python tools/expand_photos.py <проект> [--target 1.6] [--fallback "заявка"]

Търси изреченията със средно над 1.25 x target s на различна снимка и за тях праща заявките им за следващите кандидати (кешът е безплатен).
Пише <проект>/fix_expand.json и го прилага с photo_fix.py. Новите снимки трябва да се прегледат в photos/sheets/added.jpg.
"""
import json
import math
import re
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

P = Path(sys.argv[1]).resolve()
# Георги, 11.11.2026: снимка на 1–2 s, затова по подразбиране една различна снимка на 1.6 s.
target = float(sys.argv[sys.argv.index("--target") + 1]) if "--target" in sys.argv else 1.6
fallback = sys.argv[sys.argv.index("--fallback") + 1] if "--fallback" in sys.argv else ""
plan = json.loads((P / "plan_build.json").read_text(encoding="utf-8"))
nf = P / "name_queries.json"
names = json.loads(nf.read_text(encoding="utf-8")) if nf.exists() else {}
TAG = re.compile(r"\[([^\]|]+)\|(\d+)\]")
sent = {}
si = -1
ti = 0
for line in (P / "script_tags.txt").read_text(encoding="utf-8").splitlines():
    line = line.strip()
    if not line:
        continue
    if line.startswith("#"):
        si += 1
        ti = 0
        continue
    sent[TAG.sub("", line).strip()] = (si, ti, [q for q, _ in TAG.findall(line)])
    ti += 1
dur, files = defaultdict(float), defaultdict(set)
for x in plan:
    if x["kind"] == "photo":  # кадрите с приближение са същата снимка: броят се различните файлове
        dur[x["text"]] += x["end"] - x["start"]
        files[x["text"]].add(x["file"])
cnt = {k: len(v) for k, v in files.items()}
add = []
for text, d in dur.items():
    if text not in sent or "абонир" in text.lower():
        continue
    if d / cnt[text] <= target * 1.25:
        continue
    s, t, qs = sent[text]
    n = math.ceil(d / target) - cnt[text]
    if names:  # заявки по истинските имена, по човека от изречението
        hit = [q for k, q in names.items() if k in text]
        qs = hit or ([fallback] if fallback else qs)
    qs = qs or ([fallback] if fallback else [])
    for k in range(n):
        if qs:
            add.append([s, t, qs[k % len(qs)], 1])
(P / "fix_expand.json").write_text(json.dumps({"drop": [], "add": add}, ensure_ascii=False, indent=0), encoding="utf-8")
print("допълнителни снимки:", len(add))
if add:
    tool = Path(__file__).resolve().parent / "photo_fix.py"
    subprocess.run([sys.executable, str(tool), str(P / "photos"), str(P / "fix_expand.json")], check=False)
