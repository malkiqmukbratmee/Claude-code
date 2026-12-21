"""Вмъква интеграция (рекламен клип) в дългото видео след края на параграф 2, точно преди картата на параграф 3.
Георги, 22.11.2026: само канал БГ ФУТБОЛ (Терзиев); две интеграции, редуват се през ден.

    uv run python integrate.py <папка на проекта> <клип.mp4>

Чете plan_build.json (третата карта = начало на параграф 3) и plan_long.json (file, description).
Пише нов файл "<експорт> - ИНТ.mp4", насочва plan_long.json към него и измества главите в описанието
след точката на вмъкване с дължината на клипа. Оригиналът остава (plan_long.json.bak_int).
"""
import json, re, shutil, subprocess, sys
from pathlib import Path


def dur(f):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(f)],
                       capture_output=True, text=True)
    return float(r.stdout.strip())


def stream(f, sel, entries):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", sel, "-show_entries", f"stream={entries}",
                        "-of", "csv=p=0", str(f)], capture_output=True, text=True)
    return r.stdout.strip().splitlines()[0].split(",")


def fmt(s):
    s = int(round(s))
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"


def main():
    proj, clip = Path(sys.argv[1]), Path(sys.argv[2])
    plan = json.loads((proj / "plan_build.json").read_text(encoding="utf-8"))
    cards = sorted(x["start"] for x in plan if x.get("kind") == "card")
    if len(cards) < 3:
        sys.exit("по-малко от 3 карти: няма параграф 3")
    t = cards[2]
    pl_path = proj / "plan_long.json"
    pl = json.loads(pl_path.read_text(encoding="utf-8"))
    item = pl[0]
    src = Path(item.get("file_orig") or item["file"])
    if not src.exists():
        sys.exit(f"няма експорта: {src}")
    w, h, fps = stream(src, "v:0", "width,height,r_frame_rate")
    sr = stream(src, "a:0", "sample_rate")[0]
    D = dur(clip)
    # клипът се изравнява по силата на звука на самото видео (иначе скача с ~15 dB)
    r = subprocess.run(["ffmpeg", "-v", "info", "-i", str(src), "-af", "ebur128", "-f", "null", "-"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    lufs = float(re.findall(r"I:\s+(-?[\d.]+) LUFS", r.stderr)[-1])
    out = src.with_name(src.stem + " - ИНТ.mp4")
    fc = (f"[0:v]trim=0:{t},setpts=PTS-STARTPTS[v0];[0:a]atrim=0:{t},asetpts=PTS-STARTPTS[a0];"
          f"[0:v]trim={t},setpts=PTS-STARTPTS[v2];[0:a]atrim={t},asetpts=PTS-STARTPTS[a2];"
          f"[1:v]scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:white,"
          f"fps={fps},format=yuv420p,setsar=1,setpts=PTS-STARTPTS[v1];"
          f"[1:a]aresample={sr},aformat=channel_layouts=stereo,loudnorm=I={lufs:.1f}:TP=-1.5:LRA=11,asetpts=PTS-STARTPTS[a1];"
          f"[0:v]null[dummy];[v0][a0][v1][a1][v2][a2]concat=n=3:v=1:a=1[v][a]")
    fc = fc.replace("[0:v]null[dummy];", "")
    cmd = ["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(src), "-i", str(clip), "-filter_complex", fc,
           "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-preset", "medium", "-crf", "18",
           "-c:a", "aac", "-b:a", "192k", "-ar", sr, "-movflags", "+faststart", str(out)]
    subprocess.run(cmd, check=True)
    total = dur(out)
    want = dur(src) + D
    if abs(total - want) > 1.0:
        sys.exit(f"дължината не съвпада: {total:.1f} вместо {want:.1f}")

    # главите в описанието: всичко от параграф 3 нататък се мести с D
    def shift(m):
        parts = [int(x) for x in m.group(1).split(":")]
        s = parts[-1] + 60 * parts[-2] + (3600 * parts[0] if len(parts) == 3 else 0)
        return (fmt(s + D) if s >= t - 1.5 else m.group(1)) + m.group(2)

    desc = item["description"]
    new_desc = re.sub(r"(?m)^((?:\d+:)?\d{1,2}:\d{2})(\s)", shift, desc)
    shutil.copy(pl_path, pl_path.with_suffix(".json.bak_int"))
    item.setdefault("file_orig", str(src).replace("\\", "/"))
    item["file"] = str(out).replace("\\", "/")
    item["description"] = new_desc
    item["integration"] = {"clip": clip.name, "at": round(t, 2), "length": round(D, 2)}
    loc = item.setdefault("local", [])
    if item["file"] not in loc:
        loc.append(item["file"])
    pl_path.write_text(json.dumps(pl, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"ОК {proj.name}: {clip.name} в {fmt(t)} ({t:.2f} s), +{D:.1f} s, общо {fmt(total)}")


if __name__ == "__main__":
    main()
