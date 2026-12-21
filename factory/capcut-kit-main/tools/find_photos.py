"""Снимки само от Google Images през Serper (без стокове).

    uv run --with pillow --with requests python tools/find_photos.py script_tags.txt --out photos [--suffix "чалга"]

script_tags.txt:
    # 0 Увод
    Изречение. [заявка 1|2] [заявка 2|1]
Заглавие "# ..." = папка. Таг [заявка|n] взима n снимки за това изречение. Изречение без таг не получава снимки.
Ключът е в ~/.config/serper.key или $SERPER_API_KEY.
Изход: photos/<NN>/NNN_k.jpg, photos/photos.json, контактни листове в photos/sheets/.
"""
import argparse
import hashlib
import io
import json
import os
import re
import shutil
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests
from PIL import Image, ImageDraw, ImageFont, ImageOps

BLOCK = ("abposters.", "europosters.", "ukposters.", "posters.cz", "stockfood.", "sciencephoto.", "westend61.", "motionarray.", "youworkforthem.", "austockphoto.",  # 17.11: скрити Adobe Stock водни знаци
         "pexels.", "unsplash.", "pixabay.", "shutterstock.", "istockphoto.", "gettyimages.", "alamy.", "adobe.com",
         "dreamstime.", "depositphotos.", "123rf.", "freepik.", "vecteezy.", "storyblocks.", "canva.", "bigstock",
         "ytimg.com", "youtube.com", "tiktok.", "pinterest.", "bazar.bg", "pxhere.", "olx.")
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/142 Safari/537.36"}
CACHE = Path(os.environ.get("ZAEDIT_DIR", Path.home() / "Desktop" / "za edit")) / "photo-cache"
TAG = re.compile(r"\[([^\]|]+)\|(\d+)\]")


def key(arg):
    k = arg or os.environ.get("SERPER_API_KEY")
    p = Path.home() / ".config" / "serper.key"
    if not k and p.exists():
        k = p.read_text(encoding="utf-8").strip()
    if not k:
        sys.exit(f"Няма Serper ключ: сложи го в {p}")
    return k


def parse(path):
    secs, cur = [], None
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        if line.startswith("#"):
            cur = {"title": line.lstrip("# ").strip(), "sent": []}
            secs.append(cur)
            continue
        tags = [(q.strip(), int(n)) for q, n in TAG.findall(line)]
        cur["sent"].append({"text": TAG.sub("", line).strip(), "tags": tags})
    return secs


SERPER_SLOTS = 4  # общо за всички find_photos, пуснати едновременно (4 видеа x 8 нишки връщаха грешки, 25.11)


