"""photo_library.py: library of photos a stage B review APPROVED for a person, to reuse before searching again.

  PL() { uv run --quiet --with pillow --with requests --with numpy python "$CAPCUT_KIT/tools/photo_library.py" "$@"; }
  PL find "Кубрат Пулев" [--json] [--limit 40]      # verified photos of the person (Cyrillic or Latin, surname is enough)
  PL harvest <project> [--exclude 08/002_2,...] [--dry-run]   # import a FINISHED project's approved photos
  PL add "<person>" <file> --url <image url> [--src <page url>] [--title "<page title>"] [--year 2024] [--project X]
  PL list                                          # people and photo counts

Library: za edit/photo_library/<person-slug>/<file>.jpg + za edit/photo_library/index.tsv with the columns
  person  slug  file  image_url  page_url  page_title  year  verified_by  date  hash
Files are COPIED from the project (projects are cleaned after 4 weeks). Duplicates (same url or near-same picture) are skipped.

harvest takes only photos that are safe to reuse for that person:
  - the project is finished (stage_B.txt exists) and the photo is in the final photos/photos.json (= approved by the review),
    not a reuse/crop entry and not in --exclude;
  - the slot's sentence names exactly ONE person (name_queries.json people + "First Surname" pairs), the photo's query names
    that same person, and the source page title names that person (Cyrillic/Latin, fuzzy) -> identity confirmed twice.
Use in stage B: before find_photos, `PL find "<name>"` for each main person; put the paths into photos.json as reuse entries
(query "REUSE lib", absolute file path) where they fit the sentence. They are already approved, the review only checks fit.
"""
import argparse
import csv
import datetime
import hashlib
import json
import re
import shutil
import sys
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
import photo_prefilter as pf  # noqa: E402  (names, titles)
import find_photos as fp  # noqa: E402  (phash)

ZA = pf.ZA
LIB = ZA / "photo_library"
INDEX = LIB / "index.tsv"
COLS = ["person", "slug", "file", "image_url", "page_url", "page_title", "year", "verified_by", "date", "hash"]
SLUG = {'а': 'a', 'б': 'b', 'в': 'v', 'г': 'g', 'д': 'd', 'е': 'e', 'ж': 'zh', 'з': 'z', 'и': 'i', 'й': 'y', 'к': 'k',
        'л': 'l', 'м': 'm', 'н': 'n', 'о': 'o', 'п': 'p', 'р': 'r', 'с': 's', 'т': 't', 'у': 'u', 'ф': 'f', 'х': 'h',
        'ц': 'ts', 'ч': 'ch', 'ш': 'sh', 'щ': 'sht', 'ъ': 'a', 'ь': 'y', 'ю': 'yu', 'я': 'ya'}


def slug(name):
    s = "".join(SLUG.get(c, c) for c in name.lower())
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-") or "unknown"


def read_index():
    if not INDEX.exists():
        return []
    with INDEX.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f, delimiter="\t"))


def write_index(rows):
    LIB.mkdir(parents=True, exist_ok=True)
    tmp = INDEX.with_suffix(".tmp")
    with tmp.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, COLS, delimiter="\t", extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({k: str(r.get(k, "")).replace("\t", " ").replace("\n", " ") for k in COLS})
    tmp.replace(INDEX)


def person_rows(rows, name):
    """Rows whose person matches the name: every name token that looks like a surname/stage name must hit."""
    toks = [t for t in pf.tokens(name) if len(t) >= 3]
    key = toks[-1] if toks else name
    out = []
    for r in rows:
        if pf.name_hit(key, r["person"]) and (len(toks) < 2 or pf.name_hit(toks[0], r["person"]) or
                                            len(pf.tokens(r["person"])) < 2):
            out.append(r)
    return out


def add_photo(rows, person, file, image_url="", page_url="", title="", year="", project="", dry=False):
    """Copy one photo into the library; returns the row or None if it is a duplicate."""
    file = Path(file)
    if not file.exists():
        return None, "missing file"
    # same person already in the library under a fuller name ("Копривленски" -> "Стоян Копривленски")
    pt = pf.tokens(person)
    if len(pt) == 1:
        full = {r["person"] for r in rows if len(pf.tokens(r["person"])) == 2 and pf.lat(pf.tokens(r["person"])[-1]) == pf.lat(pt[0])}
        if len(full) == 1:
            person = full.pop()
    mine = [r for r in rows if r["slug"] == slug(person)]
    if image_url and any(r["image_url"] == image_url for r in mine):
        return None, "same url"
    try:
        h = fp.phash(Image.open(file))
    except Exception:
        return None, "unreadable"
    if any(r.get("hash") and bin(int(r["hash"]) ^ h).count("1") <= 6 for r in mine):
        return None, "near duplicate"
    d = LIB / slug(person)
    name = f"{(project or 'manual')}_{hashlib.sha1((image_url or str(file)).encode('utf-8')).hexdigest()[:10]}{file.suffix.lower() or '.jpg'}"
    row = {"person": person, "slug": slug(person), "file": f"{slug(person)}/{name}", "image_url": image_url,
           "page_url": page_url, "page_title": title, "year": year, "verified_by": project,
           "date": datetime.date.today().isoformat(), "hash": str(h)}
    if not dry:
        d.mkdir(parents=True, exist_ok=True)
        shutil.copy2(file, d / name)
    rows.append(row)
    return row, "added"


