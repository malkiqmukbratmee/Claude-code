Инсталирай factory-lean (по-евтина фабрика, същото качество). Кодът е тестван и е тук:
https://github.com/malkiqmukbratmee/Claude-code/tree/claude/fervent-pasteur-89z1t1/factory-lean
(отделен файл: https://raw.githubusercontent.com/malkiqmukbratmee/Claude-code/claude/fervent-pasteur-89z1t1/factory-lean/<файл>; стъпките са в README.md).

Дай инсталацията на ЕДИН фонов агент с инструменти само Bash/Read/Write/Edit/Glob/Grep и без междинни събуждания. Отчет в края.
1. Сложи factory-lean/ в "za edit". Направи config.json от config.example.json: root_data_source = id на „Ютуб Продукция“; registry_globs = файловете, където фабриката регистрира видеата (за да не се взима регистрирано или паркирано видео втори път).
2. Ако няма ~/.config/notion.key (ключ на вътрешна Notion интеграция с достъп до „Ютуб Продукция“), спри тази част и ми кажи точно как да го направя (README стъпка 1). Ключ никога в чата.
3. С ключа: пусни `python factory-lean/notion_check.py` и сравни с последната Haiku проверка. Ако имената на полетата се различават, оправи ги.
4. Сложи whisper_cache.cached около transcribe() и копирай agents/photo-reviewer.md в .claude/agents/.
5. Етапите да ползват jobq.py вместо циклите с tasklist и sleep. Проверката за шумове и повторения да е ПРЕДИ първия рендер.
6. Само ако стъпка 3 съвпада: в round.env сложи FACTORY_CLAUDE (нов headless worker на този компютър, claude -p …). Добави задача в Task Scheduler на всеки 30 мин за factory_round.sh. Спри cron-а в тази сесия (c695d965). Дотогава сегашният cron остава.
По време на инсталацията нищо в YouTube и Notion не се променя, освен тестовото четене от notion_check.
Отчет на български, 5–8 реда: какво е инсталирано, какво чака (например Notion ключа), първите редове от round.log.
