# Local agent

## Everyday start (from the project folder)

    .\start.ps1                   web app
    .\start.ps1 -Tests            also starts Docker (needed for tests and scraping)
    .\start.ps1 -Rvc -Pitch 4     RVC voice (needs the ..\rvc folder)
    .\start.ps1 -Cli              terminal client

Ollama must be running.

## First-time setup

Needs Python 3.12, Node 22+, Ollama, and Docker Desktop for tests and scraping.

    ollama pull qwen3.5:9b
    Set-Content Modelfile "FROM qwen3.5:9b`nPARAMETER num_ctx 16384"
    ollama create qwen-agent -f Modelfile
    ollama pull nomic-embed-text
    Set-Content Modelfile.embed "FROM nomic-embed-text`nPARAMETER num_gpu 0"
    ollama create nomic-cpu -f Modelfile.embed

    cd backend
    python -m venv .venv
    .venv\Scripts\python.exe -m pip install -r requirements.txt
    .venv\Scripts\python.exe -m piper_tts.download_voices en_US-lessac-medium --download-dir voices
    docker build -t agent-sandbox sandbox
    docker build -t agent-fetch sandbox\fetch
    cd ..

Copy `live2dcubismcore.min.js` (Live2D Cubism SDK for Web) into `web\public\`.

## Checks

    powershell -ExecutionPolicy Bypass -File .\check_batches.ps1
    cd backend
    .venv\Scripts\python.exe -m pip install httpx
    .venv\Scripts\python.exe -m pytest tests -q
    .venv\Scripts\python.exe -m app.doctor
    $env:LLM_URL = "http://127.0.0.1:11434/v1"
    .venv\Scripts\python.exe eval_routes.py

## Commands in the chat

`/status` `/compact [focus]` `/new` `/cancel` (terminal). `stop` or `/still` stops the avatar.
Force a route with `/chat` `/fast` `/think` `/pc` `/jp` `/research` `/music` before a request.

## Example prompts

| Area | Prompt |
|---|---|
| Files | `create hello.txt with a greeting` |
| Code | `/think write calc.py with divide, plus pytest tests` then `run the tests` |
| Git | `what changed in git?` |
| PC | `why is my laptop slow?` |
| Japanese | `teach me 水` |
| Scrape | `scrape https://docs.python.org/3/library/pathlib.html` |
| Documents | `in my documents, how do I join paths?` |
| Avatar | `spin around`, `dance`, `cast a spell` |
| Music | `/music compose a 2 minute lofi piece in D minor called dusk, texture, loop, breakdown, variation, outro, boombap drums, pad layer, open it in REAPER` |
| City pop | `/music compose citypop in C major at 110 bpm called neon, verse IVmaj7 III7 iiim7 VI7, chorus IV V iii vi` |
| Phonk | `/music compose drift phonk in E phrygian at 110 bpm called drive, on i bII` |

Music options: styles plain, lofi, jazz, pentatonic, citypop, phonk, brazilphonk; drums auto,
boombap, halftime, shuffle or a file; layers pad, arp, counter, perc; `seed` and `humanize`.

## Folders you use

| Folder | Purpose |
|---|---|
| backend\workspace | The only place the agent can read and write |
| backend\workspace\knowledge | Notes, PDFs, saved pages |
| backend\workspace\music | Output MIDI; `patterns` and `references` for your own MIDI |
| backend\instruments.json | Plugin per track, e.g. {"chords": "Vital", "bass": "Surge XT"} |
| backend\character.md | Avatar personality |

## Git

Add to `.gitignore`: `.venv/`, `node_modules/`, `dist/`, `*.db`, `audit.jsonl`, `backend/voices/`,
`backend/workspace/`, `backend/reaper/`, `web/public/models/`, `web/public/live2dcubismcore.min.js`.
