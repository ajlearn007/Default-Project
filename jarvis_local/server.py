"""FastAPI server: REST + bidirectional WebSocket for voice/telemetry."""
from __future__ import annotations

import asyncio
import json
import logging
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from jarvis_local.config import settings
from jarvis_local.core.llm_client import LLMClient
from jarvis_local.core.memory import MemoryStore
from jarvis_local.core.orchestrator import Orchestrator, OrchestratorEvent
from jarvis_local.tools.registry import ToolRegistry
from jarvis_local.tools.system_ops import get_telemetry
from jarvis_local.voice.stt import FasterWhisperSTT
from jarvis_local.voice.tts import KokoroTTS
from jarvis_local.voice.vad import SileroVAD

logging.basicConfig(
    level=logging.DEBUG if settings.debug else logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
)
log = logging.getLogger("jarvis.server")


class AppState:
    def __init__(self) -> None:
        self.memory = MemoryStore()
        self.tools = ToolRegistry(self.memory)
        self.llm = LLMClient()
        self.orchestrator = Orchestrator(self.llm, self.memory, self.tools)
        self.vad = SileroVAD()
        self.stt = FasterWhisperSTT()
        self.tts = KokoroTTS()
        self.audio_queues: set[asyncio.Queue[bytes]] = set()
        self.events_queues: set[asyncio.Queue[dict[str, Any]]] = set()
        self.speaking = False
        # While TTS audio is being played, ignore mic input so JARVIS's own
        # voice (captured by the browser mic) cannot trigger false barge-in.
        self.tts_until = 0.0

    def broadcast(self, event: dict[str, Any]) -> None:
        for q in list(self.events_queues):
            try:
                q.put_nowait(event)
            except asyncio.QueueFull:
                pass

    def broadcast_audio(self, pcm: bytes) -> None:
        for q in list(self.audio_queues):
            try:
                q.put_nowait(pcm)
            except asyncio.QueueFull:
                pass


state = AppState()


@asynccontextmanager
async def lifespan(app: FastAPI):
    log.info("Starting %s on %s:%s", settings.app_name, settings.host, settings.port)
    asyncio.create_task(state.llm.warm_model())
    asyncio.create_task(telemetry_loop())
    yield
    log.info("Shutting down")


app = FastAPI(title=settings.app_name, version="1.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


async def telemetry_loop() -> None:
    while True:
        try:
            telemetry = await get_telemetry()
            state.broadcast({"type": "telemetry", "data": telemetry})
        except Exception:
            log.exception("Telemetry loop error")
        await asyncio.sleep(2)


# ---------------- REST ----------------

@app.get("/health")
async def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "service": settings.app_name,
        "version": "1.0.0",
        "model": state.llm.model,
        "stt_ready": state.stt._model is not None,
        "tts_ready": state.tts._pipeline is not None,
    }


class ChatRequest(BaseModel):
    message: str
    speak: bool = False


class ChatResponse(BaseModel):
    reply: str
    state: str = "idle"


@app.post("/api/chat", response_model=ChatResponse)
async def chat(req: ChatRequest) -> ChatResponse:
    if not req.message.strip():
        raise HTTPException(400, "Message cannot be empty")
    reply = await state.orchestrator.handle_user_text(req.message, source="text")
    if req.speak:
        await speak_text(reply)
    return ChatResponse(reply=reply)


@app.get("/api/telemetry")
async def telemetry() -> dict[str, Any]:
    return await get_telemetry()


@app.get("/api/tasks")
async def get_tasks(limit: int = 20) -> dict[str, Any]:
    tasks = await state.memory.list_tasks("open", limit)
    return {"tasks": tasks}


class TaskRequest(BaseModel):
    title: str
    priority: int = 3
    due_date: str | None = None


@app.post("/api/tasks")
async def add_task(req: TaskRequest) -> dict[str, Any]:
    task = await state.memory.add_task(req.title, req.priority, req.due_date)
    state.broadcast({"type": "tasks_updated"})
    return {"task": task}


@app.post("/api/tasks/{task_id}/complete")
async def complete_task(task_id: int) -> dict[str, Any]:
    ok = await state.memory.complete_task(task_id)
    state.broadcast({"type": "tasks_updated"})
    return {"completed": ok}


@app.get("/api/briefing")
async def briefing() -> dict[str, Any]:
    text = await state.orchestrator.run_briefing()
    await speak_text(text)
    return {"briefing": text}


@app.post("/api/interrupt")
async def interrupt() -> dict[str, Any]:
    state.orchestrator.cancel()
    state.speaking = False
    state.tts_until = 0.0
    state.broadcast({"type": "clear_audio"})
    state.broadcast({"type": "state", "data": {"state": "idle", "reason": "interrupted"}})
    return {"interrupted": True}


# ---------------- Speech helpers ----------------

async def speak_text(text: str) -> None:
    """Synthesize and stream speech sentence-by-sentence; supports barge-in."""
    from jarvis_local.core.sentence_pipe import SentenceChunker

    chunker = SentenceChunker(min_chars=12, max_chars=220)
    state.speaking = True
    state.broadcast({"type": "state", "data": {"state": "speaking"}})
    try:
        for sentence in chunker.feed(text) + chunker.flush():
            if not state.speaking:
                break
            pcm = await state.tts.synthesize_pcm16(sentence)
            if pcm and state.speaking:
                # Known playback length: ignore mic during this window so the
                # assistant's own voice cannot interrupt itself.
                seconds = len(pcm) / 2 / settings.tts_sample_rate
                state.tts_until = asyncio.get_running_loop().time() + seconds + 0.25
                state.broadcast_audio(pcm)
                state.broadcast({"type": "audio_chunk", "data": {"chars": len(sentence)}})
                await asyncio.sleep(0)  # yield for barge-in
    finally:
        state.speaking = False
        state.broadcast({"type": "state", "data": {"state": "idle"}})


