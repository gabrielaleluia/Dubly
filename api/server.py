"""Dubly - API REST + WebSocket."""
from __future__ import annotations

import asyncio
import json
import re
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Body, FastAPI, File, Form, HTTPException, Query, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse

import settings  # noqa: F401  (primeiro: coloca scripts/ no sys.path)
import catalog
import model_manager
import stats_tracker
import system_monitor
from job_manager import manager, tail_lines
from settings import API_VERSION, CORS_ORIGINS, EXECUTION_MODE, JOBS_DIR
from uploads import save_upload


@asynccontextmanager
async def lifespan(_app: FastAPI):
    await manager.start()
    yield
    await manager.stop()


app = FastAPI(title="Dubly API", version=API_VERSION, lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=CORS_ORIGINS, allow_credentials=False,
                   allow_methods=["*"], allow_headers=["*"])


# --------------------------------------------------------------------------- validacao
URL_RE = re.compile(r"^https?://[^\s]+$", re.I)


def _url(v: str | None) -> str:
    v = (v or "").strip()
    if not URL_RE.match(v):
        raise HTTPException(400, "Informe uma URL valida (http:// ou https://)")
    return v


def _validate(job_type: str, cfg: dict) -> dict:
    cfg = {k: v for k, v in cfg.items() if v is not None}
    langs = set(catalog.LANGUAGES)
    if job_type == "dub":
        if cfg.get("tgt", "pt") not in langs:
            raise HTTPException(400, "Idioma de destino invalido")
        if cfg.get("src", "auto") not in langs | {"auto"}:
            raise HTTPException(400, "Idioma de origem invalido")
        if cfg.get("tipo") and cfg["tipo"] not in catalog.CONTENT_TYPE_BY_ID:
            raise HTTPException(400, "Tipo de conteudo invalido")
        if cfg.get("tts") and cfg["tts"] not in {"edge", "bark", "xtts", "piper"}:
            raise HTTPException(400, "Motor de TTS invalido")
        if cfg.get("sync") and cfg["sync"] not in {"smart", "fit", "pad", "none", "extend"}:
            raise HTTPException(400, "Modo de sincronizacao invalido")
        if cfg.get("whisper_model") and cfg["whisper_model"] not in catalog.WHISPER_MODELS:
            raise HTTPException(400, "Modelo Whisper invalido")
        for k, lo, hi in (("maxstretch", 1.0, 4.0), ("tolerance", 0.0, 1.0), ("maxdur", 2.0, 60.0)):
            if k in cfg and not (lo <= float(cfg[k]) <= hi):
                raise HTTPException(400, f"{k} fora do intervalo {lo}-{hi}")
        if cfg.get("vozes_falantes") and not isinstance(cfg["vozes_falantes"], dict):
            raise HTTPException(400, "vozes_falantes deve ser um objeto")
    elif job_type == "transcribe":
        if cfg.get("asr") and cfg["asr"] not in {"whisper", "parakeet"}:
            raise HTTPException(400, "Motor de ASR invalido")
    elif job_type == "cut":
        mode = cfg.setdefault("mode", "manual")
        if mode not in {"manual", "viral"}:
            raise HTTPException(400, "Modo de corte invalido")
        if mode == "manual":
            from common import parse_ranges
            try:
                if not parse_ranges(cfg.get("timestamps", "")):
                    raise ValueError("nenhum intervalo")
            except ValueError as e:
                raise HTTPException(400, f"Timestamps invalidos: {e}") from e
        elif cfg.get("llm_provider", "ollama") not in catalog.LLM_PROVIDER_BY_ID:
            raise HTTPException(400, "Provedor de LLM invalido")
    elif job_type == "download":
        if cfg.get("quality", "best") not in {"best", "1080p", "720p", "480p", "audio"}:
            raise HTTPException(400, "Qualidade invalida")
    return cfg


def _parse_config(config_json: str) -> dict:
    try:
        cfg = json.loads(config_json or "{}")
    except ValueError as e:
        raise HTTPException(400, "config_json invalido") from e
    if not isinstance(cfg, dict):
        raise HTTPException(400, "config_json deve ser um objeto")
    return cfg


def _create(job_type: str, cfg: dict, input_value: str, source: str, filename: str | None = None) -> dict:
    secret = {"llm_api_key": cfg.pop("llm_api_key")} if cfg.get("llm_api_key") else None
    cfg = _validate(job_type, cfg)
    job = manager.create(job_type, cfg, input_value, source, filename, secret)
    return manager.public(job)


