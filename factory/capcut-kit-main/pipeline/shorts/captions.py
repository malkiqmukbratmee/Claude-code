"""Shorts "шо 1".."шо 5": titles like the user's hand fix in шо 1 (a blank line between
lines, scale 0.585 for two lines, the user's own шо 1 untouched) plus one-line
subtitles, white with a black stroke (the kit's caption template), on a new text track.
Words come from the whisper transcript of the long video, spelling fixed by hand."""
import copy, importlib.util, json, re, sys
from pathlib import Path
sys.path.append(str(Path(__file__).resolve().parents[1] / "voice-cut"))
import ytf_common

cb = ytf_common.load_bridge("cb")
STT = Path(sys.argv[1])
W = [[w["word"].strip(), w["start"], w["end"]] for s in json.load(open(STT / "audio.json"))["segments"] for w in s["words"]]
SHORTS = {  # draft: (source in-point, first word index, last word index, title or None to keep)
    "шо 1": (72.833, 221, 369, None),
    "шо 2": (211.833, 633, 784, "КАК ЛИТЕКС\n\nСТАНА ЦСКА?"),
    "шо 3": (285.533, 844, 997, "ЗАЩО ИМА\n\nДВА ЦСКА?"),
    "шо 4": (362.9, 1058, 1225, "8 МИЛИОНА\n\nЗА ЕМБЛЕМАТА"),
    "шо 5": (423.35, 1229, 1410, "ЗАЩО УЕФА\n\nСПРЯ ЦСКА?"),
}
SUB = "АБОНИРАЙ СЕ\n\nЗА КАНАЛА"; TITLE_SCALE, TITLE_Y = 0.5853208808272237, 0.66
# the user's own resize in шо 5 (font 24.1 at scale 0.687, below the photo), folded into the font
# size at scale 1 so the wrap width (line_max_width, measured before scaling) is the real screen width
CAP_SCALE, CAP_Y, CAP_SIZE = 1.0, -0.4237762237762235, 24.10869026184082 * 0.6870620286466051
CAP_WRAP = 0.96
FONT = ytf_common.find_font("Montserrat-Black.ttf")
# punctuation only steers where a subtitle ends; it is not shown (decimal "1,6" and "по-голям" stay)
clean = lambda t: re.sub(r"[.,!?:;„“\"]+(?=\s|$)|^[„“\"]+|[„“]", "", t)
FIX = {  # word index -> corrected text ("" drops the word)
    231: "лиценз", 246: "„А“ група", 253: "третото", 259: "привържениците", 270: "редовно", 278: "стадион",
    279: "„Българска", 280: "армия“", 301: "изненада", 306: "Купата", 311: "май", 316: "Монтана", 317: "1 на 0", 318: "", 319: "", 342: "признати",
    343: "задължения", 356: "спечелената", 363: "старият",
    649: "си", 652: "ЦСКА", 672: "„Българска", 673: "армия“.", 689: "Междувременно", 690: "", 698: "Първа лига",
    710: "лиценз", 746: "новият", 749: "сезона", 757: "„Българска", 758: "армия“.",
    844: "Междувременно", 845: "", 846: "", 865: "истинският", 872: "-ниското", 886: "юли", 890: "учреден", 899: "аматьорските",
    927: "следващите", 955: "привържениците", 966: "играе", 967: "на", 968: "„Българска", 969: "армия“",
    980: "поддръжниците", 989: "алтернатива,",
    1058: "Сред", 1060: "-ценните", 1075: "определена", 1090: "оказва", 1095: "май", 1110: "в спора",
    1123: "привърженици", 1176: "съдът", 1199: "историческия", 1208: "Купуването", 1224: "фалиралото",
    1225: "дружество.",
    1229: "Още", 1283: "кандидатства", 1284: "", 1303: "май", 1337: "временно", 1358: "временни", 1365: "Лига",
    1372: "него", 1373: "в турнира", 1376: "Дунав", 1377: "Русе,", 1386: "първенство.",
}


def words(i, j):
    out = []
    for k in range(i, j + 1):
        t, a, b = FIX.get(k, W[k][0]), W[k][1], W[k][2]
        t = re.sub(r"^ЦСК(?!А)", "ЦСКА", t).replace("UEFA", "УЕФА")
        if not t: continue
        if out and t[0] in "-,":  # "най -голямата", "1 ,6", "2016 -2017"
            out[-1][0] += t; out[-1][2] = b; continue
        out.append([t, a, b])
    return out


