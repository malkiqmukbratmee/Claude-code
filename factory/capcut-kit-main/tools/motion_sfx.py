"""Само звуковите ефекти на анимационен блок (без войс): motion_sfx.py <sfx.json> <продължителност s> <out.wav>
Същите звуци като youtube-motion-intro/audio.py; най-силният връх -33 dBFS (Георги 03.12: ефектите да са по-тихи, дразнят)."""
import json
import subprocess
import sys

import numpy as np

SR = 48000
rng = np.random.default_rng(1)


def env(n, att, dec):
    t = np.arange(n) / SR
    return np.minimum(1, t / att) * np.exp(-t / dec)


def lp(x, k):
    y = np.empty_like(x); acc = 0.0
    for i, s in enumerate(x):
        acc += k * (s - acc); y[i] = acc
    return y


def sfx(kind):
    if kind == 'pop':
        n = int(.09 * SR); t = np.arange(n) / SR; ph = 2 * np.pi * np.cumsum(520 * np.exp(-t * 18) + 260) / SR
        return 0.22 * np.sin(ph) * env(n, .002, .025)
    if kind == 'tick':
        n = int(.03 * SR); return 0.10 * rng.standard_normal(n) * env(n, .0005, .004)
    if kind in ('whoosh', 'flip', 'swish'):
        d = {'whoosh': .45, 'flip': .25, 'swish': .35}[kind]; n = int(d * SR)
        x = lp(rng.standard_normal(n), 0.08) * np.sin(np.pi * np.linspace(0, 1, n)) ** 2
        return {'whoosh': .35, 'flip': .22, 'swish': .12}[kind] * x / (np.abs(x).max() + 1e-9)
    if kind == 'stamp':
        n = int(.22 * SR); t = np.arange(n) / SR
        thump = np.sin(2 * np.pi * (70 + 60 * np.exp(-t * 30)) * t) * env(n, .001, .06)
        crack = lp(rng.standard_normal(n), .35) * env(n, .0005, .015)
        return 0.55 * thump + 0.35 * crack / np.abs(crack).max()
    return np.zeros(1)


def main():
    events, dur, out = json.load(open(sys.argv[1], encoding='utf-8')), float(sys.argv[2]), sys.argv[3]
    N = int(dur * SR); st = np.zeros(N, np.float32)
    for kind, t in events:
        x = sfx(kind).astype(np.float32); i = int(t * SR)
        if 0 <= i < N:
            st[i:i + len(x)] += x[:N - i]
    if np.abs(st).max() > 0:
        st *= 10 ** (-33 / 20) / np.abs(st).max()
    pcm = (np.clip(st, -1, 1) * 32767).astype('<i2').tobytes()
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 's16le', '-ar', str(SR), '-ac', '1', '-i', '-', out], input=pcm, check=True)
    print(out, len(events), 'sfx')


if __name__ == '__main__':
    main()
