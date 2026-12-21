"""Лист за проверка: всяка снимка от plan_build.json с думите, които се чуват докато е на екрана.
    uv run --with pillow python tools/timeline_sheet.py <проект>   -> <проект>/qa/timeline_NN.jpg
"""
import json, sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
P = Path(sys.argv[1]).resolve()
plan = json.loads((P / "plan_build.json").read_text(encoding="utf-8"))
words = json.loads((P / "timeline_words.json").read_text(encoding="utf-8"))
f = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 14)
items = [x for x in plan if x["kind"] in ("photo", "card")]
items.sort(key=lambda x: x["start"])
# Кадрите с приближение са същата снимка: на листа са една плочка с общото време (по-малко за преглед).
merged = []
for x in items:
    if merged and merged[-1]["file"] == x["file"] and abs(merged[-1]["end"] - x["start"]) < .05:
        merged[-1] = dict(merged[-1], end=x["end"])
    else:
        merged.append(dict(x))
items = merged
COLS, TW, TH, PER = 6, 300, 170, 36
(P / "qa").mkdir(exist_ok=True)
for page in range(0, len(items), PER):
    chunk = items[page:page + PER]
    rows = (len(chunk) + COLS - 1) // COLS
    S = Image.new("RGB", (COLS * TW, rows * (TH + 62)), "white"); d = ImageDraw.Draw(S)
    for i, x in enumerate(chunk):
        cx, cy = (i % COLS) * TW, (i // COLS) * (TH + 62)
        im = Image.open(x["file"]).convert("RGB"); im.thumbnail((TW - 6, TH - 4)); S.paste(im, (cx + 3, cy + 2))
        w = " ".join(y["w"] for y in words if x["start"] - .05 <= y["s"] < x["end"] - .05)
        d.text((cx + 4, cy + TH), f'{page + i} {x["start"]:.1f}-{x["end"]:.1f}s ({x["end"]-x["start"]:.1f})', fill="red", font=f)
        d.text((cx + 4, cy + TH + 18), w[:40], fill="black", font=f); d.text((cx + 4, cy + TH + 36), w[40:80], fill="black", font=f)
    S.save(P / "qa" / f"timeline_{page // PER:02d}.jpg", quality=82)
print("слотове", len(items))
