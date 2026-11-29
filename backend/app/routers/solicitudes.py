"""Solicitudes a la administración (PQRS, daños, reservas, certificados, derechos de petición).

La gestión interna (responsable, ejecutor, prioridad, notas internas, reaperturas y calificación del
servicio) se inspira en el modelo Ticket de open-condo-software/condo (licencia MIT); el código es propio.
"""
from datetime import date, datetime, timedelta
from io import BytesIO

import pandas as pd
from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import models
from ..archivos import guardar_archivo, ruta_absoluta
from ..config import DIAS_RESPUESTA
from ..db import get_db
from ..fechas import dias_habiles_entre, sumar_dias_habiles
from ..notificaciones import notificar
from ..pdfs import pdf_constancia_radicado
from ..security import auditar, unidades_del_usuario, usuario_actual

router = APIRouter(prefix="/api/solicitudes", tags=["Solicitudes"])

ZONAS_COMUNES = ("Salón comunal", "BBQ", "Cancha múltiple", "Piscina", "Gimnasio", "Sala de juntas")
DIAS_PARA_REABRIR = 30      # días calendario después de atendida en que el residente puede reabrirla
ROLES_SOLO_CONSULTA = ("consejo", "revisor_fiscal")


def _es_gestion(u: models.Usuario) -> bool:
    return u.rol in models.ROLES_GESTION


def _puede_ver(u: models.Usuario, s: models.Solicitud) -> bool:
    return u.rol in models.ROLES_LECTURA_GLOBAL or s.usuario_id == u.id or \
        (s.unidad_id is not None and s.unidad_id in unidades_del_usuario(u))


def _es_solicitante(u: models.Usuario, s: models.Solicitud) -> bool:
    """Quien radicó o quien vive en la unidad (no la administración actuando por ellos)."""
    return s.usuario_id == u.id or (s.unidad_id is not None and s.unidad_id in unidades_del_usuario(u))


def _semaforo(s: models.Solicitud) -> dict:
    if s.estado in models.ESTADOS_ATENDIDA:
        return {"color": "gris", "dias_restantes": None}
    restantes = dias_habiles_entre(date.today(), s.fecha_limite)
    color = "rojo" if restantes < 0 else "amarillo" if restantes <= 2 else "verde"
    return {"color": color, "dias_restantes": restantes}


def _puede_reabrir(s: models.Solicitud) -> bool:
    return s.estado in models.ESTADOS_ATENDIDA and s.fecha_cierre is not None and \
        datetime.now() - s.fecha_cierre <= timedelta(days=DIAS_PARA_REABRIR)


def solicitud_out(s: models.Solicitud, detalle: bool = False, ver_internas: bool = False) -> dict:
    out = {
        "id": s.id, "radicado": s.radicado, "tipo": s.tipo, "asunto": s.asunto, "estado": s.estado,
        "fecha_radicado": s.fecha_radicado, "fecha_limite": s.fecha_limite, "fecha_cierre": s.fecha_cierre,
        "solicitante": s.usuario.nombre, "unidad": s.unidad.etiqueta if s.unidad else None,
        "torre": s.unidad.torre if s.unidad else None,
        "zona_comun": s.zona_comun, "fecha_reserva": s.fecha_reserva, **_semaforo(s),
        # Valores por defecto para filas creadas antes de estas columnas
        "prioridad": s.prioridad or "normal", "es_emergencia": bool(s.es_emergencia),
        "es_garantia": bool(s.es_garantia), "canal": s.canal or "portal",
        "lugar": s.lugar, "categoria": s.categoria,
        "responsable_id": s.responsable_id, "responsable": s.responsable.nombre if s.responsable else None,
        "ejecutor": s.ejecutor, "reaperturas": s.reaperturas or 0,
        "cerrada_fuera_plazo": s.cerrada_fuera_plazo, "calificacion": s.calificacion,
    }
    if detalle:
        out["descripcion"] = s.descripcion
        out["mensajes"] = [{"id": m.id, "autor": m.usuario.nombre, "rol": m.usuario.rol, "texto": m.texto,
                            "estado_nuevo": m.estado_nuevo, "fecha": m.fecha, "interna": bool(m.interna)}
                           for m in s.mensajes if ver_internas or not m.interna]
        out["adjuntos"] = [{"id": a.id, "nombre": a.nombre_original, "fecha": a.fecha} for a in s.adjuntos]
        out["calificacion_motivos"] = [x for x in (s.calificacion_motivos or "").split(",") if x]
        out["calificacion_comentario"] = s.calificacion_comentario
        out["calificacion_fecha"] = s.calificacion_fecha
        out["puede_reabrir"] = _puede_reabrir(s)
    return out


