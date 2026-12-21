"""Шортове 9:16 БЕЗ CapCut: ffmpeg + видеокартата (h264_nvenc). Същият вид като build_shorts.py
(бял фон, дългото x1.25, червено заглавие отгоре до половината, „АБОНИРАЙ СЕ“ последните 4 s,
субтитри Montserrat Black с черен контур, бяло върху черните полета на снимките).

    uv run --with pillow --with numpy python tools/render_shorts.py <проект> <дълго.mp4> shorts.json <ПРЕФИКС> [--only 1,2] [--out <папка>]

Изход: <out>/<ПРЕФИКС> - <name>.mp4 (по подразбиране папката с готовите видеа). Без мишка, без CapCut.
"""
import json
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_shorts as bs  # noqa: E402
import ccdraft as cc  # noqa: E402

W, H, FPS = bs.W, bs.H, cc.FPS
SUB_PX, STROKE, SUB_Y = 84, 4, 1367          # мерено от експорт на CapCut (Барселона шорт 1)
VID_W, VID_H = 1350, 760                     # 1920x1080 вписано в 1080 и x1.25
OUT_DEFAULT = Path("C:/Users/Ink/Downloads/01 Готови видеа")


def sub_png(text, out):
    f86 = ImageFont.truetype(str(bs.FONT), bs.CAP_PX)
    px = max(30, round(SUB_PX * min(1.0, .88 * W / f86.getlength(text))))
    f = ImageFont.truetype(str(bs.FONT), px)
    l, t, r, b = f.getbbox(text, stroke_width=STROKE)
    im = Image.new("RGBA", (W, 200), (0, 0, 0, 0))
    ImageDraw.Draw(im).text((W / 2, 100), text, font=f, fill="white", anchor="mm",
                            stroke_width=STROKE, stroke_fill="black")
    im.save(out)


