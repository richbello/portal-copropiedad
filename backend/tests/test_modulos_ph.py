"""Portería, comunicados, asambleas con votación por coeficiente y pagos en línea (Wompi y simulados)."""
import hashlib
import os
import tempfile
from datetime import date
from decimal import Decimal

import pytest

_tmp = tempfile.mkdtemp()
os.environ.setdefault("DATABASE_URL", f"sqlite:///{_tmp}/test.db")
os.environ.setdefault("UPLOAD_DIR", f"{_tmp}/uploads")

from fastapi.testclient import TestClient  # noqa: E402

import seed  # noqa: E402
from app.notificaciones import numero_whatsapp  # noqa: E402
from app.routers.pagos import firma_integridad  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(scope="module")
def c():
    seed.main()
    return TestClient(app)


def h(c, email):
    r = c.post("/api/auth/login", json={"email": email, "password": seed.CLAVE_DEMO})
    assert r.status_code == 200, r.text
    return {"Authorization": "Bearer " + r.json()["access_token"]}


def mi_unidad(c, hd):
    return c.get("/api/auth/me", headers=hd).json()["unidades"][0]["id"]


def notifs(c, hd):
    return [n["titulo"] for n in c.get("/api/auth/notificaciones", headers=hd).json()]


# ------------------------------------------------------------------ portería
def test_visita_preautorizada_y_paquete(c):
    p, port = h(c, "propietario@conjunto.co"), h(c, "porteria@conjunto.co")
    unidad = mi_unidad(c, p)
    hoy = date.today().isoformat()

    r = c.post("/api/porteria/visitas", headers=p, json={"unidad_id": unidad, "nombre": "Técnico de Claro",
                                                          "tipo": "servicio", "fecha_esperada": hoy})
    assert r.status_code == 200, r.text
    vid = r.json()["id"]
    assert c.post("/api/porteria/visitas", headers=p, json={"unidad_id": unidad + 1, "nombre": "Otro",
                                                             "fecha_esperada": hoy}).status_code == 403
    assert c.post(f"/api/porteria/visitas/{vid}/ingreso", headers=p).status_code == 403

    turno = c.get("/api/porteria/visitas", headers=port).json()
    assert any(v["id"] == vid and v["preautorizada"] for v in turno)
    assert c.post(f"/api/porteria/visitas/{vid}/ingreso", headers=port).json()["estado"] == "adentro"
    assert "Llegó Técnico de Claro" in notifs(c, p)
    assert c.post(f"/api/porteria/visitas/{vid}/salida", headers=port).json()["estado"] == "salio"

    # portería registra a alguien que llega sin aviso
    r = c.post("/api/porteria/visitas", headers=port, json={"unidad_id": unidad, "nombre": "Domicilio Ifood",
                                                             "tipo": "domicilio", "ingresa_ya": True})
    assert r.json()["estado"] == "adentro"

    r = c.post("/api/porteria/paquetes", headers=port, json={"unidad_id": unidad, "empresa": "Coordinadora",
                                                              "descripcion": "Sobre"})
    pid = r.json()["id"]
    assert "Tiene un paquete en portería" in notifs(c, p)
    assert any(x["id"] == pid for x in c.get("/api/porteria/paquetes", headers=p).json())
    assert c.post("/api/porteria/paquetes", headers=p, json={"unidad_id": unidad, "descripcion": "x"}).status_code == 403
    assert c.post(f"/api/porteria/paquetes/{pid}/entregar", headers=port, json={"entregado_a": "Carlos Ramírez"}) \
        .json()["entregado_a"] == "Carlos Ramírez"
    assert all(x["id"] != pid for x in c.get("/api/porteria/paquetes", headers=p).json())

    # otro propietario no ve las visitas de esta unidad
    otro = c.get("/api/porteria/visitas", headers=h(c, "diana.torres@correo.co")).json()
    assert all(v["unidad_id"] != unidad for v in otro)


