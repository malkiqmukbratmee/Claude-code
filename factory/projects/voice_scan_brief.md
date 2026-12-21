# Haiku brief: NEW-VOICE scan (read-only Notion, never edit). Max 75 tool calls.
Git Bash, folder "C:/Users/Ink/Desktop/za edit/projects".
1. ONE ToolSearch: "select:mcp__plugin_productivity_notion__notion-fetch,mcp__plugin_productivity_notion__notion-get-comments,mcp__plugin_productivity_notion__notion-query-data-sources". If that finds nothing (Notion connected as a claude.ai connector instead of the productivity plugin), run ONE ToolSearch "notion fetch get comments query data sources" and use those notion-* tools.
2. `cd "/c/Users/Ink/Desktop/za edit/projects" && cat notion_channels.md` (content database per channel).
3. Known ids: `cd "/c/Users/Ink/Desktop/za edit/projects" && cat notion_ids*.txt day_queue*.txt registry.tsv private_wait_thumb.txt uploaded_no_thumb.txt ready_waiting_thumb.txt terziev_hold_duplicates.txt skip_uploaded.txt dropped_by_georgi.txt no_channel.txt 2>/dev/null | grep -oE '[0-9a-f]{32}' | sort -u > "$TEMP/known_ids.txt"; awk -F'|' -v now=$(date +%s) 'now-$2<43200{print $1}' notion_no_voice.txt >> "$TEMP/known_ids.txt"`. Check an id (dashes removed) with `grep -c <id> "$TEMP/known_ids.txt"`.
3b. BACKLOG FIRST: `cat scan_backlog.txt` (ids left unchecked by the previous round). Check those that are still unknown before anything else.
4. For EACH content database: notion-fetch the database URL/id. The result lists its ROWS (page urls/ids with properties incl. Публикуване, Войс checkbox). If it only shows the schema, fetch the data source (collection://...) or the database's default view URL — you MUST get the row list. Collect rows NOT ticked Публикуване whose id is NOT known. Order: rows with the Войс checkbox ticked first, then the rest.
5. Бойни Спортове: notion-fetch page 3f15db46218880a091dada5beb0ffa22, collect its subpages the same way.
6. For each collected unknown page: notion-fetch it; voice = drive.google.com link (NOT docs.google.com) after "Войс"/"войс" in the body; if none and the Войс checkbox is ticked, notion-get-comments. Thumbnail = Drive link after "Тъмб"/"Тъмбнейл".
7. Before replying, save every unknown id you could NOT open: first `: > "/c/Users/Ink/Desktop/za edit/projects/scan_backlog.txt"`, then for each id `echo <id> >> "/c/Users/Ink/Desktop/za edit/projects/scan_backlog.txt"`. A page id listed in known ids is NEVER reported as NEW.
Reply ONLY:
`NEW|канал|заглавие|page id|voice drive id|thumb drive id or NONE` lines
`NOVOICE: ids,...` (unknown pages checked, no voice)
`DBROWS: <database>=<rows seen>,...` (proof that rows were listed)
`UNCHECKED: ...`


СТРОГО (бюджет): максимум 75 tool calls общо и без изключения; не преглеждай backlog след това. Страниците без Drive линк за войс → NOVOICE.

## Нови канали (16.12) — сканирай и тях
- Рап Зона: база "РАПЪРИ" collection://7a25db46-2188-820d-95d0-07938aed945e
- Кибер Ум: база "Изкуствен интелект" collection://be85db46-2188-82ef-a527-87e14e321590
