# Night agent (chalga / politics): before AGENT-BRIEF

Same as AGENT-FOOTBALL.md (wait for whisper with one background `until grep -aq "^words "` loop, build `script.txt` and `script_tags.txt` from the transcript, `find_photos.py`, review), then AGENT-BRIEF.md steps 1 to 5 with the owner's rules in WINDOWS-PROCESS.md (no white-only screen while speech continues; every photo matches its words; two timeline reviews, the second strict).

Differences:
- No `--suffix футбол`. For chalga use `--suffix певица` only when a query is a bare first name; for politics put the full name and role in each query („Делян Пеевски ДПС“, „Румен Радев президент“).
- Chalga: channel `Константин Игнатов`, category 24, export prefix `ЧАЛГА - `.
- Politics: channel `Данте Иванов`, category 25, export prefix `ПОЛИТИКА - `. These are real public figures: the description and shorts texts say only what the voice says, no added claims, no insults, neutral wording. Photos must show exactly the person named, confirmed by the source page title; never a look-alike, never a photo whose caption is about something unrelated or defamatory. Prefer official, press-conference or parliament photos.
- Chalga has NO shorts (Georgi, 11.11.2026): skip shorts.json, export_shorts and plan_shorts.json entirely.
- Cars (Notion „Мартин Георгиев КОЛИ“): channel `Код Ауто`, category 2 (Autos & Vehicles), export prefix `КОЛИ - `, shorts `КОЛИ шорт N`. No Google Doc: build the script from the voice like football. Photos show exactly what is named: that brand's cars, that model and generation, that engine, the logo or factory when the brand itself is the subject; people only when a person is named (founder, designer). Queries like „BMW E30 M3“, „Volkswagen Golf 1 1974“, „двигател BMW S54“. One photo per 1.6 s; never a different model than the one named, check the model on the source page title.
- If `thumb.png` is not an image (no thumbnail ID), delete it and leave `thumbnail` and `notion_tumb` empty in `plan_long.json`; say so in the report.
