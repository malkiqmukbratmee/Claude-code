"""Общите неща за pipeline-а, за да върви на всеки компютър, а не само на Мака на Георги.

Пътища (всяко може да се смени с променлива на средата):
  ZAEDIT_DIR   папката "za edit"; иначе първата съществуваща от ~/Downloads/za edit и ~/Desktop/za edit
  CAPCUT_KIT   capcut-kit-main; иначе <ZAEDIT_DIR>/capcut-kit-main
  YTF_FONT_DIRS  още папки за шрифтове, разделени с ":"

Whisper: transcribe() приема същите аргументи като mlx_whisper.transcribe и връща същата форма
({"text", "segments": [{"words": [{"word", "start", "end"}]}]}).
  Mac с Apple Silicon: mlx_whisper, моделът mlx-community/whisper-large-v3-turbo (както досега).
  Всичко друго: faster-whisper, моделът large-v3-turbo (YTF_WHISPER_MODEL го сменя).
  YTF_WHISPER=mlx|faster налага единия.
"""
import os
import platform
import sys
from pathlib import Path

HOME = Path.home()
IS_MAC = sys.platform == "darwin"
IS_APPLE_SILICON = IS_MAC and platform.machine() == "arm64"


def _first_existing(paths, default):
    for p in paths:
        if p.exists():
            return p
    return default


def zaedit_dir() -> Path:
    env = os.environ.get("ZAEDIT_DIR")
    if env:
        return Path(env).expanduser()
    cands = [HOME / "Downloads" / "za edit", HOME / "Desktop" / "za edit"]
    # предпочитай папката, в която наистина е китът
    return _first_existing([c for c in cands if (c / "capcut-kit-main").exists()] + cands, cands[0])


ZAEDIT = zaedit_dir()
KIT_DIR = Path(os.environ.get("CAPCUT_KIT", ZAEDIT / "capcut-kit-main")).expanduser()
BRIDGE = KIT_DIR / "capcut-bridge.py"


def load_bridge(name="bridge"):
    """Зарежда capcut-bridge.py от кита; ясна грешка, ако китът липсва."""
    import importlib.util
    if not BRIDGE.exists():
        sys.exit(f"Няма {BRIDGE}. Сложи capcut-kit-main в {ZAEDIT} или задай CAPCUT_KIT.")
    spec = importlib.util.spec_from_file_location(name, BRIDGE)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _font_dirs():
    dirs = [Path(p).expanduser() for p in os.environ.get("YTF_FONT_DIRS", "").split(":") if p]
    dirs += [KIT_DIR / "fonts", ZAEDIT / "fonts", HOME / "Library" / "Fonts", Path("/Library/Fonts"),
             Path("/System/Library/Fonts/Supplemental"), Path("/System/Library/Fonts"),
             HOME / ".local" / "share" / "fonts", HOME / ".fonts", Path("/usr/share/fonts"),
             Path("/usr/local/share/fonts"), Path("C:/Windows/Fonts")]
    # кешът на ефектите на CapCut (App Store и сайта)
    dirs += [HOME / "Library/Containers/com.lemon.lvoverseas/Data/Movies/CapCut/User Data/Cache/effect",
             HOME / "Movies/CapCut/User Data/Cache/effect"]
    return [d for d in dirs if d.exists()]


def find_font(*names: str) -> str:
    """Пълният път до първия намерен шрифт от names (например "Montserrat-Black.ttf")."""
    for d in _font_dirs():
        for n in names:
            if (d / n).exists():
                return str(d / n)
    for d in _font_dirs():
        for n in names:
            hit = next(d.rglob(n), None)
            if hit:
                return str(hit)
    sys.exit(f"Не намирам шрифт {' / '.join(names)}. Сложи го в {KIT_DIR / 'fonts'} или задай YTF_FONT_DIRS.")


def white_png(w=1080, h=1920) -> Path:
    """Бял фон w x h за шортовете; прави го веднъж в za edit, ако го няма."""
    p = Path(os.environ.get("YTF_WHITE_PNG", ZAEDIT / f"white_{w}x{h}.png")).expanduser()
    if not p.exists():
        from PIL import Image
        p.parent.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (w, h), "white").save(p)
    return p


