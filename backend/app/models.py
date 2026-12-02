"""Modelo de datos de la copropiedad."""
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (Boolean, Date, DateTime, ForeignKey, Integer, LargeBinary, Numeric,
                        String, Text, UniqueConstraint)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base

ROLES = ("propietario", "residente", "administrador", "contador", "consejo", "revisor_fiscal", "porteria")
ROLES_GESTION = ("administrador", "contador")
ROLES_LECTURA_GLOBAL = ("administrador", "contador", "consejo", "revisor_fiscal")

TIPOS_CARGO = ("administracion", "extraordinaria", "multa", "interes_mora", "parqueadero", "otro")
TIPOS_SOLICITUD = ("dano_locativo", "reserva_zona_comun", "certificado", "queja",
                   "derecho_peticion", "solicitud_documentos", "consulta", "otro")
ESTADOS_SOLICITUD = ("radicada", "en_tramite", "respondida", "cerrada")
ESTADOS_ATENDIDA = ("respondida", "cerrada")
PRIORIDADES = ("baja", "normal", "alta")
CANALES_SOLICITUD = ("portal", "porteria", "whatsapp", "correo", "llamada", "presencial")
LUGARES_SOLICITUD = ("apartamento", "torre_comun", "zona_comun", "parqueadero", "fachada_cubierta", "otro")
CATEGORIAS_SOLICITUD = ("agua_humedad", "electrico", "ascensor", "puertas_citofonia", "seguridad",
                        "aseo", "ruido", "mascotas", "convivencia", "administrativo", "otro")
MOTIVOS_CALIFICACION = ("rapida", "lenta", "bien_resuelta", "mal_resuelta", "buena_atencion", "mala_atencion")


def ahora() -> datetime:
    return datetime.now()


class Usuario(Base):
    __tablename__ = "usuarios"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(160), unique=True, index=True)
    nombre: Mapped[str] = mapped_column(String(160))
    documento: Mapped[str | None] = mapped_column(String(30))
    telefono: Mapped[str | None] = mapped_column(String(30))
    password_hash: Mapped[str] = mapped_column(String(200))
    rol: Mapped[str] = mapped_column(String(30), default="propietario")
    activo: Mapped[bool] = mapped_column(Boolean, default=True)
    debe_cambiar_password: Mapped[bool] = mapped_column(Boolean, default=True)
    acepto_tratamiento_datos: Mapped[datetime | None] = mapped_column(DateTime)
    intentos_fallidos: Mapped[int] = mapped_column(Integer, default=0)
    bloqueado_hasta: Mapped[datetime | None] = mapped_column(DateTime)
    creado: Mapped[datetime] = mapped_column(DateTime, default=ahora)

    unidades: Mapped[list["UsuarioUnidad"]] = relationship(back_populates="usuario", cascade="all, delete-orphan")


