"""Opcoes de modelos, vozes e idiomas; controle do Ollama."""
from __future__ import annotations

import asyncio
import importlib.util
import json
import shutil
import subprocess
from functools import lru_cache

import httpx

from settings import IN_CONTAINER, OLLAMA_HOST  # primeiro: coloca scripts/ no sys.path
import catalog  # noqa: E402

PULLS: dict[str, dict] = {}


@lru_cache(maxsize=1)
def engine_availability() -> dict[str, bool]:
    def has(mod: str) -> bool:
        try:
            return importlib.util.find_spec(mod) is not None
        except (ImportError, ValueError):
            return False
    # Resultado real dos imports, gravado na verificacao do build (Dockerfile.api).
    try:
        imported = json.loads(open("/opt/engines_import.json", encoding="utf-8").read())
    except (OSError, ValueError):
        imported = {}

    def works(mod: str, spec: str) -> bool:
        return imported[mod] if mod in imported else has(spec)

    return {
        "whisper": has("faster_whisper") or has("whisper"),
        "parakeet": works("nemo.collections.asr", "nemo"),
        "m2m100": has("transformers"),
        "ollama": True,
        "edge": has("edge_tts"),
        "bark": works("bark", "bark"),
        "xtts": works("TTS.api", "TTS"),
        "piper": works("piper", "piper"),
        "diarization": works("pyannote.audio", "pyannote.audio"),
        "demucs": works("demucs", "demucs"),
        "rubberband": shutil.which("rubberband") is not None,
        "ffmpeg": shutil.which("ffmpeg") is not None,
    }


def options() -> dict:
    avail = engine_availability()
    langs = [{"code": k, "name": v} for k, v in catalog.LANGUAGES.items()]
    return {
        "languages": langs,
        "asr_engines": [dict(e, available=avail.get(e["id"], False)) for e in catalog.ASR_ENGINES],
        "whisper_models": catalog.WHISPER_MODELS,
        "parakeet_models": catalog.PARAKEET_MODELS,
        "translators": [dict(e, available=avail.get(e["id"], False)) for e in catalog.TRANSLATORS],
        "tts_engines": [dict(e, available=avail.get(e["id"], False)) for e in catalog.TTS_ENGINES],
        "edge_voices": catalog.EDGE_VOICES,
        "bark_voices": {lang: catalog.bark_voices(lang) for lang in catalog.LANGUAGES if lang in catalog.BARK_LANGS},
        "piper_voices": catalog.PIPER_VOICES,
        "xtts_languages": sorted(catalog.XTTS_LANGS),
        "sync_modes": catalog.SYNC_MODES,
        "content_types": catalog.CONTENT_TYPES,
        "quality_presets": catalog.QUALITY_PRESETS,
        "llm_providers": catalog.LLM_PROVIDERS,
        "download_qualities": ["best", "1080p", "720p", "480p", "audio"],
        "features": avail,
        "ollama_models": [],
    }


async def ollama_models() -> list[dict]:
    async with httpx.AsyncClient(timeout=4) as c:
        r = await c.get(f"{OLLAMA_HOST}/api/tags")
        r.raise_for_status()
        models = r.json().get("models", [])
    return sorted(({"name": m["name"], "size": m.get("size", 0),
                    "parameter_size": (m.get("details") or {}).get("parameter_size"),
                    "modified_at": m.get("modified_at")} for m in models), key=lambda m: m["name"])


async def ollama_loaded() -> list[str]:
    try:
        async with httpx.AsyncClient(timeout=3) as c:
            r = await c.get(f"{OLLAMA_HOST}/api/ps")
            return [m["name"] for m in r.json().get("models", [])]
    except (httpx.HTTPError, ValueError):
        return []


async def ollama_status() -> dict:
    try:
        models = await ollama_models()
        running = True
    except (httpx.HTTPError, ValueError):
        models, running = [], False
    return {
        "running": running, "host": OLLAMA_HOST, "models": models,
        "loaded": await ollama_loaded() if running else [],
        "in_container": IN_CONTAINER,
        "can_control": not IN_CONTAINER and shutil.which("ollama") is not None,
        "hint": ("O Ollama roda no seu PC (fora do Docker). Inicie-o no Windows e mantenha "
                 "OLLAMA_HOST=http://host.docker.internal:11434.") if IN_CONTAINER else None,
        "pulls": PULLS,
    }


async def ollama_unload(model: str) -> None:
    async with httpx.AsyncClient(timeout=30) as c:
        await c.post(f"{OLLAMA_HOST}/api/generate", json={"model": model, "keep_alive": 0})


def ollama_start() -> str:
    if IN_CONTAINER:
        raise RuntimeError("Em container o Ollama deve ser iniciado no host (Windows).")
    exe = shutil.which("ollama")
    if not exe:
        raise RuntimeError("Ollama nao esta instalado nesta maquina.")
    subprocess.Popen([exe, "serve"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     start_new_session=True)
    return "Ollama iniciando"


def ollama_stop() -> str:
    if IN_CONTAINER:
        raise RuntimeError("Em container o Ollama deve ser parado no host (Windows).")
    if shutil.which("pkill"):
        subprocess.run(["pkill", "-f", "ollama serve"], check=False)
    else:
        subprocess.run(["taskkill", "/IM", "ollama.exe", "/F"], check=False)
    return "Ollama parado"


async def ollama_pull(model: str) -> None:
    """Baixa um modelo em segundo plano, guardando o progresso em PULLS."""
    PULLS[model] = {"status": "iniciando", "percent": 0}
    try:
        async with httpx.AsyncClient(timeout=None) as c:
            async with c.stream("POST", f"{OLLAMA_HOST}/api/pull", json={"model": model, "stream": True}) as r:
                r.raise_for_status()
                async for line in r.aiter_lines():
                    if not line.strip():
                        continue
                    try:
                        ev = json.loads(line)
                    except ValueError:
                        continue
                    if ev.get("error"):
                        raise RuntimeError(ev["error"])
                    pct = PULLS[model]["percent"]
                    if ev.get("total"):
                        pct = round(ev.get("completed", 0) / ev["total"] * 100, 1)
                    PULLS[model] = {"status": ev.get("status", ""), "percent": pct}
        PULLS[model] = {"status": "concluido", "percent": 100}
    except Exception as e:
        PULLS[model] = {"status": f"erro: {e}", "percent": 0}
    await asyncio.sleep(0)
