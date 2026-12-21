"""photo_anim.py - plan_build.json photo slots -> compact scene lines (fully automatic).

  photo_anim.py <project dir> <start> <end> [--cards anim|keep] [--seed N] [-o scenes.txt]

Every photo keeps its exact slot (it appears at slot start, so relevance to the words never changes);
consecutive slots of one sentence are grouped into animated scenes: framed photo over its own blurred
backdrop, two slots -> split, 3 slots (max) -> row layouts fully in view with a gentle eased camera, a question with
3+ slots -> magnifier over the candidates. Names spoken in the sentence (and present in the photo's search
query) become one small caption, anchored to the spoken word. Subscribe span -> 'hold' (render_long overlays
the button; build_motion skips those frames). Chapter cards -> 'card' (or 'hold' with --cards keep).
"""
import argparse, json, random, re, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from compact import Words, norm, Fail  # noqa: E402

YEAR = re.compile(r'\b(19[5-9]\d|20[0-4]\d)\b')


def rel(project, f):
    m = re.search(r'[\\/](photos|cards|img)[\\/](.*)$', f)
    return f'{m.group(1)}/{m.group(2)}'.replace('\\', '/') if m else f.replace('\\', '/')


def names_in(sentence, query):
    """capitalised word runs of the sentence that also occur in the photo's search query"""
    q = {norm(w)[:5] for w in query.split() if len(norm(w)) >= 3}
    words = re.findall(r'[\w-]+', sentence); out, cur = [], []
    for i, w in enumerate(words + ['x']):
        if w[:1].isupper() and len(w) > 2 and norm(w)[:5] in q and not (w.isupper() and len(w) <= 4):
            cur.append(w)
        else:
            if cur: out.append(' '.join(cur[:3]))
            cur = []
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('project'); ap.add_argument('start', type=float); ap.add_argument('end', type=float)
    ap.add_argument('--cards', default='anim'); ap.add_argument('--seed', type=int); ap.add_argument('-o', '--out')
    a = ap.parse_args()
    P = Path(a.project)
    plan = json.load(open(P / 'plan_build.json', encoding='utf-8'))
    words = Words(P / 'timeline_words.json')
    try: photos = {rel(P, x['file']): x for x in json.load(open(P / 'photos' / 'photos.json', encoding='utf-8'))}
    except FileNotFoundError: photos = {}
    rng = random.Random(a.seed if a.seed is not None else sum(map(ord, P.name)))
    slots = sorted([x for x in plan if x['kind'] in ('photo', 'card', 'subscribe') and x['end'] > a.start + 0.05 and x['start'] < a.end - 0.05],
                   key=lambda x: x['start'])
    # fill: back-to-back from start to end (gaps -> extend the previous slot)
    seq = []
    for x in slots:
        s, e = max(x['start'], a.start), min(x['end'], a.end)
        if seq and s > seq[-1]['e'] + 0.01:
            if seq[-1]['kind'] == 'photo': seq[-1]['e'] = s
            else: seq.append(dict(kind='hold', s=seq[-1]['e'], e=s))
        if seq and s < seq[-1]['e']: s = seq[-1]['e']
        if e - s < 0.05: continue
        seq.append(dict(kind=x['kind'], s=s, e=e, file=rel(P, x.get('file', '')), text=x.get('text', '')))
    if not seq: sys.exit('no slots in range')
    if seq[0]['s'] > a.start + 0.01: seq.insert(0, dict(kind='hold', s=a.start, e=seq[0]['s']))
    seq[-1]['e'] = max(seq[-1]['e'], a.end) if seq[-1]['kind'] == 'photo' else seq[-1]['e']

    lines, i, prev_kind, last_name, recent_sizes = [], 0, None, {}, []
    out_lines = [f'# photo_anim {P.name} {a.start}-{a.end}']
    while i < len(seq):
        x = seq[i]
        if x['kind'] in ('subscribe', 'hold') or (x['kind'] == 'card' and a.cards == 'keep'):
            out_lines.append(f'{x["s"]:.3f}-{x["e"]:.3f} hold'); i += 1; prev_kind = 'hold'; continue
        if x['kind'] == 'card':
            name, _, tag = x['text'].rstrip('.').partition(',')
            nxt = next((y for y in seq[i + 1:] if y['kind'] == 'photo'), None)
            tag = ' '.join(tag.split()[:4])
            ln = f'{x["s"]:.3f}-{x["e"]:.3f} card "{name.strip().upper()}"' + (f' {nxt["file"]}' if nxt else '') + (f' tag="{tag.upper()}"' if tag else '')
            out_lines.append(ln); i += 1; prev_kind = 'card'; continue
        # one sentence = run of photo slots with the same text
        j = i
        while j < len(seq) and seq[j]['kind'] == 'photo' and seq[j]['text'] == x['text']: j += 1
        run = seq[i:j]; k = 0
        while k < len(run):
            left = len(run) - k
            opts = [n for n in (1, 2, 3) if n <= left and not (left - n == 1 and n >= 3 and rng.random() < .5)]
            # variety: never the same group size twice in a row, prefer sizes not used recently
            opts.sort(key=lambda n: (n == (recent_sizes[-1] if recent_sizes else 0)) * 5 + recent_sizes[-4:].count(n) + rng.random() * 1.6
                      - (0.5 if n == 3 else 0) - (0.6 if n == 2 else 0))
            n = opts[0]; g = run[k:k + n]; k += n; recent_sizes.append(n)
            s, e = g[0]['s'], g[-1]['e']
            sent = g[0]['text']
            ws, we = words.sentence(sent, s, e) or (s, e)   # true sentence times (timeline_words.json), not plan_build's
            ws, we = min(ws, s), max(we, e)
            # caption: a name spoken inside this group, if the photo's query names that person
            # caption: a name spoken inside this group goes under the photo on screen at that moment,
            # only if that photo's search query names the same person
            caps = {}
            for nm in names_in(sent, ' '.join(photos.get(y['file'], {}).get('query', '') for y in g)):
                if caps or last_name.get(nm, -99) > s - 10: continue
                try: tw = words.find(nm.split()[-1], ws, we)
                except Fail: continue
                if not s <= tw < e: continue   # spoken while another group is on screen
                y = next((y for y in g if y['s'] <= tw + 0.3 < y['e']), None)
                if y and norm(nm.split()[-1])[:5] in norm(photos.get(y['file'], {}).get('query', '')):
                    caps[y['file']] = (nm.upper(), tw); last_name[nm] = s
            items = []
            for y in g:
                it = f'{y["file"]}@={y["s"]:.3f}'
                if y['file'] in caps:
                    nm, tw = caps[y['file']]; it += f' "{nm}"@={max(tw, y["s"] + 0.25):.3f}'
                items.append(it)
            if n == 1:
                kind = 'photo'
                ym = YEAR.search(sent)
                if ym and not caps:
                    try:
                        ty = words.find(ym.group(1), ws, we)
                        if s <= ty < e: items.append(f'"{ym.group(1)}"@={ty:.3f}')
                    except Fail: pass
            elif n == 2:
                kind = 'split'
            else:
                kind = 'lens' if sent.strip().endswith('?') and prev_kind != 'lens' and rng.random() < .6 else 'row'
            out_lines.append(f'{s:.3f}-{e:.3f} {kind} ' + ' '.join(items))
            prev_kind = kind
        i = j
    txt = '\n'.join(out_lines) + '\n'
    if a.out: Path(a.out).write_text(txt, encoding='utf-8')
    else: sys.stdout.write(txt)


if __name__ == '__main__':
    main()
