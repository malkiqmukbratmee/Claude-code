#!/bin/sh
# Usage: sh prep_voices.sh Folder1 Folder2 ...   (reads registry.tsv: Folder|page|channel|title|voice id|thumb)
# Downloads each voice, sets up the voice-cut project, runs whisper. One at a time.
cd "/c/Users/Ink/Desktop/za edit" || exit 1
. capcut-kit-main/env.sh >/dev/null 2>&1
Z="$ZAEDIT_DIR"; K="$CAPCUT_KIT"
for F in "$@"; do
  line=$(grep "^$F|" "$Z/projects/registry.tsv" | head -1)
  [ -z "$line" ] && { echo "$F: not in registry"; continue; }
  title=$(echo "$line" | cut -d'|' -f4 | sed -e 's#[/\\:*?"<>|]##g' -e 's/“//g' -e 's/”//g' -e 's/„//g')
  vid=$(echo "$line" | cut -d'|' -f5)
  P="$Z/projects/$F"
  if [ -f "$P/transcript/chunk.log" ] && tail -1 "$P/transcript/chunk.log" | grep -q '^words'; then echo "$F: already done"; continue; fi
  V="$Z/$title.mp3"
  curl -sSL --retry 3 "https://drive.usercontent.google.com/download?id=$vid&export=download&confirm=t" -o "$V.dl" || { echo "$F: download failed"; continue; }
  if ! file "$V.dl" | grep -qiE 'audio|mpeg|iso media|wave|ogg'; then echo "$F: not audio: $(file -b "$V.dl" | cut -c1-60)"; continue; fi
  mv "$V.dl" "$V"
  mkdir -p "$P" && cp -r "$K/pipeline/voice-cut/." "$P/" && cd "$P" && mkdir -p whisper chunks transcript qa
  ffmpeg -loglevel error -y -i "$V" -ar 16000 -ac 1 whisper/raw.wav && ffmpeg -loglevel error -y -i "$V" voice.wav
  dur=$(ffprobe -v error -show_entries format=duration -of csv=p=0 whisper/raw.wav)
  ./py.sh chunk_transcribe.py > transcript/chunk.log 2>transcript/chunk.err
  echo "$F: $(basename "$V") dur=$dur $(tail -1 transcript/chunk.log)"
  cd "$Z"
done
