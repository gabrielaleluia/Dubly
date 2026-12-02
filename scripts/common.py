"""Utilitarios compartilhados pelos scripts do Dubly.

Todos os scripts imprimem marcadores estaveis que a API le do output.log:
  [STEP n/N] <id> | <nome>
  [STEP_DONE] <id> <segundos>
  [STEP_SKIP] <id>
"""
from __future__ import annotations

import contextlib
import datetime as _dt
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Iterable

OLLAMA_HOST = os.environ.get("OLLAMA_HOST", "http://localhost:11434").rstrip("/")
VIDEO_EXTS = {".mp4", ".mkv", ".mov", ".webm", ".avi", ".m4v", ".flv", ".ts", ".mpg", ".mpeg", ".wmv"}
AUDIO_EXTS = {".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg", ".opus"}


def log(msg: str) -> None:
    print(msg, flush=True)


def now_iso() -> str:
    return _dt.datetime.now().isoformat(timespec="seconds")


def read_json(path: str | Path, default=None):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def write_json(path: str | Path, data) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def is_url(s: str) -> bool:
    return bool(re.match(r"^https?://", s or "", re.I))


# --------------------------------------------------------------------------- #
# Checkpoint e etapas
# --------------------------------------------------------------------------- #
class Pipeline:
    """Controla etapas, checkpoint e retomada.

    O checkpoint fica em ``work_dir/checkpoint.json`` com os campos
    ``last_step``, ``last_step_num``, ``next_step`` e ``timestamp``.
    Ao iniciar, as etapas ate ``last_step_num`` sao puladas (se ``resume``).
    """

    def __init__(self, steps: list[tuple[str, str]], work_dir: str | Path, resume: bool = True):
        self.steps = steps
        self.ids = [s[0] for s in steps]
        self.work_dir = Path(work_dir)
        self.work_dir.mkdir(parents=True, exist_ok=True)
        self.ckpt_path = self.work_dir / "checkpoint.json"
        self.times: dict[str, float] = {}
        self.last_done = 0
        if resume:
            ck = read_json(self.ckpt_path, {}) or {}
            if ck.get("last_step") in self.ids:
                self.last_done = self.ids.index(ck["last_step"]) + 1
                log(f"[RESUME] retomando apos a etapa '{ck['last_step']}' ({self.last_done}/{len(self.steps)})")
        else:
            with contextlib.suppress(FileNotFoundError):
                self.ckpt_path.unlink()

    def num(self, step_id: str) -> int:
        return self.ids.index(step_id) + 1

    def is_done(self, step_id: str) -> bool:
        return self.num(step_id) <= self.last_done

    def mark_done(self, step_id: str) -> None:
        n = self.num(step_id)
        self.last_done = max(self.last_done, n)
        write_json(self.ckpt_path, {
            "last_step": step_id,
            "last_step_num": n,
            "next_step": self.ids[n] if n < len(self.ids) else None,
            "timestamp": now_iso(),
        })

    @contextlib.contextmanager
    def step(self, step_id: str):
        n = self.num(step_id)
        name = dict(self.steps)[step_id]
        log(f"[STEP {n}/{len(self.steps)}] {step_id} | {name}")
        t0 = time.time()
        yield
        dt = time.time() - t0
        self.times[step_id] = round(dt, 2)
        self.mark_done(step_id)
        log(f"[STEP_DONE] {step_id} {dt:.2f}")

    def skip(self, step_id: str, reason: str = "") -> None:
        log(f"[STEP_SKIP] {step_id} {reason}".rstrip())
        self.mark_done(step_id)


# --------------------------------------------------------------------------- #
# Processos externos
# --------------------------------------------------------------------------- #
def run(cmd: list[str], check: bool = True, quiet: bool = False, cwd: str | None = None) -> subprocess.CompletedProcess:
    """Executa um comando repassando a saida (para o log do job)."""
    if not quiet:
        log("$ " + " ".join(_q(c) for c in cmd))
    try:
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                encoding="utf-8", errors="replace", bufsize=1, cwd=cwd)
    except FileNotFoundError as e:
        raise RuntimeError(f"Erro: '{cmd[0]}' nao esta instalado ou nao esta no PATH") from e
    tail: list[str] = []
    assert proc.stdout is not None
    for line in proc.stdout:
        line = line.rstrip("\n")
        tail.append(line)
        tail = tail[-30:]
        if not quiet:
            print(line, flush=True)
    rc = proc.wait()
    if check and rc != 0:
        raise RuntimeError(f"Erro: comando falhou ({rc}): {cmd[0]}\n" + "\n".join(tail[-10:]))
    return subprocess.CompletedProcess(cmd, rc, "\n".join(tail), "")


def _q(s: str) -> str:
    return f'"{s}"' if " " in s else s


def ffmpeg(*args: str, quiet: bool = True) -> None:
    run(["ffmpeg", "-hide_banner", "-y", "-loglevel", "error", "-stats", *args], quiet=quiet)


def ffprobe_duration(path: str | Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(path)],
        capture_output=True, text=True)
    try:
        return float(out.stdout.strip())
    except ValueError:
        return 0.0


def has_video_stream(path: str | Path) -> bool:
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                          "stream=codec_type", "-of", "csv=p=0", str(path)], capture_output=True, text=True)
    return "video" in out.stdout


def extract_audio(video: str | Path, wav: str | Path, sr: int = 48000) -> Path:
    wav = Path(wav)
    wav.parent.mkdir(parents=True, exist_ok=True)
    ffmpeg("-i", str(video), "-vn", "-ac", "1", "-ar", str(sr), "-c:a", "pcm_s16le", str(wav))
    return wav


