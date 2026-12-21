#!/bin/sh
# САМО ЧЕТЕНЕ. Кратка снимка на фабриката за СТАРТ и за всеки обход (≈40 реда, евтино за контекста).
#   sh "$HOME/.claude/skills/video-factory/scripts/state.sh"
# Показва: последното предаване (handoff), последните редове на usage_log.tsv, какво чака Георги,
# състоянието на всяко видео от registry.tsv (factory_status.py през state_rows.py, с флагове за дубли/пропуски), агентски маркери, опашката за GPU,
# RAM (свежест на ram_log.csv) и свободното място на C:.
cd "/c/Users/Ink/Desktop/za edit/projects" || exit 1
. ../capcut-kit-main/env.sh >/dev/null 2>&1
export PYTHONUTF8=1 PYTHONIOENCODING=utf-8
H=$(ls -t handoff_*.md 2>/dev/null | head -1)
echo "== предаване: $H"; [ -n "$H" ] && head -25 "$H"
echo "== usage_log.tsv (последни 5; тавани от друг акаунт/седмица НЕ важат — SKILL раздел 4)"; tail -5 usage_log.tsv
echo "== последен „ден старт“: $(grep 'ден старт' usage_log.tsv | tail -1 | tr '\t' ' ')"
echo "== чака Георги (waiting_georgi.txt)"; cat waiting_georgi.txt 2>/dev/null | cut -c1-200
echo "== HOLD в registry.tsv"; grep -c '^# HOLD' registry.tsv
echo "== видеата от registry.tsv: Папка|стъпка|канал|тъмб  (done/waiting още в registry = довърши и махни реда)"
uv run --quiet python "$HOME/.claude/skills/video-factory/scripts/state_rows.py" 2>&1
echo "== агентски маркери qa/.agent_* (от стара сесия или по-стари от 3 ч = мъртви)"
ls -l --time-style=+%d.%m_%H:%M */qa/.agent_* 2>/dev/null | awk '{print $6, $7}'
echo "== незавършени качвания (*.pending.json)"; ls */plan_*.pending.json 2>/dev/null || echo "няма"
echo "== GPU опашка (последни 4)"; uv run --quiet python ../factory-lean/jobq.py status 2>&1 | tail -4
echo "== RAM: последен ред на ram_log.csv (трябва да е от последните минути)"; tail -1 ram_log.csv
echo "== диск C:"; df -h /c | tail -1