def _salida(s: models.Solicitud, u: models.Usuario) -> dict:
    return solicitud_out(s, detalle=True, ver_internas=_es_gestion(u))


def _nuevo_radicado(db: Session) -> str:
    anio = date.today().year
    n = db.scalar(select(func.count()).select_from(models.Solicitud)
                  .where(models.Solicitud.radicado.like(f"SOL-{anio}-%"))) or 0
    return f"SOL-{anio}-{n + 1:05d}"


def _cambiar_estado(s: models.Solicitud, nuevo: str) -> None:
    """Aplica un cambio de estado y lleva los indicadores de cierre y reapertura."""
    antes_atendida = s.estado in models.ESTADOS_ATENDIDA
    ahora_atendida = nuevo in models.ESTADOS_ATENDIDA
    s.estado = nuevo
    if ahora_atendida and not antes_atendida:
        s.fecha_cierre = datetime.now()
        s.cerrada_fuera_plazo = date.today() > s.fecha_limite
    elif antes_atendida and not ahora_atendida:
        s.reaperturas = (s.reaperturas or 0) + 1
        s.fecha_cierre = None
        s.cerrada_fuera_plazo = None


def _gestores(db: Session):
    return db.scalars(select(models.Usuario).where(models.Usuario.rol == "administrador",
                                                   models.Usuario.activo.is_(True))).all()


def _avisar_gestion(db: Session, s: models.Solicitud, titulo: str, texto: str) -> None:
    """Avisa al responsable asignado o, si no hay, a todos los administradores."""
    destinos = [s.responsable] if s.responsable and s.responsable.activo else _gestores(db)
    for g in destinos:
        notificar(db, g, titulo, texto, f"/solicitudes/{s.id}")


@router.get("/catalogo")
def catalogo():
    return {"tipos": [{"valor": t, "dias_habiles": DIAS_RESPUESTA[t]} for t in models.TIPOS_SOLICITUD],
            "estados": models.ESTADOS_SOLICITUD, "zonas_comunes": ZONAS_COMUNES,
            "prioridades": models.PRIORIDADES, "canales": models.CANALES_SOLICITUD,
            "lugares": models.LUGARES_SOLICITUD, "categorias": models.CATEGORIAS_SOLICITUD,
            "motivos_calificacion": models.MOTIVOS_CALIFICACION, "dias_para_reabrir": DIAS_PARA_REABRIR}


def _consulta(u: models.Usuario, estado: str | None, tipo: str | None, q: str | None,
              prioridad: str | None, categoria: str | None, responsable: str | None,
              emergencia: bool | None):
    stmt = select(models.Solicitud).order_by(models.Solicitud.fecha_radicado.desc())
    if u.rol not in models.ROLES_LECTURA_GLOBAL:
        ids = unidades_del_usuario(u)
        stmt = stmt.where((models.Solicitud.usuario_id == u.id) | (models.Solicitud.unidad_id.in_(ids)))
    if estado == "abiertas":
        stmt = stmt.where(models.Solicitud.estado.in_(("radicada", "en_tramite")))
    elif estado:
        stmt = stmt.where(models.Solicitud.estado == estado)
    if tipo:
        stmt = stmt.where(models.Solicitud.tipo == tipo)
    if prioridad == "normal":
        stmt = stmt.where((models.Solicitud.prioridad == "normal") | models.Solicitud.prioridad.is_(None))
    elif prioridad:
        stmt = stmt.where(models.Solicitud.prioridad == prioridad)
    if categoria:
        stmt = stmt.where(models.Solicitud.categoria == categoria)
    if responsable == "yo":
        stmt = stmt.where(models.Solicitud.responsable_id == u.id)
    elif responsable == "sin_asignar":
        stmt = stmt.where(models.Solicitud.responsable_id.is_(None))
    if emergencia:
        stmt = stmt.where(models.Solicitud.es_emergencia.is_(True))
    if q:
        like = f"%{q}%"
        stmt = stmt.where(models.Solicitud.asunto.ilike(like) | models.Solicitud.radicado.ilike(like))
    return stmt


