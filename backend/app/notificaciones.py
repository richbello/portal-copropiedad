"""Notificaciones dentro del portal y, si hay SMTP configurado, por correo."""
import json
import logging
import os
import re
import smtplib
import urllib.request
from email.message import EmailMessage

from sqlalchemy.orm import Session

from . import models

log = logging.getLogger("notificaciones")

SMTP_HOST = os.getenv("SMTP_HOST")
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_USER = os.getenv("SMTP_USER")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD")
SMTP_FROM = os.getenv("SMTP_FROM", SMTP_USER or "no-reply@conjunto.local")


# WhatsApp Business (Cloud API de Meta). Opcional: sin estas variables no se envía nada por WhatsApp.
# Los mensajes que inicia la empresa deben usar una plantilla aprobada por Meta con dos variables
# en el cuerpo: {{1}} = título y {{2}} = texto del aviso.
WHATSAPP_TOKEN = os.getenv("WHATSAPP_TOKEN")
WHATSAPP_PHONE_ID = os.getenv("WHATSAPP_PHONE_ID")
WHATSAPP_PLANTILLA = os.getenv("WHATSAPP_PLANTILLA", "aviso_portal")
WHATSAPP_IDIOMA = os.getenv("WHATSAPP_IDIOMA", "es")


def whatsapp_activo() -> bool:
    return bool(WHATSAPP_TOKEN and WHATSAPP_PHONE_ID)


def notificar(db: Session, usuario: models.Usuario, titulo: str, texto: str, enlace: str | None = None,
              whatsapp: bool = False):
    """Aviso dentro del portal y por correo. Con whatsapp=True también por WhatsApp, si está configurado."""
    db.add(models.Notificacion(usuario_id=usuario.id, titulo=titulo, texto=texto, enlace=enlace))
    enviar_correo(usuario.email, titulo, texto)
    if whatsapp and usuario.telefono:
        enviar_whatsapp(usuario.telefono, titulo, texto)


def numero_whatsapp(telefono: str) -> str | None:
    """Normaliza un celular colombiano a formato internacional sin '+': 3001234567 -> 573001234567."""
    d = re.sub(r"\D", "", telefono or "")
    if len(d) == 10 and d.startswith("3"):
        return "57" + d
    if len(d) == 12 and d.startswith("57"):
        return d
    return None


def enviar_whatsapp(telefono: str, titulo: str, texto: str) -> bool:
    numero = numero_whatsapp(telefono)
    if not whatsapp_activo() or not numero:
        log.info("[whatsapp simulado] para=%s titulo=%s", telefono, titulo)
        return False
    cuerpo = {"messaging_product": "whatsapp", "to": numero, "type": "template",
              "template": {"name": WHATSAPP_PLANTILLA, "language": {"code": WHATSAPP_IDIOMA},
                           "components": [{"type": "body", "parameters": [
                               {"type": "text", "text": titulo[:200]}, {"type": "text", "text": texto[:900]}]}]}}
    req = urllib.request.Request(f"https://graph.facebook.com/v20.0/{WHATSAPP_PHONE_ID}/messages",
                                 data=json.dumps(cuerpo).encode(), method="POST",
                                 headers={"Authorization": f"Bearer {WHATSAPP_TOKEN}",
                                          "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return 200 <= r.status < 300
    except Exception as e:  # WhatsApp nunca debe tumbar la operación
        log.warning("No se pudo enviar WhatsApp a %s: %s", numero, e)
        return False


def enviar_correo(destino: str, asunto: str, cuerpo: str) -> None:
    if not SMTP_HOST:
        log.info("[correo simulado] para=%s asunto=%s", destino, asunto)
        return
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = SMTP_FROM, destino, asunto
    msg.set_content(cuerpo)
    try:
        with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=10) as s:
            s.starttls()
            if SMTP_USER:
                s.login(SMTP_USER, SMTP_PASSWORD)
            s.send_message(msg)
    except Exception as e:  # el correo nunca debe tumbar la operación
        log.warning("No se pudo enviar correo a %s: %s", destino, e)
