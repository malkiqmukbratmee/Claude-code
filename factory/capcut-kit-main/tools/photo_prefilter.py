"""photo_prefilter.py: drop obviously bad photo candidates BEFORE the stage B review agents look at the sheets.

  PF() { uv run --quiet --with "opencv-python<5" --with rapidocr_onnxruntime --with pillow --with requests --with numpy \
         python "$CAPCUT_KIT/tools/photo_prefilter.py" "$@"; }
  PF <project>                 # after find_photos.py: checks every unchecked photo in photos/photos.json, refills, redraws sheets
  PF <project> --dry-run       # only report what would be dropped
  PF <project> --no-refill     # drop without fetching replacements

Checks (each photo once; checked photos get "pf": 1 in photos.json, so a re-run after photo_fix/expand only checks the new ones):
  small   short side < 600 px (--min-short)
  title   the slot's query names a person and neither the source page title (Serper result title, photo-cache) nor the
          page address contains that person's name (Cyrillic or Latin, fuzzy for inflection/transliteration).
  noface  the query names a person and neither MediaPipe (bundled models) nor OpenCV haar finds a face
  text    text-heavy image or watermark (RapidOCR text detector only: text-line area > 12 %, or > 8 % with a big line,
          or >= 3 small text boxes in the corners)
  dup     near duplicate (64-bit DCT perceptual hash) of a photo already kept in this project
Dropped files are MOVED to photos/_prefilter_dropped/ (nothing deleted), their urls go to photos/dropped_urls.txt (photo_fix
and expand then skip them). Slots that lost photos are refilled from the next cached Serper candidates of the same query
(cache only: no Serper calls, no key needed); refills pass the same checks. A slot never ends empty because of the
prefilter. "small" is replace-if-possible: when the refill finds too few good photos, the small ones go back (largest
first). If a slot would end empty, the least bad dropped photo goes back (small > noface > text), marked "pf_note".
Output: photos/photos.json (same format, plus "title"), photos/sheets/secNN.jpg redrawn (or sheets/added.jpg for a re-run
on added photos), qa/prefilter.json (every decision), and a summary: kept/dropped per reason.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
import find_photos as fp  # noqa: E402

ZA = Path(os.environ.get("ZAEDIT_DIR", Path(__file__).resolve().parents[2]))
CACHE = ZA / "photo-cache"

# ---------------------------------------------------------------- names
CYR = {'а': 'a', 'б': 'b', 'в': 'v', 'г': 'g', 'д': 'd', 'е': 'e', 'ж': 'zh', 'з': 'z', 'и': 'i', 'й': 'y', 'к': 'k',
       'л': 'l', 'м': 'm', 'н': 'n', 'о': 'o', 'п': 'p', 'р': 'r', 'с': 's', 'т': 't', 'у': 'u', 'ф': 'f', 'х': 'h',
       'ц': 'ts', 'ч': 'ch', 'ш': 'sh', 'щ': 'sht', 'ъ': 'a', 'ь': '', 'ю': 'yu', 'я': 'ya', 'ё': 'e', 'ѝ': 'i',
       'ы': 'y', 'э': 'e', 'є': 'ye', 'і': 'i', 'ї': 'yi', 'ć': 'c', 'č': 'ch', 'š': 'sh', 'ž': 'zh', 'đ': 'd'}
LATFIX = (("kh", "h"), ("ck", "k"), ("c", "k"), ("q", "k"), ("x", "ks"), ("w", "v"), ("ph", "f"), ("th", "t"),
          ("j", "y"), ("iy", "i"), ("yy", "y"), ("ts", "c"), ("tz", "c"), ("z", "s"), ("ou", "u"))
SURNAME = re.compile(r"(ов|ев|ова|ева|ски|ска|цки|цка|ин|ина|ян|иев|иева|ович|евич|ovic|ović|ov|ev|ova|eva|ski|ska|"
                     r"sky|skiy|in|ina|yan|ian|iev|ieva)$", re.I)
STRICT_SURNAME = re.compile(r"(ов|ев|ова|ева|ски|ска|цки|цка|иев|иева|ович|евич|ov|ev|ova|eva|ski|ska|sky|ovic|ović)$",
                            re.I)  # -ин/-ина/-ян end many first names too (Мартин, Стоян)
STOP = {"Левски", "Лудогорец", "Черноморец", "Литекс", "Ботев", "Локомотив", "Славия", "Берое", "Арда", "Етър",
        "Пирин", "Спартак", "Хебър", "Монтана", "Добруджа", "Марек", "Нефтохимик", "Беласица", "Свиленград", "Сливен",
        "Ловеч", "Пловдив", "София", "Бургас", "Варна", "Русе", "Плевен", "Видин", "Враца", "Перник", "Кърджали",
        "Разград", "Шумен", "Ямбол", "Хасково", "Габрово", "Смолян", "Благоевград", "Казанлък", "Созопол", "Банско",
        "Боровец", "Пампорово", "Камп", "Стадион", "Арена", "Парк", "Камчия", "Мюнхен", "Москва", "Киев",
        "Glory", "GLORY", "Bellator", "UFC", "ONE", "PFL", "ACA", "WBA", "WBC", "IBF", "WBO", "Шампионска", "Лига",
        "Европа", "България", "Bulgaria", "Sofia", "Levski", "CSKA", "ЦСКА", "Ludogorets", "Mercedes", "Audi", "BMW",
        "Слънчев", "Златни", "Бобов", "Стара", "Нова", "Горна", "Долна", "Велико", "Свети", "Китен", "Мултиплекс"}


def norm(w):
    return re.sub(r"[^0-9a-zа-яёѝćčšžđ]", "", w.lower())


def lat(w):
    s = "".join(CYR.get(c, c) for c in norm(w))
    for a, b in LATFIX:
        s = s.replace(a, b)
    return re.sub(r"(.)\1+", r"\1", s)


def tokens(text):
    return [t for t in re.split(r"[\s\-–—_/|,.:;!?()\"'“”„«»\[\]+&]+", text or "") if t]


def lev(a, b):
    if abs(len(a) - len(b)) > 3:
        return 9
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def name_hit(name, text):
    """True if the person token (surname / stage name) is in the text: Cyrillic or Latin, inflected, 1-2 typos."""
    k = lat(name)
    if len(k) < 3:
        return False
    for t in tokens(text):
        lt = lat(t)
        if not lt:
            continue
        if lt == k or (len(k) >= 4 and lt.startswith(k[:-1]) and len(lt) - len(k) <= 3):
            return True
        if len(k) >= 5 and lev(lt[:len(k) + 1], k) <= (1 if len(k) < 8 else 2):
            return True
    # glued in a slug/hashtag ("kubratpulev", "#Пулев")
    return len(k) >= 5 and k in lat(text.replace(" ", ""))


def project_people(P, with_alias=False):
    """Person tokens of a project from name_queries.json {token in the script: query}: token -> full name.
    A token whose query names another token's person is an alias ("Петя": "Преслава певица" -> Преслава)."""
    f = P / "name_queries.json"
    people, alias = {}, {}
    if f.exists():
        nq = json.loads(f.read_text(encoding="utf-8"))
        # only name-like keys: capitalised words, not clubs/places ("Локомотив", "Слънчев бряг" are not people)
        nq = {k: v for k, v in nq.items() if tokens(k) and all(t[:1].isupper() and t.isalpha() for t in tokens(k))
              and not any(t in STOP for t in tokens(k))}
        for k, v in nq.items():
            vt = tokens(v)
            i = next((i for i, t in enumerate(vt) if name_hit(k, t)), None)
            if i is None:
                continue
            prev = vt[i - 1] if i > 0 else ""
            ok = (prev[:1].isupper() and prev.isalpha() and prev not in STOP and len(tokens(k)) == 1
                  and bool(re.search("[а-яА-Я]", prev)) == bool(re.search("[а-яА-Я]", k))
                  and (STRICT_SURNAME.search(k) or k.endswith(("ян", "yan"))) and not STRICT_SURNAME.search(prev))
            people[k] = f"{prev} {k}" if ok else k
        # a first-name key followed by another key's surname in its query is that person ("Стоян" -> Копривленски)
        for k, v in nq.items():
            vt = tokens(v)
            i = next((i for i, t in enumerate(vt) if name_hit(k, t)), None)
            if k in people and i is not None and i + 1 < len(vt) and len(tokens(k)) == 1:
                nxt = next((o for o in people if o != k and name_hit(o, vt[i + 1])), None)
                if nxt and SURNAME.search(nxt) and not re.search(r"(ов|ев|ова|ева|ски|ска|цки|ov|ev|ski)$", k):
                    alias[k] = nxt
                    del people[k]
                    if len(tokens(people[nxt])) == 1:
                        people[nxt] = f"{k} {nxt}"
        for k, v in nq.items():
            if k in people or k in alias:
                continue
            tgt = next((pk for pk in people if name_hit(pk, v)), None)
            if tgt:
                alias[k] = tgt
            else:
                people[k] = k
    return (people, alias) if with_alias else people


