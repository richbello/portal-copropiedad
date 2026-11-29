"""Pagos en línea de la cuota de administración con Wompi (PSE, Nequi, tarjeta, Botón Bancolombia).

Flujo (documentación de Wompi: docs.wompi.co, Web Checkout y Eventos):
1. El residente pide pagar: se crea un PagoEnLinea PENDING con una referencia única y se le envía al
   Web Checkout de Wompi con la firma de integridad SHA-256(referencia + monto en centavos + moneda + secreto).
2. Wompi llama al webhook /api/pagos-en-linea/webhook. Se verifica la firma del evento
   (SHA-256 de las propiedades indicadas + timestamp + secreto de eventos).
3. Solo si el evento es auténtico, APPROVED y por el mismo valor, se registra el Pago en la cartera.
   El regreso del navegador (redirect) nunca aplica pagos.

Sin llaves de Wompi y con base SQLite (instalación local o de prueba) se usa una pasarela simulada,
para poder mostrar el flujo completo. En producción con PostgreSQL y sin llaves, el pago en línea queda apagado.
"""
import hashlib
import logging
import os
import secrets
from datetime import date, datetime
from decimal import Decimal
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import models
from ..cartera import estado_cuenta
from ..config import DATABASE_URL
from ..db import get_db
from ..notificaciones import notificar
from ..security import auditar, requiere_rol, usuario_actual, verificar_acceso_unidad

router = APIRouter(prefix="/api/pagos-en-linea", tags=["Pagos en línea"])
log = logging.getLogger("pagos")

CHECKOUT_WOMPI = "https://checkout.wompi.co/p/"
ESTADOS_FINALES = ("APPROVED", "DECLINED", "VOIDED", "ERROR")


def _env(nombre: str) -> str:
    return (os.getenv(nombre) or "").strip()


def wompi_configurado() -> bool:
    return bool(_env("WOMPI_PUBLIC_KEY") and _env("WOMPI_INTEGRITY_SECRET") and _env("WOMPI_EVENTS_SECRET"))


def simulacion_permitida() -> bool:
    if wompi_configurado():
        return False
    bandera = _env("PAGOS_SIMULADOS").lower()
    if bandera in ("0", "false", "no"):
        return False
    return bandera in ("1", "true", "si", "sí") or DATABASE_URL.startswith("sqlite")


def pasarela() -> str | None:
    return "wompi" if wompi_configurado() else "simulada" if simulacion_permitida() else None


def url_portal() -> str:
    return (_env("PORTAL_URL") or _env("RENDER_EXTERNAL_URL") or "http://localhost:8000").rstrip("/")


def firma_integridad(referencia: str, monto_centavos: int, moneda: str, secreto: str) -> str:
    return hashlib.sha256(f"{referencia}{monto_centavos}{moneda}{secreto}".encode()).hexdigest()


def firma_evento(evento: dict, secreto: str) -> str:
    """Concatena los valores de data indicados en signature.properties, el timestamp y el secreto de eventos."""
    valores = []
    for ruta in evento["signature"]["properties"]:
        nodo = evento["data"]
        for parte in ruta.split("."):
            nodo = nodo[parte]
        valores.append(str(nodo))
    return hashlib.sha256(("".join(valores) + str(evento["timestamp"]) + secreto).encode()).hexdigest()


def pago_out(p: models.PagoEnLinea) -> dict:
    return {"referencia": p.referencia, "unidad": p.unidad.etiqueta, "valor": p.valor, "estado": p.estado,
            "pasarela": p.pasarela, "medio": p.medio, "creado": p.creado, "actualizado": p.actualizado,
            "aplicado": p.pago_id is not None}


@router.get("/config")
def config(u: models.Usuario = Depends(usuario_actual)):
    return {"activo": pasarela() is not None, "pasarela": pasarela()}


class IntencionIn(BaseModel):
    unidad_id: int
    valor: Decimal


@router.post("")
def iniciar_pago(datos: IntencionIn, request: Request, u: models.Usuario = Depends(usuario_actual),
                 db: Session = Depends(get_db)):
    modo = pasarela()
    if not modo:
        raise HTTPException(503, "El pago en línea no está habilitado en este conjunto")
    if u.rol in models.ROLES_LECTURA_GLOBAL or u.rol == "porteria":
        raise HTTPException(403, "El pago en línea es para propietarios y residentes")
    verificar_acceso_unidad(u, datos.unidad_id)
    saldo = Decimal(estado_cuenta(db, datos.unidad_id)["saldo"])
    valor = datos.valor.quantize(Decimal("1"))
    if saldo <= 0:
        raise HTTPException(400, "La unidad no tiene saldo pendiente")
    if valor < 1500:
        raise HTTPException(400, "El valor mínimo para pagar en línea es $1.500")
    if valor > saldo:
        raise HTTPException(400, f"El valor supera el saldo pendiente (${saldo:,.0f})".replace(",", "."))
    referencia = f"PH{datos.unidad_id}-{datetime.now():%Y%m%d%H%M%S}-{secrets.token_hex(3).upper()}"
    p = models.PagoEnLinea(referencia=referencia, unidad_id=datos.unidad_id, usuario_id=u.id, valor=valor,
                           pasarela=modo)
    db.add(p)
    auditar(db, u.id, "iniciar_pago_en_linea", f"{referencia} {valor}", request)
    db.commit()
    if modo == "simulada":
        return {"referencia": referencia, "pasarela": modo, "url": f"/pagos/simulado/{referencia}"}
    centavos = int(valor * 100)
    parametros = {"public-key": _env("WOMPI_PUBLIC_KEY"), "currency": "COP", "amount-in-cents": centavos,
                  "reference": referencia,
                  "signature:integrity": firma_integridad(referencia, centavos, "COP", _env("WOMPI_INTEGRITY_SECRET")),
                  "redirect-url": f"{url_portal()}/pagos/resultado?ref={referencia}"}
    if u.email:
        parametros["customer-data:email"] = u.email
    return {"referencia": referencia, "pasarela": modo, "url": f"{CHECKOUT_WOMPI}?{urlencode(parametros)}"}