async def _create_from_upload(job_type: str, file: UploadFile, config_json: str) -> dict:
    cfg = _parse_config(config_json)
    secret_free = {k: v for k, v in cfg.items() if k != "llm_api_key"}
    _validate(job_type, dict(secret_free))  # valida antes de gravar o arquivo
    path = await save_upload(file)
    return _create(job_type, cfg, str(path), "upload", Path(file.filename or path.name).name)


# --------------------------------------------------------------------------- sistema
@app.get("/api/health")
async def health():
    return {"status": "ok", "version": API_VERSION, "execution_mode": EXECUTION_MODE}


@app.get("/api/system/status")
async def system_status():
    data = await asyncio.to_thread(system_monitor.status)
    o = await model_manager.ollama_status()
    data["ollama"] = {k: o[k] for k in ("running", "host", "in_container", "can_control", "hint")}
    data["ollama"]["models"] = len(o["models"])
    data["api"] = {"status": "online", "version": API_VERSION}
    data["queue"] = {"running": manager.current, "queued": len(manager.queue)}
    return data


@app.get("/api/stats")
async def stats():
    counts: dict[str, int] = {}
    for j in manager.jobs.values():
        counts[j["status"]] = counts.get(j["status"], 0) + 1
    return {"jobs": counts, "total": len(manager.jobs), "pipeline_stats": stats_tracker.load()}


# --------------------------------------------------------------------------- modelos
@app.get("/api/models/options")
async def models_options():
    opts = model_manager.options()
    try:
        opts["ollama_models"] = await model_manager.ollama_models()
    except Exception:
        opts["ollama_models"] = []
    return opts


@app.get("/api/models/ollama")
async def models_ollama():
    try:
        return {"models": await model_manager.ollama_models()}
    except Exception as e:
        raise HTTPException(503, f"Ollama indisponivel: {e}") from e


@app.post("/api/models/ollama/unload")
async def models_ollama_unload(payload: dict = Body(...)):
    model = payload.get("model")
    if not model:
        raise HTTPException(400, "Informe o modelo")
    await model_manager.ollama_unload(model)
    return {"ok": True}


@app.get("/api/ollama/status")
async def ollama_status():
    return await model_manager.ollama_status()


@app.post("/api/ollama/start")
async def ollama_start():
    try:
        return {"ok": True, "message": model_manager.ollama_start()}
    except RuntimeError as e:
        raise HTTPException(400, str(e)) from e


@app.post("/api/ollama/stop")
async def ollama_stop():
    try:
        return {"ok": True, "message": model_manager.ollama_stop()}
    except RuntimeError as e:
        raise HTTPException(400, str(e)) from e


@app.post("/api/ollama/pull")
async def ollama_pull(payload: dict = Body(...)):
    model = (payload.get("model") or "").strip()
    if not re.fullmatch(r"[\w.\-/:]+", model):
        raise HTTPException(400, "Nome de modelo invalido")
    asyncio.create_task(model_manager.ollama_pull(model))
    return {"ok": True, "model": model}


# --------------------------------------------------------------------------- criar jobs
@app.post("/api/jobs")
async def create_dub(payload: dict = Body(...)):
    cfg = dict(payload.get("config") or {})
    return _create("dub", cfg, _url(payload.get("url")), "url")


@app.post("/api/jobs/upload")
async def create_dub_upload(file: UploadFile = File(...), config_json: str = Form("{}")):
    return await _create_from_upload("dub", file, config_json)


@app.post("/api/jobs/transcribe")
async def create_transcribe(payload: dict = Body(...)):
    return _create("transcribe", dict(payload.get("config") or {}), _url(payload.get("url")), "url")


@app.post("/api/jobs/transcribe/upload")
async def create_transcribe_upload(file: UploadFile = File(...), config_json: str = Form("{}")):
    return await _create_from_upload("transcribe", file, config_json)


@app.post("/api/jobs/cut")
async def create_cut(payload: dict = Body(...)):
    return _create("cut", dict(payload.get("config") or {}), _url(payload.get("url")), "url")


@app.post("/api/jobs/cut/upload")
async def create_cut_upload(file: UploadFile = File(...), config_json: str = Form("{}")):
    return await _create_from_upload("cut", file, config_json)


