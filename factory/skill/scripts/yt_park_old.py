"""ПИШЕ В YOUTUBE (без триене). Прави едно видео частно и маха насрочването му (publishAt = null), после проверява.

Ползва се само за СТАРОТО заседнало копие, след като новото качване на същия файл е насрочено и проверено
(виж references/troubleshooting.md, „Заседнала обработка“). Никога не трие нищо.

  $UP "$S/yt_park_old.py" "<канал>" <videoId>

Понякога YouTube не маха publishAt от първия път: скриптът проверява и опитва втори път.
Последният ред трябва да е „OK: <id> private publishAt=None“; иначе пусни го пак след минута и кажи на Георги, ако не става.
"""
import sys
import time
from yt_common import api

if len(sys.argv) != 3:
    sys.exit(__doc__)
c, vid = api(sys.argv[1]), sys.argv[2]
for attempt in (1, 2):
    s = c.videos().list(part="status", id=vid).execute()["items"][0]["status"]
    new = {k: s[k] for k in ("embeddable", "license", "publicStatsViewable", "selfDeclaredMadeForKids") if k in s}
    new["privacyStatus"] = "private"
    new["publishAt"] = None  # null = без насрочване
    c.videos().update(part="status", body={"id": vid, "status": new}).execute()
    time.sleep(3)
    s = c.videos().list(part="status", id=vid).execute()["items"][0]["status"]
    if s.get("privacyStatus") == "private" and not s.get("publishAt"):
        print(f"OK: {vid} private publishAt=None (опит {attempt})")
        break
    print(f"още не: {vid} {s.get('privacyStatus')} publishAt={s.get('publishAt')} (опит {attempt})")
