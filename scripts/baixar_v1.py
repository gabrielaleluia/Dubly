#!/usr/bin/env python3
"""Baixar v1: baixa video ou audio de +1000 sites com yt-dlp.

Uso:
  python baixar_v1.py --url URL --outdir jobs/meu_job --quality 720p
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)

from common import Pipeline, download_media, ffprobe_duration, log, media_title, write_json  # noqa: E402

STEPS = [("download", "Download")]


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Baixar video com yt-dlp")
    p.add_argument("--url", required=True)
    p.add_argument("--outdir", default=".")
    p.add_argument("--quality", choices=["best", "1080p", "720p", "480p", "audio"], default="best")
    a = p.parse_args(argv)

    outdir = Path(a.outdir).resolve()
    final = outdir / "download"
    pipe = Pipeline(STEPS, outdir / "dl_work", resume=False)
    with pipe.step("download"):
        f = download_media(a.url, final, a.quality)
    info = {"title": media_title(final, f.stem), "filename": f.name, "size": f.stat().st_size,
            "duration": ffprobe_duration(f), "quality": a.quality, "url": a.url}
    write_json(final / "download_info.json", info)
    log(f"[RESULT] {f}")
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
