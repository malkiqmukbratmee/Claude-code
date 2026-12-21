#!/bin/sh
# whisper: mlx на Mac с Apple Silicon; на Windows faster-whisper на видеокартата (24.11, ~6x по-бързо от процесора).
# YTF_WHISPER=mlx|faster|openai налага единия; YTF_WHISPER_DEVICE=cpu забранява видеокартата.
if [ -z "$YTF_WHISPER" ]; then
  if [ "$(uname -s)" = Darwin ] && [ "$(uname -m)" = arm64 ]; then YTF_WHISPER=mlx; else YTF_WHISPER=faster; fi
fi
export YTF_WHISPER PYTHONUTF8=1 PYTHONIOENCODING=utf-8
case "$YTF_WHISPER" in
  faster) exec uv run --quiet --with faster-whisper --with nvidia-cublas-cu12 --with "nvidia-cudnn-cu12==9.*" --with numpy python "$@" ;;
  dml)    export PYTHONPATH="$LOCALAPPDATA/ytf_dml"; exec "$APPDATA/uv/python/cpython-3.12.13-windows-x86_64-none/python.exe" "$@" ;;  # 25.11: видеокартата през DirectML (минава Smart App Control)
  hf)     exec uv run --quiet --with transformers --with "torch==2.14.1" --with numpy python "$@" ;;
  *)      exec uv run --quiet --with "$YTF_WHISPER-whisper" --with "torch==2.14.1" --with numpy python "$@" ;;
esac
