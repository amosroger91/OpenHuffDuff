#!/bin/sh
# OpenHuffDuff launcher for macOS / Linux: first run sets up .venv, every run starts the server and opens the page.
cd "$(dirname "$0")" || exit 1
if [ ! -x .venv/bin/python ]; then
  echo "Setting up OpenHuffDuff the first time, this takes a minute..."
  python3 -m venv .venv || { echo "Python 3 with venv is needed (https://www.python.org/downloads/)"; exit 1; }
  .venv/bin/python -m pip install --upgrade pip >/dev/null
  .venv/bin/python -m pip install -r requirements.txt || exit 1
fi
if [ ! -f .venv/deps-installed ]; then
  echo "Installing the decoders, speech to text and local AI. This runs once and can take a while..."
  sh tools/install-deps.sh
  echo done > .venv/deps-installed
fi
exec .venv/bin/python webui_server.py --open