def render(P, long_mp4, sh, n, prefix, out_dir, sw, x, sr, build):
    tmp = P / "shorts" / f"ff{n}"
    tmp.mkdir(parents=True, exist_ok=True)
    ws = [w for w in sw if sh["start"] - .3 <= w[1] < sh["end"] - .05]
    a = sh["a0"] if "a0" in sh else bs.quiet(x, sr, ws[0][1] - .6, ws[0][1] - .03, sh["start"])
    b = bs.quiet(x, sr, ws[-1][2] + .03, ws[-1][2] + .6, sh["end"])
    fa, fb = cc.frames(a), cc.frames(b)
    a, L = fa / FPS, (fb - fa) / FPS
    T = cc.frames(L / 2) / FPS
    S = cc.frames(max(0.0, L - bs.SUB_LEN)) / FPS
    title, sub = tmp / "title.png", tmp / "sub.png"
    bs.card_png(sh["title"], title)
    bs.card_png(bs.SUB_TEXT, sub)

    # субтитрите като една поредица картинки (concat), празна картинка в паузите
    blank = tmp / "blank.png"
    Image.new("RGBA", (W, 200), (0, 0, 0, 0)).save(blank)
    groups = bs.chunks(ws)
    seq, cur = [], 0.0
    for i, g in enumerate(groups):
        s = max(0.0, g[0][1] - a)
        e = (groups[i + 1][0][1] - a) if i + 1 < len(groups) else min(L, g[-1][2] - a + .4)
        s, e = cc.frames(s) / FPS, cc.frames(e) / FPS
        if e <= s:
            continue
        if s > cur:
            seq.append((blank, s - cur))
        p = tmp / f"s{i:03d}.png"
        sub_png(" ".join(w for w, _, _ in g), p)
        seq.append((p, e - s))
        cur = e
    if cur < L:
        seq.append((blank, L - cur))
    lst = tmp / "subs.txt"
    lst.write_text("".join(f"file '{p.as_posix()}'\nduration {d:.4f}\n" for p, d in seq) + f"file '{seq[-1][0].as_posix()}'\n",
                   encoding="utf-8")

    # черни полета на снимките → бяла маска
    masks = []
    for k, slot in enumerate(build):
        if slot["kind"] != "photo" or slot["end"] <= a or slot["start"] >= a + L:
            continue
        m = bs.black_mask(slot["file"], tmp / f"mask{k}.png")
        if m:
            masks.append((m, max(0.0, slot["start"] - a), min(L, slot["end"] - a)))

    inp = ["-ss", f"{a:.4f}", "-t", f"{L:.4f}", "-i", str(long_mp4),
           "-loop", "1", "-framerate", str(FPS), "-t", f"{T:.4f}", "-i", str(title),
           "-loop", "1", "-framerate", str(FPS), "-t", f"{L - S:.4f}", "-i", str(sub),
           "-f", "concat", "-safe", "0", "-i", str(lst)]
    for m, _, _ in masks:
        inp += ["-loop", "1", "-framerate", str(FPS), "-t", f"{L:.4f}", "-i", str(m)]
    sl, fd = bs.SLIDE, bs.FADE
    fg = [f"color=white:s={W}x{H}:r={FPS}:d={L:.4f}[bg]",
          f"[0:v]scale={VID_W}:{VID_H}:flags=lanczos,setsar=1[v]",
          f"[bg][v]overlay=x={(W - VID_W) // 2}:y={(H - VID_H) // 2}:shortest=1[b0]"]
    last = "b0"
    for i, (m, s0, s1) in enumerate(masks):
        fg.append(f"[{last}][{4 + i}:v]overlay=0:0:enable='between(t,{s0:.3f},{s1:.3f})'[m{i}]")
        last = f"m{i}"
    fg += [f"[1:v]format=rgba,fade=in:st=0:d={sl}:alpha=1,fade=out:st={T - fd:.4f}:d={fd}:alpha=1[t]",
           f"[{last}][t]overlay=0:y='-90*max(0,1-t/{sl})':eof_action=pass[b1]",
           f"[2:v]format=rgba,fade=in:st=0:d={sl}:alpha=1,setpts=PTS+{S:.4f}/TB[sb]",
           f"[b1][sb]overlay=0:y='-90*max(0,1-(t-{S:.4f})/{sl})':eof_action=pass[b2]",
           f"[3:v]format=rgba,fps={FPS}[sc]",
           f"[b2][sc]overlay=0:{SUB_Y - 100}:eof_action=pass,format=yuv420p[out]"]
    out = out_dir / f"{prefix} - {sh['name']}.mp4"
    cmd = ["ffmpeg", "-v", "error", "-y", *inp, "-filter_complex", ";".join(fg),
           "-map", "[out]", "-map", "0:a", "-t", f"{L:.4f}",
           "-c:v", "h264_nvenc", "-preset", "p5", "-rc", "vbr", "-cq", "21", "-b:v", "4M", "-maxrate", "8M",
           "-r", str(FPS), "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(out)]
    t0 = time.time()
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode:
        sys.exit(f"ffmpeg грешка за {sh['name']}:\n{r.stderr[-1500:]}")
    return out, L, time.time() - t0, len(groups)


def main():
    P = Path(sys.argv[1]).resolve()
    long_mp4 = Path(sys.argv[2]).resolve()
    plan = json.loads(Path(sys.argv[3]).read_text(encoding="utf-8"))
    prefix = sys.argv[4]
    only = [int(v) for v in sys.argv[sys.argv.index("--only") + 1].split(",")] if "--only" in sys.argv else None
    out_dir = Path(sys.argv[sys.argv.index("--out") + 1]) if "--out" in sys.argv else OUT_DEFAULT
    out_dir.mkdir(parents=True, exist_ok=True)
    words = json.loads((P / "timeline_words.json").read_text(encoding="utf-8"))
    sw = bs.script_words(P, words)
    sr = 16000
    pcm = subprocess.run(["ffmpeg", "-v", "error", "-i", str(long_mp4), "-vn", "-ac", "1", "-ar", str(sr), "-f", "s16le", "-"],
                         capture_output=True).stdout
    x = np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768
    build = json.loads((P / "plan_build.json").read_text(encoding="utf-8"))
    for n, sh in enumerate(plan, 1):
        if only and n not in only:
            continue
        out, L, sec, ng = render(P, long_mp4, sh, n, prefix, out_dir, sw, x, sr, build)
        print(f"{out.name}: {L:.1f} s, субтитри {ng}, рендер {sec:.0f} s")


if __name__ == "__main__":
    main()
