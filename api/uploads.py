"""Upload em streaming para disco, com limite de tamanho e nomes sanitizados."""
from __future__ import annotations

import re
import unicodedata
import uuid
from pathlib import Path

from fastapi import HTTPException, UploadFile

from settings import ALLOWED_UPLOAD_EXTS, MAX_UPLOAD_BYTES, UPLOADS_DIR

CHUNK = 1024 * 1024  # 1 MB


def sanitize_filename(name: str, max_len: int = 80) -> str:
    name = Path(name or "").name  # remove qualquer caminho
    name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    stem, ext = Path(name).stem, Path(name).suffix.lower()
    stem = re.sub(r"[^A-Za-z0-9._-]+", "_", stem).strip("._-") or "video"
    ext = re.sub(r"[^a-z0-9.]", "", ext)
    return stem[:max_len] + ext


async def save_upload(file: UploadFile) -> Path:
    """Grava o arquivo em blocos de 1 MB. Nunca carrega o video inteiro na memoria."""
    safe = sanitize_filename(file.filename or "")
    ext = Path(safe).suffix.lower()
    if ext not in ALLOWED_UPLOAD_EXTS:
        raise HTTPException(400, f"Extensao nao permitida: {ext or '(nenhuma)'}. "
                                 f"Use: {', '.join(sorted(ALLOWED_UPLOAD_EXTS))}")
    dest = UPLOADS_DIR / f"{uuid.uuid4().hex[:8]}_{safe}"
    size = 0
    try:
        with open(dest, "wb") as out:
            while True:
                chunk = await file.read(CHUNK)
                if not chunk:
                    break
                size += len(chunk)
                if size > MAX_UPLOAD_BYTES:
                    raise HTTPException(413, f"Arquivo maior que o limite de {MAX_UPLOAD_BYTES / 1024 ** 3:.1f} GB")
                out.write(chunk)
    except BaseException:
        dest.unlink(missing_ok=True)
        raise
    finally:
        await file.close()
    if size == 0:
        dest.unlink(missing_ok=True)
        raise HTTPException(400, "Arquivo vazio")
    return dest
