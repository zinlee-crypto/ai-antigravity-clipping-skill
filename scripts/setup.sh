#!/usr/bin/env bash
# First-use setup for the clipping skill. Prints "All set" when ready.
# Packages go into a venv at ~/.antigravity-clipping/venv (scripts/py uses it
# first), so system Python rules (PEP 668) cannot block the install.
set -u
FAIL=0
VENV="$HOME/.antigravity-clipping/venv"

echo "== Python =="
if command -v python3 >/dev/null 2>&1; then
  python3 -c 'import sys; assert sys.version_info >= (3,10), sys.version' \
    && echo "python3 OK: $(python3 --version)" \
    || { echo "python3 is too old, need 3.10+"; FAIL=1; }
else
  echo "python3 MISSING - install Python 3.10+ from python.org or your package manager"
  FAIL=1
fi

echo "== ffmpeg / ffprobe (with libass for captions) =="
if command -v ffmpeg >/dev/null 2>&1; then
  if ffmpeg -hide_banner -version 2>/dev/null | head -1 | grep -q "libass"; then
    echo "ffmpeg OK (libass found)"
  else
    ffmpeg -hide_banner -filters 2>/dev/null | grep -q " ass " \
      && echo "ffmpeg OK (ass filter found)" \
      || echo "WARNING: ffmpeg found but libass/ass filter not detected - captions may fail. On Debian/Ubuntu the stock ffmpeg package includes it."
  fi
else
  echo "ffmpeg MISSING - Windows: winget install ffmpeg | macOS: brew install ffmpeg | Debian/Ubuntu: sudo apt install ffmpeg"
  FAIL=1
fi
command -v ffprobe >/dev/null 2>&1 || { echo "ffprobe MISSING (comes with ffmpeg)"; FAIL=1; }

echo "== Skill venv (Pillow + yt-dlp) =="
PY="python3"
if python3 -m venv "$VENV" >/dev/null 2>&1 && [ -x "$VENV/bin/python" ]; then
  PY="$VENV/bin/python"
  echo "venv OK: $VENV"
else
  echo "venv not available, falling back to system python3 with pip --user"
fi
pip_install() {
  # pip_install <import-name> <package>
  if "$PY" -c "import $1" >/dev/null 2>&1; then
    echo "$2 OK"
  else
    echo "Installing $2..."
    "$PY" -m pip install -q "$2" \
      || "$PY" -m pip install -q --user --break-system-packages "$2" \
      || "$PY" -m pip install -q --user "$2" \
      || { echo "FAILED to install $2"; return 1; }
  fi
}
pip_install PIL pillow || FAIL=1
pip_install yt_dlp yt-dlp || echo "WARNING: yt-dlp install failed - link downloads will not work until it is installed (pip install yt-dlp), local files still work."

echo "== Transcription (optional, one route is enough) =="
if "$PY" -c 'import faster_whisper' >/dev/null 2>&1 || python3 -c 'import faster_whisper' >/dev/null 2>&1; then
  echo "faster-whisper OK (local, free, private route available)"
elif [ "${INSTALL_WHISPER:-0}" = "1" ]; then
  echo "Installing faster-whisper (downloads a model on first use)..."
  pip_install faster_whisper faster-whisper || echo "faster-whisper install failed - you can still use --from captions.srt or a GROQ_API_KEY / OPENAI_API_KEY"
else
  echo "faster-whisper not installed (optional). For free local transcription run: INSTALL_WHISPER=1 bash scripts/setup.sh"
  echo "Other routes: subtitles from the link itself (fetch.py saves them), --from an existing .srt/.vtt, or set GROQ_API_KEY / OPENAI_API_KEY."
fi

if [ "$FAIL" = "0" ]; then
  echo "All set"
else
  echo "Setup incomplete - fix the MISSING items above and run again."
  exit 1
fi
