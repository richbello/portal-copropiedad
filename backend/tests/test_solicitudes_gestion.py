"""Gestión de solicitudes: responsable, notas internas, reapertura, calificación, indicadores y exportación."""
import os
import tempfile
from io import BytesIO

import pandas as pd
import pytest
from sqlalchemy import text

_tmp = tempfile.mkdtemp()
os.environ.setdefault("DATABASE_URL", f"sqlite:///{_tmp}/test.db")
os.environ.setdefault("UPLOAD_DIR", f"{_tmp}/uploads")

from fastapi.testclient import TestClient  # noqa: E402

import seed  # noqa: E402
from app.db import engine  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(scope="module")
def c():
    seed.main()
    return TestClient(app)


def h(c, email):
    r = c.post("/api/auth/login", json={"email": email, "password": seed.CLAVE_DEMO})
    assert r.status_code == 200, r.text
    return {"Authorization": "Bearer " + r.json()["access_token"]}


def radicar(c, hd, **extra):
    datos = {"tipo": "dano_locativo", "asunto": "Filtración en el baño",
             "descripcion": "Gotea agua del techo del baño social desde anoche."}
    datos.update(extra)
    r = c.post("/api/solicitudes", headers=hd, data=datos)
    assert r.status_code == 200, r.text
    return r.json()


def test_radicar_con_clasificacion_y_emergencia(c):
    p, a = h(c, "propietario@conjunto.co"), h(c, "admin@conjunto.co")
    s = radicar(c, p, lugar="apartamento", categoria="agua_humedad", es_emergencia="true", es_garantia="true",
                canal="whatsapp")
    assert s["es_emergencia"] and s["prioridad"] == "alta" and s["es_garantia"]
    assert s["categoria"] == "agua_humedad" and s["lugar"] == "apartamento"
    assert s["canal"] == "portal"            # el residente no puede declarar otro canal
    notifs = c.get("/api/auth/notificaciones", headers=a).json()
    assert any(n["titulo"] == f"EMERGENCIA {s['radicado']}" for n in notifs)

    assert c.post("/api/solicitudes", headers=p, data={
        "tipo": "queja", "asunto": "Ruido nocturno", "descripcion": "Música alta todas las noches",
        "categoria": "inventada"}).status_code == 400


def test_administracion_radica_desde_porteria(c):
    a = h(c, "admin@conjunto.co")
    unidad = c.get("/api/admin/unidades", headers=a).json()[3]["id"]
    s = radicar(c, a, unidad_id=unidad, canal="porteria")
    assert s["canal"] == "porteria"


def test_consejo_no_radica(c):
    assert c.post("/api/solicitudes", headers=h(c, "consejo@conjunto.co"), data={
        "tipo": "queja", "asunto": "Prueba consejo", "descripcion": "El consejo es de solo consulta"}).status_code == 403


def test_asignar_responsable_y_ejecutor(c):
    p, a, cont = h(c, "propietario@conjunto.co"), h(c, "admin@conjunto.co"), h(c, "contador@conjunto.co")
    s = radicar(c, p)
    responsables = c.get("/api/solicitudes/responsables", headers=a).json()
    contador = next(x for x in responsables if x["rol"] == "contador")
    assert c.get("/api/solicitudes/responsables", headers=p).status_code == 403

    r = c.patch(f"/api/solicitudes/{s['id']}/gestion", headers=a,
                json={"responsable_id": contador["id"], "ejecutor": "Plomería Gómez", "prioridad": "alta",
                      "categoria": "agua_humedad"})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["responsable"] == contador["nombre"] and d["ejecutor"] == "Plomería Gómez" and d["prioridad"] == "alta"
    assert any(s["radicado"] in n["titulo"] for n in c.get("/api/auth/notificaciones", headers=cont).json())

    # solo envía lo que cambia: lo demás queda igual
    d = c.patch(f"/api/solicitudes/{s['id']}/gestion", headers=a, json={"prioridad": "baja"}).json()
    assert d["prioridad"] == "baja" and d["ejecutor"] == "Plomería Gómez"

    assert c.patch(f"/api/solicitudes/{s['id']}/gestion", headers=p, json={"prioridad": "alta"}).status_code == 403
    propietario_id = c.get("/api/auth/me", headers=p).json()["id"]
    assert c.patch(f"/api/solicitudes/{s['id']}/gestion", headers=a,
                   json={"responsable_id": propietario_id}).status_code == 400

    mias = c.get("/api/solicitudes?responsable=yo", headers=cont).json()
    assert [x["id"] for x in mias] == [s["id"]]


