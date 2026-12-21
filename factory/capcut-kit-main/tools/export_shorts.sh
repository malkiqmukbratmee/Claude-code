#!/bin/sh
# Строи шортовете от shorts.json и ги експортира един по един от CapCut.
# export_shorts.sh <проект> <дълго.mp4> <ПРЕФИКС>
. "/c/Users/Ink/Desktop/za edit/capcut-kit-main/env.sh"
P="$1"; LONG="$2"; PREFIX="$3"
cd "$CAPCUT_KIT" || exit 1
WP="$(cygpath -w "$P")"
uv run --quiet --with pillow --with numpy python tools/build_shorts.py "$WP" "$(cygpath -w "$LONG")" "$WP/shorts.json" || exit 1
uv run --quiet python -c "
import json,sys
for s in json.load(open(r'$WP/shorts.json',encoding='utf-8')): print(s['name'])
" | tr -d '\r' | while IFS= read -r NAME; do
  uv run --quiet --with pillow python tools/export_queue.py --once "$NAME" "$PREFIX - $NAME" --wait 120 < /dev/null 2>&1 | tail -1
done
