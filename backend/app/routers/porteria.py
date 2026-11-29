"""Portería: visitantes, domicilios y técnicos (con preautorización del residente) y paquetería."""
from datetime import date, datetime, time

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from .. import models
from ..db import get_db
from ..notificaciones import notificar
from ..security import auditar, unidades_del_usuario, usuario_actual

router = APIRouter(prefix="/api/porteria", tags=["Portería"])

ROLES_PORTERIA = ("porteria",) + models.ROLES_GESTION


def _es_porteria(u: models.Usuario) -> bool:
    return u.rol in ROLES_PORTERIA


def _ve_todo(u: models.Usuario) -> bool:
    return u.rol in ROLES_PORTERIA or u.rol in models.ROLES_LECTURA_GLOBAL


def _solo_porteria(u: models.Usuario = Depends(usuario_actual)) -> models.Usuario:
    if not _es_porteria(u):
        raise HTTPException(403, "Solo portería y la administración")
    return u


def _avisar_unidad(db: Session, unidad: models.Unidad, titulo: str, texto: str) -> None:
    for uu in unidad.usuarios:
        if uu.usuario.activo:
            notificar(db, uu.usuario, titulo, texto, "/porteria", whatsapp=True)


def visita_out(v: models.Visita) -> dict:
    return {"id": v.id, "unidad_id": v.unidad_id, "unidad": v.unidad.etiqueta, "tipo": v.tipo, "nombre": v.nombre,
            "documento": v.documento, "placa": v.placa, "nota": v.nota, "fecha_esperada": v.fecha_esperada,
            "estado": v.estado, "ingreso": v.ingreso, "salida": v.salida, "creado": v.creado,
            "preautorizada": v.autorizada_por is not None}


def paquete_out(p: models.Paquete) -> dict:
    return {"id": p.id, "unidad_id": p.unidad_id, "unidad": p.unidad.etiqueta, "empresa": p.empresa,
            "descripcion": p.descripcion, "recibido": p.recibido, "entregado": p.entregado,
            "entregado_a": p.entregado_a}


@router.get("/unidades")
def unidades(u: models.Usuario = Depends(_solo_porteria), db: Session = Depends(get_db)):
    """Lista corta para el buscador de portería: unidad y quiénes viven ahí."""
    return [{"id": x.id, "etiqueta": x.etiqueta,
             "residentes": [uu.usuario.nombre for uu in x.usuarios if uu.usuario.activo]}
            for x in db.scalars(select(models.Unidad).order_by(models.Unidad.torre, models.Unidad.numero))]


@router.get("/visitas")
def listar_visitas(u: models.Usuario = Depends(usuario_actual), db: Session = Depends(get_db)):
    hoy = date.today()
    inicio_hoy = datetime.combine(hoy, time.min)
    stmt = select(models.Visita).order_by(models.Visita.creado.desc())
    if _ve_todo(u):
        # Lo que portería necesita en el turno: esperadas, adentro y las que salieron hoy
        stmt = stmt.where(or_(
            (models.Visita.estado == "preautorizada") &
            (models.Visita.fecha_esperada.is_(None) | (models.Visita.fecha_esperada >= hoy)),
            models.Visita.estado == "adentro",
            (models.Visita.estado == "salio") & (models.Visita.salida >= inicio_hoy)))
    else:
        stmt = stmt.where(models.Visita.unidad_id.in_(unidades_del_usuario(u))).limit(50)
    return [visita_out(v) for v in db.scalars(stmt)]


class VisitaIn(BaseModel):
    unidad_id: int
    tipo: str = "visitante"
    nombre: str = Field(..., min_length=3, max_length=150)
    documento: str | None = Field(None, max_length=30)
    placa: str | None = Field(None, max_length=10)
    nota: str | None = Field(None, max_length=300)
    fecha_esperada: date | None = None
    ingresa_ya: bool = False   # portería registra a alguien que está llegando sin preautorización


@router.post("/visitas")
def crear_visita(datos: VisitaIn, request: Request, u: models.Usuario = Depends(usuario_actual),
                 db: Session = Depends(get_db)):
    if datos.tipo not in models.TIPOS_VISITA:
        raise HTTPException(400, "Tipo de visita no válido")
    unidad = db.get(models.Unidad, datos.unidad_id)
    if not unidad:
        raise HTTPException(404, "Unidad no encontrada")
    porteria = _es_porteria(u)
    if not porteria:
        if u.rol in models.ROLES_LECTURA_GLOBAL or datos.unidad_id not in unidades_del_usuario(u):
            raise HTTPException(403, "Solo puede autorizar visitas para su unidad")
        if datos.ingresa_ya:
            raise HTTPException(403, "El ingreso lo registra portería")
        if not datos.fecha_esperada or datos.fecha_esperada < date.today():
            raise HTTPException(400, "Indique la fecha de la visita (hoy o una fecha futura)")
    v = models.Visita(unidad_id=unidad.id, tipo=datos.tipo, nombre=datos.nombre.strip(),
                      documento=(datos.documento or "").strip() or None,
                      placa=(datos.placa or "").strip().upper().replace(" ", "") or None,
                      nota=(datos.nota or "").strip() or None, fecha_esperada=datos.fecha_esperada)
    if porteria and datos.ingresa_ya:
        v.estado, v.ingreso, v.registrada_por = "adentro", datetime.now(), u.id
        if not v.fecha_esperada:
            v.fecha_esperada = date.today()
    else:
        v.autorizada_por = u.id
    db.add(v)
    db.flush()
    if v.estado == "adentro":
        _avisar_unidad(db, unidad, f"Ingresó {v.nombre}",
                       f"Portería registró el ingreso de {v.nombre} ({v.tipo}) a {unidad.etiqueta}.")
    auditar(db, u.id, "registrar_visita" if v.estado == "adentro" else "preautorizar_visita",
            f"{unidad.etiqueta} {v.nombre}", request)
    db.commit()
    db.refresh(v)
    return visita_out(v)