# --------------------------------------------------------------- comunicados
def test_comunicado_por_torre_y_lecturas(c):
    a, p = h(c, "admin@conjunto.co"), h(c, "propietario@conjunto.co")
    torre = c.get("/api/admin/unidades", headers=a).json()[0]["torre"]
    otra_torre = next(u for u in c.get("/api/admin/unidades", headers=a).json() if u["torre"] != torre)
    r = c.post("/api/comunicados", headers=a, json={"tipo": "emergencia", "titulo": "Fuga de gas en el sótano",
                                                    "cuerpo": "Evacuar el sótano y no usar encendedores.",
                                                    "torre": torre})
    assert r.status_code == 200, r.text
    com = r.json()
    assert com["destinatarios"] >= 1 and com["leidos"] == 0 and com["destino"] == f"Torre {torre}"
    assert "URGENTE: Fuga de gas en el sótano" in notifs(c, p)

    assert c.get("/api/comunicados/sin-leer", headers=p).json()["total"] >= 1
    assert c.post(f"/api/comunicados/{com['id']}/leer", headers=p).status_code == 200
    assert any(x["leido"] for x in c.get(f"/api/comunicados/{com['id']}/lecturas", headers=a).json())
    assert c.get(f"/api/comunicados/{com['id']}", headers=a).json()["leidos"] == 1

    # un propietario de otra torre no lo recibe
    dueno = otra_torre["usuarios"][0]["id"]
    usuarios = c.get("/api/admin/usuarios", headers=a).json()
    email = next(x["email"] for x in usuarios if x["id"] == dueno)
    ho = h(c, email)
    assert all(x["id"] != com["id"] for x in c.get("/api/comunicados", headers=ho).json())
    assert c.get(f"/api/comunicados/{com['id']}", headers=ho).status_code == 403
    assert c.post("/api/comunicados", headers=p, json={"titulo": "No permitido", "cuerpo": "El propietario no publica"}) \
        .status_code == 403


# ----------------------------------------------------------------- asambleas
def test_asamblea_quorum_y_votacion_por_coeficiente(c):
    a, p = h(c, "admin@conjunto.co"), h(c, "propietario@conjunto.co")
    r = c.post("/api/asambleas", headers=a, json={"titulo": "Asamblea extraordinaria fachadas",
                                                  "tipo": "extraordinaria", "fecha": "2026-12-15T19:00",
                                                  "orden_del_dia": "1. Pintura de fachadas"})
    assert r.status_code == 200, r.text
    asam = r.json()
    assert any("Convocatoria" in t for t in notifs(c, p))
    unidad = mi_unidad(c, p)
    assert c.post(f"/api/asambleas/{asam['id']}/asistencia", headers=p, json={"unidad_id": unidad}).status_code == 400

    c.post(f"/api/asambleas/{asam['id']}/estado", headers=a, json={"estado": "abierta"})
    d = c.post(f"/api/asambleas/{asam['id']}/asistencia", headers=p, json={"unidad_id": unidad}).json()
    assert d["quorum"]["unidades_presentes"] == 1 and not d["quorum"]["hay_quorum"]
    assert c.post(f"/api/asambleas/{asam['id']}/asistencia", headers=p,
                  json={"unidad_id": unidad}).status_code == 409

    d = c.post(f"/api/asambleas/{asam['id']}/votaciones", headers=a,
               json={"pregunta": "¿Aprueba pintar las fachadas?", "mayoria": "simple"}).json()
    vid = d["votaciones"][0]["id"]
    assert c.post(f"/api/asambleas/votaciones/{vid}/estado", headers=a, json={"estado": "abierta"}).status_code == 400

    # la administración registra a los asistentes presenciales hasta pasar el 50 % de coeficientes
    unidades = c.get("/api/admin/unidades", headers=a).json()
    for un in unidades:
        if un["id"] == unidad:
            continue
        d = c.post(f"/api/asambleas/{asam['id']}/asistencia", headers=a,
                   json={"unidad_id": un["id"], "apoderado": "Vecino" if un["id"] % 5 == 0 else None}).json()
        if d["quorum"]["hay_quorum"]:
            break
    assert d["quorum"]["hay_quorum"] and d["quorum"]["pct"] > 50
    presentes = [x["unidad_id"] for x in d["asistencias"]]

    assert c.post(f"/api/asambleas/votaciones/{vid}/estado", headers=a, json={"estado": "abierta"}).status_code == 200
    assert c.post(f"/api/asambleas/votaciones/{vid}/votar", headers=p,
                  json={"unidad_id": unidad, "opcion": "Tal vez"}).status_code == 400
    d = c.post(f"/api/asambleas/votaciones/{vid}/votar", headers=p, json={"unidad_id": unidad, "opcion": "No"}).json()
    assert d["votaciones"][0]["mis_votos"] == {str(unidad): "No"}
    assert d["votaciones"][0]["resultado"]["opciones"] is None          # el propietario no ve el conteo parcial
    assert c.post(f"/api/asambleas/votaciones/{vid}/votar", headers=p,
                  json={"unidad_id": unidad, "opcion": "Sí"}).status_code == 409
    for uid in presentes:
        if uid != unidad:
            c.post(f"/api/asambleas/votaciones/{vid}/votar", headers=a, json={"unidad_id": uid, "opcion": "Sí"})

    c.post(f"/api/asambleas/votaciones/{vid}/estado", headers=a, json={"estado": "cerrada"})
    d = c.get(f"/api/asambleas/{asam['id']}", headers=p).json()
    res = d["votaciones"][0]["resultado"]
    si = next(o for o in res["opciones"] if o["opcion"] == "Sí")
    assert res["aprobada"] is (si["pct_presentes"] > 50)
    total = sum(Decimal(str(o["coeficiente"])) for o in res["opciones"])
    assert total == Decimal(str(d["quorum"]["coeficiente_presente"]))

    # mayoría calificada: se mide contra el 100 % del conjunto, no contra los presentes
    d = c.post(f"/api/asambleas/{asam['id']}/votaciones", headers=a,
               json={"pregunta": "¿Aprueba cambiar el uso del salón comunal?", "mayoria": "calificada_70"}).json()
    v2 = d["votaciones"][1]["id"]
    c.post(f"/api/asambleas/votaciones/{v2}/estado", headers=a, json={"estado": "abierta"})
    for uid in presentes:
        c.post(f"/api/asambleas/votaciones/{v2}/votar", headers=a, json={"unidad_id": uid, "opcion": "Sí"})
    c.post(f"/api/asambleas/{asam['id']}/estado", headers=a, json={"estado": "cerrada"})
    d = c.get(f"/api/asambleas/{asam['id']}", headers=a).json()
    r2 = d["votaciones"][1]["resultado"]
    assert d["votaciones"][1]["estado"] == "cerrada"
    assert r2["aprobada"] is (next(o for o in r2["opciones"] if o["opcion"] == "Sí")["pct_total"] >= 70)
    assert c.get(f"/api/asambleas/{asam['id']}/acta.pdf", headers=p).content[:4] == b"%PDF"


