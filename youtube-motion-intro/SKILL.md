---
name: youtube-motion-intro
description: Makes the opening of a YouTube video (the first ~1-2 minutes of the voiceover) as a clean, documentary "build-up" edit - Fern-style motion graphics (diagrams that build piece by piece, smooth camera moves, small monospace labels, framed real photos with a pixel reveal, timelines, magnifier, maps with pins, articles with a highlight, people icons turning colour) alternating with short real B-roll from YouTube / news (max 5 s per excerpt, foreign logos cropped out). Works for any topic or niche, on Windows and macOS. Use it for every video's intro/hook ("направи интрото", "моушън графики за началото", "хук с анимации", "първите 2 минути като демото с Ергенът / Крушарски"), and as the intro step of the YouTube video factory before the CapCut draft is built. Output: one MP4 that goes at the start of the timeline.
---

# YouTube motion intro

The first 1-2 minutes of every video get this treatment; the rest of the video follows the normal factory flow.
The bar is the approved demo "Ергенът / певиците" (`reference/example_ergenat_gen.py`). Match or beat it every time.

## The look (what the user approved, and what they rejected)
**Do:**
- **Fern-style build-up motion graphics:** a diagram builds piece by piece in time with the words: a node, then
  its label typing out, then a line drawing to the next node, then a photo popping in with a pixel reveal.
  One idea per scene.
- **Smooth, slow camera** inside a scene (pan along a timeline, a slow push-in, a pull-back to show the whole
  diagram). Camera moves are eased; the next one starts only after the previous one ends.