def test_notas_internas_no_las_ve_el_residente(c):
    p, a = h(c, "propietario@conjunto.co"), h(c, "admin@conjunto.co")
    s = radicar(c, p)
    r = c.post(f"/api/solicitudes/{s['id']}/mensajes", headers=a,
               data={"texto": "Cotizar con dos proveedores antes de aprobar.", "interna": "true"})
    assert r.status_code == 200 and r.json()["mensajes"][-1]["interna"]
    assert r.json()["estado"] == "radicada"           # una nota interna no mueve el estado

    vista = c.get(f"/api/solicitudes/{s['id']}", headers=p).json()
    assert all("Cotizar" not in m["texto"] for m in vista["mensajes"])
    assert not any(s["radicado"] in n["titulo"] for n in c.get("/api/auth/notificaciones", headers=p).json()
                   if "Respuesta" in n["titulo"])

    assert c.post(f"/api/solicitudes/{s['id']}/mensajes", headers=p,
                  data={"texto": "Intento de nota interna", "interna": "true"}).status_code == 403
    assert c.post(f"/api/solicitudes/{s['id']}/mensajes", headers=a,
                  data={"texto": "Nota con estado", "interna": "true", "estado": "cerrada"}).status_code == 400
    assert c.post(f"/api/solicitudes/{s['id']}/mensajes", headers=a, data={"texto": "Nota con foto", "interna": "true"},
                  files=[("archivos", ("cotizacion.pdf", b"%PDF-1.4", "application/pdf"))]).status_code == 400


def test_cierre_reapertura_y_calificacion(c):
    p, a = h(c, "propietario@conjunto.co"), h(c, "admin@conjunto.co")
    s = radicar(c, p)
    assert c.post(f"/api/solicitudes/{s['id']}/calificar", headers=p, json={"calificacion": 5}).status_code == 400
    assert c.post(f"/api/solicitudes/{s['id']}/reabrir", headers=p,
                  data={"motivo": "Todavía no la atienden"}).status_code == 400

    d = c.post(f"/api/solicitudes/{s['id']}/mensajes", headers=a,
               data={"texto": "Se cambió el empaque de la tubería.", "estado": "respondida"}).json()
    assert d["cerrada_fuera_plazo"] is False and d["puede_reabrir"]

    assert c.post(f"/api/solicitudes/{s['id']}/reabrir", headers=p, data={"motivo": "corto"}).status_code == 400
    d = c.post(f"/api/solicitudes/{s['id']}/reabrir", headers=p,
               data={"motivo": "Sigue goteando después del arreglo."}).json()
    assert d["estado"] == "en_tramite" and d["reaperturas"] == 1 and d["fecha_cierre"] is None
    assert d["mensajes"][-1]["texto"].startswith("Reabierta:")

    c.post(f"/api/solicitudes/{s['id']}/mensajes", headers=a,
           data={"texto": "Se cambió el tramo completo.", "estado": "cerrada"})
    assert c.post(f"/api/solicitudes/{s['id']}/calificar", headers=p,
                  json={"calificacion": 2, "motivos": ["noexiste"]}).status_code == 400
    d = c.post(f"/api/solicitudes/{s['id']}/calificar", headers=p,
               json={"calificacion": 2, "motivos": ["lenta", "bien_resuelta"], "comentario": "Tardaron mucho"}).json()
    assert d["calificacion"] == 2 and d["calificacion_motivos"] == ["lenta", "bien_resuelta"]
    assert any(n["titulo"] == f"Calificación baja en {s['radicado']}"
               for n in c.get("/api/auth/notificaciones", headers=a).json())
    # la administración no califica en nombre del residente
    assert c.post(f"/api/solicitudes/{s['id']}/calificar", headers=a, json={"calificacion": 5}).status_code == 403


def test_tablero_y_exportacion(c):
    a, consejo, p = h(c, "admin@conjunto.co"), h(c, "consejo@conjunto.co"), h(c, "propietario@conjunto.co")
    sol = c.get("/api/admin/dashboard", headers=a).json()["solicitudes"]
    assert sol["satisfaccion_promedio"] is not None and sol["calificadas"] >= 1
    assert sol["reabiertas"] >= 1 and sol["dias_promedio_atencion"] is not None
    assert any(e["asunto"] for e in sol["emergencias_abiertas"])
    assert "agua_humedad" in sol["por_categoria_abiertas"]

    r = c.get("/api/solicitudes/exportar.xlsx?estado=abiertas", headers=consejo)
    assert r.status_code == 200
    df = pd.read_excel(BytesIO(r.content))
    assert {"Radicado", "Responsable", "Calificación (1-5)"} <= set(df.columns) and len(df) >= 1
    assert c.get("/api/solicitudes/exportar.xlsx", headers=p).status_code == 403


def test_solicitudes_anteriores_sin_columnas_nuevas(c):
    """Filas creadas antes de esta versión tienen las columnas nuevas en NULL y deben seguir funcionando."""
    p, a = h(c, "propietario@conjunto.co"), h(c, "admin@conjunto.co")
    s = radicar(c, p)
    with engine.begin() as con:
        con.execute(text("UPDATE solicitudes SET prioridad=NULL, es_emergencia=NULL, es_garantia=NULL, canal=NULL, "
                         "reaperturas=NULL WHERE id=:i"), {"i": s["id"]})
    d = c.get(f"/api/solicitudes/{s['id']}", headers=p).json()
    assert d["prioridad"] == "normal" and d["reaperturas"] == 0 and d["canal"] == "portal"
    assert any(x["id"] == s["id"] for x in c.get("/api/solicitudes?prioridad=normal", headers=a).json())
    c.post(f"/api/solicitudes/{s['id']}/mensajes", headers=a, data={"texto": "Atendida.", "estado": "respondida"})
    d = c.post(f"/api/solicitudes/{s['id']}/reabrir", headers=p, data={"motivo": "No quedó bien arreglado."}).json()
    assert d["reaperturas"] == 1
    assert c.get("/api/admin/dashboard", headers=a).status_code == 200
