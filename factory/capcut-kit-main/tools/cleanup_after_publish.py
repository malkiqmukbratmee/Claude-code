"""Чистене след насрочване (Георги 24.11): щом дългото И всички шортове са качени/насрочени,
местим в Кошчето всичко, което видеото е ползвало: експортите, черновите в CapCut, снимките,
войса, whisper и т.н. В папката на проекта остават само *.json и *.txt (за справка).

  uv run python cleanup_after_publish.py <Папка> [--apply]
  uv run python cleanup_after_publish.py --all [--apply]

Без --apply само показва. Пропуска папка, ако:
  - дългото или някой шорт не е в uploads.jsonl (не е качен),
  - има *.pending.json (шортове чакат квота),
  - папката е в списъците за чакащи (тъмбнейл, частни, дубликати) — файловете трябват за ново качване.
Кошче, не окончателно триене: всичко се връща от Кошчето.
"""
import json, os, subprocess, sys, datetime as dt
from pathlib import Path

ZA = Path("C:/Users/Ink/Desktop/za edit")
PROJ = ZA / "projects"
LOG = Path(os.environ.get("YT_UPLOAD_LOG", Path.home() / ".config/youtube-cloud/uploads.jsonl"))
WAIT_LISTS = ["private_wait_thumb.txt", "uploaded_no_thumb.txt", "ready_waiting_thumb.txt",
              "terziev_hold_duplicates.txt"]
KEEP_EXT = {".json", ".txt"}


def norm(p):
    return str(p).replace("\\", "/").lower().strip()


def uploaded_files():
    out = set()
    if LOG.exists():
        for line in LOG.read_text(encoding="utf-8").splitlines():
            try:
                out.add(norm(json.loads(line)["file"]))
            except Exception:
                pass
    return out


def waiting():
    names = set()
    for f in WAIT_LISTS:
        p = PROJ / f
        if p.exists():
            for line in p.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    names.add(line.split("|")[0].strip())
    return names


def load(p):
    if not p.exists():
        return []
    d = json.loads(p.read_text(encoding="utf-8"))
    return d if isinstance(d, list) else [d]


def plan_targets(folder, ups, wait):
    """Връща (причина за пропуск или None, списък с пътища за Кошчето)."""
    P = PROJ / folder
    if folder in wait:
        return "чака (списък)", []
    if (P / "CLEANED.txt").exists():
        return "вече почистено", []
    longs, shorts = load(P / "plan_long.json"), load(P / "plan_shorts.json")
    if not longs:
        return "няма plan_long.json", []
    if longs[0].get("channel") in ("Виктор Терзиев", "Константин Игнатов"):  # без шортове
        shorts = []
    if any(f.name.endswith(".pending.json") and not f.name.endswith(".done.json") for f in P.glob("*.pending.json")):
        return "шортове чакат квота", []
    for x in longs + shorts:
        if norm(x["file"]) not in ups:
            return f"не е качено: {Path(x['file']).name}", []
    if not any(x.get("notion_kacvane") or x.get("publish_at") for x in longs):
        return "дългото не е насрочено", []
    t = set()
    for x in longs + shorts:
        t.add(x["file"])
        for l in x.get("local", []):
            if norm(l) != norm(P) and not norm(l).startswith(norm(P) + "/"):
                t.add(l)
    for f in P.iterdir():  # в проекта: всичко освен *.json / *.txt
        if f.is_dir() or f.suffix.lower() not in KEEP_EXT:
            t.add(str(f))
    return None, sorted(p for p in t if Path(p).exists())


def to_recycle_bin(paths):
    lst = PROJ / ".cleanup_list.txt"
    lst.write_text("\n".join(str(Path(p)) for p in paths), encoding="utf-8")
    ps = (
        "Add-Type -AssemblyName Microsoft.VisualBasic;"
        f"Get-Content -Encoding UTF8 '{lst}' | ForEach-Object {{"
        " try { if (Test-Path -LiteralPath $_ -PathType Container) {"
        " [Microsoft.VisualBasic.FileIO.FileSystem]::DeleteDirectory($_,'OnlyErrorDialogs','SendToRecycleBin') }"
        " else { [Microsoft.VisualBasic.FileIO.FileSystem]::DeleteFile($_,'OnlyErrorDialogs','SendToRecycleBin') } }"
        " catch { Write-Output ('НЕ: ' + $_) } }"
    )
    r = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, encoding="utf-8", errors="replace")
    lst.unlink(missing_ok=True)
    return r.stdout.strip()


def size(p):
    p = Path(p)
    if p.is_file():
        return p.stat().st_size
    return sum(f.stat().st_size for f in p.rglob("*") if f.is_file())


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    apply = "--apply" in sys.argv
    folders = sorted(d.name for d in PROJ.iterdir() if d.is_dir() and (d / "plan_long.json").exists()) \
        if "--all" in sys.argv else args
    ups, wait = uploaded_files(), waiting()
    total = 0
    for folder in folders:
        why, t = plan_targets(folder, ups, wait)
        if why:
            if not "--all" in sys.argv or why not in ("вече почистено", "чака (списък)"):
                print(f"{folder}: пропуснато ({why})")
            continue
        mb = sum(size(p) for p in t) / 1e6
        total += mb
        print(f"{folder}: {len(t)} неща, {mb:.0f} MB" + ("" if apply else " (пробно)"))
        if apply and t:
            err = to_recycle_bin(t)
            left = [p for p in t if Path(p).exists()]
            if err:
                print("  " + err[:500])
            (PROJ / folder / "CLEANED.txt").write_text(
                f"{dt.datetime.now():%d.%m.%Y %H:%M} в Кошчето: {len(t) - len(left)} от {len(t)}\n" + "\n".join(t),
                encoding="utf-8")
            if left:
                (PROJ / folder / "CLEANED.txt").unlink()  # пак следващия път (CapCut държи файл и т.н.)
                print(f"  останаха {len(left)} (заети), пак следващия път")
            with open(PROJ / "cleanup_log.txt", "a", encoding="utf-8") as f:
                f.write(f"{dt.datetime.now():%d.%m.%Y %H:%M}|{folder}|{mb:.0f} MB|{len(t) - len(left)}/{len(t)}\n")
    print(f"общо {total / 1000:.1f} GB")


if __name__ == "__main__":
    main()