# ------------------------------------------------------------- pagos en línea
def test_firma_integridad_wompi():
    # Concatenación referencia + centavos + moneda + secreto, SHA-256 en hexadecimal (docs.wompi.co)
    esperado = hashlib.sha256(b"sk8-438k4-xmxm392-sn2m2490000COPsecreto").hexdigest()
    assert firma_integridad("sk8-438k4-xmxm392-sn2m", 2490000, "COP", "secreto") == esperado
    assert numero_whatsapp("300 123 4567") == "573001234567" and numero_whatsapp("12345") is None


def test_pago_simulado_aplica_a_la_cartera(c, monkeypatch):
    for k in ("WOMPI_PUBLIC_KEY", "WOMPI_INTEGRITY_SECRET", "WOMPI_EVENTS_SECRET", "PAGOS_SIMULADOS"):
        monkeypatch.delenv(k, raising=False)
    p = h(c, "propietario@conjunto.co")
    unidad = mi_unidad(c, p)
    assert c.get("/api/pagos-en-linea/config", headers=p).json() == {"activo": True, "pasarela": "simulada"}
    saldo = Decimal(str(c.get(f"/api/unidades/{unidad}/estado-cuenta", headers=p).json()["saldo"]))
    assert saldo > 0
    assert c.post("/api/pagos-en-linea", headers=p, json={"unidad_id": unidad, "valor": str(saldo + 1)}).status_code == 400
    assert c.post("/api/pagos-en-linea", headers=p, json={"unidad_id": unidad + 1, "valor": "5000"}).status_code == 403

    r = c.post("/api/pagos-en-linea", headers=p, json={"unidad_id": unidad, "valor": "50000"}).json()
    assert r["url"].startswith("/pagos/simulado/")
    rechazado = c.post(f"/api/pagos-en-linea/{r['referencia']}/simular", headers=p, json={"aprobar": False}).json()
    assert rechazado["estado"] == "DECLINED" and not rechazado["aplicado"]

    r = c.post("/api/pagos-en-linea", headers=p, json={"unidad_id": unidad, "valor": "50000"}).json()
    ok = c.post(f"/api/pagos-en-linea/{r['referencia']}/simular", headers=p, json={"aprobar": True}).json()
    assert ok["estado"] == "APPROVED" and ok["aplicado"]
    assert c.post(f"/api/pagos-en-linea/{r['referencia']}/simular", headers=p, json={"aprobar": True}).status_code == 400
    nuevo = Decimal(str(c.get(f"/api/unidades/{unidad}/estado-cuenta", headers=p).json()["saldo"]))
    assert nuevo == saldo - 50000
    assert "Pago en línea aprobado" in notifs(c, p)

    monkeypatch.setenv("PAGOS_SIMULADOS", "0")
    assert c.get("/api/pagos-en-linea/config", headers=p).json()["activo"] is False


