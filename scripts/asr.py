"""Transcricao (ASR): faster-whisper, openai-whisper (fallback) e NVIDIA Parakeet.

Tambem: fusao de frases cortadas e diarizacao com pyannote.
"""
from __future__ import annotations

import os
import re
from pathlib import Path

from common import cuda_available, extract_audio, free_gpu, log

# Palavras que, no fim de um segmento, indicam frase incompleta.
CONNECTORS = {
    # pt
    "o", "a", "os", "as", "um", "uma", "uns", "umas", "de", "do", "da", "dos", "das", "em", "no", "na",
    "nos", "nas", "por", "pelo", "pela", "para", "pra", "com", "sem", "sob", "sobre", "entre", "e", "ou",
    "mas", "que", "se", "porque", "quando", "como", "onde", "nem", "ao", "aos", "à", "às", "seu", "sua",
    # en
    "the", "an", "of", "in", "on", "at", "to", "for", "with", "by", "from", "into", "about", "and",
    "or", "but", "so", "because", "if", "when", "that", "which", "who", "as", "than", "is", "are", "was",
    "were", "be", "my", "your", "our", "their", "this", "these", "those", "its",
}
FINAL_PUNCT = re.compile(r"[.!?…。！？]['\")\]]*$")


def is_incomplete(text: str) -> bool:
    t = text.strip()
    if not t:
        return False
    if t.endswith((",", ";", ":", "-", "—")):
        return True
    if not FINAL_PUNCT.search(t):
        return True
    return False


def merge_fragments(segments: list[dict], max_dur: float = 15.0) -> list[dict]:
    """Junta segmentos que terminam em virgula, sem pontuacao final ou em conector."""
    out: list[dict] = []
    for seg in segments:
        seg = dict(seg)
        if out:
            prev = out[-1]
            last_word = (prev["text"].strip().split() or [""])[-1].lower().strip(",;:")
            same_spk = prev.get("speaker") == seg.get("speaker")
            if same_spk and (is_incomplete(prev["text"]) or last_word in CONNECTORS) \
                    and seg["end"] - prev["start"] <= max_dur:
                prev["text"] = (prev["text"].rstrip() + " " + seg["text"].lstrip()).strip()
                prev["end"] = seg["end"]
                continue
        out.append(seg)
    return out


# --------------------------------------------------------------------------- #
def transcribe(audio: str | Path, engine: str = "whisper", model: str = "large-v3",
               language: str | None = None, segment_pause: float = 0.3,
               segment_max_words: int = 15) -> dict:
    """Retorna {"language": str, "segments": [{"start", "end", "text"}]}."""
    if engine == "parakeet":
        return _parakeet(audio, model, segment_pause, segment_max_words)
    return _whisper(audio, model, language)


def _ct2_has_cuda() -> bool:
    try:
        import ctranslate2
        return ctranslate2.get_cuda_device_count() > 0
    except Exception:
        return False


def _whisper(audio, model: str, language: str | None) -> dict:
    lang = None if language in (None, "", "auto") else language
    if _ct2_has_cuda() or not cuda_available():
        try:
            return _faster_whisper(audio, model, lang)
        except ImportError:
            log("Aviso: faster-whisper indisponivel; usando openai-whisper")
        except RuntimeError as e:  # ex.: CTranslate2 sem kernels para esta GPU
            if not cuda_available():
                raise
            log(f"Aviso: faster-whisper falhou na GPU ({e}); usando openai-whisper no PyTorch")
            free_gpu()
    else:
        log("CTranslate2 sem CUDA: usando openai-whisper no PyTorch (GPU)")
    return _openai_whisper(audio, model, lang)


def load_audio_16k(audio) -> "np.ndarray":
    """Decodifica com ffmpeg para float32 mono 16 kHz (evita depender da API do PyAV)."""
    import subprocess

    import numpy as np

    out = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", str(audio), "-f", "s16le", "-ac", "1",
                          "-ar", "16000", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(out, np.int16).astype(np.float32) / 32768.0


def _faster_whisper(audio, model: str, lang: str | None) -> dict:
    from faster_whisper import WhisperModel

    gpu = _ct2_has_cuda()
    device, compute = ("cuda", "float16") if gpu else ("cpu", "int8")
    name = {"large": "large-v2"}.get(model, model)
    log(f"faster-whisper: modelo {name} em {device} ({compute})")
    wm = WhisperModel(name, device=device, compute_type=compute)
    segs_iter, info = wm.transcribe(
        load_audio_16k(audio), language=lang, beam_size=5, temperature=0.0,
        condition_on_previous_text=True, vad_filter=True,
        vad_parameters={"min_silence_duration_ms": 600, "speech_pad_ms": 500, "threshold": 0.5},
    )
    total = info.duration or 1.0
    segments = []
    last_pct = -10
    for s in segs_iter:
        segments.append({"start": round(s.start, 3), "end": round(s.end, 3), "text": s.text.strip()})
        pct = int(s.end / total * 100)
        if pct >= last_pct + 5:
            last_pct = pct
            log(f"[asr] {pct}%")
    del wm
    free_gpu()
    log(f"Idioma detectado: {info.language} ({info.language_probability:.2f})")
    return {"language": info.language, "segments": [s for s in segments if s["text"]]}