YEAR = re.compile(r"\b(19[5-9]\d|20[0-4]\d)\b")


STRICT_SURNAME = re.compile(r"(ов|ев|ова|ева|ски|ска|цки|цка|иев|иева|ович|евич|ov|ev|ova|eva|ski|ska|sky|ovic|ović)$", re.I)
CYRW = re.compile(r"[а-яА-Я]")


def _is_first(t, people, alias):
    """Looks like a first name: capitalised word, not ALL CAPS, not a surname form (Стоян/Мартин are first names),
    not a club/place, not a person token."""
    return (t[:1].isupper() and t.isalpha() and not t.isupper() and not STRICT_SURNAME.search(t) and t not in pf.STOP
            and not any(pf.lat(t) == pf.lat(k) for k in list(people) + list(alias)))


def _is_surname_tok(t, people):
    return t[:1].isupper() and t.isalpha() and not t.isupper() and t not in pf.STOP and (
        pf.SURNAME.search(t) or any(pf.name_hit(k, t) for k in people))


def mentions(text, people, alias, known_firsts=None):
    """People named in a text: {surname/person token: first name or ''}. 'Стоян Копривленски' -> {Копривленски: Стоян}.
    In sentences/titles a word before a surname counts as a first name only if the queries use it as one
    (known_firsts), so "Тогава Преслава" is not a person called Тогава."""
    tt = pf.tokens(text)
    out = {}
    used = set()
    for i in range(len(tt) - 1):
        a_, b_ = tt[i], tt[i + 1]
        if known_firsts is not None and pf.lat(a_) not in known_firsts:
            continue
        if (_is_first(a_, people, alias) and _is_surname_tok(b_, people) and len(b_) >= 4
                and bool(CYRW.search(a_)) == bool(CYRW.search(b_))):  # "Darryl Вердонк" is not a pair
            key = next((k for k in people if pf.name_hit(k, b_)), b_)
            out[key] = a_
            used |= {i, i + 1}
    for i, t in enumerate(tt):
        if i in used:
            continue
        for k in people:
            if pf.name_hit(k, t) and not any(pf.name_hit(k, o) or pf.name_hit(o, k) for o in out):
                out.setdefault(k, "")
        for al, k in alias.items():
            if pf.name_hit(al, t) and not any(pf.name_hit(k, o) for o in out):
                out.setdefault(k, "")
    # a first-name token that is itself a person token next to its surname ("Иво Андонов") is one person
    for k in list(out):
        if len(out) > 1 and not pf.SURNAME.search(k) and any(
                pf.name_hit(k, tt[i]) and i + 1 < len(tt) and any(pf.name_hit(o, tt[i + 1]) for o in out if o != k)
                for i in range(len(tt))):
            del out[k]
    return out


