from datetime import timezone
from decimal import Decimal
from typing import List, Optional, Tuple

from sqlalchemy.orm import Session, joinedload

from ..models import (
    ConfiguracionNegocio,
    CuentaVecino,
    MetodoPagoMovil,
    Producto,
)
from .accounting import EVENTUAL_VECINO_MARKER, format_compact_item_label, q2
from .rates import CARACAS_TZ, get_latest_rate

MESES_ABREV_ES = {
    1: "ENE",
    2: "FEB",
    3: "MAR",
    4: "ABR",
    5: "MAY",
    6: "JUN",
    7: "JUL",
    8: "AGO",
    9: "SEP",
    10: "OCT",
    11: "NOV",
    12: "DIC",
}


def format_fecha_corta_ve(dt) -> str:
    if not dt:
        return ""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    dt_ve = dt.astimezone(CARACAS_TZ)
    return f"{dt_ve.day:02d} {MESES_ABREV_ES[dt_ve.month]}"


def format_price_ve(amount: Decimal | float) -> str:
    """Formatea montos en estilo venezolano limpio: 1.60 -> 1,6$ | 2.00 -> 2$."""
    val = Decimal(str(amount)).quantize(Decimal("0.01"))
    text = f"{val:.2f}".rstrip("0").rstrip(".")
    return f"{text.replace('.', ',')}$"


def format_bs_ve(amount: Decimal | float) -> str:
    val = float(amount)
    formatted = f"{val:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"{formatted} Bs."


def generar_publicidad_whatsapp(db: Session) -> Tuple[str, int, int]:
    config = db.query(ConfiguracionNegocio).first()
    encabezado = (
        config.encabezado_publicidad_ws
        if config
        else "¡Atención vecinos! 📣🥳 ¡Disponibles para entrega inmediata! 🍦✨"
    )
    pie = (
        config.pie_publicidad_ws
        if config
        else "📍 Entrega rápida en la zona.\n📲 Escríbenos y aparta los tuyos 💬"
    )

    productos = (
        db.query(Producto)
        .options(joinedload(Producto.sabores))
        .filter(Producto.activo.is_(True), Producto.incluir_en_publicidad_ws.is_(True))
        .order_by(Producto.orden_publicidad.asc(), Producto.id.asc())
        .all()
    )

    bloques: List[str] = [encabezado.strip(), ""]
    sabores_count = 0
    productos_count = 0

    for prod in productos:
        sabores_activos = [
            s
            for s in prod.sabores
            if s.activo and s.incluir_en_publicidad_ws and s.stock_actual > 0
        ]
        if not sabores_activos:
            continue

        productos_count += 1
        precio_str = format_price_ve(prod.precio_venta_usd)

        if prod.formato_linea_unica:
            primer_sabor = sabores_activos[0].nombre_sabor
            etiqueta = f" ({primer_sabor})" if primer_sabor.lower() != prod.nombre.lower() else ""
            bloques.append(f"{prod.emoji} {prod.nombre}{etiqueta} — {precio_str} c/u")
            sabores_count += len(sabores_activos)
        else:
            bloques.append(f"{prod.emoji} {prod.nombre} {precio_str} c/u")
            for sab in sabores_activos:
                bloques.append(f"   {sab.emoji} {sab.nombre_sabor}")
                sabores_count += 1

        bloques.append("")

    if productos_count == 0:
        bloques.append("⏳ Reposición de sabores en camino. ¡Consúltanos disponibilidad!")
        bloques.append("")

    bloques.append(pie.strip())
    return "\n".join(bloques).strip(), sabores_count, productos_count


def _bloque_pago_movil(pago_movil: Optional[MetodoPagoMovil]) -> List[str]:
    if not pago_movil:
        return [
            "💳 *Datos de Pago Móvil:*",
            "Consulta los datos de pago vigentes por este chat.",
        ]
    return [
        "💳 *Datos de Pago Móvil:*",
        f"• Banco: {pago_movil.banco}",
        f"• Cédula: {pago_movil.cedula_rif}",
        f"• Teléfono: {pago_movil.telefono}",
    ]


def generar_recibo_fiado_whatsapp(
    db: Session,
    cuenta_vecino: CuentaVecino,
    id_pago_movil: Optional[int] = None,
) -> Tuple[str, float, float, float]:
    config = db.query(ConfiguracionNegocio).first()
    negocio = config.nombre_negocio if config else "Lomas del Ávila"
    tasa = get_latest_rate(db)
    tasa_usd = Decimal(str(tasa.tasa_usd_bcv))

    pm = None
    if id_pago_movil:
        pm = db.query(MetodoPagoMovil).filter_by(id=id_pago_movil, activo=True).first()
    if not pm:
        pm = (
            db.query(MetodoPagoMovil)
            .filter_by(activo=True)
            .order_by(MetodoPagoMovil.es_predeterminado.desc(), MetodoPagoMovil.id.asc())
            .first()
        )

    saldo_usd = q2(cuenta_vecino.saldo_pendiente_usd)
    total_ves = q2(saldo_usd * tasa_usd)
    es_eventual = bool(cuenta_vecino.etiqueta_cliente) or (
        cuenta_vecino.vecino is not None and cuenta_vecino.vecino.notas == EVENTUAL_VECINO_MARKER
    )
    nombre_cliente = (
        cuenta_vecino.etiqueta_cliente
        or (cuenta_vecino.vecino.nombre if cuenta_vecino.vecino else f"Vecino #{cuenta_vecino.id_vecino}")
    )

    if es_eventual:
        lines = [
            f"🧾 *Nota de Pedido / Factura — {negocio}*",
            f"👤 Cliente: *{nombre_cliente}*",
            "",
            "📦 *Detalle del pedido:*",
        ]
    else:
        lines = [
            f"🧾 *Estado de Cuenta Consolidado — {negocio}*",
            f"👤 Vecino: *{nombre_cliente}*",
            "",
            "📦 *Consumos acumulados:*",
        ]
    for det in cuenta_vecino.detalles:
        fecha_str = format_fecha_corta_ve(det.fecha_consumo)
        if det.id_sabor_variante is None:
            lines.append(
                f"• [{fecha_str}] {det.descripcion_item} — {format_price_ve(det.subtotal_usd)}"
            )
        else:
            if det.sabor_variante and det.sabor_variante.producto:
                desc = format_compact_item_label(det.sabor_variante.producto, det.sabor_variante)
            else:
                desc = det.descripcion_item
            lines.append(
                f"• [{fecha_str}] {det.cantidad}x {desc} — {format_price_ve(det.subtotal_usd)}"
            )

    if Decimal(str(cuenta_vecino.subtotal_usd)) > saldo_usd:
        abonado = q2(Decimal(str(cuenta_vecino.subtotal_usd)) - saldo_usd)
        lines.append(f"• Abonos previos aplicados: -{format_price_ve(abonado)}")

    lines.extend(
        [
            "",
            f"💵 *Saldo Pendiente:* {format_price_ve(saldo_usd)}",
            f"🇻🇪 *Monto a BCV hoy ({float(tasa_usd):.2f}):* {format_bs_ve(total_ves)}",
            "",
            *_bloque_pago_movil(pm),
            "",
            "Cuando realices el pago me envías el capture por aquí. ¡Gracias! 🙌",
        ]
    )
    return "\n".join(lines), float(saldo_usd), float(total_ves), float(tasa_usd)
