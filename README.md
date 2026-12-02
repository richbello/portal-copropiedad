# Portal de Propietarios — Propiedad Horizontal

Aplicación web para que los propietarios de un conjunto residencial ingresen con usuario y contraseña, consulten su estado de cuenta, descarguen su paz y salvo, radiquen solicitudes a la administración y vean en qué se gasta el presupuesto. Incluye el panel de la administración para facturar, registrar pagos, gestionar la cartera y responder solicitudes.

**Stack:** FastAPI + SQLAlchemy (Python) · React + Vite · SQLite para desarrollo, PostgreSQL para producción · PDFs con ReportLab · JWT + bcrypt.

---

## Arrancar desde PowerShell (Windows)

```powershell
Set-ExecutionPolicy -Scope Process Bypass   # una vez por ventana
.\portal.ps1 instalar
.\portal.ps1 demo
.\portal.ps1 iniciar        # http://localhost:8000
.\portal.ps1 ayuda          # todos los comandos
```
En Linux, Mac o Codespaces use `./portal.sh` con los mismos comandos.


## Publicar en internet (Render)

El repositorio incluye `render.yaml`, que crea el portal en el **plan gratis** de Render. La base PostgreSQL va en **Neon** (gratis, no vence) y los archivos subidos se guardan también en la base (`ARCHIVOS_EN_BD=1`), así que no se necesita disco pago. El plan gratis se duerme tras 15 minutos sin visitas y tarda cerca de un minuto en despertar: abra el portal un momento antes de una presentación.