def aplicar_resultado(db: Session, p: models.PagoEnLinea, estado: str, transaccion_id: str | None,
                      medio: str | None, centavos: int | None) -> None:
    """Idempotente: un mismo evento repetido nunca registra el pago dos veces."""
    if p.pago_id is not None:
        return
    if estado == "APPROVED" and centavos is not None and centavos != int(p.valor * 100):
        log.warning("Pago %s aprobado por %s centavos, se esperaban %s", p.referencia, centavos, int(p.valor * 100))
        estado = "ERROR"
    p.estado, p.actualizado = estado, datetime.now()
    p.transaccion_id = transaccion_id or p.transaccion_id
    p.medio = medio or p.medio
    unidad = p.unidad
    if estado == "APPROVED":
        pago = models.Pago(unidad_id=p.unidad_id, fecha=date.today(), valor=p.valor,
                           medio="pago_en_linea", referencia=p.referencia)
        db.add(pago)
        db.flush()
        p.pago_id = pago.id
        for uu in unidad.usuarios:
            notificar(db, uu.usuario, "Pago en línea aprobado",
                      f"Recibimos su pago de ${p.valor:,.0f} para {unidad.etiqueta}. Ya se refleja en su estado de cuenta."
                      .replace(",", "."), "/estado-cuenta", whatsapp=True)
        auditar(db, None, "pago_en_linea_aprobado", f"{p.referencia} {p.valor} tx={p.transaccion_id}")
    elif estado in ESTADOS_FINALES:
        usuario = db.get(models.Usuario, p.usuario_id)
        notificar(db, usuario, "Su pago en línea no se completó",
                  f"El pago de ${p.valor:,.0f} quedó en estado {estado}. No se hizo ningún cargo a la cuenta del conjunto."
                  .replace(",", "."), "/estado-cuenta")
        auditar(db, None, "pago_en_linea_rechazado", f"{p.referencia} {estado}")


@router.post("/webhook")
async def webhook(request: Request, db: Session = Depends(get_db)):
    secreto = _env("WOMPI_EVENTS_SECRET")
    if not secreto:
        raise HTTPException(503, "Wompi no está configurado")
    try:
        evento = await request.json()
        firma = evento["signature"]["checksum"]
        calculada = firma_evento(evento, secreto)
    except Exception:
        raise HTTPException(400, "Evento mal formado")
    if not secrets.compare_digest(calculada, str(firma)):
        log.warning("Evento de Wompi con firma inválida")
        raise HTTPException(401, "Firma inválida")
    if evento.get("event") != "transaction.updated":
        return {"ok": True}
    tx = evento["data"]["transaction"]
    p = db.scalar(select(models.PagoEnLinea).where(models.PagoEnLinea.referencia == tx.get("reference")))
    if not p:
        log.warning("Evento de Wompi para una referencia desconocida: %s", tx.get("reference"))
        return {"ok": True}   # 200 para que Wompi no reintente algo que no es de este portal
    aplicar_resultado(db, p, tx.get("status", "ERROR"), tx.get("id"), tx.get("payment_method_type"),
                      tx.get("amount_in_cents"))
    db.commit()
    return {"ok": True}


def _mio(db: Session, ref: str, u: models.Usuario) -> models.PagoEnLinea:
    p = db.scalar(select(models.PagoEnLinea).where(models.PagoEnLinea.referencia == ref))
    if not p:
        raise HTTPException(404, "Pago no encontrado")
    verificar_acceso_unidad(u, p.unidad_id)
    return p


@router.get("/{ref}")
def consultar(ref: str, u: models.Usuario = Depends(usuario_actual), db: Session = Depends(get_db)):
    return pago_out(_mio(db, ref, u))


class SimulacionIn(BaseModel):
    aprobar: bool


@router.post("/{ref}/simular")
def simular(ref: str, datos: SimulacionIn, u: models.Usuario = Depends(usuario_actual), db: Session = Depends(get_db)):
    """Solo en la pasarela simulada (pruebas y demostraciones). Nunca disponible con Wompi configurado."""
    p = _mio(db, ref, u)
    if p.pasarela != "simulada" or not simulacion_permitida():
        raise HTTPException(403, "Este pago no es simulado")
    if p.usuario_id != u.id:
        raise HTTPException(403, "Solo quien inició el pago puede completarlo")
    if p.estado != "PENDING":
        raise HTTPException(400, "Este pago ya terminó")
    aplicar_resultado(db, p, "APPROVED" if datos.aprobar else "DECLINED", f"SIM-{secrets.token_hex(4)}",
                      "SIMULADO", int(p.valor * 100))
    db.commit()
    return pago_out(p)


@router.get("")
def listar(u: models.Usuario = Depends(requiere_rol(*models.ROLES_LECTURA_GLOBAL)), db: Session = Depends(get_db)):
    return [pago_out(p) for p in db.scalars(select(models.PagoEnLinea)
                                            .order_by(models.PagoEnLinea.creado.desc()).limit(200))]
