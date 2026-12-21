# Обходът на фабриката (cron на 2 часа)

## Промптът (копирай го дословно)

```
Factory round (Georgi 12.12: 8–10% of weekly limit per day, ≈15 long videos/day). Minimal turns; message him only if something new, briefly in Bulgarian. 1) get_usage → one line in projects/usage_log.tsv. Day runs ~11:00→11:00: cap = usage at day start + 10. Over cap → no new A/B/M. ≥95% → only publishing. 2) Voice scan (haiku, 'Read and follow C:/Users/Ink/Desktop/za edit/projects/voice_scan_brief.md') every round; thumbnail scan (haiku, thumb_scan_brief.md) only at hours divisible by 4. NEW → registry.tsv after YouTube check; NOVOICE → notion_no_voice.txt. 3) Production: ONE A/B/M agent at a time, priority M>B>A; A = model opus, B/C+M/publish = sonnet; after B an opus identity check of the photos. Voices with thumbnails first (registry.tsv; new ones need projects/prep_voices.sh for download+whisper). Finished + matching thumb → sonnet publish agent. Commented '# HOLD' rows in registry.tsv and waiting_georgi.txt items wait for Georgi. Dead agent → SendMessage resume. Never touch Smart App Control, mouse, keys; never delete on YouTube. If nothing new: no message.
```
(install.ps1 вече е сменил пътя `C:/Users/Ink/Desktop/za edit` с папката на този компютър.)

Общото правило зад числата: дневният таван е usage в началото на деня (около 11:00) + 10 процентни пункта; ≈15 дълги видеа на ден при 8–10% на ден.

## Как се пуска
1. Отвори Claude Code (десктоп приложението) в папката на фабриката (`C:/Users/Ink/Desktop/za edit`, не в `projects`: там е паметта на проекта), нова сесия.
2. Модел на главната сесия: **Sonnet** (`/model sonnet`). Агентите получават модела си изрично (A = opus, B/C/M/публикуване = sonnet, сканове = haiku) — това е в скила `video-factory`.
3. Напиши в сесията:
   > Създай повтаряща се задача (cron) „17 */2 * * *“ с този промпт: <промптът отгоре>
   Claude ползва CronCreate. Сесийният cron живее, докато сесията е отворена, и изтича след 7 дни → след рестарт или на 7-ия ден го създай пак (провери с „покажи cron задачите“). Да има само ЕДИН такъв cron и само една главна сесия.
   Алтернатива: Scheduled tasks в приложението (cron `17 */2 * * *`, същия промпт, модел Sonnet). Там първите пускания чакат разрешения — одобри инструментите с „Always allow“, иначе обходът стои.
4. Първия път пусни обхода веднага на ръка (постави промпта като съобщение), за да одобриш разрешенията.

## Нужни връзки (connectors) в Claude
- **Notion** — задължително, с достъп до „Ютуб Продукция“ и всички канални бази. Брийфовете търсят инструментите на плъгина `productivity` (`mcp__plugin_productivity_notion__*`); ако Notion е вързан като claude.ai connector, брийфът сам минава на неговите notion-* инструменти.
- **Google Drive** — препоръчително (за файлове, които не са публични; войсовете и тъмбнейлите обикновено се свалят директно с curl по публичния линк).
- **Claude in Chrome** — само за A/B теста на тъмбнейли в YouTube Studio (два линка в Notion).
- YouTube не е connector: каналите са вързани с токени в `~/.config/youtube-cloud/tokens.json` (`install.ps1 -Keys`), нов канал → `yt_upload.py auth`.
- Плъгини/скилове: `video-factory` и `youtube-motion-intro` ги слага install.ps1 в `~/.claude/skills`.
