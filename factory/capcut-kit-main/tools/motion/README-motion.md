# tools/motion — animated blocks from a scene list (for agents; videos are 35–40% motion, the rest real footage)
Flow: `scenes.txt` → compact.py → shots.json (skill engine, ×1.15 polish, validated) → extract.py (1920) → render_par.js (N Chromes,
libx264) → finish_block.py (mp4 + sfx wav −33 dBFS → `motion/segments.json`) → render_long.py overlays them (subscribe on top).

## Commands (Git Bash)
- Build: `sh tools/motion/build_motion.sh <Project> <start> <end> [my.txt] [workers=8]` → `motion/m<s>_<e>.mp4/.wav` (1920x1080);
  without my.txt photo_anim.py writes the scenes from the approved photos.
  Env `HIST=` (history tsv), `CARDS=keep` (cards stay images), `SEED=`. Blocks of 20–120 s; a block REPLACES any segment it
  overlaps in segments.json (one mp4 per piece: `<name>.mp4`, or `<name>_p1/_p2` around the subscribe span).
- Compile only: `uv run --quiet --with pillow --with numpy --with "opencv-python-headless<5" python tools/motion/compact.py scenes.txt <blockdir> --words <P>/timeline_words.json --project <P> --history <tsv>` (errors name the line).
- Render: `sh tools/motion/render_par.sh shots_r.json <outdir> 1920 [workers=8] [--mp4] [--times "2.1,5.4"]` (JPEG f_%05d +
  sfx.json like the skill's render.js; `--mp4` pipes to libx264; `--times` = test frames, seconds from block start).
- Sheet: `ffmpeg -i motion/X.mp4 -vf "fps=1,scale=320:-2,tile=8x8" -frames:v 1 motion/cs_X.jpg` → LOOK at it. Recycle Bin
  only: `sh tools/motion/recycle.sh <path>...`; long ranges always `--mp4`. Speed (CPU only): ~27 fps at 1920 with 8 workers (≈70 s per minute); more workers don't help. `RP_GPU=1` +20% if GPU is free.

## Scene line: `T0-T1 kind items... opts...`  (`# comment`; `look accent=teal paper=warm cap=tag` once per video)
- Times are ABSOLUTE seconds on the cut timeline; scenes must be back to back. `-T1` = start where the previous ended;
  `T1` may be `@word`. Clip ≤5 s; ≤1 big text (title/card) per 60 s across all blocks; labels ≤4 words, no `· • |`.
- Items: `img/x.jpg` (face-aware crop), `"TEXT"` caption, bare `2019`/`#3`/`18` key, `*` node. Order key→img→caption builds
  ONE item; repeating a slot starts the next item. Optional role prefix `L=`/`R=` (cosmetic).
- Anchors (appear time), on any part: `@word`, `@"two words"` (first fuzzy match spoken inside the scene),
  `@+0.8` (after scene start), `@=12.3` (absolute); Whisper misspellings match (stem / edit distance ≤2, Latin≈Cyrillic).
  A photo is on screen from the scene start unless the photo itself has an anchor (a caption anchor never delays it);
  a scene never opens empty (its first burst moves to the start). Unanchored items are spread over the scene.
- Mods: `!gray@w` (fades gray), `!red@w` (red tint + X / red label), `!acc@w` (label/node turns accent), `!out@w` (fade out),
  shape `!w` wide `!p` portrait `!s` square.  e.g. `img/a.jpg@Пулев!gray@"загубва" "ПУЛЕВ"@Пулев`
- Options: `v=N` or `v=1|4|6` (layout variant; omitted → least used in this video + last 8 videos of the history),
  `bg=light|dark|blue|blur|blur2|blur:img/x.jpg|video:` `clips/x.mp4@12.5` (+`vcrop=x,y,w,h`); scenes with photos never get light
  paper (blur own / blur2 related / dark); maps are always light. `cam=` push pull drift-l drift-r rise
  sink still (single view) | follow reveal sweep (sequences), `tag="TEXT"@w`, kind options below.

## Kinds (variants)
| kind | items / options | variants |
|---|---|---|
| photo | 1 photo [+caption] [+"2024" extra labels] | 1 centre, 2 left+line+caption, 3 right, 4 wide, 5 tag on corner, 6 dashed frame, 7 accent block behind, 8 viewfinder corners (2,3,5 need a caption) |
| split | 2 photos | 1 side by side+line, 2 diagonal dashed, 3 small→big, 4 overlapping stack, 5 outer captions, 6 two wide frames diagonal |
| row | 2–3 photos all in view (4+: camera travels, cut photos fade first) | 1 straight, 2 zigzag joined, 3 big centre (4+: column), 4 stairs, 5 overlapping prints (4+: grid), 6 strip on an axis |
| chain | texts/photos/`*` linked | 1 horizontal arrows, 2 vertical, 3 hub (centre + spokes), 4 tree from top, 5 cycle, 6 many → one |
| timeline | `2009@w [img] ["CAP"]` ... | 1 horizontal pan, 2 vertical, 3 staircase, 4 all in view (≤4), 5 ruler with ticks |
| rank | `#1 img "NAME"` ... | 1 list scroll, 2 podium (top 3 bars), 3 rising ladder, 4 text list |
| score | `18 "WINS"` ... | 1 tally of nodes, 2 bar chart, 3 scoreboard (2 values), 4 value column |
| versus | 2 photos, `mid="ФИНАЛ"@w` | 1 vertical divider, 2 diagonal divider, 3 big with captions above |
| ba | before, after (before turns gray) | 1 arrow, 2 replace in place, 3 elbow arrow small→big |
| tree | root(s), children | 1 top-down, 2 left→right, 3 couple + children |
| people | `n=24 cols=12 hi=3@w:acc hi=0-4@w:red hi=all@w` ["CAP"] | 1 grid, 2 row, 3 ring around photo/node, 4 pyramid, 5 two groups (`n1=`) |
| state | 1–6 photos with !gray/!red mods | 1 row, 2 grid, 3 fan |
| lens | 2–6 photos; lens visits each at its time | 1 row, 2 grid |
| focus | 1 photo, `box=x,y,w,h@w` (0–1 of the photo) ["TAG"] | 1 camera pushes to each box, 2 static boxes |
| quote | `"real quote"` [img "NAME"], `hl=word@w` | 1 centre, 2 photo left, 3 on blurred photo |
| map | `map=BGR:42.69,23.32` or `map=img/map.json`, `"PLACE"` [img] | 1 push to pin, 2 dive to pin + photo, 3 photo linked to pin |
| article | screenshot, `hl=x,y,w,h@w` (display px), `w=1100` | 1 push to highlight, 2 start on headline then pull back, 3 article + photo |
| title | `"BIG TEXT"` `tag=` (counts as the minute's big text) | 1 centre, 2 left + accent rule, 3 on blurred photo |
| card | `"NAME" [img] tag="..."` chapter card | 1/2 big title (if the minute allows), 3 small (auto when not allowed) |
| say | 1–2 short words, `!red@w` | 1 stacked labels, 2 + red strike |
| clip | `clips/x.mp4 ss=12 crop=x,y,w,h|auto tag="PLACE, 2019"@w cam=push|pull` | ≤5 s; `crop=auto` finds static logos |
| hold | nothing (span not rendered when it is the subscribe span) | – |
Sparse diagrams (score, say, people, small tree…) are framed bigger automatically (camera fits the content, ≤×1.6);
if still mostly empty the line is REFUSED — add a photo/items or pick another kind. photo_anim: ≤3 slots per scene.
Example: `0.00-3.47 timeline 2016@"шестнайсета" img/a.jpg 2019@деветнайсета img/b.jpg "ЛОНДОН"`
`-6.10 split img/pulev.jpg "ПУЛЕВ"@Пулев img/klichko.jpg "КЛИЧКО"@Кличко v=2`; `-9.00 clip clips/x.mp4 ss=12 crop=auto`
