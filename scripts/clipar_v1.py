#!/usr/bin/env python3
"""Clipar v1: corta clipes por timestamps (manual) ou escolhidos por IA (viral).

Uso:
  python clipar_v1.py --in VIDEO_OU_URL --outdir jobs/x --mode manual --timestamps "00:10-00:45, 01:20-02:00"
  python clipar_v1.py --in VIDEO_OU_URL --outdir jobs/x --mode viral --num-clips 5 --llm-provider ollama
"""
from __future__ import annotations

import argparse
import os
import re
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)

from common import (Pipeline, display_title, download_media, extract_audio, ffmpeg, ffprobe_duration, fmt_ts,  # noqa: E402
                    is_url, log, media_title, parse_ranges, read_json, write_json)

MANUAL_STEPS = [("download", "Download"), ("cut", "Cortes"), ("zip", "Compactação")]
VIRAL_STEPS = [("download", "Download"), ("extract", "Extração de áudio"), ("asr", "Transcrição"),
               ("analyze", "Análise viral (IA)"), ("cut", "Cortes"), ("zip", "Compactação")]

VIRAL_PROMPT = """Voce e um editor de videos especialista em conteudo viral para Shorts, Reels e TikTok.
Abaixo esta a transcricao de um video com timestamps em segundos.
Escolha os {n} melhores trechos para clipes virais. Regras:
- Cada clipe deve ter entre {min_d} e {max_d} segundos.
- O clipe deve fazer sentido sozinho: comeco e fim em frases completas.
- Prefira ganchos fortes, momentos engracados, polemicos, emocionantes ou muito uteis.
- Os clipes nao podem se sobrepor.
- Titulo e descricao no idioma da transcricao.
Responda SOMENTE com JSON neste formato:
{{"clips": [{{"start": 12.5, "end": 58.0, "title": "titulo curto", "description": "por que viraliza"}}]}}

TRANSCRICAO:
{transcript}"""


def safe_name(s: str, maxlen: int = 50) -> str:
    s = re.sub(r"[^\w\- ]+", "", s, flags=re.UNICODE).strip().replace(" ", "_")
    return (s[:maxlen] or "clip").strip("_")


def cut_clip(video: Path, start: float, end: float, out: Path) -> None:
    ffmpeg("-ss", f"{start:.3f}", "-i", str(video), "-t", f"{end - start:.3f}", "-map", "0:v:0?", "-map", "0:a:0?",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-c:a", "aac", "-b:a", "192k",
           "-movflags", "+faststart", str(out))


def compact_transcript(segs: list[dict], max_chars: int = 60000) -> str:
    lines = [f"[{s['start']:.1f}-{s['end']:.1f}] {s['text']}" for s in segs]
    text = "\n".join(lines)
    if len(text) <= max_chars:
        return text
    # agrupa segmentos vizinhos para caber no contexto sem perder trechos
    group = len(text) // max_chars + 1
    merged = []
    for i in range(0, len(segs), group):
        g = segs[i:i + group]
        merged.append(f"[{g[0]['start']:.1f}-{g[-1]['end']:.1f}] " + " ".join(x["text"] for x in g))
    return "\n".join(merged)


