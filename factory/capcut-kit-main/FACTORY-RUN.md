# Factory run (one scheduled run of Georgi's YouTube factory)

You are one run of the durable scheduled task `zaedit-factory` (every 30 min). You start with no memory. Everything you need is here and in the files it points to. Talk to Georgi in short Bulgarian. Work autonomously: never ask for go-aheads (memory: work-autonomously).

Shell: Windows Git Bash. Always start commands with `cd "/c/Users/Ink/Desktop/za edit/projects" && . ../capcut-kit-main/env.sh >/dev/null 2>&1; export PYTHONUTF8=1`. Paths: K=../capcut-kit-main, Y=../Claude-code/youtube-cloud/yt_upload.py, UP="uv run --quiet --with google-api-python-client --with google-auth --with cryptography==51.0.0 python".

## Hard rules (never break)
- Never delete anything on YouTube (unschedule/private is fine). Never print the Serper key. Never touch the mouse (CapCut is only a fallback). Never touch Smart App Control or security settings. Payments are Georgi's.
- LAW: never upload/schedule a long video without its Notion thumbnail. Never use YT_NO_THUMB_OK.
- No shorts for Константин Игнатов (chalga), Виктор Терзиев (БГ футбол) or Реалити Check (Georgi 05.12). Терзиев always gets an integration clip (integrate.py) after section 2: ONLY cvetita.mp4 (Georgi 04.12: Трибунар VIP / grupa_tribunar is dropped — never use it; if a prepared "- ИНТ" file has grupa_tribunar, restore plan_long.json.bak_int and re-run integrate.py with cvetita).
- One long video per channel per day, at 17:00 (`tools/next_slot.py "<канал>"` gives the date; projects/fixed_dates.txt or "FIXED" wins).
- Local cleanup only to the Recycle Bin (publish scripts do it). No hard deletes.
- GPU: only ONE GPU job at a time (whisper dml, render_long, render_shorts). Never run whisper and a render together (4 GB VRAM → "Could not allocate tensor"). factory-lean: GPU/render jobs go through the queue `python factory-lean/jobq.py add <name> --cwd <dir> -- <command>` + one `jobq.py wait <name> --timeout 3600`; never poll with `tasklist | grep …; sleep` loops. make_video.sh/render_long.py refuse to render (exit 3) until tools/render_gate.py says the voice is clean (noise scan + voice_flags).
- Photos: no wrong photos; full Stage B review even if it takes 15–20+ min. Every person on screen is the person named in the words, confirmed by the source page title.
- Facts: in descriptions say only what the voice says; flag doubtful names/facts to Georgi instead of inventing.

## 04.12 temporary rules (Georgi)
- NEW STYLE (Georgi 04.12 17:00): every voice downloaded from now on gets stage M (STAGE-M.md, new youtube-motion-intro skill): the hook fully in the skill style, then ≈40% of the video motion blocks (38–42%) / ≈60% photos, alternating. factory_status.py shows such folders as step `M` after stage C; run the Stage M agent, then render. Videos started before 04.12 17:00 stay in the old style. Folders with `HOLD.txt` are skipped.
- VOICE CUT must be flawless (Georgi 04.12): stage A always does the full read-through of the cut; tell the Stage A agent so.
- NO ZOOM: a folder listed in projects/redo_nozoom.txt still has an OLD render with zoom. Never publish that mp4 when its thumbnail arrives. First redo it: one Stage B agent (opus) adds photos so no photo slot is longer than MAX_SHOT (build_slideshow prints "ДЪЛГИ КАДРИ"), same identity rules; then render as in 3c, finish_video must say ПРОВЕРКИ: ОК; remove the line from redo_nozoom.txt; then publish. Also when a run has no other render work, redo the first line of redo_nozoom.txt anyway (one per run), so they are ready before the thumbnails come.

## 0. Lock
`projects/factory.lock`: if it exists and is younger than 3 h → another run is working: stop silently (no message). Otherwise write the current time into it; delete it at the end of the run, also on errors. Also stop silently if `projects/factory.pause` exists.

## 0b. Priority pages (EVERY run, before anything else)
Read `projects/priority.txt` (lines `page id|Папка|канал|заглавие|тъмб id`). For each line, notion-fetch the page directly (one quick fetch, no agent) and look for a voice Drive link (body "Войс:"/"войс:" or comments). Google Docs links are scripts, not voices. If found and the folder is not yet in registry.tsv: register it (registry.tsv + notion_ids_runs.txt), and process it FIRST in step 3 (whisper → A → B+C → render → publish at the earliest slot, today 17/18:00 or tomorrow 17:00), before every other video. Remove the line from priority.txt once it is scheduled. Tell Georgi in the report.

