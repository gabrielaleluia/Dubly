#!/usr/bin/env python3
"""Transcrever v1: download -> extracao -> transcricao -> exportacao (SRT, TXT, JSON).

Uso:
  python transcrever_v1.py --in VIDEO_OU_URL --outdir jobs/meu_job [--asr whisper --model large-v3]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)

from asr import diarize, merge_fragments, transcribe  # noqa: E402
from catalog import PARAKEET_DEFAULT  # noqa: E402
from common import (Pipeline, display_title, extract_audio, ffprobe_duration, is_url, download_media, log,  # noqa: E402
                    media_title, read_json, write_json, write_srt, fmt_ts)

STEPS = [("download", "Download"), ("extract", "Extração de áudio"),
         ("asr", "Transcrição"), ("export", "Exportação")]


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Transcrever video/audio")
    p.add_argument("--in", dest="input", required=True)
    p.add_argument("--outdir", default=".")
    p.add_argument("--asr", choices=["whisper", "parakeet"], default="whisper")
    p.add_argument("--model", default="large-v3")
    p.add_argument("--lang", default="auto")
    p.add_argument("--diarize", action="store_true")
    p.add_argument("--no-merge", action="store_true")
    p.add_argument("--segment-pause", type=float, default=0.3)
    p.add_argument("--segment-max-words", type=int, default=15)
    p.add_argument("--no-resume", action="store_true")
    a = p.parse_args(argv)

    outdir = Path(a.outdir).resolve()
    work = outdir / "trans_work"
    final = outdir / "transcription"
    final.mkdir(parents=True, exist_ok=True)
    pipe = Pipeline(STEPS, work, resume=not a.no_resume)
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
            model = a.model if a.asr == "whisper" else (a.model if "parakeet" in a.model else PARAKEET_DEFAULT)
            res = transcribe(audio, a.asr, model, None if a.lang == "auto" else a.lang,
                             a.segment_pause, a.segment_max_words)
            segs = res["segments"]
            if a.diarize:
                segs = diarize(audio, segs)
            if not a.no_merge:
                segs = merge_fragments(segs, 15.0)
            res["segments"] = segs
            write_json(asr_json, res)

    with pipe.step("export"):
        segs = res["segments"]
        write_srt(segs, final / "transcript.srt")
        txt_lines = []
        for s in segs:
            spk = f"[{s['speaker']}] " if s.get("speaker") else ""
            txt_lines.append(f"[{fmt_ts(s['start'])}] {spk}{s['text']}")
        (final / "transcript.txt").write_text("\n".join(txt_lines) + "\n", encoding="utf-8")
        write_json(final / "transcript.json", res)
        full = " ".join(s["text"] for s in segs)
        title = state.get("title") or (segs[0]["text"][:80] if segs else "")
        write_json(final / "transcript_summary.json", {
            "title": title, "language": res.get("language"), "duration": ffprobe_duration(audio),
            "num_segments": len(segs), "num_words": len(full.split()), "preview": full[:600],
        })
    log(f"[RESULT] {final / 'transcript.srt'}")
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
