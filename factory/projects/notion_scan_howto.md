# Как haiku-агентът сканира Notion евтино (13.11)
- Режим view на notion-query-data-sources НЕ дава време на последна редакция → не става за филтър.
- Работещо: notion-search (резултатите имат timestamp) с 3–4 заявки: "Войс", "Истината за", "КОНТЕНТ", "Тъмб Качване"; кандидати = страници с време след notion_scan_since.txt; notion-fetch само тях.
- Ако търсенето върне 0 нови: "NOTHING NEW". ~8 извиквания, ~130 хил. токена.
- day_queue3.txt/koli_queue.txt съдържат папка|Drive id; заглавия и Notion id на известните са в notion_ids_13.txt.

## Войс в коментар (16.11)
Войсът може да е в КОМЕНТАР на колоната „Войс“ (не в тялото). При страница без линк: notion-get-comments с page_id (include_resolved true).