- **Variety of backgrounds.** Never two similar MG scenes in a row. Rotate between:
  - `light`: off-white paper (#f3f3f0) with dark ink. The default for diagrams, timelines, articles and splits.
  - **blurred video backdrop:** the scene has `src`+`ss`; the clip plays blurred and dark behind framed photos.
  - **blurred photo backdrop:** `bgimg`, the person's own photo blurred behind their framed photo.
  - `blue`: deep blue radial. Only for chapter title cards and one-word statements.
  - `dark`: rarely, for one dramatic beat (red X on a photo, "OUT").
- **Lots of real video:** about **40% of the intro is real B-roll** (≤5 s per excerpt; 1.5-4 s is ideal),
  alternating with MG. Never more than about 6 s of MG in a row without a clip, unless a camera move along one
  diagram carries it.
- **Real cut-out photos** of people, places and objects in a 3px accent frame. A trophy means a real trophy photo,
  scaled small.
- **State changes instead of text:** a photo turns gray (past / gone), gets a red tint and X (out / failed), or
  people icons turn blue or red (the chosen one / the problem).
- **Proof shots:** an article screenshot slides up and a highlight sweeps across the key line.

**Don't:**
- No emoji and no drawn icons (except the simple people silhouettes and nodes of the diagram language).
- No AI actors, no AI footage.
- No constant zoom-in / zoom-out and no punch zooms.
- No white flashes, glitches or shaking.
- No music unless asked.
- **Text: minimal.**
  - At most **ONE big text per minute** (a `title` or a blue chapter card).
  - Everything else is small labels: names, a year, a place, ≤4 words.
  - **No separator dots** ("·", "•", "|") in any label: write `bTV, 19.02.2022` or `УЧИТЕЛ ПО ХИМИЯ ОТ 2018`.
  - Don't caption what the voice already says.
- **Sizes (approved after feedback "a bit bigger"):**
  - labels 30-40 px; tags 34 px; titles 80 px;
  - photos at least 275x345 (main subject 345x430, splits 390x490).
  - The example's sizes ×1.15, so keep its polish step.

## Non-negotiable rules
1. **Relevance:** every visual matches the exact words at that moment. If nothing exactly relevant exists, use an MG
   build-up, not a loosely related clip.
2. **Every on-screen fact is verified** (names, dates, years, numbers, titles of songs and shows) in at least one solid
   source: official site, Wikipedia, a major news site. Sources disagree? Use the official one and tell the user.
3. **Check every photo and logo before use.** Is it the right person, the current version, not a lookalike? Look at it.
4. **YouTube / web excerpts ≤ 5 s on screen each** (extract.py refuses longer). The same source video can be used
   again for a different moment.
5. **Foreign logos and watermarks** (TV bugs, channel logos, tickers, scoreboards, ads) are **cropped out** with
   `crop`. That is the preferred method. `blurs` are only the fallback. Look at a test frame: no logo may be
   readable.
6. **Voice:** remove retakes and false starts (a phrase said twice → keep the last complete take). Tighten pauses to
   **0.2 s**, not tighter; it must not sound glued together.
7. **SFX very quiet:** loudest peak **-24.5 dBFS** (never above -23). They are generated automatically:
   - a soft flip on scene changes;
   - a tick on labels;
   - a pop on photos.
8. **Tests at 480p** (width 854), fast. **1080p only after the user approves.**
9. Don't ask the user to confirm routine steps. Work, then show the result.

## Commands
Everything goes through `scripts/ymi.py` (same on Windows and macOS). `<skill>` = this skill's folder.
On Windows use `python` (or `py`), on macOS `python3`.

- **Setup, once per computer:** `python <skill>/scripts/ymi.py setup`
  - It tells you if ffmpeg or Node.js are missing. On Windows install them with `winget install Gyan.FFmpeg` and
    `winget install OpenJS.NodeJS.LTS`, then open a NEW terminal.
  - It installs yt-dlp (+deno), numpy, faster-whisper and Playwright into `~/.youtube-motion-intro`.
  - It renders with Google Chrome if Chrome is installed.
- **In the project folder:** `python <skill>/scripts/ymi.py py <script>.py …`, `… yt …` (yt-dlp), `… render …`,
  `… snap …`.
- YouTube downloads work only on the user's own computer, not from cloud sandboxes.

## Workflow
1. **Project:** `python <skill>/scripts/ymi.py new <video folder>/intro`, then work INSIDE that folder.
   - It copies the engine and the fonts (IBM Plex Mono, Inter) into the folder.
   - Copy the voiceover in, with any name ffmpeg reads, and put that name in voice.json.
2. **Transcribe the raw voice:** `ymi.py py transcribe.py voice.mp3 0 260` (the first ~2-4 minutes).
   Find where speech starts, every retake (a repeated phrase, a long silence then the same words), and a sentence
   end near the intro's target length (60-120 s).
3. **voice.json** (see `reference/example_voice.json`):
   - `takes` = [start, end] on the raw file, in order;
   - `manual_cuts` = retakes inside a take;
   - `gap` = 0.2.
   - Run `ymi.py py audio.py voice.json`. It writes `tmap.json` and `voice_only.wav` and prints the duration.
   - Transcribe `voice_only.wav` (the whole file). **These word times are the timeline.**
   - Check the transcript: no clipped first or last words, no leftover retake, no doubled phrase.
4. **Fact list:** every on-screen claim → web search → confirm → note the source.
5. **Assets** (into `clips/` and `img/`):
   - **Clips:**
     - Search: `ymi.py yt --flat-playlist --print "%(id)s | %(duration)s | %(channel)s | %(title)s" "ytsearch8:<query>"`.
       Prefer official TV and news channels and clean footage. Avoid compilations with heavy overlays.
     - Download only the part you need, with exact cuts:
       `ymi.py yt -f "bv*[height<=480][ext=mp4]+ba[ext=m4a]/b[height<=480]" --download-sections "*START-END" --force-keyframes-at-cuts -o "clips/%(id)s.%(ext)s" <url>`
     - **Verify moments with a per-second contact sheet:**
       `ffmpeg -i clips/X.mp4 -vf "fps=1,scale=240:-2,tile=10x6:padding=2" -frames:v 1 cs/X.jpg`.
       Cell n is second n of the downloaded file. Zoom into a candidate moment with an `fps=4` sheet before
       choosing `ss`.
     - Measure the logo / ticker positions on the sheet and choose a `crop` that removes them.
   - **Photos:**
     - Sources: official sites, Wikimedia, news sites. Download with a browser User-Agent.
     - Look at every photo. Crop to a portrait 4:5 around the face with ffmpeg `crop=`.
     - For "then" photos of a person, use a real older photo.
   - **Articles as proof:**
     - `ymi.py snap <url> img/art_x.png`, then crop to the headline (+ lead / photo) with ffmpeg `crop=`. Exclude
       the site logo and ads.
     - Measure the line to highlight in the cropped image's pixels × (display width / image width).
   - **Maps:** `ymi.py py map.py <ISO3> <lat> <lon>` writes `img/map.json`. Put it in `meta.maps.<name>` and use
     the elements `map` + `pin`.
6. **Shot plan → gen.py → shots.json.**
   - Write a short table first: time / words / visual / source / background.
   - Then write `gen.py` modelled on `reference/example_ergenat_gen.py`: helpers, back-to-back shots from 0 to
     `meta.duration`, element appear-times on the key words, and the polish step at the end.
   - Schema: `reference/elements.md`. Run `ymi.py py gen.py`.
7. **Extract + test frames:**
   - `ymi.py py extract.py shots.json 854`
   - `ymi.py render shots_r.json test 854 "1.2,4.5,…"` (one moment per shot, late enough that its elements are in)
   - Tile the frames with ffmpeg (on Windows list the files instead of a glob) and LOOK:
     - logos gone?
     - text readable, not overlapping, not cut off?
     - photos match the words?
     - varied backgrounds?
     - ≤1 big text per minute?
     - no dots?
   - Fix and repeat.
8. **480p render:**
   - `ymi.py render shots_r.json out480 854`
   - `ymi.py py audio.py voice.json out480/sfx.json mix.wav`
   - `ffmpeg -framerate 30 -i out480/f_%05d.jpg -i mix.wav -c:v libx264 -preset veryfast -crf 23 -pix_fmt yuv420p -c:a aac -b:a 128k -shortest intro_480p.mp4`
   - Make a 1 fps contact sheet of the result and check it before handing over.
9. **After approval, 1080p:**
   - Re-download the same clips with `height<=1080` (same sections).
   - `extract.py shots.json 1920`, then `render … out1080 1920`, with the same audio.
   - Encode with `-preset slow -crf 18 -b:a 192k` → `intro_1080p.mp4`.
10. **Hand-off to the factory:**
    - The intro MP4 already contains the voice for its duration.
    - In CapCut it goes first. The voiceover continues from the raw-recording second where the last take ends
      (`takes[-1][1]` in voice.json).

## Report to the user
- Where the MP4 is and its duration.
- A short table: time / voice / visual.
- The sources of the on-screen facts.
- Anything uncertain (conflicting sources, photo rights).
- What you would improve next.
