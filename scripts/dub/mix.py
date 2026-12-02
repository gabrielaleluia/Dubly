"""Concatenacao, pos-processo (normalizacao + fundo opcional) e mux com o video."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import soundfile as sf

from common import ffmpeg, has_video_stream, log, run

SR = 24000


def build_timeline(segments: list[dict], synced: list[Path], work: Path) -> list[Path]:
    """Monta a lista de arquivos: silencio inicial, trechos e lacunas originais."""
    sil_dir = work / "silence"
    sil_dir.mkdir(parents=True, exist_ok=True)
    files: list[Path] = []
    prev_end = 0.0
    for i, (seg, f) in enumerate(zip(segments, synced)):
        gap = seg["start"] - prev_end
        if gap > 0.001:
            s = sil_dir / f"gap_{i:04d}.wav"
            sf.write(str(s), np.zeros(int(round(gap * SR)), dtype=np.float32), SR)
            files.append(s)
        files.append(f)
        prev_end = seg["end"]
    return files


def concat(files: list[Path], out: Path, tail: float = 0.0) -> Path:
    lst = out.with_suffix(".txt")
    lst.write_text("".join(f"file '{f.resolve().as_posix()}'\n" for f in files), encoding="utf-8")
    ffmpeg("-f", "concat", "-safe", "0", "-i", str(lst), "-ac", "1", "-ar", str(SR), "-c:a", "pcm_s16le", str(out))
    if tail > 0:
        data, _ = sf.read(str(out), dtype="float32")
        sf.write(str(out), np.concatenate([data, np.zeros(int(tail * SR), dtype=np.float32)]), SR)
    return out


def separate_background(audio: Path, work: Path) -> Path | None:
    """Separa voz e fundo com Demucs. Retorna o arquivo do fundo (sem voz)."""
    out_dir = work / "demucs"
    bg = next(out_dir.glob("**/no_vocals.wav"), None) if out_dir.exists() else None
    if bg:
        return bg
    try:
        run([sys.executable, "-m", "demucs", "--two-stems", "vocals", "-n", "htdemucs",
             "-o", str(out_dir), str(audio)])
    except RuntimeError as e:
        log(f"Aviso: Demucs falhou, o fundo original nao sera mantido: {e}")
        return None
    return next(out_dir.glob("**/no_vocals.wav"), None)


def postprocess(dub: Path, out: Path, peak: float = 0.84, background: Path | None = None,
                bg_volume: float = 0.8, extensions: list[tuple[float, float]] | None = None) -> Path:
    data, _ = sf.read(str(dub), dtype="float32")
    m = float(np.max(np.abs(data))) if len(data) else 0.0
    if m > 0:
        data = data * (peak / m)
    if background is not None:
        tmp = out.with_name("bg_24k.wav")
        ffmpeg("-i", str(background), "-ac", "1", "-ar", str(SR), str(tmp))
        bg, _ = sf.read(str(tmp), dtype="float32")
        if extensions:
            bg = _stretch_bg_with_gaps(bg, extensions)
        if len(bg) < len(data):
            bg = np.concatenate([bg, np.zeros(len(data) - len(bg), dtype=np.float32)])
        data = data + bg[: len(data)] * bg_volume
        m = float(np.max(np.abs(data)))
        if m > 0.99:
            data = data * (0.99 / m)
    sf.write(str(out), data, SR)
    return out


def _stretch_bg_with_gaps(bg: np.ndarray, extensions: list[tuple[float, float]]) -> np.ndarray:
    """No modo extend, insere silencio no fundo onde o video congela."""
    pieces, last = [], 0
    for at, extra in sorted(extensions):
        idx = int(at * SR)
        pieces += [bg[last:idx], np.zeros(int(extra * SR), dtype=np.float32)]
        last = idx
    pieces.append(bg[last:])
    return np.concatenate(pieces)


def mux(video: Path, audio: Path, out: Path, bitrate: str = "192k") -> Path:
    out.parent.mkdir(parents=True, exist_ok=True)
    if not has_video_stream(video):
        ffmpeg("-i", str(audio), "-c:a", "aac", "-b:a", bitrate, "-ar", str(SR), str(out.with_suffix(".m4a")))
        return out.with_suffix(".m4a")
    ffmpeg("-i", str(video), "-i", str(audio), "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy",
           "-c:a", "aac", "-b:a", bitrate, "-ar", str(SR), "-movflags", "+faststart", str(out))
    return out


def mux_extended(video: Path, audio: Path, out: Path, extensions: list[tuple[float, float]],
                 bitrate: str = "192k") -> Path:
    """Congela quadros (tpad clone) nos pontos em que a fala excede o trecho original."""
    exts = [(t, e) for t, e in sorted(extensions) if e > 0.05]
    if not exts or not has_video_stream(video):
        return mux(video, audio, out, bitrate)
    out.parent.mkdir(parents=True, exist_ok=True)
    filters, labels, last = [], [], 0.0
    for k, (at, extra) in enumerate(exts):
        filters.append(f"[0:v]trim=start={last:.3f}:end={at:.3f},setpts=PTS-STARTPTS,"
                       f"tpad=stop_mode=clone:stop_duration={extra:.3f}[v{k}]")
        labels.append(f"[v{k}]")
        last = at
    k = len(exts)
    filters.append(f"[0:v]trim=start={last:.3f},setpts=PTS-STARTPTS[v{k}]")
    labels.append(f"[v{k}]")
    filters.append("".join(labels) + f"concat=n={len(labels)}:v=1:a=0[vout]")
    script = out.with_name("extend_filter.txt")
    script.write_text(";\n".join(filters), encoding="utf-8")
    log(f"Modo extend: {len(exts)} congelamento(s) de quadro, recodificando o video")
    ffmpeg("-i", str(video), "-i", str(audio), "-filter_complex_script", str(script),
           "-map", "[vout]", "-map", "1:a:0", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
           "-c:a", "aac", "-b:a", bitrate, "-ar", str(SR), "-movflags", "+faststart", str(out))
    return out