@app.post("/api/jobs/download")
async def create_download(payload: dict = Body(...)):
    return _create("download", dict(payload.get("config") or {}), _url(payload.get("url")), "url")


# --------------------------------------------------------------------------- consultar
def _job(job_id: str) -> dict:
    job = manager.jobs.get(job_id)
    if not job:
        raise HTTPException(404, "Job nao encontrado")
    return job


def _file(job_id: str, rel: str, media_type: str | None = None, name: str | None = None) -> FileResponse:
    d = (JOBS_DIR / job_id).resolve()
    p = (d / rel).resolve()
    if d not in p.parents or not p.is_file():
        raise HTTPException(404, "Arquivo nao encontrado")
    return FileResponse(p, media_type=media_type, filename=name or p.name)


@app.get("/api/jobs")
async def list_jobs(type: str | None = None, status: str | None = None):
    jobs = manager.list()
    if type:
        jobs = [j for j in jobs if j["type"] == type]
    if status:
        jobs = [j for j in jobs if j["status"] == status]
    return {"jobs": jobs, "queue": manager.queue, "running": manager.current}


@app.get("/api/jobs/{job_id}")
async def get_job(job_id: str):
    job = _job(job_id)
    data = manager.public(job)
    data["summary"] = manager.summary(job)
    d = JOBS_DIR / job_id
    data["files"] = {
        "video": (d / "dublado/video_dublado.mp4").exists(),
        "audio": (d / "dublado/video_dublado.m4a").exists(),
        "subtitles_orig": (d / "dublado/legenda_orig.srt").exists(),
        "subtitles_trad": (d / "dublado/legenda_trad.srt").exists(),
        "metrics": (d / "dublado/quality_metrics.json").exists(),
        "transcript": (d / "transcription/transcript.srt").exists(),
        "clips": (d / "clips/clips_metadata.json").exists(),
        "download": (d / "download/download_info.json").exists(),
    }
    return data


@app.get("/api/jobs/{job_id}/logs")
async def get_logs(job_id: str, tail: int = Query(500, ge=1, le=20000)):
    _job(job_id)
    lines = tail_lines(JOBS_DIR / job_id / "output.log")
    # colapsa linhas repetidas de progresso do yt-dlp
    out: list[str] = []
    for ln in lines:
        if out and ln.startswith("[download]") and "%" in ln and out[-1].startswith("[download]") and "%" in out[-1]:
            out[-1] = ln
        else:
            out.append(ln)
    return {"lines": out[-tail:], "total": len(out)}


@app.get("/api/jobs/{job_id}/transcript")
async def get_transcript(job_id: str, format: str = Query("srt", pattern="^(srt|txt|json)$")):
    _job(job_id)
    media = {"srt": "application/x-subrip", "txt": "text/plain; charset=utf-8", "json": "application/json"}[format]
    return _file(job_id, f"transcription/transcript.{format}", media)


@app.get("/api/jobs/{job_id}/transcript-summary")
async def get_transcript_summary(job_id: str):
    _job(job_id)
    p = JOBS_DIR / job_id / "transcription/transcript_summary.json"
    if not p.exists():
        raise HTTPException(404, "Resumo nao disponivel")
    return JSONResponse(json.loads(p.read_text(encoding="utf-8")))


@app.get("/api/jobs/{job_id}/video-summary")
async def get_video_summary(job_id: str):
    s = manager.summary(_job(job_id))
    if not s:
        raise HTTPException(404, "Resumo nao disponivel")
    return s


@app.get("/api/jobs/{job_id}/subtitles")
async def get_subtitles(job_id: str, lang: str = Query("trad", pattern="^(orig|trad)$")):
    _job(job_id)
    return _file(job_id, f"dublado/legenda_{lang}.srt", "application/x-subrip", f"legenda_{lang}_{job_id}.srt")


@app.get("/api/jobs/{job_id}/metrics")
async def get_metrics(job_id: str):
    _job(job_id)
    p = JOBS_DIR / job_id / "dublado/quality_metrics.json"
    if not p.exists():
        raise HTTPException(404, "Metricas nao disponiveis")
    return JSONResponse(json.loads(p.read_text(encoding="utf-8")))


