"""Sintese de voz: Edge TTS (online), Bark, XTTS (clonagem) e Piper (offline)."""
from __future__ import annotations

import asyncio
import os
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import soundfile as sf

from catalog import EDGE_VOICES, PIPER_VOICES, XTTS_LANGS
from common import cuda_available, ffmpeg, free_gpu, log

SR = 24000


def seg_path(work: Path, i: int) -> Path:
    return work / "tts" / f"seg_{i:04d}.wav"


def assign_voices(segments: list[dict], engine: str, lang: str, voice: str | None,
                  speaker_voices: dict[str, str] | None) -> dict[str, str]:
    """Mapeia cada falante para uma voz (respeitando escolhas do usuario)."""
    speakers = sorted({s.get("speaker") or "SPEAKER_00" for s in segments})
    chosen = dict(speaker_voices or {})
    if engine == "edge":
        pool = [v["id"] for v in EDGE_VOICES.get(lang, EDGE_VOICES["en"])]
    elif engine == "bark":
        pool = [f"v2/{lang}_speaker_{i}" for i in range(10)]
    else:
        pool = [voice or ""]
    if voice:
        pool = [voice] + [v for v in pool if v != voice]
    used = set(chosen.values())
    free = [v for v in pool if v not in used] or pool
    for k, spk in enumerate(speakers):
        if spk not in chosen:
            chosen[spk] = free[k % len(free)]
    return chosen