# ---------- whisper ----------
MLX_MODEL = "mlx-community/whisper-large-v3-turbo"
_BACKEND = os.environ.get("YTF_WHISPER") or ("mlx" if IS_APPLE_SILICON else "faster")
_faster_model = None
_openai_model = None


def whisper_backend() -> str:
    return _BACKEND


def _cuda_dlls():
    """24.11: cublas/cudnn от pip пакетите nvidia-* (py.sh ги добавя) → ctranslate2 върви на видеокартата."""
    import importlib.util
    for pkg in ("nvidia.cublas", "nvidia.cudnn"):
        try:
            spec = importlib.util.find_spec(pkg)
        except Exception:
            spec = None
        for loc in (spec.submodule_search_locations if spec else None) or []:
            b = os.path.join(loc, "bin")
            if os.path.isdir(b):
                os.add_dll_directory(b)
                os.environ["PATH"] = b + os.pathsep + os.environ.get("PATH", "")


def _faster():
    global _faster_model
    if _faster_model is None:
        if sys.platform == "win32":
            _cuda_dlls()
        from faster_whisper import WhisperModel
        name = os.environ.get("YTF_WHISPER_MODEL", "large-v3-turbo")
        try:
            import ctranslate2
            cuda = ctranslate2.get_cuda_device_count() > 0
        except Exception:
            cuda = False
        if os.environ.get("YTF_WHISPER_DEVICE") == "cpu":
            cuda = False
        threads = int(os.environ.get("YTF_WHISPER_THREADS", "12"))
        if cuda:  # RTX 3050 Ti 4 GB: int8_float16 ≈ 1 GB, 120 s аудио за ~8 s (CPU: ~52 s)
            try:
                _faster_model = WhisperModel(name, device="cuda", compute_type="int8_float16", cpu_threads=threads)
                _faster_model.transcribe(__import__("numpy").zeros(16000, "float32"), language="bg")
                print("whisper: cuda int8_float16", file=sys.stderr)
                return _faster_model
            except Exception as e:  # няма DLL / памет → процесора
                print("whisper: cuda не тръгна, процесор:", e, file=sys.stderr)
        _faster_model = WhisperModel(name, device="cpu", compute_type="int8", cpu_threads=threads)
    return _faster_model


_hf_pipe = None


def _hf_transcribe(audio, language="bg", initial_prompt=None):
    """Whisper large-v3-turbo през transformers (torch на процесора), думи с времена; изходът като faster-whisper."""
    global _hf_pipe
    if _hf_pipe is None:
        import torch
        from transformers import pipeline
        torch.set_num_threads(int(os.environ.get("YTF_WHISPER_THREADS", "12")))
        _hf_pipe = pipeline("automatic-speech-recognition",
                            model=os.environ.get("YTF_WHISPER_MODEL_HF", "openai/whisper-large-v3-turbo"),
                            device="cpu", torch_dtype=torch.float32)
        print("whisper: transformers cpu", file=sys.stderr)
    r = _hf_pipe({"raw": audio, "sampling_rate": 16000}, return_timestamps="word", chunk_length_s=30,
                 generate_kwargs={"language": language, "task": "transcribe"})
    words = []
    for c in r.get("chunks", []):
        s, e = c["timestamp"]
        s = float(s or 0.0)
        e = float(e if e is not None else s + 0.3)
        words.append({"word": c["text"] if c["text"].startswith(" ") else " " + c["text"], "start": s, "end": max(e, s),
                      "probability": 1.0})
    out, cur = [], []
    for i, w in enumerate(words):  # сегменти по края на изречение или пауза над 0.8 s
        cur.append(w)
        nxt = words[i + 1] if i + 1 < len(words) else None
        if nxt is None or w["word"].rstrip().endswith((".", "!", "?")) or nxt["start"] - w["end"] > 0.8:
            out.append({"id": len(out), "start": cur[0]["start"], "end": cur[-1]["end"],
                        "text": "".join(x["word"] for x in cur), "words": cur})
            cur = []
    return {"text": "".join(s["text"] for s in out), "segments": out, "language": language}