# --------------------------------------------------------------------------- #
# Download (yt-dlp)
# --------------------------------------------------------------------------- #
QUALITY_FORMATS = {
    "best": "bv*+ba/b",
    "1080p": "bv*[height<=1080]+ba/b[height<=1080]/b",
    "720p": "bv*[height<=720]+ba/b[height<=720]/b",
    "480p": "bv*[height<=480]+ba/b[height<=480]/b",
}


def download_media(url: str, out_dir: str | Path, quality: str = "best", basename: str = "video") -> Path:
    """Baixa com yt-dlp. Imprime as linhas de progresso ``[download] x%``."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    tmpl = str(out_dir / f"{basename}.%(ext)s")
    cmd = [sys.executable, "-m", "yt_dlp", "--newline", "--no-playlist", "--write-info-json",
           "--restrict-filenames", "-o", tmpl]
    if quality == "audio":
        cmd += ["-f", "ba/b", "-x", "--audio-format", "mp3", "--audio-quality", "0"]
    else:
        cmd += ["-f", QUALITY_FORMATS.get(quality, QUALITY_FORMATS["best"]), "--merge-output-format", "mp4"]
    cmd.append(url)
    run(cmd)
    files = [Path(p) for p in glob.glob(str(out_dir / f"{basename}.*"))
             if not p.endswith((".json", ".part", ".ytdl")) and not re.search(r"\.f\d+\.", Path(p).name)]
    files = [f for f in files if f.suffix.lower() in VIDEO_EXTS | AUDIO_EXTS]
    if not files:
        raise RuntimeError("Erro: o yt-dlp terminou mas nenhum arquivo foi encontrado")
    return max(files, key=lambda p: p.stat().st_size)


def media_title(out_dir: str | Path, fallback: str = "") -> str:
    for p in glob.glob(str(Path(out_dir) / "*.info.json")):
        info = read_json(p, {}) or {}
        if info.get("title"):
            return str(info["title"])
    return fallback


def display_title(path: Path) -> str:
    """Titulo legivel de um arquivo local (remove o prefixo unico dos uploads, ex.: 'a1b2c3d4_')."""
    return re.sub(r"^[0-9a-f]{8}_", "", Path(path).stem).replace("_", " ").strip() or Path(path).stem


def resolve_input(inp: str, work_dir: Path, quality: str = "best") -> tuple[Path, str]:
    """Retorna (arquivo local, titulo). Baixa se for URL."""
    if is_url(inp):
        f = download_media(inp, work_dir / "source", quality)
        return f, media_title(work_dir / "source", f.stem)
    p = Path(inp)
    if not p.exists():
        raise RuntimeError(f"Erro: arquivo de entrada nao encontrado: {inp}")
    return p, p.stem


# --------------------------------------------------------------------------- #
# Legendas e tempo
# --------------------------------------------------------------------------- #
def srt_time(t: float) -> str:
    t = max(0.0, t)
    ms = int(round(t * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def write_srt(segments: Iterable[dict], path: str | Path, key: str = "text") -> None:
    lines = []
    i = 0
    for seg in segments:
        text = (seg.get(key) or "").strip()
        if not text:
            continue
        i += 1
        lines += [str(i), f"{srt_time(seg['start'])} --> {srt_time(seg['end'])}", text, ""]
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text("\n".join(lines), encoding="utf-8")


def parse_timestamp(s: str) -> float:
    """'MM:SS', 'HH:MM:SS' ou segundos -> segundos."""
    s = s.strip().replace(",", ".")
    parts = s.split(":")
    if not all(re.fullmatch(r"\d+(\.\d+)?", p) for p in parts) or len(parts) > 3:
        raise ValueError(f"timestamp invalido: {s!r}")
    total = 0.0
    for p in parts:
        total = total * 60 + float(p)
    return total


def parse_ranges(spec: str) -> list[tuple[float, float]]:
    """'00:10-00:45, 1:02:00-1:03:30' -> [(10, 45), (3720, 3810)]."""
    out = []
    for chunk in re.split(r"[;,\n]+", spec or ""):
        chunk = chunk.strip()
        if not chunk:
            continue
        a, sep, b = chunk.partition("-")
        if not sep:
            raise ValueError(f"intervalo invalido (use INICIO-FIM): {chunk!r}")
        start, end = parse_timestamp(a), parse_timestamp(b)
        if end <= start:
            raise ValueError(f"intervalo com fim antes do inicio: {chunk!r}")
        out.append((start, end))
    return out


def fmt_ts(t: float) -> str:
    t = int(round(t))
    h, r = divmod(t, 3600)
    m, s = divmod(r, 60)
    return f"{h:d}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


# --------------------------------------------------------------------------- #
# GPU
# --------------------------------------------------------------------------- #
def cuda_available() -> bool:
    try:
        import torch  # noqa: WPS433
        return bool(torch.cuda.is_available())
    except Exception:  # torch ausente
        return False


def vram_gb() -> float:
    try:
        import torch
        if torch.cuda.is_available():
            return torch.cuda.get_device_properties(0).total_memory / 1024 ** 3
    except Exception:
        pass
    return 0.0


def free_gpu() -> None:
    import gc
    gc.collect()
    try:
        import torch
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
    except Exception:
        pass


def which_or_fail(binary: str) -> None:
    if not shutil.which(binary):
        raise RuntimeError(f"Erro: '{binary}' nao esta instalado ou nao esta no PATH")