## 1. New voices (only if projects/.last_scan is older than 110 min; then touch it)
One FOREGROUND haiku agent (general-purpose, model haiku), read-only Notion (plugin productivity:notion; view mode only, never rows/sql): for every database in projects/notion_channels.md (incl. Бойни Спортове subpages) find pages not ticked Публикуване with a voice link (body "Войс:" or a comment on the Войс property), excluding page ids in notion_ids*.txt, day_queue*.txt, registry.tsv, private_wait_thumb.txt, uploaded_no_thumb.txt, ready_waiting_thumb.txt, terziev_hold_duplicates.txt, skip_uploaded.txt. Output lines `канал|заглавие|page id|войс drive id|тъмб drive id или няма`.
For each new page: map the Notion channel to the YouTube channel (table below). Check YouTube that it isn't already up (list the channel's uploads with yt_upload.y.yt(...) playlistItems, compare titles lower()); if up → append to skip_uploaded.txt and skip. Pick a CamelCase ASCII folder name not yet in projects/. Append `Папка|page|канал|заглавие|войс|тъмб(NONE)` to registry.tsv and `page|Папка|канал|заглавие` to notion_ids_runs.txt. One line in night_report.md.

## 2. Thumbnails (only if projects/.last_thumbs is older than 55 min; then touch it)
One FOREGROUND haiku agent checks every page in ready_waiting_thumb.txt, uploaded_no_thumb.txt, private_wait_thumb.txt and registry.tsv rows with thumb NONE for a thumbnail link (body after Тъмб:/Тъмбнейл:, else notion-get-comments). For each found: download `curl -sL "https://drive.usercontent.google.com/download?id=<ID>&export=download&confirm=t" -o <Папка>/thumb.png` (>2 MB → `ffmpeg -i thumb.png -vf scale=1280:720 -q:v 2 thumb.jpg`), LOOK at it (Read) to confirm it fits the topic, then:
- registry row → replace NONE with the id (it gets published in step 4).
- ready_waiting_thumb (built, not uploaded): slot = next_slot.py; write thumbnail/notion_tumb (`https://drive.google.com/file/d/<id>/view?usp=sharing`)/notion_kacvane into plan_long.json and notion_kacvane into plan_shorts.json if present; Терзиев: check the integration clip is cvetita, then `sh $K/tools/publish_longs.sh <Папка>`, Игнатов/Реалити Check `sh $K/tools/publish_longs.sh <Папка>`, others `sh $K/tools/publish_video.sh <Папка>`; verify; remove the line; Терзиев → append to terziev_scheduled.txt `Папка|дата|клип|videoId`.
- uploaded_no_thumb (private, unscheduled): `$UP $Y thumb "<канал>" <videoId> <file>` then `$UP $Y schedule "<канал>" <videoId> <ISO UTC>` by slot; verify; remove the line.
- private_wait_thumb (Терзиев): NEW upload of the "- ИНТ.mp4" version per plan_long.json via publish_longs.sh; update terziev_scheduled.txt; remove the line.

## 2b. Pending uploads (quota)
For each `projects/*/plan_long.pending.json` then `projects/*/plan_shorts.pending.json` (long before its shorts): check the YouTube channel that the item isn't already up (title), then `cd <Папка> && $UP $Y upload plan_long.pending.json` (or plan_shorts.pending.json). If the quota is still out, the file stays; try again next run (quota resets about 10:00 Bulgarian time). When a long goes up: verify publishAt + thumb, then the Notion tick (step 4) and night_report line; when the file is fully done, move it to the Recycle Bin.

## 3. Work on the registry
Run `python $K/tools/factory_status.py`. Each line: `Папка|стъпка|канал|заглавие|page|тъмб`. Skip lines marked "(агент: …)" (another worker is on it). Then, in this order:

a) download/whisper (GPU, sequential, one queue): write the folders that need it to `day_queue_run.txt` as `Папка|войс id|тъмб id или NONE` and run it through the queue: `python $ZAEDIT_DIR/factory-lean/jobq.py add whisper-run --cwd "$ZAEDIT_DIR/projects" -- sh -c "YTF_WHISPER=dml sh $K/tools/queue_voices.sh day_queue_run.txt"` and ONE `jobq.py wait whisper-run --timeout 7200` (output: `jobq.py log whisper-run`) (about 6–7 min per 10-min voice). Then check each folder: `voice.wav` size equals Drive's Content-Length, and `transcript/chunk.log` ends with `words N`, N>0. On failure re-download/re-run once. If dml fails with a DLL/Application Control error, fall back to `YTF_WHISPER=hf` (CPU, ~6× real time) and tell Georgi in the report.
Also check the transcript opening matches the Notion title (wrong voice → note in night_report, tell Georgi, remove from registry).

