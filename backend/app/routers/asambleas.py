"""Asambleas de copropietarios: asistencia (directa o por poder), quórum y votaciones por coeficiente.

Reglas de la Ley 675 de 2001 que aplica el portal (validarlas con el reglamento de cada conjunto):
- Quórum (art. 45): más de la mitad de los coeficientes de copropiedad. En segunda convocatoria
  (art. 41) la asamblea sesiona y decide con cualquier número de asistentes.
- Mayoría simple (art. 45): más de la mitad de los coeficientes representados en la reunión.
- Mayoría calificada (art. 46): el 70 % de los coeficientes del conjunto (no solo de los asistentes).
Cada unidad vota una sola vez por pregunta, con el coeficiente que tenía al registrar la asistencia.
"""
from datetime import datetime
from decimal import Decimal
from io import BytesIO

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field
from reportlab.lib import colors
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, Spacer, Table, TableStyle
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import models
from ..db import get_db
from ..pdfs import GRIS, NORMAL, PEQ, VERDE, _doc, _encabezado, codigo_verificacion
from ..security import auditar, requiere_rol, usuario_actual
from .comunicados import ComunicadoIn, publicar

router = APIRouter(prefix="/api/asambleas", tags=["Asambleas"])

solo_admin = requiere_rol("administrador")
CIEN = Decimal(100)


def _gestion(u: models.Usuario) -> bool:
    return u.rol in models.ROLES_GESTION


def _unidades_que_vota(u: models.Usuario) -> list[models.UsuarioUnidad]:
    """Votan los propietarios (un residente o arrendatario necesita poder del propietario)."""
    return [uu for uu in u.unidades if uu.relacion == "propietario"]


def _total_coeficientes(db: Session) -> Decimal:
    return Decimal(db.scalar(select(func.coalesce(func.sum(models.Unidad.coeficiente), 0))) or 0)


def quorum(db: Session, a: models.Asamblea) -> dict:
    total = _total_coeficientes(db)
    presentes = sum((Decimal(x.coeficiente) for x in a.asistencias), Decimal(0))
    pct = (presentes / total * CIEN) if total else Decimal(0)
    return {"coeficiente_presente": round(presentes, 5), "coeficiente_total": round(total, 5),
            "pct": round(pct, 2), "unidades_presentes": len(a.asistencias),
            "unidades_total": db.scalar(select(func.count()).select_from(models.Unidad)),
            "hay_quorum": a.tipo == "segunda_convocatoria" or pct > 50}


def resultado(db: Session, a: models.Asamblea, v: models.Votacion) -> dict:
    total = _total_coeficientes(db)
    presentes = sum((Decimal(x.coeficiente) for x in a.asistencias), Decimal(0))
    opciones = [o for o in v.opciones.split(",") if o]
    por_opcion = []
    for o in opciones:
        votos = [x for x in v.votos if x.opcion == o]
        coef = sum((Decimal(x.coeficiente) for x in votos), Decimal(0))
        por_opcion.append({"opcion": o, "votos": len(votos), "coeficiente": round(coef, 5),
                           "pct_presentes": round(coef / presentes * CIEN, 2) if presentes else 0,
                           "pct_total": round(coef / total * CIEN, 2) if total else 0})
    si = next((x for x in por_opcion if x["opcion"].strip().lower() in ("sí", "si")), None)
    aprobada = None
    if si and v.estado == "cerrada":
        aprobada = si["pct_total"] >= 70 if v.mayoria == "calificada_70" else si["pct_presentes"] > 50
    return {"opciones": por_opcion, "votos": len(v.votos),
            "coeficiente_votado": round(sum((Decimal(x.coeficiente) for x in v.votos), Decimal(0)), 5),
            "aprobada": aprobada}


