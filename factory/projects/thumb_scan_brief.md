# Haiku brief: THUMBNAIL scan (read-only Notion, never edit). Max 130 tool calls.
Git Bash, folder "C:/Users/Ink/Desktop/za edit/projects".
1. ONE ToolSearch: "select:mcp__plugin_productivity_notion__notion-fetch,mcp__plugin_productivity_notion__notion-get-comments". If that finds nothing (Notion connected as a claude.ai connector instead of the productivity plugin), run ONE ToolSearch "notion fetch get comments query data sources" and use those notion-* tools.
2. Page list: `cd "/c/Users/Ink/Desktop/za edit/projects" && (cat ready_waiting_thumb.txt private_wait_thumb.txt uploaded_no_thumb.txt | cut -d'|' -f1,2; awk -F'|' '$6=="NONE"{print $1"|"$2}' registry.tsv) | sort -u -t'|' -k2,2` → lines Name|page id (unique by id).
3. For EACH page: notion-fetch the id. Thumbnail = a drive.google.com link after "Тъмб"/"Тъмбнейл"/"тъмбнейл"/"thumb" in the body (case-insensitive), or an uploaded image/file block in the body. If the body has none, run notion-get-comments on it and look for a drive.google.com link in a comment on the Тъмбнейл property or mentioning тъмб. A drive link after "Войс"/"войс" is the VOICE, never the thumbnail.
4. Do not skip pages; if a call fails, retry once.
Reply ONLY:
`THUMB|Name|page id|drive file id (or notion-file-block ref)` lines for pages that have a thumbnail
`NOTHUMB: <count>`
`CHECKED: <count of pages fetched> / <count in list>`

## Нови канали (16.12) — сканирай и тях
- Рап Зона: база "РАПЪРИ" collection://7a25db46-2188-820d-95d0-07938aed945e
- Кибер Ум: база "Изкуствен интелект" collection://be85db46-2188-82ef-a527-87e14e321590
