"""Comunicados de la administración por conjunto, torre o unidad, con confirmación de lectura.

Idea tomada del modelo NewsItem de open-condo-software/condo (licencia MIT); el código es propio.
"""
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import models
from ..db import get_db
from ..notificaciones import notificar
from ..security import auditar, requiere_rol, usuario_actual

router = APIRouter(prefix="/api/comunicados", tags=["Comunicados"])

gestion = requiere_rol(*models.ROLES_GESTION)
lectura = requiere_rol(*models.ROLES_LECTURA_GLOBAL)


def destinatarios(db: Session, c: models.Comunicado) -> list[models.Usuario]:
    """Propietarios y residentes activos de las unidades a las que va el comunicado (sin repetir)."""
    stmt = select(models.UsuarioUnidad).join(models.Unidad)
    if c.unidad_id:
        stmt = stmt.where(models.UsuarioUnidad.unidad_id == c.unidad_id)
    elif c.torre:
        stmt = stmt.where(models.Unidad.torre == c.torre)
    vistos, salida = set(), []
    for uu in db.scalars(stmt):
        if uu.usuario.activo and uu.usuario_id not in vistos:
            vistos.add(uu.usuario_id)
            salida.append(uu.usuario)
    return salida


def _es_destinatario(u: models.Usuario, c: models.Comunicado) -> bool:
    if c.unidad_id:
        return any(uu.unidad_id == c.unidad_id for uu in u.unidades)
    if c.torre:
        return any(uu.unidad.torre == c.torre for uu in u.unidades)
    return bool(u.unidades)


def _destino_texto(c: models.Comunicado) -> str:
    if c.unidad_id:
        return c.unidad.etiqueta
    if c.torre:
        return f"Torre {c.torre}"
    return "Todo el conjunto"


def comunicado_out(c: models.Comunicado, u: models.Usuario, db: Session, estadisticas: bool = False) -> dict:
    out = {"id": c.id, "tipo": c.tipo, "titulo": c.titulo, "cuerpo": c.cuerpo, "torre": c.torre,
           "unidad_id": c.unidad_id, "destino": _destino_texto(c), "vigente_hasta": c.vigente_hasta,
           "vigente": c.vigente_hasta is None or c.vigente_hasta >= date.today(),
           "publicado": c.publicado, "autor": c.autor.nombre,
           "leido": any(lec.usuario_id == u.id for lec in c.lecturas)}
    if estadisticas:
        dest = {x.id for x in destinatarios(db, c)}
        leidos = sum(1 for lec in c.lecturas if lec.usuario_id in dest)
        out.update(destinatarios=len(dest), leidos=leidos,
                   pct_leido=round(leidos / len(dest) * 100) if dest else None)
    return out


@router.get("")
def listar(u: models.Usuario = Depends(usuario_actual), db: Session = Depends(get_db)):
    todos = db.scalars(select(models.Comunicado).order_by(models.Comunicado.publicado.desc()).limit(200)).all()
    if u.rol in models.ROLES_LECTURA_GLOBAL:
        return [comunicado_out(c, u, db, estadisticas=True) for c in todos]
    if u.rol == "porteria":   # portería ve los avisos generales del conjunto
        return [comunicado_out(c, u, db) for c in todos if not c.unidad_id]
    return [comunicado_out(c, u, db) for c in todos if _es_destinatario(u, c)]


@router.get("/sin-leer")
def sin_leer(u: models.Usuario = Depends(usuario_actual), db: Session = Depends(get_db)):
    if u.rol in models.ROLES_LECTURA_GLOBAL or u.rol == "porteria":
        return {"total": 0}
    hoy = date.today()
    pendientes = [c for c in db.scalars(select(models.Comunicado))
                  if (c.vigente_hasta is None or c.vigente_hasta >= hoy) and _es_destinatario(u, c)
                  and not any(lec.usuario_id == u.id for lec in c.lecturas)]
    return {"total": len(pendientes)}


class ComunicadoIn(BaseModel):
    tipo: str = "circular"
    titulo: str = Field(..., min_length=5, max_length=200)
    cuerpo: str = Field(..., min_length=10)
    torre: str | None = None
    unidad_id: int | None = None
    vigente_hasta: date | None = None


