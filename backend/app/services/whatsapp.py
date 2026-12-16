from decimal import Decimal
from typing import List, Optional, Tuple

from sqlalchemy.orm import Session, joinedload

from ..models import (
    ConfiguracionNegocio,
    CuentaVecino,
    MetodoPagoMovil,
    Producto,
)
from .accounting import EVENTUAL_VECINO_MARKER, q2
from .rates import get_latest_rate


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
            "💳 *Datos Pago Móvil:*",
            "Consulta los datos de pago vigentes por este chat.",
        ]
    return [
        f"💳 *Pago Móvil ({pago_movil.alias}):*",
        f"• Banco: {pago_movil.banco}",
        f"• Cédula: {pago_movil.cedula_rif}",
        f"• Teléfono: {pago_movil.telefono}",
    ]


def generar_recibo_venta_whatsapp(
    db: Session,
    items: List[dict],
    subtotal_usd: Decimal,
    tasa_usd_bcv: Decimal,
    numero_recibo: str,
    cliente_nombre: Optional[str] = None,
    id_pago_movil: Optional[int] = None,
) -> str:
    config = db.query(ConfiguracionNegocio).first()
    negocio = config.nombre_negocio if config else "Lomas del Ávila"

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

    total_ves = q2(subtotal_usd * tasa_usd_bcv)
    lines = [
        f"🧾 *Nota de Pedido — {negocio}*",
        f"Ref: {numero_recibo}",
    ]
    if cliente_nombre:
        lines.append(f"Cliente: {cliente_nombre}")
    lines.append("")
    lines.append("📦 *Detalle:*")
    for it in items:
        lines.append(f"• {it['cantidad']}x {it['descripcion']} — {format_price_ve(it['subtotal_usd'])}")

    lines.extend(
        [
            "",
            f"💵 *Total:* {format_price_ve(subtotal_usd)}",
            f"🇻🇪 *Total Bs. (BCV {float(tasa_usd_bcv):.2f}):* {format_bs_ve(total_ves)}",
            "",
            *_bloque_pago_movil(pm),
            "",
            "¡Gracias por tu compra! 🙌",
        ]
    )
    return "\n".join(lines)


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
        fecha_str = det.fecha_consumo.strftime("%d/%m") if det.fecha_consumo else ""
        if det.id_sabor_variante is None:
            lines.append(
                f"• [{fecha_str}] {det.descripcion_item} — {format_price_ve(det.subtotal_usd)}"
            )
        else:
            lines.append(
                f"• [{fecha_str}] {det.cantidad}x {det.descripcion_item} — {format_price_ve(det.subtotal_usd)}"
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
