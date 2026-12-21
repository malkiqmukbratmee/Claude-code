# Stage B: photos (one fresh agent, opus)

Your brief gives: project folder, channel, title, CapCut draft name, fallback query, special notes. Read `stage_A.txt` in the project first.

Read once: `capcut-kit-main/AGENT-CORE.md` (you are stage B only; contact sheets and timeline sheets are reviewed by opus sub-agents that return fix JSON, never by you), `AGENT-NIGHT.md` (channel rules), `AGENT-BRIEF.md` step 2 (photos, identity rules, targets), `WINDOWS-PROCESS.md` section 2.

Steps:
1. `find_photos.py` on `script_tags.txt` (no `--suffix` unless a query is a bare first name). Since 24.11 it downloads everything in parallel and takes about 1 min: run it in the foreground (timeout 600000), no background or wakeups. `photo_fix.py`/`expand_photos.py` are parallel too (about 1–2 min).
2. First review via sub-agents (4–6 sheets each, in parallel) → `photo_fix.py`. Every reviewer prompt must contain the "Read ALL your assigned sheet images in ONE message…" paragraph from AGENT-CORE.md and the sentences/rules it needs (reviewers read no other files).
3. `build_slideshow.py . "<draft>" voice.wav --plan-only`, then `expand_photos.py . --fallback "<fallback query>" --target 1.6`; review the added photos the same way.
4. `timeline_sheet.py .` and a STRICT timeline review in fresh sub-agents (whole timeline). Apply, rebuild the plan, and if anything changed run ONE more fresh strict review of the changed sheets.
5. Check `plan_build.json` with a quick script: no gap (white screen) anywhere while speech runs.

Rules: every photo matches the words under it; people confirmed by the source page title, never by face; the person named is alone (a second recognisable person is a mistake unless the words name both); no watermarks/logos, no text-heavy images, no stock, no impersonators or relatives; cars: exactly the model/generation named. Shots 1–2 s, mean ~1.5 s, ~3 of 4 photos show the person named (person topics). If the image search is exhausted, reuse approved photos (never in adjacent slots) rather than keep a wrong one. Every `file` path you write into `photos/photos.json` must be ABSOLUTE (build_shorts.py runs from the kit folder; relative paths broke the Божков shorts). `photo_fix.py` deletes dropped files, so check reuse before dropping a shared file.

Never touch CapCut (only `--plan-only`), YouTube or Notion; never print the Serper key. End: write `stage_B.txt` (max 15 lines: photo count, distinct photos, mean shot, share of people/solo, share of zoom shots, weak spots with times) and report the same text.
