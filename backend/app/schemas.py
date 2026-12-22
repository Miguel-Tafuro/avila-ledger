from datetime import date, datetime
from decimal import Decimal
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


# =============================================================================
# 1. AUTHENTICATION (MAGIC LINK + CODIGO DE 6 DIGITOS)
# =============================================================================

class MagicLinkRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=160)


class MagicLinkResponse(BaseModel):
    message: str
    email_sent: bool = False
    expires_in_minutes: int = 15
    dev_magic_link: Optional[str] = None
    dev_otp_code: Optional[str] = None


class MagicLinkTokenVerifyRequest(BaseModel):
    token: str = Field(..., min_length=10, max_length=256)


class MagicLinkCodeVerifyRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=160)
    code: str = Field(..., min_length=6, max_length=10)

    @field_validator("code")
    @classmethod
    def normalize_code(cls, v: str) -> str:
        digits = "".join(ch for ch in v if ch.isdigit())
        if len(digits) != 6:
            raise ValueError("El código debe tener exactamente 6 dígitos.")
        return digits


class AuthSessionResponse(BaseModel):
    authenticated: bool
    email: str
    negocio_nombre: str


# =============================================================================
# 2. EXCHANGE RATES (BCV USD, BCV EUR, USDT)
# =============================================================================

class TasaCambioResponse(BaseModel):
    id: int
    fecha_valor_bcv: date
    tasa_usd_bcv: float
    tasa_eur_bcv: float
    tasa_usdt: Optional[float] = None
    fuente: str
    es_manual: bool
    creado_en: datetime

    model_config = ConfigDict(from_attributes=True)


class TasaCambioManualUpdate(BaseModel):
    tasa_usd_bcv: Decimal = Field(..., gt=0)
    tasa_eur_bcv: Decimal = Field(..., gt=0)
    tasa_usdt: Optional[Decimal] = Field(default=None, gt=0)
    fecha_valor_bcv: Optional[date] = None


# =============================================================================
# 3. INVENTORY & PRODUCTS / FLAVORS
# =============================================================================

class SaborVarianteCreate(BaseModel):
    id_producto: int
    nombre_sabor: str = Field(..., min_length=1, max_length=120)
    emoji: str = Field(default="✨", max_length=16)
    stock_actual: int = Field(default=0, ge=0)
    incluir_en_publicidad_ws: bool = True


class SaborVarianteUpdate(BaseModel):
    nombre_sabor: Optional[str] = Field(default=None, min_length=1, max_length=120)
    emoji: Optional[str] = Field(default=None, max_length=16)
    stock_actual: Optional[int] = Field(default=None, ge=0)
    incluir_en_publicidad_ws: Optional[bool] = None
    activo: Optional[bool] = None


class SaborAjusteStock(BaseModel):
    delta: int

    @field_validator("delta")
    @classmethod
    def delta_must_not_be_zero(cls, value: int) -> int:
        if value == 0:
            raise ValueError("El ajuste de stock no puede ser cero.")
        return value


class SaborVarianteResponse(BaseModel):
    id: int
    id_producto: int
    nombre_sabor: str
    emoji: str
    stock_actual: int
    incluir_en_publicidad_ws: bool
    activo: bool

    model_config = ConfigDict(from_attributes=True)


class ProductoCreate(BaseModel):
    categoria: str = Field(..., pattern="^(helados|jugos|refrescos|hielo)$")
    nombre: str = Field(..., min_length=2, max_length=120)
    emoji: str = Field(default="📦", max_length=16)
    costo_unitario_usd: Decimal = Field(default=Decimal("0.00"), ge=0)
    precio_venta_usd: Decimal = Field(..., gt=0)
    incluir_en_publicidad_ws: bool = True
    formato_linea_unica: bool = False
    orden_publicidad: int = 10
    sabor_inicial_nombre: Optional[str] = None
    sabor_inicial_emoji: Optional[str] = "✨"
    sabor_inicial_stock: int = Field(default=0, ge=0)


