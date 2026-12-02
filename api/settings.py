"""Configuracao da API (lida do ambiente)."""
from __future__ import annotations

import os
import sys
from pathlib import Path

API_VERSION = "0.1.0"

BASE_DIR = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = Path(os.environ.get("SCRIPTS_DIR", BASE_DIR / "scripts"))
JOBS_DIR = Path(os.environ.get("JOBS_DIR", BASE_DIR / "jobs")).resolve()
UPLOADS_DIR = JOBS_DIR / "uploads"
STATS_FILE = JOBS_DIR / "pipeline_stats.json"

if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

CORS_ORIGINS = [o.strip() for o in os.environ.get(
    "CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000").split(",") if o.strip()]

MAX_UPLOAD_BYTES = int(float(os.environ.get("MAX_UPLOAD_GB", "20")) * 1024 ** 3)
ALLOWED_UPLOAD_EXTS = {".mp4", ".mkv", ".mov", ".webm", ".avi", ".m4v", ".flv", ".ts", ".mpg", ".mpeg",
                       ".wmv", ".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg", ".opus"}

# local: subprocesso no proprio container | docker: docker run --gpus all <imagem>
EXECUTION_MODE = os.environ.get("JOB_EXECUTION", "local")
DOCKER_IMAGE = os.environ.get("JOB_DOCKER_IMAGE", "dubly:gpu")
JOBS_HOST_DIR = os.environ.get("JOBS_HOST_DIR", str(JOBS_DIR))

OLLAMA_HOST = os.environ.get("OLLAMA_HOST", "http://localhost:11434").rstrip("/")
IN_CONTAINER = Path("/.dockerenv").exists() or os.environ.get("IN_CONTAINER") == "1"

PROGRESS_INTERVAL = 2.0

for d in (JOBS_DIR, UPLOADS_DIR):
    d.mkdir(parents=True, exist_ok=True)
