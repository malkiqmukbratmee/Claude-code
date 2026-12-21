# Проблеми, научени по трудния начин

Всички команди: Git Bash, `cd "/c/Users/Ink/Desktop/za edit/projects" && . ../capcut-kit-main/env.sh >/dev/null 2>&1; export PATH="$HOME/.youtube-motion-intro/venv/Scripts:$PATH" PYTHONUTF8=1 PYTHONIOENCODING=utf-8`, `UP`, `S`, `Y` както в SKILL.md.

## Заседнала обработка в YouTube („processing“, duration P0D)
Признак: `$UP "$S/yt_status.py" "<канал>" <id>` дава `uploaded … P0D` часове след качването (13.12: Гоцев, Стоян Колев, шорт на Любо Чука — цял ден). Такова видео НЕ излиза в часа си.
1. Върни файла от Кошчето (publish скриптовете вече са го преместили). PowerShell, само четене на списъка:
   `(New-Object -ComObject Shell.Application).NameSpace(10).Items() | ? Name -like "*<част от името>*" | select Name, Path`
   `Path` е истинският `$R…` файл в `C:\$Recycle.Bin\<SID>\`. Възстановяване = копие обратно на пътя от plan_long.json/plan_shorts.json:
   `$i = (New-Object -ComObject Shell.Application).NameSpace(10).Items() | ? Name -like "*<част>*" | select -first 1; Copy-Item -LiteralPath $i.Path -Destination "C:\Users\Ink\Downloads\01 Готови видеа\<име>.mp4"`
   (копие, не преместване; оригиналът остава в Кошчето). Тъмбнейлът също е в Кошчето: свали го пак (publishing.md, „Закон за тъмбнейла“ т. 4). Ако часът вече е минал, дай нов `notion_kacvane` (next_slot.py).
2. Качи СЪЩИЯ файл наново със СЪЩИЯ час и тъмбнейл: в папката на проекта направи копие на плана само с този елемент (напр. `plan_fix.json`, същия `notion_kacvane`; за шорт — същия `slot` и `long_already_uploaded: true`) и `$UP "$Y" upload plan_fix.json --dry-run`, после без `--dry-run`.
3. Провери новото (`yt_status.py`: processed, не P0D, publishAt, тъмбнейл).
4. Старото → private без дата: `$UP "$S/yt_park_old.py" "<канал>" <старо id>` (проверява и опитва втори път; понякога YouTube иска две извиквания). НИКОГА не трий.
5. Ред в night_report.md и в handoff. `next_slot.py` не брои P0D видеа — гледай деня ръчно.
Веднъж на ден (първия обход след 11:00): `$UP "$S/yt_stuck.py" --all`. Старо private P0D без дата (напр. NCSJjBRtiYk в Код Ауто) е вече паркирано копие: остави го.

## Мрежова/DNS грешка след дълго качване
Ако качването на файла е минало и после гръмне (DNS, `getaddrinfo`, timeout) при тъмбнейла или записа: НЕ качвай пак. `yt_uploads.py --find` → намери id-то; `$UP "$Y" thumb "<канал>" <id> <thumb>`; ако няма publishAt: `$UP "$Y" schedule "<канал>" <id> <ISO UTC>`; добави ред в `~/.config/youtube-cloud/uploads.jsonl` по образеца на последния ред (time, channel, id, url, title, publish_at, file, local), за да го види cleanup и next_slot.

## Опашката (factory-lean/jobq.py) стои
- `~/.ytf/jobq/runner.pid` с PID на друг, несвързан процес (Windows преизползва PID-ове) → опашката мисли, че runner-ът работи, и нищо не тръгва. Проверка: `P=$(cat ~/.ytf/jobq/runner.pid); tasklist //FI "PID eq $P" //FO CSV //NH`. Ако процесът не е python.exe (или няма такъв, но `jobq.py status` показва чакащи от много минути): `mv ~/.ytf/jobq/runner.pid ~/.ytf/jobq/runner.pid.stale-$(date +%Y%m%d%H%M)`; следващият `jobq.py add` пуска нов runner. Не пипай опашката, докато друг агент чака задача в нея, освен ако тя очевидно стои.
- Чакане: ЕДИН `jobq.py wait <име> --timeout 3600` (във фон), никога цикли `tasklist | grep; sleep`. Лог: `jobq.py log <име> -n 40`.
- Убиване: TaskStop оставя децата живи; PowerShell филтър, който съвпада със собствения си команден ред, убива себе си. Убивай по конкретен PID.

