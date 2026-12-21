"""САМО ЧЕТЕНЕ. Кратък изход от factory_status.py + капаните, които той не вижда. Вика се от state.sh.

Флагове:
  НЕ ПРОИЗВЕЖДАЙ  страницата е в друг списък (напр. ready_waiting_thumb под друго име) или е два пъти в registry
  ВЕЧЕ КАЧЕНО     папката има CLEANED.txt или файлът от plan_long.json е в uploads.jsonl (довърши и махни реда)
  БЕЗ ОПУС ПРОВЕРКА  има stage_B.txt, няма qa/banned_photos.txt и stage_M.txt (промпт 3 преди M)
  БЕЗ stage_M     „publish/park“, но рендерът/проверките не са потвърдени (промпт 5)
  БЕЗ РЕКЛАМА     Терзиев: plan_long.json още не сочи „- ИНТ.mp4“
"""
import json
import subprocess
import sys
from pathlib import Path

Z = Path("C:/Users/Ink/Desktop/za edit")
P = Z / "projects"
LISTS = ["ready_waiting_thumb.txt", "private_wait_thumb.txt", "uploaded_no_thumb.txt", "skip_uploaded.txt",
         "dropped_by_georgi.txt", "terziev_hold_duplicates.txt"]


def read(p):
    return p.read_text(encoding="utf-8", errors="replace") if p.exists() else ""


def norm(s):
    return str(s).replace("\\", "/").lower()


def plan_file(d):
    try:
        pl = json.loads(read(d / "plan_long.json"))
        return (pl[0] if isinstance(pl, list) else pl)["file"]
    except Exception:  # noqa: BLE001
        return ""


uploaded = set()
for line in read(Path.home() / ".config" / "youtube-cloud" / "uploads.jsonl").splitlines():
    try:
        uploaded.add(norm(json.loads(line)["file"]))
    except Exception:  # noqa: BLE001
        pass
pages = [l.split("|")[1] for l in read(P / "registry.tsv").splitlines() if "|" in l and not l.startswith("#")]
texts = {f: read(P / f) for f in LISTS}

r = subprocess.run([sys.executable, str(Z / "capcut-kit-main" / "tools" / "factory_status.py")],
                   capture_output=True, text=True, encoding="utf-8", errors="replace")
if r.returncode:
    print(r.stderr[-600:])
fresh = []  # download/whisper: много редове → на един ред
for line in r.stdout.splitlines():
    f = line.split("|")
    if len(f) != 6:
        continue
    name, step, ch, title, page, thumb = f
    d = P / name
    flags = []
    hit = [k for k, t in texts.items() if page in t and not (k == "ready_waiting_thumb.txt" and step.startswith("waiting"))]
    if hit or pages.count(page) > 1:
        flags.append("НЕ ПРОИЗВЕЖДАЙ (" + (", ".join(hit) or "дубъл в registry") + ")")
    pf = plan_file(d)
    if (d / "CLEANED.txt").exists() or (pf and norm(pf) in uploaded):
        flags.append("ВЕЧЕ КАЧЕНО")
    if (d / "stage_B.txt").exists() and not (d / "qa" / "banned_photos.txt").exists() and not (d / "stage_M.txt").exists():
        flags.append("БЕЗ ОПУС ПРОВЕРКА")
    if step.split()[0] in ("publish", "park"):
        if not (d / "stage_M.txt").exists():
            flags.append("БЕЗ stage_M")
        if ch == "Виктор Терзиев" and " - ИНТ.mp4" not in pf:
            flags.append("БЕЗ РЕКЛАМА")
    th = "тъмб" if thumb != "NONE" else "без тъмб"
    if step in ("download", "whisper") and not flags:
        fresh.append(f"{name}{'*' if thumb != 'NONE' else ''}")
        continue
    print(f"{name}|{step}|{ch}|{th}" + ("  <<< " + "; ".join(flags) if flags else ""))
if fresh:
    print(f"download/whisper ({len(fresh)}, по реда в registry; * = с тъмбнейл): " + ", ".join(fresh))
