# shots.json reference

Canvas is always 1920x1080 (design units); the renderer scales to 480p or 1080p.
Times are seconds on the FINAL (tightened) voice timeline — take them from transcribing `voice_only.wav`.

```json
{ "meta": {"duration": 63.74, "map": {"d": "...", "pin": [815, 706]}},
  "blurs": {"TVBUG": [0.76,0.04,0.20,0.16], "SCORE": [0.0,0.0,0.33,0.14]},
  "shots": [ ... ], "overlays": [ ... ] }
```
`meta.duration` = the duration printed by `audio.py`. `meta.map` only if a `map` element is used (from `map.py`).
`blurs` = named logo/watermark boxes, normalised [x, y, w, h] of the 16:9 frame. Measure them on a contact sheet,
make them generous, and check a test frame afterwards — the logo must be unreadable.

## Shots (one on screen at a time; t0..t1 back to back, no gaps)
Common keys: `id, t0, t1, type`, `kb:[s0,s1]` slow zoom, `kx/ky:[from,to]` pan px, `punch:false` disables the
entry zoom-punch, `flash:true` white flash in, `glitch:true` glitch in, `leak:true` light leak,
`grade: dark|bw|warm|cold|none`.

| type | what | keys |
|---|---|---|
| `full` | full-frame clip or photo | `src`+`ss` (clip file + start second) OR `img`; `rgb:4..10` chromatic split; `rec:true` camcorder REC frame; `blur:8` (background use); `film:true` film-strip bars (movie clips); `blurs:["NAME"]`; `crop:[x,y,w,h]` to zoom into part of the frame |
| `torn` | torn-paper strip in the middle, blurred copy at the sides | `img` or `src` |
| `tv` | inside a retro TV | `img` or `src` |
| `polaroid` | photo pinned on a brick wall | `img`, `plate:"NAME"` label under it, `rot` |
| `laptop` | article screenshot on a laptop | `img` (cropped screenshot), `ky` to scroll |
| `silhouette` | dark mysterious version of a photo (before a reveal) | `img` |
| `black` | black / faint photo background for big words | optional `img`, `op` |
| `timeline` | line with year marks | `marks:[{x,label,t,up,color}]` |
| `mg` | motion-graphics scene on a dark dotted background | `els:[...]` (below) |

`extract.py` refuses a `src` shot longer than 5 s on screen (channel rule).

## `mg` elements (`t` = appear time, optional `t1` = disappear time)
| kind | keys |
|---|---|
| `avatar` | circular photo: `x,y,r,src`; logos: `fit:"contain"`+`pad`; `filter`; `label`, `lsize` |
| `icon` | `name: ball|bag|briefcase|trophy|bill|pin|question|xmark`, `x,y,size`, `label`, `anim:"drop"` |
| `photo` | small framed photo: `x,y,w,h,src,rot` |
| `bills` | flying banknotes: `mode:"rain"` (falling) or `"flow"` with `from:[x,y]`, `to:[x,y]`; `count, stagger, fly, w, seed` |
| `arrow` | drawn arrow: `d` (svg path), `dur`, `color` |
| `chartdown` | falling line chart: `x,y,w,h,d` (path going down = decline; reverse the points for growth, `color:"#3ddc84"`) |
| `map` | country outline zooming to a pin (needs `meta.map`): `zoom:[1,1.75]`, `zdur`, `pinAt`, `label` |
| `donut` | percentage ring: `x,y,r,value,label,color` |
| `table` | ranking rows: `x,y,w,title,rows:[["1","NAME",false],["2","NAME",true]]` (true = highlighted) |
| `bubble` | quote bubble: `x,y,w,text,src,size,tail:"right"` — only REAL quotes from a source |
| `calendar` | month page with a circled day: `x,y,title,day,blanks` (empty cells before day 1, Monday-first), `days`, `weekdays` |

New icon? Add an SVG string to `ICON` in the project's `mg.js` (viewBox 0 0 100 100, black 4–5px outlines, flat colours).

## Overlays (text on top of any shot)
`{t0,t1,text,cls,y,anim,style}` — `cls`: `big` (Anton: digits/Latin only), `word` (Russo One: Cyrillic OK);
add `red|gold|silver`. `anim`: `slam|pop|type|count` (`count` uses `from,to,pre,suf`).
Cyrillic in big style: `cls:"big"` + `style:"font-family:RU"`.
`{kind:"stamp",t0,t1,text,x,y,rot,anim:"slam",shake:true}` rubber stamp. `{kind:"img",src,size,y}` round logo pop.
SFX are generated automatically from flashes, glitches, slams and stamps.

## Layout guide (1920x1080)
Keep important things inside x 120–1800, y 60–1000. Big words on clips: y 760–880 (lower third) or y 300–450 (center).
Avatars r 170–230. Icons 230–280. Labels 44–66 px. One idea per scene; max ~3 elements appearing.
