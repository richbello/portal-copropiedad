"""Guardado seguro de archivos subidos."""
import uuid
from pathlib import Path

from fastapi import HTTPException, UploadFile

from .config import ARCHIVOS_EN_BD, EXTENSIONES_PERMITIDAS, MAX_UPLOAD_MB, UPLOAD_DIR


def _guardar_en_bd(ruta_rel: str, contenido: bytes) -> None:
    from .db import SessionLocal
    from .models import ArchivoGuardado
    with SessionLocal() as db:
        db.merge(ArchivoGuardado(ruta=ruta_rel, contenido=contenido))
        db.commit()


def _recuperar_de_bd(ruta_rel: str) -> bytes | None:
    from .db import SessionLocal
    from .models import ArchivoGuardado
    with SessionLocal() as db:
        a = db.get(ArchivoGuardado, ruta_rel)
        return a.contenido if a else None


async def guardar_archivo(archivo: UploadFile, subcarpeta: str) -> tuple[str, str]:
    """Devuelve (nombre_original, ruta_relativa). Nunca usa el nombre del usuario en disco."""
    nombre = Path(archivo.filename or "archivo").name
    ext = Path(nombre).suffix.lower()
    if ext not in EXTENSIONES_PERMITIDAS:
        raise HTTPException(400, f"Tipo de archivo no permitido ({ext}). Permitidos: "
                                 + ", ".join(sorted(EXTENSIONES_PERMITIDAS)))
    contenido = await archivo.read()
    if len(contenido) > MAX_UPLOAD_MB * 1024 * 1024:
        raise HTTPException(400, f"El archivo supera {MAX_UPLOAD_MB} MB")
    carpeta = UPLOAD_DIR / subcarpeta
    carpeta.mkdir(parents=True, exist_ok=True)
    ruta_rel = f"{subcarpeta}/{uuid.uuid4().hex}{ext}"
    (UPLOAD_DIR / ruta_rel).write_bytes(contenido)
    if ARCHIVOS_EN_BD:
        _guardar_en_bd(ruta_rel, contenido)
    return nombre, ruta_rel


def ruta_absoluta(ruta_rel: str) -> Path:
    p = (UPLOAD_DIR / ruta_rel).resolve()
    if UPLOAD_DIR.resolve() not in p.parents:
        raise HTTPException(400, "Ruta inválida")
    if not p.exists() and ARCHIVOS_EN_BD:
        contenido = _recuperar_de_bd(ruta_rel)
        if contenido is not None:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(contenido)
    if not p.exists():
        raise HTTPException(404, "Archivo no encontrado")
    return p
