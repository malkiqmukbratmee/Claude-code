"""Освобождава място ВЕДНАГА (Георги, 22.11.2026): трие окончателно материалите на видеа, които вече са качени/насрочени.

    uv run python freeup.py            # само показва колко ще освободи
    uv run python freeup.py --apply    # трие (окончателно, без Кошче)

Пази: всичко на видеа, които чакат тъмбнейл/насрочване (private_wait_thumb, ready_waiting_thumb),
файлове в *.pending.json (още некачени шортове), проекти в работа (без качено дълго видео),
и малките файлове на всеки проект (json, txt, тъмбнейли). Никога не пипа YouTube.
Чернови на CapCut се трият само ако CapCut не е пуснат.
"""
import json, os, shutil, subprocess, sys
from pathlib import Path

ZA = Path(r"C:/Users/Ink/Desktop/za edit")
PROJ = ZA / "projects"
LOG = Path.home() / ".config" / "youtube-cloud" / "uploads.jsonl"
DRAFTS = Path(r"C:/Users/Ink/AppData/Local/CapCut/User Data/Projects/com.lveditor.draft")
HEAVY_DIRS = ("photos", "chunks", "whisper", "export-shots", "cache", "frames")
HEAVY_EXT = {".wav", ".mp3", ".mp4", ".m4a", ".mov", ".aac", ".flac", ".webm"}
APPLY = "--apply" in sys.argv


def norm(p):
    return str(Path(p)).replace("\\", "/").lower()


def size(p):
    if p.is_file():
        return p.stat().st_size
    return sum(f.stat().st_size for f in p.rglob("*") if f.is_file())


recs = [json.loads(l) for l in LOG.read_text(encoding="utf-8").splitlines() if l.strip()]
uploaded_files = {norm(r["file"]) for r in recs if r.get("url") and r.get("file")}

# защитени проекти: чакат тъмбнейл/насрочване или са в работа
protected = set()
for lst in ("private_wait_thumb.txt", "ready_waiting_thumb.txt"):
    f = PROJ / lst
    if f.exists():
        protected |= {l.split("|")[0].strip() for l in f.read_text(encoding="utf-8").splitlines() if l.strip()}
protected_files = set()
for d in PROJ.iterdir():
    if not d.is_dir():
        continue
    for pj in d.glob("plan_*.json"):
        try:
            items = json.loads(pj.read_text(encoding="utf-8"))
        except Exception:
            continue
        for it in items if isinstance(items, list) else []:
            if not isinstance(it, dict):
                continue
            if "pending" in pj.name and not pj.name.endswith(".done.json"):
                protected.add(d.name)
                for k in ("file", "file_orig"):
                    if it.get(k):
                        protected_files.add(norm(it[k]))
            if d.name in protected:
                for k in ("file", "file_orig"):
                    if it.get(k):
                        protected_files.add(norm(it[k]))

# готови проекти: дългото им видео е качено и не са защитени
done = []
for d in sorted(PROJ.iterdir()):
    pl = d / "plan_long.json"
    if not d.is_dir() or d.name in protected or not pl.exists():
        continue
    try:
        item = json.loads(pl.read_text(encoding="utf-8"))[0]
    except Exception:
        continue
    if norm(item.get("file", "")) in uploaded_files:
        done.append(d)

targets = []
# 1) качени експорти (дълги и шортове), които не са защитени
for f in uploaded_files:
    p = Path(f)
    if f not in protected_files and p.exists():
        targets.append(p)
# 2) тежките неща в готовите проекти
for d in done:
    for sub in HEAVY_DIRS:
        if (d / sub).exists():
            targets.append(d / sub)
    for f in d.rglob("*"):
        if f.is_file() and f.suffix.lower() in HEAVY_EXT and not any(part in HEAVY_DIRS for part in f.relative_to(d).parts):
            targets.append(f)
# 3) чернови на CapCut на готовите проекти (само ако CapCut е затворен)
capcut_on = "CapCut.exe" in subprocess.run(["tasklist"], capture_output=True, text=True, errors="replace").stdout
draft_targets = []
for d in done:
    item = json.loads((d / "plan_long.json").read_text(encoding="utf-8"))[0]
    for loc in item.get("local", []):
        p = Path(loc)
        if p.is_dir() and norm(DRAFTS) in norm(p):
            draft_targets.append(p)
    for dd in DRAFTS.glob(d.name + "*"):
        draft_targets.append(dd)
draft_targets = sorted(set(draft_targets))

total = sum(size(t) for t in targets)
dtotal = sum(size(t) for t in draft_targets)
print(f"готови проекти: {len(done)}; защитени: {len(protected)} ({', '.join(sorted(protected))})")
print(f"за триене: {len(targets)} файла/папки, {total/1e9:.1f} GB; чернови CapCut: {len(draft_targets)}, {dtotal/1e9:.1f} GB"
      + (" (CapCut е пуснат: черновите се пропускат)" if capcut_on else ""))
if APPLY:
    freed = 0
    for t in targets:
        s = size(t)
        try:
            shutil.rmtree(t) if t.is_dir() else t.unlink()
            freed += s
        except Exception as e:
            print("не се изтри:", t, e)
    if not capcut_on:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from cleanup import forget_draft
        for t in draft_targets:
            s = size(t)
            try:
                shutil.rmtree(t); forget_draft(t); freed += s
            except Exception as e:
                print("не се изтри:", t, e)
    print(f"освободено: {freed/1e9:.1f} GB")
