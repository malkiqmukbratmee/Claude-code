"""motion-docs: документален motion стил (хартия / тъмно червено, етикети, филмови ленти, кинетичен текст).

    uv run --with pillow --with numpy python motion.py check  scenes.json
    uv run --with pillow --with numpy python motion.py sheet  scenes.json [--out sheet.jpg]
    uv run --with pillow --with numpy python motion.py render scenes.json [--jobs 4] [--preview]
    uv run --with pillow --with numpy python motion.py clips  scenes.json [--only 3,7]   # всяка сцена отделно (за CapCut)

scenes.json (пълното описание на полетата е в references/scene-catalog.md):
{
  "voice": "cut.wav", "out": "video.mp4", "size": [1920, 1080], "fps": 30,
  "accent": "#E3242B", "theme": "paper", "grain": 5,
  "subscribe_clip": "subscribe-green.mp4", "subscribe_green": true,
  "scenes": [ {"t": 0.0, "type": "chapter", "num": 1, "title": "НАЧАЛОТО"},
              {"t": 3.2, "type": "photo", "file": "img/a.jpg", "label": "Христо Стоичков"}, ... ]
}
Всяка сцена трае от своето "t" до "t" на следващата; последната до края на войса.
Всичко се рисува тук (Pillow + numpy), зърното и винетката са във ffmpeg. Нищо платено, нищо в облака.
"""
import argparse
import json
import math
import os
import random
import subprocess
import sys
import tempfile
from multiprocessing import Pool
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from fonts import weight_font  # noqa: E402

PAPER_INK = (24, 24, 26)
WHITE = (255, 255, 255)
GREEN = "0x63E304"  # зеленото на клипа с бутона „абонирай се“ (както в render_long.py)
TYPES = ["chapter", "photo", "filmstrip", "tv", "keyword", "year", "counter", "headline", "timeline",
         "icons", "versus", "quote", "subscribe"]
DARK_THEMES = ("dark", "red", "black")


# ───────────────────────── дребни помощници ─────────────────────────

def hex2rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def clamp(x, a=0.0, b=1.0):
    return a if x < a else b if x > b else x


def prog(i, start, dur):
    return clamp((i - start) / max(1, dur))


def ease_out(p):  # cubic
    return 1 - (1 - p) ** 3


def ease_out_expo(p):
    return 1 if p >= 1 else 1 - 2 ** (-10 * p)


def ease_in_out(p):
    return 0.5 - 0.5 * math.cos(math.pi * p)


def ease_back(p, s=1.6):
    p -= 1
    return p * p * ((s + 1) * p + s) + 1


def mix(c1, c2, t):
    return tuple(int(round(a + (b - a) * t)) for a, b in zip(c1, c2))


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        sys.exit(f"Командата се провали:\n{' '.join(map(str, cmd))[:600]}\n{r.stderr[-2000:]}")
    return r.stdout


def duration(f):
    return float(run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(f)]).strip())


_fonts = {}


def font(weight, size):
    k = (weight, int(size))
    if k not in _fonts:
        _fonts[k] = ImageFont.truetype(weight_font(weight), max(6, int(size)))
    return _fonts[k]


def cap_height(f):
    b = f.getbbox("H")
    return b[3] - b[1]


def with_alpha(im, a):
    if a >= 0.999:
        return im
    im = im.copy()
    im.putalpha(im.getchannel("A").point(lambda v: int(v * a)))
    return im


def put(canvas, im, cx, cy, scale=1.0, alpha=1.0):
    """Слага RGBA слой с център (cx, cy) върху RGB платното; мащаб и прозрачност за анимациите."""
    if alpha <= 0.003 or scale <= 0.01:
        return
    if abs(scale - 1) > 0.002:
        im = im.resize((max(1, round(im.width * scale)), max(1, round(im.height * scale))), Image.BILINEAR)
    im = with_alpha(im, alpha)
    canvas.paste(im, (round(cx - im.width / 2), round(cy - im.height / 2)), im)


def put_tl(canvas, im, x, y, alpha=1.0):
    if im is None or alpha <= 0.003:
        return
    im = with_alpha(im, alpha)
    canvas.paste(im, (round(x), round(y)), im)


def wipe(im, p):
    """Отрязва слоя отляво надясно (за етикетите)."""
    w = round(im.width * clamp(p))
    if w < 2:
        return None
    return im.crop((0, 0, w, im.height)) if w < im.width else im


def text_rgba(text, f, fill, tracking=0.0, stroke=0, stroke_fill=(0, 0, 0)):
    """Текст върху прозрачен слой; височината е ascent+descent, за да стоят думите на една линия."""
    asc, desc = f.getmetrics()
    pad = stroke + 2
    if not tracking:
        w = math.ceil(f.getlength(text)) + 2 * pad
        im = Image.new("RGBA", (w, asc + desc + 2 * pad), (0, 0, 0, 0))
        ImageDraw.Draw(im).text((pad, pad), text, font=f, fill=fill, stroke_width=stroke, stroke_fill=stroke_fill)
        return im
    tr = tracking * f.size
    w = math.ceil(sum(f.getlength(c) for c in text) + tr * (len(text) - 1)) + 2 * pad
    im = Image.new("RGBA", (w, asc + desc + 2 * pad), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    x = pad
    for c in text:
        d.text((x, pad), c, font=f, fill=fill, stroke_width=stroke, stroke_fill=stroke_fill)
        x += f.getlength(c) + tr
    return im


def trim(im):
    box = im.getchannel("A").getbbox()
    return im.crop(box) if box else im


def shadowed(im, u, r=18, off=(0, 12), a=0.42):
    pad = int(r * 3 * u) + 4
    base = Image.new("RGBA", (im.width + 2 * pad, im.height + 2 * pad), (0, 0, 0, 0))
    sh = Image.new("RGBA", im.size, (0, 0, 0, 255))
    sh.putalpha(im.getchannel("A").point(lambda v: int(v * a)))
    base.alpha_composite(sh, (pad + int(off[0] * u), pad + int(off[1] * u)))
    base = base.filter(ImageFilter.GaussianBlur(r * u))
    base.alpha_composite(im, (pad, pad))
    return base


def glow(im, color, radius, strength=1.0):
    """Мек ореол с цвета `color` около непрозрачните части на слоя."""
    pad = int(radius * 2.5)
    a = Image.new("L", (im.width + 2 * pad, im.height + 2 * pad), 0)
    a.paste(im.getchannel("A"), (pad, pad))
    a = a.filter(ImageFilter.GaussianBlur(radius)).point(lambda v: min(255, int(v * strength)))
    g = Image.new("RGBA", a.size, color + (255,))
    g.putalpha(a)
    g.alpha_composite(im, (pad, pad))
    return g


def rounded_mask(size, r):
    m = Image.new("L", size, 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, size[0] - 1, size[1] - 1), radius=int(r), fill=255)
    return m


def wrap_words(words, f, maxw, space):
    lines, cur, w = [], [], 0
    for wd in words:
        lw = f.getlength(wd)
        if cur and w + space + lw > maxw:
            lines.append(cur); cur, w = [wd], lw
        else:
            w = w + space + lw if cur else lw
            cur.append(wd)
    if cur:
        lines.append(cur)
    return lines