def harvest(P, exclude, dry, verbose=False):
    if not (P / "stage_B.txt").exists():
        sys.exit(f"{P.name}: no stage_B.txt — harvest only finished projects")
    items = json.loads((P / "photos/photos.json").read_text(encoding="utf-8"))
    people, alias = pf.project_people(P, with_alias=True)   # token -> full name, alias token -> person token
    for x in items:  # surnames from the queries ("Виктор Акимов ..."), so a sentence naming them counts as a person
        for p in pf.query_people(x.get("query", ""), {}):
            if not any(pf.name_hit(k, p) for k in people):
                people[p] = p
    # first names known for each person token (sentences + queries); >1 different first names -> ambiguous
    firsts = {}
    for x in items:
        if re.match(r"^\s*(reuse|crop)", x.get("query", ""), re.I):
            continue
        for k, f in mentions(x.get("query", ""), people, alias).items():
            if f and CYRW.search(f):  # labels in Cyrillic; Latin queries ("Buakaw Banchamek Koprivlenski") are unreliable
                firsts.setdefault(k, set()).add(f)
    kf = {pf.lat(f) for fs in firsts.values() for f in fs}
    firsts = {k: {f for f in fs} for k, fs in firsts.items()}
    titles = pf.Titles(P)
    for q in {x.get("query", "") for x in items}:
        titles.query(q)
    rows = read_index()
    keyf = lambda p: f'{p["section"]:02d}/{p["sent"]:03d}_{p["k"]}'
    stats = {}
    seen_files = set()

    def bump(k):
        stats[k] = stats.get(k, 0) + 1

    for x in items:
        k = keyf(x)
        q = x.get("query", "")
        if k in exclude:
            bump("excluded"); continue
        if re.match(r"^\s*(reuse|crop)\b", q, re.I) or x["file"] in seen_files:
            bump("reuse"); continue
        seen_files.add(x["file"])
        m = mentions(x.get("text", ""), people, alias, kf)
        if len(m) != 1:
            bump("sentence_not_one_person"); continue
        who, first = next(iter(m.items()))
        if not first:
            fs = set()
            for f in sorted(firsts.get(who, set())):
                if not any(pf.name_hit(f, g) for g in fs):
                    fs.add(f)
            if len(fs) > 1:
                bump("ambiguous_first_name"); continue
            first = next(iter(fs)) if fs else ""
            if not first and len(pf.tokens(people.get(who, ""))) == 2:
                first = pf.tokens(people[who])[0]
        mq = mentions(q, people, alias)
        if not pf.name_hit(who, q) or any(not pf.name_hit(who, o) for o in mq) or (mq.get(who) and first and
                                                                                  pf.lat(mq[who]) != pf.lat(first)):
            bump("query_other"); continue  # searched for somebody else too, or for another first name
        c = titles.get(x.get("url", "")) or {}
        title = x.get("title") or c.get("title", "")
        if not title or not pf.name_hit(who, title):
            bump("title_unconfirmed"); continue
        mt = mentions(title, people, alias, kf)
        if mt.get(who) and first and pf.lat(mt[who]) != pf.lat(first):
            bump("title_other_first_name"); continue
        y = YEAR.findall(q) or YEAR.findall(title)
        name = f"{first} {who}".strip() if pf.SURNAME.search(who) or first else who
        row, why = add_photo(rows, name, x["file"], x.get("url", ""), x.get("src", ""), title, y[0] if y else "", P.name, dry)
        bump(why)
        if verbose and row:
            print(f"  + {k} {name} | {q[:40]} | {title[:60]}")
    if not dry:
        write_index(rows)
    per = {}
    for r in rows:
        if r["verified_by"] == P.name:
            per[r["person"]] = per.get(r["person"], 0) + 1
    print(f"{P.name}: {len(items)} photos -> added {stats.get('added', 0)}" + (" (dry run)" if dry else ""))
    print("  skipped:", {k: v for k, v in stats.items() if k != "added"})
    print("  per person:", per)


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("find"); f.add_argument("name"); f.add_argument("--json", action="store_true")
    f.add_argument("--limit", type=int, default=60)
    h = sub.add_parser("harvest"); h.add_argument("project"); h.add_argument("--exclude", default="")
    h.add_argument("--dry-run", action="store_true"); h.add_argument("-v", action="store_true")
    ad = sub.add_parser("add"); ad.add_argument("person"); ad.add_argument("file"); ad.add_argument("--url", default="")
    ad.add_argument("--src", default=""); ad.add_argument("--title", default=""); ad.add_argument("--year", default="")
    ad.add_argument("--project", default="manual")
    sub.add_parser("list")
    a = ap.parse_args()
    if a.cmd == "find":
        rows = person_rows(read_index(), a.name)[:a.limit]
        if a.json:
            out = []
            for r in rows:
                fpath = LIB / r["file"]
                try:
                    w, h_ = Image.open(fpath).size
                except Exception:
                    continue
                out.append({"file": str(fpath.resolve()), "w": w, "h": h_, "url": r["image_url"], "src": r["page_url"],
                            "title": r["page_title"], "query": f"REUSE lib {r['person']}", "year": r["year"],
                            "verified_by": r["verified_by"]})
            print(json.dumps(out, ensure_ascii=False, indent=1))
        else:
            if not rows:
                print(f"no verified photos for {a.name}")
            for r in rows:
                print(f"{LIB / r['file']} | {r['year'] or '----'} | {r['verified_by']} | {r['page_title'][:70]}")
            if rows:
                print(f"-- {len(rows)} verified photos of {rows[0]['person']}")
    elif a.cmd == "harvest":
        harvest(Path(a.project).resolve(), {x.strip() for x in a.exclude.split(",") if x.strip()}, a.dry_run, a.v)
    elif a.cmd == "add":
        rows = read_index()
        row, why = add_photo(rows, a.person, a.file, a.url, a.src, a.title, a.year, a.project)
        if row:
            write_index(rows)
        print(why, row["file"] if row else "")
    elif a.cmd == "list":
        per = {}
        for r in read_index():
            per[r["person"]] = per.get(r["person"], 0) + 1
        for p, n in sorted(per.items(), key=lambda x: -x[1]):
            print(f"{n:4d}  {p}")


if __name__ == "__main__":
    main()
