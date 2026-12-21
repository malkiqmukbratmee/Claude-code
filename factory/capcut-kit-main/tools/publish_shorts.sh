#!/bin/sh
# publish_shorts.sh <папка> [...]: качва само шортовете (plan_shorts.json) на видео, чието дълго вече е качено.
. "/c/Users/Ink/Desktop/za edit/capcut-kit-main/env.sh"
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
Y="$(cygpath -w "$ZAEDIT_DIR/Claude-code/youtube-cloud/yt_upload.py")"
UP="uv run --quiet --with google-api-python-client --with google-auth --with cryptography==51.0.0 --with tzdata python"
for D in "$@"; do
  cd "$ZAEDIT_DIR/projects/$D" || continue
  [ -f plan_shorts.json ] || { echo "== $D: няма шортове"; continue; }
  uv run --quiet python -c "
import json
p=json.load(open('plan_shorts.json',encoding='utf-8'))
for x in p: x['long_already_uploaded']=True
json.dump(p,open('plan_shorts.json','w',encoding='utf-8'),ensure_ascii=False,indent=1)
"
  echo "== $D: $($UP "$Y" upload plan_shorts.json 2>&1 | grep -E "Качено|Traceback|Error|Квотата|НЕ МИНА" | cut -c1-120 | tr '\n' ' ')"
done
# 24.11 (Георги): след насрочване всичко ползвано → Кошчето (пропуска, ако нещо още не е качено)
(cd "$ZAEDIT_DIR/capcut-kit-main/tools" && PYTHONUTF8=1 uv run --quiet python cleanup_after_publish.py --all --apply 2>&1 | grep -v "^общо 0.0 GB")