## Python и кодировки
- `python` от WindowsApps е счупен (печата само „Python“). Ползвай `uv run --quiet python …` или сложи `"$HOME/.youtube-motion-intro/venv/Scripts"` първи в PATH (така е в mk.sh/job.sh).
- Винаги `PYTHONUTF8=1` и `PYTHONIOENCODING=utf-8`: cp1251 гърми на кирилица и емоджи (`UnicodeEncodeError`).
- Списъци в цикли на sh: `tr -d '\r'` и `< /dev/null` за команди вътре в `while read`.
- `grep -i` не сгъва кирилица: сравнения на заглавия в Python с `casefold()` (`scripts/yt_uploads.py --find`).
- Python файлове се пишат с Write, не с heredoc.

## Рендер без мишка
- `make_video.sh` има резервен експорт през CapCut (`export_queue.py`), който ползва МИШКАТА. Никога. Рендерирай с `motion/mk.sh` (копие на `~/.claude/skills/video-factory/scripts/mk.sh`: render_gate → build_slideshow --overwrite → render_long.py → render_shorts.py, без резерва). Ако render_long гръмне: прочети `qa/render_long.log` и оправи причината.
- Видеокартата е 4 GB: една GPU задача наведнъж (whisper dml, render_long, render_shorts, motion блок). Whisper и рендер заедно → „Could not allocate tensor“.

## finish_report.txt
Последният ред често липсва във файла или записът дава „Device or resource busy“ (Windows). Съди САМО по stdout: `R=$(sh $K/tools/finish_video.sh <Папка> "<експорт>" < /dev/null 2>&1); echo "$R" | grep "ПРОВЕРКИ: ОК"`.

## Whisper и Smart App Control
- SAC блокира ctranslate2 `_ext.pyd` и numba (CodeIntegrity 3077). НИКОГА не пипай SAC (само Георги може). Пътища: `YTF_WHISPER=dml` (torch-directml на видеокартата, ~6.5 мин за 11.7 мин войс) или `YTF_WHISPER=hf` (процесор, ~6× реално време; кажи на Георги, че е бавно).
- Свалянето от Drive понякога е непълно: размерът на voice.wav/mp3 трябва да съвпада с Content-Length; `transcript/chunk.log` завършва с `words N`, N>0. Иначе свали/пусни пак веднъж.
- Провери, че началото на транскрипта съвпада със заглавието (грешен войс → махни от registry, кажи на Георги).

## Notion
- `query-data-sources` в режим rows/sql има лимит (~2 пълни проверки), нулира се за около час. Режимът view няма лимит: fetch на базата дава `view://…`, после `query-data-sources {"mode":"view","view_url":…}` (брийфовете го правят).
- Връзката не може да се направи от Claude: Георги я прави в Settings → Connectors. Брийфовете търсят първо `mcp__plugin_productivity_notion__*`, после claude.ai connector-а (`notion-fetch` и т.н.).
- Отметките/„Публикуване“ в Notion лъжат: винаги проверка в YouTube.

## Serper (търсене на снимки)
- Ключът е в `~/.config/serper.key`. НИКОГА не го печатай (нито `cat`, нито в лог, нито в промпт). find_photos.py дели 4 слота между всички процеси и опитва пак при 429/5xx.

