"""Дългото видео БЕЗ CapCut: ffmpeg + видеокартата (h264_nvenc), от същите данни като черновата.

    uv run --with pillow --with numpy python tools/render_long.py <проект> "<име на експорта без .mp4>" [--voice voice.wav] [--out <папка>]

Чете от проекта: plan_build.json (снимки, карти, бутон „абонирай се“ с времена и приближение),
pauses/new_segments2.json (нарязаният войс) и voice.wav. Прави точно каквото прави build_slideshow.py в CapCut:
бял фон 1920x1080, снимката вписана в кадъра и умножена по приближението (0.8 / 0.96 / 0.88), картите на цял екран,
бутонът отгоре без звук, войсът парче по парче, подравнен по кадри (30 fps).
Без мишка и без чакане: ~1–3 мин за 10-минутно видео.
"""
import json
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ccdraft as cc  # noqa: E402

KIT = Path(__file__).resolve().parent.parent
SUB = KIT / "assets" / "subscribe-white.mp4"
OUT_DEFAULT = Path("C:/Users/Ink/Downloads/01 Готови видеа")
W, H, FPS, SR = 1920, 1080, cc.FPS, 44100


def compose(src, scale, out):
    """Като CapCut: вписва снимката в 1920x1080 (fit), умножава по scale, центрира върху бяло."""
    if out.exists():
        return out
    im = ImageOps.exif_transpose(Image.open(src)).convert("RGB")
    k = min(W / im.width, H / im.height) * scale
    w, h = max(1, round(im.width * k)), max(1, round(im.height * k))
    im = im.resize((w, h), Image.LANCZOS)
    bg = Image.new("RGB", (W, H), "white")
    bg.paste(im, ((W - w) // 2, (H - h) // 2))
    bg.save(out, quality=95)
    return out


FADE_MS = 8          # 12.12 Георги: кътовете да не щракат - кратко преливане на всяка склейка
TARGET_I = -14.0     # 12.12 Георги: тих войс се усилва до нормално ниво (стандарт за YouTube)


def _lufs(path):
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-af", "ebur128", "-f", "null", "-"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    return float(re.findall(r"I:\s+(-?[\d.]+) LUFS", r.stderr)[-1])


def normalize_voice(raw, out, n_samples):
    """Усилва до TARGET_I: лека компресия + лимитер (връх -1.5 dB), после корекция по измереното. Дължината не се пипа."""
    gain = TARGET_I - _lufs(raw)
    for _ in range(5):  # afftdn: усилването да не вдига шума в паузите
        af = (f"afftdn=nr=12:nf=-55:tn=1,volume={gain:.2f}dB,acompressor=threshold=-12dB:ratio=2:attack=8:release=150,"
              f"alimiter=limit=0.84:attack=5:release=60:level=false:latency=1,apad,atrim=end_sample={n_samples}")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(raw), "-af", af, "-ar", str(SR), "-c:a", "pcm_s16le", str(out)],
                       check=True)
        got = _lufs(out)
        if abs(got - TARGET_I) <= 0.7:
            break
        gain += TARGET_I - got
    print(f"войс: {got:.1f} LUFS (цел {TARGET_I:.0f})")
    return got


def voice_track(P, voice, out):
    segs = json.loads((P / "pauses" / "new_segments2.json").read_text(encoding="utf-8"))
    pcm = subprocess.run(["ffmpeg", "-v", "error", "-i", str(voice), "-ac", "2", "-ar", str(SR), "-f", "s16le", "-"],
                         capture_output=True, check=True).stdout
    x = np.frombuffer(pcm, dtype=np.int16).reshape(-1, 2)
    parts, total = [], 0
    for s, e, *_ in segs:
        fs, fe = cc.frames(s), cc.frames(e)
        a, n = round(fs / FPS * SR), round((fe - fs) / FPS * SR)
        p = x[a:a + n]
        if len(p) < n:
            p = np.vstack([p, np.zeros((n - len(p), 2), np.int16)])
        k = min(int(SR * FADE_MS / 1000), len(p) // 2)
        if k:
            ramp = (0.5 - 0.5 * np.cos(np.linspace(0, np.pi, k)))[:, None]
            p = p.astype(np.float32)
            p[:k] *= ramp
            p[-k:] *= ramp[::-1]
            p = np.round(p).astype(np.int16)
        parts.append(p)
        total += fe - fs
    y = np.vstack(parts)
    raw = out.with_name("voice_raw.wav")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "s16le", "-ar", str(SR), "-ac", "2", "-i", "-", str(raw)],
                   input=y.tobytes(), check=True)
    normalize_voice(raw, out, len(y))
    return total / FPS


NO_SFX = True  # 05.12 Георги: „разкарай саунд ефектите… и спри да ги добавяш“ — никога sfx


