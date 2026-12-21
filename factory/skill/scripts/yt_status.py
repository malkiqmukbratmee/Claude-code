"""САМО ЧЕТЕНЕ. Състояние на видеа след качване: обработено ли е, насрочено ли е, има ли тъмбнейл.

  $UP "$S/yt_status.py" "<канал>" <videoId> [<videoId> ...]
  $UP "$S/yt_status.py" --multi "<канал>=id1,id2" "<друг канал>=id3"

Колони: id | uploadStatus | privacy | publishAt | duration | processing | тъмбнейл | заглавие
Добре: uploadStatus=processed, duration не е P0D, publishAt = часът (UTC), privacy=private, тъмбнейл = maxres/high URL от i.ytimg.com.
Лошо: uploaded + P0D часове наред = заседнало (виж references/troubleshooting.md, „Заседнала обработка“). MISSING = няма го в канала.
"""
import sys
from yt_common import api


def show(channel, ids):
    c = api(channel)
    r = c.videos().list(part="status,snippet,contentDetails,processingDetails", id=",".join(ids)).execute()
    got = {v["id"]: v for v in r["items"]}
    for i in ids:
        v = got.get(i)
        if not v:
            print(channel, i, "MISSING")
            continue
        s, t = v["status"], v["snippet"]["thumbnails"]
        best = (t.get("maxres") or t.get("high") or {}).get("url", "-")
        print(" | ".join(map(str, [i, s.get("uploadStatus"), s.get("privacyStatus"), s.get("publishAt"),
                                   v["contentDetails"].get("duration"),
                                   v.get("processingDetails", {}).get("processingStatus"), best,
                                   v["snippet"]["title"][:45]])))


a = sys.argv[1:]
if not a:
    sys.exit(__doc__)
if a[0] == "--multi":
    for arg in a[1:]:
        ch, ids = arg.split("=", 1)
        show(ch, ids.split(","))
else:
    show(a[0], a[1:])
