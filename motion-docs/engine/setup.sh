#!/bin/bash
# Подготовка за motion-docs: шрифтовете Montserrat (4 тегла, с кирилица), ffmpeg, uv и python пакетите.
# Mac и Linux. Безопасно е да се пуска многократно.
set -u
log() { echo "[motion-docs] $*"; }
if [ "$(uname)" = "Darwin" ]; then FD="$HOME/Library/Fonts"; else FD="$HOME/.local/share/fonts"; fi
mkdir -p "$FD"
for w in Black ExtraBold Bold SemiBold; do
  [ -f "$FD/Montserrat-$w.ttf" ] || curl -sfL -o "$FD/Montserrat-$w.ttf" \
    "https://raw.githubusercontent.com/JulietaUla/Montserrat/master/fonts/ttf/Montserrat-$w.ttf" \
    && log "шрифт $w: ок" || log "шрифт $w: НЕ се свали"
done
command -v fc-cache >/dev/null && fc-cache -f >/dev/null 2>&1
command -v ffmpeg >/dev/null || { if [ "$(uname)" = "Darwin" ]; then brew install ffmpeg; else apt-get update -qq && apt-get install -y -qq ffmpeg; fi; }
command -v uv >/dev/null || curl -LsSf https://astral.sh/uv/install.sh | sh
export PATH="$HOME/.local/bin:$PATH"
uv run --quiet --with pillow --with numpy python -c "import PIL, numpy" && log "python пакети: ок" || log "python пакети: НЕ"
uv run --quiet --with pillow python "$(dirname "$0")/fonts.py"
exit 0
