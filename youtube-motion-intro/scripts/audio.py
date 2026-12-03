"""Voice edit (takes + retake cuts + pause tightening) and quiet SFX mix.
usage (inside the project folder):
  python ymi.py py audio.py voice.json                     -> tmap.json + voice_only.wav (transcribe this for timings)
  python ymi.py py audio.py voice.json out480/sfx.json mix.wav   -> final mix
voice.json:
  {"voice": "voice.wav",
   "takes": [[10.95, 20.65], [24.05, 29.80], [35.38, 95.33]],   # [start, end] seconds on the RAW recording, in order
   "manual_cuts": [[54.0, 60.52]],                              # optional: retakes to drop, on the joined-takes timeline
   "gap": 0.20}                                                 # pause kept between phrases (channel standard 0.20 s)
"""
import sys, json, subprocess, numpy as np
cfg = json.load(open(sys.argv[1], encoding='utf-8'))
voice = cfg['voice']; SR = 48000
SFX_PEAK_DB = cfg.get('sfx_peak_db', -24.5)   # loudest sfx peak, dBFS (channel rule: never above -23)
KEEP_GAP = cfg.get('gap', 0.20); MAX_GAP = KEEP_GAP + 0.05
SIL_DB = cfg.get('silence_db', -38.0); HOLD_END = 0.7

def load(ss, dur):
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-ss', str(ss), '-t', str(dur), '-i', voice,
                          '-f', 'f32le', '-ac', '1', '-ar', str(SR), '-'], capture_output=True).stdout
    return np.frombuffer(raw, np.float32).copy()
def fade(x, a=0.015, b=0.05):
    na, nb = int(a*SR), int(b*SR)
    x[:na] *= np.linspace(0, 1, na); x[-nb:] *= np.linspace(1, 0, nb); return x

parts = [fade(load(s, e - s)) for s, e in cfg['takes']]
gap = np.zeros(int(0.3*SR), np.float32)
old = np.concatenate([x for p in parts for x in (p, gap)])

hop = int(0.01*SR); nfr = len(old)//hop
rms = np.sqrt((old[:nfr*hop].reshape(nfr, hop)**2).mean(1))
sil = 20*np.log10(rms+1e-9) < SIL_DB
runs = []; i = 0
while i < nfr:
    if sil[i]:
        j = i
        while j < nfr and sil[j]: j += 1
        runs.append((i*0.01, j*0.01)); i = j
    else: i += 1
half = KEEP_GAP/2; cuts = []
for s, e in runs:
    if e - s > MAX_GAP and e < nfr*0.01 - 0.011:
        a = 0.0 if s == 0 else s + half; b = e - half
        if b > a: cuts.append((a, b))
MANUAL = [tuple(c) for c in cfg.get('manual_cuts', [])]
cuts = sorted([c for c in cuts if not any(c[0] < m1 and c[1] > m0 for m0, m1 in MANUAL)] + MANUAL)
knots = [(0.0, 0.0)]; pieces = []; pos = 0.0; newt = 0.0
for a, b in cuts:
    pieces.append(old[int(pos*SR):int(a*SR)]); newt += a - pos; knots += [(a, newt), (b, newt)]; pos = b
pieces.append(old[int(pos*SR):]); newt += len(old)/SR - pos; knots.append((len(old)/SR, newt))
xf = int(0.008*SR); v = pieces[0]
for p in pieces[1:]:
    if len(v) > xf and len(p) > xf:
        r = np.linspace(0, 1, xf, dtype=np.float32); v = np.concatenate([v[:-xf], v[-xf:]*(1-r) + p[:xf]*r, p[xf:]])
    else: v = np.concatenate([v, p])
fr = np.sqrt(np.convolve(v**2, np.ones(hop)/hop, 'same'))
last = np.nonzero(20*np.log10(fr+1e-9) > SIL_DB)[0][-1]/SR
total = round(last + HOLD_END, 2)
json.dump({'knots': knots, 'duration': total, 'cuts': cuts}, open('tmap.json', 'w', encoding='utf-8'))
print('pauses cut: %d, removed %.2fs, new duration %.2fs  (put this duration in shots.json meta.duration)' % (len(cuts), sum(b-a for a, b in cuts), total))
N = int(total*SR); vo = np.zeros(N, np.float32); vo[:min(N, len(v))] = v[:N]

def ff(x, af):
    pcm = (np.clip(x, -1, 1)*32767).astype('<i2').tobytes()
    o = subprocess.run(['ffmpeg', '-v', 'error', '-f', 's16le', '-ar', str(SR), '-ac', '1', '-i', '-', '-af', af,
                        '-ar', str(SR), '-f', 'f32le', '-'], input=pcm, capture_output=True, check=True).stdout
    y = np.frombuffer(o, np.float32).copy(); z = np.zeros_like(x); z[:min(len(y), len(z))] = y[:len(z)]; return z
def write(x, out):
    pcm = (np.clip(x, -1, 1)*32767).astype('<i2').tobytes()
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 's16le', '-ar', str(SR), '-ac', '1', '-i', '-', out], input=pcm, check=True)
voice_st = ff(vo, 'loudnorm=I=-15:TP=-1.5:LRA=11')
if len(sys.argv) < 4:
    write(voice_st, 'voice_only.wav'); print('wrote voice_only.wav'); sys.exit()

rng = np.random.default_rng(1)
def env(n, att, dec):
    t = np.arange(n)/SR; return np.minimum(1, t/att) * np.exp(-t/dec)
def lp(x, k):
    y = np.empty_like(x); acc = 0.0
    for i, s in enumerate(x): acc += k*(s-acc); y[i] = acc
    return y
def sfx(kind):
    if kind == 'pop':
        n = int(.09*SR); t = np.arange(n)/SR; ph = 2*np.pi*np.cumsum(520*np.exp(-t*18)+260)/SR
        return 0.22*np.sin(ph)*env(n, .002, .025)
    if kind == 'tick':
        n = int(.03*SR); return 0.10*rng.standard_normal(n)*env(n, .0005, .004)
    if kind in ('whoosh', 'flip', 'swish'):
        d = {'whoosh': .45, 'flip': .25, 'swish': .35}[kind]; n = int(d*SR)
        x = lp(rng.standard_normal(n), 0.08) * np.sin(np.pi*np.linspace(0, 1, n))**2
        return {'whoosh': .35, 'flip': .22, 'swish': .12}[kind] * x / (np.abs(x).max()+1e-9)
    if kind == 'stamp':
        n = int(.22*SR); t = np.arange(n)/SR
        thump = np.sin(2*np.pi*(70+60*np.exp(-t*30))*t) * env(n, .001, .06)
        crack = lp(rng.standard_normal(n), .35) * env(n, .0005, .015)
        return 0.55*thump + 0.35*crack/np.abs(crack).max()
    return np.zeros(1)
sfx_st = np.zeros(N, np.float32)
for kind, t in json.load(open(sys.argv[2], encoding='utf-8')):
    x = sfx(kind).astype(np.float32); i = int(t*SR)
    if i < N: sfx_st[i:i+len(x)] += x[:N-i]
if np.abs(sfx_st).max() > 0: sfx_st *= 10**(SFX_PEAK_DB/20)/np.abs(sfx_st).max()
write(voice_st + sfx_st, sys.argv[3])
print('voice peak %.1f dBFS, sfx peak %.1f dBFS' % (20*np.log10(np.abs(voice_st).max()), 20*np.log10(np.abs(sfx_st).max()+1e-9)))
