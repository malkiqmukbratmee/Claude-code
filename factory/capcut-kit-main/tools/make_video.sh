#!/bin/sh
# Чернова, дълго видео и шортове за готов проект (след етап C).
# make_video.sh <папка в projects> "<чернова>" "<име на експорта без .mp4>" <ПРЕФИКС за шортове>
. "/c/Users/Ink/Desktop/za edit/capcut-kit-main/env.sh"
P="$ZAEDIT_DIR/projects/$1"; DRAFT="$2"; NAME="$3"; PREFIX="$4"
KT="$(cygpath -w "$CAPCUT_KIT/tools")"
export PYTHONUTF8=1
cd "$P" || exit 1
# factory-lean: нищо не се рендира, докато гласът не е чист (шумове + повторения; STAGE-A). Блокира с код 3.
uv run --quiet --with numpy python "$KT\\render_gate.py" "$(cygpath -w "$P")" || { echo "make_video: рендерът е блокиран (глас не е чист)"; exit 3; }
# черновата в CapCut остава (за ръчни поправки и за резервния експорт)
uv run --quiet --with pillow --with numpy python "$KT\\build_slideshow.py" . "$DRAFT" "$(cygpath -w "$P/voice.wav")" --overwrite 2>&1 | tail -3
cd "$CAPCUT_KIT" || exit 1
LONG="/c/Users/Ink/Downloads/01 Готови видеа/$NAME.mp4"
# 25.11: дългото с ffmpeg на видеокартата (render_long.py, ~1–2 мин, без CapCut и без мишка); при грешка — CapCut
rm -f "$LONG"
if ! uv run --quiet --with pillow --with numpy python tools/render_long.py "$(cygpath -w "$P")" "$NAME" < /dev/null 2>&1 | tail -2 || [ ! -s "$LONG" ]; then
  echo "render_long не успя → експорт през CapCut"
  taskkill //F //IM CapCut.exe > /dev/null 2>&1; sleep 3; (cd tools && uv run --quiet python -c "import ccdraft as cc; cc.bump(\"$DRAFT\")")
  uv run --quiet --with pillow python tools/export_queue.py --once "$DRAFT" "$NAME" --wait 120 < /dev/null 2>&1 | tail -1
fi
# 24.11: шортовете с ffmpeg на видеокартата (9 s на шорт вместо 3,7 мин в CapCut, без мишка); при грешка — CapCut
if [ -f "$P/shorts.json" ]; then
  uv run --quiet --with pillow --with numpy python tools/render_shorts.py "$(cygpath -w "$P")" "$(cygpath -w "$LONG")" "$(cygpath -w "$P/shorts.json")" "$PREFIX" < /dev/null 2>&1 \
    || sh "$CAPCUT_KIT/tools/export_shorts.sh" "$P" "$LONG" "$PREFIX" 2>&1
fi
