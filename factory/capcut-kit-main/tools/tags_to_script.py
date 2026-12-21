"""Прави script.txt от script_tags.txt: „N. Заглавие“ за частите и изреченията без таговете."""
import re
import sys
from pathlib import Path

P = Path(sys.argv[1] if len(sys.argv) > 1 else ".")
TAG = re.compile(r"\s*\[[^\]|]+\|\d+\]")
out, sec, first = [], None, False
for line in (P / "script_tags.txt").read_text(encoding="utf-8").splitlines():
    line = line.strip()
    if not line:
        continue
    if line.startswith("#"):
        m = re.match(r"#\s*(\d+)\s+(.*)", line)
        if out:
            out.append("")
        sec = int(m.group(1))
        first = sec > 0
        if first:
            out.append(f"{sec}. {m.group(2).rstrip('.?!')}")
        continue
    if first:
        first = False  # първият ред на номерирана част е заглавието, вече е записано
        continue
    out.append(TAG.sub("", line).strip())
(P / "script.txt").write_text("\n".join(out) + "\n", encoding="utf-8")
print("редове", len(out))
