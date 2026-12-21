"""Махане и добавяне на снимки след прегледа.
    uv run --with pillow --with requests python tools/photo_fix.py <photos dir> fix.json
fix.json: {"drop": ["00/002_0", ...], "add": [[секция, изречение, "заявка", брой], ...]}
Новите отиват в photos.json след останалите от същото изречение; покрива се лист added.jpg с източника им.
"""
import json, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from PIL import Image
sys.path.insert(0, str(Path(__file__).resolve().parent))
import find_photos as fp

out = Path(sys.argv[1]); fix = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
pj = out / "photos.json"
P = json.loads(pj.read_text(encoding="utf-8"))
(out / "photos.before_fix.json").write_text(json.dumps(P, ensure_ascii=False, indent=1), encoding="utf-8")
key = lambda p: f'{p["section"]:02d}/{p["sent"]:03d}_{p["k"]}'
drop = set(fix.get("drop", []))
missing = drop - {key(p) for p in P}
if missing:
    print("няма такива:", sorted(missing))
P = [p for p in P if key(p) not in drop]
dropped_file = out / "dropped_urls.txt"  # махнатите снимки не бива да се връщат при следваща заявка
dropped = set(dropped_file.read_text(encoding="utf-8").split()) if dropped_file.exists() else set()
dropped |= {p["url"] for p in json.loads((out / "photos.before_fix.json").read_text(encoding="utf-8")) if key(p) in drop}
dropped_file.write_text("\n".join(sorted(dropped)) + "\n", encoding="utf-8")
seen_url = {p["url"] for p in P} | dropped
seen = [fp.phash(Image.open(p["file"])) for p in P]
api = fp.key(None)
added = []
adds = fix.get("add", [])
# 24.11: всички търсения и сваляния наведнъж (паралелно, на диска), изборът после по ред — като преди, но за секунди
import shutil
with ThreadPoolExecutor(8) as ex:
    found = list(ex.map(lambda a: fp.search(a[2], api), adds))
cand_lists = [[c for c in f if c.get("imageUrl") not in seen_url] for f in found]
cand_dir = out / "_cand_fix"; cand_dir.mkdir(exist_ok=True)
got_f = {}
with ThreadPoolExecutor(32) as ex:
    futs = {ex.submit(fp.fetch_to, c, adds[j][2], 600, cand_dir / f"{j:03d}_{i:02d}.jpg"): (j, i)
            for j, cl in enumerate(cand_lists) for i, c in enumerate(cl)}
    for fu, ji in futs.items():
        try:
            got_f[ji] = fu.result()
        except Exception:
            got_f[ji] = None
next_k = {}
for j, (s, t, q, n) in enumerate(adds):
    text = next((p["text"] for p in P if p["section"] == s and p["sent"] == t), None)
    if text is None:
        text = fix.get("texts", {}).get(f"{s}/{t}", "")
    k = next_k.get((s, t), max([p["k"] for p in P if p["section"] == s and p["sent"] == t] + [-1]) + 10)
    got = 0
    for i, c in enumerate(cand_lists[j]):
        r = got_f.get((j, i))
        if not r or got >= n or c.get("imageUrl") in seen_url:
            continue
        pth, w, h_, ph = r
        if any(bin(ph ^ x).count("1") <= 6 for x in seen):
            continue
        seen.append(ph); seen_url.add(c["imageUrl"])
        f = out / f"{s:02d}" / f"{t:03d}_{k}.jpg"
        f.parent.mkdir(exist_ok=True)
        shutil.move(str(pth), f)
        item = {"section": s, "sent": t, "k": k, "text": text, "query": q, "file": str(f.resolve()), "w": w, "h": h_,
                "url": c["imageUrl"], "src": c.get("link", ""), "title": c.get("title", "")}
        P.append(item); added.append(item); k += 1; got += 1
        print(key(item), c.get("domain", "")[:22], "|", c.get("title", "")[:70], flush=True)
    next_k[(s, t)] = k
    if got < n:
        print(f"!! {s}/{t} {got}/{n}: {q}")
shutil.rmtree(cand_dir, ignore_errors=True)
P.sort(key=lambda p: (p["section"], p["sent"], p["k"]))
pj.write_text(json.dumps(P, ensure_ascii=False, indent=1), encoding="utf-8")
if added:
    fp.sheet(added, out / "sheets" / "added.jpg")
print("общо снимки:", len(P), "добавени:", len(added))
