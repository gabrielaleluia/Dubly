"""Leitura de progresso a partir do output.log e do checkpoint."""
from __future__ import annotations

import re

STEP_RE = re.compile(r"^\[STEP (\d+)/(\d+)\] (\w+) \| (.+)$")
DONE_RE = re.compile(r"^\[STEP_DONE\] (\w+) ([\d.]+)")
SKIP_RE = re.compile(r"^\[STEP_SKIP\] (\w+)")
YTDLP_RE = re.compile(r"\[download\]\s+([\d.]+)%(?:\s+of\s+~?\s*([\d.]+\w+))?(?:.*?ETA\s+([\d:]+|Unknown))?")
FINE_RE = re.compile(r"^\[(asr|translate|tts|cut)\]\s+(\d+)%")
FFMPEG_TIME_RE = re.compile(r"time=(\d+):(\d+):([\d.]+)")
ERROR_RE = re.compile(r"error|traceback|exception", re.I)

STEP_DEFS = {
    "dub": [("download", "Download"), ("extract", "Extração de áudio"), ("asr", "Transcrição"),
            ("translate", "Tradução"), ("split", "Divisão de segmentos"), ("tts", "Síntese de voz"),
            ("sync", "Sincronização"), ("concat", "Concatenação"), ("postprocess", "Pós-processamento"),
            ("mux", "Mux final")],
    "transcribe": [("download", "Download"), ("extract", "Extração de áudio"), ("asr", "Transcrição"),
                   ("export", "Exportação")],
    "cut_manual": [("download", "Download"), ("cut", "Cortes"), ("zip", "Compactação")],
    "cut_viral": [("download", "Download"), ("extract", "Extração de áudio"), ("asr", "Transcrição"),
                  ("analyze", "Análise viral (IA)"), ("cut", "Cortes"), ("zip", "Compactação")],
    "download": [("download", "Download")],
}


def steps_for(job: dict) -> list[tuple[str, str]]:
    t = job["type"]
    if t == "cut":
        return STEP_DEFS["cut_viral" if job["config"].get("mode") == "viral" else "cut_manual"]
    return STEP_DEFS[t]


def parse_log(lines: list[str], steps: list[tuple[str, str]]) -> dict:
    """Extrai etapa atual, etapas concluidas (com tempo) e progresso fino da etapa."""
    ids = [s[0] for s in steps]
    done: dict[str, float] = {}
    skipped: set[str] = set()
    current = None
    fine = None
    tool = None
    for raw in lines:
        line = raw.strip()
        m = STEP_RE.match(line)
        if m:
            current = m.group(3)
            fine, tool = None, None
            continue
        m = DONE_RE.match(line)
        if m:
            done[m.group(1)] = float(m.group(2))
            continue
        m = SKIP_RE.match(line)
        if m:
            skipped.add(m.group(1))
            continue
        m = YTDLP_RE.search(line)
        if m and line.startswith("[download]"):
            fine = float(m.group(1))
            tool = {"tool": "yt-dlp", "percent": fine, "size": m.group(2), "eta": m.group(3)}
            continue
        if line.startswith("[Merger]") or "Merging formats" in line:
            fine = 99.0
            tool = {"tool": "yt-dlp", "percent": 99.0, "detail": "mesclando áudio e vídeo"}
            continue
        m = FINE_RE.match(line)
        if m:
            fine = float(m.group(2))
            tool = {"tool": m.group(1), "percent": fine}
            continue
        m = FFMPEG_TIME_RE.search(line)
        if m and ("frame=" in line or "size=" in line):
            secs = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
            tool = {"tool": "ffmpeg", "time": round(secs, 1)}
    finished = [i for i in ids if i in done or i in skipped]
    if current is None or current in finished:
        nxt = [i for i in ids if i not in finished]
        if nxt:
            current = nxt[0]
            fine, tool = None, None
    n_done = len(finished)
    total = len(ids)
    frac = n_done / total if total else 0
    if current and current not in finished and fine is not None:
        frac += min(fine, 100) / 100 / total
    cur_idx = ids.index(current) + 1 if current in ids else min(n_done + 1, total)
    return {
        "current_step": current,
        "current_step_name": dict(steps).get(current, ""),
        "step_num": cur_idx,
        "total_steps": total,
        "percent": round(min(frac * 100, 100), 1),
        "step_percent": fine,
        "stage_times": done,
        "skipped": sorted(skipped),
        "tool": tool,
        "steps": [{"id": i, "name": n,
                   "status": "done" if i in done else "skipped" if i in skipped
                   else "running" if i == current else "pending",
                   "seconds": done.get(i)} for i, n in steps],
    }


def error_from_log(lines: list[str]) -> str | None:
    """Ultima linha do log que contem error, traceback ou exception."""
    for line in reversed(lines):
        if ERROR_RE.search(line):
            return line.strip()[:1000]
    return None
