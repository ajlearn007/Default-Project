# JARVIS Local

A local-first, zero-paid-API personal AI assistant inspired by Iron Man's JARVIS. Runs fully on your laptop: FastAPI backend, Ollama LLM, local voice pipeline (Silero VAD + Faster-Whisper + Kokoro-82M), face-based owner greeting, SQLite memory, and a futuristic React HUD.

> **Privacy:** the server binds to `127.0.0.1` only. No keys, no cloud inference. Weather uses the free Open-Meteo API; web search uses DuckDuckGo HTML.

---

## Features

- Async FastAPI server with `/health`, `/api/chat`, and bidirectional `/ws/voice`
- Ollama OpenAI-compatible client (direct `httpx`): streaming tokens, native tool calling, sentence-chunked TTS piping
- Silero VAD via ONNX Runtime (no PyTorch) with pre-roll padding and barge-in interruption
- Local Whisper Tiny STT via `onnx-asr` (pure ONNX Runtime; optional Faster-Whisper backend)
- Kokoro-82M TTS with calm British voice `bf_emma` (Chatterbox/F5-TTS hook included)
- Optional webcam face enrollment + recognition (`face_recognition` + OpenCV)
- Time-aware greeting with weather, local time, and top priorities from SQLite
- Tools: sandboxed workspace files, telemetry (CPU/RAM/battery), DuckDuckGo search, URL launch, gated shell
- SQLite conversation history + persistent priority tasks
- React + TypeScript + Vite + Tailwind Arc Reactor HUD

---

## 1. Prerequisites

| Requirement | Notes |
|---|---|
| Python 3.11+ | 3.12 recommended. python.org installer preferred on Windows |
| Node.js 18+ | For the HUD |
| Ollama | https://ollama.com |
| Webcam | Optional (face greeting) |
| Microphone | Optional (voice input; requires working Faster-Whisper) |
| espeak-ng | Required by Kokoro phonemizer; Windows wheel includes a bundled loader |

Install **espeak-ng**:

- **Windows:** download the `.msi` from https://github.com/espeak-ng/espeak-ng/releases and run it.
- **macOS:** `brew install espeak-ng`
- **Linux (Debian/Ubuntu):** `sudo apt-get install -y espeak-ng libespeak-ng1`

---

## 2. Clone & configure

```powershell
# Windows PowerShell
git clone https://github.com/<your-username>/jarvis-local.git
cd jarvis-local
Copy-Item .env.example .env
notepad .env   # set OWNER_NAME, coordinates, etc.
```

```bash
# macOS / Linux
git clone https://github.com/<your-username>/jarvis-local.git
cd jarvis-local
cp .env.example .env
nano .env
```

Set `WEATHER_LATITUDE` / `WEATHER_LONGITUDE` to your city. Defaults are London.

---

## 3. Backend setup

### Windows (PowerShell)

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

If PowerShell blocks activation:

```powershell
Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned
```

If `ollama` is not recognized after installing it, refresh `PATH` in the current session:

```powershell
$env:Path += ";$env:LOCALAPPDATA\Programs\Ollama"
```

(Or just open a new terminal.)

### macOS / Linux

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

> On Linux you may need `sudo apt-get install -y build-essential cmake libgtk-3-dev libnotify-dev libgconf-2-4 libxss1 libasound2`.
> On macOS install Xcode command line tools: `xcode-select --install`.

---

## 4. Install Ollama & models

```powershell
# Windows: install Ollama from https://ollama.com, then:
$env:OLLAMA_KEEP_ALIVE = "-1"
ollama pull qwen2.5:7b-instruct
```

```bash
# macOS / Linux
export OLLAMA_KEEP_ALIVE=-1
ollama pull qwen2.5:7b-instruct
```

Alternative model: `ollama pull llama3.2` and set `OLLAMA_MODEL=llama3.2` in `.env`.

Download all local models (Ollama, bundled Silero ONNX, Faster-Whisper, Kokoro ONNX + voices):

```powershell
python scripts/download_models.py
```

The Kokoro files land in `models/kokoro-v1.0.onnx` and `models/voices-v1.0.bin`.

> Voice input uses the pure-ONNX Whisper Tiny model by default, so it also works on Windows machines where Smart App Control blocks `ctranslate2`/`torch` DLLs. Faster-Whisper is optional.

