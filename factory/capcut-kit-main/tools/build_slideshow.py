"""Сглобява чернова на CapCut от готовите неща на проекта: бял фон, снимки по думите, карти, бутон, нарязан войс.

    uv run --with pillow --with numpy python tools/build_slideshow.py <проект> "<име на черновата>" <войс> [--placeholders]

Чете от папката на проекта:
  pauses/new_segments2.json   [[source_start, source_end, ...], ...] (подравнени към 1/30 s)
  script_tags.txt             "# N Заглавие" и изреченията (същите като във войса)
  timeline_words.json         [{"w","s","e"}, ...] думите върху нарязания войс
  photos/photos.json          снимките след прегледа (ако няма и е зададено --placeholders: сиви плочки за тест)

Първият ред на секция с номер е изговореното заглавие: на него стои карта, не снимка.
Изреченията с „абонир“ остават празни (бял екран) и върху тях върви бутонът, без звук.
Записва и plan_build.json и timeline_sheet.jpg за проверка.
"""
import argparse
import difflib
import json
import re
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ccdraft as cc  # noqa: E402

KIT = Path(__file__).resolve().parent.parent
WHITE = KIT / "assets" / "white_1920x1080.png"
SUB = KIT / "assets" / "subscribe-white.mp4"
FONT = KIT / "fonts" / "Montserrat-Black.ttf"
MIN_LEN, MAX_LEN = 1.6, 5.8
# Динамика (Георги, 11.11.2026): нов кадър на всеки 1–2 s. Снимка, която трябва да стои по-дълго,
# се реже на кадри до MAX_SHOT, като всеки следващ е приближение на същата снимка (punch-in).
MAX_SHOT = 2.0
ZOOMS = (0.8, 0.96, 0.88)
FR = 1 / cc.FPS


def split_long(items, words):
    # Георги 30.11.2026: БЕЗ приближения (punch-in) на същата снимка. Снимка се показва веднъж и се сменя
    # с друга. Дълъг слот не се реже на зуумове: остава един кадър и се отчита като „дълъг кадър“,
    # за да го запълни Stage B с друга одобрена снимка (expand_photos / повторна употреба не в съседен слот).
    out = []
    for kind, s, e, f, w, h, t in items:
        out.append((kind, s, e, f, w, h, t, 0))
    return out