b) Stages A, B, C (agents, run up to 4 at once as FOREGROUND agents in one message; before starting, `touch <Папка>/qa/.agent_<A|B|C>`; remove the marker when it returns). Each agent gets a short brief: "You are Stage X of Georgi's YouTube factory. Follow C:\Users\Ink\Desktop\za edit\capcut-kit-main\STAGE-X.md exactly." plus:
- Stage A (model opus): folder, channel, prefix, shorts yes/no, Notion title + page id, publish date or "not yet (no thumbnail)". Whisper is done; tell it: the voice cut must be flawless and the full read-through of the cut is mandatory (queue it with jobq.py, `YTF_WHISPER=dml ./py.sh`, CPU `hf` if dml is blocked); never bypass Smart App Control; keep working files in the project's qa/.
- Stage B (model opus): folder, channel, prefix, title, CapCut draft name = folder (plan-only), fallback query, special notes from stage_A.txt (who is named, eras, uncertain names → no person on screen unless the page title confirms). Full review. Working files in qa/. No whisper.
- Stage M (model opus, step `M`, one at a time because it renders): folder, channel, title. "Follow STAGE-M.md exactly; Georgi's split 35–40% motion / 60–65% photos; hook always motion." Touch qa/.agent_M.
- Stage C (model sonnet): folder, channel, category, export path `C:/Users/Ink/Downloads/01 Готови видеа/<ПРЕФИКС> - <ЗАГЛАВИЕ CAPS без ? и тирета>.mp4`, YouTube title (Notion title in caps, keep "?"), short prefix (Cyrillic one word) if shorts, notion_kacvane (slot from next_slot.py if thumb exists, else "") and thumbnail id (else ""). Pattern: an existing project of the same channel. Do not add integration keys. Neutral wording, no doubtful facts.
If an agent dies on an API/network error, resume it with SendMessage once.

c) render (GPU, sequential, after a/b/c GPU-free; blocked by render_gate until the voice is clean): `python $ZAEDIT_DIR/factory-lean/jobq.py add render-<Папка> --cwd $K -- sh tools/make_video.sh <Папка> <Папка> "<експорт без .mp4>" <ПРЕФИКС>` then `jobq.py wait render-<Папка> --timeout 3600` (same command as `(cd $K && sh tools/make_video.sh …)`; rc 3 = voice gate blocked) (render_long + render_shorts on the GPU, ~2 min). Терзиев: then `uv run --quiet python $K/tools/integrate.py <Папка> ../integrations/<клип> < /dev/null` (clip: always cvetita.mp4). Then `R=$(sh $K/tools/finish_video.sh <Папка> "<експорт>" < /dev/null 2>&1)` and judge by its STDOUT (`echo "$R" | grep "ПРОВЕРКИ: ОК"`), not by finish_report.txt — a Windows file-write quirk often drops the last line from the file. If stdout says НЕ/no ОК, tell Georgi and stop for that video. If plan_build has a white gap during speech (stage_B says so), patch plan_build.json after build_slideshow and run render_long/render_shorts yourself.

d) publish (thumbnail present): slot = `next_slot.py "<канал>"` (re-check right before uploading); make sure plan_long.json (+plan_shorts.json) have thumbnail, notion_tumb and notion_kacvane = slot; check YouTube once more it isn't already up; `sh $K/tools/publish_longs.sh <Папка>` (Игнатов/Терзиев/Реалити Check) or `sh $K/tools/publish_video.sh <Папка>` (others); find the long's videoId in ~/.config/youtube-cloud/uploads.jsonl; `$UP $Y verify <id> --channel "<канал>"` must show publishAt and thumb. Терзиев → terziev_scheduled.txt line. Remove the registry row.

e) park (no thumbnail): append `Папка|page||канал|<експорт без .mp4>` (Терзиев: "- ИНТ" suffix) to ready_waiting_thumb.txt; remove the registry row.

## 4. Notion and log
One FOREGROUND haiku agent ticks pages: published → Войс, Тъмбнейл, Подбор на материали, Обработка, Quality Testing, Scheduling, Публикуване + body lines "Качване: ДД.ММ.ГГГГ 17:00" and "YouTube: https://youtu.be/<id>"; parked → Подбор, Обработка, Quality Testing + "Качване: готово, чака тъмбнейл". One line per action in night_report.md.

## 5. Report
If anything was uploaded, scheduled or blocked: PushNotification (one line, Bulgarian, <200 chars) and a short Bulgarian closing message (what, channel, date, link; what is blocked and why; doubtful facts Georgi should hear). If nothing new: no notification, one-line closing message. Delete factory.lock.

## Channels
| YouTube канал | Префикс | Категория | Шортове | Notes |
|---|---|---|---|---|
| Виктор Терзиев | БГ ФУТБОЛ | 17 | не | integration after section 2 |
| Константин Игнатов | ЧАЛГА | 24 | не | |
| Данте Иванов | ПОЛИТИКА | 25 | 5 | neutral politics |
| Код Ауто | КОЛИ | 2 | 5 | exact model/generation |
| Футбол 90 | ФУТБОЛ | 17 | 5 | |
| Бизнес Арена | БИЗНЕС | 27 | 5 | |
| Реалити Check | РИАЛИТИ | 24 | не | no shorts since 05.12 |
| Боен Пулс | БОЙНИ | 17 | 5 | |
| Светът На Инфлуенсърите | ИНФЛУЕНСЪРИ | 24 | 5 | вързан 26.11 |
| Фитнес Про | ФИТНЕС | 17 | 5 | token may need re-binding |
Notion → YouTube channel map: projects/notion_channels.md. Shorts slots D+0 17:30, D+0 20:00, D+1 12:00, D+1 16:00, D+2 12:00 (yt_upload computes them from notion_kacvane).
