"""Експорт от CapCut на Windows с мишка: отваря черновата, пуска Export, чака файла.

    uv run --with pillow python tools/export_queue.py --add "<чернова> | <ПРЕФИКС> - <Заглавие>"
    uv run --with pillow python tools/export_queue.py --watch [--idle 120]
    uv run --with pillow python tools/export_queue.py --once "<чернова>" "<име на файла>"

Опашката е za edit/export-queue.txt (ред: чернова | име). Готовото отива в ~/Downloads/01 Готови видеа.
Кликва само ако мишка и клавиатура не са пипани --idle секунди. Преди всяко действие проверява, че CapCut е отпред.
Координатите са за прозорец на цял екран, 1920x1080; при друга резолюция измери наново DIALOG.
"""
import argparse
import json
import os
import re
import shutil
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ccdraft as cc  # noqa: E402
import gui  # noqa: E402

KIT = Path(__file__).resolve().parent.parent
ZA = KIT.parent
QUEUE = ZA / "export-queue.txt"
LOG = ZA / "export-queue.log"
OUT = Path.home() / "Downloads" / "01 Готови видеа"
CAPCUT_VIDEOS = Path(os.environ["LOCALAPPDATA"]) / "CapCut" / "Videos"
SHOTS = ZA / "export-shots"

EXPORT_TOP = (1730, 22)        # бутонът Export горе вдясно
NAME = (1240, 222)
PATH = (1220, 268)
EXPORT_OK = (1245, 890)        # Export в диалога
DONE_CLOSE = (1344, 872)       # Close в панела след експорта
FIRST_TILE = (383, 955)      # най-новата чернова на началния екран


