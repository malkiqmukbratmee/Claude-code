#!/bin/sh
# Syncs the factory PROCESS (skill, briefs, tools, scripts; no data, no keys) to GitHub: malkiqmukbratmee/Claude-code, folder factory/
Z="/c/Users/Ink/Desktop/za edit"; R="$Z/factory-sync-repo"; SK="$HOME/.claude/skills/video-factory"
[ -d "$R/.git" ] || git clone -q https://github.com/malkiqmukbratmee/Claude-code.git "$R" || exit 1
cd "$R" && git pull -q --rebase 2>/dev/null
F="$R/factory"; rm -rf "$F"; mkdir -p "$F/skill" "$F/capcut-kit-main" "$F/factory-lean" "$F/projects"
cp -r "$SK/." "$F/skill/"
for x in "$Z"/capcut-kit-main/*.md "$Z"/capcut-kit-main/env.sh; do cp "$x" "$F/capcut-kit-main/"; done
for d in tools pipeline; do [ -d "$Z/capcut-kit-main/$d" ] && cp -r "$Z/capcut-kit-main/$d" "$F/capcut-kit-main/$d"; done
cp -r "$Z"/factory-lean/. "$F/factory-lean/"; rm -f "$F/factory-lean/config.json"
for x in "$Z"/projects/*.py "$Z"/projects/*.sh "$Z"/projects/*brief*.md "$Z"/projects/FACTORY-MECHANISM.md "$Z"/projects/ROUND_PROMPT.md "$Z"/projects/notion_channels.md "$Z"/projects/notion_scan_howto.md; do [ -f "$x" ] && cp "$x" "$F/projects/"; done
cp "$Z/CLAUDE.md" "$Z/ЗАПОЧНИ ОТТУК.md" "$F/" 2>/dev/null
find "$F" \( -name '*.bak*' -o -name '__pycache__' -o -name '*.pyc' -o -name '*.mp4' -o -name '*.mp3' -o -name '*.wav' -o -name '*.json.key' -o -name 'tokens*' -o -name '*.pem' \) -prune -exec rm -rf {} + 2>/dev/null
find "$F" -type f -size +2M -delete
# secret guard: refuse to push if anything looks like a key
if grep -rIlE "AIza[0-9A-Za-z_-]{30}|ya29\.[0-9A-Za-z_-]{20}|ntn_[A-Za-z0-9]{20}|secret_[A-Za-z0-9]{30}|-----BEGIN [A-Z ]*PRIVATE KEY|1//0[0-9A-Za-z_-]{30}" "$F" >/dev/null 2>&1; then echo "SECRET FOUND - not pushing"; exit 2; fi
git add -A factory && git diff --cached --quiet && { echo "no changes"; exit 0; }
git commit -q -m "factory sync $(date '+%d.%m %H:%M')" && git push -q origin HEAD && echo pushed
