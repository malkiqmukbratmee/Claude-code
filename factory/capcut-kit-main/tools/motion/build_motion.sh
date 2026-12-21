#!/bin/sh
# build_motion.sh <Project> <start> <end> [scenes.txt] [workers]
#   scenes.txt (absolute cut-timeline times) -> motion/m<start>_<end>.mp4 (+ .wav) -> motion/segments.json
#   without scenes.txt: photo_anim.py makes it from plan_build.json (every photo animated on its own slot).
#   The subscribe span (plan_build.json) is never rendered: the block is split into pieces around it.
#   env: HIST=<history tsv> (default projects/motion_history.tsv), CARDS=anim|keep (photo_anim), SEED=N
. "/c/Users/Ink/Desktop/za edit/capcut-kit-main/env.sh"
M="$CAPCUT_KIT/tools/motion"; SK="$HOME/.claude/skills/youtube-motion-intro/scripts"
P="$ZAEDIT_DIR/projects/$1"; A="$2"; E="$3"; SC="$4"; NW="${5:-8}"
HIST="${HIST:-$ZAEDIT_DIR/projects/motion_history.tsv}"
UVP() { uv run --quiet --with pillow --with numpy --with "opencv-python-headless<5" python "$@"; }
[ -d "$P" ] || { echo "no project $P"; exit 1; }
NAME=$(python -c "print('m%04d_%04d' % (round(float('$A')*10), round(float('$E')*10)))")
B="$P/motion/$NAME"; mkdir -p "$B"; T0=$(date +%s)
if [ -n "$SC" ]; then cp "$SC" "$B/scenes.txt"
else UVP "$M/photo_anim.py" "$P" "$A" "$E" --cards "${CARDS:-anim}" ${SEED:+--seed $SEED} -o "$B/scenes.txt" || exit 1; fi
python "$SK/ymi.py" new "$B" > /dev/null
SKIP=$(python -c "
import json, sys; p=json.load(open(sys.argv[1],encoding='utf-8')); a, e = float(sys.argv[2]), float(sys.argv[3])
print(','.join(f\"{x['start']:.3f}-{x['end']:.3f}\" for x in p if x['kind']=='subscribe' and x['end']>a and x['start']<e))" "$P/plan_build.json" "$A" "$E") || exit 1
echo "skip: $SKIP"
UVP "$M/compact.py" "$B/scenes.txt" "$B" --words "$P/timeline_words.json" --project "$P" --history "$HIST" \
    --skip "$SKIP" --name "$NAME" ${SEED:+--seed $SEED} || exit 1
cd "$B" || exit 1
python "$SK/ymi.py" py extract.py shots.json 1920 > /dev/null || exit 1
[ -d out ] && "$M/recycle.sh" out
node "$M/render_par.js" shots_r.json out 1920 "$NW" --mp4 || exit 1
UVP "$M/finish_block.py" "$B" "$P" || exit 1
UVP "$M/compact.py" --log "$P" --history "$HIST" > /dev/null
"$M/recycle.sh" out frames
echo "$NAME: $A-$E s done in $(( $(date +%s) - T0 )) s"