def _visita(db: Session, vid: int) -> models.Visita:
    v = db.get(models.Visita, vid)
    if not v:
        raise HTTPException(404, "Visita no encontrada")
    return v


@router.post("/visitas/{vid}/ingreso")
def registrar_ingreso(vid: int, request: Request, u: models.Usuario = Depends(_solo_porteria),
                      db: Session = Depends(get_db)):
    v = _visita(db, vid)
    if v.estado != "preautorizada":
        raise HTTPException(400, "Esta visita no está pendiente de ingreso")
    v.estado, v.ingreso, v.registrada_por = "adentro", datetime.now(), u.id
    _avisar_unidad(db, v.unidad, f"Llegó {v.nombre}", f"Su visita {v.nombre} ingresó al conjunto.")
    auditar(db, u.id, "ingreso_visita", f"{v.unidad.etiqueta} {v.nombre}", request)
    db.commit()
    return visita_out(v)


@router.post("/visitas/{vid}/salida")
def registrar_salida(vid: int, request: Request, u: models.Usuario = Depends(_solo_porteria),
                     db: Session = Depends(get_db)):
    v = _visita(db, vid)
    if v.estado != "adentro":
        raise HTTPException(400, "Esta visita no está adentro")
    v.estado, v.salida = "salio", datetime.now()
    auditar(db, u.id, "salida_visita", f"{v.unidad.etiqueta} {v.nombre}", request)
    db.commit()
    return visita_out(v)


@router.post("/visitas/{vid}/cancelar")
def cancelar_visita(vid: int, request: Request, u: models.Usuario = Depends(usuario_actual),
                    db: Session = Depends(get_db)):
    v = _visita(db, vid)
    if not _es_porteria(u) and (u.rol in models.ROLES_LECTURA_GLOBAL or v.unidad_id not in unidades_del_usuario(u)):
        raise HTTPException(403, "No puede cancelar esta visita")
    if v.estado != "preautorizada":
        raise HTTPException(400, "Solo se cancelan visitas que no han llegado")
    v.estado = "cancelada"
    auditar(db, u.id, "cancelar_visita", f"{v.unidad.etiqueta} {v.nombre}", request)
    db.commit()
    return visita_out(v)


@router.get("/paquetes")
def listar_paquetes(pendientes: bool = True, u: models.Usuario = Depends(usuario_actual),
                    db: Session = Depends(get_db)):
    stmt = select(models.Paquete).order_by(models.Paquete.recibido.desc())
    if not _ve_todo(u):
        stmt = stmt.where(models.Paquete.unidad_id.in_(unidades_del_usuario(u)))
    if pendientes:
        stmt = stmt.where(models.Paquete.entregado.is_(None))
    return [paquete_out(p) for p in db.scalars(stmt.limit(200))]


class PaqueteIn(BaseModel):
    unidad_id: int
    empresa: str | None = Field(None, max_length=80)
    descripcion: str = Field(..., min_length=2, max_length=200)


@router.post("/paquetes")
def recibir_paquete(datos: PaqueteIn, request: Request, u: models.Usuario = Depends(_solo_porteria),
                    db: Session = Depends(get_db)):
    unidad = db.get(models.Unidad, datos.unidad_id)
    if not unidad:
        raise HTTPException(404, "Unidad no encontrada")
    p = models.Paquete(unidad_id=unidad.id, empresa=(datos.empresa or "").strip() or None,
                       descripcion=datos.descripcion.strip(), recibido_por=u.id)
    db.add(p)
    db.flush()
    de = f" de {p.empresa}" if p.empresa else ""
    _avisar_unidad(db, unidad, "Tiene un paquete en portería",
                   f"Llegó un paquete{de} para {unidad.etiqueta}: {p.descripcion}. Recójalo en portería.")
    auditar(db, u.id, "recibir_paquete", f"{unidad.etiqueta} {p.descripcion}", request)
    db.commit()
    db.refresh(p)
    return paquete_out(p)


class EntregaIn(BaseModel):
    entregado_a: str = Field(..., min_length=3, max_length=150)


@router.post("/paquetes/{pid}/entregar")
def entregar_paquete(pid: int, datos: EntregaIn, request: Request, u: models.Usuario = Depends(_solo_porteria),
                     db: Session = Depends(get_db)):
    p = db.get(models.Paquete, pid)
    if not p:
        raise HTTPException(404, "Paquete no encontrado")
    if p.entregado:
        raise HTTPException(400, "El paquete ya fue entregado")
    p.entregado, p.entregado_a, p.entregado_por = datetime.now(), datos.entregado_a.strip(), u.id
    auditar(db, u.id, "entregar_paquete", f"{p.unidad.etiqueta} a {p.entregado_a}", request)
    db.commit()
    return paquete_out(p)
