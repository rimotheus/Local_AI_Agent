# Local agent: architecture

A local-first assistant with a Live2D avatar, guarded tools, document search and MIDI composing.
Target machine: RTX 5070 laptop (8 GB VRAM), 16 GB RAM, Windows.

## Flow

```mermaid
flowchart TD
  UI[Web app: chat, approvals, avatar, audio] <-->|WebSocket + token| API[FastAPI, one request at a time]
  API --> R[Router: keywords, then model]
  R --> CHAT[Chat: streamed, no tools]
  R --> DOC[Document answer: 2 model calls]
  R --> AG[smolagents ToolCallingAgent + one tool pack]
  AG --> CODE[code] & PC[pc] & JP[japanese] & RES[research] & MUS[music]
  CODE --> D1[Docker: tests, no network]
  RES --> D2[Docker: web fetch, no files]
  MUS --> MIDI[workspace/music] --> REAPER
  CHAT & DOC & AG --> LLM[Ollama: qwen-agent, 16K]
  CHAT & AG --> TTS[Piper, optional RVC] --> UI
```

## Components (backend/app)

| File | Job |
|---|---|
| main.py | Connection, routing, task flow, stats, speech |
| router.py | Picks chat, code (fast/think), pc, japanese, research or music |
| agent.py | Builds the agent and its tool pack |
| tools.py, sandbox.py | File tools, gestures, sandboxed pytest |
| packs.py | git, PC diagnostics, kanji |
| research.py, sandbox/fetch | Approved web page download |
| knowledge.py, semantic.py, compact_rag.py | Search over Markdown and PDF, QA pairs |
| music.py, reaper.py | MIDI arrangement, fixed REAPER script |
| approval.py, policy.py | Approvals, audit log, path rules |
| context.py, persona.py, speaker.py, tts.py, chat.py | Memory, character, moods, speech |
| doctor.py, config.py | Startup check, settings |

Frontend: `web/src` (main.ts, avatar.ts, speech.ts). Terminal client and shared event types: `client/src`.

## Libraries

| Area | Libraries |
|---|---|
| Agent and model | smolagents, openai client, Ollama |
| Server | FastAPI, uvicorn |
| Web | TypeScript, Vite, PixiJS, @naari3/pixi-live2d-display, Live2D Cubism Core (own licence) |
| Voice | piper-tts (GPL), optional rvc-python in its own environment |
| Documents | SQLite FTS5, faiss-cpu, numpy, pypdf, trafilatura (in container) |
| Music | mido, REAPER with VST instruments |
| System and tests | psutil, Docker, pytest, lupa |

## Guardrails

- Tool calls only; model-written code is never executed on the host.
- Each request gets one tool pack. Research and PC packs cannot write workspace files.
- File access is limited to `backend/workspace`; `.env`, `.git` and similar are blocked.
- Writes, edits, tests, web fetch, MIDI creation and REAPER need approval.
- Tests run in a container with no network; web fetch runs in one with no mounts.
- PC diagnostics, git, PDF parsing, kanji lookup and RVC run **directly on Windows**.
- The server listens on 127.0.0.1 and checks a token and origin.

These controls have not had a security review.

## Batch history

| Batch | Added |
|---|---|
| 1 | Guarded agent, approvals, terminal client |
| 2, 2b | Search, edit, Docker tests, thinking routing, context bar, /compact |
| 3, 4 | Web app, Live2D avatar, Piper speech, lip sync, gestures |
| 5, H1 | Character, moods, streaming speech, idle life; gesture and speech fixes |
| 6, 7, R | Tool packs, dances, mood strength, keyword routing |
| 8, 9, 10 | Scraping, PDF search, QA pairs, meaning search, startup check |
| 11 to 14 | MIDI composer, styles, REAPER, layers, hooks, genres |

## Known limits

- One request at a time; 16K context; a 9B model may ignore parts of long requests.
- The composer can only write what its code supports. It does not learn from notes or MIDI.
- Keyword search is weak for Japanese; scanned PDFs and JavaScript-only pages are not read.
- Not built: MIDI-GPT connection, two-step requests, VRM avatars, song audio.