def _slot():
    """Обща опашка между процесите: най-много SERPER_SLOTS заявки към Serper наведнъж (файлове-ключалки в кеша)."""
    import random
    import time
    while True:
        for i in range(SERPER_SLOTS):
            f = CACHE / f"_serper_slot{i}.lock"
            try:
                if f.exists() and time.time() - f.stat().st_mtime > 60:  # останала от убит процес
                    f.unlink()
                fd = os.open(f, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.close(fd)
                return f
            except OSError:
                continue
        time.sleep(0.2 + random.random() * 0.3)


def search(q, api):
    import random
    import time
    CACHE.mkdir(parents=True, exist_ok=True)
    c = CACHE / (hashlib.sha1(q.encode("utf-8")).hexdigest() + ".json")
    if c.exists():
        return json.loads(c.read_text(encoding="utf-8"))
    last = ""
    for attempt in range(7):  # 429/5xx/мрежа: изчаква и опитва пак, вместо да губи заявката
        slot = _slot()
        try:
            r = requests.post("https://google.serper.dev/images", headers={"X-API-KEY": api, "Content-Type": "application/json"},
                              json={"q": q, "gl": "bg", "hl": "bg", "num": 20}, timeout=30)
        except requests.RequestException as e:
            r, last = None, str(e)[:120]
        finally:
            try:
                slot.unlink()
            except OSError:
                pass
        if r is not None and r.status_code == 200:
            imgs = r.json().get("images", [])
            c.write_text(json.dumps(imgs, ensure_ascii=False), encoding="utf-8")
            return imgs
        if r is not None and r.status_code in (400, 401, 402, 403):  # ключ/кредити: няма смисъл да се чака
            sys.exit(f"Serper {r.status_code}: {r.text[:200]}")
        last = last if r is None else f"{r.status_code} {r.text[:120]}"
        time.sleep(min(30, 2 ** attempt) + random.random())
    sys.exit(f"Serper не отговаря за „{q}“: {last}")


JUNK = ("logo", "лого", "vector", "вектор", "clipart", "clip art", "icon", "иконка", "png transparent", "stock photo",
        "watermark", "meme", "мем", "coloring", "оцветяване", "infographic", "инфографика", "template", "шаблон")


def fetch(c, min_w):
    u = c.get("imageUrl", "")
    if any(b in u.lower() or b in c.get("link", "").lower() for b in BLOCK):
        return None
    if c.get("imageWidth", 9999) < min_w:
        return None
    # Предварителен филтър (11.11.2026, по-малко за преглед от модела): лога, клипарт, банери и мемета по заглавието
    title = (c.get("title", "") + " " + u).lower()
    if any(j in title for j in JUNK) and "logo" not in c.get("_query", "").lower():
        return None
    iw, ih = c.get("imageWidth"), c.get("imageHeight")
    if iw and ih and not (0.55 <= iw / ih <= 2.4):  # тесни банери и вертикални постери
        return None
    try:
        r = requests.get(u, headers=UA, timeout=15)
        r.raise_for_status()
        im = ImageOps.exif_transpose(Image.open(io.BytesIO(r.content)))
    except Exception:
        return None
    if min(im.size) < 300 or im.width < min_w:
        return None
    if im.mode in ("RGBA", "LA", "P"):
        im = im.convert("RGBA")
        bg = Image.new("RGBA", im.size, "white"); bg.alpha_composite(im); im = bg
    return trim_black(im.convert("RGB"))


def trim_black(im, thr=18):
    """Реже черните полета около снимката: фонът на видеата е бял и не бива да има черно."""
    box = im.convert("L").point(lambda v: 255 if v > thr else 0).getbbox()
    if not box:
        return im
    l, t, r, b = box
    w, h = im.size
    # реже се само равна черна ивица отстрани, не тъмна снимка
    if (l > w * .03 or w - r > w * .03 or t > h * .03 or h - b > h * .03) and (r - l) > w * .35 and (b - t) > h * .35:
        return im.crop(box)
    return im


def phash(im):
    g = im.convert("L").resize((9, 8), Image.BILINEAR)
    p = list(g.getdata())
    return sum(1 << i for i in range(64) if p[i + i // 8] > p[i + i // 8 + 1])


def sheet(items, out, cols=6, tw=250, th=175, per=24):
    """Листове по 24 снимки (6x4): малки картинки, за да ги гледа отделен агент за преглед без да пълни контекста."""
    font = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 14)
    out = Path(out)
    for p0 in range(0, len(items), per):
        part = items[p0:p0 + per]
        rows = (len(part) + cols - 1) // cols
        S = Image.new("RGB", (cols * tw, rows * (th + 44)), "white")
        d = ImageDraw.Draw(S)
        for i, x in enumerate(part):
            im = Image.open(x["file"]); im.thumbnail((tw - 6, th - 6))
            cx, cy = (i % cols) * tw, (i // cols) * (th + 44)
            S.paste(im, (cx + 3, cy + 3))
            d.text((cx + 4, cy + th), Path(x["file"]).stem, fill="red", font=font)
            d.text((cx + 4, cy + th + 17), x["text"][:34], fill="black", font=font)
        name = out if p0 == 0 else out.with_name(f"{out.stem}_p{p0 // per + 1}{out.suffix}")
        S.save(name, quality=80)


def fetch_to(c, q, min_w, dst):
    """Сваля, реже черното, смята phash и записва на диска (не в RAM): (път, w, h, phash) или None."""
    im = fetch(dict(c, _query=q), min_w)
    if im is None:
        return None
    h = phash(im)
    im.thumbnail((1920, 1920), Image.LANCZOS)
    im.save(dst, quality=92)
    return dst, im.width, im.height, h


def main():
    # 24.11: всички търсения и сваляния вървят паралелно за цялото видео (беше заявка по заявка: ~20 мин → ~2-3 мин).
    # Изборът после е последователен и в същия ред, така че резултатът е като преди.
    ap = argparse.ArgumentParser()
    ap.add_argument("script"); ap.add_argument("--out", default="photos"); ap.add_argument("--key")
    ap.add_argument("--suffix", default=""); ap.add_argument("--min-width", type=int, default=600)
    ap.add_argument("--workers", type=int, default=32)
    a = ap.parse_args()
    api = key(a.key)
    out = Path(a.out); (out / "sheets").mkdir(parents=True, exist_ok=True)
    cand_dir = out / "_cand"; cand_dir.mkdir(exist_ok=True)
    secs = parse(a.script)
    jobs = [(si, ti, st, q, n) for si, sec in enumerate(secs) for ti, st in enumerate(sec["sent"]) for q, n in st["tags"]]
    queries = sorted({(q + " " + a.suffix).strip() for *_, q, n in jobs})
    with ThreadPoolExecutor(SERPER_SLOTS) as ex:
        found = dict(zip(queries, ex.map(lambda q: search(q, api), queries)))
    cands = [found[(q + " " + a.suffix).strip()] for *_, q, n in jobs]
    got = {}  # (job, cand) -> fetch_to(...)

    def wave(pairs):
        with ThreadPoolExecutor(a.workers) as ex:
            futs = {ex.submit(fetch_to, cands[j][c], jobs[j][3], a.min_width, cand_dir / f"{j:04d}_{c:02d}.jpg"): (j, c)
                    for j, c in pairs}
            for f, jc in futs.items():
                try:
                    got[jc] = f.result()
                except Exception:
                    got[jc] = None

    first = {j: len(cands[j]) for j in range(len(jobs))}  # всички кандидати наведнъж: 68 s за 120 изречения
    wave([(j, c) for j in range(len(jobs)) for c in range(min(first[j], len(cands[j])))])
    short = [j for j in range(len(jobs)) if sum(1 for c in range(min(first[j], len(cands[j]))) if got.get((j, c))) < jobs[j][4] + 2]
    wave([(j, c) for j in short for c in range(first[j], len(cands[j]))])

    res, seen, items, cur_si, k_of = [], [], [], None, {}
    for j, (si, ti, st, q, n) in enumerate(jobs):
        if si != cur_si:
            if items:
                sheet(items, out / "sheets" / f"sec{cur_si:02d}.jpg")
            res += items; items, cur_si = [], si
            (out / f"{si:02d}").mkdir(exist_ok=True)
        k = k_of.get((si, ti), 0); g = 0
        for c in range(len(cands[j])):
            r = got.get((j, c))
            if not r or g >= n:
                continue
            p, w, h_, ph = r
            if any(bin(ph ^ x).count("1") <= 6 for x in seen):
                continue
            seen.append(ph)
            f = out / f"{si:02d}" / f"{ti:03d}_{k}.jpg"
            shutil.move(str(p), f)
            cc = cands[j][c]
            items.append({"section": si, "sent": ti, "k": k, "text": st["text"], "query": q, "file": str(f.resolve()),
                          "w": w, "h": h_, "url": cc.get("imageUrl", ""), "src": cc.get("link", ""),
                          "title": cc.get("title", "")})  # 05.12: page title, for photo_prefilter/photo_library
            g += 1; k += 1
        k_of[(si, ti)] = k
        print(f"{si:02d}/{ti:03d} [{g}/{n}] {q}", flush=True)
    if items:
        sheet(items, out / "sheets" / f"sec{cur_si:02d}.jpg")
    res += items
    shutil.rmtree(cand_dir, ignore_errors=True)
    (out / "photos.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print("снимки:", len(res))


if __name__ == "__main__":
    main()
