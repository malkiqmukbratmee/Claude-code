# Stage B: photos (one fresh agent, sonnet — since 11.12, budget)

Your brief gives: project folder, channel, title, CapCut draft name, fallback query, special notes. Read `stage_A.txt` in the project first.

Read once: `capcut-kit-main/AGENT-CORE.md` (you are stage B only; contact sheets and timeline sheets are reviewed by sonnet sub-agents (model: "sonnet"; since 11.12 for the 8%/day budget — max 2 review rounds per sheet set, then fix and move on) that return fix JSON, never by you), `AGENT-NIGHT.md` (channel rules), `AGENT-BRIEF.md` step 2 (photos, identity rules, targets), `WINDOWS-PROCESS.md` section 2.

Steps (Georgi 25.11.2026: NO wrong photos; the review may take 15–20 min, quality before speed. Run each review as parallel sub-agents so it stays within that time):
1. `find_photos.py` on `script_tags.txt` (no `--suffix` unless a query is a bare first name). Since 24.11 it downloads everything in parallel and takes about 1 min: run it in the foreground (timeout 600000), no background or wakeups. `photo_fix.py`/`expand_photos.py` are parallel too (about 1–2 min).
2. First review via sub-agents (4–6 sheets each, in parallel) → `photo_fix.py`. Every reviewer prompt must contain the "Read ALL your assigned sheet images in ONE message…" paragraph from AGENT-CORE.md and the sentences/rules it needs (reviewers read no other files).
3. `build_slideshow.py . "<draft>" voice.wav --plan-only`, then `expand_photos.py . --fallback "<fallback query>" --target 1.6`; review the added photos the same way.
4. `timeline_sheet.py .` and a STRICT timeline review in fresh sub-agents (whole timeline). Apply, rebuild the plan, and if anything changed run ONE more fresh strict review of the changed sheets.
5. (factory-lean) Any heavy job here (find_photos on many sections, prefilter) that must not overlap a GPU/render job goes through `python $ZAEDIT_DIR/factory-lean/jobq.py add <Project>-<step> --cwd <dir> -- <command>` + one `wait`, never a `tasklist`/`sleep` loop. Photo review: agent `photo-reviewer` (contact sheets only).
5b. Check `plan_build.json` with a quick script: no gap (white screen) anywhere while speech runs.

NO ZOOM (Georgi 30.11.2026): never show a photo and then a punch-in/zoom of the same photo. Each photo is shown once for ~1–2 s and then CHANGES to a different photo. build_slideshow no longer makes zooms; it prints "ДЪЛГИ КАДРИ" for any shot over 2 s — fill every one of them with more photos (expand_photos, or reuse an approved photo not in an adjacent slot) until that line disappears.

Rules: every photo matches the words under it; people confirmed by the source page title, never by face; the person named is alone (a second recognisable person is a mistake unless the words name both); no watermarks/logos, no text-heavy images, no stock, no impersonators or relatives; cars: exactly the model/generation named. Shots 1–2 s, mean ~1.5 s, ~3 of 4 photos show the person named (person topics). If the image search is exhausted, reuse approved photos (never in adjacent slots) rather than keep a wrong one. Every `file` path you write into `photos/photos.json` must be ABSOLUTE (build_shorts.py runs from the kit folder; relative paths broke the Божков shorts). `photo_fix.py` deletes dropped files, so check reuse before dropping a shared file.

Never touch CapCut (only `--plan-only`), YouTube or Notion; never print the Serper key. End: write `stage_B.txt` (max 15 lines: photo count, distinct photos, mean shot, share of people/solo, shots over 2 s (must be 0), weak spots with times) and report the same text.

## Photo library + prefilter (05.12, saves tokens, same quality)
- Before find_photos: `uv run --quiet --with pillow --with requests --with numpy python ../capcut-kit-main/tools/photo_library.py find "<name>"` for each main person; reuse those (already approved, title-confirmed) photos as REUSE entries with absolute paths.
- Right after find_photos, and after every photo_fix/expand_photos: `uv run --quiet --with "mediapipe==0.10.21" --with rapidocr_onnxruntime --with pillow --with requests python ../capcut-kit-main/tools/photo_prefilter.py . > qa/prefilter.log; tail -2 qa/prefilter.log` (drops duplicates, posters/text/watermarks, person photos whose page title doesn't name the person or show no face; replaces small photos where possible; redraws sheets). Review only the filtered sheets; never re-add a dropped photo. The full identity review stays.
- After the video is published (no HOLD): `photo_library.py harvest .`