def query_people(q, people):
    """Person tokens the query names: project people + capitalised 'First Surname' pairs with a surname ending."""
    out = []
    qt = tokens(q)
    for k in people:
        if any(lat(t) == lat(k) or (len(lat(k)) >= 4 and lat(t).startswith(lat(k)[:-1]) and len(lat(t)) - len(lat(k)) <= 3)
               for t in qt):
            out.append(k)
    for a, b in zip(qt, qt[1:]):
        if (a[:1].isupper() and b[:1].isupper() and a.isalpha() and b.isalpha() and not a.isupper() and not b.isupper()
                and SURNAME.search(b) and b not in STOP and a not in STOP and len(b) >= 4):
            if not any(lat(b) == lat(k) for k in out):
                out.append(b)
    return out


# ---------------------------------------------------------------- source titles (Serper results in photo-cache)
class Titles:
    def __init__(self, P):
        self.idx = {}
        self.loaded = set()
        self.P = P
        self.scanned = False

    def _load(self, f):
        if f in self.loaded or not f.exists():
            return
        self.loaded.add(f)
        try:
            for c in json.loads(f.read_text(encoding="utf-8")):
                self.idx.setdefault(c.get("imageUrl", ""), c)
        except Exception:
            pass

    def query(self, q):
        for v in {q, q.strip()}:
            self._load(CACHE / (hashlib.sha1(v.encode("utf-8")).hexdigest() + ".json"))

    def results(self, q):
        f = CACHE / (hashlib.sha1(q.encode("utf-8")).hexdigest() + ".json")
        self._load(f)
        return json.loads(f.read_text(encoding="utf-8")) if f.exists() else None

    def get(self, url):
        if url in self.idx:
            return self.idx[url]
        if not self.scanned:  # query had a --suffix: scan cache files written around this project's photo run
            self.scanned = True
            ph = self.P / "photos"
            t0 = min((x.stat().st_mtime for x in ph.glob("*/*.jpg")), default=time.time()) - 3 * 86400
            t1 = max((x.stat().st_mtime for x in ph.glob("*/*.jpg")), default=time.time()) + 86400
            for f in CACHE.glob("*.json"):
                try:
                    m = f.stat().st_mtime
                except OSError:
                    continue
                if t0 <= m <= t1:
                    self._load(f)
        return self.idx.get(url)


