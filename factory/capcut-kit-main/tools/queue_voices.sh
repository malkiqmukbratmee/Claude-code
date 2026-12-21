#!/bin/sh
# Сваля войс и тъмбнейл за всяко видео и транскрибира едно след друго.
# queue_voices.sh <файл със списък>: редове "Папка|ID на войса|ID на тъмбнейла"
. "/c/Users/Ink/Desktop/za edit/capcut-kit-main/env.sh"
LIST="$1"
tr -d '\r' < "$LIST" | while IFS='|' read -r NAME VOICE THUMB; do
  [ -z "$NAME" ] && continue
  P="$ZAEDIT_DIR/projects/$NAME"
  mkdir -p "$P/whisper" "$P/chunks" "$P/transcript" "$P/qa"
  cp -r "$CAPCUT_KIT/pipeline/voice-cut/." "$P/"
  cd "$P" || exit 1
  [ -f thumb.png ] || [ "$THUMB" = NONE ] || curl -sL "https://drive.usercontent.google.com/download?id=$THUMB&export=download&confirm=t" -o thumb.png
  # Сваляне с проверка: понякога Drive прекъсва и файлът остава непълен (Марто, Пеевски).
  URL="https://drive.usercontent.google.com/download?id=$VOICE&export=download&confirm=t"
  if [ ! -f voice.wav ]; then
    WANT=$(curl -sIL "$URL" | tr -d '\r' | grep -i '^content-length:' | tail -1 | awk '{print $2}')
    for TRY in 1 2 3 4; do
      curl -sL --retry 3 "$URL" -o voice.wav
      GOT=$(stat -c %s voice.wav)
      # 27.11: без файл или с празен WANT (HEAD-ът не отговорил) не спираме — пробваме пак
      [ -n "$GOT" ] && [ "$GOT" -gt 100000 ] && { [ -z "$WANT" ] || [ "$GOT" = "$WANT" ]; } && break
      sleep 5
      echo "=== $NAME непълно сваляне $GOT от $WANT, пак"
    done
  fi
  ffprobe -v error -show_entries format=duration -of csv=p=0 voice.wav </dev/null > transcript/voice_duration.txt
  ffmpeg -nostdin -v error -y -i voice.wav -ar 16000 -ac 1 whisper/raw.wav
  echo "=== $NAME $(cat transcript/voice_duration.txt)"
  # 24.11: RAM проверка преди whisper — под 4 GB свободни чакаме (ram_watch.ps1 пише лога)
  while :; do
    FREE=$(powershell -NoProfile -Command "[math]::Round((Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory/1MB,1)" | tr -d '\r' | tr ',' '.')
    awk "BEGIN{exit !($FREE >= 4)}" && break
    echo "=== $NAME чака RAM: свободни $FREE GB"; sleep 60
  done
  ./py.sh chunk_transcribe.py > transcript/chunk.log 2>&1 </dev/null
  echo "=== $NAME done: $(tail -1 transcript/chunk.log | cut -c1-40)"
done
