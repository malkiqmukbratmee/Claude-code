"""САМО ЧЕТЕНЕ. Търси заседнали качвания (обработката не е свършила, duration P0D) в последните ~100 видеа на каналите.

  $UP "$S/yt_stuck.py" "Данте Иванов" "Код Ауто" ...
  $UP "$S/yt_stuck.py" --all          # всички канали от tokens.json

Изход на канал: „<канал>: scheduled N, unprocessed M“ и по ред за всяко заседнало
(id uploadStatus privacy publishAt duration заглавие). Видео, качено преди <30 мин, още може да се обработва: провери пак.
Пускай го веднъж на ден (напр. в първия обход след 11:00) и след всяко публикуване с проблем.
"""
import sys
from yt_common import api, uploads_ids, y

a = sys.argv[1:]
if not a:
    sys.exit(__doc__)
names = {}
if a == ["--all"]:
    names = {e["id"]: e["title"] for e in y.load_tokens().values()}
    a = list(names)
for key in a:
    ch = names.get(key, key)
    try:
        c = api(key)
        ids = [i["contentDetails"]["videoId"] for i in uploads_ids(c, pages=2)]
    except Exception as ex:  # noqa: BLE001  (напр. invalid_grant = токенът е мъртъв → yt_upload.py auth, това е на Георги)
        print(f"{ch}: ГРЕШКА {str(ex)[:120]}")
        continue
    bad, n = [], 0
    for k in range(0, len(ids), 50):
        for v in c.videos().list(part="status,contentDetails,snippet", id=",".join(ids[k:k + 50])).execute()["items"]:
            s = v["status"]
            if s.get("publishAt"):
                n += 1
            if s.get("uploadStatus") != "processed" or v["contentDetails"].get("duration") == "P0D":
                bad.append(f'  {v["id"]} {s.get("uploadStatus")} {s.get("privacyStatus")} {s.get("publishAt")} '
                           f'{v["contentDetails"].get("duration")} {v["snippet"]["title"][:40]}')
    print(f"{ch}: scheduled {n}, unprocessed {len(bad)}")
    if bad:
        print("\n".join(bad))