@router.get("")
def listar(estado: str | None = None, tipo: str | None = None, q: str | None = None,
           prioridad: str | None = None, categoria: str | None = None, responsable: str | None = None,
           emergencia: bool | None = None,
           u: models.Usuario = Depends(usuario_actual), db: Session = Depends(get_db)):
    stmt = _consulta(u, estado, tipo, q, prioridad, categoria, responsable, emergencia)
    return [solicitud_out(s) for s in db.scalars(stmt).all()]


@router.get("/responsables")
def responsables(u: models.Usuario = Depends(usuario_actual), db: Session = Depends(get_db)):
    if not _es_gestion(u):
        raise HTTPException(403, "Solo la administración asigna responsables")
    return [{"id": x.id, "nombre": x.nombre, "rol": x.rol} for x in db.scalars(
        select(models.Usuario).where(models.Usuario.rol.in_(models.ROLES_GESTION),
                                     models.Usuario.activo.is_(True)).order_by(models.Usuario.nombre))]


@router.get("/exportar.xlsx")
def exportar(request: Request, estado: str | None = None, tipo: str | None = None, q: str | None = None,
             prioridad: str | None = None, categoria: str | None = None, responsable: str | None = None,
             emergencia: bool | None = None,
             u: models.Usuario = Depends(usuario_actual), db: Session = Depends(get_db)):
    if u.rol not in models.ROLES_LECTURA_GLOBAL:
        raise HTTPException(403, "Solo la administración, el consejo y el revisor fiscal exportan solicitudes")
    filas = []
    for s in db.scalars(_consulta(u, estado, tipo, q, prioridad, categoria, responsable, emergencia)):
        filas.append({
            "Radicado": s.radicado, "Tipo": s.tipo, "Asunto": s.asunto, "Estado": s.estado,
            "Prioridad": s.prioridad or "normal", "Emergencia": "Sí" if s.es_emergencia else "No",
            "Garantía constructora": "Sí" if s.es_garantia else "No", "Canal": s.canal or "portal",
            "Categoría": s.categoria or "", "Lugar": s.lugar or "",
            "Unidad": s.unidad.etiqueta if s.unidad else "", "Solicitante": s.usuario.nombre,
            "Responsable": s.responsable.nombre if s.responsable else "", "Ejecutor": s.ejecutor or "",
            "Radicada": s.fecha_radicado.strftime("%Y-%m-%d %H:%M"), "Fecha límite": s.fecha_limite.isoformat(),
            "Atendida": s.fecha_cierre.strftime("%Y-%m-%d %H:%M") if s.fecha_cierre else "",
            "Fuera de plazo": "" if s.cerrada_fuera_plazo is None else ("Sí" if s.cerrada_fuera_plazo else "No"),
            "Reaperturas": s.reaperturas or 0, "Calificación (1-5)": s.calificacion or "",
        })
    buf = BytesIO()
    pd.DataFrame(filas).to_excel(buf, index=False, sheet_name="Solicitudes")
    auditar(db, u.id, "exportar_solicitudes", f"{len(filas)} filas", request)
    db.commit()
    return Response(buf.getvalue(),
                    media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="solicitudes_{date.today():%Y%m%d}.xlsx"'})


@router.post("")
async def crear(request: Request,
                tipo: str = Form(...), asunto: str = Form(...), descripcion: str = Form(...),
                unidad_id: int | None = Form(None), zona_comun: str | None = Form(None),
                fecha_reserva: date | None = Form(None),
                lugar: str | None = Form(None), categoria: str | None = Form(None),
                es_emergencia: bool = Form(False), es_garantia: bool = Form(False),
                canal: str | None = Form(None),
                archivos: list[UploadFile] = File(default=[]),
                u: models.Usuario = Depends(usuario_actual), db: Session = Depends(get_db)):
    if u.rol in ROLES_SOLO_CONSULTA:
        raise HTTPException(403, "Su rol es de solo consulta")
    if tipo not in models.TIPOS_SOLICITUD:
        raise HTTPException(400, "Tipo de solicitud no válido")
    asunto, descripcion = asunto.strip(), descripcion.strip()
    if len(asunto) < 5 or len(descripcion) < 10:
        raise HTTPException(400, "Describa la solicitud con más detalle (asunto mín. 5 y descripción mín. 10 caracteres)")
    if unidad_id is None and u.unidades:
        unidad_id = u.unidades[0].unidad_id
    if unidad_id is not None and unidad_id not in unidades_del_usuario(u) and not _es_gestion(u):
        raise HTTPException(403, "No puede radicar a nombre de una unidad que no es suya")
    if unidad_id is not None and not db.get(models.Unidad, unidad_id):
        raise HTTPException(400, "La unidad no existe")
    if lugar and lugar not in models.LUGARES_SOLICITUD:
        raise HTTPException(400, "Lugar no válido")
    if categoria and categoria not in models.CATEGORIAS_SOLICITUD:
        raise HTTPException(400, "Categoría no válida")
    # Solo la administración registra solicitudes que llegan por otro canal (portería, WhatsApp, llamada…)
    canal = canal if _es_gestion(u) and canal else "portal"
    if canal not in models.CANALES_SOLICITUD:
        raise HTTPException(400, "Canal no válido")

    if tipo == "reserva_zona_comun":
        if zona_comun not in ZONAS_COMUNES or not fecha_reserva:
            raise HTTPException(400, "Indique la zona común y la fecha de la reserva")
        if fecha_reserva < date.today():
            raise HTTPException(400, "La fecha de reserva no puede ser pasada")
        choque = db.scalar(select(models.Solicitud).where(
            models.Solicitud.tipo == "reserva_zona_comun", models.Solicitud.zona_comun == zona_comun,
            models.Solicitud.fecha_reserva == fecha_reserva, models.Solicitud.estado != "cerrada"))
        if choque:
            raise HTTPException(409, f"{zona_comun} ya tiene una reserva para el {fecha_reserva:%d/%m/%Y}")

    s = models.Solicitud(radicado=_nuevo_radicado(db), usuario_id=u.id, unidad_id=unidad_id, tipo=tipo,
                         asunto=asunto, descripcion=descripcion,
                         fecha_limite=sumar_dias_habiles(date.today(), DIAS_RESPUESTA[tipo]),
                         zona_comun=zona_comun if tipo == "reserva_zona_comun" else None,
                         fecha_reserva=fecha_reserva if tipo == "reserva_zona_comun" else None,
                         lugar=lugar or None, categoria=categoria or None,
                         es_emergencia=es_emergencia, es_garantia=es_garantia, canal=canal,
                         prioridad="alta" if es_emergencia else "normal", reaperturas=0)
    db.add(s)
    db.flush()
    for a in archivos:
        if a.filename:
            nombre, ruta = await guardar_archivo(a, f"solicitudes/{s.id}")
            db.add(models.Adjunto(solicitud_id=s.id, nombre_original=nombre, ruta=ruta, subido_por=u.id))

    titulo = f"EMERGENCIA {s.radicado}" if es_emergencia else f"Nueva solicitud {s.radicado}"
    for gestor in _gestores(db):
        notificar(db, gestor, titulo, f"{u.nombre}: {asunto}", f"/solicitudes/{s.id}")
    auditar(db, u.id, "radicar_solicitud", f"{s.radicado} canal={canal}" + (" emergencia" if es_emergencia else ""),
            request)
    db.commit()
    db.refresh(s)
    return _salida(s, u)


def _obtener(db: Session, sid: int, u: models.Usuario) -> models.Solicitud:
    s = db.get(models.Solicitud, sid)
    if not s:
        raise HTTPException(404, "Solicitud no encontrada")
    if not _puede_ver(u, s):
        raise HTTPException(403, "No tiene acceso a esta solicitud")
    return s


@router.get("/{sid}")
def detalle(sid: int, u: models.Usuario = Depends(usuario_actual), db: Session = Depends(get_db)):
    return _salida(_obtener(db, sid, u), u)


@router.post("/{sid}/mensajes")
async def responder(sid: int, request: Request, texto: str = Form(...), estado: str | None = Form(None),
                    interna: bool = Form(False),
                    archivos: list[UploadFile] = File(default=[]),
                    u: models.Usuario = Depends(usuario_actual), db: Session = Depends(get_db)):
    s = _obtener(db, sid, u)
    if u.rol in ROLES_SOLO_CONSULTA:
        raise HTTPException(403, "Su rol es de solo consulta")
    if s.estado == "cerrada" and not _es_gestion(u):
        raise HTTPException(400, "La solicitud está cerrada. Puede reabrirla o radicar una nueva.")
    if interna and not _es_gestion(u):
        raise HTTPException(403, "Solo la administración escribe notas internas")
    if interna and estado:
        raise HTTPException(400, "Una nota interna no cambia el estado: envíe el cambio como respuesta al residente")
    if interna and any(a.filename for a in archivos):
        raise HTTPException(400, "Los adjuntos los ve el residente: no se pueden enviar con una nota interna")
    if estado:
        if not _es_gestion(u):
            raise HTTPException(403, "Solo la administración cambia el estado")
        if estado not in models.ESTADOS_SOLICITUD:
            raise HTTPException(400, "Estado no válido")
    texto = texto.strip()
    if not texto:
        raise HTTPException(400, "Escriba un mensaje")

    db.add(models.MensajeSolicitud(solicitud_id=s.id, usuario_id=u.id, texto=texto, interna=interna,
                                   estado_nuevo=estado if estado and estado != s.estado else None))
    if estado and estado != s.estado:
        _cambiar_estado(s, estado)
    elif _es_gestion(u) and s.estado == "radicada" and not interna:
        s.estado = "en_tramite"
    for a in archivos:
        if a.filename:
            nombre, ruta = await guardar_archivo(a, f"solicitudes/{s.id}")
            db.add(models.Adjunto(solicitud_id=s.id, nombre_original=nombre, ruta=ruta, subido_por=u.id))

    if interna:
        if s.responsable and s.responsable.id != u.id:
            notificar(db, s.responsable, f"Nota interna en {s.radicado}", texto[:200], f"/solicitudes/{s.id}")
    elif _es_gestion(u):
        notificar(db, s.usuario, f"Respuesta a su solicitud {s.radicado}",
                  f"Estado: {s.estado.replace('_', ' ')}. {texto[:200]}", f"/solicitudes/{s.id}")
    else:
        _avisar_gestion(db, s, f"Nuevo mensaje en {s.radicado}", texto[:200])
    auditar(db, u.id, "nota_interna_solicitud" if interna else "mensaje_solicitud",
            f"{s.radicado} estado={s.estado}", request)
    db.commit()
    db.refresh(s)
    return _salida(s, u)


class GestionIn(BaseModel):
    responsable_id: int | None = None
    ejecutor: str | None = Field(None, max_length=120)
    prioridad: str | None = None
    categoria: str | None = None
    lugar: str | None = None
    es_emergencia: bool | None = None
    es_garantia: bool | None = None


@router.patch("/{sid}/gestion")
def gestionar(sid: int, datos: GestionIn, request: Request,
              u: models.Usuario = Depends(usuario_actual), db: Session = Depends(get_db)):
    """Asigna responsable y ejecutor, y clasifica la solicitud. Solo envía los campos que cambian."""
    if not _es_gestion(u):
        raise HTTPException(403, "Solo la administración gestiona solicitudes")
    s = _obtener(db, sid, u)
    cambios = datos.model_dump(exclude_unset=True)
    if "prioridad" in cambios and cambios["prioridad"] not in models.PRIORIDADES:
        raise HTTPException(400, "Prioridad no válida")
    if cambios.get("categoria") and cambios["categoria"] not in models.CATEGORIAS_SOLICITUD:
        raise HTTPException(400, "Categoría no válida")
    if cambios.get("lugar") and cambios["lugar"] not in models.LUGARES_SOLICITUD:
        raise HTTPException(400, "Lugar no válido")
    nuevo_responsable = None
    if cambios.get("responsable_id") is not None:
        nuevo_responsable = db.get(models.Usuario, cambios["responsable_id"])
        if not nuevo_responsable or nuevo_responsable.rol not in models.ROLES_GESTION or not nuevo_responsable.activo:
            raise HTTPException(400, "El responsable debe ser un usuario activo de la administración")
    if "ejecutor" in cambios:
        cambios["ejecutor"] = (cambios["ejecutor"] or "").strip() or None

    antes = s.responsable_id
    for campo, valor in cambios.items():
        if campo in ("categoria", "lugar"):
            valor = valor or None
        setattr(s, campo, valor)
    if nuevo_responsable and nuevo_responsable.id != antes and nuevo_responsable.id != u.id:
        notificar(db, nuevo_responsable, f"Le asignaron la solicitud {s.radicado}", s.asunto, f"/solicitudes/{s.id}")
    auditar(db, u.id, "gestionar_solicitud",
            f"{s.radicado} " + ", ".join(f"{k}={v}" for k, v in cambios.items()), request)
    db.commit()
    db.refresh(s)
    return _salida(s, u)


@router.post("/{sid}/reabrir")
def reabrir(sid: int, request: Request, motivo: str = Form(...),
            u: models.Usuario = Depends(usuario_actual), db: Session = Depends(get_db)):
    """El residente reabre una solicitud atendida si no quedó resuelta."""
    s = _obtener(db, sid, u)
    if not _es_solicitante(u, s) or u.rol in ROLES_SOLO_CONSULTA:
        raise HTTPException(403, "Solo quien radicó la solicitud o su unidad puede reabrirla")
    if s.estado not in models.ESTADOS_ATENDIDA:
        raise HTTPException(400, "La solicitud sigue en trámite")
    if not _puede_reabrir(s):
        raise HTTPException(400, f"Pasaron más de {DIAS_PARA_REABRIR} días desde que fue atendida. Radique una nueva.")
    motivo = motivo.strip()
    if len(motivo) < 10:
        raise HTTPException(400, "Explique por qué la reabre (mínimo 10 caracteres)")
    db.add(models.MensajeSolicitud(solicitud_id=s.id, usuario_id=u.id, texto=f"Reabierta: {motivo}",
                                   estado_nuevo="en_tramite"))
    _cambiar_estado(s, "en_tramite")
    s.fecha_limite = sumar_dias_habiles(date.today(), DIAS_RESPUESTA[s.tipo])
    _avisar_gestion(db, s, f"Reabrieron la solicitud {s.radicado}", motivo[:200])
    auditar(db, u.id, "reabrir_solicitud", s.radicado, request)
    db.commit()
    db.refresh(s)
    return _salida(s, u)


class CalificacionIn(BaseModel):
    calificacion: int = Field(..., ge=1, le=5)
    motivos: list[str] = []
    comentario: str | None = Field(None, max_length=1000)


@router.post("/{sid}/calificar")
def calificar(sid: int, datos: CalificacionIn, request: Request,
              u: models.Usuario = Depends(usuario_actual), db: Session = Depends(get_db)):
    """Encuesta de satisfacción del residente cuando la solicitud fue atendida."""
    s = _obtener(db, sid, u)
    if not _es_solicitante(u, s) or u.rol in ROLES_SOLO_CONSULTA:
        raise HTTPException(403, "Solo quien radicó la solicitud o su unidad puede calificarla")
    if s.estado not in models.ESTADOS_ATENDIDA:
        raise HTTPException(400, "Podrá calificar cuando la administración atienda la solicitud")
    invalidos = set(datos.motivos) - set(models.MOTIVOS_CALIFICACION)
    if invalidos:
        raise HTTPException(400, f"Motivos no válidos: {', '.join(sorted(invalidos))}")
    s.calificacion = datos.calificacion
    s.calificacion_motivos = ",".join(dict.fromkeys(datos.motivos)) or None
    s.calificacion_comentario = (datos.comentario or "").strip() or None
    s.calificacion_fecha = datetime.now()
    if datos.calificacion <= 2:
        _avisar_gestion(db, s, f"Calificación baja en {s.radicado}",
                        f"{datos.calificacion} de 5. {s.calificacion_comentario or ''}"[:200])
    auditar(db, u.id, "calificar_solicitud", f"{s.radicado} {datos.calificacion}/5", request)
    db.commit()
    db.refresh(s)
    return _salida(s, u)


@router.get("/{sid}/adjuntos/{aid}")
def descargar_adjunto(sid: int, aid: int, u: models.Usuario = Depends(usuario_actual),
                      db: Session = Depends(get_db)):
    s = _obtener(db, sid, u)
    a = db.get(models.Adjunto, aid)
    if not a or a.solicitud_id != s.id:
        raise HTTPException(404, "Adjunto no encontrado")
    return FileResponse(ruta_absoluta(a.ruta), filename=a.nombre_original)


@router.get("/{sid}/constancia.pdf")
def constancia(sid: int, u: models.Usuario = Depends(usuario_actual), db: Session = Depends(get_db)):
    s = _obtener(db, sid, u)
    pdf = pdf_constancia_radicado(s, s.unidad.etiqueta if s.unidad else "—")
    return Response(pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="constancia_{s.radicado}.pdf"'})
