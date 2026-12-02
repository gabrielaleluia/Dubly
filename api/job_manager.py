"""Fila de jobs com um worker, execucao em subprocesso e persistencia em disco.

Cada job vive em jobs/{id}/:
  config.json        registro do job (tipo, status, configuracao, datas, erro)
  output.log         stdout + stderr do script
  stage_times.json   segundos por etapa
  dub_work/ ...      checkpoint e arquivos intermediarios (retomada)
"""
from __future__ import annotations

import asyncio
import contextlib
import datetime as dt
import json
import os
import secrets
import shutil
import signal
import sys
import time
from pathlib import Path
from typing import Any

from fastapi import WebSocket

import progress as prog
import stats_tracker
from settings import (DOCKER_IMAGE, EXECUTION_MODE, JOBS_DIR, JOBS_HOST_DIR, PROGRESS_INTERVAL,
                      SCRIPTS_DIR, UPLOADS_DIR)
from system_monitor import device_label

SCRIPTS = {"dub": "dublar_v1.py", "transcribe": "transcrever_v1.py", "cut": "clipar_v1.py",
           "download": "baixar_v1.py"}
OUTPUTS = {
    "dub": ["dublado/video_dublado.mp4", "dublado/video_dublado.m4a"],
    "transcribe": ["transcription/transcript.srt"],
    "cut": ["clips/clips.zip"],
    "download": ["download/download_info.json"],
}
TERMINAL = {"completed", "failed", "cancelled"}


def now() -> str:
    return dt.datetime.now().isoformat(timespec="seconds")


def new_id() -> str:
    return dt.datetime.now().strftime("%Y%m%d-%H%M%S-") + secrets.token_hex(2)


def _flag(args: list[str], cfg: dict, key: str, flag: str) -> None:
    if cfg.get(key):
        args.append(flag)


def _opt(args: list[str], cfg: dict, key: str, flag: str) -> None:
    v = cfg.get(key)
    if v not in (None, "", []):
        args += [flag, str(v)]


def build_args(job: dict, job_dir: Path) -> list[str]:
    """Converte a configuracao do job nos argumentos da CLI do script."""
    c = job["config"]
    t = job["type"]
    if t == "download":
        return ["--url", job["input"], "--outdir", str(job_dir), "--quality", c.get("quality") or "best"]
    args = ["--in", job["input"], "--outdir", str(job_dir)]
    if t == "dub":
        _opt(args, c, "src", "--src")
        _opt(args, c, "tgt", "--tgt")
        _opt(args, c, "qualidade", "--qualidade")
        _opt(args, c, "tipo", "--tipo")
        _opt(args, c, "asr", "--asr")
        _opt(args, c, "whisper_model", "--whisper-model")
        _opt(args, c, "parakeet_model", "--parakeet-model")
        _opt(args, c, "translator", "--tradutor")
        _flag(args, c, "large_m2m", "--large-m2m")
        _opt(args, c, "ollama_model", "--ollama-model")
        _flag(args, c, "no_truncate", "--no-truncate")
        _opt(args, c, "tts", "--tts")
        _opt(args, c, "voz", "--voz")
        if c.get("vozes_falantes"):
            args += ["--vozes-falantes", json.dumps(c["vozes_falantes"])]
        _flag(args, c, "clonar_voz", "--clonar-voz")
        _opt(args, c, "sync", "--sync")
        _opt(args, c, "tolerance", "--tolerance")
        _opt(args, c, "maxstretch", "--maxstretch")
        _opt(args, c, "maxdur", "--maxdur")
        _flag(args, c, "diarize", "--diarize")
        if c.get("merge_sentences") is False:
            args.append("--no-merge")
        _flag(args, c, "manter_fundo", "--manter-fundo")
        _opt(args, c, "fundo_volume", "--fundo-volume")
        _flag(args, c, "no_rubberband", "--no-rubberband")
        _opt(args, c, "seed", "--seed")
        _opt(args, c, "bitrate", "--bitrate")
    elif t == "transcribe":
        _opt(args, c, "asr", "--asr")
        _opt(args, c, "model", "--model")
        _opt(args, c, "lang", "--lang")
        _flag(args, c, "diarize", "--diarize")
    elif t == "cut":
        _opt(args, c, "mode", "--mode")
        _opt(args, c, "timestamps", "--timestamps")
        _opt(args, c, "num_clips", "--num-clips")
        _opt(args, c, "min_duration", "--min-duration")
        _opt(args, c, "max_duration", "--max-duration")
        _opt(args, c, "llm_provider", "--llm-provider")
        _opt(args, c, "llm_model", "--llm-model")
        _opt(args, c, "llm_base_url", "--llm-base-url")
        _opt(args, c, "whisper_model", "--whisper-model")
    return args


