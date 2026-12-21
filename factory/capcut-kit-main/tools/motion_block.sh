#!/bin/sh
# Рендер на един анимационен блок (етап M): motion_block.sh <проект> <блок, напр. b01>
# В projects/<проект>/motion/<блок>/ трябва да има gen.py (→ shots.json) или shots.json (meta.duration = дължината на блока).
# Прави: extract (клиповете, 1080p, лога изрязани с crop) → кадри през Chrome (1920) → <блок>.mp4 (nvenc, без звук) + <блок>.wav (тихи sfx).
. "/c/Users/Ink/Desktop/za edit/capcut-kit-main/env.sh"
SK="$HOME/.claude/skills/youtube-motion-intro/scripts"
P="$ZAEDIT_DIR/projects/$1"; B="$2"; D="$P/motion/$B"
cd "$D" || exit 1
python "$SK/ymi.py" new . > /dev/null  # 04.12: винаги пресния engine от новия скил
[ -f gen.py ] && { python "$SK/ymi.py" py gen.py || exit 1; }
python "$SK/ymi.py" py extract.py shots.json 1920 || exit 1
rm -rf out && python "$SK/ymi.py" render shots_r.json out 1920 || exit 1
DUR=$(python -c "import json;print(json.load(open('shots.json',encoding='utf-8'))['meta']['duration'])")
ffmpeg -v error -y -framerate 30 -i out/f_%05d.jpg -c:v h264_nvenc -preset p5 -cq 19 -pix_fmt yuv420p "../$B.mp4" || exit 1
uv run --quiet --with numpy python "$CAPCUT_KIT/tools/motion_sfx.py" out/sfx.json "$DUR" "../$B.wav" > /dev/null
cp out/sfx.json "../${B}_sfx.json" 2>/dev/null; rm -rf out frames/*/ 2>/dev/null
echo "$B: $DUR s → motion/$B.mp4"