def _evento(ref, estado, centavos, secreto, tx="1234-1610641025-49201"):
    data = {"transaction": {"id": tx, "amount_in_cents": centavos, "reference": ref, "currency": "COP",
                            "payment_method_type": "PSE", "status": estado}}
    props = ["transaction.id", "transaction.status", "transaction.amount_in_cents"]
    ts = 1700000000
    checksum = hashlib.sha256(f"{tx}{estado}{centavos}{ts}{secreto}".encode()).hexdigest()
    return {"event": "transaction.updated", "data": data, "environment": "test",
            "signature": {"properties": props, "checksum": checksum}, "timestamp": ts}


def test_wompi_checkout_y_webhook(c, monkeypatch):
    monkeypatch.setenv("WOMPI_PUBLIC_KEY", "pub_test_abc")
    monkeypatch.setenv("WOMPI_INTEGRITY_SECRET", "test_integrity_xyz")
    monkeypatch.setenv("WOMPI_EVENTS_SECRET", "test_events_xyz")
    monkeypatch.setenv("PORTAL_URL", "https://portal.ejemplo.co")
    p = h(c, "propietario@conjunto.co")
    unidad = mi_unidad(c, p)
    r = c.post("/api/pagos-en-linea", headers=p, json={"unidad_id": unidad, "valor": "20000"}).json()
    assert r["pasarela"] == "wompi" and r["url"].startswith("https://checkout.wompi.co/p/?")
    assert "amount-in-cents=2000000" in r["url"] and "public-key=pub_test_abc" in r["url"]
    assert firma_integridad(r["referencia"], 2000000, "COP", "test_integrity_xyz") in r["url"]
    assert "redirect-url=https%3A%2F%2Fportal.ejemplo.co%2Fpagos%2Fresultado" in r["url"]
    # con Wompi configurado no se puede simular
    assert c.post(f"/api/pagos-en-linea/{r['referencia']}/simular", headers=p, json={"aprobar": True}).status_code == 403

    saldo = Decimal(str(c.get(f"/api/unidades/{unidad}/estado-cuenta", headers=p).json()["saldo"]))
    falso = _evento(r["referencia"], "APPROVED", 2000000, "otro-secreto")
    assert c.post("/api/pagos-en-linea/webhook", json=falso).status_code == 401
    otro_valor = _evento(r["referencia"], "APPROVED", 100, "test_events_xyz")
    assert c.post("/api/pagos-en-linea/webhook", json=otro_valor).status_code == 200
    assert c.get(f"/api/pagos-en-linea/{r['referencia']}", headers=p).json()["estado"] == "ERROR"

    r = c.post("/api/pagos-en-linea", headers=p, json={"unidad_id": unidad, "valor": "20000"}).json()
    bueno = _evento(r["referencia"], "APPROVED", 2000000, "test_events_xyz")
    assert c.post("/api/pagos-en-linea/webhook", json=bueno).status_code == 200
    assert c.post("/api/pagos-en-linea/webhook", json=bueno).status_code == 200   # reintento de Wompi: no duplica
    estado = c.get(f"/api/pagos-en-linea/{r['referencia']}", headers=p).json()
    assert estado["estado"] == "APPROVED" and estado["aplicado"] and estado["medio"] == "PSE"
    assert Decimal(str(c.get(f"/api/unidades/{unidad}/estado-cuenta", headers=p).json()["saldo"])) == saldo - 20000
    assert len(c.get("/api/pagos-en-linea", headers=h(c, "admin@conjunto.co")).json()) >= 2


def test_porteria_no_ve_finanzas_ni_actas(c):
    port, a = h(c, "porteria@conjunto.co"), h(c, "admin@conjunto.co")
    docs = c.get("/api/documentos", headers=port).json()
    assert docs and all(d["categoria"] in ("manual_convivencia", "reglamento", "circular") for d in docs)
    privado = next(d for d in c.get("/api/documentos", headers=a).json()
                   if d["categoria"] not in ("manual_convivencia", "reglamento", "circular"))
    assert c.get(f"/api/documentos/{privado['id']}/archivo", headers=port).status_code == 404
    assert c.get("/api/presupuesto", headers=port).status_code == 403
    assert c.get("/api/presupuesto", headers=h(c, "propietario@conjunto.co")).status_code == 200
