"""Contact sheets of the photos as they sit on the timeline, each labelled with
its index, time and the words spoken while it is on screen."""
import json, sys, textwrap
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
draft, wjson, out = Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3])
out.mkdir(exist_ok=True)
d = json.load(open(draft / "draft_info.json"))
mats = {m["id"]: m for m in d["materials"]["videos"]}
segs = []
for t in d["tracks"]:
    if t["type"] == "video" and t["flag"] == 2:
        for s in t["segments"]:
            m = mats[s["material_id"]]
            if m.get("type") == "photo":
                a = s["target_timerange"]["start"] / 1e6
                path = m["path"]
                if path.startswith("##_draftpath_placeholder"):
                    path = str(draft) + path[path.index("##", 2) + 2:]
                segs.append((a, a + s["target_timerange"]["duration"] / 1e6, path, m["id"]))
segs.sort()
words = [w for s in json.load(open(wjson))["segments"] for w in s.get("words", [])]
font = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial Unicode.ttf", 15)
bold = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial Unicode.ttf", 18)
TW, TH, CAP, COLS = 360, 203, 92, 5
rows = []
index = []
for i, (a, b, p, mid) in enumerate(segs):
    said = " ".join(w["word"].strip() for w in words if w["start"] < b and w["end"] > a)
    index.append({"i": i + 1, "start": round(a, 2), "end": round(b, 2), "path": p, "mid": mid, "said": said})
json.dump(index, open(out / "index.json", "w"), ensure_ascii=False, indent=1)
for page in range(0, len(index), 25):
    chunk = index[page:page + 25]
    nrows = (len(chunk) + COLS - 1) // COLS
    sheet = Image.new("RGB", (COLS * (TW + 8), nrows * (TH + CAP + 8)), "white")
    dr = ImageDraw.Draw(sheet)
    for k, e in enumerate(chunk):
        x, y = (k % COLS) * (TW + 8), (k // COLS) * (TH + CAP + 8)
        try:
            im = Image.open(e["path"]).convert("RGB"); im.thumbnail((TW, TH))
            sheet.paste(im, (x + (TW - im.width) // 2, y + (TH - im.height) // 2))
        except Exception as ex:
            dr.text((x, y), str(ex)[:40], fill="red", font=font)
        dr.text((x, y + TH + 2), f"#{e['i']}  {e['start']:.1f}s", fill="red", font=bold)
        for j, line in enumerate(textwrap.wrap(e["said"], 44)[:3]):
            dr.text((x, y + TH + 24 + j * 18), line, fill="black", font=font)
    sheet.save(out / f"page{page // 25 + 1}.jpg", quality=82)
print(len(index), "photos,", (len(index) + 24) // 25, "pages")
