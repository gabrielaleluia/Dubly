"""Estado do sistema: GPU (nvidia-smi), CPU, RAM e disco (/proc e shutil)."""
from __future__ import annotations

import shutil
import subprocess
import time

from settings import JOBS_DIR

_prev_cpu: tuple[float, float] | None = None


def gpu_info() -> dict:
    if not shutil.which("nvidia-smi"):
        return {"available": False}
    fields = "name,temperature.gpu,utilization.gpu,memory.used,memory.total,power.draw,driver_version"
    try:
        out = subprocess.run(["nvidia-smi", f"--query-gpu={fields}", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=5)
    except (subprocess.TimeoutExpired, OSError):
        return {"available": False}
    if out.returncode != 0 or not out.stdout.strip():
        return {"available": False}
    gpus = []
    for line in out.stdout.strip().splitlines():
        p = [x.strip() for x in line.split(",")]

        def num(v):
            try:
                return float(v)
            except ValueError:
                return None
        gpus.append({"name": p[0], "temperature": num(p[1]), "utilization": num(p[2]),
                     "memory_used_mb": num(p[3]), "memory_total_mb": num(p[4]),
                     "power_w": num(p[5]), "driver": p[6]})
    return {"available": True, **gpus[0], "count": len(gpus)}


def _cpu_times() -> tuple[float, float] | None:
    try:
        with open("/proc/stat") as f:
            vals = [float(x) for x in f.readline().split()[1:]]
    except OSError:
        return None
    idle = vals[3] + (vals[4] if len(vals) > 4 else 0)
    return idle, sum(vals)


def cpu_info() -> dict:
    global _prev_cpu
    cur = _cpu_times()
    if cur is None:
        return {"available": False}
    if _prev_cpu is None:
        _prev_cpu = cur
        time.sleep(0.1)
        cur = _cpu_times() or cur
    idle_d, total_d = cur[0] - _prev_cpu[0], cur[1] - _prev_cpu[1]
    _prev_cpu = cur
    usage = 100.0 * (1 - idle_d / total_d) if total_d > 0 else 0.0
    cores = 0
    try:
        with open("/proc/cpuinfo") as f:
            cores = sum(1 for ln in f if ln.startswith("processor"))
    except OSError:
        pass
    return {"available": True, "usage": round(usage, 1), "cores": cores}


def ram_info() -> dict:
    try:
        info = {}
        with open("/proc/meminfo") as f:
            for ln in f:
                k, v = ln.split(":", 1)
                info[k] = float(v.split()[0]) * 1024
        total, avail = info["MemTotal"], info.get("MemAvailable", info.get("MemFree", 0))
        return {"available": True, "total_gb": round(total / 1024 ** 3, 1),
                "used_gb": round((total - avail) / 1024 ** 3, 1),
                "percent": round((total - avail) / total * 100, 1)}
    except (OSError, KeyError, ValueError):
        return {"available": False}


def disk_info() -> dict:
    try:
        u = shutil.disk_usage(JOBS_DIR)
        return {"available": True, "total_gb": round(u.total / 1024 ** 3, 1),
                "used_gb": round(u.used / 1024 ** 3, 1), "free_gb": round(u.free / 1024 ** 3, 1),
                "percent": round(u.used / u.total * 100, 1)}
    except OSError:
        return {"available": False}


def status() -> dict:
    return {"gpu": gpu_info(), "cpu": cpu_info(), "ram": ram_info(), "disk": disk_info()}


def device_label() -> str:
    return "gpu" if gpu_info().get("available") else "cpu"
