"""Пише чернови на CapCut за Windows от файлове (9.7.x, draft_content.json е обикновен JSON).

Шаблонът е взет от чернова, записана от самия CapCut: assets/sample_draft_content.json,
sample_draft_meta_info.json и sample_root_entry.json. CapCut трябва да е затворен при запис.

Правила от старите чернови на Mac:
- времената са подравнени към кадър 1/30 s, иначе CapCut ги мести при зареждане;
- target началата се трупат кумулативно в µs, за да няма 1 µs дупки между сегментите на войса;
- белият фон е на главната песен, снимките са на песен над него с мащаб 0.8.
"""
import copy
import json
import os
import subprocess
import sys
import time
import uuid
from pathlib import Path

KIT = Path(__file__).resolve().parent.parent
ASSETS = KIT / "assets"
ROOT = Path(os.environ["LOCALAPPDATA"]) / "CapCut" / "User Data" / "Projects" / "com.lveditor.draft"
APPS = Path(os.environ["LOCALAPPDATA"]) / "CapCut" / "Apps"
FPS = 30
PHOTO_DUR = 10_800_000_000


def uid():
    return str(uuid.uuid4()).upper()


def posix(p):
    return str(Path(p).resolve()).replace("\\", "/")


def frames(t):
    return round(t * FPS)


def us(fr):
    return fr * 1_000_000 // FPS


# ---------- процесът на CapCut ----------
def is_running():
    r = subprocess.run(["tasklist", "/FI", "IMAGENAME eq CapCut.exe", "/FO", "CSV", "/NH"], capture_output=True)
    return b"CapCut.exe" in r.stdout


def quit_capcut(timeout=40):
    """Затваря нормално (WM_CLOSE към прозореца); при запис на чернова CapCut трябва да е спрян."""
    if not is_running():
        return True
    # Първото затваряне връща от редактора към началния екран, второто спира програмата.
    ps = "Get-Process CapCut -ErrorAction SilentlyContinue | Where-Object {$_.MainWindowHandle -ne 0} | ForEach-Object { [void]$_.CloseMainWindow() }"
    t0 = time.time()
    last = 0.0
    while time.time() - t0 < timeout:
        if not is_running():
            return True
        if time.time() - last >= 8:
            subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True)
            last = time.time()
        time.sleep(1)
    # Не се затваря сам (остане ли скрит диалог): CapCut пази черновите автоматично, спираме процеса.
    subprocess.run(["taskkill", "/IM", "CapCut.exe", "/T", "/F"], capture_output=True)
    for _ in range(25):
        time.sleep(1)
        if not is_running():
            return True
    return False


def latest_exe():
    vers = [d for d in APPS.iterdir() if d.is_dir() and (d / "CapCut.exe").exists()]
    vers.sort(key=lambda d: [int(x) for x in d.name.split(".")])
    return vers[-1] / "CapCut.exe"


def launch_capcut():
    subprocess.run(["powershell", "-NoProfile", "-Command", f'Start-Process -FilePath "{APPS / "CapCut.exe"}"'], capture_output=True)


# ---------- шаблон ----------
def _load(name):
    return json.loads((ASSETS / name).read_text(encoding="utf-8"))


_SAMPLE = None


def sample():
    global _SAMPLE
    if _SAMPLE is None:
        _SAMPLE = _load("sample_draft_content.json")
    return _SAMPLE


AUDIO_MATERIAL = {
    "app_id": 0, "category_id": "", "category_name": "local", "check_flag": 3, "copyright_limit_type": "none",
    "effect_id": "", "formula_id": "", "intensifies_path": "", "is_ai_clone_tone": False,
    "is_text_edit_overdub": False, "is_ugc": False, "local_material_id": "", "music_id": "", "query": "",
    "request_id": "", "resource_id": "", "search_id": "", "source_from": "", "source_platform": 0,
    "team_id": "", "text_id": "", "tone_category_id": "", "tone_category_name": "", "tone_effect_id": "",
    "tone_effect_name": "", "tone_platform": "", "tone_second_category_id": "", "tone_second_category_name": "",
    "tone_speaker": "", "tone_type": "", "type": "extract_music", "video_id": "", "wave_points": [],
}


