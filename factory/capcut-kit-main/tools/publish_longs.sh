#!/bin/sh
# publish_longs.sh <папка> [<папка> ...]: качва само дългите видеа (plan_long.json); ЗАКОН: само с тъмбнейл от Notion (yt_upload проверява).
# Шортовете после с publish_shorts (виж publish_video.sh), когато квотата на канала позволи.
. "/c/Users/Ink/Desktop/za edit/capcut-kit-main/env.sh"
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
Y="$(cygpath -w "$ZAEDIT_DIR/Claude-code/youtube-cloud/yt_upload.py")"
UP="uv run --quiet --with google-api-python-client --with google-auth --with cryptography==51.0.0 --with tzdata python"
for D in "$@"; do
  cd "$ZAEDIT_DIR/projects/$D" || continue
  if $UP "$Y" upload plan_long.json --dry-run 2>&1 | tail -1 | grep -q "всичко е наред"; then
    echo "== $D: $($UP "$Y" upload plan_long.json 2>&1 | grep -E "Качено|Traceback|Error|Квотата" | cut -c1-200 | tr '\n' ' ')"
  else
    echo "== $D: ПРОБНОТО НЕ МИНА: $($UP "$Y" upload plan_long.json --dry-run 2>&1 | tail -3 | cut -c1-250 | tr '\n' ' ')"
  fi
done
# 24.11 (Георги): след насрочване всичко ползвано → Кошчето (пропуска, ако нещо още не е качено)
(cd "$ZAEDIT_DIR/capcut-kit-main/tools" && PYTHONUTF8=1 uv run --quiet python cleanup_after_publish.py --all --apply 2>&1 | grep -v "^общо 0.0 GB")