# ---------------------------------------------------------------- image checks
_tl = __import__("threading").local()


def _cv():
    import cv2
    if not hasattr(_tl, "cas"):
        d = cv2.data.haarcascades
        _tl.cas = [cv2.CascadeClassifier(d + n) for n in
                   ("haarcascade_frontalface_alt2.xml", "haarcascade_frontalface_default.xml", "haarcascade_profileface.xml")]
    return cv2, _tl.cas


def load_gray(path, long_side=1000):
    import cv2
    a = np.fromfile(str(path), dtype=np.uint8)
    im = cv2.imdecode(a, cv2.IMREAD_COLOR)
    if im is None:
        return None, None
    h, w = im.shape[:2]
    s = long_side / max(h, w)
    if s < 1:
        im = cv2.resize(im, (int(w * s), int(h * s)), interpolation=cv2.INTER_AREA)
    return im, cv2.cvtColor(im, cv2.COLOR_BGR2GRAY)


def _mp():
    if not hasattr(_tl, "mp"):
        try:
            import mediapipe as mp
            fd = mp.solutions.face_detection
            _tl.mp = (fd.FaceDetection(model_selection=1, min_detection_confidence=0.4),
                      fd.FaceDetection(model_selection=0, min_detection_confidence=0.5))
        except Exception as ex:
            print("mediapipe not available, OpenCV haar only:", str(ex)[:80], file=sys.stderr)
            _tl.mp = None
    return _tl.mp