## RAM и диск
- `tools/ram_watch.ps1` трябва да върви постоянно: `powershell -NoProfile -ExecutionPolicy Bypass -File "C:/Users/Ink/Desktop/za edit/capcut-kit-main/tools/ram_watch.ps1"` като фонова Bash задача (run_in_background). Последният ред на `projects/ram_log.csv` трябва да е от последните минути. Под 6 GB свободни → не пускай нов тежък етап; ред „НИСКА“ в ram_alert.log от последните минути → спри да пускаш (старите редове не значат нищо).
- Диск: под ~15 GB свободни на C: → кажи на Георги (изпразването на Кошчето е негово решение; никога не трий окончателно сам). D: (730 GB) е архивът.

## Етап B харчи много
13.12 етап B пусна две дузини под-агента за преглед. Таван ~8 на видео, 2 кръга на набор листове; после повторно одобрени снимки вместо нови търсения.

## Дълги сесии
Главната сесия чете целия си контекст при всяко събуждане: малко ходове, изходи с `tail`, детайли — в агенти. Контекст >150k → /compact. Всеки ден (около 11:00) нов handoff файл; нова сесия чете само него.

## Умрял агент
API/мрежова грешка → `SendMessage` към същия агент „continue“ веднъж. После нов агент за същия етап (той продължава от файловете; `stage_X.txt` с „НЕДОВЪРШЕНО:“ казва докъде е стигнал предишният).
- 15.12 урок: при дълго+шортове publish_longs.sh чисти всичко (--all) преди шортовете: след дългото провери mp4 на шортовете; ако ги няма, върни от Кошчето и качи.
- 15.12 урок: в plan_shorts.json notion_kacvane = датата на дългото видео (yt_upload.py смята слотовете на шортовете оттам); иначе първият опит не качва нищо.
- 15.12 урок: първата дума в timeline_words.json с start 0.187 дава бял кадър 0-0.2 s (plan_check не го хваща); сложи start=0.0 (запази mtime спрямо new_segments2.json).

## Фалбак правило (Георги 17.12: „когато действие не се получи до 5 минути, замени го с подобно и тествай; работата не бива да се чупи“)
Всяко действие (команда, сваляне, заявка, качване, рендер, агент) се пробва най-много **5 МИНУТИ** (повторения с кратки паузи 5, 15, 30, 60 s в рамките на тези 5 минути; Георги 17.12: „до 5 минути, не 5 опита“). Ако до 5-ата минута не е успяло, НЕ спираш и не чакаш Георги: сменяш със сходен подход, тестваш го малко и продължаваш.
Готови заместители:
- мрежа/DNS (ENOTFOUND, ECONNREFUSED): повторения до 5 минути → друго зареждане (curl с --retry, друг mirror/хост, UV_OFFLINE=1 за PyPI, кеширани файлове); агентът умрял от мрежа → SendMessage „continue“ с растяща пауза до 5 минути, после нов агент за същия етап.
- сваляне от Drive: drive.usercontent.google.com → drive.google.com/uc?export=download → gdown/yt-dlp.
- Serper/търсене на снимки: друга заявка/име → кадри от видео (yt-dlp+ffmpeg) → повторение на одобрени снимки (разрешено при тънки теми).
- whisper: dml → hf (CPU) → по-малък модел; опашката мъртва (rc 0xC000013A) → пусни пак през J; ако пак → директно през Bash във фон.
- YouTube качване: лимит на канал/квота → шортовете в *.pending.json, пускат се при следващия обход; нищо не се тегли два пъти (първо yt_uploads.py).
- yt-dlp клип/сайт блокиран → друг клип/източник (Wikimedia, пресцентър, официален канал).
- Notion API: повторение → notion-fetch на страницата и update на свойствата поотделно → бележка в night_report и повторение следващия обход.
- Рендер: mk.sh пада → повтори; пак → намали паралелност (една GPU задача), провери диск/RAM, после render с по-малко блокове.
Всичко, което е заместено, се записва с един ред в projects/fallback_log.tsv (ден, действие, какво е заместено с какво, резултат), за да се учи системата.
Лимитът важи и за мен като главна сесия: не чакай Георги заради технически срив.
