---
name: youtube-motion-intro
description: Makes the dynamic opening of a YouTube video - the first ~60 seconds of the voiceover turned into a fast, documentary-style edit that alternates motion graphics (maps, charts, icons, quote bubbles, tables, calendars, percentage rings, polaroids, article-on-laptop) with short, relevant B-roll from YouTube and the web (max 5 s per excerpt, foreign logos and watermarks blurred). Works for any topic or niche, on Windows and macOS. Use it for every video's intro/hook ("направи интрото", "моушън графики за началото", "хук с анимации", "първата минута като примера с Крушарски"), and as the intro step of the YouTube video factory before the CapCut draft is built. Output: one MP4 that goes at the start of the timeline.
---

# YouTube motion intro

The first minute of every video gets this treatment; the rest of the video follows the normal factory flow.
The bar is the approved demo "Крушарски / Локомотив Пловдив" (`reference/example_krusharski_shots.json`) — match
or beat it every time.

## What made the approved demo good (do this every time)
- **~50% motion graphics, ~50% B-roll**, alternating: MG scene → clip → MG → photo effect → clip …
- **A new visual every 0.5–2.5 s.** Never a dark or empty frame longer than ~1 s.
- **Every visual matches the exact words** being said at that moment ("Купата на България през 2019" → that cup
  final's celebration; "собствеността" → 97% donut; "публични изказвания" → his real quotes in bubbles).
- **Motion graphics carry the facts:** map zoom + pin for places, falling chart for "труден период", banknotes for
  money, crossed-out icons for "не е типичен…", table for rankings, donut for percentages, calendar for dates,
  dropping trophies for titles, timeline for "в следващите N години".
- **Photos get effects:** polaroid on a brick wall with a name plate the first time a person is named; torn-paper
  strip; retro TV; camcorder REC frame on interview/press clips; article screenshot on a laptop as proof.
- **Mystery before reveal:** silhouette / dark avatar with "?" while the voice teases a person, then flash → his
  photo + name plate when the name is said.
- **Big words on key words** (slam animation): numbers, years, "ВПЕЧАТЛЯВАЩО", stamps like "НЕСИГУРНО".
- **Dark, cinematic look:** dark grades, grain, vignette, white flashes and glitches on cuts.

## Non-negotiable rules
1. **Relevance:** if nothing exactly relevant exists, use a motion graphic, not a loosely related clip.
2. **Every on-screen fact is verified** (numbers, dates, names, rankings, quotes) in at least one solid source —
   official site, Wikipedia, a major news site. If sources disagree, use the official one and tell the user.
   Quotes in bubbles must be real quotes (e.g. from a headline or interview).
3. **Check every logo/photo before use** — current, correct version (e.g. a club's CURRENT crest from its official
   site, not an old one).
4. **YouTube/web excerpts ≤ 5 s on screen each** (extract.py refuses longer). Prefer 1–3 s.
5. **Foreign logos and watermarks** (TV bugs, channel watermarks, site logos, scoreboards, ads, branded mics) are
   blurred (`blurs`) or cropped out. Look at a test frame — they must be unreadable.
6. **Movie clips:** rare, only when exactly on-topic, ≤ 5 s, with `film:true`.
7. **Voice:** remove retakes / false starts (a phrase said twice → keep the last complete take); pauses tightened
   to **0.2 s** (not tighter — it must not sound glued together).
8. **SFX very quiet:** loudest peak **-24.5 dBFS** (never above -23). **No music** unless asked. **No AI footage** unless asked.
9. **Tests at 480p** (width 854), fast. **1080p only after the user approves.**
10. Don't ask the user to confirm routine steps — work, then show the result.

## Commands
Everything goes through `scripts/ymi.py` (same on Windows and macOS). `<skill>` = this skill's folder.
On Windows use `python` (or `py`), on macOS `python3`.
- **Setup, once per computer:** `python <skill>/scripts/ymi.py setup`
  It tells you if ffmpeg / Node.js are missing (Windows: `winget install Gyan.FFmpeg` and
  `winget install OpenJS.NodeJS.LTS`, then open a NEW terminal). It installs yt-dlp (+deno), numpy,
  faster-whisper and Playwright into `~/.youtube-motion-intro`; renders with Google Chrome if installed.
- In the project folder: `python <skill>/scripts/ymi.py py <script>.py …`, `… yt …` (yt-dlp), `… render …`, `… snap …`.
- YouTube downloads work only on the user's own computer (not from cloud sandboxes).

## Workflow
1. **Project:** `python <skill>/scripts/ymi.py new <video folder>/intro`, then work INSIDE that folder.
   Copy the voiceover in as `voice.wav` (any format ffmpeg reads; keep the name in voice.json).
2. **Transcribe the raw voice** (first ~110 s): `ymi.py py transcribe.py voice.wav 0 110`.
   Find where speech starts, every retake, and a sentence end near 60 s for the intro's end.
3. **voice.json** (see `reference/example_voice.json`): `takes` = [start, end] on the raw file in order,
   `manual_cuts` for retakes inside a take, `gap` 0.2 → `ymi.py py audio.py voice.json` → `tmap.json` + `voice_only.wav`
   and the duration. Transcribe `voice_only.wav` (whole file): **these word times are the timeline**.
   Check the transcript: no clipped first/last words, no leftover retake, no doubled phrase.
4. **Fact list:** every on-screen claim → web search → confirm → note the source.
5. **Assets** (into `clips/` and `img/`):
   - Clips: search `ymi.py yt --flat-playlist --print "%(id)s | %(duration)s | %(channel)s | %(title)s" "ytsearch8:<query>"`;
     download for tests `ymi.py yt -f "bv*[height<=480][ext=mp4]+ba[ext=m4a]/b[height<=480]" --download-sections "*0-150" -o "clips/%(id)s.%(ext)s" <url>`
     (use `*START-END` to get a later part). Prefer official channels and clean footage.
     Contact sheet to pick moments and find logos: `ffmpeg -i clips/X.mp4 -vf "fps=1/2,scale=240:-2,tile=8x10:padding=2" -frames:v 1 cs/X.jpg`
     (frame n = second 2n). Zoom into candidate moments with `fps=2` sheets before choosing.
   - Photos: official sites, Wikimedia, news sites (download with a browser User-Agent). Look at every photo.
   - Articles as proof: `ymi.py snap <url> img/art_x.png`, crop to headline + photo with ffmpeg `crop=`,
     cover side ads with `drawbox`, no site logo. Skip pages covered by ads/pop-ups.
   - Maps: `ymi.py py map.py <ISO3> <lat> <lon>` → `img/map.json` into `meta.map`.
6. **Shot plan → shots.json** (schema: `reference/elements.md`; model: `reference/example_krusharski_shots.json`).
   Write a short table first: time / words / visual / source. Then the JSON: shots back to back from 0 to
   `meta.duration`, overlays on the key words.
7. **Extract + test frames:** `ymi.py py extract.py shots.json 854` →
   `ymi.py render shots_r.json test 854 "1.2,4.5,…"` (one moment per shot) → tile them
   (`ffmpeg -pattern_type glob -i "test/t_*.jpg" -vf "scale=427:240,tile=4x6" cs/test.jpg`; on Windows list the files
   instead of glob) and LOOK: logos unreadable? text readable and not overlapping? photo matches the words?
   no long dark frames? Fix and repeat.
8. **480p render:** `ymi.py render shots_r.json out480 854` → `ymi.py py audio.py voice.json out480/sfx.json mix.wav` →
   `ffmpeg -framerate 30 -i out480/f_%05d.jpg -i mix.wav -c:v libx264 -preset veryfast -crf 23 -pix_fmt yuv420p -c:a aac -b:a 128k -shortest intro_480p.mp4`.
   Make a 1 fps contact sheet of the result and check it before handing over.
9. **After approval — 1080p:** re-download the same clips with `height<=1080`, `extract.py shots.json 1920`,
   `render … out1080 1920`, same audio, encode with `-preset slow -crf 18 -b:a 192k` → `intro_1080p.mp4`.
10. **Hand-off to the factory:** the intro MP4 already contains the voice for its duration. In CapCut it goes first;
    the voiceover continues from the raw-recording second where the last take ends (`takes[-1][1]` in voice.json).

## Report to the user
Where the MP4 is, its duration, a table (time / voice / visual), the sources of the on-screen facts, anything
uncertain (conflicting sources, photo rights), and what you would improve next.
