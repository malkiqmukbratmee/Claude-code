#!/bin/sh
# Проверка и качване на експортирано видео с кратък отчет (по-малко ходове на модела).
# finish_video.sh <папка в projects> "<име на експорта без .mp4>" [--publish]
# Проверява: дължина спрямо plan_build.json, паузи (silencedetect), шортовете от shorts.json; прави един контактен лист.
# С --publish качва (publish_video.sh) само ако всичко мине. Отчетът е в <проект>/finish_report.txt.
. "/c/Users/Ink/Desktop/za edit/capcut-kit-main/env.sh"
P="$ZAEDIT_DIR/projects/$1"; NAME="$2"; OUT="/c/Users/Ink/Downloads/01 Готови видеа"
R="$P/finish_report.txt"; : > "$R"; OK=1
say() { echo "$*"; echo "$*" >> "$R" 2>/dev/null; }
F="$OUT/$NAME.mp4"
if [ ! -f "$F" ]; then say "НЯМА $F"; exit 1; fi
DUR=$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$F")
WANT=$(cd "$P" && uv run --quiet python -c "import json;p=json.load(open('plan_build.json',encoding='utf-8'));print(max(x['end'] for x in p))")
SIL=$(ffmpeg -nostats -i "$F" -af silencedetect=n=-45dB:d=1.2 -f null - 2>&1 | grep -c silence_start)
say "дълго: $DUR s (план $WANT s), паузи $SIL"
uv run --quiet python -c "import sys;sys.exit(0 if abs($DUR-$WANT)<1.5 else 1)" || { say "ДЪЛЖИНАТА НЕ СЪВПАДА"; OK=0; }
[ "$SIL" = "0" ] || { say "ИМА ПАУЗИ"; OK=0; }
I=$(ffmpeg -hide_banner -nostats -i "$F" -vn -af ebur128 -f null - 2>&1 | grep -E "^ +I:" | tail -1 | awk '{print $2}')
say "сила на звука: $I LUFS"
awk -v i="$I" 'BEGIN{exit !(i>=-17 && i<=-12)}' || { say "ЗВУКЪТ Е ИЗВЪН НОРМАТА (-17..-12 LUFS): tools/loudness_fix.py"; OK=0; }
mkdir -p "$P/qa"
ffmpeg -v error -y -i "$F" -vf "fps=1/$(uv run --quiet python -c "print(max(5,int($DUR/16)))"),scale=360:-1,tile=4x4" -frames:v 1 "$P/qa/final_sheet.jpg"
say "лист: $P/qa/final_sheet.jpg"
if [ -f "$P/shorts.json" ]; then
  PREFIX="${NAME%% - *}"
  PYTHONIOENCODING=utf-8 uv run --quiet python -c "
import json
for s in json.load(open(r'$(cygpath -w "$P")/shorts.json',encoding='utf-8')): print(s['name'])" | tr -d '\r' | while IFS= read -r S; do
    SF="$OUT/$PREFIX - $S.mp4"
    if [ -f "$SF" ]; then
      D=$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$SF" < /dev/null); Q=$(ffmpeg -nostats -i "$SF" < /dev/null -af silencedetect=n=-45dB:d=1.2 -f null - 2>&1 | grep -c silence_start)
      say "шорт: $S $D s паузи $Q"
    else
      say "ЛИПСВА ШОРТ: $SF"; echo 0 > "$P/.finish_bad"
    fi
  done
  [ -f "$P/.finish_bad" ] && { OK=0; rm -f "$P/.finish_bad"; }
fi
if [ "$1" != "" ] && [ "$3" = "--publish" ] && [ $OK = 1 ]; then
  sh "$CAPCUT_KIT/tools/publish_video.sh" "$1" 2>&1 | grep -E "Качено|НЕ МИНА|Квотата|Traceback|Error|изречения|слот" | tee -a "$R"
elif [ "$3" = "--publish" ]; then
  say "НЕ Е КАЧЕНО: проверките не минаха"
fi
[ $OK = 1 ] && say "ПРОВЕРКИ: ОК" || exit 1
