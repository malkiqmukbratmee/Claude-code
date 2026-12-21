#!/bin/sh
# render_par.sh <shots_r.json> <outdir> <width> [workers=8] [extra render_par.js args, e.g. --mp4 --times "1,2"]
#   Same output as the skill's render.js (outdir/f_%05d.jpg + sfx.json), N parallel headless Chromes (CPU, no GPU).
. "/c/Users/Ink/Desktop/za edit/capcut-kit-main/env.sh"
[ $# -ge 3 ] || { sed -n 2,3p "$0"; exit 1; }
S="$1"; O="$2"; W="$3"; N="${4:-8}"; shift 3; [ $# -gt 0 ] && shift
exec node "$(dirname "$0")/render_par.js" "$S" "$O" "$W" "$N" "$@"