def transcribe(audio, path_or_hf_repo=None, language="bg", condition_on_previous_text=False,
               temperature=0.0, word_timestamps=True, initial_prompt=None, verbose=None, **kw):
    """Същият вход и изход като mlx_whisper.transcribe (audio: float32 масив, 16 kHz, моно)."""
    import numpy as np
    audio = np.asarray(audio, dtype=np.float32)
    if _BACKEND == "mlx":
        import mlx_whisper
        return mlx_whisper.transcribe(audio, path_or_hf_repo=path_or_hf_repo or MLX_MODEL, language=language,
                                      condition_on_previous_text=condition_on_previous_text,
                                      temperature=temperature, word_timestamps=word_timestamps,
                                      initial_prompt=initial_prompt, verbose=verbose, **kw)
    if _BACKEND == "dml":  # 25.11: torch-directml на видеокартата (ytf_dml.py, Python 3.12), ~1.6× реално време
        from ytf_dml import transcribe as _dml
        return _dml(audio, language=language)
    if _BACKEND == "hf":  # 25.11: Smart App Control блокира и ctranslate2, и numba; transformers + torch (CPU) минават
        return _hf_transcribe(audio, language, initial_prompt)
    if _BACKEND == "openai":  # 16.11: Smart App Control блокира ctranslate2 (faster-whisper); torch минава
        global _openai_model
        if _openai_model is None:
            import whisper, torch
            dev = "cuda" if torch.cuda.is_available() else "cpu"
            _openai_model = whisper.load_model(os.environ.get("YTF_WHISPER_MODEL_OPENAI", "turbo"), device=dev)
        r = _openai_model.transcribe(audio, language=language, temperature=temperature,
                                     condition_on_previous_text=condition_on_previous_text,
                                     word_timestamps=word_timestamps, initial_prompt=initial_prompt,
                                     verbose=None, fp16=False)
        out = [{"id": s["id"], "start": float(s["start"]), "end": float(s["end"]), "text": s["text"],
                "words": [{"word": w["word"], "start": float(w["start"]), "end": float(w["end"]),
                           "probability": float(w.get("probability", 1.0))} for w in s.get("words", [])]}
               for s in r["segments"]]
        return {"text": "".join(s["text"] for s in out), "segments": out, "language": language}
    segs, _info = _faster().transcribe(audio, language=language, beam_size=5,
                                       condition_on_previous_text=condition_on_previous_text,
                                       temperature=temperature, word_timestamps=word_timestamps,
                                       initial_prompt=initial_prompt, vad_filter=False)
    out = []
    for s in segs:
        words = [{"word": w.word, "start": float(w.start), "end": float(w.end), "probability": float(w.probability)}
                 for w in (s.words or [])]
        out.append({"id": s.id, "start": float(s.start), "end": float(s.end), "text": s.text, "words": words})
    return {"text": "".join(s["text"] for s in out), "segments": out, "language": language}


# factory-lean: диск кеш за whisper (същият звук + същите настройки = един път транскрибиране)
try:
    import sys as _sys
    _fl = str(ZAEDIT / "factory-lean")
    if _fl not in _sys.path:
        _sys.path.append(_fl)
    from whisper_cache import cached as _wcached
    transcribe = _wcached(transcribe)
except Exception as _e:  # без кеша работи както преди
    print("whisper_cache off:", _e)


if __name__ == "__main__":  # бърза проверка: uv run python ytf_common.py
    print("za edit:", ZAEDIT, "(има)" if ZAEDIT.exists() else "(НЯМА)")
    print("кит:    ", KIT_DIR, "(има)" if BRIDGE.exists() else "(НЯМА capcut-bridge.py)")
    print("whisper:", _BACKEND, "| Apple Silicon:", IS_APPLE_SILICON)