def fit_words(text, weight, maxw, maxh, start, max_lines=3, lh=1.0, minsize=24):
    words = text.split()
    size = int(start)
    while size > minsize:
        f = font(weight, size)
        lines = wrap_words(words, f, maxw, f.getlength(" "))
        widest = max(sum(f.getlength(w) for w in ln) + f.getlength(" ") * (len(ln) - 1) for ln in lines)
        if len(lines) <= max_lines and widest <= maxw and len(lines) * size * lh <= maxh:
            return f, lines
        size -= max(2, size // 30)
    f = font(weight, minsize)
    return f, wrap_words(words, f, maxw, f.getlength(" "))


def fmt_num(v, decimals=0):
    s = f"{abs(v):,.{decimals}f}".replace(",", " ").replace(".", ",")
    return ("-" if v < 0 else "") + s


# ───────────────────────── фонове (кеширани на процес) ─────────────────────────

_bg = {}


def _lowfreq(rng, W, H, cell):
    """Гладки петна (като хартия/стар печат): малък шум → увеличен → размазан, нормиран към ~N(0,1)."""
    small = np.clip(rng.normal(0, 1, (H // cell + 3, W // cell + 3)) * 40 + 128, 0, 255).astype(np.uint8)
    big = Image.fromarray(small, "L").resize((W, H), Image.BICUBIC).filter(ImageFilter.GaussianBlur(cell * 0.6))
    a = np.asarray(big, dtype=np.float32) - 128
    return a / max(1.0, float(a.std()))


def _radial(W, H, cx=0.5, cy=0.5, sx=0.62, sy=0.62):
    y, x = np.ogrid[0:H, 0:W]
    d = np.sqrt(((x / W - cx) / sx) ** 2 + ((y / H - cy) / sy) ** 2)
    return np.clip(d, 0, 1.4).astype(np.float32)


def background(theme, W, H, accent, variant=0):
    key = (theme, W, H, accent, variant % 3)
    if key in _bg:
        return _bg[key]
    rng = np.random.default_rng(1000 + variant % 3)
    u = H / 1080
    lf = _lowfreq(rng, W, H, max(8, int(70 * u))) * 0.8 + _lowfreq(rng, W, H, max(4, int(18 * u))) * 0.35
    fine = rng.normal(0, 1, (H, W)).astype(np.float32)
    r = _radial(W, H)[..., None]
    acc = np.array(accent, np.float32)
    if theme == "paper":
        base = 228 + 10 * (1 - np.clip(r, 0, 1)) - 14 * np.clip(r - 0.6, 0, 1)
        arr = np.repeat(base, 3, axis=2) + (lf * 4.5 + fine * 2.5)[..., None]
        arr[..., 2] += 1.5  # едва студено, като фотокопие
    elif theme == "red":
        t = np.clip(r, 0, 1)
        arr = acc * (0.80 - 0.58 * t) + (lf * 10 + fine * 3)[..., None]
    elif theme == "dark":
        t = np.clip(r, 0, 1)
        center, edge = acc * 0.30, np.array([9, 7, 8], np.float32)
        arr = center * (1 - t) + edge * t + (lf * 4 + fine * 2)[..., None]
    else:  # black
        t = np.clip(r, 0, 1)
        center, edge = acc * 0.13 + 6, np.array([5, 4, 5], np.float32)
        arr = center * (1 - t) + edge * t + (lf * 3 + fine * 1.5)[..., None]
    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")
    if theme == "dark":  # фина мрежа
        d = ImageDraw.Draw(img, "RGBA")
        step = int(90 * u)
        col = accent + (22,)
        for x in range(step // 2, W, step):
            d.line((x, 0, x, H), fill=col, width=max(1, int(1.5 * u)))
        for y in range(step // 2, H, step):
            d.line((0, y, W, y), fill=col, width=max(1, int(1.5 * u)))
    _bg[key] = img
    return img


# ───────────────────────── снимки и рамки ─────────────────────────

def load_photo(path):
    im = ImageOps.exif_transpose(Image.open(path))
    if im.mode in ("RGBA", "LA", "P"):
        im = im.convert("RGBA")
        bg = Image.new("RGBA", im.size, "white"); bg.alpha_composite(im); im = bg
    return im.convert("RGB")


def cover(im, w, h, focus=(0.5, 0.4)):
    k = max(w / im.width, h / im.height)
    nw, nh = math.ceil(im.width * k), math.ceil(im.height * k)
    im = im.resize((nw, nh), Image.LANCZOS)
    x = int((nw - w) * focus[0]); y = int((nh - h) * focus[1])
    return im.crop((x, y, x + w, y + h))


def contain(im, w, h):
    k = min(w / im.width, h / im.height)
    return im.resize((max(1, round(im.width * k)), max(1, round(im.height * k))), Image.LANCZOS)


def grade(im, mode, accent):
    if not mode or mode == "none":
        return im
    g = ImageOps.grayscale(im)
    if mode == "bw":
        g = ImageOps.autocontrast(g, cutoff=1)
        return ImageEnhance.Contrast(g).enhance(1.12).convert("RGB")
    if mode == "red":  # дуотон черно → акцент → светло
        g = ImageOps.autocontrast(g, cutoff=1)
        return ImageOps.colorize(g, black=(12, 8, 9), white=mix(accent, WHITE, 0.75), mid=accent)
    if mode == "dark":
        g = ImageEnhance.Contrast(ImageOps.autocontrast(g, cutoff=1)).enhance(1.2)
        return ImageEnhance.Brightness(g.convert("RGB")).enhance(0.62)
    return im


def photo_card(im, maxw, maxh, u, border=10):
    im = contain(im, int(maxw), int(maxh))
    b = int(border * u)
    card = Image.new("RGBA", (im.width + 2 * b, im.height + 2 * b), WHITE + (255,))
    card.paste(im, (b, b))
    return card


def film_frame(im, w, h, u):
    """Филмов кадър: черна рамка с перфорация горе и долу, снимката в средата."""
    frame = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(frame)
    d.rounded_rectangle((0, 0, w - 1, h - 1), radius=int(10 * u), fill=(14, 14, 15, 255))
    band = int(h * 0.15)
    hole_h = int(band * 0.46); hole_w = int(hole_h * 1.25); gap = int(hole_w * 0.75)
    n = max(3, (w - gap) // (hole_w + gap))
    x0 = (w - (n * hole_w + (n - 1) * gap)) / 2
    for k in range(n):
        x = x0 + k * (hole_w + gap)
        for y in (band / 2 - hole_h / 2, h - band / 2 - hole_h / 2):
            d.rounded_rectangle((x, y, x + hole_w, y + hole_h), radius=int(3 * u), fill=(232, 232, 230, 255))
    side = int(w * 0.035)
    pic = cover(im, w - 2 * side, h - 2 * band)
    frame.paste(pic, (side, band))
    return frame


def tv_frame(im, w, h, u):
    """Заоблен екран със стъклен отблясък (генеричен, без чужди лога)."""
    r = int(min(w, h) * 0.16)
    out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(out).rounded_rectangle((0, 0, w - 1, h - 1), radius=r, fill=(20, 20, 22, 255))
    inset = int(min(w, h) * 0.045)
    iw, ih = w - 2 * inset, h - 2 * inset
    pic = cover(im, iw, ih).convert("RGBA")
    pic.putalpha(rounded_mask((iw, ih), r * 0.8))
    out.alpha_composite(pic, (inset, inset))
    gl = Image.new("RGBA", (iw, ih), (0, 0, 0, 0))  # отблясък
    ImageDraw.Draw(gl).polygon([(0, 0), (iw * 0.55, 0), (iw * 0.25, ih), (0, ih)], fill=(255, 255, 255, 22))
    m = rounded_mask((iw, ih), r * 0.8)
    gl.putalpha(ImageChops.multiply(gl.getchannel("A"), m))
    out.alpha_composite(gl, (inset, inset))
    return out


def tag(text, accent, u, size=34, weight="Bold", fg=WHITE, padx=22, pady=13):
    """Червеният етикет под снимките."""
    f = font(weight, size * u)
    t = text.upper()
    ch = cap_height(f)
    w = int(f.getlength(t) + 2 * padx * u); h = int(ch + 2 * pady * u)
    im = Image.new("RGBA", (w, h), accent + (255,))
    ImageDraw.Draw(im).text((w / 2, (h + ch) / 2), t, font=f, fill=fg, anchor="ms")
    return im


def pill(text, accent, u, size=64, weight="Black", fg=WHITE, padx=46, pady=26):
    f = font(weight, size * u)
    ch = cap_height(f)
    w = int(f.getlength(text) + 2 * padx * u); h = int(ch + 2 * pady * u)
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(im).rounded_rectangle((0, 0, w - 1, h - 1), radius=h // 2, fill=accent + (255,))
    ImageDraw.Draw(im).text((w / 2, (h + ch) / 2), text, font=f, fill=fg, anchor="ms")
    return im


def metallic(lines, f, u, accent):
    """Сребрист заглавен текст (един или няколко реда, центрирани) с ореол — за главите."""
    if isinstance(lines, str):
        lines = [lines]
    ch = cap_height(f)
    lh = int(ch * 1.32)
    pad = int(30 * u)
    w = int(max(f.getlength(s) for s in lines)) + 2 * pad
    h = ch + lh * (len(lines) - 1) + 2 * pad
    mask = Image.new("L", (w, h), 0)
    edge = Image.new("L", (w, h), 0)
    for k, s in enumerate(lines):
        pos = (w / 2, pad + ch + k * lh)
        ImageDraw.Draw(mask).text(pos, s, font=f, fill=255, anchor="ms")
        ImageDraw.Draw(edge).text(pos, s, font=f, fill=255, anchor="ms", stroke_width=max(1, int(3 * u)), stroke_fill=255)
    ys = (np.arange(h, dtype=np.float32) - pad) % lh / ch  # преливането се повтаря за всеки ред
    stops = [(0, 252), (0.38, 214), (0.50, 150), (0.60, 222), (1, 168), (1.4, 168)]
    v = np.interp(ys, [s[0] for s in stops], [s[1] for s in stops]).astype(np.float32)
    grad = np.repeat(np.repeat(v[:, None], w, 1)[..., None], 3, 2)
    grad[..., 0] += 3
    fill = Image.fromarray(np.clip(grad, 0, 255).astype(np.uint8), "RGB")
    out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    dark = Image.new("RGBA", (w, h), (40, 40, 44, 255)); dark.putalpha(edge)
    out.alpha_composite(dark)
    lay = fill.convert("RGBA"); lay.putalpha(mask)
    out.alpha_composite(lay)
    out = glow(out, accent, 26 * u, 0.9)
    return glow(out, (255, 255, 255), 6 * u, 0.25)


def persp_coeffs(src, dst):
    A, B = [], []
    for (x, y), (X, Y) in zip(dst, src):
        A.append([x, y, 1, 0, 0, 0, -X * x, -X * y]); B.append(X)
        A.append([0, 0, 0, x, y, 1, -Y * x, -Y * y]); B.append(Y)
    return np.linalg.solve(np.array(A, float), np.array(B, float)).tolist()


def tilt(im, u, yaw=0.07, roll=-2.2):
    """Лек 3D наклон: дясната страна „по-далеч“, плюс завъртане."""
    w, h = im.size
    mx, my = int(w * 0.02), int(h * 0.06)
    W2, H2 = w + 2 * mx, h + 2 * my
    dst = [(mx, my), (mx + w * (1 - yaw * 0.4), my + h * yaw), (mx + w * (1 - yaw * 0.4), my + h * (1 - yaw)), (mx, my + h)]
    src = [(0, 0), (w, 0), (w, h), (0, h)]
    out = im.transform((W2, H2), Image.PERSPECTIVE, persp_coeffs(src, dst), Image.BICUBIC)
    return out.rotate(roll, Image.BICUBIC, expand=True)


def icon_silhouette(path, size):
    """PNG с прозрачност → бял плосък силует; без прозрачност → None."""
    try:
        im = Image.open(path)
    except Exception:
        return None
    if im.mode not in ("RGBA", "LA", "P"):
        return None
    a = im.convert("RGBA").getchannel("A")
    if a.getextrema()[0] > 200:
        return None
    box = a.getbbox()
    a = a.crop(box) if box else a
    k = size / max(a.size)
    a = a.resize((max(1, round(a.width * k)), max(1, round(a.height * k))), Image.LANCZOS)
    out = Image.new("RGBA", a.size, WHITE + (255,)); out.putalpha(a)
    return out


# ───────────────────────── сцени ─────────────────────────

class Scene:
    settle = 18          # след този кадър съставът е неподвижен (само камерата се движи) → кеш
    push = 0.045         # колко се приближава камерата за цялата сцена
    theme_default = None

    def __init__(self, S, ctx, k, n):
        self.S, self.ctx, self.k, self.n = S, ctx, k, n
        self.W, self.H, self.fps = ctx["W"], ctx["H"], ctx["fps"]
        self.u = self.H / 1080
        self.accent = hex2rgb(S.get("accent") or ctx["accent"])
        self.theme = S.get("theme") or self.theme_default or ctx["theme"]
        self.rng = random.Random(ctx.get("seed", 7) * 1000 + k)
        self._cache = None
        self.drift = ((-1) ** k) * 0.5

    @property
    def dark(self):
        return self.theme in DARK_THEMES

    @property
    def ink(self):
        return WHITE if self.dark else PAPER_INK

    def path(self, p):
        return (self.ctx["base"] / p).resolve()

    def bg(self):
        return background(self.theme, self.W, self.H, self.accent, self.k).copy()

    def setup(self):
        pass

    def compose(self, i):
        raise NotImplementedError

    def camera(self, i):
        p = ease_in_out(i / max(1, self.n - 1))
        z = 1 + float(self.S.get("push", self.push)) * p
        mode = self.S.get("in")
        if mode == "zoom":
            z *= 1 + 0.22 * (1 - ease_out(prog(i, 0, 9)))
        return z, self.drift * p, 0.0

    def frame(self, i):
        if self._cache is not None and i >= self.settle:
            img = self._cache
        else:
            img = self.compose(i)
            if i >= self.settle:
                self._cache = img
        z, dx, dy = self.camera(i)
        if z > 1.0005:
            W, H = self.W, self.H
            w, h = W / z, H / z
            x0 = (W - w) / 2 * (1 + dx); y0 = (H - h) / 2 * (1 + dy)
            img = img.resize((W, H), Image.BILINEAR, box=(x0, y0, x0 + w, y0 + h))
        return self.transitions(img, i)

    def transitions(self, img, i):
        mode, out = self.S.get("in"), self.S.get("out")
        if mode == "glitch" and i < 5:
            img = glitch(img, [1, 0.75, 0.45, 0.2, 0.08][i], self.rng, self.u)
        elif mode == "flash" and i < 4:
            img = Image.blend(img, Image.new("RGB", img.size, WHITE), [0.85, 0.55, 0.25, 0.08][i])
        elif mode == "whip" and i < 6:
            img = whip(img, 1 - ease_out(i / 6), self.u)
        elif mode == "fade" and i < 8:
            img = Image.blend(Image.new("RGB", img.size, (0, 0, 0)), img, ease_out(i / 8))
        if out == "fade" and i >= self.n - 8:
            img = Image.blend(img, Image.new("RGB", img.size, (0, 0, 0)), ease_in_out((i - (self.n - 8)) / 8))
        return img


def glitch(img, k, rng, u):
    r, g, b = img.split()
    dx = int(22 * u * k)
    out = Image.merge("RGB", (ImageChops.offset(r, dx, 0), g, ImageChops.offset(b, -dx, 0)))
    W, H = img.size
    for _ in range(int(7 * k) + 1):
        y = rng.randrange(H); h = rng.randrange(int(6 * u) + 1, int(70 * u) + 2)
        s = rng.randint(-int(90 * u * k) - 1, int(90 * u * k) + 1)
        band = out.crop((0, y, W, min(H, y + h)))
        out.paste(ImageChops.offset(band, s, 0), (0, y))
    return out


def whip(img, k, u):
    W = img.width
    off = int(W * 0.45 * k ** 2)
    acc = ImageChops.offset(img, off, 0)
    for j in range(1, 4):
        acc = Image.blend(acc, ImageChops.offset(img, off + int(W * 0.04 * k * j), 0), 1 / (j + 1))
    return acc


class Chapter(Scene):
    theme_default = "black"
    push = 0.08
    settle = 20

    def setup(self):
        S, W, H, u = self.S, self.W, self.H, self.u
        kicker = S.get("kicker") or (f"ГЛАВА {S['num']}" if S.get("num") is not None else "")
        self.base = self.bg()
        bars = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(bars)
        a = self.accent
        for scale, wdt, al in ((1.0, 16, 255), (0.80, 7, 190), (1.22, 5, 120)):
            cx, cy, hw, hh = W / 2, H / 2, W * 0.56 * scale, H * 0.62 * scale
            pts = [(cx - hw, cy), (cx, cy - hh), (cx + hw, cy), (cx, cy + hh), (cx - hw, cy)]
            d.line(pts, fill=a + (al,), width=int(wdt * u), joint="curve")
        self.bars = glow(bars, a, 22 * u, 1.4)
        self.bars = self.bars.crop(((self.bars.width - W) // 2, (self.bars.height - H) // 2,
                                    (self.bars.width + W) // 2, (self.bars.height + H) // 2))
        title = S.get("title", "").upper()
        f, lines = fit_words(title, "Black", W * 0.74, H * 0.42, 150 * u, max_lines=2)
        self.title = metallic([" ".join(ln) for ln in lines], f, u, self.accent)
        self.title_pad = int(30 * u) + int(26 * u * 2.5) + int(6 * u * 2.5)  # празното около буквите
        self.kicker = text_rgba(kicker.upper(), font("Bold", 34 * u), (235, 235, 235, 255), tracking=0.18) if kicker else None

    def compose(self, i):
        c = self.base.copy()
        pb = ease_out(prog(i, 0, 12))
        put(c, self.bars, self.W / 2, self.H / 2, 1.12 - 0.12 * pb, pb)
        pt = ease_out(prog(i, 4, 12))
        flick = 0.35 if i in (6, 8) else 1.0
        cy = self.H / 2 + (24 * self.u if self.kicker else 0)
        put(c, self.title, self.W / 2, cy, 1.12 - 0.12 * pt, pt * flick)
        if self.kicker:
            pk = ease_out(prog(i, 2, 10))
            ky = cy - self.title.height / 2 + self.title_pad - 46 * self.u
            put(c, self.kicker, self.W / 2, ky - 22 * self.u * (1 - pk), 1, pk)
        return c


class Photo(Scene):
    """Снимка: "card" (с бяла рамка и сянка върху фона) или "full" (на цял екран, Кен Бърнс)."""
    settle = 18

    def setup(self):
        S, W, H, u = self.S, self.W, self.H, self.u
        self.style = S.get("style", "card")
        im = grade(load_photo(self.path(S["file"])), S.get("grade"), self.accent)
        self.label = tag(S["label"], self.accent, u) if S.get("label") else None
        self.sub = tag(S["sub"], PAPER_INK if not self.dark else (240, 240, 240), u, size=24, weight="SemiBold",
                       fg=WHITE if not self.dark else PAPER_INK) if S.get("sub") else None
        self.words = None
        if self.style == "full":
            self.push = 0.10
            base = cover(im, W, H, tuple(S.get("focus", (0.5, 0.4))))
            if S.get("label") or S.get("text"):
                shade = Image.new("L", (1, 256))
                for y in range(256):
                    shade.putpixel((0, y), int(200 * clamp((y / 255 - 0.45) / 0.55) ** 1.6))
                shade = shade.resize((W, H))
                base = Image.composite(Image.new("RGB", (W, H), (0, 0, 0)), base, shade)
            self.base = base
            if S.get("text"):
                self.words = word_layer(S["text"], S.get("highlight", []), self.accent, W * 0.82, H * 0.30,
                                        118 * u, dark=True, u=u, max_lines=2)
        else:
            self.base = self.bg()
            maxw, maxh = W * float(S.get("scale", 0.70)), H * float(S.get("scale", 0.70)) * 0.98
            self.card = shadowed(photo_card(im, maxw, maxh, u), u)

    def compose(self, i):
        c = self.base.copy()
        W, H, u = self.W, self.H, self.u
        if self.style == "full":
            if self.words:
                draw_words(c, self.words, W / 2, H * 0.80 - self.words["h"] / 2, i, 3)
            if self.label:
                put_tl(c, wipe(self.label, ease_out(prog(i, 4, 9))), 90 * u, H - 150 * u)
            return c
        p = ease_out(prog(i, 0, 7))
        cy = H / 2 - (18 * u if self.label else 0)
        put(c, self.card, W / 2, cy, 1.035 - 0.035 * p, 0.25 + 0.75 * p)
        if self.label:
            pad = int(18 * 3 * u) + 4
            x = W / 2 - self.card.width / 2 + pad + 26 * u
            y = cy + self.card.height / 2 - pad - self.label.height / 2 + 6 * u
            put_tl(c, wipe(self.label, ease_out(prog(i, 6, 9))), x, y)
            if self.sub:
                put_tl(c, wipe(self.sub, ease_out(prog(i, 10, 9))), x, y + self.label.height + 4 * u)
        return c


def word_layer(text, highlight, accent, maxw, maxh, start, dark, u, max_lines=3, box=False):
    """Подрежда думите и рисува всяка отделно (за поява дума по дума). highlight: думи или индекси."""
    text = text.upper()
    f, lines = fit_words(text, "Black", maxw, maxh, start, max_lines=max_lines, lh=1.0)
    hl = set()
    flat = [w for ln in lines for w in ln]
    for h in highlight or []:
        if isinstance(h, int):
            hl.add(h)
        else:
            hl |= {j for j, w in enumerate(flat) if w.strip(",.!?:;\"„“").upper() == str(h).upper()}
    base_col = WHITE if dark else PAPER_INK
    space = f.getlength(" ")
    lh = f.size * 1.0
    items, j, y = [], 0, 0
    for ln in lines:
        lw = sum(f.getlength(w) for w in ln) + space * (len(ln) - 1)
        x = -lw / 2
        for w in ln:
            if j in hl and box:
                im = tag(w, accent, u, size=f.size / u * 0.92, weight="Black", padx=14, pady=10)
            else:
                col = accent if j in hl else base_col
                im = text_rgba(w, f, col + (255,))
                if dark:
                    im = shadowed(im, u, r=10, off=(0, 6), a=0.55)
            ww = f.getlength(w)
            items.append((im, x + ww / 2, y + lh / 2))
            x += ww + space; j += 1
        y += lh
    return {"items": items, "h": y, "w": maxw}


def draw_words(c, L, cx, top, i, stagger=3, start=0):
    for j, (im, x, y) in enumerate(L["items"]):
        p = prog(i, start + j * stagger, 6)
        if p <= 0:
            continue
        put(c, im, cx + x, top + y, 1.28 - 0.28 * ease_out(p), clamp(p * 1.6))


class Filmstrip(Scene):
    def setup(self):
        S, W, H, u = self.S, self.W, self.H, self.u
        files = S.get("files") or [S["file"]]
        labels = S.get("labels") or [None] * len(files)
        n = len(files)
        fw = int(min(W * 0.27, (W * 0.88 - (n - 1) * 40 * u) / n)); fh = int(fw * 0.86)
        self.frames = []
        for f_, lb in zip(files, labels):
            im = grade(load_photo(self.path(f_)), S.get("grade", "bw"), self.accent)
            fr = shadowed(film_frame(im, fw, fh, u), u, r=14, off=(0, 10), a=0.5)
            self.frames.append((fr, tag(lb, self.accent, u, size=28) if lb else None))
        self.fw, self.fh, self.gap = fw, fh, 40 * u
        self.title = None
        if S.get("title"):
            f = font("Black", 76 * u)
            self.title = text_rgba(S["title"].upper(), f, self.accent + (255,))
        self.settle = 8 + 4 * n + 12
        self.base = self.bg()

    def compose(self, i):
        c = self.base.copy()
        W, H, u = self.W, self.H, self.u
        n = len(self.frames)
        total = n * self.fw + (n - 1) * self.gap
        cy = H / 2 + (40 * u if self.title else 0)
        if self.title:
            p = ease_out(prog(i, 0, 8))
            put(c, self.title, W / 2, cy - self.fh / 2 - 70 * u - 16 * u * (1 - p), 1, p)
        for j, (fr, lb) in enumerate(self.frames):
            x = W / 2 - total / 2 + j * (self.fw + self.gap) + self.fw / 2
            p = prog(i, 2 + 4 * j, 9)
            if p > 0:
                put(c, fr, x, cy, 0.86 + 0.14 * ease_back(p), clamp(p * 2))
            if lb is not None:
                pl = ease_out(prog(i, 9 + 4 * j, 8))
                put_tl(c, wipe(lb, pl), x - lb.width / 2, cy + self.fh / 2 + 18 * u)
        return c


class TV(Scene):
    def setup(self):
        S, W, H, u = self.S, self.W, self.H, self.u
        im = grade(load_photo(self.path(S["file"])), S.get("grade"), self.accent)
        w = int(W * 0.56); h = int(w * 0.62)
        self.tv = shadowed(tv_frame(im, w, h, u), u, r=22, off=(0, 16), a=0.5)
        self.th = h
        self.title = text_rgba(S["title"].upper(), font("Black", 64 * u), self.ink + (255,)) if S.get("title") else None
        self.label = tag(S["label"], self.accent, u) if S.get("label") else None
        self.base = self.bg()

    def compose(self, i):
        c = self.base.copy()
        W, H, u = self.W, self.H, self.u
        cy = H / 2 + (30 * u if self.title else 0)
        p = prog(i, 0, 10)
        put(c, self.tv, W / 2, cy, 0.82 + 0.18 * ease_back(p), clamp(p * 2.5))
        if self.title:
            pt = ease_out(prog(i, 5, 8))
            put(c, self.title, W / 2, cy - self.th / 2 - 62 * u - 14 * u * (1 - pt), 1, pt)
        if self.label:
            put_tl(c, wipe(self.label, ease_out(prog(i, 9, 9))), W / 2 - self.label.width / 2, cy + self.th / 2 + 20 * u)
        return c


class Keyword(Scene):
    """Голяма дума/фраза, дума по дума. Фон: тема (red/dark/paper) или снимка (затъмнена, ч/б)."""
    def setup(self):
        S, W, H, u = self.S, self.W, self.H, self.u
        if S.get("file"):
            im = load_photo(self.path(S["file"]))
            im = grade(cover(im, W, H), S.get("grade", "dark"), self.accent).filter(ImageFilter.GaussianBlur(3 * u))
            self.base = im
            dark = True
        else:
            if not S.get("theme"):
                self.theme = "red"
            self.base = self.bg()
            dark = self.dark
        # на червен фон акцентът не се вижда → подчертаната дума е почти черна; иначе е в акцента
        hl_col = (22, 6, 8) if (self.theme == "red" and not S.get("file")) else self.accent
        self.words = word_layer(S["text"], S.get("highlight", []), hl_col, W * 0.80, H * 0.52, 170 * u,
                                dark=dark, u=u, max_lines=3)
        self.sub = None
        if S.get("sub"):
            self.sub = text_rgba(S["sub"], font("SemiBold", 34 * u), (WHITE if dark else PAPER_INK) + (235,))
        self.settle = 3 * len(self.words["items"]) + 10

    def compose(self, i):
        c = self.base.copy()
        H = self.H
        top = H / 2 - self.words["h"] / 2 - (24 * self.u if self.sub else 0)
        draw_words(c, self.words, self.W / 2, top, i, 3)
        if self.sub:
            p = ease_out(prog(i, 3 * len(self.words["items"]), 8))
            put(c, self.sub, self.W / 2, top + self.words["h"] + 40 * self.u, 1, p)
        return c


class Year(Scene):
    """Голяма година/дата с въртящи се цифри (като брояч на слот машина)."""
    def setup(self):
        S, W, H, u = self.S, self.W, self.H, self.u
        self.text = str(S["text"])
        self.pattern = bool(S.get("pattern"))
        size = (230 if self.pattern else 300) * u
        self.f = font("Black", size if len(self.text) <= 5 else size * 5 / len(self.text))
        nacc = S.get("accent_digits", 2 if len(self.text) == 4 and self.text.isdigit() else 0)
        self.cols = [self.accent if j >= len(self.text) - nacc else (self.accent if self.pattern else self.ink)
                     for j in range(len(self.text))]
        self.widths = [self.f.getlength(ch) for ch in self.text]  # крайните ширини → „1994“ без дупка
        self.label = tag(S["label"], self.accent, u, size=40, weight="Black") if S.get("label") else None
        self.sub = text_rgba(S["sub"], font("SemiBold", 36 * u), self.ink + (230,)) if S.get("sub") else None
        self.base = self.bg()
        if self.pattern:
            d = ImageDraw.Draw(self.base, "RGBA")
            step = int(120 * u); bw, bh = int(64 * u), int(44 * u)
            for yy in range(-step // 2, H + step, step):
                for xx in range(-step // 2, W + step, step):
                    d.rounded_rectangle((xx, yy, xx + bw, yy + bh), radius=int(12 * u), outline=(30, 30, 32, 60),
                                        width=max(2, int(5 * u)))
            cw, ch = int(sum(self.widths) + 160 * u), int(cap_height(self.f) + 150 * u)
            card = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
            ImageDraw.Draw(card).rounded_rectangle((0, 0, cw - 1, ch - 1), radius=int(46 * u), fill=WHITE + (255,))
            put(self.base, shadowed(card, u, r=24, off=(0, 14), a=0.35), W / 2, H / 2)
        digits = [j for j, ch in enumerate(self.text) if ch.isdigit()]
        self.final_at = {j: 6 + 4 * k for k, j in enumerate(digits)}
        self.settle = max(self.final_at.values(), default=0) + 12

    def compose(self, i):
        c = self.base.copy()
        d = ImageDraw.Draw(c)
        W, H, u = self.W, self.H, self.u
        ch = cap_height(self.f)
        base_y = H / 2 + ch / 2 + (30 * u if self.label and not self.pattern else 0)
        x = W / 2 - sum(self.widths) / 2
        appear = ease_out(prog(i, 0, 6))
        for j, chh in enumerate(self.text):
            w = self.widths[j]
            col = self.cols[j]
            if chh.isdigit() and i < self.final_at[j]:
                r = random.Random(j * 997 + i // 2)
                glyph, dy = str(r.randrange(10)), (r.random() - 0.5) * 30 * u
                col = mix(col, (150, 150, 150) if not self.dark else (90, 90, 90), 0.5)
            else:
                glyph, dy = chh, 0
                if chh.isdigit():
                    q = prog(i, self.final_at[j], 4)
                    dy = -18 * u * (1 - ease_back(q, 2.5)) if q < 1 else 0
            col = mix(self.base.getpixel((int(W / 2), int(H / 2))), col, appear)
            d.text((x + w / 2, base_y + dy), glyph, font=self.f, fill=col, anchor="ms")
            x += w
        if self.label:
            p = ease_out(prog(i, 4, 9))
            put_tl(c, wipe(self.label, p), W / 2 - self.label.width / 2, base_y - ch - self.label.height - 34 * u)
        if self.sub:
            p = ease_out(prog(i, self.settle - 10, 8))
            put(c, self.sub, W / 2, base_y + 70 * u, 1, p)
        return c


class Counter(Scene):
    """Число, което брои до стойността си. style: pill | ring | plain."""
    def setup(self):
        S, W, H, u = self.S, self.W, self.H, self.u
        self.v1 = float(S["value"]); self.v0 = float(S.get("from", 0))
        self.dec = int(S.get("decimals", 0 if float(self.v1).is_integer() else 1))
        self.pre, self.suf = S.get("prefix", ""), S.get("suffix", "")
        self.style = S.get("style", "pill")
        self.cnt = int(min(float(S.get("count", 1.6)), self.n / self.fps * 0.6) * self.fps)
        final = f"{self.pre}{fmt_num(self.v1, self.dec)}{self.suf}"
        size = {"pill": 120, "ring": 100, "plain": 190}[self.style] * u
        if self.style == "ring":
            size = min(size, 100 * u * 6 / max(4, len(final)))
        self.f = font("Black", size)
        self.base = self.bg()
        if self.style == "pill":  # празна плочка с размера на крайното число, за да не „скача“
            full = pill(final, self.accent, u, size=size / u)
            self.box_bg = Image.new("RGBA", full.size, (0, 0, 0, 0))
            ImageDraw.Draw(self.box_bg).rounded_rectangle((0, 0, full.width - 1, full.height - 1),
                                                          radius=full.height // 2, fill=self.accent + (255,))
            self.box_bg = shadowed(self.box_bg, u, r=14, off=(0, 10), a=0.3)
        self.cap = text_rgba(S["caption"], font("SemiBold", 40 * u), self.ink + (235,)) if S.get("caption") else None
        self.settle = self.cnt + 14

    def value_at(self, i):
        p = ease_out_expo(prog(i, 4, self.cnt))
        return self.v0 + (self.v1 - self.v0) * p

    def compose(self, i):
        c = self.base.copy()
        W, H, u = self.W, self.H, self.u
        txt = f"{self.pre}{fmt_num(self.value_at(i), self.dec)}{self.suf}"
        ch = cap_height(self.f)
        cy = H / 2 - (30 * u if self.cap else 0)
        pin = prog(i, 0, 9)
        if self.style == "pill":
            put(c, self.box_bg, W / 2, cy, 0.7 + 0.3 * ease_back(pin), clamp(pin * 2))
            if pin > 0.3:
                ImageDraw.Draw(c).text((W / 2, cy + ch / 2), txt, font=self.f, fill=WHITE, anchor="ms")
            below = cy + self.box_bg.height / 2
        elif self.style == "ring":
            R = 210 * u
            d = ImageDraw.Draw(c)
            track = (200, 200, 200) if not self.dark else (60, 40, 42)
            d.ellipse((W / 2 - R, cy - R, W / 2 + R, cy + R), outline=track, width=int(16 * u))
            frac = float(self.S.get("ring", 1.0)) * ease_out(prog(i, 2, self.cnt + 4))
            if frac > 0:
                d.arc((W / 2 - R, cy - R, W / 2 + R, cy + R), -90, -90 + 360 * frac, fill=self.accent, width=int(16 * u))
            d.text((W / 2, cy + ch / 2), txt, font=self.f, fill=self.ink, anchor="ms")
            below = cy + R
        else:
            ImageDraw.Draw(c).text((W / 2, cy + ch / 2), txt, font=self.f, fill=self.accent, anchor="ms")
            below = cy + ch / 2
        if self.cap:
            p = ease_out(prog(i, 8, 8))
            put(c, self.cap, W / 2, below + 60 * u, 1, p)
        return c


class Headline(Scene):
    """Статия/заглавие: картинка (екранна снимка) или генерирана „вестникарска“ карта, наклонена, с маркер."""
    theme_default = "dark"
    settle = 26

    def setup(self):
        S, W, H, u = self.S, self.W, self.H, self.u
        self.base = self.bg()
        self.mark_boxes = []
        if S.get("file"):
            im = contain(load_photo(self.path(S["file"])), int(W * 0.62), int(H * 0.66)).convert("RGBA")
            if S.get("box"):
                x0, y0, x1, y1 = S["box"]
                self.mark_boxes = [(x0 * im.width, y0 * im.height, x1 * im.width, y1 * im.height)]
            self.card0 = im
        else:
            cw = int(W * 0.66)
            f = font("Black", 80 * u)
            hl = (S.get("highlight") or "").upper()
            title = S["text"].upper()
            lines = wrap_words(title.split(), f, cw - 120 * u, f.getlength(" "))
            src = (S.get("source") or "").upper()
            lh = 96 * u
            ch = int(150 * u + len(lines) * lh + 120 * u)
            card = Image.new("RGBA", (cw, ch), (250, 250, 248, 255))
            d = ImageDraw.Draw(card)
            fs = font("Bold", 30 * u)
            d.text((60 * u, 74 * u), src, font=fs, fill=(120, 120, 120), anchor="ls")
            d.line((60 * u, 100 * u, cw - 60 * u, 100 * u), fill=(205, 205, 205), width=max(1, int(3 * u)))
            y = 150 * u + 66 * u
            for ln in lines:
                s = " ".join(ln)
                d.text((60 * u, y), s, font=f, fill=(20, 20, 22), anchor="ls")
                if hl and hl in s:
                    a = s.index(hl)
                    x0 = 60 * u + f.getlength(s[:a]); x1 = x0 + f.getlength(hl)
                    self.mark_boxes.append((x0 - 8 * u, y - cap_height(f) - 12 * u, x1 + 8 * u, y + 14 * u))
                y += lh
            for k in range(3):
                yy = y + 8 * u + k * 26 * u
                d.rounded_rectangle((60 * u, yy, cw - (60 + 120 * k) * u, yy + 10 * u), radius=int(5 * u), fill=(222, 222, 222))
            self.card0 = card
        self.tilted_cache = {}

    def card_at(self, p):
        key = round(p, 2)
        if key not in self.tilted_cache:
            card = self.card0.copy()
            if self.mark_boxes and p > 0:
                ov = Image.new("RGBA", card.size, (0, 0, 0, 0))
                d = ImageDraw.Draw(ov)
                for x0, y0, x1, y1 in self.mark_boxes:
                    d.rectangle((x0, y0, x0 + (x1 - x0) * p, y1), fill=self.accent + (110,))
                card = Image.alpha_composite(card, ov)
            self.tilted_cache[key] = shadowed(tilt(card, self.u), self.u, r=26, off=(0, 20), a=0.55)
        return self.tilted_cache[key]

    def compose(self, i):
        c = self.base.copy()
        pin = ease_out(prog(i, 0, 9))
        pm = ease_in_out(prog(i, 10, 12))
        im = self.card_at(pm if self.mark_boxes else 0)
        put(c, im, self.W / 2, self.H / 2 + 60 * self.u * (1 - pin), 1, pin)
        return c


class Timeline(Scene):
    def setup(self):
        S, W, H, u = self.S, self.W, self.H, self.u
        self.pts = [str(x) for x in S["points"]]
        self.cur = int(S.get("current", len(self.pts) - 1))
        self.base = self.bg()
        self.fs = font("Bold", 36 * u)
        self.fb = font("Black", 84 * u)
        self.label = tag(S["label"], self.accent, u, size=30) if S.get("label") else None
        self.settle = 30

    def compose(self, i):
        c = self.base.copy()
        d = ImageDraw.Draw(c)
        W, H, u = self.W, self.H, self.u
        x0, x1, y = W * 0.1, W * 0.9, H * 0.56
        n = len(self.pts)
        xs = [x0 + (x1 - x0) * (k + 0.5) / n for k in range(n)]
        pl = ease_out(prog(i, 0, 14))
        lw = int(10 * u)
        d.line((x0 - W * 0.1, y, x0 + (x1 - x0 + W * 0.2) * pl - W * 0.1, y), fill=self.accent, width=lw)
        for k, x in enumerate(xs):
            if (x - x0 + W * 0.1) / (x1 - x0 + W * 0.2) <= pl:
                r = 13 * u
                d.ellipse((x - r, y - r, x + r, y + r), fill=self.base.getpixel((int(x), int(y) - 60)), outline=self.accent, width=int(6 * u))
                if k != self.cur:
                    d.text((x, y + 70 * u), self.pts[k], font=self.fs, fill=mix(self.ink, (128, 128, 128), 0.35), anchor="ms")
        pm = ease_in_out(prog(i, 12, 12))
        start = xs[max(0, self.cur - 1)] if self.cur > 0 else xs[0]
        mx = start + (xs[self.cur] - start) * pm
        if prog(i, 12, 1) > 0:
            tri = 22 * u
            d.polygon([(mx - tri, y - 46 * u - tri), (mx + tri, y - 46 * u - tri), (mx, y - 40 * u)], fill=self.ink)
            r = 22 * u
            d.ellipse((mx - r, y - r, mx + r, y + r), fill=self.accent)
        pc = prog(i, 22, 7)
        if pc > 0:
            im = text_rgba(self.pts[self.cur], self.fb, self.ink + (255,))
            put(c, im, xs[self.cur], y - 160 * u, 0.8 + 0.2 * ease_back(pc), clamp(pc * 2))
            if self.label:
                put_tl(c, wipe(self.label, ease_out(pc)), xs[self.cur] - self.label.width / 2, y + 100 * u)
        return c


class Icons(Scene):
    theme_default = "dark"

    def setup(self):
        S, W, H, u = self.S, self.W, self.H, self.u
        items = S["items"]
        n = len(items)
        self.R = int((150 if n <= 2 else 120 if n == 3 else 100) * u)
        self.base = self.bg()
        self.items = []
        for it in items:
            D = 2 * self.R
            circ = Image.new("RGBA", (D, D), (0, 0, 0, 0))
            ImageDraw.Draw(circ).ellipse((0, 0, D - 1, D - 1), fill=self.accent + (255,))
            ic = icon_silhouette(self.path(it["icon"]), int(D * 0.52)) if it.get("icon") else None
            if ic is None:
                g = it.get("glyph") or (it.get("label") or "?")[:1]
                ic = trim(text_rgba(g.upper(), font("Black", D * 0.48), WHITE + (255,)))
            circ.alpha_composite(ic, ((D - ic.width) // 2, (D - ic.height) // 2))
            circ = glow(circ, self.accent, 20 * u, 0.7) if self.dark else shadowed(circ, u, r=14, off=(0, 8), a=0.35)
            lb = text_rgba(it.get("label", "").upper(), font("Bold", 34 * u), self.ink + (255,), tracking=0.04) if it.get("label") else None
            self.items.append((circ, lb))
        self.settle = 8 + 6 * n + 14

    def compose(self, i):
        c = self.base.copy()
        d = ImageDraw.Draw(c)
        W, H, u = self.W, self.H, self.u
        n = len(self.items)
        span = min(W * 0.78, n * 2 * self.R * 2.1)
        xs = [W / 2 - span / 2 + span * (k + 0.5) / n for k in range(n)]
        cy = H / 2 - 30 * u
        for k in range(n - 1):  # пунктир между иконите
            p = ease_out(prog(i, 6 + 6 * k, 10))
            a, b = xs[k] + self.R * 1.15, xs[k + 1] - self.R * 1.15
            dash, x = 18 * u, a
            while x < a + (b - a) * p:
                d.line((x, cy, min(x + dash, a + (b - a) * p), cy), fill=mix(self.ink, self.accent, 0.5), width=int(5 * u))
                x += dash * 1.9
        for k, (circ, lb) in enumerate(self.items):
            p = prog(i, 2 + 6 * k, 10)
            if p > 0:
                put(c, circ, xs[k], cy, 0.5 + 0.5 * ease_back(p, 2.2), clamp(p * 2.5))
            if lb is not None:
                pl = ease_out(prog(i, 8 + 6 * k, 8))
                put(c, lb, xs[k], cy + self.R + 60 * u + 12 * u * (1 - pl), 1, pl)
        return c


class Versus(Scene):
    def setup(self):
        S, W, H, u = self.S, self.W, self.H, self.u
        files, labels = S["files"], S.get("labels") or [None, None]
        self.cards = []
        for f_, lb in zip(files, labels):
            im = grade(load_photo(self.path(f_)), S.get("grade"), self.accent)
            card = shadowed(photo_card(cover(im, int(W * 0.34), int(H * 0.58)), W * 0.34, H * 0.58, u), u)
            self.cards.append((card, tag(lb, self.accent, u) if lb else None))
        D = int(190 * u)
        vs = Image.new("RGBA", (D, D), (0, 0, 0, 0))
        ImageDraw.Draw(vs).ellipse((0, 0, D - 1, D - 1), fill=self.accent + (255,), outline=WHITE + (255,), width=int(8 * u))
        f = font("Black", 76 * u)
        ImageDraw.Draw(vs).text((D / 2, D / 2 + cap_height(f) / 2), S.get("center", "VS").upper(), font=f, fill=WHITE, anchor="ms")
        self.vs = shadowed(vs, u, r=16, off=(0, 8), a=0.45)
        self.base = self.bg()
        self.settle = 24

    def compose(self, i):
        c = self.base.copy()
        W, H, u = self.W, self.H, self.u
        cy = H / 2 - 10 * u
        for k, (card, lb) in enumerate(self.cards):
            p = ease_out(prog(i, k * 2, 10))
            side = -1 if k == 0 else 1
            x = W / 2 + side * W * 0.215 + side * W * 0.25 * (1 - p)
            put(c, card, x, cy, 1, clamp(p * 1.5))
            if lb:
                pl = ease_out(prog(i, 10 + 2 * k, 8))
                put_tl(c, wipe(lb, pl), x - lb.width / 2, cy + card.height / 2 - 60 * u)
        pv = prog(i, 9, 9)
        if pv > 0:
            put(c, self.vs, W / 2, cy, 0.4 + 0.6 * ease_back(pv, 2.4), clamp(pv * 2))
        return c


class Quote(Scene):
    def setup(self):
        S, W, H, u = self.S, self.W, self.H, self.u
        f, lines = fit_words(S["text"], "Bold", W * 0.68, H * 0.5, 66 * u, max_lines=5, lh=1.25)
        self.lines = [text_rgba(" ".join(ln), f, self.ink + (255,)) for ln in lines]
        self.lh = f.size * 1.25
        self.q = trim(text_rgba("“", font("Black", 300 * u), self.accent + (255,)))
        self.author = tag(S["author"], self.accent, u, size=30) if S.get("author") else None
        self.face = None
        if S.get("file"):
            D = int(150 * u)
            im = cover(grade(load_photo(self.path(S["file"])), S.get("grade"), self.accent), D, D).convert("RGBA")
            m = Image.new("L", (D, D), 0); ImageDraw.Draw(m).ellipse((0, 0, D - 1, D - 1), fill=255)
            im.putalpha(m)
            self.face = shadowed(im, u, r=12, off=(0, 6), a=0.4)
        self.base = self.bg()
        self.settle = 6 + 5 * len(self.lines) + 14

    def compose(self, i):
        c = self.base.copy()
        W, H, u = self.W, self.H, self.u
        x0 = W * 0.16
        top = H / 2 - len(self.lines) * self.lh / 2 - 20 * u
        pq = ease_out(prog(i, 0, 8))
        put_tl(c, self.q, x0, top - self.q.height - 40 * u + 20 * u * (1 - pq), pq)
        for k, im in enumerate(self.lines):
            p = ease_out(prog(i, 4 + 5 * k, 8))
            if p > 0:
                put_tl(c, wipe(im, p), x0, top + k * self.lh)
        pa = ease_out(prog(i, 6 + 5 * len(self.lines), 9))
        y = top + len(self.lines) * self.lh + 40 * u
        if self.face:
            put(c, self.face, x0 + self.face.width / 2 - 20 * u, y + 60 * u, 1, pa)
        if self.author:
            put_tl(c, wipe(self.author, pa), x0 + (self.face.width + 10 * u if self.face else 0), y + 40 * u)
        return c


class Subscribe(Scene):
    """Бутонът „абонирай се“: клипът на фабриката (зелен фон или с алфа), иначе вграден."""
    theme_default = "paper"
    push = 0.0

    def setup(self):
        S, W, H, u = self.S, self.W, self.H, self.u
        self.base = self.bg()
        clip = S.get("clip") or self.ctx.get("subscribe_clip")
        self.proc = None
        self.idx = -1
        self.last = None
        if clip and self.path(clip).exists():
            green = S.get("green", self.ctx.get("subscribe_green", False))
            vf = (f"chromakey={GREEN}:0.10:0.06,despill=type=green:mix=0.6," if green else "") + \
                 f"scale={W}:{H},fps={self.fps},format=rgba"
            self.cmd = ["ffmpeg", "-v", "error", "-i", str(self.path(clip)), "-vf", vf, "-f", "rawvideo", "-pix_fmt", "rgba", "-"]
        else:
            self.cmd = None
            self.btn = shadowed(pill("АБОНИРАЙ СЕ", self.accent, u, size=96), u, r=16, off=(0, 10), a=0.3)
            self.done = shadowed(pill("АБОНИРАН", (70, 70, 74), u, size=96), u, r=16, off=(0, 10), a=0.3)
        self.settle = 10 ** 9  # клипът се движи до края

    def clip_frame(self, i):
        if self.proc is None or i < self.idx:
            if self.proc:
                self.proc.kill()
            self.proc = subprocess.Popen(self.cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            self.idx = -1
        size = self.W * self.H * 4
        while self.idx < i:
            buf = self.proc.stdout.read(size)
            if len(buf) < size:
                return None
            self.last = Image.frombuffer("RGBA", (self.W, self.H), buf, "raw", "RGBA", 0, 1)
            self.idx += 1
        return self.last

    def compose(self, i):
        c = self.base.copy()
        W, H, u = self.W, self.H, self.u
        if self.cmd:
            fr = self.clip_frame(i)
            if fr is not None:
                c.paste(fr, (0, 0), fr)
            return c
        click = int(0.55 * min(self.n, 2.4 * self.fps))
        p = prog(i, 0, 10)
        btn = self.btn if i < click else self.done
        put(c, btn, W / 2, H / 2, 0.6 + 0.4 * ease_back(p, 2), clamp(p * 2))
        if i >= click:
            q = prog(i, click, 10)
            r = (40 + 260 * ease_out(q)) * u
            ImageDraw.Draw(c, "RGBA").ellipse((W / 2 + btn.width * 0.3 - r, H / 2 - r, W / 2 + btn.width * 0.3 + r, H / 2 + r),
                                              outline=self.accent + (int(200 * (1 - q)),), width=int(8 * u))
        # курсор
        pc = ease_in_out(prog(i, 6, click - 6))
        tx, ty = W / 2 + btn.width * 0.3, H / 2 + 10 * u
        x, y = tx + (W * 0.3) * (1 - pc), ty + (H * 0.35) * (1 - pc)
        s = 1.6 * u * (0.85 if abs(i - click) < 3 else 1)
        pts = [(0, 0), (0, 40), (10, 31), (17, 47), (24, 44), (17, 29), (30, 29)]
        ImageDraw.Draw(c).polygon([(x + a * s, y + b * s) for a, b in pts], fill=(20, 20, 20), outline=WHITE)
        return c

    def __del__(self):
        if getattr(self, "proc", None):
            self.proc.kill()


SCENES = {"chapter": Chapter, "photo": Photo, "filmstrip": Filmstrip, "tv": TV, "keyword": Keyword, "year": Year,
          "counter": Counter, "headline": Headline, "timeline": Timeline, "icons": Icons, "versus": Versus,
          "quote": Quote, "subscribe": Subscribe}


# ───────────────────────── план, проверка, рендер ─────────────────────────

def load_plan(path, preview=False):
    path = Path(path).resolve()
    P = json.loads(path.read_text())
    base = path.parent
    W, H = P.get("size", [1920, 1080])
    if preview:
        W, H = W // 2, H // 2
    fps = int(P.get("fps", 30))
    ctx = {"W": W, "H": H, "fps": fps, "base": base, "accent": P.get("accent", "#E3242B"),
           "theme": P.get("theme", "paper"), "seed": P.get("seed", 7),
           "subscribe_clip": P.get("subscribe_clip"), "subscribe_green": P.get("subscribe_green", False)}
    voice = (base / P["voice"]).resolve() if P.get("voice") else None
    scenes = sorted(P["scenes"], key=lambda s: float(s.get("t", s.get("start", 0))))
    for s in scenes:
        s["t"] = float(s.get("t", s.get("start", 0)))
    total = duration(voice) if voice else float(P.get("duration") or scenes[-1].get("end") or scenes[-1]["t"] + 3)
    fr = lambda t: int(round(t * fps))
    segs = []
    if scenes and scenes[0]["t"] > 0.5 / fps:  # празно начало → продължи първата сцена назад
        scenes[0]["t"] = 0.0
    for k, s in enumerate(scenes):
        a = fr(s["t"]); b = fr(scenes[k + 1]["t"]) if k + 1 < len(scenes) else fr(total)
        segs.append((s, a, b))
    return P, ctx, voice, total, segs


def check(path):
    P, ctx, voice, total, segs = load_plan(path)
    fps = ctx["fps"]
    errs, warns = [], []
    prev = None
    run_len = 0
    for k, (s, a, b) in enumerate(segs):
        t = s.get("type")
        n = b - a
        where = f"#{k} {t} @ {a / fps:.2f}s"
        if t not in SCENES:
            errs.append(f"{where}: непознат тип (има: {', '.join(TYPES)})"); continue
        if n < 0.5 * fps:
            errs.append(f"{where}: под 0.5 s ({n / fps:.2f} s)")
        elif t not in ("chapter", "subscribe") and n > 7 * fps:
            warns.append(f"{where}: {n / fps:.1f} s е дълго (норма 1.6–5.8 s); раздели я")
        elif t not in ("subscribe",) and n < 1.2 * fps:
            warns.append(f"{where}: {n / fps:.1f} s е много кратко за анимацията")
        for key in ("file",):
            if s.get(key) and not (ctx["base"] / s[key]).exists():
                errs.append(f"{where}: липсва {s[key]}")
        for f_ in s.get("files", []) or []:
            if not (ctx["base"] / f_).exists():
                errs.append(f"{where}: липсва {f_}")
        need = {"photo": ["file"], "tv": ["file"], "keyword": ["text"], "year": ["text"], "counter": ["value"],
                "timeline": ["points"], "icons": ["items"], "versus": ["files"], "quote": ["text"], "chapter": ["title"]}
        for key in need.get(t, []):
            if key not in s:
                errs.append(f"{where}: няма поле \"{key}\"")
        if t == "filmstrip" and not (s.get("files") or s.get("file")):
            errs.append(f"{where}: няма \"files\"")
        if t == "headline" and not (s.get("file") or s.get("text")):
            errs.append(f"{where}: нужно е \"file\" или \"text\"")
        if t == prev and t not in ("photo",):
            run_len += 1
            if run_len >= 1:
                warns.append(f"{where}: същият тип като предишната сцена (разнообрази)")
        else:
            run_len = 0
        prev = t
    kinds = {}
    for s, a, b in segs:
        kinds[s.get("type")] = kinds.get(s.get("type"), 0) + 1
    photo_share = sum(v for k_, v in kinds.items() if k_ in ("photo", "filmstrip", "tv", "versus")) / max(1, len(segs))
    print(f"Сцени: {len(segs)}, дължина {total:.1f} s, средно {total / max(1, len(segs)):.1f} s на сцена")
    print("По тип: " + ", ".join(f"{k_} {v}" for k_, v in sorted(kinds.items(), key=lambda x: -x[1])))
    print(f"Със снимки: {photo_share * 100:.0f}% (норма 50–75%)")
    for w in warns:
        print("ВНИМАНИЕ:", w)
    for e in errs:
        print("ГРЕШКА:", e)
    if errs:
        sys.exit(1)
    print("OK")


def scene_obj(s, ctx, k, n):
    sc = SCENES[s["type"]](s, ctx, k, n)
    sc.setup()
    return sc


def theme_filters(theme, grain):
    v = "vignette=angle=0.62" if theme in DARK_THEMES else "vignette=angle=0.42"
    g = f",noise=c0s={grain}:c0f=t+u" if grain else ""
    return v + g


def encode_args(ctx, preset):
    return ["-c:v", "libx264", "-preset", preset, "-crf", str(ctx.get("crf", 20)), "-pix_fmt", "yuv420p",
            "-r", str(ctx["fps"]), "-g", str(ctx["fps"] * 2), "-bf", "2", "-video_track_timescale", str(ctx["fps"] * 1000)]


def render_segment(job):
    k, s, ctx, n, out, preset, grain = job
    sc = scene_obj(s, ctx, k, n)
    W, H, fps = ctx["W"], ctx["H"], ctx["fps"]
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(fps),
           "-i", "-", "-vf", theme_filters(sc.theme, grain) + ",format=yuv420p"] + encode_args(ctx, preset) + [str(out)]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    for i in range(n):
        p.stdin.write(sc.frame(i).tobytes())
    p.stdin.close()
    err = p.stderr.read().decode(errors="ignore")
    if p.wait():
        raise RuntimeError(f"сцена {k}: ffmpeg: {err[-800:]}")
    return k


def sheet(path, out=None, preview=True):
    P, ctx, voice, total, segs = load_plan(path, preview=preview)
    thumbs = []
    for k, (s, a, b) in enumerate(segs):
        n = b - a
        sc = scene_obj(s, ctx, k, n)
        i = min(n - 1, max(sc.settle + 2 if sc.settle < 10 ** 6 else n // 2, int(n * 0.7)))
        im = sc.frame(i).resize((480, 270), Image.LANCZOS)
        d = ImageDraw.Draw(im)
        lab = f"#{k} {s['type']} {a / ctx['fps']:.1f}s"
        d.rectangle((0, 0, 9 + 11 * len(lab), 26), fill=(0, 0, 0))
        d.text((6, 4), lab, fill=WHITE, font=font("Bold", 16))
        thumbs.append(im)
    cols = 4
    rows = math.ceil(len(thumbs) / cols)
    grid = Image.new("RGB", (cols * 480 + (cols + 1) * 8, rows * 270 + (rows + 1) * 8), (40, 40, 40))
    for j, im in enumerate(thumbs):
        grid.paste(im, (8 + (j % cols) * 488, 8 + (j // cols) * 278))
    out = Path(out) if out else Path(path).resolve().with_name("sheet.jpg")
    grid.save(out, quality=88)
    print(f"Контактен лист: {out} ({len(thumbs)} сцени)")


def render(path, jobs=None, preview=False, only=None, clips_dir=None):
    P, ctx, voice, total, segs = load_plan(path, preview=preview)
    preset = os.environ.get("X264_PRESET", "veryfast" if preview else "medium")
    grain = int(P.get("grain", 5))
    if preview:
        ctx["crf"] = 23
    jobs = jobs or max(1, min(4, (os.cpu_count() or 2)))
    pick = [k for k in range(len(segs)) if only is None or k in only]
    td_obj = None
    if clips_dir:
        outdir = Path(clips_dir); outdir.mkdir(parents=True, exist_ok=True)
    else:
        td_obj = tempfile.TemporaryDirectory(); outdir = Path(td_obj.name)
    work = [(k, segs[k][0], ctx, segs[k][2] - segs[k][1], outdir / f"scene_{k:03d}.mp4", preset, grain)
            for k in pick if segs[k][2] > segs[k][1]]
    work.sort(key=lambda w: -w[3])  # дългите първи → по-равно натоварване
    done = 0
    with Pool(jobs) as pool:
        for _ in pool.imap_unordered(render_segment, work):
            done += 1
            print(f"\r  сцени {done}/{len(work)}", end="", flush=True)
    print()
    if clips_dir:
        print(f"Готово: {len(work)} клипа в {outdir}")
        return
    lst = outdir / "list.txt"
    lst.write_text("".join(f"file '{outdir / f'scene_{k:03d}.mp4'}'\n" for k in range(len(segs)) if segs[k][2] > segs[k][1]))
    out = (ctx["base"] / P.get("out", "video.mp4")).resolve()
    if preview:
        out = out.with_name(out.stem + "_preview" + out.suffix)
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lst)]
    if voice:
        cmd += ["-i", str(voice), "-map", "0:v", "-map", "1:a", "-c:a", "aac", "-b:a", "192k", "-ar", "48000"]
    cmd += ["-c:v", "copy", "-t", f"{segs[-1][2] / ctx['fps']:.6f}", "-movflags", "+faststart", str(out)]
    run(cmd)
    if td_obj:
        td_obj.cleanup()
    print(f"Готово: {out} ({duration(out):.2f} s, {len(segs)} сцени, {ctx['W']}x{ctx['H']})")


def main():
    ap = argparse.ArgumentParser(description="motion-docs рендер")
    ap.add_argument("cmd", choices=["check", "sheet", "render", "clips"])
    ap.add_argument("plan")
    ap.add_argument("--jobs", type=int)
    ap.add_argument("--preview", action="store_true", help="половин резолюция, бързо")
    ap.add_argument("--only", help="само тези сцени, напр. 3,7,8")
    ap.add_argument("--out")
    a = ap.parse_args()
    only = {int(x) for x in a.only.split(",")} if a.only else None
    if a.cmd == "check":
        check(a.plan)
    elif a.cmd == "sheet":
        sheet(a.plan, a.out, preview=not os.environ.get("SHEET_FULL"))
    elif a.cmd == "render" and not only:
        render(a.plan, a.jobs, a.preview, only)
    else:  # clips, или render --only (част от сцените не стига за цяло видео → отделни клипове)
        render(a.plan, a.jobs, a.preview, only, clips_dir=a.out or str(Path(a.plan).resolve().with_name("clips")))


if __name__ == "__main__":
    main()
