# Файлове за състояние и как се поддържат

Всичко е в `C:/Users/Ink/Desktop/za edit/projects/`, освен където е казано. Файловете са истината; паметта на старата сесия не съществува.

## Основни
| Файл | Какво | Кой пише |
|---|---|---|
| `registry.tsv` | видеата в работа: `Папка|page id|YouTube канал|заглавие|войс drive id|тъмб drive id или NONE`; `# HOLD …` = чака Георги | главната сесия: нов ред при NEW; маха реда при насрочване или паркиране |
| `handoff_<ДДММ>.md` | предаване към следваща сесия (най-новият по дата на промяна важи) | главната сесия, след всяко публикувано видео и в края на деня |
| `usage_log.tsv` | `ДД.ММ ЧЧ:ММ<TAB>какво<TAB>start/end/бележка<TAB>седмичен %` — по ред на всеки обход и всеки пуснат агент | `scripts/usage_log.sh` |
| `waiting_georgi.txt` | въпроси към Георги, които спират видео | главната сесия; махай реда, щом той отговори |
| `ready_waiting_thumb.txt` | готови видеа, чакат тъмбнейл: `Папка|page||канал|<експорт без .mp4>` | при паркиране |
| `private_wait_thumb.txt`, `uploaded_no_thumb.txt` | стари: вече в YouTube като private без дата, чакат тъмбнейл | при тъмбнейл: thumb → schedule, после махни реда |
| `night_report.md` | дневник: един ред на действие | публикуващият агент / главната сесия |
| `motion_history.tsv` | всички MG идеи досега (етап M чете и добавя) | етап M |
| `terziev_scheduled.txt` | `Папка|дата|клип|videoId` за Терзиев | публикуване |
| `fixed_dates.txt` | дати, определени от Георги (печелят над next_slot) | по негово указание |
| `skip_uploaded.txt` | Notion страници, които вече са в YouTube | проверката „първо YouTube“ |
| `notion_ids*.txt`, `known_page_ids.txt`, `day_queue*.txt`, `dropped_by_georgi.txt`, `no_channel.txt`, `terziev_hold_duplicates.txt` | известни страници: скановете не ги докладват пак | главната сесия |
| `notion_no_voice.txt` | `page id|unix време`: проверени без войс (12 ч не се гледат пак) | от NOVOICE |
| `scan_backlog.txt` | id-та, които предишният скан не е отворил | скан брийфът |
| `priority.txt` | (ако има) страници за най-напред | Георги/главната сесия |
| `redo_nozoom.txt` | стари рендери със зуум: не се публикуват без преработка | — |
| `ram_log.csv`, `ram_alert.log` | RAM (от ram_watch.ps1) | ram_watch.ps1 |
| `cleanup_log.txt` | какво е отишло в Кошчето | cleanup_after_publish.py |
| `voice_scan_brief.md`, `thumb_scan_brief.md`, `notion_channels.md`, `ROUND_PROMPT.md`, `prep_voices.sh` | брийфове и помощни | не ги пипай без нужда |
| `~/.config/youtube-cloud/uploads.jsonl` | всяко качване (id, канал, час, файл) | yt_upload.py |
| `~/.config/youtube-cloud/tokens.json` | токените на каналите — ТАЙНА, никога не печатай | yt_upload.py auth |
| `~/.config/serper.key` | ключ за търсене на снимки — ТАЙНА | — |
| `~/.ytf/jobq/` | опашката за GPU задачи | jobq.py |

## Етапите на едно видео (папка `projects/<Папка>/`)
`voice.wav` + `transcript/chunk.log` (завършва с `words N`) → `stage_A.txt` (+ `qa/noise_events.json`, render_gate минава) → `stage_B.txt` (+ `photos/photos.json`, `plan_build.json`) → opus проверка (`qa/banned_photos.txt` — пише се винаги, и празен; `photos.before_check.json`) → `stage_C.txt` (+ `desc_long.txt`, `plan_long.json`, `shorts.json`, `plan_shorts.json`) → `stage_M.txt` (+ `motion/segments.json`, `motion/mk.sh`) → експорт в `Downloads/01 Готови видеа` + `finish_report.txt` → (Терзиев: `plan_long.json.bak_int` + „- ИНТ.mp4“) → качване (uploads.jsonl) → `CLEANED.txt` (cleanup).
- `qa/.agent_<X>` = агент работи по етап X (по-стар от 3 ч = мъртъв).
- `stage_X.txt` с ред „НЕДОВЪРШЕНО:“ → пусни нов агент за същия етап.
- `HOLD.txt` в папката → прескочи.
- `factory_status.py` дава следващата стъпка за всеки ред на registry.tsv: download → whisper → A → B → C → M → render → publish | park → done/waiting. Не знае за opus проверката на снимките, за рекламата и за дубли: `state.sh` ги маркира (state_rows.py; какво се прави — SKILL раздел 1, т. 6).

## Шаблон за handoff (обновявай след всяко публикувано видео; нов файл всеки ден)
```
# Състояние към ДД.ММ ЧЧ:ММ (за нова сесия; stage_* файловете и uploads.jsonl са водещи)
- Бюджет: старт на деня (11:00) N%, таван N+10%, сега M%; ~X% на видео (измерено).
- Cron: <id> „17 */2 * * *“ (изтича ДД.ММ).
- В работа: <Папка> (<канал>, <дата>) — готово: A, B…; следва: …
- Следващи с войс и тъмбнейл: …
- Насрочени днес: <ЗАГЛАВИЕ> <id> ДД.ММ 17:00; …
- Чакат Георги: …
- Особености: (мъртви токени, заседнали качвания, факти за казване…)
```