def main():
    P = Path(sys.argv[1]).resolve()
    name = sys.argv[2]
    import render_gate  # factory-lean: no render before the voice is clean
    render_gate.check(P)
    voice = P / (sys.argv[sys.argv.index("--voice") + 1] if "--voice" in sys.argv else "voice.wav")
    out_dir = Path(sys.argv[sys.argv.index("--out") + 1]) if "--out" in sys.argv else OUT_DEFAULT
    out_dir.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    tmp = out_dir / f"_tmp_{P.name}"
    tmp.mkdir(exist_ok=True)
    total = voice_track(P, voice, tmp / "voice.wav")
    plan = json.loads((P / "plan_build.json").read_text(encoding="utf-8"))
    shots = sorted([x for x in plan if x["kind"] in ("photo", "card")], key=lambda x: x["start"])
    subs = [x for x in plan if x["kind"] == "subscribe"]

    # кадрите като поредица картинки по кадри; дупките (ако има) са бял екран, както основната писта в CapCut
    white = tmp / "white.jpg"
    Image.new("RGB", (W, H), "white").save(white, quality=95)
    jobs = []
    for i, x in enumerate(shots):
        sc = 1.0 if x["kind"] == "card" else x.get("zoom", 0.8)
        jobs.append((x["file"], sc, tmp / f"{i:04d}_{int(sc * 100)}.jpg"))
    with ThreadPoolExecutor(8) as ex:
        files = list(ex.map(lambda j: compose(*j), jobs))
    seq, cur = [], 0  # (файл, брой кадри)
    total_fr = cc.frames(total)
    for x, f in zip(shots, files):
        fs, fe = max(cc.frames(x["start"]), cur), min(cc.frames(x["end"]), total_fr)
        if fe <= fs:
            continue
        if fs > cur:
            seq.append((white, fs - cur))
        seq.append((f, fe - fs))
        cur = fe
    if cur < total_fr:
        seq.append((white, total_fr - cur))
    lst = tmp / "shots.txt"
    lst.write_text("".join(f"file '{p.as_posix()}'\nduration {n / FPS:.6f}\n" for p, n in seq) + f"file '{seq[-1][0].as_posix()}'\n",
                   encoding="utf-8")

    inp = ["-f", "concat", "-safe", "0", "-i", str(lst), "-i", str(tmp / "voice.wav")]
    fg = [f"[0:v]fps={FPS},scale={W}:{H},setsar=1,format=yuv420p[b0]"]
    last, n_in = "b0", 2
    # 03.12: анимационните блокове (етап M, youtube-motion-intro) — motion/segments.json [{start,end,file,sfx?}],
    # mp4 без звук на цял екран върху снимките; sfx (тих) се смесва с войса. Бутонът „абонирай се“ остава най-отгоре.
    mseg_p = P / "motion" / "segments.json"
    msegs = json.loads(mseg_p.read_text(encoding="utf-8")) if mseg_p.exists() else []
    amix = []
    for i, m in enumerate(msegs):
        f = Path(m["file"]) if Path(m["file"]).is_absolute() else P / "motion" / m["file"]
        d = m["end"] - m["start"]
        inp += ["-t", f"{d:.4f}", "-i", str(f)]
        fg.append(f"[{n_in}:v]fps={FPS},scale={W}:{H},setsar=1,format=yuv420p,setpts=PTS-STARTPTS+{m['start']:.4f}/TB[m{i}]")
        fg.append(f"[{last}][m{i}]overlay=0:0:eof_action=pass:enable='between(t,{m['start']:.4f},{m['end']:.4f})'[mo{i}]")
        last, n_in = f"mo{i}", n_in + 1
        if NO_SFX is False and m.get("sfx"):  # 05.12 Георги: без звукови ефекти
            sf = Path(m["sfx"]) if Path(m["sfx"]).is_absolute() else P / "motion" / m["sfx"]
            inp += ["-i", str(sf)]
            ms = int(round(m["start"] * 1000))
            fg.append(f"[{n_in}:a]aresample={SR},aformat=channel_layouts=stereo,adelay={ms}|{ms}[sx{i}]")
            amix.append(f"[sx{i}]")
            n_in += 1
    for i, s in enumerate(subs):  # бутонът: клипът от началото си, върху всичко, без звук
        d = s["end"] - s["start"]
        inp += ["-t", f"{d:.4f}", "-i", str(SUB)]
        fg.append(f"[{n_in}:v]setpts=PTS-STARTPTS+{s['start']:.4f}/TB[s{i}]")
        fg.append(f"[{last}][s{i}]overlay=0:0:eof_action=pass:enable='between(t,{s['start']:.4f},{s['end']:.4f})'[b{i + 1}]")
        last, n_in = f"b{i + 1}", n_in + 1
    amap = "1:a"
    if amix:
        fg.append(f"[1:a]{''.join(amix)}amix=inputs={1 + len(amix)}:duration=first:normalize=0[aout]")
        amap = "[aout]"
    out = out_dir / f"{name}.mp4"
    cmd = ["ffmpeg", "-v", "error", "-y", *inp, "-filter_complex", ";".join(fg), "-map", f"[{last}]", "-map", amap,
           "-t", f"{total_fr / FPS:.4f}", "-r", str(FPS),
           "-c:v", "h264_nvenc", "-preset", "p5", "-rc", "vbr", "-cq", "19", "-b:v", "5M", "-maxrate", "10M",
           "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(out)]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode:
        sys.exit(f"ffmpeg грешка:\n{r.stderr[-1500:]}")
    import shutil
    shutil.rmtree(tmp, ignore_errors=True)  # ~150 MB временни картинки
    mt = sum(m["end"] - m["start"] for m in msegs)
    print(f"{out}: {total_fr / FPS:.1f} s, кадри {len(seq)}, бутон {len(subs)}, анимации {len(msegs)} ({mt:.0f} s = {100 * mt / max(1, total_fr / FPS):.0f}%), {time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()
