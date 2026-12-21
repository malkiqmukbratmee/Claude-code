"""Състояние на всяко видео от projects/registry.tsv: коя е следващата стъпка (за постоянната задача на фабриката).

    PYTHONUTF8=1 python tools/factory_status.py

Изход (по ред на папка):  Папка|стъпка|канал|заглавие|page|тъмб
стъпки: download (няма войс) → whisper → A → B → C → render → publish (има тъмб) | park (няма тъмб → ready_waiting_thumb)
        → done (качено) | waiting (вече в ready_waiting_thumb.txt)
Агент в процес се познава по qa/.agent_<етап> (пише го главната сесия при пускане; по-стар от 3 ч = мъртъв).
"""
import json
import time
KIT_HOLD = __import__('pathlib').Path(__file__).resolve().parent.parent / 'NEW_STYLE_HOLD'
from pathlib import Path

P = Path(__file__).resolve().parents[2] / "projects"
UP = Path.home() / ".config" / "youtube-cloud" / "uploads.jsonl"
OUT = Path("C:/Users/Ink/Downloads/01 Готови видеа")


def uploaded_titles():
    t = set()
    if UP.exists():
        for line in UP.read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(line)
            except Exception:
                continue
            t.add((r.get("channel", ""), r.get("title", "").strip().lower()))
    return t


def mp4_exists(d):
    try:
        pl = json.loads((d / "plan_long.json").read_text(encoding="utf-8"))
        pl = pl[0] if isinstance(pl, list) else pl
        return Path(pl["file"]).exists()
    except Exception:
        return False


def main():
    reg = P / "registry.tsv"
    waiting = (P / "ready_waiting_thumb.txt").read_text(encoding="utf-8") if (P / "ready_waiting_thumb.txt").exists() else ""
    ups = uploaded_titles()
    for line in reg.read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        f = (line.split("|") + [""] * 6)[:6]
        name, page, ch, title, voice, thumb = f
        d = P / name
        step = None
        log = d / "transcript" / "chunk.log"
        logtxt = log.read_text(encoding="utf-8", errors="replace") if log.exists() else ""
        last = logtxt.strip().splitlines()[-1] if logtxt.strip() else ""
        if (ch, title.strip().lower()) in ups:
            step = "done"
        elif name + "|" in waiting:
            step = "waiting"
        elif not (d / "voice.wav").exists() or (d / "voice.wav").stat().st_size < 100000:
            step = "download"
        elif not (last.startswith("words ") and int(last.split()[1] or 0) > 0):
            step = "whisper"
        elif not (d / "stage_A.txt").exists():
            step = "A"
        elif not (d / "stage_B.txt").exists():
            step = "B"
        elif not (d / "stage_C.txt").exists():
            step = "C"
        else:
            try:
                pl = json.loads((d / "plan_long.json").read_text(encoding="utf-8"))
                pl = pl[0] if isinstance(pl, list) else pl
                mp4 = Path(pl["file"])
            except Exception:
                mp4 = None
            if not mp4 or not mp4.exists():
                step = "render"
            elif thumb and thumb != "NONE":
                step = "publish"
            else:
                step = "park"
        # 04.12 17:00: всеки НОВ войс минава етап M (новият youtube-motion-intro, 35–40% анимации) преди рендера.
        if step in ("render", "publish", "park") and (d / "voice.wav").exists()                 and (d / "voice.wav").stat().st_mtime > 1796396400                 and not (d / "motion" / "segments.json").exists() and not mp4_exists(d):
            step = "M"
        busy = ""
        # 04.12: нови войсове (папка след 03.12 18:49) минават A/B/C, но рендер чака новия стил анимации (етап M),
        # докато Георги не го обясни — махни NEW_STYLE_HOLD от capcut-kit-main, когато етап M е готов.
        new_voice = (d / "voice.wav").exists() and (d / "voice.wav").stat().st_mtime > 1796316540  # 03.12.2026 18:49
        if step in ("render", "publish", "park") and new_voice and (KIT_HOLD).exists()                 and not (d / "motion" / "segments.json").exists():
            busy = " (агент: HOLD-нов стил)"
        if (d / "HOLD.txt").exists():  # 03.12: задържано (напр. чака новия стил анимации от Георги) — не се пипа
            busy = " (агент: HOLD)"
        for m in (d / "qa").glob(".agent_*") if (d / "qa").exists() else []:
            if time.time() - m.stat().st_mtime < 3 * 3600:
                busy = " (агент: " + m.name[7:] + ")"
        print(f"{name}|{step}{busy}|{ch}|{title}|{page}|{thumb}")


if __name__ == "__main__":
    main()
