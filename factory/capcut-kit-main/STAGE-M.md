# Stage M: motion graphics + clips (one fresh agent, sonnet — since 11.12, budget) — Georgi 03.12 + 04.12.2026

Runs AFTER stage C (photos approved, voice cut final) and BEFORE render, for every voice processed from 04.12 17:00 on (factory_status shows step `M`). Brief gives: project folder, channel, title.

## Georgi's split (never change it)
- The hook / start is ALWAYS fully in the skill's style (motion graphics + real clips).
- After that (Georgi 12.12, budget 15 videos/day at 8–10%/day): **≈15% of the whole video = motion (12–18%) INCLUDING the hook**, the rest = photos as stage B made them (≤2 s per photo, no zoom). Besides the hook only 2 short motion blocks, one in the middle third and one in the last third.
- Fully automatic, straight to 1080p, no 480p approval step. Quality first; be economical: no exploration, no re-reading, no extra reviews.

Read once: `~/.claude/skills/youtube-motion-intro/SKILL.md` (the look, Do/Don't, rules), `reference/elements.md` (shots.json schema) and `reference/example_ergenat_gen.py` (THE model: copy its helpers and its polish step). In the project: `stage_A.txt`, `stage_B.txt`, `script.txt`, `timeline_words.json` (word times on the CUT timeline), `headings.json`, `plan_build.json` (cards + subscribe span), `photos/photos.json` (approved photos with their sentence and source).

## Every video looks different (Georgi 04.12 — hard rule)
No video may resemble the previous ones in anything: not the ideas of the scenes, not the diagram shapes, not the compositions, layouts, backgrounds order, colours of accents, camera moves, label styles or icons. Same high quality base (engine, rules, polish), completely new visual ideas every time.
- Before planning, read `projects/motion_history.tsv` (one line per earlier video: folder, date, every scene idea used, palette/backdrops, signature moves). Do not reuse any idea, layout or signature move listed there; invent new ones that fit THIS topic's words.
- The skill's example (Ергенът) is a quality bar, not a template: never copy its scenes.
- At the end append one line for this video to `projects/motion_history.tsv`: `Папка|дата|scene ideas (short, ;-separated)|backdrops/accent|signature moves`.

## 1. Block plan → `motion/plan.txt`
- b00 = the hook: from 0.0 to the start of the subscribe line (headings.json); if that is under 40 s, continue to a sentence end at 40–60 s. Always.
- Then exactly 2 motion blocks (b01 middle third, b02 last third), each 12–20 s, cut on sentence ends (word times), so that motion total = **≈15% (12–18%)** of the video. b01/b02 are pure MG build-ups (diagram, timeline, map, framed photos from photos.json, article): NO real-clip search for them (broll.py only in the hook) — this keeps the stage cheap. Max 1 render + 1 look at each block's contact sheet, fix once, move on. Never cover a chapter card or the subscribe-button span (0.1 s margin).
- Put motion blocks where the words carry facts: numbers, money, dates, places, rankings, comparisons, relations between people, quotes, events with real footage.
- plan.txt: one line per block: id, start, end, words (short), idea.

## 2. One gen.py per block → `motion/bNN/gen.py` → `shots.json`
- Write `gen.py` like `example_ergenat_gen.py` (same helpers L/PH/LN/AR/ND, scene(), clip(), polish ×1.15 at the end). Times RELATIVE to the block start (word time − block start); `meta.duration` = end − start; shots back to back, no gaps.
- The look (skill): Fern-style build-up — a node, its label typing, a line drawing to the next node, a framed photo with pixel reveal, one idea per scene, smooth eased camera (gentle push, pan along a timeline, pull-back). Rotate backgrounds: `light` (default for diagrams/timelines/articles/splits), blurred video backdrop (`src`+`ss`), blurred photo backdrop (`bgimg`), `blue` ONLY for chapter cards / one-word statements, `dark` rarely. Never two similar scenes in a row. State changes instead of text (photo turns gray, red tint + X, people icons turn blue/red).
- Real clips (HOOK ONLY) ≈ 40% of the hook (1.5–4 s each, ≤5 s; extract.py refuses longer), never more than ~6 s of MG without a clip unless one camera move along a diagram carries it. Exactly on topic (that match, that event, that person on TV); official TV/news channels, clean footage. Use `tools/motion/broll.py` (read `tools/motion/README-broll.md`): `lib` (reuse) → `search` → `find` (subtitle timestamps of the exact words) → `probe` (contact sheet + auto logo crop; LOOK at it: words in subtitles are not proof of what is on screen) → `fetch` (≤5 s, crop, library). `ymi.py yt` is blocked by App Control on this PC. Old manual way for reference: search `ymi.py yt --flat-playlist --print "%(id)s | %(duration)s | %(channel)s | %(title)s" "ytsearch8:<query>"`, download only the section at 1080p (`-f "bv*[height<=1080][ext=mp4]+ba[ext=m4a]/b[height<=1080]" --download-sections "*A-B" --force-keyframes-at-cuts -o "clips/%(id)s.%(ext)s"`), one per-second contact sheet per clip to pick `ss` and measure logos. Foreign logos/bugs/tickers/scoreboards are removed with `crop` (preferred); `blurs` only as fallback. Re-use one source video for different moments. No exact match → an MG build-up, never a loosely related clip.
- Photos: ONLY files from `photos/photos.json` (identity already confirmed by stage B), cropped 4:5 around the face, copied into `motion/bNN/img/`. Never a new photo of a person. Articles as proof: `ymi.py snap <url> img/art_x.png`, crop to headline, no site logo/ads.
- Text: at most ONE big text (`title` or blue card) per minute of video; everything else small UPPERCASE labels ≤4 words (names, year, place); no separator dots ("·", "•", "|"); don't caption what the voice already says. Sizes: labels 30–40, titles ~80, photos ≥275x345.
- Don't: emoji, drawn icons (only people silhouettes + nodes), AI footage, punch zooms / constant zoom in-out, white flashes, glitches, shake, music.
- Facts on screen = only what the voice says (script.txt), each verified in one solid source (official site, Wikipedia, major news). Crests/logos = the current official version. No children.

## 3. Render each block
`sh capcut-kit-main/tools/motion_block.sh <Project> bNN` → runs gen.py, extract (1920), render (Chrome), `motion/bNN.mp4` (NO sound effects — Georgi 05.12: none at all; render_long ignores sfx). Heavy job: one at a time through the queue (factory-lean, no `tasklist`/`sleep` loops): `J="python $ZAEDIT_DIR/factory-lean/jobq.py"; $J add <Project>-bNN --cwd "$ZAEDIT_DIR" -- sh capcut-kit-main/tools/motion_block.sh <Project> bNN`, then ONE `$J wait <Project>-bNN --timeout 3600` (background); the queue waits for any other GPU/render job.
Check: test frames first if unsure (`ymi.py render shots_r.json test 1920 "t1,t2,…"`), then one 1 fps contact sheet per block (`ffmpeg -i motion/bNN.mp4 -vf "fps=1,scale=320:-2,tile=8x8" -frames:v 1 motion/cs_bNN.jpg`) and LOOK: no readable foreign logo, text readable and not overlapping or cut off, visuals match the words, varied backgrounds, no dots, no dark/empty frame >1 s. Fix and re-render only the broken block.

## 4. `motion/segments.json`
`[{"start": <s>, "end": <s>, "file": "bNN.mp4", "sfx": "bNN.wav"}, ...]` on the cut timeline. render_long.py overlays them full-screen on top of the photos (the voice stays stage A's cut; subscribe button stays on top) and prints the motion share — it must be 12–18%.

Never touch CapCut, YouTube, Notion, the mouse; never print the Serper key. End: write `stage_M.txt` (max 10 lines: blocks with times, motion share %, clips used with source channels, weak spots) and report it.
