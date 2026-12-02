"""Tempos por etapa aprendidos de jobs anteriores, usados para calcular ETAs.

Arquivo: jobs/pipeline_stats.json
  {"<chave>": {"<etapa>": {"count": 3, "avg": 41.2}}, ...}
Chave da dublagem: "<tts>_<traducao>_<whisper>_<dispositivo>" (ex.: "edge_m2m100_large-v3_gpu").
"""
from __future__ import annotations

import json
import os
import threading

from settings import STATS_FILE

_lock = threading.Lock()


def stats_key(job: dict, device: str) -> str:
    c = job.get("config", {})
    t = job["type"]
    if t == "dub":
        return f"{c.get('tts') or 'edge'}_{c.get('translator') or 'm2m100'}_{c.get('whisper_model') or 'large-v3'}_{device}"
    if t == "transcribe":
        return f"transcribe_{c.get('asr') or 'whisper'}_{c.get('model') or 'large-v3'}_{device}"
    if t == "cut":
        return f"cut_{c.get('mode') or 'manual'}_{device}"
    return f"download_{c.get('quality') or 'best'}"


def load() -> dict:
    try:
        with open(STATS_FILE, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def record(key: str, stage_times: dict[str, float]) -> None:
    if not stage_times:
        return
    with _lock:
        data = load()
        entry = data.setdefault(key, {})
        for step, secs in stage_times.items():
            s = entry.setdefault(step, {"count": 0, "avg": 0.0})
            s["avg"] = round((s["avg"] * s["count"] + secs) / (s["count"] + 1), 2)
            s["count"] += 1
        tmp = STATS_FILE.with_suffix(".tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
        os.replace(tmp, STATS_FILE)


def eta(key: str, step_ids: list[str], current: str | None, elapsed_in_step: float,
        finished: set[str]) -> float | None:
    """Segundos restantes estimados, ou None sem historico."""
    entry = load().get(key)
    if not entry:
        return None
    remaining = 0.0
    known = False
    for sid in step_ids:
        if sid in finished:
            continue
        avg = entry.get(sid, {}).get("avg")
        if avg is None:
            continue
        known = True
        remaining += max(avg - elapsed_in_step, avg * 0.05) if sid == current else avg
    return round(remaining, 1) if known else None
