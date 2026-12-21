#!/bin/sh
# Качване 13.11 по реда; спира при квота.
. "/c/Users/Ink/Desktop/za edit/capcut-kit-main/env.sh"
cd "$ZAEDIT_DIR"
L="$ZAEDIT_DIR/projects/upload_13.log"
Y="$(cygpath -w "$ZAEDIT_DIR/Claude-code/youtube-cloud/yt_upload.py")"
UP="uv run --quiet --with google-api-python-client --with google-auth python"
one() {
  echo "=== $1" >> "$L"
  sh capcut-kit-main/tools/finish_video.sh "$1" "$2" --publish > /dev/null 2>&1
  tail -12 "projects/$1/finish_report.txt" >> "$L"
  if grep -q "Квотата\|quotaExceeded\|uploadLimitExceeded" "projects/$1/finish_report.txt"; then echo "STOP: квота" >> "$L"; exit 2; fi
}
one SashoRoman "ЧАЛГА - ИСТИНАТА ЗА САШО РОМАН"
echo "=== MrazeniMarki шорт 4-5" >> "$L"
(cd projects/MrazeniMarki && $UP "$Y" upload plan_shorts.pending.json 2>&1 | grep -E "Качено|Traceback|Error|Квотата" | cut -c1-180) >> "$L"
grep -q "Квотата" "$L" && { echo "STOP: квота" >> "$L"; exit 2; }
one SofiMarinova "ЧАЛГА - ИСТИНАТА ЗА СОФИ МАРИНОВА"
one Dvigateli "КОЛИ - НАЙ-ИЗВЕСТНИТЕ АВТОМОБИЛНИ ДВИГАТЕЛИ"
one NaiKarani "КОЛИ - НАЙ-КАРАНИТЕ КОЛИ В БЪЛГАРИЯ"
one PopfolkProvali "ЧАЛГА - НАЙ-ГОЛЕМИТЕ ПРОВАЛИ НА ПОПФОЛК ИЗПЪЛНИТЕЛИ"
one BMW "КОЛИ - НАЙ-ИЗВЕСТНИТЕ МОДЕЛИ БМВ"
one Malina "ЧАЛГА - ИСТИНАТА ЗА МАЛИНА"
one BotevPlovdiv "БГ ФУТБОЛ - ИСТОРИЯТА НА БОТЕВ ПЛОВДИВ"
one Krusharski "БГ ФУТБОЛ - ИСТИНАТА ЗА ЕРАТА НА ХРИСТО КРУШАРСКИ В ЛОКОМОТИВ ПЛОВДИВ"
one FutbolBiznes "БГ ФУТБОЛ - КАК БЪЛГАРСКИЯТ ФУТБОЛ СЕ ПРЕВЪРНА В БИЗНЕС ЗА МИЛИОНИ"
one Bozhkov "ПОЛИТИКА - ИСТИНАТА ЗА ВАСИЛ БОЖКОВ"
one BozhkovBorisov "ПОЛИТИКА - ИСТИНАТА ЗА ВОЙНАТА МЕЖДУ БОЖКОВ И БОЙКО БОРИСОВ"
one Zhivkov "ПОЛИТИКА - ИСТИНАТА ЗА ТОДОР ЖИВКОВ"
echo "ALL DONE" >> "$L"
