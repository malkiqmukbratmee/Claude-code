"""Cut the b-roll excerpts into frame sequences and write shots_r.json.
usage: python ymi.py py extract.py shots.json <frame_width>   (854 for 480p tests, 1920 for final)
Every shot with "src" (a clip, or a scene with a blurred video backdrop) is cut from second "ss".
"crop": [x, y, w, h] (normalised) zooms into part of the source frame - the preferred way to remove
TV bugs / channel logos / tickers. "blurs" (names from the top-level "blurs" dict) only as a fallback."""
import json, subprocess, sys, os, shutil
spec = json.load(open(sys.argv[1], encoding='utf-8')); W = int(sys.argv[2]); H = round(W * 9 / 16 / 2) * 2
FPS = 30
out = []
for sh in spec['shots']:
    sh = dict(sh)
    if sh.get('src'):
        dur = sh['t1'] - sh['t0'] + 0.1
        assert dur <= 5.1, f"{sh['id']}: excerpt longer than 5 s - split it or use a different shot"
        d = os.path.join('frames', sh['id']); shutil.rmtree(d, ignore_errors=True); os.makedirs(d)
        vf = []
        if sh.get('crop'):
            x, y, w, h = sh['crop']; vf.append(f"crop=iw*{w}:ih*{h}:iw*{x}:ih*{y}")
        vf.append(f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps={FPS}")
        chain = ",".join(vf)
        if sh.get('blurs') and not sh.get('crop'):
            g = f"[0:v]{chain}[v0]"; cur = "v0"
            for i, name in enumerate(sh['blurs']):
                bx, by, bw, bh = spec['blurs'][name]
                X, Y, BW, BH = int(bx * W), int(by * H), int(bw * W), int(bh * H)
                g += f";[{cur}]split[a{i}][b{i}];[b{i}]crop={BW}:{BH}:{X}:{Y},scale=iw/16:ih/16,scale=iw*16:ih*16:flags=neighbor,gblur=sigma=10,hue=s=0.15,eq=brightness=-0.05[bb{i}];[a{i}][bb{i}]overlay={X}:{Y}[v{i+1}]"
                cur = f"v{i+1}"
            args = ['-filter_complex', g, '-map', f'[{cur}]']
        elif sh.get('blurs'):
            # crop shots: blur the logo region of the SOURCE frame first, then crop
            g = "[0:v]null[v0]"; cur = "v0"
            for i, name in enumerate(sh['blurs']):
                bx, by, bw, bh = spec['blurs'][name]
                g += f";[{cur}]split[a{i}][b{i}];[b{i}]crop=iw*{bw}:ih*{bh}:iw*{bx}:ih*{by},scale=iw/16:ih/16,scale=iw*16:ih*16:flags=neighbor,gblur=sigma=10,hue=s=0.15,eq=brightness=-0.05[bb{i}];[a{i}][bb{i}]overlay=W*{bx}:H*{by}[v{i+1}]"
                cur = f"v{i+1}"
            g += f";[{cur}]{chain}[vo]"; args = ['-filter_complex', g, '-map', '[vo]']
        else:
            args = ['-vf', chain]
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-ss', str(sh['ss']), '-t', f'{dur:.3f}', '-i', sh['src']] + args +
                       ['-q:v', '3', os.path.join(d, '%04d.jpg')], check=True)
        sh['nframes'] = len(os.listdir(d)); sh['srcfile'] = sh.pop('src')
        print(sh['id'], sh['nframes'], 'frames from', sh['srcfile'], sh['ss'])
    out.append(sh)
spec['shots'] = out
json.dump(spec, open('shots_r.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print('ok')