def publicar(db: Session, autor: models.Usuario, datos: ComunicadoIn) -> models.Comunicado:
    """Crea el comunicado y avisa a cada destinatario. Lo usan también las convocatorias a asamblea."""
    if datos.tipo not in models.TIPOS_COMUNICADO:
        raise HTTPException(400, "Tipo de comunicado no válido")
    torre = (datos.torre or "").strip() or None
    if datos.unidad_id and not db.get(models.Unidad, datos.unidad_id):
        raise HTTPException(400, "La unidad no existe")
    if torre and not db.scalar(select(models.Unidad).where(models.Unidad.torre == torre)):
        raise HTTPException(400, f"No hay unidades en la torre {torre}")
    c = models.Comunicado(tipo=datos.tipo, titulo=datos.titulo.strip(), cuerpo=datos.cuerpo.strip(),
                          torre=None if datos.unidad_id else torre, unidad_id=datos.unidad_id,
                          vigente_hasta=datos.vigente_hasta, creado_por=autor.id)
    db.add(c)
    db.flush()
    urgente = c.tipo in ("emergencia", "convocatoria")
    for d in destinatarios(db, c):
        notificar(db, d, ("URGENTE: " if c.tipo == "emergencia" else "") + c.titulo, c.cuerpo[:300],
                  f"/comunicados/{c.id}", whatsapp=urgente)
    return c


@router.post("")
def crear(datos: ComunicadoIn, request: Request, u: models.Usuario = Depends(gestion),
          db: Session = Depends(get_db)):
    c = publicar(db, u, datos)
    auditar(db, u.id, "publicar_comunicado", f"{c.tipo} '{c.titulo}' -> {_destino_texto(c)}", request)
    db.commit()
    db.refresh(c)
    return comunicado_out(c, u, db, estadisticas=True)


def _obtener(db: Session, cid: int, u: models.Usuario) -> models.Comunicado:
    c = db.get(models.Comunicado, cid)
    if not c:
        raise HTTPException(404, "Comunicado no encontrado")
    puede = u.rol in models.ROLES_LECTURA_GLOBAL or (u.rol == "porteria" and not c.unidad_id) or _es_destinatario(u, c)
    if not puede:
        raise HTTPException(403, "Este comunicado no es para usted")
    return c


@router.get("/{cid}")
def detalle(cid: int, u: models.Usuario = Depends(usuario_actual), db: Session = Depends(get_db)):
    return comunicado_out(_obtener(db, cid, u), u, db, estadisticas=u.rol in models.ROLES_LECTURA_GLOBAL)


@router.post("/{cid}/leer")
def marcar_leido(cid: int, u: models.Usuario = Depends(usuario_actual), db: Session = Depends(get_db)):
    c = _obtener(db, cid, u)
    if not db.get(models.ComunicadoLectura, (c.id, u.id)):
        db.add(models.ComunicadoLectura(comunicado_id=c.id, usuario_id=u.id))
        db.commit()
    return {"ok": True}


@router.get("/{cid}/lecturas")
def lecturas(cid: int, u: models.Usuario = Depends(lectura), db: Session = Depends(get_db)):
    """Quién lo leyó y quién no, por unidad: prueba de que la circular o la convocatoria llegó."""
    c = _obtener(db, cid, u)
    leidos = {lec.usuario_id: lec.leido for lec in c.lecturas}
    filas = []
    for d in destinatarios(db, c):
        etiquetas = ", ".join(uu.unidad.etiqueta for uu in d.unidades)
        filas.append({"usuario": d.nombre, "unidades": etiquetas, "telefono": d.telefono, "leido": leidos.get(d.id)})
    filas.sort(key=lambda f: (f["leido"] is not None, f["unidades"]))
    return filas


@router.delete("/{cid}")
def eliminar(cid: int, request: Request, u: models.Usuario = Depends(requiere_rol("administrador")),
             db: Session = Depends(get_db)):
    c = _obtener(db, cid, u)
    auditar(db, u.id, "eliminar_comunicado", c.titulo, request)
    db.delete(c)
    db.commit()
    return {"ok": True}
