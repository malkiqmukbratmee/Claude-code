"""Почистване на диска на Windows: файловете на видеа, публикувани преди поне 4 седмици, отиват в Кошчето.

    uv run --with send2trash python tools/cleanup.py          # само показва
    uv run --with send2trash python tools/cleanup.py --apply  # премества в Кошчето

Чете ~/.config/youtube-cloud/uploads.jsonl (записва го yt_upload.py, полето "local" са файловете на видеото).
Никога не пипа YouTube и не изпразва Кошчето. Чернови на CapCut не се пипат, докато CapCut е отворен.
Вече почистените записи се помнят в cleanup-done.txt до дневника.
"""
import datetime as dt
import json
import os
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ccdraft as cc  # noqa: E402

LOG = Path(os.environ.get("YT_UPLOAD_LOG", Path.home() / ".config" / "youtube-cloud" / "uploads.jsonl"))
DONE = LOG.with_name("cleanup-done.txt")
WEEKS = 4


def size(p):
    if p.is_file():
        return p.stat().st_size
    return sum(f.stat().st_size for f in p.rglob("*") if f.is_file())


def forget_draft(folder):
    """Маха записа на черновата от списъка на CapCut (CapCut е затворен)."""
    rp = cc.ROOT / "root_meta_info.json"
    root = json.loads(rp.read_text(encoding="utf-8"))
    fp = cc.posix(folder)
    root["all_draft_store"] = [e for e in root["all_draft_store"] if e.get("draft_fold_path") != fp]
    root["draft_ids"] = len(root["all_draft_store"])
    rp.write_text(json.dumps(root, ensure_ascii=False), encoding="utf-8")


def main():
    apply = "--apply" in sys.argv
    if not LOG.exists():
        print("Няма дневник на качванията, няма какво да се чисти.")
        return
    done = set(DONE.read_text(encoding="utf-8").split()) if DONE.exists() else set()
    now = dt.datetime.now(dt.timezone.utc)
    capcut_open = cc.is_running()
    count = bytes_ = 0
    for line in LOG.read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        if not r.get("publish_at") or r["id"] in done:
            continue
        when = dt.datetime.fromisoformat(r["publish_at"])
        if now - when < dt.timedelta(weeks=WEEKS):
            continue
        ok = True
        for item in r.get("local", []):
            p = Path(item)
            if not p.exists():
                continue
            is_draft = cc.ROOT in p.parents
            if is_draft and capcut_open:
                ok = False
                print("пропуснато, CapCut е отворен:", p)
                continue
            bytes_ += size(p)
            count += 1
            print(("в Кошчето: " if apply else "ще отиде в Кошчето: ") + str(p))
            if apply:
                from send2trash import send2trash
                send2trash(str(p))
                if is_draft:
                    forget_draft(p)
        if apply and ok:
            with DONE.open("a", encoding="utf-8") as f:
                f.write(r["id"] + "\n")
    print(f"{count} неща, {bytes_ / 1e9:.1f} GB" if count else "Няма какво да се чисти.")
    shutil.disk_usage(Path.home())


if __name__ == "__main__":
    main()