def apply_fade(path: Path, ms: float = 10.0) -> None:
    data, sr = sf.read(str(path), dtype="float32")
    n = min(int(sr * ms / 1000), len(data) // 2)
    if n > 0:
        ramp = np.linspace(0.0, 1.0, n, dtype=np.float32)
        data[:n] *= ramp
        data[-n:] *= ramp[::-1]
    sf.write(str(path), data, sr)


def write_silence(path: Path, seconds: float) -> None:
    sf.write(str(path), np.zeros(max(1, int(SR * seconds)), dtype=np.float32), SR)


def synthesize(segments: list[dict], work: Path, engine: str, lang: str, voice: str | None = None,
               speaker_voices: dict | None = None, fade: float = 10.0, clone_sample: Path | None = None,
               text_temp: float = 0.7, wave_temp: float = 0.5, seed: int = 42) -> dict[str, str]:
    """Gera seg_XXXX.wav (24 kHz mono). Reaproveita os que ja existem (retomada)."""
    (work / "tts").mkdir(parents=True, exist_ok=True)
    voices = assign_voices(segments, engine, lang, voice, speaker_voices)
    log(f"TTS {engine}: vozes {voices}")
    todo = [i for i in range(len(segments)) if not seg_path(work, i).exists()]
    if len(todo) < len(segments):
        log(f"Retomada: {len(segments) - len(todo)} segmentos de voz ja existem")
    if not todo:
        return voices
    if engine == "edge":
        _edge(segments, todo, work, voices)
    elif engine == "bark":
        _bark(segments, todo, work, lang, voices, text_temp, wave_temp, seed)
    elif engine == "xtts":
        _xtts(segments, todo, work, lang, clone_sample, seed)
    elif engine == "piper":
        _piper(segments, todo, work, lang, voice)
    else:
        raise RuntimeError(f"Erro: motor de TTS desconhecido: {engine}")
    if fade > 0:
        for i in todo:
            apply_fade(seg_path(work, i), fade)
    return voices


def _progress(k: int, n: int) -> None:
    if n and (k % 5 == 0 or k == n):
        log(f"[tts] {int(k / n * 100)}% ({k}/{n})")


# --------------------------------------------------------------------------- #
def _edge(segments, todo, work, voices) -> None:
    import edge_tts

    async def one(text: str, voice: str, mp3: Path) -> None:
        await edge_tts.Communicate(text, voice).save(str(mp3))

    for k, i in enumerate(todo, 1):
        seg = segments[i]
        out = seg_path(work, i)
        text = (seg.get("text_trad") or "").strip()
        voice = voices.get(seg.get("speaker") or "SPEAKER_00")
        ok = False
        if text:
            mp3 = out.with_suffix(".mp3")
            for attempt in range(3):
                try:
                    asyncio.run(one(text, voice, mp3))
                    ffmpeg("-i", str(mp3), "-ac", "1", "-ar", str(SR), str(out))
                    mp3.unlink(missing_ok=True)
                    ok = True
                    break
                except Exception as e:  # rede, limite de taxa etc.
                    log(f"Aviso: Edge TTS falhou (seg {i}, tentativa {attempt + 1}/3): {e}")
                    time.sleep(1.0 + attempt)
            time.sleep(0.1)
        if not ok:
            if text:
                log(f"Aviso: segmento {i} ficou em silencio (Edge TTS exige internet)")
            write_silence(out, seg["end"] - seg["start"])
        _progress(k, len(todo))


def _bark(segments, todo, work, lang, voices, text_temp, wave_temp, seed) -> None:
    import torch
    from bark import SAMPLE_RATE, generate_audio, preload_models

    preload_models()
    for k, i in enumerate(todo, 1):
        seg = segments[i]
        text = (seg.get("text_trad") or "").strip()
        out = seg_path(work, i)
        if not text:
            write_silence(out, seg["end"] - seg["start"])
            continue
        torch.manual_seed(seed + i)
        np.random.seed(seed + i)
        prompt = voices.get(seg.get("speaker") or "SPEAKER_00") or f"v2/{lang}_speaker_0"
        audio = generate_audio(text, history_prompt=prompt, text_temp=text_temp,
                               waveform_temp=wave_temp, silent=True)
        tmp = out.with_suffix(".raw.wav")
        sf.write(str(tmp), audio, SAMPLE_RATE)
        ffmpeg("-i", str(tmp), "-ac", "1", "-ar", str(SR), str(out))
        tmp.unlink(missing_ok=True)
        _progress(k, len(todo))
    free_gpu()


def _xtts(segments, todo, work, lang, sample, seed) -> None:
    os.environ.setdefault("COQUI_TOS_AGREED", "1")
    import torch
    from TTS.api import TTS

    if not sample or not Path(sample).exists():
        raise RuntimeError("Erro: XTTS precisa de uma amostra de voz (--clonar-voz)")
    xl = XTTS_LANGS.get(lang)
    if not xl:
        raise RuntimeError(f"Erro: XTTS nao suporta o idioma {lang}")
    device = "cuda" if cuda_available() else "cpu"
    tts = TTS("tts_models/multilingual/multi-dataset/xtts_v2").to(device)
    for k, i in enumerate(todo, 1):
        seg = segments[i]
        text = (seg.get("text_trad") or "").strip()
        out = seg_path(work, i)
        if not text:
            write_silence(out, seg["end"] - seg["start"])
            continue
        torch.manual_seed(seed)
        tmp = out.with_suffix(".raw.wav")
        tts.tts_to_file(text=text, speaker_wav=str(sample), language=xl, file_path=str(tmp))
        ffmpeg("-i", str(tmp), "-ac", "1", "-ar", str(SR), str(out))
        tmp.unlink(missing_ok=True)
        _progress(k, len(todo))
    del tts
    free_gpu()


def _piper_model(name: str) -> Path:
    data_dir = Path(os.environ.get("PIPER_DATA_DIR", Path.home() / ".cache" / "piper"))
    data_dir.mkdir(parents=True, exist_ok=True)
    onnx = data_dir / f"{name}.onnx"
    if not onnx.exists():
        log(f"Piper: baixando a voz {name}")
        subprocess.run([sys.executable, "-m", "piper.download_voices", "--data-dir", str(data_dir), name],
                       check=True)
    return onnx


def _piper(segments, todo, work, lang, voice) -> None:
    import wave

    from piper import PiperVoice

    name = voice if voice in PIPER_VOICES.values() else PIPER_VOICES.get(lang)
    if not name:
        raise RuntimeError(f"Erro: Piper nao tem voz para o idioma {lang}")
    pv = PiperVoice.load(str(_piper_model(name)))
    for k, i in enumerate(todo, 1):
        seg = segments[i]
        text = (seg.get("text_trad") or "").strip()
        out = seg_path(work, i)
        if not text:
            write_silence(out, seg["end"] - seg["start"])
            continue
        tmp = out.with_suffix(".raw.wav")
        with wave.open(str(tmp), "wb") as wf:
            pv.synthesize_wav(text, wf)
        ffmpeg("-i", str(tmp), "-ac", "1", "-ar", str(SR), str(out))
        tmp.unlink(missing_ok=True)
        _progress(k, len(todo))