def asamblea_out(db: Session, a: models.Asamblea, u: models.Usuario, detalle: bool = False) -> dict:
    out = {"id": a.id, "titulo": a.titulo, "tipo": a.tipo, "fecha": a.fecha, "lugar": a.lugar,
           "orden_del_dia": a.orden_del_dia, "estado": a.estado, "abierta_en": a.abierta_en,
           "cerrada_en": a.cerrada_en, "quorum": quorum(db, a)}
    if not detalle:
        return out
    presentes = {x.unidad_id: x for x in a.asistencias}
    mias = _unidades_que_vota(u)
    out["mis_unidades"] = [{"id": uu.unidad_id, "etiqueta": uu.unidad.etiqueta,
                            "coeficiente": uu.unidad.coeficiente, "presente": uu.unidad_id in presentes,
                            "apoderado": presentes[uu.unidad_id].apoderado if uu.unidad_id in presentes else None}
                           for uu in mias]
    ids_mias = {uu.unidad_id for uu in mias}
    ve_parciales = _gestion(u) or u.rol in models.ROLES_LECTURA_GLOBAL
    out["votaciones"] = []
    for v in a.votaciones:
        r = resultado(db, a, v)
        if v.estado != "cerrada" and not ve_parciales:   # el residente no ve el conteo mientras se vota
            r = {"votos": r["votos"], "opciones": None, "aprobada": None}
        out["votaciones"].append({
            "id": v.id, "pregunta": v.pregunta, "opciones": [o for o in v.opciones.split(",") if o],
            "mayoria": v.mayoria, "estado": v.estado, "resultado": r,
            "mis_votos": {x.unidad_id: x.opcion for x in v.votos if x.unidad_id in ids_mias},
            # para la mesa de registro: qué unidades ya votaron (sin revelar por qué opción)
            "ya_votaron": [x.unidad_id for x in v.votos] if ve_parciales else None})
    if ve_parciales:
        out["asistencias"] = [{"unidad_id": x.unidad_id, "unidad": x.unidad.etiqueta, "coeficiente": x.coeficiente,
                               "apoderado": x.apoderado, "registrada": x.registrada}
                              for x in sorted(a.asistencias, key=lambda x: x.unidad.etiqueta)]
    return out


def _asamblea(db: Session, aid: int) -> models.Asamblea:
    a = db.get(models.Asamblea, aid)
    if not a:
        raise HTTPException(404, "Asamblea no encontrada")
    return a


@router.get("")
def listar(u: models.Usuario = Depends(usuario_actual), db: Session = Depends(get_db)):
    return [asamblea_out(db, a, u) for a in db.scalars(select(models.Asamblea).order_by(models.Asamblea.fecha.desc()))]


class AsambleaIn(BaseModel):
    titulo: str = Field(..., min_length=5, max_length=200)
    tipo: str = "ordinaria"
    fecha: datetime
    lugar: str | None = Field(None, max_length=300)
    orden_del_dia: str | None = None
    convocar: bool = True   # publica la convocatoria como comunicado a todo el conjunto


@router.post("")
def crear(datos: AsambleaIn, request: Request, u: models.Usuario = Depends(solo_admin),
          db: Session = Depends(get_db)):
    if datos.tipo not in models.TIPOS_ASAMBLEA:
        raise HTTPException(400, "Tipo de asamblea no válido")
    a = models.Asamblea(titulo=datos.titulo.strip(), tipo=datos.tipo, fecha=datos.fecha,
                        lugar=(datos.lugar or "").strip() or None,
                        orden_del_dia=(datos.orden_del_dia or "").strip() or None, creado_por=u.id)
    db.add(a)
    db.flush()
    if datos.convocar:
        cuerpo = (f"Se convoca a la asamblea {a.tipo.replace('_', ' ')} de copropietarios el "
                  f"{a.fecha:%d/%m/%Y} a las {a.fecha:%H:%M}" + (f", en {a.lugar}" if a.lugar else "") + ".")
        if a.orden_del_dia:
            cuerpo += f"\n\nOrden del día:\n{a.orden_del_dia}"
        cuerpo += "\n\nSi no puede asistir, puede otorgar poder a otra persona."
        publicar(db, u, ComunicadoIn(tipo="convocatoria", titulo=f"Convocatoria: {a.titulo}", cuerpo=cuerpo,
                                     vigente_hasta=a.fecha.date()))
    auditar(db, u.id, "crear_asamblea", a.titulo, request)
    db.commit()
    db.refresh(a)
    return asamblea_out(db, a, u, detalle=True)


