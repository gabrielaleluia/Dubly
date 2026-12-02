"""Metricas de qualidade da dublagem."""
from __future__ import annotations

import csv
from pathlib import Path

from common import write_json


def quality_metrics(segments: list[dict], sync_info: list[dict]) -> dict:
    n = len(sync_info) or 1
    devs = [abs(s["tts_dur"] - s["target"]) / s["target"] for s in sync_info if s.get("target")]
    comp = [len(seg.get("text_trad") or "") / max(1, len(seg.get("text") or ""))
            for seg in segments if seg.get("text")]
    actions: dict[str, int] = {}
    for s in sync_info:
        actions[s["action"]] = actions.get(s["action"], 0) + 1
    return {
        "segments": len(sync_info),
        "within_5pct": round(sum(d <= 0.05 for d in devs) / n * 100, 1),
        "within_10pct": round(sum(d <= 0.10 for d in devs) / n * 100, 1),
        "within_20pct": round(sum(d <= 0.20 for d in devs) / n * 100, 1),
        "avg_duration_ratio": round(sum(s["ratio"] for s in sync_info) / n, 3) if sync_info else 0,
        "avg_text_compression": round(sum(comp) / len(comp), 3) if comp else 0,
        "sync_actions": actions,
        "total_extension_s": round(sum(s.get("extend", 0) for s in sync_info), 2),
    }


def write_reports(out_dir: Path, segments: list[dict], sync_info: list[dict], config: dict,
                  times: dict, extra: dict | None = None) -> dict:
    metrics = quality_metrics(segments, sync_info)
    write_json(out_dir / "quality_metrics.json", metrics)
    with open(out_dir / "segments.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["idx", "start", "end", "speaker", "text", "text_trad", "tts_dur", "ratio", "action"])
        for i, (seg, s) in enumerate(zip(segments, sync_info)):
            w.writerow([i, seg["start"], seg["end"], seg.get("speaker", ""), seg.get("text", ""),
                        seg.get("text_trad", ""), s["tts_dur"], s["ratio"], s["action"]])
    write_json(out_dir / "logs.json", {"config": config, "stage_times": times, "metrics": metrics,
                                        **(extra or {})})
    return metrics
