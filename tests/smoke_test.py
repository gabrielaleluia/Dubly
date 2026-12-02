#!/usr/bin/env python3
"""Teste de fumaca: gera um video de 10 s com fala sintetica e roda as quatro funcoes.

Modo API (padrao), com a stack no ar:
  docker compose exec api python /app/tests/smoke_test.py
Modo CLI (chama os scripts direto, sem a API):
  docker compose exec api python /app/tests/smoke_test.py --cli

Requer ffmpeg e espeak-ng (presentes na imagem). A dublagem usa Edge TTS (internet).
O modo viral de cortes so roda se o Ollama estiver acessivel.
"""
from __future__ import annotations

import argparse
import functools
import http.server
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = Path(os.environ.get("SCRIPTS_DIR", ROOT / "scripts"))
TEXT = ("Hello everyone. Today we will test the automatic dubbing pipeline. "
        "This short video has ten seconds of speech, and it should be translated correctly.")


def make_video(out_dir: Path) -> Path:
    wav = out_dir / "speech.wav"
    video = out_dir / "smoke_10s.mp4"
    if shutil.which("espeak-ng"):
        subprocess.run(["espeak-ng", "-v", "en-us", "-s", "150", "-w", str(wav), TEXT], check=True)
    else:
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "sine=frequency=440:duration=10",
                        str(wav)], check=True)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=size=640x360:rate=25:duration=10",
                    "-i", str(wav), "-af", "apad=whole_dur=10", "-t", "10", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-shortest", str(video)], check=True)
    return video


def serve(directory: Path) -> tuple[http.server.ThreadingHTTPServer, str]:
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(directory))
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}"


def ollama_model() -> str | None:
    """Um modelo instalado no Ollama (o padrao do corte viral, se existir), ou None."""
    host = os.environ.get("OLLAMA_HOST", "http://localhost:11434")
    try:
        models = httpx.get(f"{host}/api/tags", timeout=3).json().get("models", [])
    except (httpx.HTTPError, ValueError):
        return None
    if not models:
        return None
    names = [m["name"] for m in models]
    if "qwen2.5:7b" in names:
        return "qwen2.5:7b"
    return min(models, key=lambda m: m.get("size", 0))["name"]  # o menor = mais rapido no teste


# ------------------------------------------------------------------ modo API
class Api:
    def __init__(self, base: str):
        self.c = httpx.Client(base_url=base, timeout=120)

    def upload(self, path: str, video: Path, config: dict) -> dict:
        with open(video, "rb") as f:
            r = self.c.post(path, files={"file": (video.name, f, "video/mp4")}, data={"config_json": json.dumps(config)})
        r.raise_for_status()
        return r.json()

    def post(self, path: str, body: dict) -> dict:
        r = self.c.post(path, json=body)
        r.raise_for_status()
        return r.json()

    def wait(self, job_id: str, timeout: float = 3600) -> dict:
        t0 = time.time()
        last = ""
        while time.time() - t0 < timeout:
            j = self.c.get(f"/api/jobs/{job_id}").json()
            p = j.get("progress") or {}
            line = f"  {j['status']:9s} {p.get('percent', 0):5.1f}% {p.get('current_step_name', '')}"
            if line != last:
                print(line, flush=True)
                last = line
            if j["status"] in ("completed", "failed", "cancelled"):
                return j
            time.sleep(3)
        raise TimeoutError(job_id)

    def ok(self, path: str) -> bool:
        return self.c.get(path).status_code == 200


def run_api(base: str, video: Path, url: str) -> dict[str, bool]:
    api = Api(base)
    print("API:", api.c.get("/api/health").json())
    results: dict[str, bool] = {}

    def check(name: str, job: dict, endpoints: list[str]) -> None:
        print(f"[{name}] job {job['id']}")
        j = api.wait(job["id"])
        ok = j["status"] == "completed" and all(api.ok(e.format(id=j["id"])) for e in endpoints)
        if j["status"] != "completed":
            print(f"  erro: {j.get('error')}")
        results[name] = ok

    check("baixar", api.post("/api/jobs/download", {"url": url, "config": {"quality": "best"}}),
          ["/api/jobs/{id}/download-file"])
    check("transcrever", api.upload("/api/jobs/transcribe/upload", video, {"model": "small"}),
          ["/api/jobs/{id}/transcript?format=srt", "/api/jobs/{id}/transcript-summary"])
    check("cortar-manual", api.upload("/api/jobs/cut/upload", video, {"mode": "manual", "timestamps": "00:01-00:04, 00:05-00:09"}),
          ["/api/jobs/{id}/clips", "/api/jobs/{id}/clips/zip"])
    check("dublar", api.upload("/api/jobs/upload", video,
                               {"src": "en", "tgt": "pt", "whisper_model": "small", "translator": "m2m100", "tts": "edge"}),
          ["/api/jobs/{id}/download", "/api/jobs/{id}/subtitles?lang=trad", "/api/jobs/{id}/metrics"])
    model = ollama_model()
    if model:
        print(f"[cortar-viral] usando o modelo {model} do Ollama")
        check("cortar-viral", api.upload("/api/jobs/cut/upload", video,
                                         {"mode": "viral", "num_clips": 1, "min_duration": 3, "max_duration": 9,
                                          "llm_provider": "ollama", "llm_model": model, "whisper_model": "small"}),
              ["/api/jobs/{id}/clips"])
    else:
        print("[cortar-viral] pulado: Ollama inacessivel ou sem modelos instalados")
    return results


# ------------------------------------------------------------------ modo CLI
def run_cli(video: Path, url: str, work: Path) -> dict[str, bool]:
    py = sys.executable
    cases = {
        "baixar": [py, str(SCRIPTS / "baixar_v1.py"), "--url", url, "--outdir", str(work / "dl")],
        "transcrever": [py, str(SCRIPTS / "transcrever_v1.py"), "--in", str(video), "--outdir", str(work / "tr"), "--model", "small"],
        "cortar-manual": [py, str(SCRIPTS / "clipar_v1.py"), "--in", str(video), "--outdir", str(work / "cut"),
                          "--mode", "manual", "--timestamps", "00:01-00:04"],
        "dublar": [py, str(SCRIPTS / "dublar_v1.py"), "--in", str(video), "--outdir", str(work / "dub"),
                   "--src", "en", "--tgt", "pt", "--whisper-model", "small"],
    }
    expected = {"baixar": "dl/download/download_info.json", "transcrever": "tr/transcription/transcript.srt",
                "cortar-manual": "cut/clips/clips.zip", "dublar": "dub/dublado/video_dublado.mp4"}
    res = {}
    for name, cmd in cases.items():
        print(f"[{name}] {' '.join(cmd[1:3])}")
        rc = subprocess.run(cmd).returncode
        res[name] = rc == 0 and (work / expected[name]).exists()
    return res


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--api", default=os.environ.get("API_URL", "http://localhost:8000"))
    ap.add_argument("--cli", action="store_true", help="roda os scripts direto, sem a API")
    a = ap.parse_args()
    tmp = Path(tempfile.mkdtemp(prefix="dubly_smoke_"))
    video = make_video(tmp)
    print("Video de teste:", video)
    srv, base_url = serve(tmp)
    url = f"{base_url}/{video.name}"
    try:
        results = run_cli(video, url, tmp / "cli") if a.cli else run_api(a.api, video, url)
    finally:
        srv.shutdown()
    print("\n==== Resultado ====")
    for k, v in results.items():
        print(f"  {'OK   ' if v else 'FALHA'} {k}")
    return 0 if results and all(results.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
