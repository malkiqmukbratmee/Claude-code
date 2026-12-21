"""Маха насрочването на видео и го оставя скрито (private). Нищо не се трие.
    uv run --with google-api-python-client --with google-auth --with cryptography==51.0.0 python tools/yt_unschedule.py "<канал>" <video_id>
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "Claude-code" / "youtube-cloud"))
import yt_upload as y  # noqa: E402

channel, vid = sys.argv[1], sys.argv[2]
api = y.yt(y.find_channel(channel))
item = api.videos().list(part="status", id=vid).execute()["items"][0]
st = item["status"]
st.pop("publishAt", None)
st["privacyStatus"] = "private"
api.videos().update(part="status", body={"id": vid, "status": st}).execute()
print("скрито, без насрочване:", vid)