def log(*a):
    line = time.strftime("%Y-%m-%d %H:%M:%S ") + " ".join(str(x) for x in a)
    print(line, flush=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def main_window():
    # Редакторът е отделен прозорец над началния екран; EnumWindows връща най-горния първи.
    wins = [x for x in gui.windows() if x[1] == "CapCut" and (x[2][2] - x[2][0] > 1000 or x[2][0] < -30000)]
    return wins[0][0] if wins else None


def fullscreen(h):
    r = gui.w.RECT(); gui.U.GetWindowRect(h, gui.ctypes.byref(r))
    gui.front(h)
    if r.left > -5 or r.right - r.left < 1900:
        gui.maximize(h); time.sleep(1.5)


def is_cyan(px):
    r, g, b = px[:3]
    return r < 80 and g > 170 and b > 170


def dialog_open(im):
    return is_cyan(im.getpixel((EXPORT_OK[0] - 35, EXPORT_OK[1])))


def wait_window(timeout=90):
    t0 = time.time()
    relaunched = 0
    while time.time() - t0 < timeout:
        h = main_window()
        if h:
            return h
        if not cc.is_running() and relaunched < 2:  # понякога CapCut пада при автоматичното отваряне на последната чернова
            relaunched += 1
            cc.launch_capcut()
            time.sleep(15)
        time.sleep(2)
    raise RuntimeError("CapCut не се отвори")


def dismiss_popups():
    """Затваря прозореца „Environment testing“, който CapCut показва след срив; иначе пречи на всичко."""
    for h, title, _ in gui.windows("Environment"):
        gui.U.PostMessageW(h, 0x0010, 0, 0)
        time.sleep(1)


def open_draft(draft):
    dismiss_popups()
    """След рестарт CapCut отваря последната записана чернова; иначе кликва първата плочка."""
    lock = cc.ROOT / draft / ".locked"
    # След срив или убит CapCut .locked остава: тогава се отваряше друга чернова (Петрохан шорт 5 x8).
    # Истински отворена е само черновата с най-новия .locked, и то само докато CapCut работи.
    locks = sorted(cc.ROOT.glob("*/.locked"), key=lambda p: p.stat().st_mtime)
    if lock.exists() and (not cc.is_running() or locks[-1] != lock):
        if cc.is_running() and not cc.quit_capcut(90):
            raise RuntimeError("CapCut не се затвори")
        lock.unlink()
    if not lock.exists():
        # Началният екран подрежда по последна промяна: първата плочка трябва да е точно тази чернова.
        if cc.is_running() and not cc.quit_capcut(90):
            raise RuntimeError("CapCut не се затвори")
        cc.bump(draft)
    if not cc.is_running():
        cc.launch_capcut()
        time.sleep(15)
    h = wait_window()
    gui.Guard.arm()
    gui.front(h); gui.maximize(h); time.sleep(1.5)
    SHOTS.mkdir(parents=True, exist_ok=True)
    gui.key("esc"); time.sleep(.5)  # затваря евентуално меню

    def in_editor():
        im = gui.shot(SHOTS / "state.png")
        return is_cyan(im.getpixel((1695, 22))) or dialog_open(im)  # под отворения диалог бутонът е затъмнен

    t0 = time.time()
    clicked = 0
    while time.time() - t0 < 180:
        h = main_window() or h
        fullscreen(h); time.sleep(.5)
        if in_editor() and lock.exists():
            time.sleep(10)  # времева линия и визуализация
            h = main_window() or h
            fullscreen(h); time.sleep(.5)
            if in_editor():
                return h
        elif not in_editor() and time.time() - t0 > 12:
            im = gui.shot(SHOTS / "home.png")
            if is_cyan(im.getpixel((830, 601))):  # „Turn on notifications?“ закрива началния екран: Cancel
                gui.click(1039, 601); time.sleep(1.5)
            if promo_open(im):  # реклама „CapCut Ultra is live“ отгоре: X горе вдясно
                gui.click(1897, 22); time.sleep(2)
                im = gui.shot(SHOTS / "home.png")
                clicked = 0  # кликовете под рекламата не са стигнали до плочката
            r, g, b = im.getpixel((800, 760))[:3]
            if r > 140 and b > 200 and g < 140:  # 23.11: прозорец „CapCut Pro / Purchase“ в средата: X горе вдясно на прозореца
                gui.click(1161, 236); time.sleep(2)
                im = gui.shot(SHOTS / "home.png")
                clicked = 0
            if clicked < 3:
                gui.click(*FIRST_TILE); clicked += 1
                time.sleep(20)
        time.sleep(2)
    raise RuntimeError(f"Черновата {draft} не се отвори")


def promo_open(im):
    """Рекламният прозорец на началния екран: светла лента „Take a look“ върху тъмен фон."""
    bright = lambda p: sum(p[:3]) > 600
    dark = lambda p: sum(p[:3]) < 120
    return all(bright(im.getpixel((x, 521))) for x in (700, 1236, 1800)) and dark(im.getpixel((1236, 600))) and dark(im.getpixel((1236, 440)))


def dismiss_tip():
    """Жълтата подсказка („Interactive edit“/EditPilot) долу вдясно спира клика по Export: бутонът ѝ Close е долу вляво."""
    im = gui.shot(SHOTS / "tip.png")
    pts = [(x, y) for x in range(1100, 1915, 6) for y in range(500, 1015, 6)
           if (lambda p: p[0] > 225 and 170 < p[1] < 225 and p[2] < 90)(im.getpixel((x, y)))]
    if len(pts) > 200:
        x0 = min(p[0] for p in pts); y1 = max(p[1] for p in pts)
        gui.click(x0 + 28, y1 - 24); time.sleep(1.5)
        return True
    return False


def close_done_panel():
    """Панелът „споделяне“ след експорта: само Close, никога Share. Височината му зависи от видеото."""
    im = gui.shot(SHOTS / "done_panel.png")
    ys = [y for y in range(780, 1000) if is_cyan(im.getpixel((1210, y)))]
    if ys:
        gui.click(DONE_CLOSE[0], (ys[0] + ys[-1]) // 2); time.sleep(1.2)


def export_one(draft, name, tmo=7200):
    OUT.mkdir(parents=True, exist_ok=True)
    SHOTS.mkdir(parents=True, exist_ok=True)
    target = OUT / f"{name}.mp4"
    if target.exists():
        raise RuntimeError(f"Вече има {target}")
    h = open_draft(draft)
    gui.Guard.arm()
    gui.front(h); time.sleep(1)
    dismiss_tip()
    if not dialog_open(gui.shot(SHOTS / "dialog.png")):
        gui.click(*EXPORT_TOP)
    t0 = time.time()
    retried = False
    while time.time() - t0 < 45:  # при дълга чернова диалогът се отваря бавно
        time.sleep(1.5)
        im = gui.shot(SHOTS / "dialog.png")
        if dialog_open(im):
            break
        if not retried and time.time() - t0 > 12:
            retried = True
            dismiss_tip(); gui.key("esc"); time.sleep(.5)
            gui.click(*EXPORT_TOP)
    else:
        raise RuntimeError(f"Няма диалог за експорт, виж {SHOTS / 'dialog.png'}")
    time.sleep(1)
    # CapCut пише в папката си под името на черновата; файлът се мести и преименува след това.
    # Ако името е заето, CapCut сам добавя (1); затова се следи кой файл е нов, а не името.
    before = set(p.name for p in CAPCUT_VIDEOS.glob("*.mp4"))
    want = json.loads((cc.ROOT / draft / "draft_content.json").read_text(encoding="utf-8"))["duration"] / 1e6
    gui.click(*EXPORT_OK)
    log("експорт тръгна:", draft, "->", name, f"{want:.1f} s")
    t0 = time.time(); src = None
    while time.time() - t0 < tmo:
        # временните файлове на CapCut са с uuid вместо име и изчезват след края
        new = [p for p in CAPCUT_VIDEOS.glob("*.mp4") if p.name not in before and not re.fullmatch(r"[0-9a-fA-F-]{30,}", p.stem)]
        if new:
            p = max(new, key=lambda x: x.stat().st_mtime)
            try:
                if abs(cc.ffprobe_dur(p) - want) < 1.0:
                    src = p
                    break
            except Exception:
                pass
        time.sleep(4)
    if src is None:
        raise RuntimeError("Експортът не приключи навреме")
    time.sleep(3)
    gui.shot(SHOTS / "done.png")
    shutil.copyfile(src, target)  # CapCut често още държи файла, затова копие
    try:
        src.unlink()
    except PermissionError:
        pass
    gui.front(h); time.sleep(.5)
    close_done_panel()
    log("готово:", target, f"{target.stat().st_size / 1e6:.1f} MB", f"{time.time() - t0:.0f} s")
    return target


def pop():
    if not QUEUE.exists():
        return None
    lines = [x for x in QUEUE.read_text(encoding="utf-8").splitlines() if x.strip()]
    return lines


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--add")
    ap.add_argument("--watch", action="store_true")
    ap.add_argument("--once", nargs=2)
    ap.add_argument("--idle", type=float, default=120)
    ap.add_argument("--wait", type=float, default=30, help="--once: секунди без мишка и клавиатура преди старт")
    a = ap.parse_args()
    if a.add:
        with open(QUEUE, "a", encoding="utf-8") as f:
            f.write(a.add.strip() + "\n")
        print("добавено:", a.add)
    elif a.once:
        for attempt in range(6):
            while gui.idle_seconds() < a.wait:  # чака потребителят да спре да пипа мишката и клавиатурата
                time.sleep(2)
            try:
                print(export_one(*a.once))
                break
            except RuntimeError as e:
                # „Няма диалог“: Export е натиснат, преди дългата чернова да зареди; повтаря се (Мразени марки, 12.11)
                if not any(k in str(e) for k in ("Фокусът", "Няма диалог")) or attempt == 5:
                    raise
                log("прекъснато, чакам пак:", e)
                time.sleep(5)
    elif a.watch:
        while True:
            lines = pop()
            if lines and gui.idle_seconds() >= a.idle:
                draft, name = [x.strip() for x in lines[0].split("|", 1)]
                try:
                    export_one(draft, name)
                    QUEUE.write_text("\n".join(lines[1:]) + "\n", encoding="utf-8")
                except Exception as e:
                    log("ГРЕШКА:", draft, e)
                    QUEUE.write_text("\n".join(lines[1:] + [lines[0]]) + "\n", encoding="utf-8")
            time.sleep(15)


if __name__ == "__main__":
    main()
