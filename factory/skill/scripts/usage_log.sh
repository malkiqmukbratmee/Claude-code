#!/bin/sh
# Добавя един ред в projects/usage_log.tsv:  ДД.ММ ЧЧ:ММ<TAB>какво<TAB>start|end|<бележка><TAB>седмичен %
#   sh "$HOME/.claude/skills/video-factory/scripts/usage_log.sh" "A NaiSilnaPartia (opus)" start 81
#   sh "$HOME/.claude/skills/video-factory/scripts/usage_log.sh" round "81 (cap 90); B X running" ""
# Процентът е седмичният % от get_usage (mcp__ccd_session_mgmt__get_usage) точно преди стъпката.
# USAGE_LOG=<файл> пише другаде (за проба).
F="${USAGE_LOG:-/c/Users/Ink/Desktop/za edit/projects/usage_log.tsv}"
printf '%s\t%s\t%s\t%s\n' "$(date +'%d.%m %H:%M')" "$1" "$2" "$3" >> "$F"
tail -1 "$F"