1. En [Neon](https://neon.tech) cree un proyecto gratis (región AWS US West, Oregon) y copie la *connection string* (`postgresql://...neon.tech/neondb?sslmode=require`).
2. En [Render](https://dashboard.render.com): **New → Blueprint**, elija `richbello/portal-copropiedad`, pegue la cadena de Neon en `DATABASE_URL` y pulse **Apply**.
3. Cuando termine, el portal queda en `https://portal-avellana.onrender.com`. Cree el administrador y cargue el conjunto contra la base de Neon:

```powershell
.\portal.ps1 nube conectar "postgresql://...neon.tech/neondb?sslmode=require"
.\portal.ps1 nube admin admin@avellana.co "Nombre del Administrador"
.\portal.ps1 nube conjunto cargar-unidades --confirmar
```

4. Para publicar cambios: `.\portal.ps1 publicar "qué cambió"`. Corre las pruebas, sube el código a GitHub y Render redespliega solo.

### Portal de demostración (datos ficticios)

Para mostrar el portal a otros conjuntos sin exponer los datos reales, `render-demo.yaml` crea un segundo servicio, separado: **New → Blueprint**, repo `richbello/portal-copropiedad`, **Blueprint Path** `render-demo.yaml`, **Apply**. Queda con los usuarios de prueba (clave `Demo2026*`), la pasarela de pagos simulada y SQLite dentro del contenedor: cada reinicio vuelve a los datos de ejemplo. Usa el plan gratuito de Render. La entrada con usuario y clave de prueba solo se habilita con `MODO_DEMO=1` y `DEMO_CON_CLAVE=1`; el portal real nunca la tiene.

La carpeta `docs/` es la página de presentación que publica GitHub Pages en https://richbello.github.io/portal-copropiedad/.

## Arrancar manualmente

Requisitos: Python 3.11+ y Node 18+.

```bash
# 1. Backend
cd backend
python -m venv .venv
.venv\Scripts\activate          # Windows  (en Linux/Mac: source .venv/bin/activate)
pip install -r requirements.txt
python seed.py                  # crea la base de datos con datos de demostración
uvicorn app.main:app --reload --port 8000

# 2. Frontend (en otra terminal)
cd frontend
npm install
npm run dev                     # abre http://localhost:5173
```

### Usuarios de demostración (clave `Demo2026*`)

| Correo | Rol | Qué ve |
|---|---|---|
| propietario@conjunto.co | Propietario (Torre 1 - 101) | Su saldo, solicitudes, documentos, presupuesto |
| residente@conjunto.co | Residente/arrendatario de la misma unidad | Lo mismo que el propietario |
| admin@conjunto.co | Administración | Todo, incluida la creación de usuarios y parámetros |
| contador@conjunto.co | Contador | Facturación, pagos, importación y cartera |
| consejo@conjunto.co | Consejo de administración | Tablero y cartera en solo lectura |
| revisor@conjunto.co | Revisor fiscal | Solo lectura + registro de auditoría |
| porteria@conjunto.co | Portería | Visitas, domicilios y paquetes; comunicados generales |

La documentación interactiva de la API queda en http://localhost:8000/docs

---

## Qué hace

**Para el propietario**
- Saldo actual con la antigüedad de la deuda (por vencer, 1–30, 31–60, 61–90, más de 90 días).
- Estado de cuenta con todos los cargos y pagos, y saldo acumulado. Descarga en PDF con código de verificación.
- Paz y salvo en PDF, que solo se habilita cuando el saldo es cero.
- Solicitudes con número de radicado, fecha límite en **días hábiles colombianos** (calcula los festivos de la Ley Emiliani para cualquier año), semáforo de vencimiento, conversación con la administración, adjuntos y constancia de radicación en PDF.
- Tipos: daño locativo, reserva de zona común (con validación de cruces de fecha), certificado, queja, derecho de petición (15 días hábiles, Ley 1755/2015), solicitud de documentos, consulta.
- Gestión de solicitudes: responsable de la administración y ejecutor (todero o contratista), prioridad, emergencias con aviso inmediato, garantía de la constructora, categoría y lugar del daño, canal de llegada (portería, WhatsApp, llamada…), notas internas que el residente no ve, reapertura por el residente dentro de los 30 días siguientes y calificación de 1 a 5 estrellas al cierre. Exportación a Excel con filtros.
- Repositorio de documentos: actas, presupuesto, estados financieros, reglamento, circulares.
- **Transparencia presupuestal:** presupuesto aprobado por rubro frente a lo pagado, con el gasto que debería llevarse a la fecha y alertas de sobreejecución.
- Notificaciones en el portal (y por correo si se configura SMTP).

**Vida en comunidad**
- **Calendario** mensual de asambleas, reuniones de consejo, mantenimientos, cortes de servicio y actividades. La administración programa los eventos y puede avisar a todos; los residentes ven los próximos eventos desde el inicio.
- **Censo** de cada unidad: personas (de los menores solo se guarda el nombre), mascotas con vacuna antirrábica y póliza para razas potencialmente peligrosas (Ley 1801 de 2016), y vehículos. Cada unidad confirma su censo al menos cada 6 meses. Solo lo ven la propia unidad y la administración; el consejo y el revisor fiscal ven únicamente totales.
- **Parqueaderos** de carros, motos y bicicletas: inventario, asignación manual, lista de espera automática (unidades con vehículo registrado y sin cupo) y **sorteo verificable**, cuya semilla queda en la auditoría.
- **SOAT y revisión técnico-mecánica** por cada carro y moto, con avisos automáticos a la unidad 30 días antes, 7 días antes y el día del vencimiento (también para la vacuna antirrábica de las mascotas). Cada aviso se envía una sola vez. La administración ve todos los vencimientos y puede forzar la revisión.
- **Negocios y clasificados**: emprendimientos, servicios, ventas, compras y arriendos entre vecinos, con hasta 3 fotos, precio, contacto por WhatsApp o llamada y vigencia automática (90 días negocios y servicios, 45 arriendos, 30 ventas y compras). Los vecinos pueden reportar anuncios y la administración retirarlos indicando el motivo. Se muestra el nombre con la inicial del apellido y la torre, nunca el apartamento.
- **Manual de convivencia** visible en el portal, con la versión vigente y las anteriores. Se publica desde Documentos con la categoría "Manual de convivencia".

**Para la administración**
- Tablero: cartera vencida por edades, recaudo del mes, solicitudes abiertas y vencidas, porcentaje de respuestas a tiempo, tiempo promedio de atención, satisfacción de los residentes, reaperturas, solicitudes sin responsable, emergencias abiertas y mayores deudores.
- Cartera por unidad con filtros y exportación a Excel (CSV).
- Facturación mensual automática: cuota = presupuesto mensual × coeficiente de copropiedad (art. 29 Ley 675). No duplica si se ejecuta dos veces.
- Liquidación de intereses de mora sobre el capital vencido, con **bloqueo si la tasa supera el tope legal** configurado (art. 30 Ley 675: 1,5 veces el interés bancario corriente).
- Registro de pagos (con control de referencias duplicadas), cargos individuales y multas.
- Importación de cargos o pagos desde Excel/CSV con **vista previa y validación fila por fila** antes de guardar. Acepta valores con formato colombiano (`$285.000`).
- Gestión de usuarios: creación con clave temporal, asignación de varias unidades, propietario o residente, restablecer clave, desactivar.
- Parámetros (presupuesto mensual, día de vencimiento, tasa de mora, tope legal, cuenta de recaudo).
- Registro de auditoría de todas las acciones: quién, qué, cuándo y desde qué IP.

**Portería, comunicados, asambleas y pagos en línea**
- **Portería:** el residente autoriza visitas y domicilios con anticipación; portería registra ingreso y salida (o el ingreso de quien llega sin aviso) y recibe paquetes. La unidad recibe aviso en el portal, por correo y por WhatsApp si está configurado.
- **Comunicados:** circulares, emergencias, convocatorias y avisos de mantenimiento para todo el conjunto, una torre o una unidad, con **confirmación de lectura** (porcentaje leído y lista de quién no lo ha leído). Botón para compartir por WhatsApp.
- **Asambleas:** convocatoria publicada como comunicado, asistencia desde el portal o presencial, **poderes**, **quórum en vivo por coeficiente** (art. 45 Ley 675; segunda convocatoria sesiona con cualquier número), votaciones con mayoría simple (más del 50 % de los coeficientes presentes) o calificada (70 % del conjunto, art. 46), un voto por unidad con su coeficiente, voto reservado y constancia en PDF de quórum y resultados.
- **Pagos en línea con Wompi** (PSE, Nequi, tarjeta, Botón Bancolombia): el pago se aplica solo cuando llega el evento firmado de Wompi y el valor coincide; los reintentos no lo duplican. Ver *Activar pagos en línea* más abajo.

## Activar pagos en línea (Wompi)

1. Cree la cuenta de comercio de la copropiedad en Wompi (a nombre del NIT del conjunto).
2. En Wompi > Desarrolladores copie la llave pública, el secreto de integridad y el secreto de eventos.
3. En Render > Environment llene `WOMPI_PUBLIC_KEY`, `WOMPI_INTEGRITY_SECRET`, `WOMPI_EVENTS_SECRET` y `PORTAL_URL` (la dirección pública del portal).
4. En Wompi configure la URL de eventos: `https://SU-PORTAL/api/pagos-en-linea/webhook`.
5. Pruebe primero con las llaves de prueba (`pub_test_…`) y luego cambie a las de producción.

Sin llaves, en una instalación local (SQLite) el portal usa una **pasarela simulada** para mostrar el flujo completo sin mover dinero; en producción (PostgreSQL) el pago en línea queda apagado. `PAGOS_SIMULADOS=0` apaga la simulación en cualquier caso.

## Activar WhatsApp (opcional)

Usa la Cloud API de WhatsApp Business de Meta. Cree una plantilla de mensaje en español (por ejemplo `aviso_portal`) con dos variables en el cuerpo, `{{1}}` para el título y `{{2}}` para el texto, y llene `WHATSAPP_TOKEN`, `WHATSAPP_PHONE_ID` y, si cambió el nombre, `WHATSAPP_PLANTILLA`. Se envía por WhatsApp: llegada de visitas y paquetes, emergencias, convocatorias y pagos aprobados, a quien tenga celular registrado. Sin estas variables todo sigue funcionando por el portal y el correo.

## Actualizaciones sin perder datos

Al arrancar, el portal crea las tablas nuevas y agrega las columnas nuevas que traiga cada versión, sin borrar nada. Basta con `git pull`, `.\portal.ps1 instalar` y `.\portal.ps1 iniciar`. Haga un `.\portal.ps1 respaldo` antes de actualizar una base con datos reales.

## Seguridad y cumplimiento

- Contraseñas con bcrypt; política mínima de 8 caracteres con letras y números.
- Bloqueo de 15 minutos tras 5 intentos fallidos.
- Primer ingreso obligatorio: cambio de la clave temporal y **autorización de tratamiento de datos (Ley 1581 de 2012)**, que queda registrada con fecha en la auditoría.
- Un propietario nunca puede ver unidades, cuentas ni solicitudes de otro (verificado en la API, no solo en la pantalla).
- Archivos subidos: lista blanca de extensiones, límite de 10 MB, nombre aleatorio en disco.
- Cabeceras de seguridad HTTP y control de CORS.
- Los pagos y aplicaciones siguen el orden del art. 1653 del Código Civil: primero intereses y luego capital, del más antiguo al más reciente.

## Pruebas

```bash
cd backend
pytest -q
```
53 pruebas de extremo a extremo: festivos colombianos, bloqueo de cuenta, aislamiento entre propietarios, cuadre del estado de cuenta, paz y salvo, flujo completo de solicitud, reservas cruzadas, archivos peligrosos, facturación sin duplicados, tope de intereses, importación con errores, primer ingreso, permisos del consejo, auditoría la carga de las 216 unidades de Avellana con sus propietarios, el calendario, la privacidad del censo, el sorteo de parqueaderos, los avisos de SOAT y tecnomecánica, los clasificados, la gestión de solicitudes, la portería, los comunicados por torre con confirmación de lectura, el quórum y las mayorías por coeficiente en asambleas, y los pagos en línea (firma de Wompi, valores alterados y reintentos sin duplicar).

## Paso a producción

1. **Variables de entorno** (copie `backend/.env.example`):
   - `SECRET_KEY`: una clave larga y aleatoria (`python -c "import secrets; print(secrets.token_urlsafe(48))"`).
   - `DATABASE_URL`: `postgresql+psycopg://usuario:clave@host:5432/copropiedad`
   - `NOMBRE_CONJUNTO`, `NIT_CONJUNTO`: aparecen en los PDFs.
   - `SMTP_*`: para enviar correos (Gmail Workspace, SendGrid, Resend, etc.).
   - `CORS_ORIGINS`: el dominio del portal.
2. **Compilar el frontend:** `cd frontend && npm run build`. El backend sirve automáticamente la carpeta `frontend/dist`, así que basta un solo servidor.
3. **Con Docker:** `docker compose up -d --build` levanta PostgreSQL y la aplicación en el puerto 8000.
4. **HTTPS obligatorio** (Render, Railway y la mayoría de VPS con Caddy o Nginx lo dan gratis con Let's Encrypt).
5. **Copias de seguridad diarias** de la base de datos y de la carpeta `uploads`.
6. No ejecute `seed.py` en producción: borra la base de datos. Cree el primer administrador con `python crear_admin.py`.

## Cargar el Conjunto Avellana Ciudad Verde (o cualquier conjunto real)

Todo desde la terminal. Los archivos quedan en `backend\datos\`, carpeta que **no se sube a GitHub** porque contiene datos personales. En Linux use `./portal.sh` en lugar de `.\portal.ps1`.

```powershell
# 0. Base vacía (sin datos demo) y administrador real
Remove-Item backend\copropiedad.db -ErrorAction SilentlyContinue
.\portal.ps1 admin correo@dominio.co "Nombre del administrador"

# 1. Unidades: 9 torres x 6 pisos x 4 aptos = 216 (101 a 604 en cada torre)
.\portal.ps1 conjunto generar --torres 9 --pisos 6 --por-piso 4
#    Abra backend\datos\unidades.csv en Excel y ponga los coeficientes y áreas del reglamento.
.\portal.ps1 conjunto cargar-unidades              # revisa: deben sumar 100 %
.\portal.ps1 conjunto cargar-unidades --confirmar  # guarda

# 2. Propietarios
.\portal.ps1 conjunto plantilla-propietarios
#    Llene nombre y correo en backend\datos\propietarios.csv (Excel).
.\portal.ps1 conjunto cargar-propietarios              # revisa
.\portal.ps1 conjunto cargar-propietarios --confirmar  # crea usuarios y claves temporales

# 3. Parqueaderos (ajuste las cantidades reales)
.\portal.ps1 conjunto parqueaderos --tipo carro --cantidad 150 --prefijo C --ubicacion Sótano
.\portal.ps1 conjunto parqueaderos --tipo carro --cantidad 20 --prefijo V --visitantes
.\portal.ps1 conjunto parqueaderos --tipo moto --cantidad 60 --prefijo M
.\portal.ps1 conjunto parqueaderos --tipo bicicleta --cantidad 100 --prefijo B

.\portal.ps1 conjunto resumen
```

- Un mismo correo en varias filas es una persona con varias unidades.
- Para un arrendatario, repita la fila de la unidad con `relacion` = `residente`.
- Las claves temporales quedan en `backend\datos\claves_temporales_<fecha>.csv`. Entréguelas en privado y borre el archivo.
- Volver a cargar el mismo archivo no duplica usuarios: solo agrega lo nuevo.

## Cargar un conjunto real desde la interfaz

1. Cree el administrador con `crear_admin.py`.
2. En la API (`/docs`) o con un script, cree las unidades con su torre, número y coeficiente (deben sumar 100%).
3. Cree los propietarios desde **Propietarios y usuarios**; el sistema genera la clave temporal para entregar.
4. Configure los parámetros y el presupuesto aprobado (rubros) de la vigencia.
5. Importe el saldo inicial de cada unidad como un cargo tipo `otro` ("Saldo inicial a corte X") con la plantilla de Excel.
6. Desde ahí: facturar cada mes, importar el extracto de pagos y liquidar intereses.

## Siguientes pasos sugeridos

- Pagos en línea con Wompi o ePayco (PSE), conciliando automáticamente con la referencia.
- Envío de notificaciones por WhatsApp.
- Votaciones y asambleas virtuales con quórum por coeficiente.
- App instalable en el celular (PWA).
- Recuperación de contraseña por correo con enlace de un solo uso.

## Estructura

```
backend/
  app/
    main.py            arranque, rutas y servicio del frontend compilado
    models.py          tablas: usuarios, unidades, cargos, pagos, solicitudes, documentos, presupuesto, auditoría
    security.py        contraseñas, JWT, permisos por rol y por unidad
    cartera.py         estado de cuenta, edades de mora, liquidación de intereses
    fechas.py          días hábiles y festivos de Colombia
    pdfs.py            estado de cuenta, paz y salvo, constancia de radicado
    routers/           auth, cuentas, solicitudes, documentos y presupuesto, admin
  seed.py              datos de demostración
  crear_admin.py       primer administrador en producción
  tests/               pruebas automáticas
frontend/
  src/App.jsx          sesión, menú y rutas por rol
  src/pages/           una pantalla por archivo
```

## Licencias de prueba para administradores

Con `PERMITIR_LICENCIAS=1` (ya está en `render.yaml`) el portal acepta, además del ingreso normal,
**licencias de prueba de solo consulta**: quien la usa puede abrir todas las pantallas como
administración o como propietario, pero cualquier intento de guardar, crear o borrar se rechaza.
Las cuentas reales (administración, propietarios) no se ven afectadas.

1. Abra `https://portal-avellana.onrender.com/licencias`.
2. Escriba la **clave maestra** (Render → portal-avellana → Environment → `CLAVE_MAESTRA`),
   para quién es, el celular (opcional) y la **fecha de vencimiento** (vale hasta las 11:59 p. m.
   hora Colombia de ese día).
3. Copie el mensaje o envíelo por WhatsApp: trae el enlace del portal con el código y el de Verde360.

La licencia es un código firmado (`app/licencias.py`): nadie puede cambiar la fecha sin invalidarla
y la sesión nunca dura más allá del vencimiento. **Cuando el portal tenga datos reales de
propietarios, ponga `PERMITIR_LICENCIAS=0`** (Ley 1581 de 2012). Para una demostración aparte con
datos ficticios que se puedan editar, despliegue otra copia con `MODO_DEMO=1`.