class Unidad(Base):
    __tablename__ = "unidades"
    __table_args__ = (UniqueConstraint("torre", "numero"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    torre: Mapped[str] = mapped_column(String(20))
    numero: Mapped[str] = mapped_column(String(20))
    tipo: Mapped[str] = mapped_column(String(30), default="apartamento")
    coeficiente: Mapped[Decimal] = mapped_column(Numeric(8, 5), default=0)
    area_m2: Mapped[Decimal | None] = mapped_column(Numeric(8, 2))

    usuarios: Mapped[list["UsuarioUnidad"]] = relationship(back_populates="unidad", cascade="all, delete-orphan")
    cargos: Mapped[list["Cargo"]] = relationship(back_populates="unidad")
    pagos: Mapped[list["Pago"]] = relationship(back_populates="unidad")

    @property
    def etiqueta(self) -> str:
        return f"Torre {self.torre} - {self.numero}"


class UsuarioUnidad(Base):
    """Un propietario puede tener varias unidades y una unidad varios residentes."""
    __tablename__ = "usuario_unidad"
    __table_args__ = (UniqueConstraint("usuario_id", "unidad_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id"))
    unidad_id: Mapped[int] = mapped_column(ForeignKey("unidades.id"))
    relacion: Mapped[str] = mapped_column(String(20), default="propietario")  # propietario | residente

    usuario: Mapped[Usuario] = relationship(back_populates="unidades")
    unidad: Mapped[Unidad] = relationship(back_populates="usuarios")


class Cargo(Base):
    __tablename__ = "cargos"
    id: Mapped[int] = mapped_column(primary_key=True)
    unidad_id: Mapped[int] = mapped_column(ForeignKey("unidades.id"), index=True)
    periodo: Mapped[str] = mapped_column(String(7))  # AAAA-MM
    tipo: Mapped[str] = mapped_column(String(30))
    concepto: Mapped[str] = mapped_column(String(200))
    valor: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    fecha_vencimiento: Mapped[date] = mapped_column(Date)
    creado: Mapped[datetime] = mapped_column(DateTime, default=ahora)
    creado_por: Mapped[int | None] = mapped_column(ForeignKey("usuarios.id"))

    unidad: Mapped[Unidad] = relationship(back_populates="cargos")


class Pago(Base):
    __tablename__ = "pagos"
    id: Mapped[int] = mapped_column(primary_key=True)
    unidad_id: Mapped[int] = mapped_column(ForeignKey("unidades.id"), index=True)
    fecha: Mapped[date] = mapped_column(Date)
    valor: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    medio: Mapped[str] = mapped_column(String(40), default="consignacion")
    referencia: Mapped[str | None] = mapped_column(String(80))
    observacion: Mapped[str | None] = mapped_column(String(300))
    creado: Mapped[datetime] = mapped_column(DateTime, default=ahora)
    creado_por: Mapped[int | None] = mapped_column(ForeignKey("usuarios.id"))

    unidad: Mapped[Unidad] = relationship(back_populates="pagos")


class Solicitud(Base):
    __tablename__ = "solicitudes"
    id: Mapped[int] = mapped_column(primary_key=True)
    radicado: Mapped[str] = mapped_column(String(30), unique=True, index=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id"))
    unidad_id: Mapped[int | None] = mapped_column(ForeignKey("unidades.id"))
    tipo: Mapped[str] = mapped_column(String(30))
    asunto: Mapped[str] = mapped_column(String(200))
    descripcion: Mapped[str] = mapped_column(Text)
    estado: Mapped[str] = mapped_column(String(20), default="radicada")
    fecha_radicado: Mapped[datetime] = mapped_column(DateTime, default=ahora)
    fecha_limite: Mapped[date] = mapped_column(Date)
    fecha_cierre: Mapped[datetime | None] = mapped_column(DateTime)
    # Para reservas de zonas comunes
    zona_comun: Mapped[str | None] = mapped_column(String(80))
    fecha_reserva: Mapped[date | None] = mapped_column(Date)
    # Gestión (ideas tomadas del modelo Ticket de open-condo-software/condo, licencia MIT).
    # Todas son opcionales: una base existente se actualiza sola y las filas viejas quedan en NULL.
    prioridad: Mapped[str | None] = mapped_column(String(10), default="normal")
    es_emergencia: Mapped[bool | None] = mapped_column(Boolean, default=False)
    es_garantia: Mapped[bool | None] = mapped_column(Boolean, default=False)   # postventa de la constructora
    canal: Mapped[str | None] = mapped_column(String(20), default="portal")
    lugar: Mapped[str | None] = mapped_column(String(30))
    categoria: Mapped[str | None] = mapped_column(String(30))
    responsable_id: Mapped[int | None] = mapped_column(ForeignKey("usuarios.id"))
    ejecutor: Mapped[str | None] = mapped_column(String(120))                  # todero, contratista o proveedor
    reaperturas: Mapped[int | None] = mapped_column(Integer, default=0)
    cerrada_fuera_plazo: Mapped[bool | None] = mapped_column(Boolean)
    calificacion: Mapped[int | None] = mapped_column(Integer)                   # 1 a 5 estrellas
    calificacion_motivos: Mapped[str | None] = mapped_column(String(200))       # separados por coma
    calificacion_comentario: Mapped[str | None] = mapped_column(Text)
    calificacion_fecha: Mapped[datetime | None] = mapped_column(DateTime)

    usuario: Mapped[Usuario] = relationship(foreign_keys=[usuario_id])
    responsable: Mapped[Usuario | None] = relationship(foreign_keys=[responsable_id])
    unidad: Mapped[Unidad | None] = relationship()
    mensajes: Mapped[list["MensajeSolicitud"]] = relationship(
        back_populates="solicitud", order_by="MensajeSolicitud.fecha", cascade="all, delete-orphan")
    adjuntos: Mapped[list["Adjunto"]] = relationship(back_populates="solicitud", cascade="all, delete-orphan")


class MensajeSolicitud(Base):
    __tablename__ = "mensajes_solicitud"
    id: Mapped[int] = mapped_column(primary_key=True)
    solicitud_id: Mapped[int] = mapped_column(ForeignKey("solicitudes.id"), index=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id"))
    texto: Mapped[str] = mapped_column(Text)
    estado_nuevo: Mapped[str | None] = mapped_column(String(20))
    fecha: Mapped[datetime] = mapped_column(DateTime, default=ahora)
    interna: Mapped[bool | None] = mapped_column(Boolean, default=False)  # nota que solo ve la administración

    solicitud: Mapped[Solicitud] = relationship(back_populates="mensajes")
    usuario: Mapped[Usuario] = relationship()


class Adjunto(Base):
    __tablename__ = "adjuntos"
    id: Mapped[int] = mapped_column(primary_key=True)
    solicitud_id: Mapped[int] = mapped_column(ForeignKey("solicitudes.id"), index=True)
    nombre_original: Mapped[str] = mapped_column(String(200))
    ruta: Mapped[str] = mapped_column(String(300))
    subido_por: Mapped[int] = mapped_column(ForeignKey("usuarios.id"))
    fecha: Mapped[datetime] = mapped_column(DateTime, default=ahora)

    solicitud: Mapped[Solicitud] = relationship(back_populates="adjuntos")


class Documento(Base):
    """Actas, presupuesto, estados financieros, reglamento, circulares."""
    __tablename__ = "documentos"
    id: Mapped[int] = mapped_column(primary_key=True)
    titulo: Mapped[str] = mapped_column(String(200))
    categoria: Mapped[str] = mapped_column(String(40))
    descripcion: Mapped[str | None] = mapped_column(Text)
    nombre_original: Mapped[str] = mapped_column(String(200))
    ruta: Mapped[str] = mapped_column(String(300))
    publicado: Mapped[datetime] = mapped_column(DateTime, default=ahora)
    publicado_por: Mapped[int] = mapped_column(ForeignKey("usuarios.id"))


class Notificacion(Base):
    __tablename__ = "notificaciones"
    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id"), index=True)
    titulo: Mapped[str] = mapped_column(String(200))
    texto: Mapped[str] = mapped_column(Text)
    enlace: Mapped[str | None] = mapped_column(String(200))
    leida: Mapped[bool] = mapped_column(Boolean, default=False)
    fecha: Mapped[datetime] = mapped_column(DateTime, default=ahora)


class Parametro(Base):
    """Parámetros financieros: tasa de mora mensual vigente, cuota base, etc."""
    __tablename__ = "parametros"
    clave: Mapped[str] = mapped_column(String(60), primary_key=True)
    valor: Mapped[str] = mapped_column(String(200))
    descripcion: Mapped[str | None] = mapped_column(String(300))


class Auditoria(Base):
    __tablename__ = "auditoria"
    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[int | None] = mapped_column(ForeignKey("usuarios.id"))
    accion: Mapped[str] = mapped_column(String(60))
    detalle: Mapped[str | None] = mapped_column(Text)
    ip: Mapped[str | None] = mapped_column(String(60))
    fecha: Mapped[datetime] = mapped_column(DateTime, default=ahora)


class RubroPresupuesto(Base):
    """Presupuesto anual aprobado por la asamblea, por rubro."""
    __tablename__ = "rubros_presupuesto"
    __table_args__ = (UniqueConstraint("vigencia", "codigo"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    vigencia: Mapped[int] = mapped_column(Integer, index=True)
    codigo: Mapped[str] = mapped_column(String(20))
    nombre: Mapped[str] = mapped_column(String(160))
    valor_aprobado: Mapped[Decimal] = mapped_column(Numeric(16, 2))

    gastos: Mapped[list["Gasto"]] = relationship(back_populates="rubro")


class Gasto(Base):
    """Ejecución: cada pago que hace la administración, imputado a un rubro."""
    __tablename__ = "gastos"
    id: Mapped[int] = mapped_column(primary_key=True)
    rubro_id: Mapped[int] = mapped_column(ForeignKey("rubros_presupuesto.id"), index=True)
    fecha: Mapped[date] = mapped_column(Date)
    proveedor: Mapped[str] = mapped_column(String(160))
    concepto: Mapped[str] = mapped_column(String(300))
    valor: Mapped[Decimal] = mapped_column(Numeric(16, 2))
    soporte: Mapped[str | None] = mapped_column(String(120))  # No. factura / comprobante
    creado_por: Mapped[int | None] = mapped_column(ForeignKey("usuarios.id"))

    rubro: Mapped[RubroPresupuesto] = relationship(back_populates="gastos")


# ---------------- Comunidad: calendario, censo, parqueaderos ----------------
# Todo en tablas nuevas, para que una base existente se actualice sola sin migraciones.

CATEGORIAS_EVENTO = ("asamblea", "reunion_consejo", "mantenimiento", "corte_servicio",
                     "cultural", "deportivo", "salud", "otro")
RELACIONES_PERSONA = ("propietario", "familiar", "arrendatario", "empleado_domestico", "otro")
ESPECIES = ("perro", "gato", "otro")
TIPOS_VEHICULO = ("carro", "moto", "bicicleta")


class Evento(Base):
    __tablename__ = "eventos"
    id: Mapped[int] = mapped_column(primary_key=True)
    titulo: Mapped[str] = mapped_column(String(160))
    descripcion: Mapped[str | None] = mapped_column(Text)
    categoria: Mapped[str] = mapped_column(String(30), default="otro")
    lugar: Mapped[str | None] = mapped_column(String(120))
    inicio: Mapped[datetime] = mapped_column(DateTime, index=True)
    fin: Mapped[datetime | None] = mapped_column(DateTime)
    todo_el_dia: Mapped[bool] = mapped_column(Boolean, default=False)
    creado_por: Mapped[int | None] = mapped_column(ForeignKey("usuarios.id"))
    creado: Mapped[datetime] = mapped_column(DateTime, default=ahora)


class Persona(Base):
    """Censo: quién vive en cada unidad."""
    __tablename__ = "censo_personas"
    id: Mapped[int] = mapped_column(primary_key=True)
    unidad_id: Mapped[int] = mapped_column(ForeignKey("unidades.id"), index=True)
    nombre: Mapped[str] = mapped_column(String(160))
    relacion: Mapped[str] = mapped_column(String(30), default="familiar")
    documento: Mapped[str | None] = mapped_column(String(30))
    telefono: Mapped[str | None] = mapped_column(String(30))
    menor_de_edad: Mapped[bool] = mapped_column(Boolean, default=False)
    contacto_emergencia: Mapped[bool] = mapped_column(Boolean, default=False)
    actualizado: Mapped[datetime] = mapped_column(DateTime, default=ahora, onupdate=ahora)


class Mascota(Base):
    __tablename__ = "censo_mascotas"
    id: Mapped[int] = mapped_column(primary_key=True)
    unidad_id: Mapped[int] = mapped_column(ForeignKey("unidades.id"), index=True)
    nombre: Mapped[str] = mapped_column(String(80))
    especie: Mapped[str] = mapped_column(String(20), default="perro")
    raza: Mapped[str | None] = mapped_column(String(80))
    color: Mapped[str | None] = mapped_column(String(60))
    vacuna_antirrabica_vence: Mapped[date | None] = mapped_column(Date)
    potencialmente_peligrosa: Mapped[bool] = mapped_column(Boolean, default=False)
    poliza: Mapped[str | None] = mapped_column(String(80))  # Ley 1801 de 2016: obligatoria para PPP
    actualizado: Mapped[datetime] = mapped_column(DateTime, default=ahora, onupdate=ahora)


class Vehiculo(Base):
    __tablename__ = "censo_vehiculos"
    id: Mapped[int] = mapped_column(primary_key=True)
    unidad_id: Mapped[int] = mapped_column(ForeignKey("unidades.id"), index=True)
    tipo: Mapped[str] = mapped_column(String(20))
    placa: Mapped[str | None] = mapped_column(String(12))
    marca: Mapped[str | None] = mapped_column(String(60))
    color: Mapped[str | None] = mapped_column(String(40))
    soat_vence: Mapped[date | None] = mapped_column(Date)
    tecnomecanica_vence: Mapped[date | None] = mapped_column(Date)  # vacío = aún no la requiere
    actualizado: Mapped[datetime] = mapped_column(DateTime, default=ahora, onupdate=ahora)


class CensoUnidad(Base):
    """Cuándo confirmó cada unidad que su censo está al día."""
    __tablename__ = "censo_confirmaciones"
    unidad_id: Mapped[int] = mapped_column(ForeignKey("unidades.id"), primary_key=True)
    confirmado: Mapped[datetime] = mapped_column(DateTime, default=ahora)
    confirmado_por: Mapped[int | None] = mapped_column(ForeignKey("usuarios.id"))


class Parqueadero(Base):
    __tablename__ = "parqueaderos"
    id: Mapped[int] = mapped_column(primary_key=True)
    codigo: Mapped[str] = mapped_column(String(20), unique=True)
    tipo: Mapped[str] = mapped_column(String(20), index=True)
    ubicacion: Mapped[str | None] = mapped_column(String(80))
    visitantes: Mapped[bool] = mapped_column(Boolean, default=False)
    unidad_id: Mapped[int | None] = mapped_column(ForeignKey("unidades.id"), index=True)
    vehiculo_id: Mapped[int | None] = mapped_column(ForeignKey("censo_vehiculos.id"))
    asignado_desde: Mapped[date | None] = mapped_column(Date)
    forma_asignacion: Mapped[str | None] = mapped_column(String(20))  # manual | sorteo

    unidad: Mapped["Unidad | None"] = relationship()
    vehiculo: Mapped["Vehiculo | None"] = relationship()


class AlertaEnviada(Base):
    """Registro de avisos de vencimiento ya enviados, para no repetirlos."""
    __tablename__ = "alertas_enviadas"
    clave: Mapped[str] = mapped_column(String(120), primary_key=True)
    fecha: Mapped[datetime] = mapped_column(DateTime, default=ahora)


# ---------------- Negocios y clasificados ----------------

CATEGORIAS_ANUNCIO = ("negocio", "servicio", "venta", "compra", "arriendo")
DIAS_VIGENCIA_ANUNCIO = {"negocio": 90, "servicio": 90, "venta": 30, "compra": 30, "arriendo": 45}


class Anuncio(Base):
    __tablename__ = "anuncios"
    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id"), index=True)
    unidad_id: Mapped[int | None] = mapped_column(ForeignKey("unidades.id"))
    categoria: Mapped[str] = mapped_column(String(20), index=True)
    titulo: Mapped[str] = mapped_column(String(120))
    descripcion: Mapped[str] = mapped_column(Text)
    precio: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    precio_negociable: Mapped[bool] = mapped_column(Boolean, default=False)
    telefono: Mapped[str | None] = mapped_column(String(30))
    whatsapp: Mapped[bool] = mapped_column(Boolean, default=True)
    estado: Mapped[str] = mapped_column(String(20), default="activo")  # activo | cerrado | retirado
    motivo_retiro: Mapped[str | None] = mapped_column(String(300))
    creado: Mapped[datetime] = mapped_column(DateTime, default=ahora)
    vence: Mapped[date] = mapped_column(Date)

    usuario: Mapped[Usuario] = relationship()
    unidad: Mapped["Unidad | None"] = relationship()
    fotos: Mapped[list["AnuncioFoto"]] = relationship(back_populates="anuncio", cascade="all, delete-orphan")
    reportes: Mapped[list["AnuncioReporte"]] = relationship(back_populates="anuncio", cascade="all, delete-orphan")


class AnuncioFoto(Base):
    __tablename__ = "anuncio_fotos"
    id: Mapped[int] = mapped_column(primary_key=True)
    anuncio_id: Mapped[int] = mapped_column(ForeignKey("anuncios.id"), index=True)
    ruta: Mapped[str] = mapped_column(String(300))
    anuncio: Mapped[Anuncio] = relationship(back_populates="fotos")


class AnuncioReporte(Base):
    __tablename__ = "anuncio_reportes"
    id: Mapped[int] = mapped_column(primary_key=True)
    anuncio_id: Mapped[int] = mapped_column(ForeignKey("anuncios.id"), index=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id"))
    motivo: Mapped[str] = mapped_column(String(300))
    fecha: Mapped[datetime] = mapped_column(DateTime, default=ahora)
    anuncio: Mapped[Anuncio] = relationship(back_populates="reportes")


# ---------------------------------------------------------------------------------------------
# Portería, comunicados, asambleas y pagos en línea. Todo en tablas nuevas: una base existente
# se actualiza sola al arrancar.
# ---------------------------------------------------------------------------------------------
TIPOS_VISITA = ("visitante", "domicilio", "servicio", "proveedor")
ESTADOS_VISITA = ("preautorizada", "adentro", "salio", "cancelada")


class Visita(Base):
    """Visitantes, domicilios y técnicos. El residente puede preautorizarlos; portería registra ingreso y salida."""
    __tablename__ = "visitas"
    id: Mapped[int] = mapped_column(primary_key=True)
    unidad_id: Mapped[int] = mapped_column(ForeignKey("unidades.id"), index=True)
    tipo: Mapped[str] = mapped_column(String(20), default="visitante")
    nombre: Mapped[str] = mapped_column(String(150))
    documento: Mapped[str | None] = mapped_column(String(30))
    placa: Mapped[str | None] = mapped_column(String(10))
    nota: Mapped[str | None] = mapped_column(String(300))
    fecha_esperada: Mapped[date | None] = mapped_column(Date, index=True)
    estado: Mapped[str] = mapped_column(String(20), default="preautorizada", index=True)
    autorizada_por: Mapped[int | None] = mapped_column(ForeignKey("usuarios.id"))
    registrada_por: Mapped[int | None] = mapped_column(ForeignKey("usuarios.id"))
    ingreso: Mapped[datetime | None] = mapped_column(DateTime)
    salida: Mapped[datetime | None] = mapped_column(DateTime)
    creado: Mapped[datetime] = mapped_column(DateTime, default=ahora)

    unidad: Mapped[Unidad] = relationship()


class Paquete(Base):
    __tablename__ = "paquetes"
    id: Mapped[int] = mapped_column(primary_key=True)
    unidad_id: Mapped[int] = mapped_column(ForeignKey("unidades.id"), index=True)
    empresa: Mapped[str | None] = mapped_column(String(80))       # Servientrega, Mercado Libre, Rappi…
    descripcion: Mapped[str] = mapped_column(String(200))
    recibido: Mapped[datetime] = mapped_column(DateTime, default=ahora)
    recibido_por: Mapped[int | None] = mapped_column(ForeignKey("usuarios.id"))
    entregado: Mapped[datetime | None] = mapped_column(DateTime)
    entregado_a: Mapped[str | None] = mapped_column(String(150))
    entregado_por: Mapped[int | None] = mapped_column(ForeignKey("usuarios.id"))

    unidad: Mapped[Unidad] = relationship()


TIPOS_COMUNICADO = ("circular", "emergencia", "convocatoria", "mantenimiento")


class Comunicado(Base):
    """Circular de la administración para todo el conjunto, una torre o una unidad, con confirmación de lectura."""
    __tablename__ = "comunicados"
    id: Mapped[int] = mapped_column(primary_key=True)
    tipo: Mapped[str] = mapped_column(String(20), default="circular")
    titulo: Mapped[str] = mapped_column(String(200))
    cuerpo: Mapped[str] = mapped_column(Text)
    torre: Mapped[str | None] = mapped_column(String(20))             # NULL = todo el conjunto
    unidad_id: Mapped[int | None] = mapped_column(ForeignKey("unidades.id"))
    vigente_hasta: Mapped[date | None] = mapped_column(Date)
    publicado: Mapped[datetime] = mapped_column(DateTime, default=ahora, index=True)
    creado_por: Mapped[int] = mapped_column(ForeignKey("usuarios.id"))

    unidad: Mapped["Unidad | None"] = relationship()
    autor: Mapped[Usuario] = relationship()
    lecturas: Mapped[list["ComunicadoLectura"]] = relationship(cascade="all, delete-orphan")


class ComunicadoLectura(Base):
    __tablename__ = "comunicado_lecturas"
    comunicado_id: Mapped[int] = mapped_column(ForeignKey("comunicados.id"), primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id"), primary_key=True)
    leido: Mapped[datetime] = mapped_column(DateTime, default=ahora)


TIPOS_ASAMBLEA = ("ordinaria", "extraordinaria", "segunda_convocatoria")
ESTADOS_ASAMBLEA = ("convocada", "abierta", "cerrada")
MAYORIAS = ("simple", "calificada_70")


class Asamblea(Base):
    __tablename__ = "asambleas"
    id: Mapped[int] = mapped_column(primary_key=True)
    titulo: Mapped[str] = mapped_column(String(200))
    tipo: Mapped[str] = mapped_column(String(25), default="ordinaria")
    fecha: Mapped[datetime] = mapped_column(DateTime)
    lugar: Mapped[str | None] = mapped_column(String(300))           # salón comunal o enlace de la reunión
    orden_del_dia: Mapped[str | None] = mapped_column(Text)
    estado: Mapped[str] = mapped_column(String(15), default="convocada")
    abierta_en: Mapped[datetime | None] = mapped_column(DateTime)
    cerrada_en: Mapped[datetime | None] = mapped_column(DateTime)
    creado_por: Mapped[int] = mapped_column(ForeignKey("usuarios.id"))

    asistencias: Mapped[list["AsambleaAsistencia"]] = relationship(cascade="all, delete-orphan")
    votaciones: Mapped[list["Votacion"]] = relationship(cascade="all, delete-orphan", order_by="Votacion.id")


class AsambleaAsistencia(Base):
    __tablename__ = "asamblea_asistencias"
    asamblea_id: Mapped[int] = mapped_column(ForeignKey("asambleas.id"), primary_key=True)
    unidad_id: Mapped[int] = mapped_column(ForeignKey("unidades.id"), primary_key=True)
    coeficiente: Mapped[Decimal] = mapped_column(Numeric(8, 5))      # copia al momento de registrarse
    registrada_por: Mapped[int] = mapped_column(ForeignKey("usuarios.id"))
    apoderado: Mapped[str | None] = mapped_column(String(150))        # si asiste por poder
    registrada: Mapped[datetime] = mapped_column(DateTime, default=ahora)

    unidad: Mapped[Unidad] = relationship()


class Votacion(Base):
    __tablename__ = "votaciones"
    id: Mapped[int] = mapped_column(primary_key=True)
    asamblea_id: Mapped[int] = mapped_column(ForeignKey("asambleas.id"), index=True)
    pregunta: Mapped[str] = mapped_column(String(300))
    opciones: Mapped[str] = mapped_column(String(500), default="Sí,No,Abstención")
    mayoria: Mapped[str] = mapped_column(String(20), default="simple")
    estado: Mapped[str] = mapped_column(String(15), default="preparada")   # preparada | abierta | cerrada
    abierta_en: Mapped[datetime | None] = mapped_column(DateTime)
    cerrada_en: Mapped[datetime | None] = mapped_column(DateTime)

    votos: Mapped[list["Voto"]] = relationship(cascade="all, delete-orphan")


class Voto(Base):
    __tablename__ = "votos"
    votacion_id: Mapped[int] = mapped_column(ForeignKey("votaciones.id"), primary_key=True)
    unidad_id: Mapped[int] = mapped_column(ForeignKey("unidades.id"), primary_key=True)
    opcion: Mapped[str] = mapped_column(String(80))
    coeficiente: Mapped[Decimal] = mapped_column(Numeric(8, 5))
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id"))
    fecha: Mapped[datetime] = mapped_column(DateTime, default=ahora)


class PagoEnLinea(Base):
    """Intento de pago por la pasarela. Solo se convierte en Pago cuando la pasarela confirma que fue aprobado."""
    __tablename__ = "pagos_en_linea"
    id: Mapped[int] = mapped_column(primary_key=True)
    referencia: Mapped[str] = mapped_column(String(60), unique=True, index=True)
    unidad_id: Mapped[int] = mapped_column(ForeignKey("unidades.id"), index=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id"))
    valor: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    estado: Mapped[str] = mapped_column(String(15), default="PENDING")  # PENDING APPROVED DECLINED VOIDED ERROR
    pasarela: Mapped[str] = mapped_column(String(15), default="wompi")  # wompi | simulada
    transaccion_id: Mapped[str | None] = mapped_column(String(80))
    medio: Mapped[str | None] = mapped_column(String(30))               # PSE, NEQUI, CARD…
    pago_id: Mapped[int | None] = mapped_column(ForeignKey("pagos.id"))
    creado: Mapped[datetime] = mapped_column(DateTime, default=ahora)
    actualizado: Mapped[datetime | None] = mapped_column(DateTime)

    unidad: Mapped[Unidad] = relationship()


class ArchivoGuardado(Base):
    """Copia en la base de datos de cada archivo subido.

    En hosting sin disco persistente (plan Free de Render) el disco se borra al reiniciar;
    con ARCHIVOS_EN_BD=1 el archivo se recupera desde aquí cuando falta en disco.
    """
    __tablename__ = "archivos_guardados"
    ruta: Mapped[str] = mapped_column(String(255), primary_key=True)
    contenido: Mapped[bytes] = mapped_column(LargeBinary)
    creado: Mapped[datetime] = mapped_column(DateTime, default=ahora)
