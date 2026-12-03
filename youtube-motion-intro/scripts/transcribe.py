"""Word-level transcription (Bulgarian or any language Whisper knows).
usage: python ymi.py py transcribe.py <audio> [start_sec] [dur_sec] [model]
prints each segment and every word with its start time (seconds on the file's own timeline).
model: 'medium' (default, accurate) or 'small' (faster). First run downloads the model once."""
import sys, subprocess, numpy as np
from faster_whisper import WhisperModel
try: sys.stdout.reconfigure(encoding='utf-8')
except Exception: pass
src = sys.argv[1]; ss = sys.argv[2] if len(sys.argv) > 2 else '0'; dur = sys.argv[3] if len(sys.argv) > 3 else None
model = sys.argv[4] if len(sys.argv) > 4 else 'medium'
cmd = ['ffmpeg', '-v', 'error', '-ss', ss] + (['-t', dur] if dur else []) + ['-i', src, '-f', 's16le', '-ac', '1', '-ar', '16000', '-']
aud = np.frombuffer(subprocess.run(cmd, capture_output=True).stdout, np.int16).astype(np.float32) / 32768
m = WhisperModel(model, device='cpu', compute_type='int8')
segs, info = m.transcribe(aud, word_timestamps=True)
off = float(ss)
for s in segs:
    print(f"[{s.start+off:.2f}-{s.end+off:.2f}] {s.text.strip()}")
    print('   ' + ' '.join(f"{w.word.strip()}@{w.start+off:.2f}" for w in s.words))
