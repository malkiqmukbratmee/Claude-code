"""Мишка, клавиатура и снимка на екрана за CapCut на Windows (само за експорта)."""
import ctypes
import ctypes.wintypes as w
import subprocess
import sys
import time
from pathlib import Path

ctypes.windll.user32.SetProcessDPIAware()
U = ctypes.windll.user32
K = ctypes.windll.kernel32


class LASTINPUTINFO(ctypes.Structure):
    _fields_ = [("cbSize", w.UINT), ("dwTime", w.DWORD)]


def idle_seconds():
    i = LASTINPUTINFO(cbSize=ctypes.sizeof(LASTINPUTINFO))
    U.GetLastInputInfo(ctypes.byref(i))
    return (K.GetTickCount() - i.dwTime) / 1000.0


def screen_size():
    return U.GetSystemMetrics(0), U.GetSystemMetrics(1)


def windows(title_part="CapCut"):
    res = []
    def cb(h, _):
        if U.IsWindowVisible(h):
            n = U.GetWindowTextLengthW(h)
            b = ctypes.create_unicode_buffer(n + 1)
            U.GetWindowTextW(h, b, n + 1)
            r = w.RECT(); U.GetWindowRect(h, ctypes.byref(r))
            if title_part.lower() in b.value.lower() and (r.right - r.left > 200 or U.IsIconic(h)):
                res.append((h, b.value, (r.left, r.top, r.right, r.bottom)))
        return True
    U.EnumWindows(ctypes.WINFUNCTYPE(ctypes.c_bool, w.HWND, w.LPARAM)(cb), 0)
    return res


def front(h):
    U.ShowWindow(h, 9 if U.IsIconic(h) else 5)
    U.keybd_event(0x12, 0, 0, 0); U.keybd_event(0x12, 0, 2, 0)  # Alt, иначе Windows не дава фокус
    U.SetForegroundWindow(h)
    time.sleep(0.4)


def maximize(h):
    U.ShowWindow(h, 3)
    time.sleep(0.6)


class Guard:
    """Преди всяко действие проверява, че отпред е прозорец на CapCut; иначе спира, за да не се кликне другаде."""
    pids = None

    @classmethod
    def arm(cls):
        import subprocess
        r = subprocess.run(["powershell", "-NoProfile", "-Command", "(Get-Process CapCut).Id"], capture_output=True)
        cls.pids = {int(x) for x in r.stdout.split()}

    @classmethod
    def check(cls):
        if cls.pids is None:
            return
        h = U.GetForegroundWindow()
        pid = w.DWORD(); U.GetWindowThreadProcessId(h, ctypes.byref(pid))
        if pid.value not in cls.pids:
            raise RuntimeError("Фокусът не е в CapCut, спирам.")


def click(x, y, double=False):
    Guard.check()
    U.SetCursorPos(int(x), int(y)); time.sleep(0.12)
    for _ in range(2 if double else 1):
        U.mouse_event(2, 0, 0, 0, 0); time.sleep(0.04); U.mouse_event(4, 0, 0, 0, 0); time.sleep(0.07)


VK = {"enter": 0x0D, "esc": 0x1B, "tab": 0x09, "ctrl": 0x11, "shift": 0x10, "alt": 0x12, "e": 0x45, "a": 0x41, "s": 0x53, "backspace": 0x08, "delete": 0x2E}


def key(*names):
    Guard.check()
    codes = [VK[n] for n in names]
    for c in codes: U.keybd_event(c, 0, 0, 0); time.sleep(0.03)
    for c in reversed(codes): U.keybd_event(c, 0, 2, 0); time.sleep(0.03)


def set_clipboard(text):
    p = subprocess.run(["powershell", "-NoProfile", "-Command", "[Console]::InputEncoding=[Text.Encoding]::UTF8; $input | Set-Clipboard"], input=text, text=True, encoding="utf-8", capture_output=True)
    if p.returncode:
        sys.exit(p.stderr)


def paste(text):
    set_clipboard(text); time.sleep(0.15); key("ctrl", "a"); time.sleep(0.1)
    Guard.check()
    U.keybd_event(0x11, 0, 0, 0); U.keybd_event(0x56, 0, 0, 0); U.keybd_event(0x56, 0, 2, 0); U.keybd_event(0x11, 0, 2, 0)


def shot(out, bbox=None):
    from PIL import ImageGrab
    im = ImageGrab.grab(bbox=bbox, all_screens=False)
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    im.save(out)
    return im


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "shot":
        print(shot(sys.argv[2]).size, screen_size())
    elif cmd == "windows":
        for x in windows(sys.argv[2] if len(sys.argv) > 2 else "CapCut"):
            print(x)
    elif cmd == "idle":
        print(round(idle_seconds(), 1))
