"""Шортове 9:16 като чернови в CapCut, от вече експортираното дълго видео.

    uv run --with pillow --with numpy python tools/build_shorts.py <проект> <дълго.mp4> shorts.json [--only 1,2]

shorts.json: [{"name": "Пайнер шорт 1", "title": "КАК ЗАПОЧНА\n\nПАЙНЕР?", "start": 38.4, "end": 92.9}, ...] (времена на дългото видео)
Вид: бял фон, видеото в средата x1.25, заглавие в червена заоблена кутия горе до половината (влиза отгоре, изчезва плавно),
„АБОНИРАЙ СЕ / ЗА КАНАЛА“ последните 4 s, субтитри ГЛАВНИ Montserrat Black на един ред, истински текст в CapCut.
Думите са с правописа от script.txt. Рязането е в най-тихото място.
"""
import difflib
import json
import re
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ccdraft as cc  # noqa: E402

KIT = Path(__file__).resolve().parent.parent
FONT = KIT / "fonts" / "Montserrat-Black.ttf"
TITLE_FONT = Path("C:/Windows/Fonts/ariblk.ttf")
W, H = 1080, 1920
RED = "#d7141a"
TITLE_Y = round(H / 2 - 0.66 * H / 2)
SUB_LEN, SLIDE, FADE, CAP_PX, CAP_MAX = 4.0, 0.35, 0.4, 86, 0.72 * W
SUB_TEXT = "АБОНИРАЙ СЕ\n\nЗА КАНАЛА"


def clean(t):
    return re.sub(r"[.,!?:;„“\"…«»()]+(?=\s|$)|^[„“\"«(]+|[„“\"«»]", "", t).strip()


def norm(t):
    return re.sub(r"[^0-9a-zа-яѝ]", "", t.lower())


def card_png(text, out):
    size = 84
    lines = text.split("\n")
    while True:
        f = ImageFont.truetype(str(TITLE_FONT), size)
        widest = max(f.getlength(l) for l in lines if l)
        if widest <= 880 or size <= 40:
            break
        size -= 2
    pad_x, pad_y, gap = round(size * .55), round(size * .45), round(size * .18)
    asc, desc = f.getmetrics()
    lh = asc + desc
    tw = round(widest) + 2 * pad_x
    th = sum((lh if l else round(lh * .45)) for l in lines) + gap * (len(lines) - 1) + 2 * pad_y
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    x0, y0 = (W - tw) // 2, TITLE_Y - th // 2
    d.rounded_rectangle((x0, y0, x0 + tw - 1, y0 + th - 1), radius=round(size * .35), fill=RED)
    y = y0 + pad_y
    for l in lines:
        if l:
            d.text((W / 2, y), l, font=f, fill="white", anchor="ma")
            y += lh + gap
        else:
            y += round(lh * .45) + gap
    im.save(out)


def black_mask(photo, out):
    """PNG 1080x1920: бяло върху черните полета на снимката, както е сложена в шорта; None, ако няма полета."""
    im = Image.open(photo).convert("L")
    box = im.point(lambda v: 255 if v > 18 else 0).getbbox()
    if not box:
        return None
    iw, ih = im.size
    l, t, r, b = box
    if not (l > iw * .03 or iw - r > iw * .03 or t > ih * .03 or ih - b > ih * .03):
        return None
    # снимката е вписана в 1920x1080 и x0.8; дългото видео е x1.25 по ширината на 1080
    k = min(1920 / iw, 1080 / ih) * 0.8
    fx = (1080 / 1920) * 1.25
    pw, ph = iw * k * fx, ih * k * fx
    x0, y0 = (W - pw) / 2, (H - ph) / 2
    m = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(m)
    sx, sy = pw / iw, ph / ih
    pad = 2
    if l > 0:
        d.rectangle((x0 - pad, y0 - pad, x0 + l * sx + pad, y0 + ph + pad), fill="white")
    if r < iw:
        d.rectangle((x0 + r * sx - pad, y0 - pad, x0 + pw + pad, y0 + ph + pad), fill="white")
    if t > 0:
        d.rectangle((x0 - pad, y0 - pad, x0 + pw + pad, y0 + t * sy + pad), fill="white")
    if b < ih:
        d.rectangle((x0 - pad, y0 + b * sy - pad, x0 + pw + pad, y0 + ph + pad), fill="white")
    m.save(out)
    return out


def script_words(P, words):
    """Думите от script.txt с времената на whisper."""
    toks = []
    for line in (P / "script.txt").read_text(encoding="utf-8").splitlines():
        line = re.sub(r"^\d+\.\s+", "", line.strip())
        toks += [t for t in line.split() if norm(t)]
    a = [norm(t) for t in toks]
    b = [norm(w["w"]) for w in words]
    t2w = {}
    for x, y, n in difflib.SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks():
        for k in range(n):
            t2w[x + k] = y + k
    known = sorted(t2w)
    res = []
    for i, t in enumerate(toks):
        if i in t2w:
            w = words[t2w[i]]
            res.append((t, w["s"], w["e"]))
        else:
            lo = max([k for k in known if k < i], default=None)
            hi = min([k for k in known if k > i], default=None)
            if lo is None or hi is None:
                continue
            ta, tb = words[t2w[lo]]["e"], words[t2w[hi]]["s"]
            s = ta + (tb - ta) * (i - lo) / (hi - lo)
            e = ta + (tb - ta) * (i - lo + 1) / (hi - lo)
            res.append((t, s, min(e, tb)))
    return res


