from sqlalchemy import (
    Boolean,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
)
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from .database import Base


class ConfiguracionNegocio(Base):
    __tablename__ = "configuracion_negocio"

    id = Column(Integer, primary_key=True, index=True)
    nombre_negocio = Column(String(120), nullable=False, default="Lomas del Ávila")
    telefono_whatsapp = Column(String(30), nullable=False, default="+584120000000")
    encabezado_publicidad_ws = Column(Text, nullable=False)
    pie_publicidad_ws = Column(Text, nullable=False)
    actualizado_en = Column(DateTime(timezone=True), default=func.now(), onupdate=func.now())


class MetodoPagoMovil(Base):
    __tablename__ = "metodo_pago_movil"

    id = Column(Integer, primary_key=True, index=True)
    alias = Column(String(80), nullable=False)
    banco = Column(String(80), nullable=False)
    cedula_rif = Column(String(30), nullable=False)
    telefono = Column(String(30), nullable=False)
    es_predeterminado = Column(Boolean, default=False, nullable=False)
    activo = Column(Boolean, default=True, nullable=False)
    creado_en = Column(DateTime(timezone=True), default=func.now())


class MagicLinkToken(Base):
    __tablename__ = "magic_link_token"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(160), nullable=False, index=True)
    token_hash = Column(String(128), unique=True, nullable=False, index=True)
    expira_en = Column(DateTime(timezone=True), nullable=False)
    usado = Column(Boolean, default=False, nullable=False)
    creado_en = Column(DateTime(timezone=True), default=func.now())


class TasaCambio(Base):
    __tablename__ = "tasa_cambio"

    id = Column(Integer, primary_key=True, index=True)
    fecha_valor_bcv = Column(Date, nullable=False, index=True)
    tasa_usd_bcv = Column(Numeric(14, 4), nullable=False)
    tasa_eur_bcv = Column(Numeric(14, 4), nullable=False)
    tasa_usdt = Column(Numeric(14, 4), nullable=True)
    fuente = Column(String(60), nullable=False, default="manual")
    es_manual = Column(Boolean, default=False, nullable=False)
    creado_en = Column(DateTime(timezone=True), default=func.now())


class CuentaFinanciera(Base):
    __tablename__ = "cuenta_financiera"

    id = Column(Integer, primary_key=True, index=True)
    nombre = Column(String(80), unique=True, nullable=False)
    tipo = Column(String(30), unique=True, nullable=False)  # banco_ves | efectivo_ves | efectivo_usd
    moneda = Column(String(10), nullable=False)  # VES | USD
    saldo_actual = Column(Numeric(14, 2), nullable=False, default=0)
    activa = Column(Boolean, default=True, nullable=False)
    creado_en = Column(DateTime(timezone=True), default=func.now())


class Producto(Base):
    __tablename__ = "producto"

    id = Column(Integer, primary_key=True, index=True)
    categoria = Column(String(30), nullable=False, index=True)  # helados | jugos | refrescos | hielo
    nombre = Column(String(120), nullable=False)
    emoji = Column(String(16), nullable=False, default="📦")
    costo_unitario_usd = Column(Numeric(14, 2), nullable=False, default=0)
    precio_venta_usd = Column(Numeric(14, 2), nullable=False)
    incluir_en_publicidad_ws = Column(Boolean, default=True, nullable=False)
    formato_linea_unica = Column(Boolean, default=False, nullable=False)
    orden_publicidad = Column(Integer, default=10, nullable=False)
    activo = Column(Boolean, default=True, nullable=False)
    creado_en = Column(DateTime(timezone=True), default=func.now())

    sabores = relationship(
        "SaborVariante",
        back_populates="producto",
        cascade="all, delete-orphan",
        order_by="SaborVariante.id",
    )


class SaborVariante(Base):
    __tablename__ = "sabor_variante"

    id = Column(Integer, primary_key=True, index=True)
    id_producto = Column(Integer, ForeignKey("producto.id", ondelete="RESTRICT"), nullable=False, index=True)
    nombre_sabor = Column(String(120), nullable=False)
    emoji = Column(String(16), nullable=False, default="✨")
    stock_actual = Column(Integer, nullable=False, default=0)
    incluir_en_publicidad_ws = Column(Boolean, default=True, nullable=False)
    activo = Column(Boolean, default=True, nullable=False)
    creado_en = Column(DateTime(timezone=True), default=func.now())

    producto = relationship("Producto", back_populates="sabores")


class Vecino(Base):
    __tablename__ = "vecino"

    id = Column(Integer, primary_key=True, index=True)
    nombre = Column(String(120), nullable=False, index=True)
    telefono = Column(String(30), nullable=True)
    casa_apto = Column(String(80), nullable=True)
    notas = Column(Text, nullable=True)
    creado_en = Column(DateTime(timezone=True), default=func.now())

    cuentas = relationship("CuentaVecino", back_populates="vecino", order_by="CuentaVecino.id.desc()")


