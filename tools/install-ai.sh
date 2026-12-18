#!/bin/sh
# Sets up the optional local AI for OpenHuffDuff's "What is it?" button on macOS and Linux.
#   1. installs Ollama (https://ollama.com), the free local model runner, if it is missing
#   2. makes sure it is running
#   3. downloads a model sized for this computer (or the one you name: ./tools/install-ai.sh qwen3.5:9b)
# Nothing about you or your radio is sent anywhere; the model runs on this computer.
set -e
MODEL="$1"
up() { curl -s -m 3 http://127.0.0.1:11434/api/tags >/dev/null 2>&1; }

echo "OpenHuffDuff local AI setup"
if ! command -v ollama >/dev/null 2>&1; then
  echo "Ollama is not installed. It is a free, open-source program that runs AI models locally."
  if [ -n "$OHD_YES" ]; then a=y; else printf "Install Ollama now? [Y/n] "; read -r a; fi
  case "$a" in [Nn]*) echo "Skipped. Get it later from https://ollama.com/download"; exit 1;; esac
  case "$(uname -s)" in
    Darwin)
      if command -v brew >/dev/null 2>&1; then brew install ollama
      else echo "Download the Mac app from https://ollama.com/download, open it once, then run this again."; exit 1; fi ;;
    *)
      # Ollama's official Linux installer
      curl -fsSL https://ollama.com/install.sh | sh ;;
  esac
fi
echo "Ollama: $(command -v ollama)"

if ! up; then
  echo "Starting Ollama..."
  (ollama serve >/dev/null 2>&1 &)
  i=0; while [ $i -lt 30 ] && ! up; do sleep 1; i=$((i+1)); done
  up || { echo "Ollama didn't start. Run 'ollama serve' in another terminal, then run this again."; exit 1; }
fi

if [ -z "$MODEL" ]; then
  VRAM=0
  if command -v nvidia-smi >/dev/null 2>&1; then
    VRAM=$(nvidia-smi --query-gpu=memory.total --format=csv,noheader,nounits | head -1)
    VRAM=$((VRAM / 1024))
  elif [ "$(uname -s)" = Darwin ]; then
    VRAM=$(( $(sysctl -n hw.memsize) / 1073741824 / 2 ))   # Apple silicon shares memory with the GPU
  fi
  if [ "$VRAM" -ge 4 ]; then MODEL=qwen3.5:4b; else MODEL=qwen3.5:2b; fi
  echo "Graphics memory: ${VRAM} GB, so using $MODEL"
fi
echo "Downloading $MODEL (a few GB the first time)..."
ollama pull "$MODEL"
echo
echo "Done. Press '? What is it' in OpenHuffDuff (reload the page if it is open)."
case "$MODEL" in qwen3.5:4b|qwen3.5:2b) ;; *) echo "To make OpenHuffDuff use $MODEL: export OHD_AI_MODEL=$MODEL before starting it.";; esac
