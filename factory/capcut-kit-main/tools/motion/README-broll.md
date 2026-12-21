# broll.py - exact, short real-video excerpts (agent guide)
Rule: a clip must show EXACTLY what the voice says at that moment (that person / match / event).
If you can't confirm it on the contact sheet, use a motion graphic. Never use a "close enough" clip.

Setup: `source "/c/Users/Ink/Desktop/za edit/capcut-kit-main/env.sh"`, then
`B() { uv run --quiet --with numpy python "$CAPCUT_KIT/tools/motion/broll.py" "$@"; }`

## Flow per spoken moment (cheapest first)
1. `B lib "Пулев нокаут"` - library hit -> `fetch` with the same id/ss reuses the file (0 s, no download).
2. `B search "Кубрат Пулев Кличко" [--n 8]` -> `id | m:ss | channel | title | age | V/A/cc` (V=verified,
   A=artist). Shorts, >3 h, live, compilations/reactions/AI/lyrics/vlogs are dropped. Prefer TV/club/artist channels.
3. `B find <id> "Пулев нокаут"` -> seconds where the words are SPOKEN (subs bg>en>auto; stem = first 5 letters,
   Cyrillic<->Latin). Lines with more [keywords] are better. No usable subs (or YouTube heard Bulgarian as e.g. Dutch)
   -> local Whisper runs automatically if the video is <=10 min, else add `--asr --from S --to E` (~0.5x realtime).
   Speech time != footage: an anchor may talk over a studio shot. Always probe.
4. `B probe <id> --at <sec> [--span 20]` -> cuts (`~` = dissolve/fast move), shots `start-end(dur)*`,
   logo boxes + suggested `crop` (16:9, sides >=0.7), and ONE sheet `cs_<id>_<at>.jpg` (labels = absolute
   seconds, 2 cells/s, yellow box = crop). Read the sheet: is it really that person/event? Is the crop free of logos,
   scoreboards, tickers? Pick 1.5-4 s inside one shot (not across a cut).
5. `B fetch <id> <ss> <dur> --out <block>/clips --crop auto|x,y,w,h|none --desc "who/what/when" --kw "words"`
   -> `<block>/clips/<id>_<ss>.mp4` (<=1080p, exact cut, libx264), copy + row in `broll_library/index.tsv`,
   3-frame check strip `tmp/chk_<id>_<ss>.jpg` WITH crop applied (look: no readable foreign logo), and a
   ready `shot:` JSON (`src`, `ss:0`, `crop`) for shots.json. dur > 5 s is refused. `auto` = crop from the last
   probe of that id covering ss. Always give `--desc` (reuse depends on it).

## Notes
- Output prints `NO RESULTS` / `NO MATCH` / `NO SUBTITLES` -> say so and switch to a motion graphic.
- Logo detection = static + sharp regions over moving footage. Weak on single static shots (interviews):
  it says `NOTE static footage` -> judge the crop on the sheet; set `--crop x,y,w,h` by hand if needed.
  Box `[x0,y0,x1,y1]` normalised; crop `x,y,w,h` normalised (same as extract.py).
- `LOW-RES source` = the video itself is <720p; prefer another upload if one exists.
- Typical times: search 1-2 s, find 5 s (Whisper ~0.5x of the range), probe 5-7 s, fetch 5-10 s.
- Temp: `broll_library/tmp` (files >24 h go to the Recycle Bin automatically; `B clean` = now).
- yt-dlp runs as `~/.youtube-motion-intro/venv/Scripts/python.exe -m yt_dlp` + deno (yt-dlp.exe is blocked by
  Windows App Control on this PC, so `ymi.py yt` fails here). CPU only, one job at a time.
