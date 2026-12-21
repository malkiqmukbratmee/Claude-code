"""САМО ЧЕТЕНЕ. Проверка на plan_build.json (това, което реално се рендира) СЛЕД рендера.

  uv run --quiet python "$S/plan_check.py" "<папка на проекта>" [забранен_файл_или_част_от_пътя ...]

Без забранени в командата чете сам <проект>/qa/banned_photos.txt (по един на ред, напр. „03/012_1.jpg“).

Печата: брой кадри/снимки, различни снимки, среден кадър, кадри над 2 s, празни места (бял екран) между кадрите,
еднакви снимки в съседни кадри, и за всеки подаден забранен файл дали още е в плана (с часовете).
ЗАЩО: motion/mk.sh и make_video.sh пускат build_slideshow.py --overwrite, който ПРЕПРАВЯ plan_build.json от
photos/photos.json. Поправка, направена само в plan_build.json, тихо изчезва при рендера (13.12 UspeshenOtbor: дете
остана в публикуваното видео). Затова: поправяй в photos/photos.json и пускай този скрипт след рендера.
Изход 1, ако има забранен файл в плана, кадър >2.05 s или празно място >0.05 s.
"""
import json
import sys
from pathlib import Path

if len(sys.argv) < 2:
    sys.exit(__doc__)
P = Path(sys.argv[1])
names = sys.argv[2:]
bf = P / "qa" / "banned_photos.txt"
if not names and bf.exists():  # по редове: абсолютните пътища имат интервал ("za edit"), $(cat ...) ги чупи
    names = [l.strip() for l in bf.read_text(encoding="utf-8-sig").splitlines() if l.strip()]
banned = [b.replace("/", "\\").lower() for b in names]
plan = json.loads((P / "plan_build.json").read_text(encoding="utf-8"))
shots = sorted([x for x in plan if "start" in x and "end" in x], key=lambda x: x["start"])
photos = [x for x in shots if x.get("kind") == "photo"]
files = [str(x.get("file", "")) for x in photos]
long_ = [x for x in photos if x["end"] - x["start"] > 2.05]
gaps = [(a["end"], b["start"]) for a, b in zip(shots, shots[1:]) if b["start"] - a["end"] > 0.05]
adj = [(a["start"], Path(a["file"]).name) for a, b in zip(photos, photos[1:]) if a.get("file") == b.get("file")]
mean = sum(x["end"] - x["start"] for x in photos) / max(1, len(photos))
kinds = {}
for x in shots:
    kinds[x.get("kind")] = kinds.get(x.get("kind"), 0) + 1
print(f"кадри {len(shots)} {kinds}; снимки {len(photos)}, различни {len(set(files))}, среден {mean:.2f} s")
print(f"над 2 s: {len(long_)}" + ("".join(f"\n  {x['start']:.1f}-{x['end']:.1f} {Path(x['file']).name}" for x in long_[:10])))
print(f"празни места: {len(gaps)}" + ("".join(f"\n  {a:.2f}-{b:.2f}" for a, b in gaps[:10])))
print(f"еднаква снимка в съседни кадри: {len(adj)}" + ("".join(f"\n  {t:.1f} {n}" for t, n in adj[:10])))
bad = 0
for b in banned:
    hit = [x for x in photos if b in str(x.get("file", "")).replace("/", "\\").lower()]
    bad += len(hit)
    print(f"забранен {b}: " + (", ".join(f"{x['start']:.1f}s" for x in hit) if hit else "няма го (ОК)"))
sys.exit(1 if bad or long_ or gaps else 0)