async def handle_orchestrator_event(event: OrchestratorEvent, speech_queue: asyncio.Queue[str] | None = None) -> None:
    payload: dict[str, Any] = {"type": event.type, "data": event.data}
    state.broadcast(payload)
    if event.type == "sentence" and speech_queue is not None:
        speech_queue.put_nowait(event.data["text"])


# ---------------- WebSocket ----------------

@app.websocket("/ws/voice")
async def ws_voice(ws: WebSocket) -> None:
    await ws.accept()
    # Per-connection VAD: one browser tab's mic must not drive another's state.
    vad = SileroVAD()
    listening = False
    events_queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=128)
    audio_queue: asyncio.Queue[bytes] = asyncio.Queue(maxsize=64)
    speech_queue: asyncio.Queue[str] = asyncio.Queue(maxsize=128)
    state.events_queues.add(events_queue)
    state.audio_queues.add(audio_queue)

    async def speech_worker() -> None:
        while True:
            sentence = await speech_queue.get()
            await speak_text(sentence)

    async def sender() -> None:
        while True:
            event = await events_queue.get()
            await ws.send_json(event)

    async def audio_sender() -> None:
        while True:
            pcm = await audio_queue.get()
            await ws.send_bytes(pcm)

    async def response_worker(text: str) -> None:
        await state.orchestrator.handle_user_text(
            text,
            source="voice",
            on_event=lambda event: handle_orchestrator_event(event, speech_queue),
        )

    sender_task = asyncio.create_task(sender())
    audio_task = asyncio.create_task(audio_sender())
    speech_task = asyncio.create_task(speech_worker())
    try:
        while True:
            message = await ws.receive()
            if message["type"] == "websocket.disconnect":
                break

            if "bytes" in message and message["bytes"] is not None:
                # Inbound microphone PCM16 chunk. Feed VAD first; only a real
                # speech onset may interrupt speech. Otherwise a live mic would
                # cancel every reply before TTS finishes.
                pcm = message["bytes"]
                # Ignore mic while our own TTS is playing (speaker bleed).
                if asyncio.get_running_loop().time() < state.tts_until:
                    continue
                try:
                    segment = vad.process_chunk(pcm)
                    barge_in = vad.consume_speech_detected()
                except Exception:
                    segment = None
                    barge_in = False

                if barge_in and state.speaking:
                    log.info("Barge-in: user speech detected while JARVIS was speaking")
                    state.orchestrator.cancel()
                    state.speaking = False
                    state.tts_until = 0.0
                    while not speech_queue.empty():
                        speech_queue.get_nowait()
                    state.broadcast({"type": "clear_audio"})
                    state.broadcast({"type": "state", "data": {"state": "listening", "barge_in": True}})

                if not listening:
                    state.broadcast({"type": "state", "data": {"state": "listening"}})
                    listening = True

                if segment is not None:
                    listening = False
                    try:
                        text = await state.stt.transcribe(segment.audio, segment.sample_rate)
                    except Exception as e:
                        log.warning("Speech-to-text failed: %s", e)
                        state.broadcast({
                            "type": "error",
                            "data": {
                                "message": "Speech-to-text is unavailable on this machine.",
                                "detail": str(e),
                            },
                        })
                        state.broadcast({"type": "state", "data": {"state": "idle", "reason": "stt_error"}})
                        continue
                    if text.strip():
                        state.broadcast({"type": "transcript", "data": {"text": text, "role": "user", "final": True}})
                        await response_worker(text)
                        # refresh tasks cards
                        state.broadcast({"type": "tasks_updated"})
            else:
                raw = message.get("text")
                if not raw:
                    continue
                try:
                    msg = json.loads(raw)
                except json.JSONDecodeError:
                    msg = {"type": "text", "text": raw}

                kind = msg.get("type")
                if kind == "text":
                    text = msg.get("text", "").strip()
                    if text:
                        state.broadcast({"type": "transcript", "data": {"text": text, "role": "user", "final": True}})
                        await response_worker(text)
                elif kind == "interrupt":
                    state.orchestrator.cancel()
                    state.speaking = False
                    state.tts_until = 0.0
                    while not speech_queue.empty():
                        speech_queue.get_nowait()
                    state.broadcast({"type": "clear_audio"})
                    state.broadcast({"type": "state", "data": {"state": "idle", "reason": "interrupted"}})
                elif kind == "ping":
                    await ws.send_json({"type": "pong"})
                elif kind == "briefing":
                    text = await state.orchestrator.run_briefing(msg.get("owner_name"))
                    await speak_text(text)
                elif kind == "audio_chunk_ack":
                    pass
    except WebSocketDisconnect:
        pass
    except Exception:
        log.exception("WebSocket error")
    finally:
        sender_task.cancel()
        audio_task.cancel()
        speech_task.cancel()
        state.events_queues.discard(events_queue)
        state.audio_queues.discard(audio_queue)
        segment = vad.flush()
        if segment is not None:
            try:
                text = await state.stt.transcribe(segment.audio, segment.sample_rate)
            except Exception as e:
                log.warning("Speech-to-text failed while flushing: %s", e)
                state.broadcast({
                    "type": "error",
                    "data": {"message": "Speech-to-text is unavailable on this machine.", "detail": str(e)},
                })
                return
            if text.strip():
                await response_worker(text)


@app.get("/")
async def root() -> dict[str, Any]:
    return {"service": settings.app_name, "docs": "/docs", "ws": "/ws/voice"}
