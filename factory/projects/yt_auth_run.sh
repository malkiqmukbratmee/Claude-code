cd "/c/Users/Ink/Desktop/za edit/Claude-code/youtube-cloud" || exit 1
. ../../capcut-kit-main/env.sh >/dev/null 2>&1
export PYTHONUTF8=1 PYTHONIOENCODING=utf-8
uv run --quiet --with google-api-python-client --with google-auth --with cryptography==51.0.0 python yt_upload.py auth
