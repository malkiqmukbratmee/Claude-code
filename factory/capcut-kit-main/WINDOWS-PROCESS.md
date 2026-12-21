# Фабриката на Windows: процедура за едно видео

Правилата са в skill-а `youtube-factory` (references/). Тук са само командите за Windows.
Всичко в Git Bash, първо: `. "/c/Users/Ink/Desktop/za edit/capcut-kit-main/env.sh"`
`Z="$ZAEDIT_DIR"`, `K="$CAPCUT_KIT"`, проектът е `$Z/projects/<Име>`. Python файлове се пишат с Write, не с heredoc.
Едно видео наведнъж (`$Z/pipeline.lock`). CapCut не се пипа, докато някой експорт върви.

## 1. Войс
1. Свали го: `curl -L "https://drive.usercontent.google.com/download?id=<ID>&export=download&confirm=t" -o "$Z/<Заглавие>.<ext>"` (при нужда `ffmpeg -vn`).
2. `cp -r "$K/pipeline/voice-cut/." "$Z/projects/<Име>/"`; в проекта `mkdir -p whisper chunks transcript qa`; `ffmpeg -i <войс> -ar 16000 -ac 1 whisper/raw.wav`.
3. `./py.sh chunk_transcribe.py > transcript/chunk.log` (от 24.11 whisper на видеокартата: около 1 мин на 8 мин войс).
4. Прочети репликите от `transcript/chunk.log`. Намери дублите, запази последното вярно прочитане.
5. Напиши `script.txt` (`N. Заглавие` за частите, текстът с правилна пунктуация).
6. В `build_edl.py`: `WHOLE=[...]`, `TAIL={номер: час}` (час от `pauses/src_words.json` и енергия, `chunks/words_sel.json` за TAIL).
7. В `pauses/mark_headings.py`: `HEAD`, `COMMA_END`, `MID_END`. В `make_headings.py`: `names`, `for k in (<абонирай>,)`.
8. `sh run_all.sh`, после `uv run --with numpy python make_headings.py`, `render_preview.py "<войс>"`, `uv run python "$K/tools/timeline_words.py" .`
9. Цяла транскрипция на `cut_preview.mp3` за проверка (виж `projects/Pyner/qa_full.py`).

## 2. Снимки
1. `script_tags.txt`: `# N Заглавие`, изреченията, тагове `[заявка|брой]`. Първото изречение на номерирана част е заглавието, без таг. Изречението с „абонир“ без таг.
2. `uv run --with pillow --with requests python "$K/tools/find_photos.py" script_tags.txt --out photos`
3. Прегледай `photos/sheets/*.jpg` и източниците. Хората се потвърждават по заглавието на страницата, не по лицето. Махай: воден знак, стокове, чужд човек, втори разпознаваем човек, плакати с много текст.
4. `photo_fix.py photos fix.json` за махане и добавяне. `cue_names.txt`: имената, на които снимката се сменя.

Динамика и хора (Георги, 11.11.2026, заради задържането): нов кадър на всеки 1–2 s, винаги по думите. Когато темата е за хора, около 3 от 4 снимки са хора (човекът, за когото се говори, и назованите около него); сгради, институции, лога и предмети само от време на време, никога няколко подред. В тематичен канал (коли, технологии) се показва точно назованото: моделът, частта. Тагове: около една снимка на 1.6 s реч, повечето заявки с име на човек и събитие или година. След `--plan-only` пусни `expand_photos.py . --target 1.6`; `build_slideshow.py` реже снимка над 2 s на кадри с приближение, но целта са различни снимки.

Правила от Георги (10.11.2026): докато се говори, на екрана винаги има снимка, никога само бял екран; бял екран има само при картата със заглавие и докато върви бутонът „абонирай се“ (build_slideshow.py слага снимки след бутона). Всяка снимка трябва да съответства на думите под нея: на `qa/timeline_*.jpg` се проверява слот по слот, а при съмнение снимката се сменя с по-неутрална от предаването.

## 3. Чернова и експорт
1. `uv run --with pillow --with numpy python "$K/tools/build_slideshow.py" . "<Заглавие>" "<войс>"`
2. `uv run --with pillow python "$K/tools/timeline_sheet.py" .` и прегледай `qa/timeline_*.jpg`: снимка срещу думи, кадри 1–2 s.
3. `uv run --with pillow python "$K/tools/export_queue.py" --once "<Заглавие>" "<ПРЕФИКС> - <Заглавие>" --wait 120`
4. Провери `silencedetect` и няколко кадъра. Отметни Обработка и Quality Testing.

## 4. Описание, шортове, качване
1. Описанието: `desc_long.txt` по правилата; глави от `plan_build.json` (картите). `check_description.py desc_long.txt --duration <s>`.
2. `shorts.json` (4-5 цели части по 45-60 s) и `sh "$K/tools/export_shorts.sh" "<проект>" "<дълго.mp4>" "<ПРЕФИКС>"`.
3. Тъмбнейлът трябва да е до 2 MB: ако е по-голям, `ffmpeg -i thumb.png -q:v 3 thumb.jpg` и в плана thumb.jpg. Заглавието на дългото видео в YouTube е текстът от Notion, изцяло с ГЛАВНИ букви (Георги, 10.11.2026). `plan.json` в проекта (образец: `projects/Pyner/plan.json`): дългото + шортовете със `slot` по реда D+0 17:30, D+0 20:00, D+1 12:00, D+1 16:00, D+2 12:00 (Георги, 11.11.2026: винаги тези часове, дори ако същия ден има шортове от други видеа; `yt_upload.py` не приема други). Чалга каналът (Константин Игнатов) е без шортове.
   A/B тест (Георги, 11.11.2026): ако в Notion има два различни линка за тъмбнейл, свали и двата; качи с първия, после в YouTube Studio (`studio.youtube.com/video/<ID>/edit`, „Test & Compare“) добави втория за A/B тест. API-то не го позволява: трябва браузър с вход в Studio. Докато няма, запиши в страницата на видеото „A/B тест: чака Studio“.
4. Правило за часа (Георги, 10.11.2026): щом има готов войс и тъмбнейл в Notion, видеото се насрочва в 17:00 същия ден, а след 17:00 за утре в 17:00. По 1 дълго видео на ден на канал: първият свободен ден на канала се намира от `~/.config/youtube-cloud/uploads.jsonl` (дълги записи без slot) и насрочените редове „Качване:“, а следващото видео отива на следващия свободен ден в 17:00. Ако в страницата вече има ред „Качване:“ с дата и час, важи той; иначе се записва там „Качване: ДД.ММ.ГГГГ 17:00“. Без тъмбнейл не се качва. Попълни `notion_kacvane` и `notion_tumb` в `plan.json`, после от папката на проекта:
   `uv run --with google-api-python-client --with google-auth --with cryptography==51.0.0 python "$Z/Claude-code/youtube-cloud/yt_upload.py" upload plan.json --dry-run` и после без `--dry-run`.
5. Отметни Scheduling и Публикуване в Notion и сложи линка от YouTube на реда „качваш линк тук:“.
6. Никога не се трие нищо в YouTube.
7. Монетизация (Георги, 10.11.2026, най-важното): на всяко видео, за всеки канал, щом в YouTube Studio има опция за монетизация, се включва задължително и се слагат mid-roll реклами. API-то на YouTube не го позволява, прави се от Studio в браузъра: `studio.youtube.com/video/<ID>/monetization`. Mid-roll: в паузите между частите, две за видео 8-10 мин, трета по желание преди финала, никога преди 1:30.