def faces(img, gray):
    """Faces found by MediaPipe (full + short range, bundled models) and OpenCV haar (frontal x2, profile both ways).
    Returns (mediapipe count, haar count). A photo is 'noface' only when BOTH find nothing (haar alone misses ~7 %
    of approved fighter photos, both together ~1 %)."""
    cv2, cas = _cv()
    n_mp = 0
    m = _mp()
    if m is not None:
        rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
        for det in m:
            r = det.process(rgb)
            n_mp = max(n_mp, len(r.detections or []))
    g = cv2.equalizeHist(gray)
    h, w = g.shape
    mn = max(20, int(min(h, w) * 0.035))
    n_h = 0
    for k, c in enumerate(cas):
        for flip in ((False, True) if k == 2 else (False,)):
            gg = cv2.flip(g, 1) if flip else g
            r = c.detectMultiScale(gg, scaleFactor=1.08, minNeighbors=5, minSize=(mn, mn))
            n_h += len(r) if len(r) else 0
        if n_h:
            break
    return n_mp, n_h


def dct_hash(gray):
    import cv2
    s = cv2.resize(gray, (32, 32), interpolation=cv2.INTER_AREA).astype(np.float32)
    d = cv2.dct(s)[:8, :8].flatten()
    med = np.median(d[1:])
    return int("".join("1" if v > med else "0" for v in d), 2)


_ocr = None


def text_boxes(img):
    """RapidOCR detector only (no recognition): [(x0, y0, x1, y1)] in image pixels. None if OCR is unavailable."""
    global _ocr
    if _ocr is None:
        try:
            from rapidocr_onnxruntime import RapidOCR
            _ocr = RapidOCR()
        except Exception as ex:
            print("RapidOCR not available, edge heuristic only:", str(ex)[:80], file=sys.stderr)
            _ocr = False
    if _ocr is False:
        return None
    res, _ = _ocr(img, use_det=True, use_cls=False, use_rec=False)
    out = []
    for b in res or []:
        b = np.array(b, dtype=np.float32).reshape(-1, 2)
        out.append((float(b[:, 0].min()), float(b[:, 1].min()), float(b[:, 0].max()), float(b[:, 1].max())))
    return out


def text_score(img):
    """Text features from the RapidOCR detector: (wide-line text area share, big lines >=6 % high, corner logos, boxes).
    Only line-shaped boxes (width >= 2x height, height < 30 %) count: the detector also boxes faces and plain areas."""
    h, w = img.shape[:2]
    B = text_boxes(img)
    if B is None:
        return None
    wide = [(x0, y0, x1, y1) for x0, y0, x1, y1 in B if (x1 - x0) >= 2 * (y1 - y0) and (y1 - y0) < 0.3 * h]
    area = sum((x1 - x0) * (y1 - y0) for x0, y0, x1, y1 in wide) / (w * h)
    big = sum(1 for x0, y0, x1, y1 in wide if (y1 - y0) >= 0.06 * h)
    corner = 0
    for x0, y0, x1, y1 in B:
        cx, cy = (x0 + x1) / 2 / w, (y0 + y1) / 2 / h
        if (y1 - y0) < 0.06 * h and (cx < 0.25 or cx > 0.75) and (cy < 0.12 or cy > 0.88):
            corner += 1
    return round(area, 4), big, corner, len(B)


