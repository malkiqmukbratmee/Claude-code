#!/usr/bin/env bash
# One factory round that costs no Claude tokens when there is nothing to do.
# Run it from Windows Task Scheduler (Git Bash) or cron every 30 minutes, instead of a cron
# inside a long Claude session.
#
#   factory_round.sh            check Notion; start ONE fresh Claude worker if there is work
#   factory_round.sh check      only print what would be done (exit 0 work / 1 nothing / 2 error)
#
# Settings (env, or factory-lean/round.env next to this script):
#   FACTORY_DIR      the factory folder ("za edit"); the worker runs there
#   FACTORY_LOCK     lock file of a running worker (default $FACTORY_DIR/projects/factory.lock)
#   FACTORY_LOCK_MAX hours after which a lock counts as stale (default 8)
#   FACTORY_CLAUDE   the command that starts a fresh headless worker; it gets the prompt on stdin.
#                    e.g.  claude -p --model opus --permission-mode bypassPermissions
#   PYTHON           python to use (default: python, else python3)
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
[ -f "$HERE/round.env" ] && . "$HERE/round.env"
FACTORY_DIR="${FACTORY_DIR:-$HOME/Desktop/za edit}"
FACTORY_LOCK="${FACTORY_LOCK:-$FACTORY_DIR/projects/factory.lock}"
FACTORY_LOCK_MAX="${FACTORY_LOCK_MAX:-8}"
PY="${PYTHON:-$(command -v python || command -v python3)}"
LOG="$FACTORY_DIR/projects/round.log"
mkdir -p "$(dirname "$LOG")"
say() { echo "$(date '+%F %T') $*" >> "$LOG"; }

# 1. a worker is still busy → nothing to do this round (no Notion call, no tokens)
if [ "${1:-}" != check ] && [ -f "$FACTORY_LOCK" ]; then
  age_h=$(( ( $(date +%s) - $(date -r "$FACTORY_LOCK" +%s) ) / 3600 ))
  if [ "$age_h" -lt "$FACTORY_LOCK_MAX" ]; then say "busy (lock ${age_h}h)"; exit 0; fi
  say "stale lock (${age_h}h), removing"; rm -f "$FACTORY_LOCK"
fi

# 2. Notion, without Claude
WORK="$(mktemp)"
"$PY" "$HERE/notion_check.py" --config "$HERE/config.json" > "$WORK" 2>>"$LOG"
rc=$?
if [ "${1:-}" = check ]; then cat "$WORK"; rm -f "$WORK"; exit $rc; fi
if [ $rc -eq 1 ]; then say "nothing new"; rm -f "$WORK"; exit 0; fi
if [ $rc -ne 0 ]; then say "notion_check failed (rc=$rc)"; rm -f "$WORK"; exit 1; fi
if [ -z "${FACTORY_CLAUDE:-}" ]; then
  cp "$WORK" "$FACTORY_DIR/projects/pending_work.json"; rm -f "$WORK"
  say "work found, FACTORY_CLAUDE not set: wrote projects/pending_work.json"; exit 0
fi

# 3. one item per worker (one video at a time): the first thumb_ready, else the oldest new voice
ITEM="$("$PY" - "$WORK" <<'EOF'
import json, sys
w = json.load(open(sys.argv[1], encoding="utf-8"))
it = (w.get("thumb_ready") or []) + (w.get("new_voice") or [])
kind = "thumb_ready" if w.get("thumb_ready") else "new_voice"
print(json.dumps({"kind": kind, **it[0]}, ensure_ascii=False))
EOF
)"
rm -f "$WORK"
PAGE="$(printf '%s' "$ITEM" | "$PY" -c 'import json,sys; print(json.load(sys.stdin)["page_id"])')"
"$PY" "$HERE/notion_check.py" --config "$HERE/config.json" --ack "$PAGE" 2>>"$LOG"
date '+%F %T' > "$FACTORY_LOCK"
say "start worker: $ITEM"

# 4. a fresh Claude session with a short brief: small context instead of the 340k one
cd "$FACTORY_DIR" || exit 1
{ cat "$HERE/WORKER-BRIEF.md"; echo; echo "WORK ITEM:"; echo "$ITEM"; } \
  | $FACTORY_CLAUDE >> "$FACTORY_DIR/projects/worker-$(date +%Y%m%d-%H%M).log" 2>&1
wrc=$?
rm -f "$FACTORY_LOCK"
say "worker finished rc=$wrc"
exit 0