def tail_lines(path: Path, max_bytes: int = 4 * 1024 * 1024) -> list[str]:
    try:
        size = path.stat().st_size
        with open(path, "rb") as f:
            if size > max_bytes:
                f.seek(size - max_bytes)
                f.readline()
            data = f.read()
    except OSError:
        return []
    return data.decode("utf-8", "replace").replace("\r", "\n").splitlines()


class JobManager:
    def __init__(self) -> None:
        self.jobs: dict[str, dict] = {}
        self.queue: list[str] = []
        self.current: str | None = None
        self.proc: asyncio.subprocess.Process | None = None
        self.subscribers: dict[str, set[WebSocket]] = {}
        self.secrets: dict[str, dict[str, str]] = {}  # chaves de API so em memoria
        self.step_started: dict[tuple[str, str], float] = {}
        self._cancel_requested: set[str] = set()
        self._wake = asyncio.Event()
        self._progress_cache: dict[str, tuple[tuple, dict]] = {}
        self._tasks: list[asyncio.Task] = []

    # ------------------------------------------------------------------ disco
    def job_dir(self, job_id: str) -> Path:
        return JOBS_DIR / job_id

    def save(self, job: dict) -> None:
        d = self.job_dir(job["id"])
        d.mkdir(parents=True, exist_ok=True)
        tmp = d / "config.json.tmp"
        tmp.write_text(json.dumps(job, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, d / "config.json")

    def has_outputs(self, job: dict) -> bool:
        d = self.job_dir(job["id"])
        return any((d / rel).exists() for rel in OUTPUTS.get(job["type"], []))

    def load_from_disk(self) -> None:
        """Recarrega jobs; recupera falhos com saida como concluidos; reenfileira pendentes."""
        pending = []
        for cfg in sorted(JOBS_DIR.glob("*/config.json")):
            try:
                job = json.loads(cfg.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if "id" not in job or "type" not in job:
                continue
            if job["status"] == "running":
                job["status"] = "failed"
                job["error"] = "Interrompido: a API foi reiniciada durante a execucao. Use re-tentar para continuar."
                job["finished_at"] = now()
            if job["status"] == "failed" and self.has_outputs(job):
                job["status"] = "completed"
                job["error"] = None
                job["recovered"] = True
            if job["status"] == "queued":
                pending.append(job)
            self.jobs[job["id"]] = job
            self.save(job)
        pending.sort(key=lambda j: j.get("queue_order", 0))
        self.queue = [j["id"] for j in pending]

    # ------------------------------------------------------------------ ciclo
    async def start(self) -> None:
        self.load_from_disk()
        self._tasks = [asyncio.create_task(self._worker()), asyncio.create_task(self._ticker())]
        if self.queue:
            self._wake.set()

    async def stop(self) -> None:
        for t in self._tasks:
            t.cancel()
        if self.proc and self.proc.returncode is None:
            await self._kill(self.current)

    def create(self, job_type: str, config: dict, input_value: str, source: str,
               filename: str | None = None, secret: dict | None = None) -> dict:
        job_id = new_id()
        job = {
            "id": job_id, "type": job_type, "status": "queued", "config": config,
            "input": input_value, "source": source, "filename": filename,
            "title": filename or (input_value if source == "url" else None),
            "created_at": now(), "started_at": None, "finished_at": None,
            "error": None, "device": device_label(), "attempts": 0,
            "queue_order": time.time(),
        }
        if secret:
            self.secrets[job_id] = secret
        self.jobs[job_id] = job
        self.save(job)
        self.queue.append(job_id)
        self._wake.set()
        asyncio.create_task(self.broadcast(job_id, "created"))
        return job

    async def _worker(self) -> None:
        while True:
            await self._wake.wait()
            self._wake.clear()
            while self.queue:
                job_id = self.queue.pop(0)
                job = self.jobs.get(job_id)
                if not job or job["status"] != "queued":
                    continue
                try:
                    await self._run(job)
                except Exception as e:  # nunca derruba o worker
                    job["status"] = "failed"
                    job["error"] = f"Erro interno ao executar o job: {e}"
                    job["finished_at"] = now()
                    self.save(job)
                finally:
                    self.current, self.proc = None, None
                await self.broadcast(job_id, "finished")
                await self._broadcast_queue()

    def _command(self, job: dict) -> list[str]:
        d = self.job_dir(job["id"])
        script = SCRIPTS[job["type"]]
        args = build_args(job, d)
        if EXECUTION_MODE == "docker":
            host_args = [a.replace(str(JOBS_DIR), "/app/jobs") for a in args]
            env = ["-e", f"OLLAMA_HOST={os.environ.get('OLLAMA_HOST', '')}", "-e", "HF_TOKEN", "-e", "LLM_API_KEY"]
            return ["docker", "run", "--rm", "--name", f"dubly-{job['id']}", "--gpus", "all", "--ipc", "host",
                    "-v", f"{JOBS_HOST_DIR}:/app/jobs", "-v", "dubly_hf_cache:/root/.cache", *env,
                    DOCKER_IMAGE, "python", "-u", f"/app/scripts/{script}", *host_args]
        return [sys.executable, "-u", str(SCRIPTS_DIR / script), *args]

    async def _run(self, job: dict) -> None:
        d = self.job_dir(job["id"])
        d.mkdir(parents=True, exist_ok=True)
        log_path = d / "output.log"
        job.update(status="running", started_at=now(), finished_at=None, error=None,
                   attempts=job.get("attempts", 0) + 1)
        self.current = job["id"]
        self.save(job)
        await self.broadcast(job["id"], "started")

        env = dict(os.environ, PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8")
        sec = self.secrets.get(job["id"], {})
        if sec.get("llm_api_key"):
            env["LLM_API_KEY"] = sec["llm_api_key"]
        cmd = self._command(job)
        mode = "a" if job["attempts"] > 1 else "w"
        with open(log_path, mode, encoding="utf-8") as logf:
            if job["attempts"] > 1:
                logf.write(f"\n===== Re-tentativa {job['attempts']} em {now()} (retomando do checkpoint) =====\n")
            logf.write(f"[JOB] {job['type']} {job['id']} | modo {EXECUTION_MODE}\n")
            logf.flush()
            kwargs: dict[str, Any] = {}
            if os.name == "posix":
                kwargs["start_new_session"] = True
            self.proc = await asyncio.create_subprocess_exec(
                *cmd, stdout=logf, stderr=asyncio.subprocess.STDOUT, stdin=asyncio.subprocess.DEVNULL,
                cwd=str(d), env=env, **kwargs)
            rc = await self.proc.wait()

        lines = tail_lines(log_path)
        p = prog.parse_log(lines, prog.steps_for(job))
        self._write_stage_times(job, p["stage_times"])
        job["finished_at"] = now()
        if job["id"] in self._cancel_requested:
            self._cancel_requested.discard(job["id"])
            job["status"] = "cancelled"
            job["error"] = None
        elif rc == 0 and self.has_outputs(job):
            job["status"] = "completed"
            stats_tracker.record(stats_tracker.stats_key(job, job.get("device", "gpu")), p["stage_times"])
        else:
            job["status"] = "failed"
            job["error"] = prog.error_from_log(lines) or f"O processo terminou com codigo {rc}"
        job["title"] = self._summary_title(job) or job.get("title")
        self._progress_cache.pop(job["id"], None)
        self.save(job)

    def _write_stage_times(self, job: dict, times: dict) -> None:
        with contextlib.suppress(OSError):
            (self.job_dir(job["id"]) / "stage_times.json").write_text(json.dumps(times, indent=2))

    def _summary_title(self, job: dict) -> str | None:
        s = self.summary(job)
        return s.get("title") if s else None

    # ------------------------------------------------------------------ acoes
    async def _kill(self, job_id: str | None) -> None:
        if not self.proc or self.proc.returncode is not None:
            return
        if EXECUTION_MODE == "docker" and job_id:
            with contextlib.suppress(Exception):
                await (await asyncio.create_subprocess_exec("docker", "kill", f"dubly-{job_id}")).wait()
        try:
            if os.name == "posix":
                os.killpg(os.getpgid(self.proc.pid), signal.SIGTERM)
            else:
                self.proc.terminate()
        except ProcessLookupError:
            return
        try:
            await asyncio.wait_for(self.proc.wait(), timeout=8)
        except asyncio.TimeoutError:
            with contextlib.suppress(ProcessLookupError):
                if os.name == "posix":
                    os.killpg(os.getpgid(self.proc.pid), signal.SIGKILL)
                else:
                    self.proc.kill()

    async def cancel(self, job_id: str) -> dict:
        job = self.jobs[job_id]
        if job["status"] == "queued":
            if job_id in self.queue:
                self.queue.remove(job_id)
            job.update(status="cancelled", finished_at=now())
            self.save(job)
            await self._broadcast_queue()
        elif job["status"] == "running" and self.current == job_id:
            self._cancel_requested.add(job_id)
            await self._kill(job_id)
        await self.broadcast(job_id, "cancelled")
        return job

    async def delete(self, job_id: str) -> None:
        job = self.jobs.get(job_id)
        if not job:
            return
        if job["status"] in ("queued", "running"):
            await self.cancel(job_id)
            if self.current == job_id:
                for _ in range(50):
                    if self.current != job_id:
                        break
                    await asyncio.sleep(0.2)
        self.jobs.pop(job_id, None)
        self.secrets.pop(job_id, None)
        shutil.rmtree(self.job_dir(job_id), ignore_errors=True)
        inp = Path(job.get("input") or "")
        if job.get("source") == "upload" and inp.parent == UPLOADS_DIR and inp.exists():
            still_used = any(j.get("input") == job["input"] for j in self.jobs.values())
            if not still_used:
                inp.unlink(missing_ok=True)

    async def retry(self, job_id: str) -> dict:
        job = self.jobs[job_id]
        if job["status"] not in ("failed", "cancelled", "completed"):
            raise ValueError("So e possivel re-tentar jobs falhos, cancelados ou concluidos")
        if job.get("source") == "upload" and not Path(job["input"]).exists():
            raise ValueError("O arquivo enviado nao existe mais; crie um novo job")
        job.update(status="queued", error=None, queue_order=time.time())
        self.save(job)
        self.queue.append(job_id)
        self._wake.set()
        await self._broadcast_queue()
        return job

    async def move(self, job_id: str, position: int) -> list[str]:
        if job_id not in self.queue:
            raise ValueError("O job nao esta na fila")
        self.queue.remove(job_id)
        position = max(0, min(position, len(self.queue)))
        self.queue.insert(position, job_id)
        base = time.time()
        for i, jid in enumerate(self.queue):
            self.jobs[jid]["queue_order"] = base + i
            self.save(self.jobs[jid])
        await self._broadcast_queue()
        return self.queue

    # ------------------------------------------------------------------ leitura
    def queue_position(self, job_id: str) -> int | None:
        return self.queue.index(job_id) + 1 if job_id in self.queue else None

    def progress(self, job: dict) -> dict:
        log_path = self.job_dir(job["id"]) / "output.log"
        try:
            st = log_path.stat()
            sig = (st.st_mtime, st.st_size, job["status"])
        except OSError:
            sig = (0, 0, job["status"])
        cached = self._progress_cache.get(job["id"])
        if cached and cached[0] == sig and job["status"] != "running":
            return cached[1]
        steps = prog.steps_for(job)
        p = prog.parse_log(tail_lines(log_path), steps)
        if job["type"] == "dub":
            ck = self._checkpoint(job)
            if ck and ck.get("last_step_num"):
                floor = ck["last_step_num"] / len(steps) * 100
                p["percent"] = max(p["percent"], round(floor, 1))
        if job["status"] == "completed":
            p["percent"] = 100.0
        elif job["status"] in ("failed", "cancelled"):
            for s in p["steps"]:
                if s["status"] == "running":
                    s["status"] = job["status"]
        elapsed_step = 0.0
        if job["status"] == "running" and p["current_step"]:
            key = (job["id"], p["current_step"])
            started = self.step_started.setdefault(key, time.time())
            elapsed_step = time.time() - started
            finished = set(p["stage_times"]) | set(p["skipped"])
            p["eta_seconds"] = stats_tracker.eta(
                stats_tracker.stats_key(job, job.get("device", "gpu")),
                [s[0] for s in steps], p["current_step"], elapsed_step, finished)
        else:
            p["eta_seconds"] = None
        p["step_elapsed"] = round(elapsed_step, 1)
        if job.get("started_at"):
            end = dt.datetime.fromisoformat(job["finished_at"]) if job.get("finished_at") else dt.datetime.now()
            p["elapsed"] = round((end - dt.datetime.fromisoformat(job["started_at"])).total_seconds(), 1)
        self._progress_cache[job["id"]] = (sig, p)
        return p

    def _checkpoint(self, job: dict) -> dict | None:
        try:
            return json.loads((self.job_dir(job["id"]) / "dub_work" / "checkpoint.json").read_text())
        except (OSError, ValueError):
            return None

    def summary(self, job: dict) -> dict | None:
        d = self.job_dir(job["id"])
        candidates = {"dub": "dublado/summary.json", "transcribe": "transcription/transcript_summary.json",
                      "cut": "clips/clips_metadata.json", "download": "download/download_info.json"}
        try:
            data = json.loads((d / candidates[job["type"]]).read_text(encoding="utf-8"))
        except (OSError, ValueError, KeyError):
            return None
        if job["type"] == "cut":
            clips = data.get("clips", [])
            return {"title": data.get("source_title"), "preview": f"{len(clips)} clipe(s)",
                    "clips": len(clips)}
        return data

    def public(self, job: dict, with_progress: bool = True) -> dict:
        out = {k: v for k, v in job.items() if k != "queue_order"}
        out["config"] = {k: v for k, v in job["config"].items() if "key" not in k}
        out["queue_position"] = self.queue_position(job["id"])
        if job.get("source") == "upload":
            out["input"] = job.get("filename")
        if with_progress:
            out["progress"] = self.progress(job)
        return out

    def list(self) -> list[dict]:
        return [self.public(j) for j in sorted(self.jobs.values(), key=lambda j: j["created_at"], reverse=True)]

    # ------------------------------------------------------------------ websocket
    async def subscribe(self, job_id: str, ws: WebSocket) -> None:
        self.subscribers.setdefault(job_id, set()).add(ws)

    def unsubscribe(self, job_id: str, ws: WebSocket) -> None:
        self.subscribers.get(job_id, set()).discard(ws)

    async def broadcast(self, job_id: str, event: str) -> None:
        subs = list(self.subscribers.get(job_id, ()))
        job = self.jobs.get(job_id)
        if not subs or not job:
            return
        msg = {"event": event, "job": self.public(job)}
        for ws in subs:
            try:
                await ws.send_json(msg)
            except Exception:
                self.unsubscribe(job_id, ws)

    async def _broadcast_queue(self) -> None:
        for jid in list(self.queue):
            await self.broadcast(jid, "queue")

    async def _ticker(self) -> None:
        while True:
            await asyncio.sleep(PROGRESS_INTERVAL)
            if self.current:
                try:
                    p = self.progress(self.jobs[self.current])
                    self._write_stage_times(self.jobs[self.current], p["stage_times"])
                    await self.broadcast(self.current, "progress")
                except Exception:
                    pass


manager = JobManager()
