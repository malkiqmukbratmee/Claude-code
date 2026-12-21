import json, sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
ix = {r["i"]: r for r in json.load(open(sys.argv[1]))}
root = Path("photos"); slots = sorted(p for p in root.iterdir() if p.is_dir() and p.name[0] == "s" and p.name[1:].isdigit())
F = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial.ttf", 18)
TW, TH, per = 300, 190, 7
for pg in range(0, len(slots), per):
    group = slots[pg:pg + per]
    im = Image.new("RGB", (TW * 6 + 10, (TH + 50) * len(group)), "white"); dr = ImageDraw.Draw(im)
    for r, sl in enumerate(group):
        k = int(sl.name[1:]); y = r * (TH + 50)
        dr.text((5, y + 2), f"#{k}: {ix[k]['said'][:150]}", fill="red", font=F)
        for c, f in enumerate(sorted(sl.glob("*.jpg"))[:6]):
            try: t = Image.open(f).convert("RGB"); t.thumbnail((TW - 6, TH - 4))
            except Exception: continue
            im.paste(t, (c * TW + 3, y + 26)); dr.text((c * TW + 5, y + 28), f.name[:2], fill="yellow", font=F)
    im.save(f"cand{pg // per + 1}.jpg", quality=80)
print("ok")
