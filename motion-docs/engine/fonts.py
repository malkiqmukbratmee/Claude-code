"""Намира шрифтовете: MOTION_FONT_DIRS / YTF_FONT_DIRS, fonts/ до този файл, системните папки и кеша на CapCut.

Нужни са Montserrat Black, ExtraBold, Bold и SemiBold (с кирилица). Липсващо тегло пада към най-близкото налично.
"""
import os
import sys
from pathlib import Path

HOME = Path.home()
WEIGHTS = {
    "Black": ["Montserrat-Black.ttf", "Montserrat-ExtraBold.ttf", "Montserrat-Bold.ttf"],
    "ExtraBold": ["Montserrat-ExtraBold.ttf", "Montserrat-Black.ttf", "Montserrat-Bold.ttf"],
    "Bold": ["Montserrat-Bold.ttf", "Montserrat-ExtraBold.ttf", "Montserrat-SemiBold.ttf", "Montserrat-Black.ttf"],
    "SemiBold": ["Montserrat-SemiBold.ttf", "Montserrat-Bold.ttf", "Montserrat-Medium.ttf", "Montserrat-Black.ttf"],
}
FALLBACK = ["DejaVuSans-Bold.ttf", "Arial Bold.ttf", "arialbd.ttf"]


def font_dirs():
    env = os.environ.get("MOTION_FONT_DIRS", "") + ":" + os.environ.get("YTF_FONT_DIRS", "")
    dirs = [Path(p).expanduser() for p in env.split(":") if p]
    dirs += [Path(__file__).resolve().parent / "fonts", HOME / ".local/share/fonts", HOME / ".fonts",
             HOME / "Library/Fonts", Path("/Library/Fonts"), Path("/System/Library/Fonts/Supplemental"),
             Path("/usr/share/fonts"), Path("/usr/local/share/fonts"), Path("C:/Windows/Fonts"),
             HOME / "Downloads/za edit/capcut-kit-main", HOME / "Desktop/za edit/capcut-kit-main"]
    return [d for d in dirs if d.exists()]


_cache = {}


def find_font(*names, required=True):
    key = names
    if key in _cache:
        return _cache[key]
    hit = None
    for d in font_dirs():
        hit = next((str(d / n) for n in names if (d / n).exists()), None)
        if hit:
            break
    if not hit:
        for d in font_dirs():
            for n in names:
                hit = next((str(p) for p in d.rglob(n)), None)
                if hit:
                    break
            if hit:
                break
    if not hit and required:
        sys.exit(f"Не намирам шрифт {' / '.join(names)}. Пусни setup.sh или задай MOTION_FONT_DIRS.")
    _cache[key] = hit
    return hit


def weight_font(weight):
    return find_font(*WEIGHTS.get(weight, WEIGHTS["Bold"]), required=False) or find_font(*FALLBACK)


if __name__ == "__main__":
    for w in WEIGHTS:
        print(f"{w:10s} {weight_font(w)}")