@router.get("/{aid}")
def detalle(aid: int, u: models.Usuario = Depends(usuario_actual), db: Session = Depends(get_db)):
    return asamblea_out(db, _asamblea(db, aid), u, detalle=True)


class EstadoIn(BaseModel):
    estado: str


@router.post("/{aid}/estado")
def cambiar_estado(aid: int, datos: EstadoIn, request: Request, u: models.Usuario = Depends(solo_admin),
                   db: Session = Depends(get_db)):
    a = _asamblea(db, aid)
    if datos.estado == "abierta" and a.estado == "convocada":
        a.estado, a.abierta_en = "abierta", datetime.now()
    elif datos.estado == "cerrada" and a.estado == "abierta":
        for v in a.votaciones:
            if v.estado == "abierta":
                v.estado, v.cerrada_en = "cerrada", datetime.now()
        a.estado, a.cerrada_en = "cerrada", datetime.now()
    else:
        raise HTTPException(400, f"No se puede pasar de {a.estado} a {datos.estado}")
    auditar(db, u.id, f"asamblea_{a.estado}", a.titulo, request)
    db.commit()
    return asamblea_out(db, a, u, detalle=True)


class AsistenciaIn(BaseModel):
    unidad_id: int
    apoderado: str | None = Field(None, max_length=150)


@router.post("/{aid}/asistencia")
def registrar_asistencia(aid: int, datos: AsistenciaIn, request: Request,
                         u: models.Usuario = Depends(usuario_actual), db: Session = Depends(get_db)):
    """El propietario se registra desde el portal; la administración registra a quien llega en persona."""
    a = _asamblea(db, aid)
    if a.estado != "abierta":
        raise HTTPException(400, "La asamblea no está abierta")
    if not _gestion(u) and datos.unidad_id not in {uu.unidad_id for uu in _unidades_que_vota(u)}:
        raise HTTPException(403, "Solo el propietario de la unidad (o la administración) registra su asistencia")
    unidad = db.get(models.Unidad, datos.unidad_id)
    if not unidad:
        raise HTTPException(404, "Unidad no encontrada")
    if db.get(models.AsambleaAsistencia, (a.id, unidad.id)):
        raise HTTPException(409, f"{unidad.etiqueta} ya está registrada")
    db.add(models.AsambleaAsistencia(asamblea_id=a.id, unidad_id=unidad.id, coeficiente=unidad.coeficiente,
                                     registrada_por=u.id, apoderado=(datos.apoderado or "").strip() or None))
    auditar(db, u.id, "asistencia_asamblea", f"{a.titulo}: {unidad.etiqueta}"
            + (f" por poder a {datos.apoderado}" if datos.apoderado else ""), request)
    db.commit()
    db.refresh(a)
    return asamblea_out(db, a, u, detalle=True)


@router.delete("/{aid}/asistencia/{unidad_id}")
def quitar_asistencia(aid: int, unidad_id: int, request: Request, u: models.Usuario = Depends(solo_admin),
                      db: Session = Depends(get_db)):
    a = _asamblea(db, aid)
    x = db.get(models.AsambleaAsistencia, (a.id, unidad_id))
    if not x:
        raise HTTPException(404, "Esa unidad no está registrada")
    if any(vt.unidad_id == unidad_id for v in a.votaciones for vt in v.votos):
        raise HTTPException(400, "La unidad ya votó; no se puede retirar su asistencia")
    db.delete(x)
    auditar(db, u.id, "quitar_asistencia_asamblea", f"{a.titulo}: {unidad_id}", request)
    db.commit()
    db.refresh(a)
    return asamblea_out(db, a, u, detalle=True)