def quiet(x, sr, lo, hi, target):
    best, bt = None, target
    for k in range(int(lo * cc.FPS), int(hi * cc.FPS) + 1):
        u = k / cc.FPS
        i, j = int((u - .01) * sr), int((u + .01) * sr)
        if i < 0 or j > len(x):
            continue
        e = float(np.sqrt(np.mean(x[i:j] ** 2)))
        if best is None or e < best - 1e-9:
            best, bt = e, u
    return bt


def chunks(ws):
    f = ImageFont.truetype(str(FONT), CAP_PX)
    out, cur = [], []
    for w, s, e in ws:
        w = clean(w).upper()
        if not w:
            continue
        if cur and f.getlength(" ".join([c[0] for c in cur] + [w])) > CAP_MAX:
            out.append(cur)
            cur = []
        cur.append((w, s, e))
    if cur:
        out.append(cur)
    return out


def main():
    P = Path(sys.argv[1]).resolve()
    long_mp4 = Path(sys.argv[2]).resolve()
    plan = json.loads(Path(sys.argv[3]).read_text(encoding="utf-8"))
    only = [int(v) for v in sys.argv[sys.argv.index("--only") + 1].split(",")] if "--only" in sys.argv else None
    words = json.loads((P / "timeline_words.json").read_text(encoding="utf-8"))
    sw = script_words(P, words)
    sr = 16000
    pcm = subprocess.run(["ffmpeg", "-v", "error", "-i", str(long_mp4), "-vn", "-ac", "1", "-ar", str(sr), "-f", "s16le", "-"], capture_output=True).stdout
    x = np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768
    media = int(cc.ffprobe_dur(long_mp4) * 1e6)
    white = KIT / "assets" / "white_1080x1920.png"
    if not white.exists():
        Image.new("RGB", (W, H), "white").save(white)
    out_dir = P / "shorts"
    out_dir.mkdir(exist_ok=True)
    report = []
    if cc.is_running() and not cc.quit_capcut(90):
        sys.exit("CapCut не се затвори")
    f = ImageFont.truetype(str(FONT), CAP_PX)
    for n, sh in enumerate(plan, 1):
        if only and n not in only:
            continue
        ws = [w for w in sw if sh["start"] - .3 <= w[1] < sh["end"] - .05]
        a = quiet(x, sr, ws[0][1] - .6, ws[0][1] - .03, sh["start"])
        b = quiet(x, sr, ws[-1][2] + .03, ws[-1][2] + .6, sh["end"])
        fa, fb = cc.frames(a), cc.frames(b)
        L = (fb - fa) / cc.FPS
        Lus = cc.us(fb - fa)
        d = cc.Draft(W, H)
        tm, tv, tt, tx = d.track("video"), d.track("video"), d.track("video"), d.track("text")
        d.photo(tm, white, W, H, 0, Lus)
        d.video(tv, long_mp4, 1920, 1080, media, cc.us(fa), 0, Lus, scale=1.25, render=1)
        # Снимка с черни полета от дългото видео: полетата се покриват с бяло, за да няма черно никъде.
        tb = d.track("video")
        for k, slot in enumerate(json.loads((P / "plan_build.json").read_text(encoding="utf-8"))):
            if slot["kind"] != "photo" or slot["end"] <= a or slot["start"] >= b:
                continue
            mask = black_mask(slot["file"], out_dir / f"mask{n}_{k}.png")
            if mask:
                s0, s1 = max(0, cc.frames(slot["start"] - a)), min(fb - fa, cc.frames(slot["end"] - a))
                if s1 > s0:
                    d.photo(tb, mask, W, H, cc.us(s0), cc.us(s1) - cc.us(s0), render=2)
        title = out_dir / f"title{n}.png"
        card_png(sh["title"], title)
        sub = out_dir / "sub.png"
        if not sub.exists():
            card_png(SUB_TEXT, sub)
        T = cc.us(cc.frames(L / 2))
        slide = int(SLIDE * 1e6)
        seg = d.photo(tt, title, W, H, 0, T, render=3)
        d.keyframes(seg, "KFTypePositionY", [(0, 90 / (H / 2)), (slide, 0.0)])
        d.keyframes(seg, "KFTypeAlpha", [(0, 0.0), (slide, 1.0), (T - int(FADE * 1e6), 1.0), (T, 0.0)])
        Sus = cc.us(cc.frames(max(0.0, L - SUB_LEN)))
        seg2 = d.photo(tt, sub, W, H, Sus, Lus - Sus, render=3)
        d.keyframes(seg2, "KFTypePositionY", [(0, 90 / (H / 2)), (slide, 0.0)])
        d.keyframes(seg2, "KFTypeAlpha", [(0, 0.0), (slide, 1.0)])
        groups = chunks(ws)
        flash = stuck = 0
        for i, g in enumerate(groups):
            s = max(0.0, g[0][1] - a)
            e = (groups[i + 1][0][1] - a) if i + 1 < len(groups) else min(L, g[-1][2] - a + .4)
            fs, fe = cc.frames(s), cc.frames(e)
            if fe <= fs:
                flash += 1
                continue
            if fe - fs <= 1:
                flash += 1
            if (fe - fs) / cc.FPS > 2.0 and i + 1 < len(groups):
                stuck += 1
            txt = " ".join(w for w, _, _ in g)
            size = 16.56 * min(1.0, .88 * W / f.getlength(txt))
            d.text(tx, txt, cc.us(fs), cc.us(fe) - cc.us(fs), FONT, size=round(size, 2))
        d.save(sh["name"], overwrite=True)
        report.append(f'{sh["name"]}: {L:.1f} s ({a:.2f}-{b:.2f}), субтитри {len(groups)}, 1 кадър {flash}, над 2 s {stuck}')
    print("\n".join(report))


if __name__ == "__main__":
    main()
