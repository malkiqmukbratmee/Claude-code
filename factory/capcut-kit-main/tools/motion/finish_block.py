"""finish_block.py <block dir> <project dir> - after render_par --mp4: per piece move <name>.mp4 to motion/,
write <name>.wav (motion_sfx.py, -33 dBFS) and upsert motion/segments.json (absolute cut-timeline times)."""
import json, shutil, subprocess, sys
from pathlib import Path

B, P = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
TOOLS = Path(__file__).resolve().parent.parent
meta = json.load(open(B / 'shots_r.json', encoding='utf-8'))['meta']
S = meta.get('start', 0.0)
pieces = meta.get('pieces') or [[0, meta['duration'], B.name]]
sfx = json.load(open(B / 'out' / 'sfx.json', encoding='utf-8'))
M = P / 'motion'; segp = M / 'segments.json'
segs = json.load(open(segp, encoding='utf-8')) if segp.exists() else []
for a, b, name in pieces:
    src = B / 'out' / f'{name}.mp4'
    if not src.exists() and len(pieces) == 1:   # older renders named the single piece out.mp4 / <block>.mp4
        src = next((c for c in (B / 'out' / 'out.mp4', B / 'out' / f'{B.name}.mp4') if c.exists()), src)
    if not src.exists(): sys.exit(f'missing {src} (fresh render not found; the old motion/{name}.mp4 is NOT reused)')
    dst = M / f'{name}.mp4'
    if dst.exists():   # the old render goes to the Recycle Bin, the fresh one replaces it
        w = str(dst).replace("'", "''")
        subprocess.run(['powershell', '-NoProfile', '-Command', "Add-Type -AssemblyName Microsoft.VisualBasic; [Microsoft.VisualBasic.FileIO.FileSystem]::"
                        f"DeleteFile('{w}','OnlyErrorDialogs','SendToRecycleBin')"], check=True)
    shutil.move(str(src), str(dst))
    ev = [[k, round(t - a, 4)] for k, t in sfx if a - 0.001 <= t < b - 0.05]
    (B / 'out' / f'{name}_sfx.json').write_text(json.dumps(ev), encoding='utf-8')
    subprocess.run([sys.executable, str(TOOLS / 'motion_sfx.py'), str(B / 'out' / f'{name}_sfx.json'), f'{b - a:.4f}', str(M / f'{name}.wav')],
                   check=True, stdout=subprocess.DEVNULL)
    s0, s1 = round(S + a, 4), round(S + b, 4)
    segs = [g for g in segs if g['end'] <= s0 + 1e-3 or g['start'] >= s1 - 1e-3]
    segs.append(dict(start=s0, end=s1, file=f'{name}.mp4', sfx=f'{name}.wav'))
    print(f'{name}: {s0:.2f}-{s1:.2f} ({len(ev)} sfx)')
segs.sort(key=lambda g: g['start'])
json.dump(segs, open(segp, 'w', encoding='utf-8'), indent=1)
print('segments.json:', len(segs), 'segments,', round(sum(g['end'] - g['start'] for g in segs), 1), 's')
