# CapCut kit за Windows

Написан на 2026-11-09 за CapCut 9.7.1 на Windows 11, защото старият kit беше само за Mac и го няма.
Преди всяка команда в Git Bash: `. "/c/Users/Ink/Desktop/za edit/capcut-kit-main/env.sh"`

## Какво има

| Файл | Какво прави |
|---|---|
| `tools/ccdraft.py` | пише чернови директно във файловете на CapCut (шаблон в `assets/sample_*`) |
| `tools/build_slideshow.py` | бял фон, снимки по думите, карти, бутон „абонирай се“, нарязан войс |
| `tools/timeline_words.py` | думите от whisper върху нарязания войс |
| `tools/find_photos.py` | снимки само от Google Images през Serper; ключът е в `~/.config/serper.key` |
| `tools/export_queue.py` | експорт от CapCut с мишка, файлът отива в `Downloads/01 Готови видеа` |
| `tools/gui.py` | мишка, клавиши, снимка на екрана; спира, ако CapCut не е отпред |

Качването е `Claude-code/youtube-cloud/yt_upload.py`, токените са в `~/.config/youtube-cloud/tokens.json`.

## Какво е установено

- 9.7.0 и 9.7.1 пазят `draft_content.json` като обикновен JSON и приемат чернова, писана отвън.
- CapCut трябва да е затворен при запис. След стартиране сам отваря последната записана чернова.
- `.locked` в папката на черновата значи, че е отворена.
- Експортът пише в `%LOCALAPPDATA%\CapCut\Videos` под името на черновата; ако името е заето, добавя `(1)`.
- Кликът върху „Export to“ отваря избор на папка, затова експортът не сменя папката, а копира файла след това.
- Координатите в `export_queue.py` са за цял екран 1920x1080.
- Бутонът е `assets/subscribe-white.mp4`: оригиналът „1. Green Screen Subscribe Button“, изрязан върху бяло, защото стои само на бял екран.
- Whisper върви на процесора (`large-v3-turbo`): `ctranslate2` на Windows иска отделна `cublas12.dll`.
- Python навсякъде с `PYTHONUTF8=1`, иначе кирилицата се чупи.

## Какво още липсва

- Шаблонът „шо 3“ за шортовете не е на този компютър. `pipeline/shorts/shorts.py` зависи от него и е само за Mac.