def ffprobe_dur(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                       capture_output=True, text=True, encoding="utf-8")
    return float(r.stdout.strip())


class Draft:
    def __init__(self, width=1920, height=1080):
        self.d = copy.deepcopy(sample())
        self.d["id"] = uid()
        self.d["tracks"] = []
        self.d["duration"] = 0
        self.d["canvas_config"].update(width=width, height=height, ratio="original")
        s = self.d["materials"]
        self._m_video = s["videos"][0]
        self._seg = sample()["tracks"][0]["segments"][0]
        self._extras = {k: s[k][0] for k in ("speeds", "placeholder_infos", "canvases", "sound_channel_mappings",
                                             "material_colors", "vocal_separations")}
        for k in list(s):
            if isinstance(s[k], list):
                s[k] = []
        self.w, self.h = width, height
        self._media = {}  # (път, тип) -> id на материала; една снимка може да се ползва повече пъти

    # ---------- песни ----------
    def track(self, kind):
        t = {"id": uid(), "type": kind, "segments": [], "flag": 0, "attribute": 0, "name": "", "is_default_name": True}
        if kind == "video" and any(x["type"] == "video" for x in self.d["tracks"]):
            t["flag"] = 2
        self.d["tracks"].append(t)
        return t

    def _extra(self, key):
        e = copy.deepcopy(self._extras[key])
        e["id"] = uid()
        self.d["materials"][key].append(e)
        return e["id"]

    def _beat(self):
        b = {"ai_beats": {"beat_speed_infos": [], "beats_path": "", "beats_url": "", "melody_path": "", "melody_percents": [0.0],
                          "melody_url": ""}, "enable_ai_beats": False, "gear": 404, "gear_count": 0, "id": uid(), "mode": 404,
             "type": "beats", "user_beats": [], "user_delete_ai_beats": None}
        self.d["materials"]["beats"].append(b)
        return b["id"]

    def _material(self, path, kind, w, h, dur, has_audio):
        key = (posix(path), kind)
        if key in self._media:
            return self._media[key]
        m = copy.deepcopy(self._m_video)
        m.update(id=uid(), type=kind, duration=dur, path=posix(path), width=w, height=h, has_audio=has_audio,
                 material_name=Path(path).name, local_material_id=str(uuid.uuid4()), unique_id=uuid.uuid4().hex)
        self.d["materials"]["videos"].append(m)
        self._media[key] = m["id"]
        return m["id"]

    def _video_seg(self, track, mid, src, tgt, scale, volume, render):
        s = copy.deepcopy(self._seg)
        s.update(id=uid(), material_id=mid, source_timerange=src, target_timerange=tgt, volume=volume,
                 last_nonzero_volume=1.0 if volume == 0 else volume, render_index=render, track_render_index=render,
                 extra_material_refs=[self._extra("speeds"), self._extra("placeholder_infos"), self._extra("canvases"),
                                      self._extra("sound_channel_mappings"), self._extra("material_colors"),
                                      self._extra("vocal_separations")])
        s["clip"]["scale"] = {"x": scale, "y": scale}
        track["segments"].append(s)
        self.d["duration"] = max(self.d["duration"], tgt["start"] + tgt["duration"])
        return s

    def keyframes(self, seg, prop, points):
        """points: [(µs от началото на сегмента, стойност), ...]; prop: KFTypePositionY, KFTypeAlpha."""
        seg["common_keyframes"].append({"id": uid(), "material_id": "", "property_type": prop, "keyframe_list": [
            {"curveType": "Line", "graphID": "", "id": uid(), "left_control": {"x": 0.0, "y": 0.0},
             "right_control": {"x": 0.0, "y": 0.0}, "string_value": "", "time_offset": t, "values": [v]} for t, v in points]})
        return seg

    def text(self, track, text, start_us, dur_us, font_path, size=16.56, y=-0.424, stroke=0.04, render=15000):
        n = len(text)
        content = {"text": text, "styles": [{"fill": {"alpha": 1.0, "content": {"render_type": "solid", "solid": {"alpha": 1.0, "color": [1.0, 1.0, 1.0]}}},
                                             "range": [0, n], "size": size, "bold": False, "italic": False, "underline": False,
                                             "strokes": [{"content": {"render_type": "solid", "solid": {"alpha": 1.0, "color": [0.0, 0.0, 0.0]}}, "width": stroke}],
                                             "font": {"id": "", "path": posix(font_path)}, "useLetterColor": True}]}
        m = {"id": uid(), "type": "text", "content": json.dumps(content, ensure_ascii=False), "alignment": 1, "typesetting": 0,
             "letter_spacing": 0.0, "line_spacing": 0.02, "line_feed": 1, "line_max_width": 0.96, "force_apply_line_max_width": False,
             "check_flag": 7, "global_alpha": 1.0, "fixed_width": -1.0, "fixed_height": -1.0, "bold_width": 0.0, "font_size": size,
             "text_color": "#FFFFFF", "border_color": "#000000", "border_width": stroke, "font_path": posix(font_path), "recognize_type": 0}
        self.d["materials"]["texts"].append(m)
        s = copy.deepcopy(self._seg)
        s.update(id=uid(), material_id=m["id"], source_timerange=None, target_timerange={"start": start_us, "duration": dur_us}, volume=1.0,
                 render_index=render, track_render_index=render, extra_material_refs=[self._extra("speeds"), self._extra("placeholder_infos")])
        s["clip"]["transform"] = {"x": 0.0, "y": y}
        track["segments"].append(s)
        self.d["duration"] = max(self.d["duration"], start_us + dur_us)
        return s

    def photo(self, track, path, w, h, start_us, dur_us, scale=1.0, render=0):
        mid = self._material(path, "photo", w, h, PHOTO_DUR, False)
        return self._video_seg(track, mid, {"start": 0, "duration": dur_us}, {"start": start_us, "duration": dur_us}, scale, 1.0, render)

    def video(self, track, path, w, h, media_dur_us, src_us, start_us, dur_us, scale=1.0, volume=1.0, render=0, has_audio=True):
        mid = self._material(path, "video", w, h, media_dur_us, has_audio)
        return self._video_seg(track, mid, {"start": src_us, "duration": dur_us}, {"start": start_us, "duration": dur_us}, scale, volume, render)

    def _audio_material(self, path, dur_us):
        key = (posix(path), "audio")
        if key not in self._media:
            m = dict(AUDIO_MATERIAL)
            m.update(id=uid(), duration=dur_us, path=posix(path), name=Path(path).name,
                     local_material_id=str(uuid.uuid4()), music_id=str(uuid.uuid4()))
            self.d["materials"]["audios"].append(m)
            self._media[key] = m["id"]
        return self._media[key]

    def audio(self, track, path, media_dur_us, src_us, start_us, dur_us, volume=1.0):
        mid = self._audio_material(path, media_dur_us)
        s = copy.deepcopy(self._seg)
        s.update(id=uid(), material_id=mid, source_timerange={"start": src_us, "duration": dur_us},
                 target_timerange={"start": start_us, "duration": dur_us}, volume=volume, last_nonzero_volume=volume,
                 clip=None, uniform_scale=None, hdr_settings=None, render_index=0, track_render_index=0,
                 enable_lut=False, enable_adjust=False, enable_video_mask=False,
                 extra_material_refs=[self._extra("speeds"), self._extra("placeholder_infos"), self._beat(),
                                      self._extra("sound_channel_mappings"), self._extra("vocal_separations")])
        track["segments"].append(s)
        self.d["duration"] = max(self.d["duration"], start_us + dur_us)
        return s

    # ---------- запис ----------
    def save(self, name, overwrite=False):
        if is_running():
            sys.exit("CapCut е отворен: затвори го преди запис на чернова.")
        folder = ROOT / name
        if folder.exists() and not overwrite:
            sys.exit(f"Вече има чернова {folder}")
        folder.mkdir(parents=True, exist_ok=True)
        tl = folder / "Timelines"
        if tl.exists():
            import shutil
            shutil.rmtree(tl)  # иначе CapCut чете старата версия оттам
        (folder / "draft_content.json").write_text(json.dumps(self.d, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

        now = int(time.time() * 1_000_000)
        meta = _load("sample_draft_meta_info.json")
        meta.update(draft_fold_path=posix(folder), draft_name=name, draft_id=uid(), draft_root_path=str(ROOT),
                    tm_duration=self.d["duration"], tm_draft_create=now, tm_draft_modified=now, draft_cover="draft_cover.jpg",
                    draft_timeline_materials_size_=0)
        for key in ("draft_materials",):
            if key in meta:
                pass
        (folder / "draft_meta_info.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")

        rp = ROOT / "root_meta_info.json"
        root = json.loads(rp.read_text(encoding="utf-8"))
        entry = _load("sample_root_entry.json")
        fp = posix(folder)
        entry.update(draft_fold_path=fp, draft_id=meta["draft_id"], draft_name=name, draft_root_path=str(ROOT),
                     draft_json_file=fp + "\\draft_content.json", draft_cover=fp + "\\draft_cover.jpg",
                     tm_draft_create=now, tm_draft_modified=now, tm_duration=self.d["duration"], draft_timeline_materials_size=0)
        root["all_draft_store"] = [e for e in root["all_draft_store"] if e.get("draft_fold_path") != fp]
        root["all_draft_store"].insert(0, entry)
        root["draft_ids"] = len(root["all_draft_store"])
        rp.write_text(json.dumps(root, ensure_ascii=False), encoding="utf-8")
        return folder


def bump(name):
    """Прави черновата най-новата в списъка на CapCut (CapCut е затворен)."""
    now = int(time.time() * 1_000_000)
    rp = ROOT / "root_meta_info.json"
    root = json.loads(rp.read_text(encoding="utf-8"))
    fp = posix(ROOT / name)
    hit = [e for e in root["all_draft_store"] if e.get("draft_fold_path") == fp]
    for e in hit:
        e["tm_draft_modified"] = now
    root["all_draft_store"] = hit + [e for e in root["all_draft_store"] if e.get("draft_fold_path") != fp]
    rp.write_text(json.dumps(root, ensure_ascii=False), encoding="utf-8")
    mp = ROOT / name / "draft_meta_info.json"
    m = json.loads(mp.read_text(encoding="utf-8"))
    m["tm_draft_modified"] = now
    mp.write_text(json.dumps(m, ensure_ascii=False), encoding="utf-8")


def install_samples(draft="1105"):
    """Еднократно: взима шаблона от чернова, записана от CapCut."""
    src = ROOT / draft
    ASSETS.mkdir(exist_ok=True)
    (ASSETS / "sample_draft_content.json").write_bytes((src / "draft_content.json").read_bytes())
    (ASSETS / "sample_draft_meta_info.json").write_bytes((src / "draft_meta_info.json").read_bytes())
    root = json.loads((ROOT / "root_meta_info.json").read_text(encoding="utf-8"))
    e = next(x for x in root["all_draft_store"] if x["draft_name"] == draft)
    (ASSETS / "sample_root_entry.json").write_text(json.dumps(e, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    if sys.argv[1:] == ["install-samples"]:
        install_samples()
        print("шаблоните са в", ASSETS)