class ProductoUpdate(BaseModel):
    categoria: Optional[str] = Field(default=None, pattern="^(helados|jugos|refrescos|hielo)$")
    nombre: Optional[str] = Field(default=None, min_length=2, max_length=120)
    emoji: Optional[str] = Field(default=None, max_length=16)
    costo_unitario_usd: Optional[Decimal] = Field(default=None, ge=0)
    precio_venta_usd: Optional[Decimal] = Field(default=None, gt=0)
    incluir_en_publicidad_ws: Optional[bool] = None
    formato_linea_unica: Optional[bool] = None
    orden_publicidad: Optional[int] = None
    activo: Optional[bool] = None


class ProductoResponse(BaseModel):
    id: int
    categoria: str
    nombre: str
    emoji: str
    costo_unitario_usd: float
    precio_venta_usd: float
    incluir_en_publicidad_ws: bool
    formato_linea_unica: bool
    orden_publicidad: int
    activo: bool
    sabores: List[SaborVarianteResponse] = []

    model_config = ConfigDict(from_attributes=True)


class CarritoItemInput(BaseModel):
    id_sabor_variante: int
    cantidad: int = Field(..., gt=0)


class ReponerStockRequest(BaseModel):
    items: List[CarritoItemInput] = Field(..., min_length=1)
    origen: str = Field(..., pattern="^(carga_directa|compra_tesoreria)$")
    id_cuenta_origen: Optional[int] = None
    monto_pagado_nativo: Optional[Decimal] = Field(default=None, gt=0)
    monto_comision_nativo: Optional[Decimal] = Field(default=None, ge=0)
    partes_monto: Optional[List[Decimal]] = None
    afecta_a: str = Field(default="capital", pattern="^(capital|ganancia)$")
    referencia_pago: Optional[str] = None
    notas: Optional[str] = None

    @field_validator("partes_monto")
    @classmethod
    def validate_partes_reponer(cls, value: Optional[List[Decimal]]) -> Optional[List[Decimal]]:
        if value is not None:
            if len(value) == 0:
                raise ValueError("Agrega al menos una parte de monto.")
            if any(Decimal(str(v)) <= 0 for v in value):
                raise ValueError("Cada parte del monto debe ser mayor a cero.")
        return value

    def get_partes_pago(self) -> List[Decimal]:
        if self.partes_monto:
            return [Decimal(str(p)) for p in self.partes_monto]
        partes: List[Decimal] = []
        if self.monto_pagado_nativo is not None:
            partes.append(Decimal(str(self.monto_pagado_nativo)))
        if self.monto_comision_nativo is not None and Decimal(str(self.monto_comision_nativo)) > 0:
            partes.append(Decimal(str(self.monto_comision_nativo)))
        return partes


class ConsumoPropioRequest(BaseModel):
    items: List[CarritoItemInput] = Field(..., min_length=1)
    motivo: Optional[str] = Field(default=None, max_length=140)


class ConsumoPropioResponse(BaseModel):
    message: str
    id_transaccion: int
    costo_total_usd: float
    impacto_capital_usd: float
    impacto_ganancia_usd: float
    resumen_items: str


# =============================================================================
# 4. UNIFIED INVOICING & NEIGHBOR TABS ("FIADOS")
# =============================================================================


class VecinoCreate(BaseModel):
    nombre: str = Field(..., min_length=2, max_length=120)
    telefono: Optional[str] = Field(default=None, max_length=30)
    casa_apto: Optional[str] = Field(default=None, max_length=80)
    notas: Optional[str] = None


class VecinoUpdate(BaseModel):
    nombre: Optional[str] = Field(default=None, min_length=2, max_length=120)
    telefono: Optional[str] = Field(default=None, max_length=30)
    casa_apto: Optional[str] = Field(default=None, max_length=80)
    notas: Optional[str] = None


class VecinoResponse(BaseModel):
    id: int
    nombre: str
    telefono: Optional[str] = None
    casa_apto: Optional[str] = None
    notas: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class FiadoAgregarRequest(BaseModel):
    id_vecino: Optional[int] = None
    es_cliente_eventual: bool = False
    cliente_eventual_nombre: Optional[str] = Field(default=None, max_length=120)
    delivery_usd: Optional[Decimal] = Field(default=None, ge=0)
    items: List[CarritoItemInput] = Field(..., min_length=1)

    @model_validator(mode="after")
    def validate_destinatario(self):
        if not self.es_cliente_eventual and self.id_vecino is None:
            raise ValueError("Debes seleccionar un vecino o marcar Cliente eventual / Venta rápida.")
        return self


