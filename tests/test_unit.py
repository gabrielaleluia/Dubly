"""Testes unitarios da logica pura (sem GPU, sem modelos).

Rodar: python -m pytest tests/test_unit.py -q
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
os.environ.setdefault("JOBS_DIR", tempfile.mkdtemp(prefix="dubly_jobs_"))
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "api"))

import pytest  # noqa: E402

from asr import group_words, is_incomplete, merge_fragments  # noqa: E402
from common import Pipeline, parse_ranges, read_json, srt_time  # noqa: E402
from dub.split import split_long  # noqa: E402
from dub.sync import atempo_chain  # noqa: E402
from dub.textfix import (clean_llm_translation, fit_to_duration, protect_terms,  # noqa: E402
                         remove_fillers, restore_terms)
from llm import extract_json  # noqa: E402


# --------------------------------------------------------------- common
def test_parse_ranges():
    assert parse_ranges("00:10-00:45, 1:02:00-1:03:30") == [(10, 45), (3720, 3810)]
    assert parse_ranges("0:05-0:07;0:09-0:12") == [(5, 7), (9, 12)]


@pytest.mark.parametrize("bad", ["00:10", "00:45-00:10", "aa:bb-00:10"])
def test_parse_ranges_invalid(bad):
    with pytest.raises(ValueError):
        parse_ranges(bad)


def test_srt_time():
    assert srt_time(3723.456) == "01:02:03,456"


def test_checkpoint_resume(tmp_path):
    steps = [("a", "A"), ("b", "B"), ("c", "C")]
    p = Pipeline(steps, tmp_path)
    with p.step("a"):
        pass
    ck = read_json(tmp_path / "checkpoint.json")
    assert ck["last_step"] == "a" and ck["last_step_num"] == 1 and ck["next_step"] == "b"
    assert "timestamp" in ck
    p2 = Pipeline(steps, tmp_path)  # nova execucao le o checkpoint
    assert p2.is_done("a") and not p2.is_done("b")
    p3 = Pipeline(steps, tmp_path, resume=False)
    assert not p3.is_done("a")


def test_failed_step_not_checkpointed(tmp_path):
    p = Pipeline([("a", "A"), ("b", "B")], tmp_path)
    with p.step("a"):
        pass
    with pytest.raises(RuntimeError):
        with p.step("b"):
            raise RuntimeError("falhou")
    assert Pipeline([("a", "A"), ("b", "B")], tmp_path).last_done == 1


# --------------------------------------------------------------- asr
def test_merge_fragments_joins_incomplete():
    segs = [
        {"start": 0, "end": 2, "text": "Hoje vamos falar sobre o"},
        {"start": 2, "end": 4, "text": "novo recurso,"},
        {"start": 4, "end": 6, "text": "que e muito util."},
        {"start": 6, "end": 8, "text": "Outra frase."},
    ]
    out = merge_fragments(segs)
    assert len(out) == 2
    assert out[0]["text"] == "Hoje vamos falar sobre o novo recurso, que e muito util."
    assert out[0]["end"] == 6


def test_merge_fragments_respects_max_and_speaker():
    segs = [{"start": 0, "end": 10, "text": "and"}, {"start": 10, "end": 20, "text": "then."}]
    assert len(merge_fragments(segs, max_dur=15)) == 2
    segs = [{"start": 0, "end": 1, "text": "Hello,", "speaker": "A"}, {"start": 1, "end": 2, "text": "hi.", "speaker": "B"}]
    assert len(merge_fragments(segs)) == 2


def test_is_incomplete():
    assert is_incomplete("we went to the")
    assert not is_incomplete("Done.")


def test_group_words_by_pause():
    words = [{"word": "Hello", "start": 0, "end": 0.4}, {"word": "world.", "start": 0.5, "end": 0.9},
             {"word": "Next", "start": 2.0, "end": 2.3}]
    segs = group_words(words, pause=0.3, max_words=15)
    assert [s["text"] for s in segs] == ["Hello world.", "Next"]


# --------------------------------------------------------------- dub
def test_split_long_proportional():
    seg = {"start": 0.0, "end": 24.0, "speaker": "S1", "text": "x",
           "text_trad": "Primeira parte da fala. Segunda parte da fala. Terceira parte aqui."}
    out = split_long([seg], maxdur=10)
    assert len(out) >= 2
    assert out[0]["start"] == 0.0 and out[-1]["end"] == 24.0
    assert all(o["speaker"] == "S1" for o in out)
    assert all(out[i]["end"] == out[i + 1]["start"] for i in range(len(out) - 1))


def test_protect_and_restore_terms():
    text, mapping = protect_terms("Install Docker and open the API dashboard")
    assert "Docker" not in text and mapping
    assert restore_terms(text, mapping) == "Install Docker and open the API dashboard"


def test_fit_to_duration():
    long = "Basicamente " + "palavra " * 40
    cut = fit_to_duration(long, 2.0, "pt")
    assert len(cut) <= 2.0 * 14 * 1.25 + 1
    assert "Basicamente" not in cut
    assert fit_to_duration(long, 2.0, "pt", no_truncate=True).lower().count("palavra") == 40


def test_apply_fixes_spacing():
    from dub.textfix import apply_fixes
    assert apply_fixes("Olá a todos.Hoje vamos usar Node.js.", "pt") == "Olá a todos. Hoje vamos usar Node.js."


def test_pipeline_is_protected():
    text, mapping = protect_terms("Today we test the dubbing pipeline.")
    assert "pipeline" not in text and restore_terms(text, mapping) == "Today we test the dubbing pipeline."


def test_remove_fillers():
    assert remove_fillers("Então, basicamente funciona.", "pt") == "Funciona."


def test_clean_llm_translation():
    raw = "<think>hmm</think>Tradução: \"Olá, mundo!\"\n(Nota: traduzido literalmente)"
    assert clean_llm_translation(raw, "Hello, world!") == "Olá, mundo!"


def test_atempo_chain():
    assert atempo_chain(4.0).count("atempo") == 2
    assert atempo_chain(0.25).count("atempo") == 2
    assert atempo_chain(1.3) == "atempo=1.30000"


def test_extract_json():
    assert extract_json('Claro!\n```json\n{"clips": [{"start": 1}]}\n```') == {"clips": [{"start": 1}]}


# --------------------------------------------------------------- api
def test_progress_parse_log():
    import progress
    steps = progress.STEP_DEFS["dub"]
    log = [
        "[STEP 1/10] download | Download",
        "[download]  52.3% of ~10.00MiB at 1.00MiB/s ETA 00:05",
        "[STEP_DONE] download 12.50",
        "[STEP_SKIP] extract (checkpoint)",
        "[STEP 3/10] asr | Transcrição",
        "[asr] 50%",
    ]
    p = progress.parse_log(log, steps)
    assert p["current_step"] == "asr"
    assert p["stage_times"] == {"download": 12.5}
    assert p["percent"] == pytest.approx(25.0)
    statuses = {s["id"]: s["status"] for s in p["steps"]}
    assert statuses["download"] == "done" and statuses["extract"] == "skipped" and statuses["asr"] == "running"


def test_progress_ytdlp_fine():
    import progress
    p = progress.parse_log(["[STEP 1/1] download | Download", "[download]  40.0% of 5MiB ETA 00:10"],
                           progress.STEP_DEFS["download"])
    assert p["percent"] == pytest.approx(40.0)
    assert p["tool"]["tool"] == "yt-dlp"


def test_error_from_log():
    import progress
    lines = ["ok", "Traceback (most recent call last):", "  File x", "ERROR: modelo nao encontrado", "fim"]
    assert progress.error_from_log(lines) == "ERROR: modelo nao encontrado"


def test_sanitize_filename():
    from uploads import sanitize_filename
    assert sanitize_filename("../../etc/pass wd.MP4") == "pass_wd.mp4"
    assert sanitize_filename("Víde@ ção!.mkv") == "Vide_cao.mkv"
    assert sanitize_filename("") == "video"


def test_build_args_dub():
    from job_manager import build_args
    job = {"type": "dub", "input": "/x/in.mp4", "config": {
        "tgt": "pt", "tipo": "curso", "sync": "smart", "maxstretch": 2.0, "no_truncate": True,
        "merge_sentences": False, "vozes_falantes": {"SPEAKER_00": "pt-BR-AntonioNeural"}, "diarize": False}}
    args = build_args(job, Path("/jobs/1"))
    assert args[:4] == ["--in", "/x/in.mp4", "--outdir", str(Path("/jobs/1"))]
    assert "--no-truncate" in args and "--no-merge" in args and "--diarize" not in args
    assert args[args.index("--maxstretch") + 1] == "2.0"
    assert '"SPEAKER_00"' in args[args.index("--vozes-falantes") + 1]


def test_dub_cli_presets():
    sys.argv = ["x"]
    import dublar_v1 as d
    cfg = d.resolve_config(d.parse_args(["--in", "a.mp4", "--tipo", "narracao", "--maxstretch", "1.5"]))
    assert cfg["sync"] == "extend" and cfg["no_truncate"] is True
    assert cfg["maxstretch"] == 1.5  # argumento explicito vence o preset
    cfg = d.resolve_config(d.parse_args(["--in", "a.mp4", "--qualidade", "rapido"]))
    assert cfg["whisper_model"] == "medium"
