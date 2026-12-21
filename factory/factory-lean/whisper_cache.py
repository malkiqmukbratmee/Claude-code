"""Disk cache for whisper transcriptions: the same audio with the same settings is transcribed once.

The voice-cut chain, the QA scripts, the timeline check and the shorts often ask whisper again for
audio it has already heard. Wrap the factory's transcribe function once and every repeat is read
from disk in milliseconds, without loading the model:

    # at the end of ytf_common.py (or wherever transcribe() is defined)
    from whisper_cache import cached
    transcribe = cached(transcribe)

The key is the SHA-1 of the audio samples (float32 array, or the bytes of a file path) plus every
keyword argument, so a different model, language, prompt or word_timestamps setting is a new entry.
Cache folder: env YTF_WHISPER_CACHE, default ~/.cache/ytf_whisper. Delete it to start over.
"""
import functools
import hashlib
import json
import os

CACHE = os.path.expanduser(os.environ.get("YTF_WHISPER_CACHE", "~/.cache/ytf_whisper"))


def _audio_bytes(audio):
    if isinstance(audio, (str, os.PathLike)):
        with open(audio, "rb") as f:
            return f.read()
    try:
        import numpy as np
        return np.ascontiguousarray(audio, dtype=np.float32).tobytes()
    except ImportError:
        return bytes(audio)


def key_for(audio, args, kwargs):
    h = hashlib.sha1(_audio_bytes(audio))
    h.update(json.dumps([list(map(repr, args)), kwargs], sort_keys=True, default=repr).encode())
    h.update(os.environ.get("YTF_WHISPER", "").encode())  # backend: mlx / faster / dml
    return h.hexdigest()


def cached(fn):
    @functools.wraps(fn)
    def wrapper(audio, *args, **kwargs):
        if os.environ.get("YTF_WHISPER_NOCACHE"):
            return fn(audio, *args, **kwargs)
        k = key_for(audio, args, kwargs)
        path = os.path.join(CACHE, k[:2], k + ".json")
        try:
            with open(path, encoding="utf-8") as f:
                return json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            pass
        out = fn(audio, *args, **kwargs)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False, default=float)
        os.replace(tmp, path)
        return out
    return wrapper