class DetalleCuentaVecinoResponse(BaseModel):
    id: int
    id_sabor_variante: Optional[int] = None
    descripcion_item: str
    cantidad: int
    costo_unitario_usd: float
    precio_unitario_usd: float
    subtotal_usd: float
    fecha_consumo: datetime

    model_config = ConfigDict(from_attributes=True)


class CuentaVecinoResponse(BaseModel):
    id: int
    id_vecino: int
    vecino_nombre: str
    vecino_telefono: Optional[str] = None
    vecino_casa_apto: Optional[str] = None
    es_cliente_eventual: bool = False
    estado: str
    subtotal_usd: float
    costo_total_usd: float
    capital_recuperado_usd: float
    saldo_pendiente_usd: float
    saldo_pendiente_ves_hoy: float
    tasa_usd_bcv_hoy: float
    abierta_en: datetime
    cerrada_en: Optional[datetime] = None
    detalles: List[DetalleCuentaVecinoResponse] = []


class PagoLineaInput(BaseModel):
    id_cuenta_destino: int
    monto_recibido_nativo: Decimal = Field(..., gt=0)
    referencia_pago: Optional[str] = Field(default=None, max_length=100)


class PagarFiadoRequest(BaseModel):
    pagos: List[PagoLineaInput] = Field(..., min_length=1)
    es_abono_parcial: bool = False
    notas: Optional[str] = None


class PagoLineaResponse(BaseModel):
    id_cuenta_destino: int
    cuenta_nombre: str
    moneda_recibida: str
    monto_recibido_nativo: float
    ingreso_usd_equivalente: float
    impacto_capital_usd: float
    impacto_ganancia_usd: float
    referencia_pago: Optional[str] = None


class PagarFiadoResponse(BaseModel):
    message: str
    estado_cuenta: str
    saldo_pendiente_usd: float
    monto_recibido_nativo: float
    moneda_recibida: str
    ingreso_usd_equivalente: float
    impacto_capital_usd: float
    impacto_ganancia_usd: float
    pagos: List[PagoLineaResponse] = []


# =============================================================================
# 5. TREASURY & WALLETS
# =============================================================================

class CuentaFinancieraResponse(BaseModel):
    id: int
    nombre: str
    tipo: str
    moneda: str
    saldo_actual: float
    equivalente_usd: float
    activa: bool


class BalanceTesoreriaResponse(BaseModel):
    tasa_usd_bcv: float
    tasa_eur_bcv: float
    tasa_usdt: Optional[float] = None
    fecha_valor_bcv: date
    liquidez_total_usd: float
    liquidez_total_ves: float
    liquidez_total_eur: float
    liquidez_total_usdt: Optional[float] = None
    capital_liquido_usd: float
    ganancia_liquida_usd: float
    capital_nominal_usd: float
    ganancia_nominal_usd: float
    ajuste_cambiario_usd: float
    tasa_usd_bcv_anterior: Optional[float] = None
    valor_costo_inventario_usd: float
    valor_venta_inventario_usd: float
    fiados_por_cobrar_usd: float
    fiados_por_cobrar_ves: float
    patrimonio_real_costo_usd: float
    cuentas: List[CuentaFinancieraResponse]