class VotacionIn(BaseModel):
    pregunta: str = Field(..., min_length=5, max_length=300)
    opciones: list[str] = ["Sí", "No", "Abstención"]
    mayoria: str = "simple"


@router.post("/{aid}/votaciones")
def crear_votacion(aid: int, datos: VotacionIn, request: Request, u: models.Usuario = Depends(solo_admin),
                   db: Session = Depends(get_db)):
    a = _asamblea(db, aid)
    if a.estado == "cerrada":
        raise HTTPException(400, "La asamblea ya está cerrada")
    if datos.mayoria not in models.MAYORIAS:
        raise HTTPException(400, "Mayoría no válida")
    opciones = list(dict.fromkeys(o.strip().replace(",", " ") for o in datos.opciones if o.strip()))
    if len(opciones) < 2:
        raise HTTPException(400, "Indique al menos dos opciones")
    db.add(models.Votacion(asamblea_id=a.id, pregunta=datos.pregunta.strip(), opciones=",".join(opciones),
                           mayoria=datos.mayoria))
    auditar(db, u.id, "crear_votacion", f"{a.titulo}: {datos.pregunta}", request)
    db.commit()
    db.refresh(a)
    return asamblea_out(db, a, u, detalle=True)


def _votacion(db: Session, vid: int) -> models.Votacion:
    v = db.get(models.Votacion, vid)
    if not v:
        raise HTTPException(404, "Votación no encontrada")
    return v


@router.post("/votaciones/{vid}/estado")
def estado_votacion(vid: int, datos: EstadoIn, request: Request, u: models.Usuario = Depends(solo_admin),
                    db: Session = Depends(get_db)):
    v = _votacion(db, vid)
    a = _asamblea(db, v.asamblea_id)
    if datos.estado == "abierta" and v.estado == "preparada":
        if a.estado != "abierta":
            raise HTTPException(400, "Abra primero la asamblea")
        if not quorum(db, a)["hay_quorum"]:
            raise HTTPException(400, "No hay quórum: se necesita más del 50 % de los coeficientes")
        v.estado, v.abierta_en = "abierta", datetime.now()
    elif datos.estado == "cerrada" and v.estado == "abierta":
        v.estado, v.cerrada_en = "cerrada", datetime.now()
    else:
        raise HTTPException(400, f"No se puede pasar de {v.estado} a {datos.estado}")
    auditar(db, u.id, f"votacion_{v.estado}", v.pregunta, request)
    db.commit()
    return asamblea_out(db, a, u, detalle=True)


class VotoIn(BaseModel):
    unidad_id: int
    opcion: str


@router.post("/votaciones/{vid}/votar")
def votar(vid: int, datos: VotoIn, request: Request, u: models.Usuario = Depends(usuario_actual),
          db: Session = Depends(get_db)):
    v = _votacion(db, vid)
    a = _asamblea(db, v.asamblea_id)
    if v.estado != "abierta":
        raise HTTPException(400, "La votación no está abierta")
    if not _gestion(u) and datos.unidad_id not in {uu.unidad_id for uu in _unidades_que_vota(u)}:
        raise HTTPException(403, "Solo el propietario de la unidad (o la administración, para quien vota en persona) vota")
    asistencia = db.get(models.AsambleaAsistencia, (a.id, datos.unidad_id))
    if not asistencia:
        raise HTTPException(400, "Registre primero la asistencia de la unidad")
    if datos.opcion not in v.opciones.split(","):
        raise HTTPException(400, "Opción no válida")
    if db.get(models.Voto, (v.id, datos.unidad_id)):
        raise HTTPException(409, "Esta unidad ya votó en esta pregunta")
    db.add(models.Voto(votacion_id=v.id, unidad_id=datos.unidad_id, opcion=datos.opcion,
                       coeficiente=asistencia.coeficiente, usuario_id=u.id))
    auditar(db, u.id, "votar", f"{v.pregunta}: unidad {datos.unidad_id}", request)   # sin la opción: voto reservado
    db.commit()
    db.refresh(a)
    return asamblea_out(db, a, u, detalle=True)