@app.get("/api/jobs/{job_id}/report/{name}")
async def get_report(job_id: str, name: str):
    _job(job_id)
    if name not in {"quality_metrics.json", "segments.csv", "logs.json"}:
        raise HTTPException(404, "Relatorio desconhecido")
    return _file(job_id, f"dublado/{name}")


@app.get("/api/jobs/{job_id}/clips")
async def get_clips(job_id: str):
    _job(job_id)
    p = JOBS_DIR / job_id / "clips/clips_metadata.json"
    if not p.exists():
        raise HTTPException(404, "Clipes nao disponiveis")
    return JSONResponse(json.loads(p.read_text(encoding="utf-8")))


@app.get("/api/jobs/{job_id}/clips/zip")
async def get_clips_zip(job_id: str):
    _job(job_id)
    return _file(job_id, "clips/clips.zip", "application/zip", f"clipes_{job_id}.zip")


@app.get("/api/jobs/{job_id}/clips/{name}")
async def get_clip(job_id: str, name: str):
    _job(job_id)
    if Path(name).name != name or not name.endswith(".mp4"):
        raise HTTPException(400, "Nome de clipe invalido")
    return _file(job_id, f"clips/{name}", "video/mp4")


@app.get("/api/jobs/{job_id}/download")
async def download_dubbed(job_id: str, inline: bool = False):
    job = _job(job_id)
    d = JOBS_DIR / job_id / "dublado"
    rel = "dublado/video_dublado.mp4" if (d / "video_dublado.mp4").exists() else "dublado/video_dublado.m4a"
    resp = _file(job_id, rel, "video/mp4" if rel.endswith(".mp4") else "audio/mp4",
                 f"{_safe_title(job)}_dublado{Path(rel).suffix}")
    if inline:
        resp.headers["content-disposition"] = "inline"
    return resp


@app.get("/api/jobs/{job_id}/download-file")
async def download_file(job_id: str, inline: bool = False):
    _job(job_id)
    info_p = JOBS_DIR / job_id / "download/download_info.json"
    if not info_p.exists():
        raise HTTPException(404, "Arquivo nao disponivel")
    info = json.loads(info_p.read_text(encoding="utf-8"))
    resp = _file(job_id, f"download/{info['filename']}")
    if inline:
        resp.headers["content-disposition"] = "inline"
    return resp


def _safe_title(job: dict) -> str:
    t = re.sub(r"[^\w\-]+", "_", str(job.get("title") or job["id"]), flags=re.UNICODE).strip("_")
    return t[:60] or job["id"]


# --------------------------------------------------------------------------- acoes
@app.post("/api/jobs/{job_id}/retry")
async def retry_job(job_id: str):
    _job(job_id)
    try:
        return manager.public(await manager.retry(job_id))
    except ValueError as e:
        raise HTTPException(400, str(e)) from e


@app.post("/api/jobs/{job_id}/move")
async def move_job(job_id: str, payload: dict = Body(...)):
    _job(job_id)
    if "position" in payload:
        pos = int(payload["position"]) - 1
    else:
        cur = manager.queue.index(job_id) if job_id in manager.queue else 0
        pos = cur + (-1 if payload.get("direction") == "up" else 1)
    try:
        return {"queue": await manager.move(job_id, pos)}
    except ValueError as e:
        raise HTTPException(400, str(e)) from e


@app.delete("/api/jobs/{job_id}")
async def delete_job(job_id: str, delete: bool = False):
    _job(job_id)
    if delete:
        await manager.delete(job_id)
        return {"ok": True, "deleted": True}
    return manager.public(await manager.cancel(job_id))


# --------------------------------------------------------------------------- websocket
@app.websocket("/ws/jobs/{job_id}")
async def ws_job(ws: WebSocket, job_id: str):
    await ws.accept()
    job = manager.jobs.get(job_id)
    if not job:
        await ws.send_json({"event": "error", "message": "Job nao encontrado"})
        await ws.close()
        return
    await manager.subscribe(job_id, ws)
    try:
        await ws.send_json({"event": "state", "job": manager.public(job)})
        while True:
            msg = await ws.receive_text()
            if msg.strip().lower() in ("ping", '{"type":"ping"}'):
                await ws.send_text("pong")
    except WebSocketDisconnect:
        pass
    finally:
        manager.unsubscribe(job_id, ws)


@app.get("/", response_class=PlainTextResponse)
async def root():
    return f"Dubly API v{API_VERSION} - veja /docs"
