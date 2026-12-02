"""Divide segmentos longos por pontuacao, com tempo proporcional ao texto."""
from __future__ import annotations

import re


def _pieces(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?;:,…])\s+", text.strip())
    return [p for p in parts if p]


def split_long(segments: list[dict], maxdur: float = 10.0, key: str = "text_trad") -> list[dict]:
    out: list[dict] = []
    for seg in segments:
        dur = seg["end"] - seg["start"]
        text = seg.get(key) or ""
        pieces = _pieces(text)
        if dur <= maxdur or len(pieces) < 2:
            out.append(dict(seg))
            continue
        n_groups = max(2, int(dur // maxdur) + (1 if dur % maxdur else 0))
        total_chars = sum(len(p) for p in pieces) or 1
        target = total_chars / n_groups
        groups: list[list[str]] = [[]]
        acc = 0
        for p in pieces:
            if acc >= target and len(groups) < n_groups:
                groups.append([])
                acc = 0
            groups[-1].append(p)
            acc += len(p)
        t = seg["start"]
        for gi, g in enumerate(groups):
            gtext = " ".join(g)
            share = len(gtext) / total_chars
            end = seg["end"] if gi == len(groups) - 1 else round(t + dur * share, 3)
            new = dict(seg, start=round(t, 3), end=end)
            new[key] = gtext
            if gi > 0:
                new["continued"] = True
            out.append(new)
            t = end
    return out
