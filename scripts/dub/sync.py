"""Sincronizacao de cada segmento de voz com a duracao original."""
from __future__ import annotations

import shutil
from pathlib import Path

import numpy as np
import soundfile as sf

from common import ffmpeg, run

SR = 24000


def atempo_chain(tempo: float) -> str:
    """Encadeia filtros atempo para tempos fora de 0.5-2.0."""
    parts = []
    t = tempo
    while t > 2.0:
        parts.append(2.0)
        t /= 2.0
    while t < 0.5:
        parts.append(0.5)
        t /= 0.5
    parts.append(t)
    return ",".join(f"atempo={p:.5f}" for p in parts)


def change_tempo(src: Path, dst: Path, tempo: float, use_rubberband: bool = True) -> None:
    """tempo > 1 acelera (encurta); tempo < 1 desacelera (alonga)."""
    if abs(tempo - 1.0) < 0.005:
        shutil.copyfile(src, dst)
        return
    if use_rubberband and shutil.which("rubberband"):
        try:
            run(["rubberband", "-q", "-T", f"{tempo:.5f}", str(src), str(dst)], quiet=True)
            return
        except RuntimeError:
            pass
    ffmpeg("-i", str(src), "-filter:a", atempo_chain(tempo), "-ar", str(SR), "-ac", "1", str(dst))


def _read(path: Path) -> np.ndarray:
    data, sr = sf.read(str(path), dtype="float32")
    if data.ndim > 1:
        data = data.mean(axis=1)
    return data


def fit_length(data: np.ndarray, seconds: float) -> np.ndarray:
    n = max(1, int(round(seconds * SR)))
    if len(data) >= n:
        return data[:n]
    return np.concatenate([data, np.zeros(n - len(data), dtype=np.float32)])


def sync_segment(src: Path, dst: Path, target: float, mode: str = "smart", tolerance: float = 0.1,
                 maxstretch: float = 1.3, use_rubberband: bool = True) -> dict:
    """Gera ``dst`` sincronizado. Retorna metricas do segmento.

    O retorno inclui ``out_dur`` (duracao final do trecho) e ``extend`` (segundos
    que o video deve congelar, so no modo extend).
    """
    dst.parent.mkdir(parents=True, exist_ok=True)
    data = _read(src)
    dur = len(data) / SR
    target = max(0.05, target)
    ratio = dur / target
    info = {"tts_dur": round(dur, 3), "target": round(target, 3), "ratio": round(ratio, 3),
            "action": "none", "extend": 0.0}

    if mode == "none":
        sf.write(str(dst), data, SR)
        info["out_dur"] = round(dur, 3)
        return info

    if mode == "pad":
        out = fit_length(data, target) if dur <= target else data
        info["action"] = "pad" if dur <= target else "overflow"
    elif mode == "extend":
        out = fit_length(data, target) if dur <= target else data
        if dur > target:
            info["action"] = "extend"
            info["extend"] = round(dur - target, 3)
        else:
            info["action"] = "pad"
    elif mode == "fit":
        tmp = dst.with_suffix(".tmp.wav")
        tempo = min(max(ratio, 1 / maxstretch), maxstretch) if abs(ratio - 1) > tolerance else 1.0
        change_tempo(src, tmp, tempo, use_rubberband)
        out = fit_length(_read(tmp), target)
        tmp.unlink(missing_ok=True)
        info["action"] = "stretch" if tempo < 1 else ("compress" if tempo > 1 else "pad")
    else:  # smart
        if ratio <= 1 + tolerance:
            out = fit_length(data, target)
            info["action"] = "pad"
        elif ratio <= maxstretch:
            tmp = dst.with_suffix(".tmp.wav")
            change_tempo(src, tmp, ratio, use_rubberband)
            out = fit_length(_read(tmp), target)
            tmp.unlink(missing_ok=True)
            info["action"] = "compress"
        else:
            tmp = dst.with_suffix(".tmp.wav")
            change_tempo(src, tmp, maxstretch, use_rubberband)
            out = fit_length(_read(tmp), target)
            tmp.unlink(missing_ok=True)
            info["action"] = "compress+truncate"

    sf.write(str(dst), out, SR)
    info["out_dur"] = round(len(out) / SR, 3)
    return info
