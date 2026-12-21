"""Проверка след integrate.py: лист с кадри около шевовете и сила на звука преди/в/след клипа.
    uv run python integrate_check.py <папка> <out.png>"""
import json, re, subprocess, sys
from pathlib import Path

proj, outpng = Path(sys.argv[1]), sys.argv[2]
item = json.loads((proj / "plan_long.json").read_text(encoding="utf-8"))[0]
f, t, D = item["file"], item["integration"]["at"], item["integration"]["length"]
tmp = Path(outpng).parent
pts = [t - 1.5, t + 0.5, t + D / 2, t + D - 0.5, t + D + 0.5, t + D + 2.5]
for i, p in enumerate(pts):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{p:.2f}", "-i", f, "-frames:v", "1", "-vf", "scale=480:-1",
                    str(tmp / f"j{i}.png")], check=True)
ins = sum([["-i", str(tmp / f"j{i}.png")] for i in range(6)], [])
subprocess.run(["ffmpeg", "-v", "error", "-y", *ins, "-filter_complex", "[0][1][2]hstack=3[a];[3][4][5]hstack=3[b];[a][b]vstack",
                outpng], check=True)
for name, ss, d in (("преди", t - 20, 18), ("клип", t + 1, D - 2), ("след", t + D + 1, 18)):
    r = subprocess.run(["ffmpeg", "-v", "info", "-ss", f"{ss:.2f}", "-t", f"{d:.2f}", "-i", f, "-af", "ebur128", "-f", "null", "-"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    m = re.findall(r"I:\s+(-?[\d.]+) LUFS", r.stderr)
    print(name, m[-1] if m else "?", "LUFS")
