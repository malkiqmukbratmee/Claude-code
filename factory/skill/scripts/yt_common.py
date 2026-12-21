"""Общо за помощните YouTube скриптове на скила: зарежда качващия модул на фабриката.

Не се пуска сам. Всички yt_*.py тук се пускат така (Git Bash):
  cd "/c/Users/Ink/Desktop/za edit/projects" && . ../capcut-kit-main/env.sh >/dev/null 2>&1
  UP="uv run --quiet --with google-api-python-client --with google-auth --with cryptography==51.0.0 --with tzdata python"
  S="$HOME/.claude/skills/video-factory/scripts"
  $UP "$S/yt_status.py" "Данте Иванов" <id>
env.sh задава YT_CLIENT_SECRET_FILE и YT_TOKENS_FILE; без него токените не се намират.
"""
import sys
from pathlib import Path

YC = Path("C:/Users/Ink/Desktop/za edit/Claude-code/youtube-cloud")
sys.path.insert(0, str(YC))
import yt_upload as y  # noqa: E402


def api(channel):
    """YouTube клиент за канал по име (както е в tokens.json, напр. „Виктор Терзиев“)."""
    return y.yt(y.find_channel(channel))


def uploads_ids(c, pages=4):
    up = c.channels().list(part="contentDetails", mine=True).execute()["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
    out, tok = [], None
    for _ in range(pages):
        r = c.playlistItems().list(part="snippet,contentDetails", playlistId=up, maxResults=50, pageToken=tok).execute()
        out += r["items"]
        tok = r.get("nextPageToken")
        if not tok:
            break
    return out
