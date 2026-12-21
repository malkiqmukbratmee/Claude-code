"""Сменя само заглавието на качено видео (с ГЛАВНИ букви). Нищо друго не се пипа.
    uv run --with google-api-python-client --with google-auth --with cryptography==51.0.0 python tools/yt_set_title.py "<канал>" <video_id> "<заглавие>"
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "Claude-code" / "youtube-cloud"))
import yt_upload as y  # noqa: E402

channel, vid, title = sys.argv[1], sys.argv[2], sys.argv[3].upper()
api = y.yt(y.find_channel(channel))
sn = api.videos().list(part="snippet", id=vid).execute()["items"][0]["snippet"]
body = {"id": vid, "snippet": {k: sn[k] for k in ("title", "description", "categoryId", "tags", "defaultLanguage", "defaultAudioLanguage") if k in sn}}
body["snippet"]["title"] = title
api.videos().update(part="snippet", body=body).execute()
print(vid, "->", title)