def _openai_whisper(audio, model: str, lang: str | None) -> dict:
    import whisper

    device = "cuda" if cuda_available() else "cpu"
    log(f"openai-whisper: modelo {model} em {device}")
    wm = whisper.load_model(model, device=device)
    res = wm.transcribe(str(audio), language=lang, beam_size=5, temperature=0.0,
                        condition_on_previous_text=True, fp16=(device == "cuda"), verbose=None)
    del wm
    free_gpu()
    segs = [{"start": round(s["start"], 3), "end": round(s["end"], 3), "text": s["text"].strip()}
            for s in res["segments"] if s["text"].strip()]
    return {"language": res.get("language") or lang or "en", "segments": segs}


def _parakeet(audio, model: str, pause: float, max_words: int) -> dict:
    import nemo.collections.asr as nemo_asr

    name = model if model.startswith("nvidia/") else f"nvidia/{model}"
    wav16 = Path(audio).with_name("audio_16k.wav")
    if not wav16.exists():
        extract_audio(audio, wav16, sr=16000)
    log(f"Parakeet: carregando {name}")
    m = nemo_asr.models.ASRModel.from_pretrained(model_name=name)
    if cuda_available():
        m = m.cuda()
    out = m.transcribe([str(wav16)], timestamps=True)
    hyp = out[0][0] if isinstance(out, tuple) else out[0]
    words = (getattr(hyp, "timestamp", None) or {}).get("word") or []
    del m
    free_gpu()
    return {"language": "en", "segments": group_words(words, pause, max_words)}


def group_words(words: list[dict], pause: float = 0.3, max_words: int = 15) -> list[dict]:
    """Agrupa palavras {word,start,end} em segmentos por pausa e tamanho."""
    segs: list[dict] = []
    cur: list[dict] = []
    for w in words:
        word = w.get("word") or w.get("text") or ""
        if cur and (w["start"] - cur[-1]["end"] >= pause or len(cur) >= max_words
                    or FINAL_PUNCT.search(cur[-1]["word"])):
            segs.append(_mk(cur))
            cur = []
        cur.append({"word": word, "start": float(w["start"]), "end": float(w["end"])})
    if cur:
        segs.append(_mk(cur))
    return segs


def _mk(words: list[dict]) -> dict:
    return {"start": round(words[0]["start"], 3), "end": round(words[-1]["end"], 3),
            "text": " ".join(w["word"] for w in words).strip()}


# --------------------------------------------------------------------------- #
def diarize(audio: str | Path, segments: list[dict], hf_token: str | None = None) -> list[dict]:
    """Atribui 'speaker' a cada segmento (pyannote speaker-diarization-3.1)."""
    token = hf_token or os.environ.get("HF_TOKEN")
    if not token:
        log("Aviso: diarizacao pedida mas HF_TOKEN nao definido; usando um unico falante")
        return [dict(s, speaker="SPEAKER_00") for s in segments]
    try:
        import torch
        from pyannote.audio import Pipeline as PyannotePipeline
    except ImportError:
        log("Aviso: pyannote.audio nao instalado; usando um unico falante")
        return [dict(s, speaker="SPEAKER_00") for s in segments]
    log("Diarizacao: pyannote/speaker-diarization-3.1")
    try:
        pipe = PyannotePipeline.from_pretrained("pyannote/speaker-diarization-3.1", use_auth_token=token)
    except TypeError:
        pipe = PyannotePipeline.from_pretrained("pyannote/speaker-diarization-3.1", token=token)
    if torch.cuda.is_available():
        pipe.to(torch.device("cuda"))
    diar = pipe(str(audio))
    ann = getattr(diar, "speaker_diarization", diar)
    turns = [(t.start, t.end, spk) for t, _, spk in ann.itertracks(yield_label=True)]
    del pipe
    free_gpu()
    out = []
    for s in segments:
        best, best_ov = "SPEAKER_00", 0.0
        for a, b, spk in turns:
            ov = min(b, s["end"]) - max(a, s["start"])
            if ov > best_ov:
                best, best_ov = spk, ov
        out.append(dict(s, speaker=best))
    n = len({s["speaker"] for s in out})
    log(f"Diarizacao: {n} falante(s)")
    return out
