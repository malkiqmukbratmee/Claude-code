"""Показва насрочените (още непубликувани) видеа на канал: само четене.
    uv run --with google-api-python-client --with google-auth --with cryptography==51.0.0 python tools/yt_scheduled.py "<канал>"
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "Claude-code" / "youtube-cloud"))
import yt_upload as y  # noqa: E402

api = y.yt(y.find_channel(sys.argv[1]))
up = api.channels().list(part="contentDetails", mine=True).execute()["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
ids, tok = [], None
for _ in range(3):
    r = api.playlistItems().list(part="contentDetails", playlistId=up, maxResults=50, pageToken=tok).execute()
    ids += [i["contentDetails"]["videoId"] for i in r["items"]]
    tok = r.get("nextPageToken")
    if not tok:
        break
for k in range(0, len(ids), 50):
    for v in api.videos().list(part="status,snippet,contentDetails", id=",".join(ids[k:k + 50])).execute()["items"]:
        pa = v["status"].get("publishAt")
        if pa:
            print(pa, v["contentDetails"]["duration"], v["id"], v["snippet"]["title"][:60])
