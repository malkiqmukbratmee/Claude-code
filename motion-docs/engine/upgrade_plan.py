"""Превръща plan.json на render_long.py (снимки + карти + „абонирай се“) в scenes.json за motion.py.

    python3 upgrade_plan.py plan.json [--out scenes.json] [--accent "#E3242B"]

Това е стартовата точка без никаква мисъл: всяка снимка става сцена "photo" (всяка пета дълга е на цял екран),
всяка карта „N. Заглавие“ става "chapter", всяко „абонирай се“ става "subscribe". След това режисурата
(references/directing.md) сменя част от снимките с keyword / year / counter / filmstrip и т.н.
"""
import argparse
import json
import re
from pathlib import Path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("plan")
    ap.add_argument("--out")
    ap.add_argument("--accent", default="#E3242B")
    a = ap.parse_args()
    src = Path(a.plan).resolve()
    P = json.loads(src.read_text())

    items = []
    for x in P.get("photos", []):
        items.append({"t": x["start"], "end": x["end"], "type": "photo", "file": x["file"]})
    for x in P.get("cards", []):
        if x.get("file"):
            items.append({"t": x["start"], "end": x["end"], "type": "photo", "file": x["file"]})
            continue
        m = re.match(r"\s*(\d+)[.)]\s*(.+)", x["text"])
        sc = {"t": x["start"], "end": x["end"], "type": "chapter", "title": (m.group(2) if m else x["text"]).strip()}
        if m:
            sc["num"] = int(m.group(1))
        items.append(sc)
    items.sort(key=lambda s: s["t"])

    # „абонирай се“: своя сцена; снимката отдолу продължава след края на бутона
    for sp in P.get("subscribe", []):
        a0, b0 = sp["start"], sp["end"]
        under = next((s for s in items if s["type"] == "photo" and s["t"] < b0 <= s["end"]), None)
        items = [s for s in items if not (a0 <= s["t"] < b0)]
        items.append({"t": a0, "end": b0, "type": "subscribe"})
        if under and under["end"] - b0 > 0.8:
            items.append({**under, "t": b0})
    items.sort(key=lambda s: s["t"])

    n_photo = 0
    for s in items:
        if s["type"] == "photo":
            n_photo += 1
            if n_photo % 5 == 0 and s["end"] - s["t"] >= 3.0:
                s["style"] = "full"
        if s["type"] == "chapter":
            s["out"] = "fade"
        s.pop("end", None)

    out = {
        "voice": P["voice"], "out": P.get("out", "video.mp4"), "size": P.get("size", [1920, 1080]),
        "fps": P.get("fps", 30), "accent": a.accent, "theme": "paper", "grain": 5,
        "scenes": items,
    }
    if P.get("subscribe_clip"):
        out["subscribe_clip"] = P["subscribe_clip"]
        out["subscribe_green"] = P.get("subscribe_green", False)
    dst = Path(a.out) if a.out else src.with_name("scenes.json")
    dst.write_text(json.dumps(out, ensure_ascii=False, indent=1))
    kinds = {}
    for s in items:
        kinds[s["type"]] = kinds.get(s["type"], 0) + 1
    print(f"{dst}: {len(items)} сцени ({', '.join(f'{k} {v}' for k, v in kinds.items())})")


if __name__ == "__main__":
    main()
