"""Първият свободен ден за дълго видео на канал, в 17:00 (правилото на Георги, 23.11).

    uv run --with google-api-python-client --with google-auth --with cryptography==51.0.0 python tools/next_slot.py "<канал>"

Днес, ако 17:00 е след поне 40 мин; иначе утре; прескача дни, в които каналът вече има дълго видео
(насрочено или публикувано в YouTube, дълго = над 3 мин). Печата „ДД.ММ.ГГГГ 17:00“ (за notion_kacvane).
"""
import datetime as dt
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "Claude-code" / "youtube-cloud"))
import yt_upload as y  # noqa: E402

SOFIA = dt.timezone(dt.timedelta(hours=2))  # зимно време (ноември–март)


def secs(iso):
    m = re.match(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso or "")
    return int(m.group(1) or 0) * 3600 + int(m.group(2) or 0) * 60 + int(m.group(3) or 0) if m else 0


def busy_days(channel):
    api = y.yt(y.find_channel(channel))
    up = api.channels().list(part="contentDetails", mine=True).execute()["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
    ids, tok = [], None
    for _ in range(3):
        r = api.playlistItems().list(part="contentDetails", playlistId=up, maxResults=50, pageToken=tok).execute()
        ids += [i["contentDetails"]["videoId"] for i in r["items"]]
        tok = r.get("nextPageToken")
        if not tok:
            break
    # 27.11: плейлистът uploads изостава за ново-качени видеа → добавяме и id-тата от локалния дневник
    try:
        import json
        title = y.find_channel(channel)["title"]
        log = Path.home() / ".config" / "youtube-cloud" / "uploads.jsonl"
        for line in log.read_text(encoding="utf-8").splitlines():
            try:
                e = json.loads(line)
            except ValueError:
                continue
            if e.get("channel") == title and e.get("id") and e["id"] not in ids:
                ids.append(e["id"])
    except OSError:
        pass
    days = set()
    for k in range(0, len(ids), 50):
        for v in api.videos().list(part="status,snippet,contentDetails", id=",".join(ids[k:k + 50])).execute()["items"]:
            if secs(v["contentDetails"]["duration"]) <= 180:
                continue
            when = v["status"].get("publishAt") or v["snippet"].get("publishedAt")
            if when:
                days.add(dt.datetime.fromisoformat(when.replace("Z", "+00:00")).astimezone(SOFIA).date())
    return days


def main():
    ch = sys.argv[1]
    busy = busy_days(ch)
    now = dt.datetime.now(SOFIA)
    d = now.date() if now < now.replace(hour=16, minute=20, second=0, microsecond=0) else now.date() + dt.timedelta(days=1)
    while d in busy:
        d += dt.timedelta(days=1)
    print(d.strftime("%d.%m.%Y") + " 17:00")


if __name__ == "__main__":
    main()
