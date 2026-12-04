# shots.json reference (Fern-style engine)

Canvas is always 1920x1080 (design units); the renderer scales to 480p or 1080p.
Times are seconds on the FINAL (tightened) voice timeline - take them from transcribing `voice_only.wav`.
Write a `gen.py` that builds this file (see `example_ergenat_gen.py`) instead of typing JSON by hand.

```json
{ "meta": {"duration": 114.05, "maps": {"tur": {"d": "M…Z", "pin": [815, 706]}}},
  "blurs": {},
  "shots": [ ... ] }
```
`meta.duration` = what `audio.py` printed. `meta.maps` only if a `map` element is used (from `map.py`).

## Shots (one at a time, t0..t1 back to back, no gaps)
| type | what | keys |
|---|---|---|
| `clip` | full-frame real video | `src` (clips/…mp4), `ss` start second, `crop:[x,y,w,h]` normalised part of the source to keep (removes logos/tickers), `kb:[1.0,1.06]` very slow push, optional `filter` (CSS), `els` = small tag(s) drawn on top |
| `scene` | motion graphics | `theme: light|blue|dark`, `els`, `cam`, and optionally a blurred backdrop: `src`+`ss`(+`crop`) = video, or `bgimg` = photo |

`extract.py` refuses any `src` shot longer than 5 s.

### Camera (`scene` only)
`cam: [[t, x, y, zoom], …]` - world point (x,y) shown at the screen centre, eased between keys.
Default (no cam) = still. Typical: `[[t0,960,540,1.0],[t1,960,540,1.05]]` (gentle push), or a pan along a long
timeline (`x` from 700 to 3200 with zoom 1.15-1.2), or a pull-back to zoom 0.46 to show the whole board. No back-and-forth.

## Elements (`t` = appear time; optional `out` = fade-out time; `hud:true` = fixed to the screen, not the world)
| k | what | keys |
|---|---|---|
| `label` | small monospace label, types out with a block cursor | `x,y,text,size` (30-40), `style: box` (framed, default) `tag` (solid) `plain` (gray spaced, for years/axis), `anchor: l|r` (default centre), `cps` typing speed, `acc:t` turns accent-blue at t, `red:t` turns red at t |
| `title` | the one big text (max 1 per minute) | `x,y,text,size` (~80), `cps` |
| `photo` | real photo in an accent frame, pixel reveal | `x,y,w,h,src`, `rv` reveal seconds (0.55; 0.01 = instant), `gray:t` fades to gray, `red:t` red tint + drawn X |
| `node` | square diagram node | `x,y,s` size, `acc:t`, `red:t` |
| `line` / `arrow` | drawn connector | `pts:[[x,y],…]`, `dur`, `wd` width, `color`, `dash:'10 8'`, `acc:t`, `red:t` |
| `people` | grid of person silhouettes | `x,y,n,cols,s,gap,gapy,stagger,color`, `hi:[{j,t,c:'acc'|'red'}]` (j index or 'all'), `hide:{j,t}` |
| `map` | country shape | `map` (key in meta.maps), `land`, `stroke` |
| `pin` | location pin with pulse ring | `x,y` |
| `article` | screenshot that slides up, highlight sweeps | `x` (centre), `y` (top), `w`, `src`, `hl:[[x,y,w,h,t],…]` in display pixels of the article |
| `quote` | real quote typing word by word | `x,y,w,text,size`, `hl:[{j,t,c}]` highlight word j |
| `lens` | magnifier moving along a path | `r`, `path:[[t,x,y],…]`, `out` |
| `rect` | frame / box | `x,y,w,h`, `dashed`, `color`, `fill` |

Clip tags: `L(t, 110, 950, 'ФЕТХИЕ, ТУРЦИЯ', style='tag', size=30, anchor='l')` - bottom-left, place / date / name only.

## Layout guide (1920x1080)
- Keep important things inside x 120-1800, y 80-1000. A label sits ~40 px under its photo.
- Sizes after the polish step (×1.15): labels 30-40, titles ~80, photos ≥275x345.
- Two photos side by side: x 620 / 1300 (split then / now) or 700 / 1220.
- On `light` scenes use dark ink (default); the accent is #6271ff, red #ff4d4f.
- No separator dots in text; ≤4 words per label; UPPERCASE for labels.

## Rhythm checklist
- MG scene → clip → photo over a blurred backdrop → clip → light diagram → clip → blue chapter card → …
- About 40% clips, 1.5-4 s each. A new visual every 1-4 s; inside long MG scenes, a new element or camera move
  every ~1-2 s.
- Backgrounds vary; never two `dark` scenes in a row; `blue` only for chapter cards.
