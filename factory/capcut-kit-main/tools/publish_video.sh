#!/bin/sh
# Качва насрочено готов проект: plan_long.json, после plan_shorts.json. Първо пробно.
# publish_video.sh <папка в projects>
. "/c/Users/Ink/Desktop/za edit/capcut-kit-main/env.sh"
cd "$ZAEDIT_DIR/projects/$1" || exit 1
Y="$(cygpath -w "$ZAEDIT_DIR/Claude-code/youtube-cloud/yt_upload.py")"
UP="uv run --quiet --with google-api-python-client --with google-auth --with cryptography==51.0.0 --with tzdata python"
$UP "$Y" upload plan_long.json --dry-run 2>&1 | tail -1 | cut -c1-200 | grep -q "всичко е наред" || { echo "ПРОБНОТО ЗА ДЪЛГОТО НЕ МИНА"; $UP "$Y" upload plan_long.json --dry-run 2>&1 | tail -4 | cut -c1-300; exit 1; }
$UP "$Y" upload plan_long.json 2>&1 | grep -E "Качено|Traceback|Error|Квотата" | cut -c1-180
uv run --quiet python -c "
import json
p=json.load(open('plan_shorts.json',encoding='utf-8'))
for x in p: x['long_already_uploaded']=True
json.dump(p,open('plan_shorts.json','w',encoding='utf-8'),ensure_ascii=False,indent=1)
"
$UP "$Y" upload plan_shorts.json --dry-run 2>&1 | tail -3 | cut -c1-260
$UP "$Y" upload plan_shorts.json 2>&1 | grep -E "Качено|Traceback|Error|Квотата" | cut -c1-180
# 24.11 (Георги): след насрочване всичко ползвано → Кошчето (пропуска, ако нещо още не е качено)
(cd "$ZAEDIT_DIR/capcut-kit-main/tools" && PYTHONUTF8=1 uv run --quiet python cleanup_after_publish.py --all --apply 2>&1 | grep -v "^общо 0.0 GB")
