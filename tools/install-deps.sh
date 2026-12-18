#!/bin/sh
# Installs everything OpenHuffDuff can use on macOS / Linux, skipping what's already there:
# WSJT-X (FT8/FT4/WSPR decoders), FFmpeg (MP3), speech to text (pip), local AI (tools/install-ai.sh).
# start.sh runs this once on first start. Options: --no-ai --no-speech
cd "$(dirname "$0")/.." || exit 1
PY=.venv/bin/python; [ -x "$PY" ] || PY=python3
NOAI=; NOSPEECH=
for a in "$@"; do case "$a" in --no-ai) NOAI=1;; --no-speech) NOSPEECH=1;; esac; done
pkg() {   # pkg <apt name> <brew name> <what>
  if command -v brew >/dev/null 2>&1; then brew install "$2" || brew install --cask "$2"
  elif command -v apt-get >/dev/null 2>&1; then sudo apt-get install -y "$1"
  elif command -v dnf >/dev/null 2>&1; then sudo dnf install -y "$1"
  else echo "  install $3 yourself (see docs/DEPENDENCIES.md)"; fi
}
echo "OpenHuffDuff: installing what's missing"
if command -v jt9 >/dev/null 2>&1 || [ -x /Applications/wsjtx.app/Contents/MacOS/jt9 ]; then echo "  WSJT-X decoders: already installed"
else echo "  installing WSJT-X (FT8, FT4 and WSPR decoders)..."; pkg wsjtx wsjtx "WSJT-X"; fi
if command -v ffmpeg >/dev/null 2>&1; then echo "  FFmpeg: already installed"; else echo "  installing FFmpeg..."; pkg ffmpeg ffmpeg FFmpeg; fi
if [ -z "$NOSPEECH" ]; then
  if "$PY" -c "import whisper" 2>/dev/null; then echo "  speech to text: already installed"
  else echo "  installing speech to text (large download)..."; "$PY" -m pip install -r requirements-speech.txt; fi
  if "$PY" -c "import resemblyzer" 2>/dev/null; then echo "  speaker recognition: already installed"
  else echo "  installing speaker recognition (Resemblyzer)..."; "$PY" -m pip install webrtcvad-wheels librosa && "$PY" -m pip install --no-deps resemblyzer; fi
fi
[ -z "$NOAI" ] && OHD_YES=1 sh tools/install-ai.sh
echo "Done. Run tools/install-deps.sh again any time to add what failed."