# thresholds (tuned 05.12 on reviewer-approved vs reviewer-rejected photos of 4 projects, see report)
TEXT_AREA = 0.12      # >12 % of the picture covered by text lines: posters, articles, infographics, screenshots
TEXT_CORNER = 3       # >=3 small text boxes in the corners: watermarks / channel logos / captions
TEXT_AREA_BIG = 0.08  # >8 % text with at least one big line (>=6 % of the height): posters, "FACE OFF", headlines


def check(item, people, titles, a):
    """-> (reasons list, info dict) for one photo item."""
    info, why = {}, []
    q = item.get("query", "")
    if re.match(r"^\s*(reuse|crop)\b", q, re.I):
        return [], {"skip": "reuse"}
    w, h = item.get("w", 0), item.get("h", 0)
    if min(w, h) < a.min_short:
        why.append("small")
    pers = query_people(q, people)
    info["people"] = pers
    c = titles.get(item.get("url", "")) or {}
    title = item.get("title") or c.get("title", "")
    info["title"] = title
    if pers:
        # the page title names the person; the page address (slug) counts too: ".../kubrat-pulev-pobedi..."
        from urllib.parse import unquote, urlparse
        slug = unquote(urlparse(item.get("src", "") or c.get("link", "")).path)
        if not title and not slug:
            info["title_unknown"] = True
        elif not any(name_hit(p, title) or name_hit(p, slug) for p in pers):
            why.append("title")
    im, g = load_gray(item["file"])
    if im is None:
        return ["unreadable"], info
    info["hash"] = dct_hash(g)
    if pers:
        n_mp, n_h = faces(im, g)
        info["faces"] = [n_mp, n_h]
        if n_mp == 0 and n_h == 0:
            why.append("noface")
    ts = text_score(im)
    if ts is not None:
        area, big, corner, nb = ts
        info["text"] = ts
        if area > TEXT_AREA or corner >= TEXT_CORNER or (big >= 1 and area > TEXT_AREA_BIG):
            why.append("text")
    return why, info


