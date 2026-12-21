"""Прави заглавието на вече качено видео с главни букви (само заглавието, нищо друго не се променя).
    uv run --with google-api-python-client --with google-auth --with cryptography==51.0.0 python tools/yt_title_upper.py "<канал>" <video_id>
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "Claude-code" / "youtube-cloud"))
import yt_upload as y  # noqa: E402

channel, vid = sys.argv[1], sys.argv[2]
api = y.yt(y.find_channel(channel))
item = api.videos().list(part="snippet", id=vid).execute()["items"][0]
sn = item["snippet"]
new = sn["title"].upper()
if new == sn["title"]:
    print("вече е с главни:", new)
else:
    body = {"id": vid, "snippet": {k: sn[k] for k in ("title", "description", "categoryId", "tags", "defaultLanguage", "defaultAudioLanguage") if k in sn}}
    body["snippet"]["title"] = new
    api.videos().update(part="snippet", body=body).execute()
    print("заглавие:", new)