class MovimientoTesoreriaCreate(BaseModel):
    tipo_movimiento: str = Field(
        ...,
        pattern="^(reinversion_ganancia|capital_a_ganancia|retiro_ganancia|retiro_capital|inyeccion_capital|inyeccion_ganancia|gasto_operativo|transferencia_cuentas)$",
    )
    id_cuenta_origen: Optional[int] = None
    id_cuenta_destino: Optional[int] = None
    monto: Optional[Decimal] = Field(default=None, gt=0)
    monto_comision: Optional[Decimal] = Field(default=None, ge=0)
    partes_monto: Optional[List[Decimal]] = None
    monto_destino: Optional[Decimal] = Field(default=None, gt=0)
    afecta_a: str = Field(default="capital", pattern="^(capital|ganancia)$")
    concepto: str = Field(..., min_length=2, max_length=255)
    referencia_pago: Optional[str] = Field(default=None, max_length=100)
    notas: Optional[str] = None

    @field_validator("partes_monto")
    @classmethod
    def validate_partes_mov(cls, value: Optional[List[Decimal]]) -> Optional[List[Decimal]]:
        if value is not None:
            if len(value) == 0:
                raise ValueError("Agrega al menos una parte de monto.")
            if any(Decimal(str(v)) <= 0 for v in value):
                raise ValueError("Cada parte del monto debe ser mayor a cero.")
        return value

    @model_validator(mode="after")
    def validate_monto_o_partes(self):
        if self.partes_monto and len(self.partes_monto) > 0:
            return self
        if self.monto is not None:
            return self
        raise ValueError("Debes indicar un monto o al menos una parte de monto.")

    def get_partes_monto(self) -> List[Decimal]:
        if self.partes_monto:
            return [Decimal(str(p)) for p in self.partes_monto]
        partes: List[Decimal] = [Decimal(str(self.monto))]
        if self.monto_comision is not None and Decimal(str(self.monto_comision)) > 0:
            partes.append(Decimal(str(self.monto_comision)))
        return partes


class RevertirMovimientoResponse(BaseModel):
    message: str
    transacciones_eliminadas: int
    stock_ajustado: bool = False
    cuenta_vecino_reabierta: bool = False


class TransaccionLibroDiarioResponse(BaseModel):
    id: int
    fecha: datetime
    tipo_movimiento: str
    cuenta_origen: Optional[str] = None
    cuenta_destino: Optional[str] = None
    moneda_operacion: str
    monto_moneda_cuenta: float
    tasa_bcv_aplicada: float
    monto_usd_equivalente: float
    impacto_capital: float
    impacto_ganancia: float
    concepto: str
    referencia_pago: Optional[str] = None
    notas: Optional[str] = None


class LibroDiarioPaginadoResponse(BaseModel):
    items: List[TransaccionLibroDiarioResponse]
    total: int
    page: int
    page_size: int
    total_pages: int
    resumen_capital_usd: float
    resumen_ganancia_usd: float


# =============================================================================
# 6. WHATSAPP ADS, RECEIPTS & PAGO MOVIL PROFILES
# =============================================================================

class MetodoPagoMovilCreate(BaseModel):
    alias: str = Field(..., min_length=2, max_length=80)
    banco: str = Field(..., min_length=2, max_length=80)
    cedula_rif: str = Field(..., min_length=4, max_length=30)
    telefono: str = Field(..., min_length=7, max_length=30)
    es_predeterminado: bool = False


class MetodoPagoMovilResponse(BaseModel):
    id: int
    alias: str
    banco: str
    cedula_rif: str
    telefono: str
    es_predeterminado: bool
    activo: bool

    model_config = ConfigDict(from_attributes=True)


class ConfiguracionPublicidadUpdate(BaseModel):
    nombre_negocio: Optional[str] = Field(default=None, min_length=2, max_length=120)
    telefono_whatsapp: Optional[str] = Field(default=None, min_length=7, max_length=30)
    encabezado_publicidad_ws: Optional[str] = None
    pie_publicidad_ws: Optional[str] = None


class ConfiguracionPublicidadResponse(BaseModel):
    nombre_negocio: str
    telefono_whatsapp: str
    encabezado_publicidad_ws: str
    pie_publicidad_ws: str

    model_config = ConfigDict(from_attributes=True)


class PublicidadWhatsAppResponse(BaseModel):
    mensaje: str
    sabores_activos_count: int
    productos_incluidos_count: int


class ReciboWhatsAppResponse(BaseModel):
    titulo: str
    mensaje: str
    total_usd: float
    total_ves: float
    tasa_usd_bcv: float
    telefono_destino: Optional[str] = None
