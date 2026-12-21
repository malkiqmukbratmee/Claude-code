#!/bin/sh
# recycle.sh <path>... : send files/folders to the Recycle Bin (never a hard delete)
for p in "$@"; do
  [ -e "$p" ] || continue
  w=$(cygpath -w "$p" | sed "s/'/''/g")
  if [ -d "$p" ]; then m=DeleteDirectory; else m=DeleteFile; fi
  powershell -NoProfile -Command "Add-Type -AssemblyName Microsoft.VisualBasic; [Microsoft.VisualBasic.FileIO.FileSystem]::$m('$w','OnlyErrorDialogs','SendToRecycleBin')"
done