def hamming(a, b):
    return bin(a ^ b).count("1")


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("project")
    ap.add_argument("--min-short", type=int, default=600)
    ap.add_argument("--dup", type=int, default=8, help="max hamming distance of the DCT hash for a near duplicate")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--no-refill", action="store_true")
    ap.add_argument("--all", action="store_true", help="re-check photos already checked")
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--suffix", default="", help="the --suffix find_photos.py ran with (to find its cached results)")
    a = ap.parse_args()
    P = Path(a.project).resolve()
    ph = P / "photos"
    pj = ph / "photos.json"
    items = json.loads(pj.read_text(encoding="utf-8"))
    people = project_people(P)
    titles = Titles(P)
    for q in {x.get("query", "") for x in items}:
        titles.query(q)
    todo = [x for x in items if a.all or not x.get("pf")]
    done = [x for x in items if not (a.all or not x.get("pf"))]
    t0 = time.time()
    with ThreadPoolExecutor(a.workers) as ex:
        res = list(ex.map(lambda x: check(x, people, titles, a), todo))
    # near duplicates: against everything already kept (checked earlier), in slot order
    kept_hash = []
    for x in done:
        try:
            _, g = load_gray(x["file"])
            kept_hash.append(dct_hash(g))
        except Exception:
            pass
    keyf = lambda p: f'{p["section"]:02d}/{p["sent"]:03d}_{p["k"]}'
    decisions = []
    hash_of = {}
    for x, (why, info) in zip(todo, res):
        hash_of[keyf(x)] = info.get("hash")
        hsh = info.get("hash")
        if hsh is not None and not why and any(hamming(hsh, k) <= a.dup for k in kept_hash):
            why = ["dup"]
        if not why and hsh is not None:
            kept_hash.append(hsh)
        if info.get("title") and not x.get("title"):
            x["title"] = info["title"]
        decisions.append({"key": keyf(x), "query": x.get("query", ""), "url": x.get("url", ""), "drop": why,
                          **{k: v for k, v in info.items() if k != "hash"}})
    drop_keys = {d["key"]: d["drop"] for d in decisions if d["drop"]}
    by_reason = {}
    for d in decisions:
        for r in d["drop"][:1]:
            by_reason[r] = by_reason.get(r, 0) + 1
    print(f"checked {len(todo)} photos in {time.time() - t0:.0f} s: drop {len(drop_keys)} ({100 * len(drop_keys) / max(1, len(todo)):.0f} %) "
          f"{by_reason}, keep {len(todo) - len(drop_keys)}")
    (P / "qa").mkdir(exist_ok=True)
    if a.dry_run:
        (P / "qa" / "prefilter_dry.json").write_text(json.dumps(decisions, ensure_ascii=False, indent=0), encoding="utf-8")
        for d in decisions:
            if d["drop"]:
                print(f'  {d["key"]} {",".join(d["drop"]):12s} [{d["query"][:28]}] {d.get("title", "")[:60]}')
        return

    # ---- apply: refill the slots from the cached candidates; files move only at the very end (a crash changes nothing)
    bin_dir = ph / "_prefilter_dropped"
    bin_dir.mkdir(exist_ok=True)
    dropped_file = ph / "dropped_urls.txt"
    dropped = set(dropped_file.read_text(encoding="utf-8").split()) if dropped_file.exists() else set()
    removed = [x for x in todo if keyf(x) in drop_keys]
    kept = [x for x in items if keyf(x) not in drop_keys]
    for x in kept:
        if x in todo:
            x["pf"] = 1
    for x in removed:
        if x.get("url"):
            dropped.add(x["url"])
    used = {x.get("url") for x in kept} | dropped
    lost = {}
    for x in removed:
        lost.setdefault((x["section"], x["sent"], x["query"]), []).append(x)
    added = []
    added_per = {}
    if lost and not a.no_refill:
        cand_dir = ph / "_cand_pf"
        cand_dir.mkdir(exist_ok=True)
        jobs = []
        for (s, t, q), xs in lost.items():
            r = titles.results(q) or titles.results((q + " " + a.suffix).strip()) or []
            cl = [c for c in r if c.get("imageUrl") and c["imageUrl"] not in used][:max(6, 4 * len(xs))]
            jobs.append(((s, t, q), xs, cl))
        got = {}
        with ThreadPoolExecutor(16) as ex:
            futs = {ex.submit(fp.fetch_to, c, q, 600, cand_dir / f"{jn:03d}_{i:02d}.jpg"): ((s, t, q), i)
                    for jn, ((s, t, q), xs, cl) in enumerate(jobs) for i, c in enumerate(cl)}
            for fu, ji in futs.items():
                try:
                    got[ji] = fu.result()
                except Exception:
                    got[ji] = None
        for (s, t, q), xs, cl in jobs:
            need = len(xs)
            k = max([p["k"] for p in items + added if p["section"] == s and p["sent"] == t] + [-1]) + 1
            for i, c in enumerate(cl):
                if need <= 0:
                    break
                r = got.get(((s, t, q), i))
                if not r or c["imageUrl"] in used:
                    continue
                pth, w_, h_, _ = r
                if not Path(pth).exists():
                    continue
                item = {"section": s, "sent": t, "k": k, "text": xs[0]["text"], "query": q, "file": str(pth), "w": w_,
                        "h": h_, "url": c["imageUrl"], "src": c.get("link", ""), "title": c.get("title", "")}
                why, info = check(item, people, titles, a)
                hsh = info.get("hash")
                if not why and hsh is not None and any(hamming(hsh, kk) <= a.dup for kk in kept_hash):
                    why = ["dup"]
                used.add(c["imageUrl"])
                decisions.append({"key": f"{s:02d}/{t:03d}_{k}", "query": q, "url": c["imageUrl"], "drop": why,
                                  "refill": True, **{kk: v for kk, v in info.items() if kk != "hash"}})
                if why:
                    dropped.add(c["imageUrl"])
                    continue
                f = ph / f"{s:02d}" / f"{t:03d}_{k}.jpg"
                shutil.move(str(pth), f)
                item["file"] = str(f.resolve())
                item["pf"] = 1
                kept.append(item); added.append(item); kept_hash.append(hsh)
                added_per[(s, t, q)] = added_per.get((s, t, q), 0) + 1
                k += 1; need -= 1
        shutil.rmtree(cand_dir, ignore_errors=True)  # only unused downloads of this run
    # ---- put photos back where the refill came up short:
    #  "small" is replace-if-possible: small-only drops return (largest first) to cover what the refill could not;
    #  and a slot never ends empty because of the prefilter: then the least bad photo returns (noface > text).
    rank = {"small": 0, "noface": 1, "text": 2}
    rescued = []

    def restore(x):
        if x in rescued:
            return False
        h0 = hash_of.get(keyf(x))
        if h0 is not None and any(hamming(h0, kk) <= a.dup for kk in kept_hash):
            return False  # a refill brought the same picture (often the bigger copy)
        if h0 is not None:
            kept_hash.append(h0)
        x["pf"] = 1
        x["pf_note"] = "prefilter put it back (no better candidate): " + ",".join(drop_keys[keyf(x)])
        dropped.discard(x.get("url"))
        kept.append(x); rescued.append(x)
        return True

    for (s, t, q), xs in lost.items():
        deficit = len(xs) - added_per.get((s, t, q), 0)
        smalls = sorted([x for x in xs if drop_keys[keyf(x)] == ["small"]], key=lambda x: -min(x["w"], x["h"]))
        for x in smalls[:max(0, deficit)]:
            restore(x)
    slots_before = {(x["section"], x["sent"]) for x in items}
    slots_now = {(x["section"], x["sent"]) for x in kept}
    for st in sorted(slots_before - slots_now):
        cands = [x for x in removed if (x["section"], x["sent"]) == st and x not in rescued
                 and set(drop_keys[keyf(x)]) <= set(rank)]
        if cands:
            restore(min(cands, key=lambda x: (max(rank[r] for r in drop_keys[keyf(x)]), -min(x["w"], x["h"]))))
    for x in removed:  # dropped files go aside, never deleted
        if x in rescued:
            continue
        try:
            shutil.move(x["file"], bin_dir / (keyf(x).replace("/", "_") + ".jpg"))
        except OSError:
            pass
    kept.sort(key=lambda p: (p["section"], p["sent"], p["k"]))
    pj.write_text(json.dumps(kept, ensure_ascii=False, indent=1), encoding="utf-8")
    dropped_file.write_text("\n".join(sorted(u for u in dropped if u)) + "\n", encoding="utf-8")
    (P / "qa" / "prefilter.json").write_text(json.dumps(decisions, ensure_ascii=False, indent=0), encoding="utf-8")
    # ---- sheets: whole sections on the first run, only the new photos on a re-run
    if not done:
        for f in (ph / "sheets").glob("sec*.jpg"):
            shutil.move(str(f), bin_dir / ("sheet_" + f.name))
        for s in sorted({x["section"] for x in kept}):
            fp.sheet([x for x in kept if x["section"] == s], ph / "sheets" / f"sec{s:02d}.jpg")
    else:
        new = [x for x in kept if x in todo or x in added]
        if new:
            fp.sheet(new, ph / "sheets" / "added.jpg")
    miss = sum(len(v) for v in lost.values()) - len(added) - len(rescued)
    print(f"refilled {len(added)}, rescued {len(rescued)}, slots still short by {max(0, miss)} photo(s); "
          f"photos.json: {len(kept)} (was {len(items)}); details qa/prefilter.json")


if __name__ == "__main__":
    main()
