"""САМО ЧЕТЕНЕ. Списък с качванията на канал (правило „първо провери YouTube“).

  $UP "$S/yt_uploads.py" "<канал>"                  # последните до 200: дата videoId заглавие
  $UP "$S/yt_uploads.py" "<канал>" --find "Галена коли"  # всички думи, в какъвто и да е ред (сравнява по първите 5 букви)

Изход при --find: редове с намерените или „НЯМА: <текст>“ (изходен код 0 и в двата случая).
Гледа и локалния дневник uploads.jsonl (списъкът на YouTube изостава за току-що качени): редове „(дневник)“.
Сравнението е в Python с casefold(), защото grep -i не сгъва кирилица.
"""
import json
import sys
from yt_common import api, uploads_ids, y

a = sys.argv[1:]
if not a:
    sys.exit(__doc__)
find = None
if "--find" in a:
    i = a.index("--find")
    find = a[i + 1].casefold()
    a = a[:i] + a[i + 2:]
keys = [w[:5] for w in find.split()] if find else []


def match(t):  # "успешен" трябва да хване и „УСПЕШНИЯТ“; думите не са задължително една до друга
    return all(k in t.casefold() for k in keys)


items = uploads_ids(api(a[0]))
hits, seen = 0, set()
for it in items:
    t = it["snippet"]["title"]
    seen.add(it["contentDetails"]["videoId"])
    if not match(t):
        continue
    hits += 1
    print(it["snippet"]["publishedAt"][:10], it["contentDetails"]["videoId"], t[:80])
if find and y.LOG.exists():
    channel = y.find_channel(a[0])["title"]
    for line in y.LOG.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if e.get("channel") == channel and e.get("id") not in seen and match(e.get("title", "")):
            hits += 1
            print(str(e.get("time", ""))[:10], e.get("id"), e.get("title", "")[:80], "(дневник)")
if find and not hits:
    print("НЯМА:", find)
