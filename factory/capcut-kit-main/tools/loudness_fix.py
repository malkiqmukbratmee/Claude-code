"""12.12 Георги: тих звук → нормално ниво. Пипа само звука (картината се копира); старият файл отива в Кошчето.
    uv run --quiet --with numpy --with pillow python tools/loudness_fix.py <file.mp4> [още файлове]
"""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import render_long as r  # noqa: E402
from cleanup_after_publish import to_recycle_bin  # noqa: E402

for f in map(Path, sys.argv[1:]):
    before = r._lufs(f)
    if before >= r.TARGET_I - 2.5:
        print(f"{f.name}: {before:.1f} LUFS, няма нужда")
        continue
    with tempfile.TemporaryDirectory() as t:
        raw, out = Path(t) / "raw.wav", Path(t) / "out.wav"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(f), "-vn", "-ac", "2", "-ar", str(r.SR), "-c:a", "pcm_s16le", str(raw)], check=True)
        r.normalize_voice(raw, out, (raw.stat().st_size - 44) // 4)
        new = f.with_name(f.stem + ".loud.mp4")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(f), "-i", str(out), "-map", "0:v", "-map", "1:a", "-c:v", "copy",
                        "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(new)], check=True)
    err = to_recycle_bin([str(f)])
    if err:
        print(f"{f.name}: Кошчето върна грешка, новият файл е {new.name}: {err}")
        continue
    os.replace(new, f)
    print(f"{f.name}: {before:.1f} → {r._lufs(f):.1f} LUFS")