class CuentaVecino(Base):
    __tablename__ = "cuenta_vecino"

    id = Column(Integer, primary_key=True, index=True)
    id_vecino = Column(Integer, ForeignKey("vecino.id", ondelete="RESTRICT"), nullable=False, index=True)
    etiqueta_cliente = Column(String(120), nullable=True)
    estado = Column(String(20), nullable=False, default="abierta", index=True)  # abierta | pagada
    subtotal_usd = Column(Numeric(14, 2), nullable=False, default=0)
    costo_total_usd = Column(Numeric(14, 2), nullable=False, default=0)
    capital_recuperado_usd = Column(Numeric(14, 2), nullable=False, default=0)
    saldo_pendiente_usd = Column(Numeric(14, 2), nullable=False, default=0)
    abierta_en = Column(DateTime(timezone=True), default=func.now())
    cerrada_en = Column(DateTime(timezone=True), nullable=True)

    vecino = relationship("Vecino", back_populates="cuentas")
    detalles = relationship(
        "DetalleCuentaVecino",
        back_populates="cuenta_vecino",
        cascade="all, delete-orphan",
        order_by="DetalleCuentaVecino.fecha_consumo.asc(), DetalleCuentaVecino.id.asc()",
    )


class DetalleCuentaVecino(Base):
    __tablename__ = "detalle_cuenta_vecino"

    id = Column(Integer, primary_key=True, index=True)
    id_cuenta_vecino = Column(Integer, ForeignKey("cuenta_vecino.id", ondelete="CASCADE"), nullable=False, index=True)
    id_sabor_variante = Column(Integer, ForeignKey("sabor_variante.id", ondelete="RESTRICT"), nullable=False)
    descripcion_item = Column(String(200), nullable=False)
    cantidad = Column(Integer, nullable=False)
    costo_unitario_usd = Column(Numeric(14, 2), nullable=False)
    precio_unitario_usd = Column(Numeric(14, 2), nullable=False)
    subtotal_usd = Column(Numeric(14, 2), nullable=False)
    fecha_consumo = Column(DateTime(timezone=True), default=func.now(), nullable=False)

    cuenta_vecino = relationship("CuentaVecino", back_populates="detalles")


class VentaContado(Base):
    __tablename__ = "venta_contado"

    id = Column(Integer, primary_key=True, index=True)
    numero_recibo = Column(String(40), unique=True, nullable=False, index=True)
    cliente_nombre = Column(String(120), nullable=True)
    id_cuenta_destino = Column(Integer, ForeignKey("cuenta_financiera.id", ondelete="RESTRICT"), nullable=False)
    id_pago_movil = Column(Integer, ForeignKey("metodo_pago_movil.id", ondelete="SET NULL"), nullable=True)
    subtotal_usd = Column(Numeric(14, 2), nullable=False)
    costo_total_usd = Column(Numeric(14, 2), nullable=False)
    tasa_usd_bcv = Column(Numeric(14, 4), nullable=False)
    monto_esperado_ves = Column(Numeric(14, 2), nullable=False)
    monto_recibido_nativo = Column(Numeric(14, 2), nullable=False)
    moneda_recibida = Column(String(10), nullable=False)
    ingreso_usd_equivalente = Column(Numeric(14, 2), nullable=False)
    impacto_capital_usd = Column(Numeric(14, 2), nullable=False)
    impacto_ganancia_usd = Column(Numeric(14, 2), nullable=False)
    referencia_pago = Column(String(100), nullable=True)
    resumen_items = Column(Text, nullable=False)
    creado_en = Column(DateTime(timezone=True), default=func.now())


class TransaccionLibroDiario(Base):
    __tablename__ = "transaccion_libro_diario"

    id = Column(Integer, primary_key=True, index=True)
    fecha = Column(DateTime(timezone=True), default=func.now(), index=True)
    tipo_movimiento = Column(String(40), nullable=False, index=True)
    id_cuenta_origen = Column(Integer, ForeignKey("cuenta_financiera.id", ondelete="SET NULL"), nullable=True)
    id_cuenta_destino = Column(Integer, ForeignKey("cuenta_financiera.id", ondelete="SET NULL"), nullable=True)
    id_cuenta_vecino = Column(Integer, ForeignKey("cuenta_vecino.id", ondelete="SET NULL"), nullable=True)
    id_venta_contado = Column(Integer, ForeignKey("venta_contado.id", ondelete="SET NULL"), nullable=True)
    moneda_operacion = Column(String(10), nullable=False, default="USD")
    monto_moneda_cuenta = Column(Numeric(14, 2), nullable=False)
    tasa_bcv_aplicada = Column(Numeric(14, 4), nullable=False)
    monto_usd_equivalente = Column(Numeric(14, 2), nullable=False)
    impacto_capital = Column(Numeric(14, 2), nullable=False, default=0)
    impacto_ganancia = Column(Numeric(14, 2), nullable=False, default=0)
    concepto = Column(String(255), nullable=False)
    referencia_pago = Column(String(100), nullable=True)
    notas = Column(Text, nullable=True)

    cuenta_origen = relationship("CuentaFinanciera", foreign_keys=[id_cuenta_origen])
    cuenta_destino = relationship("CuentaFinanciera", foreign_keys=[id_cuenta_destino])