---

## 5. Enroll your face (optional)

Face greeting is optional and skipped automatically if dependencies are missing. To enable it on Windows, install Visual Studio **Desktop development with C++**, then:

```powershell
pip install face-recognition dlib
python -m jarvis_local.vision.enroll_face --samples 5
```

The encoding is saved locally to `data/faces/<owner>_encoding.pkl`. Nothing is uploaded.

---

## 6. Run the backend

```powershell
python -m jarvis_local.main
```

Skip the face greeting if you want:

```powershell
python -m jarvis_local.main --no-face
```

Verify:

```powershell
Invoke-RestMethod http://127.0.0.1:8765/health
```

Open interactive API docs at **http://127.0.0.1:8765/docs**.

---

## 7. Frontend HUD

```powershell
cd frontend
npm install
npm run dev
```

Open **http://127.0.0.1:5173**.

Build for production:

```powershell
npm run build
```

---

## 8. Usage

- Click the **microphone** button to enable mic input. Speech is detected by Silero VAD; barge-in cancels speech instantly. Press **ENABLE AUDIO** once so the browser can play spoken replies.
- Type in the command bar for text chat.
- Press **BRIEFING** for a spoken greeting, local time, weather, and priorities.
- Press **HALT** to interrupt.
- Add priorities in the left panel or ask JARVIS: *"Add a high priority to submit the report by Friday."*
- Try: *"What's my system status?"*, *"Search the web for local hugging face models"*, *"List my workspace files"*.

### REST API

| Endpoint | Method | Description |
|---|---|---|
| `/health` | GET | Service status and model readiness |
| `/api/chat` | POST | `{ "message": "...", "speak": true }` |
| `/api/telemetry` | GET | CPU / RAM / disk / battery |
| `/api/tasks` | GET/POST | List / create priorities |
| `/api/tasks/{id}/complete` | POST | Complete a priority |
| `/api/briefing` | GET | Generate + speak daily briefing |
| `/api/interrupt` | POST | Cancel generation / TTS |
| `/ws/voice` | WS | Binary PCM16 audio in; JSON events + PCM16 audio out |

---

## 9. Autostart on boot

### Windows

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\setup_autostart.ps1
# Remove later:
powershell -ExecutionPolicy Bypass -File .\scripts\setup_autostart.ps1 -Uninstall
```

### Linux (systemd user service)

```bash
chmod +x scripts/setup_autostart.sh
./scripts/setup_autostart.sh
systemctl --user status jarvis-local
```

### macOS (launchd)

```bash
chmod +x scripts/setup_autostart.sh
./scripts/setup_autostart.sh
```

---

## 10. Project structure

```text
jarvis_local/
  config.py              Pydantic settings from .env
  server.py              FastAPI REST + WebSocket
  main.py                Startup entry (face greeting + server)
  core/
    llm_client.py        Async Ollama OpenAI client, streaming + tools
    orchestrator.py      LLM/tool/memory orchestration and events
    sentence_pipe.py     Streaming sentence chunker for low-latency TTS
    memory.py            SQLite messages + priority tasks
  voice/
    vad.py               Silero VAD with pre-roll + barge-in support
    stt.py               Faster-Whisper with CPU/CUDA auto-detect
    tts.py               Kokoro-82M + Chatterbox/F5-TTS hook
  vision/
    enroll_face.py       Webcam face enrollment
    face_auth.py         Face recognition check
  tools/
    registry.py          Function-calling tool registry
    system_ops.py        Sandboxed files, telemetry, shell, web search
    weather_briefing.py  Open-Meteo weather + briefing formatter
frontend/
  src/components/ArcReactorHUD.tsx
  src/components/StatusCards.tsx
  src/components/TranscriptStream.tsx
  src/hooks/useJarvisSocket.ts
  src/hooks/useAudioCapture.ts
scripts/
  download_models.py
  setup_autostart.ps1
  setup_autostart.sh
.env.example
requirements.txt
README.md
```

---

## 11. Safety notes

- File tools are sandboxed to `workspace/`.
- Shell execution requires `confirm: true`; the LLM is instructed to ask you first.
- URLs are limited to `http://` and `https://`.
- Face encodings and conversations stay in `data/`, which is git-ignored.

---

## License

MIT — build, modify, and ship it. No paid API keys. Ever.