def split_long_zoom_OLD(items, words):  # старият вариант с приближения — забранен от 30.11
    out = []
    for kind, s, e, f, w, h, t in items:
        if kind != "photo" or e - s <= MAX_SHOT:
            out.append((kind, s, e, f, w, h, t, 0)); continue
        n = -(-(e - s) // 1.7)  # ceil; с подравняването по думи кадрите остават около 1–2 s
        n = int(n)
        ws = [x for x in words if s + 0.6 <= x["s"] <= e - 0.6]
        cuts = [s] + [snap(s + (e - s) * i / n, ws) for i in range(1, n)] + [e]
        cuts = sorted(set(round(c, 4) for c in cuts))
        for i in range(len(cuts) - 1):
            if cuts[i + 1] - cuts[i] > 0.05:
                out.append((kind, cuts[i], cuts[i + 1], f, w, h, t, i % len(ZOOMS)))
    return out


def norm(t):
    return re.sub(r"[^0-9a-zа-яѝ]", "", t.lower())


def card(text, out):
    W, H = 1920, 1080
    im = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(im)
    size = 120
    while size > 30:
        f = ImageFont.truetype(str(FONT), size)
        b = d.multiline_textbbox((0, 0), text, font=f, align="center", spacing=size // 4)
        if b[2] - b[0] <= W * 0.85 and b[3] - b[1] <= H * 0.6:
            break
        size -= 4
    d.multiline_text((W / 2, H / 2), text, font=f, fill="black", anchor="mm", align="center", spacing=size // 4)
    im.save(out, quality=95)


def parse_script(path):
    TAG = re.compile(r"\[[^\]|]+\|\d+\]")
    secs, cur = [], None
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        if line.startswith("#"):
            cur = {"title": line.lstrip("# ").strip(), "sent": []}; secs.append(cur); continue
        cur["sent"].append(TAG.sub("", line).strip())
    return secs


def align(secs, words):
    """Начален час на всяко изречение от сценария, през думите на whisper."""
    toks, owner = [], []
    for si, s in enumerate(secs):
        for ti, t in enumerate(s["sent"]):
            for w in t.split():
                n = norm(w)
                if n:
                    toks.append(n); owner.append((si, ti))
    wn = [norm(w["w"]) for w in words]
    sm = difflib.SequenceMatcher(None, toks, wn, autojunk=False)
    t2w = {}
    for a, b, n in sm.get_matching_blocks():
        for k in range(n):
            t2w[a + k] = b + k
    known = sorted(t2w)
    start = {}
    for i, own in enumerate(owner):
        if own in start:
            continue
        if i in t2w:
            start[own] = words[t2w[i]]["s"]
        else:  # интерполация между съседните познати думи
            lo = max([k for k in known if k < i], default=None)
            hi = min([k for k in known if k > i], default=None)
            if lo is None:
                start[own] = words[t2w[hi]]["s"] if hi is not None else 0.0
            elif hi is None:
                start[own] = words[t2w[lo]]["e"]
            else:
                ta, tb = words[t2w[lo]]["s"], words[t2w[hi]]["s"]
                start[own] = ta + (tb - ta) * (i - lo) / (hi - lo)
    # 16.11: ако първата дума не е подравнена, интерполацията започва първото изречение късно (бял екран, Komunizam 0.7 s)
    if words and (0, 0) in start:
        start[(0, 0)] = min(start[(0, 0)], words[0]["s"])
    print(f"подравнени думи: {len(t2w)}/{len(toks)}")
    return start


def snap(t, words):
    if not words:
        return t
    return min((w["s"] for w in words), key=lambda s: abs(s - t))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("project"); ap.add_argument("name"); ap.add_argument("voice")
    ap.add_argument("--placeholders", action="store_true"); ap.add_argument("--overwrite", action="store_true")
    ap.add_argument("--plan-only", action="store_true")
    a = ap.parse_args()
    P = Path(a.project).resolve()
    segs = json.loads((P / "pauses/new_segments2.json").read_text(encoding="utf-8"))
    words = json.loads((P / "timeline_words.json").read_text(encoding="utf-8"))
    secs = parse_script(P / "script_tags.txt")
    photos = []
    pj = P / "photos/photos.json"
    if pj.exists():
        photos = json.loads(pj.read_text(encoding="utf-8"))
    elif not a.placeholders:
        sys.exit("Няма photos/photos.json")
    voice = Path(a.voice).resolve()
    voice_dur = int(cc.ffprobe_dur(voice) * 1e6)

    # войсът: начала по кадри, кумулативно
    total_fr = 0
    audio = []
    for s, e, *_ in segs:
        fs, fe = cc.frames(s), cc.frames(e)
        audio.append((cc.us(fs), total_fr, fe - fs))
        total_fr += fe - fs
    total = total_fr / cc.FPS

    start = align(secs, words)
    order = [(si, ti) for si, s in enumerate(secs) for ti in range(len(s["sent"]))]
    t_of = lambda k: start[k]
    end_of = {}
    for i, k in enumerate(order):
        end_of[k] = t_of(order[i + 1]) if i + 1 < len(order) else total

    (P / "cards").mkdir(exist_ok=True)
    cf = P / "cue_names.txt"
    cue = [x.strip() for x in cf.read_text(encoding="utf-8").splitlines() if x.strip()] if cf.exists() else []
    items, subs = [], []
    for si, sec in enumerate(secs):
        numbered = bool(re.match(r"^\d+\s", sec["title"])) and not sec["title"].startswith("0 ")
        for ti, text in enumerate(sec["sent"]):
            k = (si, ti); a0, b0 = t_of(k), end_of[k]
            if "абонир" in text.lower():
                subs.append((a0, b0))
                # Бутонът трае до 7.9 s; останалото от изречението никога не остава бял екран (Георги, 10.11.2026).
                tail = a0 + 7.9
                if b0 - tail > 0.3:
                    ph = [p for p in photos if p["section"] == si and p["sent"] == ti]
                    if not ph:
                        before = [p for p in photos if (p["section"], p["sent"]) < (si, ti)]
                        ph = before[-1:] or photos[:1]
                    ws = [w for w in words if tail - 1e-3 <= w["s"] < b0]
                    n = max(1, min(len(ph), int(-(-(b0 - tail) // MAX_SHOT))))  # 03.12: без зуум и след бутона кадър до MAX_SHOT
                    cuts = [tail] + [snap(tail + (b0 - tail) * i / n, ws) for i in range(1, n)] + [b0]
                    for i, p in enumerate(ph[:n]):
                        items.append(("photo", cuts[i], cuts[i + 1], p["file"], p["w"], p["h"], text))
                continue
            if numbered and ti == 0:
                f = P / "cards" / f"card{si:02d}.jpg"
                card(text.rstrip(".!?…").upper(), f)  # заглавията на екрана са с главни букви (Георги, 10.11.2026)
                items.append(("card", a0, b0, str(f), 1920, 1080, text)); continue
            ph = [p for p in photos if p["section"] == si and p["sent"] == ti]
            if a.placeholders:
                n = max(1, round((b0 - a0) / 3.0))
                f = P / "cards" / "placeholder.jpg"
                if not f.exists():
                    Image.new("RGB", (1600, 1000), (150, 150, 150)).save(f, quality=85)
                ph = [{"file": str(f), "w": 1600, "h": 1000}] * n
            if not ph:
                continue
            ws = [w for w in words if a0 - 1e-3 <= w["s"] < b0]
            def cue_time(p):
                name = next((c for c in cue if norm(c) in norm(p.get("query", ""))), None)
                return next((w["s"] for w in ws if name and norm(w["w"]).startswith(norm(name)[:5])), None)
            if len(ph) > 1 and all(cue_time(p) is not None for p in ph):
                ph = sorted(ph, key=cue_time)  # редът на имената в изречението
            n = len(ph)
            cuts = [a0] + [snap(a0 + (b0 - a0) * i / n, ws) for i in range(1, n)] + [b0]
            for i, p in enumerate(ph):  # смяна точно на името, когато изречението изрежда хора
                q = p.get("query", "")
                name = next((c for c in cue if norm(c) in norm(q)), None)
                if i and name:
                    hit = next((w["s"] for w in ws if norm(w["w"]).startswith(norm(name)[:5])), None)
                    if hit is not None and hit > cuts[i - 1] + 0.3:
                        cuts[i] = hit
            for i, p in enumerate(ph):
                if cuts[i + 1] - cuts[i] > 0.05:
                    items.append(("photo", cuts[i], cuts[i + 1], p["file"], p["w"], p["h"], text))
    items.sort(key=lambda x: x[1])

    # Без дупки: всяка снимка стига до следващата (освен до бутона, картите и бял екран нарочно)
    # Бутонът стои от началото на изречението до следващата снимка, най-много 7.9 s.
    sub_spans = []
    for a0, b0 in subs:
        nxt = min([it[1] for it in items if it[1] >= b0 - 0.02], default=total)
        sub_spans.append((a0, min(nxt, a0 + 7.9)))
    fixed = []
    for i, it in enumerate(items):
        kind, s, e, f, w, h, t = it
        nxt = items[i + 1][1] if i + 1 < len(items) else total
        limit = min([x[0] for x in sub_spans if x[0] >= s] + [nxt])
        e = min(limit, nxt)
        fixed.append((kind, s, e, f, w, h, t))
    fixed = split_long(fixed, words)

    # запис
    d = cc.Draft()
    main_t = d.track("video"); over = d.track("video"); button = d.track("video"); aud = d.track("audio")
    d.photo(main_t, WHITE, 1920, 1080, 0, cc.us(total_fr))
    plan = []
    prev_end = 0
    for kind, s, e, f, w, h, t, z in fixed:
        fs = max(cc.frames(s), prev_end); fe = cc.frames(e)
        if fe <= fs:
            continue
        d.photo(over, f, w, h, cc.us(fs), cc.us(fe) - cc.us(fs), scale=1.0 if kind == "card" else ZOOMS[z], render=1)
        plan.append({"kind": kind, "start": fs / cc.FPS, "end": fe / cc.FPS, "file": f, "text": t, "zoom": ZOOMS[z]})
        prev_end = fe
    if sub_spans:
        if not SUB.exists():
            sys.exit(f"Няма {SUB}")
        media = int(cc.ffprobe_dur(SUB) * 1e6)
        for a0, b0 in sub_spans:
            fs = cc.frames(a0); fe = cc.frames(b0)  # same frame as the photo end (limit=a0): no 1-frame white gap
            d.video(button, SUB, 1920, 1080, media, 0, cc.us(fs), cc.us(fe) - cc.us(fs), volume=0.0, render=2, has_audio=False)
            plan.append({"kind": "subscribe", "start": fs / cc.FPS, "end": fe / cc.FPS})
    for src_us, tf, n in audio:
        d.audio(aud, voice, voice_dur, src_us, cc.us(tf), cc.us(tf + n) - cc.us(tf))
    (P / "plan_build.json").write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")

    if a.plan_only:  # само план и листове за проверка, без да се пипа CapCut
        ph_only = [x for x in plan if x["kind"] == "photo"]
        durs = [x["end"] - x["start"] for x in ph_only]
        print(f"план: {total:.1f} s, кадри {len(ph_only)} от {len(set(x['file'] for x in ph_only))} снимки, "
              f"приближения {sum(x['zoom'] != ZOOMS[0] for x in ph_only)}, карти {sum(x['kind']=='card' for x in plan)}, бутон {len(sub_spans)}")
        if durs:
            print(f"снимка: мин {min(durs):.2f} ср {sum(durs)/len(durs):.2f} макс {max(durs):.2f}")
            longs = [x for x in ph_only if x["end"] - x["start"] > MAX_SHOT + 0.05]
            if longs:  # Георги 30.11: без зуум → тези слотове трябва да получат още снимки
                print(f"ДЪЛГИ КАДРИ над {MAX_SHOT} s (без зуум, добави снимки): {len(longs)}: "
                      + ", ".join(f"{x['start']:.1f}-{x['end']:.1f}" for x in longs[:40]))
        return
    if cc.is_running() and not cc.quit_capcut():
        sys.exit("CapCut не се затвори")
    folder = d.save(a.name, overwrite=a.overwrite)
    ph_only = [x for x in plan if x["kind"] == "photo"]
    durs = [x["end"] - x["start"] for x in ph_only]
    print(f"чернова: {folder}\nдължина {total:.1f} s, кадри {len(ph_only)} от {len(set(x['file'] for x in ph_only))} снимки, карти {sum(x['kind']=='card' for x in plan)}, бутон {len(sub_spans)}")
    if durs:
        print(f"снимка: мин {min(durs):.2f} ср {sum(durs)/len(durs):.2f} макс {max(durs):.2f}")


if __name__ == "__main__":
    main()
