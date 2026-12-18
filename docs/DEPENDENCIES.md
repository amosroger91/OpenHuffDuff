# OpenHuffDuff dependencies

Everything OpenHuffDuff needs, what each piece is for, and how to install it. Only the first table is
required; every optional part switches itself off cleanly when it is missing, and the page says what is
missing where it matters.

## Required

| What | Why | Install |
|---|---|---|
| Python 3.10+ | runs everything | [python.org](https://www.python.org/downloads/) (Windows: tick "Add to PATH") |
| numpy, scipy, matplotlib | signal processing, Locate, maps | `pip install -r requirements.txt` (the launchers do this for you) |
| A web browser | the user interface | any current Chrome, Edge, Firefox, Brave or Safari |
| Internet access | the receivers themselves, plus the data below | — |

`OpenHuffDuff.bat` (Windows) and `start.sh` (macOS/Linux) create a private `.venv`, install the required
packages on first run, then start the server and open the page.

## Optional

| Feature | Needs | Install | Size |
|---|---|---|---|
| **What is it?** (AI verdict) | [Ollama](https://ollama.com) + a small model | `tools\install-ai.ps1` (Windows) / `tools/install-ai.sh` (macOS/Linux) | Ollama ~1 GB, model 1.5–3.5 GB |
| Speech-to-text and translation | Whisper (openai-whisper, faster-whisper) | `pip install -r requirements-speech.txt` | ~2–4 GB with PyTorch |
| Telling speakers apart in the Transcript book | [Resemblyzer](https://github.com/resemble-ai/Resemblyzer) (Apache-2.0; model included, runs on the CPU, ~20 ms a line) | `pip install webrtcvad-wheels librosa` then `pip install --no-deps resemblyzer` | ~20 MB |
| Fast speech on NVIDIA cards | CUDA 12 cuBLAS (`nvidia-cublas-cu12`, in the same file) | as above | ~500 MB |
| MP3 recording | [ffmpeg](https://ffmpeg.org/download.html) on the PATH | Windows: `winget install Gyan.FFmpeg`; macOS: `brew install ffmpeg`; Linux: your package manager | ~100 MB |
| FT8, FT4 and WSPR decoding | [WSJT-X](https://wsjt.sourceforge.io/) (its `jt9` and `wsprd` programs) | Windows: `winget install JoeTaylor.WSJT-X`; macOS: `brew install --cask wsjtx`; Linux: `apt install wsjtx` | ~100 MB |

**All of the above install automatically** the first time you run `OpenHuffDuff.bat` or `start.sh`, through `tools/install-deps.ps1` / `tools/install-deps.sh` (each skips what's already there; options `-NoAI -NoSpeech` / `--no-ai --no-speech`). Run it again any time to add what failed.

### The local AI ("What is it?")

The button works without any AI: it still gathers the schedule, band plan, decoded text, callsigns and web
results and shows a rule-based verdict. With Ollama it adds a written verdict, confidence and reasoning.

- **Runner:** [Ollama](https://ollama.com), free and open source (MIT). It runs the model on your graphics
  card if it has one, otherwise on the processor.
- **Model:** chosen by `tools/install-ai` from your graphics memory:

  | Graphics memory | Model | Time per answer (typical) |
  |---|---|---|
  | 4 GB or more (NVIDIA), or Apple silicon with 8 GB+ | `qwen3.5:4b` (default, ~3.4 GB) | 20–30 s |
  | less, or no graphics card | `qwen3.5:2b` (~1.9 GB) | 30–90 s on a processor |
  | 8 GB+ and you want better answers | `qwen3.5:9b` (`install-ai -Model qwen3.5:9b`) | 40–60 s |

  OpenHuffDuff uses the first installed model from the list in `identify.py` (`MODELS`), so any of the
  common small models (Gemma, Llama 3.2, Phi-4-mini) also work if you already have one.
- **Settings** (environment variables, set before starting OpenHuffDuff):
  - `OHD_AI_MODEL`: use exactly this model, e.g. `qwen3.5:9b`
  - `OHD_OLLAMA`: Ollama's address if it isn't `http://127.0.0.1:11434` (e.g. on another computer on
    your network)
- **Privacy:** the model runs on your computer. The only things sent out are station names, to the
  Wikipedia and DuckDuckGo lookup APIs, to fetch a short description.
- **Check it:** open `http://localhost:8090/api/identify/ai` — it shows the model in use, or why there isn't one.

### Speech to text

`requirements-speech.txt` installs openai-whisper and faster-whisper. faster-whisper is used when it loads
(about 2–4× quicker); otherwise openai-whisper. For a GPU, install the CUDA build of PyTorch first from
[pytorch.org](https://pytorch.org/get-started/locally/). Without a GPU, a smaller model runs on the processor.
Models download on first use into the Hugging Face / Whisper caches in your home folder.

## Online services it uses

All free and public; none needs an account. OpenHuffDuff identifies itself as
`OpenHuffDuff/1.0 (local SDR tool)` and caches what it fetches.

| Service | For | How often |
|---|---|---|
| Public KiwiSDR receivers (list from rx.linkfanel.net) | listening, Locate | while you use them |
| [EiBi](http://www.eibispace.de) schedule | who is on each frequency | once a season |
| country-files.com (cty.dat) | callsign → country | weekly |
| callook.info | US licence lookup (city, class) | per new callsign |
| PSK Reporter | callsign locators, propagation layer | at most once per 5 minutes |
| wspr.live | WSPR layer | when the layer is on |
| prop.kc2g.com, NOAA SWPC | MUF/ionosonde and space weather layers | every 15 min while on |
| OpenStreetMap tiles and Overpass API | map, infrastructure layers | cached 30 days |
| Wikipedia, DuckDuckGo Instant Answer API | "What is it?" station descriptions | per lookup, cached a day |
| unpkg.com | the Leaflet map library | page load |

## Files it writes

All inside the OpenHuffDuff folder, all safe to delete:

| Folder | What |
|---|---|
| `data/` | downloaded schedules and caches |
| `data/openhuffduff.db` | **all your data in one portable SQLite file**: logbook, every decoded line (transcripts), your station, receiver health, the Locate accuracy record, and what any Reset removed. Copy this one file to back up or move everything; `OHD_DB` points the app at a different file |
| `data/identify/` | each "What is it?" result, with the evidence it used |
| `runs/` | Locate recordings and results |
| `recordings/` | your MP3 recordings |
