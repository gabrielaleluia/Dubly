#!/usr/bin/env python3
"""Dubly - pipeline de dublagem automatica com IA.

Uso:
  python dublar_v1.py --in VIDEO_OU_URL --tgt pt --outdir jobs/meu_job
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)

from asr import diarize, merge_fragments, transcribe  # noqa: E402
from catalog import CONTENT_TYPE_BY_ID, LANGUAGES, PARAKEET_DEFAULT, QUALITY_PRESETS  # noqa: E402
from common import (Pipeline, cuda_available, display_title, extract_audio, ffmpeg, ffprobe_duration, is_url,  # noqa: E402
                    download_media, log, media_title, read_json, write_json, write_srt)
from dub import metrics, mix, split, sync, translate, tts  # noqa: E402

VERSION = "0.1.0"

STEPS = [
    ("download", "Download"),
    ("extract", "Extração de áudio"),
    ("asr", "Transcrição"),
    ("translate", "Tradução"),
    ("split", "Divisão de segmentos"),
    ("tts", "Síntese de voz"),
    ("sync", "Sincronização"),
    ("concat", "Concatenação"),
    ("postprocess", "Pós-processamento"),
    ("mux", "Mux final"),
]

DEFAULTS = {
    "asr": "whisper", "whisper_model": "large-v3", "translator": "m2m100", "tts": "edge",
    "sync": "smart", "tolerance": 0.1, "maxstretch": 1.3, "maxdur": 10.0, "no_truncate": False,
    "diarize": False, "large_m2m": False, "ollama_model": "qwen2.5:14b",
}


def parse_args(argv=None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Dubly - dublagem automatica")
    p.add_argument("--in", dest="input", required=True, help="arquivo de video ou URL")
    p.add_argument("--outdir", default=".", help="pasta do job (saidas em dublado/ e dub_work/)")
    p.add_argument("--src", default="auto", help="idioma de origem (auto)")
    p.add_argument("--tgt", default="pt", choices=sorted(LANGUAGES), help="idioma de destino")
    p.add_argument("--qualidade", choices=sorted(QUALITY_PRESETS), default="balanceado")
    p.add_argument("--tipo", choices=sorted(CONTENT_TYPE_BY_ID), help="tipo de conteudo (aplica presets)")
    # ASR
    p.add_argument("--asr", choices=["whisper", "parakeet"])
    p.add_argument("--whisper-model", dest="whisper_model")
    p.add_argument("--parakeet-model", default=PARAKEET_DEFAULT)
    p.add_argument("--segment-pause", type=float, default=0.3)
    p.add_argument("--segment-max-words", type=int, default=15)
    p.add_argument("--no-merge", action="store_true", help="nao juntar frases cortadas")
    p.add_argument("--diarize", action="store_true", default=None)
    # traducao
    p.add_argument("--tradutor", dest="translator", choices=["m2m100", "ollama"])
    p.add_argument("--large-m2m", dest="large_m2m", action="store_true", default=None)
    p.add_argument("--ollama-model", dest="ollama_model")
    p.add_argument("--no-truncate", dest="no_truncate", action="store_true", default=None)
    # TTS
    p.add_argument("--tts", choices=["edge", "bark", "xtts", "piper"])
    p.add_argument("--voz", help="voz padrao")
    p.add_argument("--vozes-falantes", help='JSON {"SPEAKER_00": "pt-BR-AntonioNeural"}')
    p.add_argument("--clonar-voz", action="store_true", help="clonar a voz original (XTTS)")
    p.add_argument("--amostra-voz", help="arquivo de amostra para clonagem (padrao: 10 s do original)")
    p.add_argument("--texttemp", type=float, default=0.7)
    p.add_argument("--wavetemp", type=float, default=0.5)
    p.add_argument("--fade", type=float, default=10.0, help="fade in/out em ms")
    # sincronizacao
    p.add_argument("--sync", choices=["smart", "fit", "pad", "none", "extend"])
    p.add_argument("--tolerance", type=float)
    p.add_argument("--maxstretch", type=float)
    p.add_argument("--maxdur", type=float)
    p.add_argument("--no-rubberband", action="store_true")
    # saida
    p.add_argument("--manter-fundo", action="store_true", help="separar e manter musica/ambiente (Demucs)")
    p.add_argument("--fundo-volume", type=float, default=0.8)
    p.add_argument("--bitrate", default="192k")
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--no-resume", action="store_true", help="ignorar checkpoint e recomecar")
    return p.parse_args(argv)


def resolve_config(a: argparse.Namespace) -> dict:
    """Precedencia: argumento explicito > tipo de conteudo > qualidade > padrao."""
    cfg = dict(DEFAULTS)
    cfg.update(QUALITY_PRESETS.get(a.qualidade, {}))
    if a.tipo:
        cfg.update(CONTENT_TYPE_BY_ID[a.tipo]["presets"])
    for k in DEFAULTS:
        v = getattr(a, k, None)
        if v is not None:
            cfg[k] = v
    if a.clonar_voz and a.tts is None:
        cfg["tts"] = "xtts"
    if a.qualidade == "maximo" and a.tts is None and a.clonar_voz:
        cfg["tts"] = "xtts"
    if cfg["asr"] == "parakeet" and a.src not in ("auto", "en"):
        log("Aviso: Parakeet so transcreve ingles; usando Whisper")
        cfg["asr"] = "whisper"
    return cfg


def shift_fn(segments: list[dict], sync_info: list[dict]):
    """Mapeia tempo original -> tempo no video final (modo extend)."""
    marks = [(seg["end"], s.get("extend", 0.0)) for seg, s in zip(segments, sync_info) if s.get("extend")]

    def f(t: float) -> float:
        return t + sum(e for at, e in marks if at <= t + 1e-6)
    return f


def main(argv=None) -> int:
    a = parse_args(argv)
    cfg = resolve_config(a)
    outdir = Path(a.outdir).resolve()
    work = outdir / "dub_work"
    final = outdir / "dublado"
    final.mkdir(parents=True, exist_ok=True)
    log(f"Dubly v{VERSION} | GPU: {'sim' if cuda_available() else 'nao'}")
    log("Configuracao: " + json.dumps(cfg, ensure_ascii=False))

    pipe = Pipeline(STEPS, work, resume=not a.no_resume)
    state_path = work / "state.json"
    state = read_json(state_path, {}) or {}

    # 1. download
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
    write_json(state_path, state)

    # 2. extracao de audio
    audio = work / "audio.wav"
    if pipe.is_done("extract") and audio.exists():
        pipe.skip("extract", "(checkpoint)")
    else:
        with pipe.step("extract"):
            extract_audio(video, audio, 48000)
    total_dur = ffprobe_duration(video) or ffprobe_duration(audio)

    # 3. ASR
    asr_json = work / "asr.json"
    if pipe.is_done("asr") and asr_json.exists():
        asr = read_json(asr_json)
        pipe.skip("asr", "(checkpoint: asr.json)")
    else:
        with pipe.step("asr"):
            model = a.parakeet_model if cfg["asr"] == "parakeet" else cfg["whisper_model"]
            res = transcribe(audio, cfg["asr"], model, None if a.src == "auto" else a.src,
                             a.segment_pause, a.segment_max_words)
            segs = res["segments"]
            if not segs:
                raise RuntimeError("Erro: nenhuma fala detectada no video")
            if cfg["diarize"]:
                segs = diarize(audio, segs)
            if not a.no_merge:
                before = len(segs)
                segs = merge_fragments(segs, 15.0)
                log(f"Fusao de frases: {before} -> {len(segs)} segmentos")
            asr = {"language": res["language"], "segments": segs}
            write_json(asr_json, asr)
    src = asr["language"] if a.src == "auto" else a.src
    write_srt(asr["segments"], final / "legenda_orig.srt", "text")

    # 4. traducao
    trad_json = work / "asr_trad.json"
    if pipe.is_done("translate") and trad_json.exists():
        trad = read_json(trad_json)
        pipe.skip("translate", "(checkpoint: asr_trad.json)")
    else:
        with pipe.step("translate"):
            log(f"Traduzindo {src} -> {a.tgt} com {cfg['translator']}")
            trad = translate.translate_segments(asr["segments"], src, a.tgt, cfg["translator"],
                                                cfg["large_m2m"], cfg["ollama_model"], cfg["no_truncate"])
            write_json(trad_json, trad)

    # 5. split
    split_json = work / "segments.json"
    if pipe.is_done("split") and split_json.exists():
        segments = read_json(split_json)
        pipe.skip("split", "(checkpoint)")
    else:
        with pipe.step("split"):
            segments = split.split_long(trad, cfg["maxdur"])
            log(f"Segmentos para sintese: {len(segments)}")
            write_json(split_json, segments)

    # 6. TTS (reaproveita seg_XXXX.wav existentes)
    sample = None
    if cfg["tts"] == "xtts":
        sample = Path(a.amostra_voz) if a.amostra_voz else work / "voice_sample.wav"
        if not sample.exists():
            first = asr["segments"][0]["start"]
            ffmpeg("-ss", f"{first:.2f}", "-t", "10", "-i", str(audio), "-ac", "1", "-ar", "24000", str(sample))
    spk_voices = json.loads(a.vozes_falantes) if a.vozes_falantes else None
    if pipe.is_done("tts") and all(tts.seg_path(work, i).exists() for i in range(len(segments))):
        pipe.skip("tts", "(checkpoint: seg_XXXX.wav)")
        voices = state.get("voices", {})
    else:
        with pipe.step("tts"):
            voices = tts.synthesize(segments, work, cfg["tts"], a.tgt, a.voz, spk_voices, a.fade, sample,
                                    a.texttemp, a.wavetemp, a.seed)
        state["voices"] = voices
        write_json(state_path, state)

    # 7. sincronizacao
    sync_json = work / "sync.json"
    synced = [work / "synced" / f"seg_{i:04d}.wav" for i in range(len(segments))]
    if pipe.is_done("sync") and sync_json.exists() and all(f.exists() for f in synced):
        sync_info = read_json(sync_json)
        pipe.skip("sync", "(checkpoint)")
    else:
        with pipe.step("sync"):
            sync_info = []
            for i, seg in enumerate(segments):
                target = seg["end"] - seg["start"]
                if i + 1 < len(segments) and cfg["sync"] in ("pad", "none"):
                    target = segments[i + 1]["start"] - seg["start"]
                sync_info.append(sync.sync_segment(tts.seg_path(work, i), synced[i], target, cfg["sync"],
                                                   cfg["tolerance"], cfg["maxstretch"], not a.no_rubberband))
            write_json(sync_json, sync_info)

    # 8. concatenacao
    dub_raw = work / "dub_raw.wav"
    if pipe.is_done("concat") and dub_raw.exists():
        pipe.skip("concat", "(checkpoint)")
    else:
        with pipe.step("concat"):
            files = mix.build_timeline(segments, synced, work)
            tail = max(0.0, total_dur - segments[-1]["end"]) if segments else 0.0
            mix.concat(files, dub_raw, tail)

    # 9. pos-processo
    extensions = [(seg["end"], s["extend"]) for seg, s in zip(segments, sync_info) if s.get("extend")]
    dub_final = work / "dub_final.wav"
    if pipe.is_done("postprocess") and dub_final.exists():
        pipe.skip("postprocess", "(checkpoint)")
    else:
        with pipe.step("postprocess"):
            bg = mix.separate_background(audio, work) if a.manter_fundo else None
            mix.postprocess(dub_raw, dub_final, 0.84, bg, a.fundo_volume, extensions if cfg["sync"] == "extend" else None)

    # 10. mux
    with pipe.step("mux"):
        out_video = final / "video_dublado.mp4"
        if cfg["sync"] == "extend":
            result = mix.mux_extended(video, dub_final, out_video, extensions, a.bitrate)
        else:
            result = mix.mux(video, dub_final, out_video, a.bitrate)
        f = shift_fn(segments, sync_info)
        write_srt([dict(s, start=f(s["start"]), end=f(s["end"])) for s in segments],
                  final / "legenda_trad.srt", "text_trad")
        if extensions:
            write_srt([dict(s, start=f(s["start"]), end=f(s["end"])) for s in asr["segments"]],
                      final / "legenda_orig.srt", "text")

    m = metrics.write_reports(final, segments, sync_info,
                              {**cfg, "src": src, "tgt": a.tgt, "input": a.input, "version": VERSION},
                              pipe.times, {"title": state.get("title"), "voices": voices})
    write_json(final / "summary.json", {
        "title": state.get("title"), "src": src, "tgt": a.tgt, "duration": total_dur,
        "segments": len(segments), "output": result.name,
        "preview": " ".join(s["text_trad"] for s in segments[:5])[:400],
    })
    log(f"Metricas: {m['within_10pct']}% dos segmentos dentro de 10% da duracao alvo")
    log(f"[RESULT] {result}")
    log("Concluido!")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
    except Exception as exc:  # mostra o erro real no log do job
        import traceback
        traceback.print_exc()
        print(f"ERROR: {exc}", flush=True)
        sys.exit(1)
