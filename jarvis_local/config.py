"""Central configuration for JARVIS local assistant."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Literal

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
WORKSPACE_DIR = BASE_DIR / "workspace"
MODELS_DIR = BASE_DIR / "models"
FACE_DIR = DATA_DIR / "faces"
DB_PATH = DATA_DIR / "jarvis.db"

for _p in (DATA_DIR, WORKSPACE_DIR, MODELS_DIR, FACE_DIR):
    _p.mkdir(parents=True, exist_ok=True)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BASE_DIR / ".env", env_file_encoding="utf-8", extra="ignore")

    # Server
    host: str = Field(default="127.0.0.1", validation_alias=AliasChoices("JARVIS_HOST", "HOST"))
    port: int = Field(default=8765, validation_alias=AliasChoices("JARVIS_PORT", "PORT"))
    app_name: str = "JARVIS Local"
    debug: bool = False
    cors_origins: list[str] = Field(default_factory=lambda: ["http://127.0.0.1:5173", "http://localhost:5173"])

    # LLM / Ollama
    ollama_base_url: str = "http://127.0.0.1:11434/v1"
    ollama_api_key: str = "ollama"  # required by OpenAI client but unused by Ollama
    ollama_model: str = "qwen2.5:7b-instruct"
    ollama_fallback_model: str = "llama3.2"
    ollama_keep_alive: str = "-1"
    llm_temperature: float = 0.4
    llm_max_tokens: int = 1024
    llm_request_timeout: float = 120.0

    # Voice
    sample_rate: int = 16000
    vad_threshold: float = 0.5
    vad_min_speech_ms: int = 250
    vad_min_silence_ms: int = 500
    vad_speech_pad_ms: int = 200
    stt_model_size: str = "small.en"
    stt_device: Literal["auto", "cpu", "cuda"] = "auto"
    stt_compute_type: Literal["auto", "int8", "float16", "int8_float16"] = "auto"
    tts_voice: str = "bf_emma"  # Kokoro British female voice; crisp/calm
    tts_speed: float = 1.0
    tts_sample_rate: int = 24000

    # Vision / biometrics
    face_recognition_tolerance: float = 0.5
    face_camera_index: int = 0
    owner_name: str = "Sir"

    # Weather / briefing
    weather_latitude: float = 51.5074
    weather_longitude: float = -0.1278
    weather_location_name: str = "London"
    briefing_max_priorities: int = 5

    # Tools
    shell_confirmation_required: bool = True
    web_search_results: int = 5

    # Memory
    max_history_messages: int = 40


settings = Settings()