@router.get("/{aid}/acta.pdf")
def acta(aid: int, u: models.Usuario = Depends(usuario_actual), db: Session = Depends(get_db)):
    """Constancia de asistencia, quórum y resultados, para anexar al acta que firman presidente y secretario."""
    a = _asamblea(db, aid)
    if a.estado != "cerrada" and u.rol not in models.ROLES_LECTURA_GLOBAL:
        raise HTTPException(400, "La constancia está disponible cuando se cierre la asamblea")
    q = quorum(db, a)
    buf = BytesIO()
    el = _encabezado("Constancia de quórum y votaciones")
    el.append(Paragraph(f"<b>{a.titulo}</b><br/>Asamblea {a.tipo.replace('_', ' ')} · {a.fecha:%d/%m/%Y %H:%M}"
                        + (f" · {a.lugar}" if a.lugar else ""), NORMAL))
    el.append(Spacer(1, 0.3 * cm))
    el.append(Paragraph(f"Asistencia: {q['unidades_presentes']} de {q['unidades_total']} unidades, "
                        f"{q['coeficiente_presente']} de {q['coeficiente_total']} coeficientes ({q['pct']} %). "
                        + ("<b>Hubo quórum.</b>" if q["hay_quorum"] else "<b>No hubo quórum.</b>"), NORMAL))
    estilo = TableStyle([("FONTSIZE", (0, 0), (-1, -1), 8.5), ("BACKGROUND", (0, 0), (-1, 0), VERDE),
                         ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                         ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, GRIS])])
    for v in a.votaciones:
        r = resultado(db, a, v)
        el += [Spacer(1, 0.4 * cm), Paragraph(f"<b>{v.pregunta}</b> (mayoría "
                                              f"{'calificada del 70 %' if v.mayoria == 'calificada_70' else 'simple'})",
                                              NORMAL)]
        filas = [["Opción", "Unidades", "Coeficiente", "% asistentes", "% del conjunto"]] + \
            [[o["opcion"], o["votos"], str(o["coeficiente"]), f"{o['pct_presentes']} %", f"{o['pct_total']} %"]
             for o in r["opciones"]]
        t = Table(filas, colWidths=[5 * cm, 2.2 * cm, 3 * cm, 3 * cm, 3.3 * cm])
        t.setStyle(estilo)
        el.append(t)
        if r["aprobada"] is not None:
            el.append(Paragraph("Resultado: <b>" + ("APROBADA" if r["aprobada"] else "NO APROBADA") + "</b>", NORMAL))
    el += [Spacer(1, 0.4 * cm), Paragraph("<b>Unidades asistentes</b>", NORMAL)]
    filas = [["Unidad", "Coeficiente", "Asiste por poder", "Registro"]] + \
        [[x.unidad.etiqueta, str(x.coeficiente), x.apoderado or "—", f"{x.registrada:%H:%M}"]
         for x in sorted(a.asistencias, key=lambda x: x.unidad.etiqueta)]
    t = Table(filas, colWidths=[4.5 * cm, 3 * cm, 6 * cm, 3 * cm], repeatRows=1)
    t.setStyle(estilo)
    el += [t, Spacer(1, 0.4 * cm),
           Paragraph("Quórum y mayorías calculados por coeficiente de copropiedad (Ley 675 de 2001, arts. 37, 45 y 46). "
                     "Este documento soporta el acta; no la reemplaza.", PEQ),
           Paragraph(f"Código de verificación: {codigo_verificacion('ASAM', a.id, a.cerrada_en)}", PEQ)]
    _doc(buf).build(el)
    return Response(buf.getvalue(), media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="asamblea_{a.id}.pdf"'})