def snap_clips(clips: list[dict], segs: list[dict], min_d: float, max_d: float, total: float) -> list[dict]:
    """Ajusta inicio/fim as fronteiras de fala e aplica limites de duracao."""
    out = []
    starts = [s["start"] for s in segs] or [0.0]
    ends = [s["end"] for s in segs] or [total]
    for c in clips:
        try:
            a, b = float(c["start"]), float(c["end"])
        except (KeyError, TypeError, ValueError):
            continue
        a = min(starts, key=lambda x: abs(x - a))
        b = min(ends, key=lambda x: abs(x - b))
        if b - a < min_d:
            b = min(total, a + min_d)
        if b - a > max_d:
            b = a + max_d
        if b <= a:
            continue
        if any(not (b <= o["start"] or a >= o["end"]) for o in out):
            continue
        out.append({"start": round(a, 2), "end": round(b, 2),
                    "title": str(c.get("title") or f"Clipe {len(out) + 1}")[:120],
                    "description": str(c.get("description") or "")[:600]})
    return sorted(out, key=lambda x: x["start"])


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Cortar clipes")
    p.add_argument("--in", dest="input", required=True)
    p.add_argument("--outdir", default=".")
    p.add_argument("--mode", choices=["manual", "viral"], default="manual")
    p.add_argument("--timestamps", default="", help="'MM:SS-MM:SS, MM:SS-MM:SS'")
    p.add_argument("--num-clips", type=int, default=5)
    p.add_argument("--min-duration", type=float, default=30)
    p.add_argument("--max-duration", type=float, default=120)
    p.add_argument("--llm-provider", default="ollama")
    p.add_argument("--llm-model")
    p.add_argument("--llm-api-key")
    p.add_argument("--llm-base-url")
    p.add_argument("--whisper-model", default="large-v3")
    p.add_argument("--no-resume", action="store_true")
    a = p.parse_args(argv)

    if a.mode == "manual":
        ranges = parse_ranges(a.timestamps)
        if not ranges:
            raise SystemExit("Erro: informe --timestamps no modo manual")
    steps = MANUAL_STEPS if a.mode == "manual" else VIRAL_STEPS

    outdir = Path(a.outdir).resolve()
    work = outdir / "clip_work"
    final = outdir / "clips"
    final.mkdir(parents=True, exist_ok=True)
    pipe = Pipeline(steps, work, resume=not a.no_resume)
    state = read_json(work / "state.json", {}) or {}

    video = Path(state["video"]) if state.get("video") else None
    if pipe.is_done("download") and video and video.exists():
        pipe.skip("download", "(checkpoint)")
    elif is_url(a.input):
        with pipe.step("download"):
            video = download_media(a.input, work / "source")
            state.update(video=str(video), title=media_title(work / "source", video.stem))
    else:
        video = Path(a.input).resolve()
        if not video.exists():
            raise SystemExit(f"Erro: arquivo nao encontrado: {a.input}")
        state.update(video=str(video), title=display_title(video))
        pipe.skip("download", "(arquivo local)")
    write_json(work / "state.json", state)
    total = ffprobe_duration(video)

    if a.mode == "manual":
        clips = [{"start": s, "end": min(e, total or e), "title": f"Clipe {i + 1}",
                  "description": f"Trecho de {fmt_ts(s)} a {fmt_ts(e)}"} for i, (s, e) in enumerate(ranges)]
    else:
        from asr import merge_fragments, transcribe
        from llm import chat, extract_json

        audio = work / "audio.wav"
        if pipe.is_done("extract") and audio.exists():
            pipe.skip("extract", "(checkpoint)")
        else:
            with pipe.step("extract"):
                extract_audio(video, audio, 16000)
        asr_json = work / "asr.json"
        if pipe.is_done("asr") and asr_json.exists():
            res = read_json(asr_json)
            pipe.skip("asr", "(checkpoint)")
        else:
            with pipe.step("asr"):
                res = transcribe(audio, "whisper", a.whisper_model)
                res["segments"] = merge_fragments(res["segments"], 15.0)
                write_json(asr_json, res)
        clips_json = work / "viral_clips.json"
        if pipe.is_done("analyze") and clips_json.exists():
            clips = read_json(clips_json)
            pipe.skip("analyze", "(checkpoint)")
        else:
            with pipe.step("analyze"):
                prompt = VIRAL_PROMPT.format(n=a.num_clips, min_d=int(a.min_duration), max_d=int(a.max_duration),
                                             transcript=compact_transcript(res["segments"]))
                log(f"Analise viral com {a.llm_provider} ({a.llm_model or 'modelo padrao'})")
                key = a.llm_api_key or os.environ.get("LLM_API_KEY") or None
                try:
                    raw = chat(prompt, a.llm_provider, a.llm_model, key, a.llm_base_url,
                               temperature=0.4, json_mode=True)
                finally:
                    if a.llm_provider == "ollama":
                        from catalog import LLM_PROVIDER_BY_ID
                        from llm import ollama_unload
                        ollama_unload(a.llm_model or LLM_PROVIDER_BY_ID["ollama"]["default_model"])
                data = extract_json(raw)
                items = data.get("clips", data) if isinstance(data, dict) else data
                clips = snap_clips(items if isinstance(items, list) else [], res["segments"],
                                   a.min_duration, a.max_duration, total)[: a.num_clips]
                if not clips:
                    raise RuntimeError("Erro: o LLM nao retornou clipes validos")
                write_json(clips_json, clips)

    with pipe.step("cut"):
        meta = []
        for i, c in enumerate(clips, 1):
            name = f"clip_{i:02d}_{safe_name(c['title'])}.mp4"
            out = final / name
            if not out.exists():
                cut_clip(video, c["start"], c["end"], out)
            log(f"[cut] {int(i / len(clips) * 100)}% {name}")
            meta.append({**c, "file": name, "start_ts": fmt_ts(c["start"]), "end_ts": fmt_ts(c["end"]),
                         "duration": round(c["end"] - c["start"], 2)})
        write_json(final / "clips_metadata.json", {"source_title": state.get("title"), "mode": a.mode,
                                                    "clips": meta})

    with pipe.step("zip"):
        zpath = final / "clips.zip"
        with zipfile.ZipFile(zpath, "w", zipfile.ZIP_STORED) as z:
            for m in meta:
                z.write(final / m["file"], m["file"])
            z.write(final / "clips_metadata.json", "clips_metadata.json")
    log(f"[RESULT] {zpath}")
    log("Concluido!")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        import traceback
        traceback.print_exc()
        print(f"ERROR: {exc}", flush=True)
        sys.exit(1)
