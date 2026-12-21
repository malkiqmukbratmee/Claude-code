#!/bin/sh
# make_video.sh WITHOUT the CapCut export fallback (it uses the mouse).
# mk.sh <project> "<draft>" "<export name>" <shorts prefix>
. "/c/Users/Ink/Desktop/za edit/capcut-kit-main/env.sh"
export PATH="$HOME/.youtube-motion-intro/venv/Scripts:$PATH"
P="$ZAEDIT_DIR/projects/$1"; DRAFT="$2"; NAME="$3"; PREFIX="$4"
KT="$(cygpath -w "$CAPCUT_KIT/tools")"
export PYTHONUTF8=1
cd "$P" || exit 1
uv run --quiet --with numpy python "$KT\\render_gate.py" "$(cygpath -w "$P")" || { echo "mk: render blocked (voice not clean)"; exit 3; }
uv run --quiet --with pillow --with numpy python "$KT\\build_slideshow.py" . "$DRAFT" "$(cygpath -w "$P/voice.wav")" --overwrite 2>&1 | tail -3
cd "$CAPCUT_KIT" || exit 1
LONG="/c/Users/Ink/Downloads/01 Готови видеа/$NAME.mp4"
rm -f "$LONG"
uv run --quiet --with pillow --with numpy python tools/render_long.py "$(cygpath -w "$P")" "$NAME" < /dev/null > "$P/qa/render_long.log" 2>&1
tail -6 "$P/qa/render_long.log"
[ -s "$LONG" ] || { echo "mk: render_long failed"; exit 1; }
if [ -f "$P/shorts.json" ]; then
  uv run --quiet --with pillow --with numpy python tools/render_shorts.py "$(cygpath -w "$P")" "$(cygpath -w "$LONG")" "$(cygpath -w "$P/shorts.json")" "$PREFIX" < /dev/null > "$P/qa/render_shorts.log" 2>&1 || { tail -8 "$P/qa/render_shorts.log"; exit 1; }
  tail -6 "$P/qa/render_shorts.log"
fi