from PIL import ImageFont
_F = ImageFont.truetype(FONT, 100)
width = lambda ws: _F.getlength(" ".join(clean(x[0]) for x in ws))
# no subtitle is wider than the longest single word of all five shorts, so if that word fits, all do
MAXW = max(width([w]) for _, i, j, _ in SHORTS.values() for w in words(i, j))


def chunks(ws):
    cur, out = [], []
    for w in ws:
        if cur and width(cur + [w]) > 0.9 * MAXW:  # word groups stay a bit narrower than the widest word
            out.append(cur); cur = []
        cur.append(w)
        if w[0][-1] in ".?!,:;":
            out.append(cur); cur = []
    if cur: out.append(cur)
    return out


T = cb.TEMPLATES
CAP_MAT, CAP_SEG = json.loads((T / "text-material.json").read_text()), json.loads((T / "text-segment.json").read_text())
CAP_ANIM = json.loads((T / "text-ref-material_animations.json").read_text())


def retext(m, txt):
    c = json.loads(m["content"]); c["text"] = txt
    for st in c["styles"]: st["range"] = [0, len(txt)]
    m["content"] = json.dumps(c, ensure_ascii=False)


def mutate_for(name):
    a0, i, j, title = SHORTS[name]

    def mutate(d, folder):
        tm = {t["id"]: t for t in d["materials"]["texts"]}
        tracks = [t for t in d["tracks"] if t["type"] == "text"]
        if len(tracks) == 2 and RECAPTION:  # drop the old subtitle track, keep the titles
            d["tracks"].remove(max(tracks, key=lambda t: len(t["segments"]))); tracks = [t for t in d["tracks"] if t["type"] == "text"]
        if len(tracks) != 1: sys.exit(f"{name}: expected one text track; nothing written")
        total = d["duration"]
        for s in ([] if RECAPTION else tracks[0]["segments"]):
            m = tm[s["material_id"]]
            if s["target_timerange"]["start"] == 0 and title:
                retext(m, title)
            elif s["target_timerange"]["start"] > 0 and name != "шо 1":
                retext(m, SUB)
            else:
                continue
            s["clip"]["scale"] = {"x": TITLE_SCALE, "y": TITLE_SCALE}; s["clip"]["transform"] = {"x": 0.0, "y": TITLE_Y}
        segs = []
        cs = chunks(words(i, j))
        for k, c in enumerate(cs):
            st = max(0, round((c[0][1] - a0) * 30))
            en = round(((cs[k + 1][0][1] if k + 1 < len(cs) and cs[k + 1][0][1] - c[-1][2] < 0.4 else c[-1][2] + 0.15) - a0) * 30)
            en = min(en, round(total * 30 / 1e6))
            if en <= st: continue
            m = copy.deepcopy(CAP_MAT); m["id"] = cb.uid(); retext(m, " ".join(clean(w[0]) for w in c))
            con = json.loads(m["content"])
            for sty in con["styles"]: sty["size"] = CAP_SIZE; sty["font"]["path"] = FONT
            m.update(content=json.dumps(con, ensure_ascii=False), font_size=CAP_SIZE, font_path=FONT, line_max_width=CAP_WRAP)
            m["fonts"] = [dict(f, path=FONT) for f in m["fonts"]]
            an = copy.deepcopy(CAP_ANIM); an["id"] = cb.uid()
            d["materials"]["texts"].append(m); d["materials"]["material_animations"].append(an)
            s = copy.deepcopy(CAP_SEG)
            dur = (en - st) * 1_000_000 // 30
            s.update(id=cb.uid(), material_id=m["id"], extra_material_refs=[an["id"]], render_index=14001,
                     source_timerange={"start": 0, "duration": dur},
                     target_timerange={"start": st * 1_000_000 // 30, "duration": dur})
            s["clip"]["scale"] = {"x": CAP_SCALE, "y": CAP_SCALE}; s["clip"]["transform"] = {"x": 0.0, "y": CAP_Y}
            segs.append(s)
        d["tracks"].append({"id": cb.uid(), "type": "text", "segments": segs, "flag": 1, "attribute": 0,
                            "name": "", "is_default_name": True})
        print(f"{name}: {len(segs)} subtitles")
    return mutate


RECAPTION = "--recaption" in sys.argv
if "--dry-run" in sys.argv:
    print("widest word:", max((w for _, i, j, _ in SHORTS.values() for w in words(i, j)), key=lambda w: width([w]))[0])
    for name, (a0, i, j, _) in SHORTS.items():
        print("==", name); print(" | ".join(" ".join(clean(w[0]) for w in c) for c in chunks(words(i, j))))
    sys.exit()
for name in SHORTS:
    cb.edit_draft(name, mutate_for(name), reopen=False)
