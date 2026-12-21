"""Списък на снимките в photos/photos.json с заглавието и сайта на източника.
    uv run python tools/photo_list.py [<проект>]
"""
import json
import sys
from pathlib import Path

P = Path(sys.argv[1] if len(sys.argv) > 1 else ".")
C = Path(__file__).resolve().parents[2] / "photo-cache"
photos = json.loads((P / "photos" / "photos.json").read_text(encoding="utf-8"))
T = {}
for f in C.glob("*.json"):
    for i in json.loads(f.read_text(encoding="utf-8")):
        T[i.get("imageUrl")] = (i.get("title", ""), i.get("domain", ""))
for p in photos:
    t, d = T.get(p["url"], ("", ""))
    print(f'{p["section"]:02d}/{p["sent"]:03d}_{p["k"]} [{p["query"][:20]}] {d[:18]} | {t[:60]}')
