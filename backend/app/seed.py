from decimal import Decimal
from sqlalchemy.orm import Session

from .config import Settings
from .models import (
    ConfiguracionNegocio,
    CuentaFinanciera,
    MetodoPagoMovil,
    Producto,
    SaborVariante,
    TasaCambio,
)
from .services.rates import today_caracas


def run_seed(db: Session, settings: Settings) -> None:
    """Inicializa de forma idempotente las 3 billeteras, configuración y catálogo base."""

    # 1. Exactamente las 3 billeteras reales del negocio
    wallets = [
        ("Banco Bs. (Pago Móvil)", "banco_ves", "VES"),
        ("Efectivo Bs.", "efectivo_ves", "VES"),
        ("Efectivo USD ($)", "efectivo_usd", "USD"),
    ]
    for nombre, tipo, moneda in wallets:
        if not db.query(CuentaFinanciera).filter_by(tipo=tipo).first():
            db.add(
                CuentaFinanciera(
                    nombre=nombre,
                    tipo=tipo,
                    moneda=moneda,
                    saldo_actual=Decimal("0.00"),
                    activa=True,
                )
            )

    # 2. Configuración del negocio / plantilla WhatsApp (lee teléfono desde .env)
    if not db.query(ConfiguracionNegocio).first():
        encabezado = (
            f"¡Atención vecinos de {settings.negocio_nombre}! 📣🥳 "
            "¡Llegaron los mejores helados de la zona para matar ese antojo dulce! 🍦✨"
        )
        pie = (
            f"📍 Entrega rápida en toda la Urb. {settings.negocio_nombre}.\n"
            f"📲 Escríbeme y aparta los tuyos: {settings.negocio_whatsapp} 💬"
        )
        db.add(
            ConfiguracionNegocio(
                nombre_negocio=settings.negocio_nombre,
                telefono_whatsapp=settings.negocio_whatsapp,
                encabezado_publicidad_ws=encabezado,
                pie_publicidad_ws=pie,
            )
        )

    # 3. Perfil inicial de Pago Móvil desde .env (sin exponer datos reales en Git)
    if not db.query(MetodoPagoMovil).first():
        db.add(
            MetodoPagoMovil(
                alias=settings.pago_movil_alias_default,
                banco=settings.pago_movil_banco_default,
                cedula_rif=settings.pago_movil_cedula_default,
                telefono=settings.pago_movil_telefono_default,
                es_predeterminado=True,
                activo=True,
            )
        )

    # 4. Tasa inicial de respaldo si la tabla está vacía
    if not db.query(TasaCambio).first():
        db.add(
            TasaCambio(
                fecha_valor_bcv=today_caracas(),
                tasa_usd_bcv=Decimal("50.0000"),
                tasa_eur_bcv=Decimal("54.0000"),
                tasa_usdt=Decimal("55.0000"),
                fuente="semilla_inicial",
                es_manual=False,
            )
        )

    # 5. Catálogo inicial por presentaciones y sabores con emojis (solo si no hay productos)
    if not db.query(Producto).first():
        paletas = Producto(
            categoria="helados",
            nombre="Paletas artesanales rellenas",
            emoji="🍦",
            costo_unitario_usd=Decimal("0.90"),
            precio_venta_usd=Decimal("1.60"),
            incluir_en_publicidad_ws=True,
            formato_linea_unica=False,
            orden_publicidad=1,
        )
        db.add(paletas)
        db.flush()

        sabores_paleta = [
            ("Fresa rellena de leche condensada", "🍓", 6),
            ("Brownie relleno de leche condensada", "🍫", 6),
            ("Parchita rellena de leche condensada", "💛", 6),
            ("Coco relleno de leche condensada", "🥥", 6),
            ("Coco relleno de chocolate", "🥥🍫", 6),
            ("Mora relleno de leche condensada", "🫐", 6),
        ]
        for nom, emj, stk in sabores_paleta:
            db.add(
                SaborVariante(
                    id_producto=paletas.id,
                    nombre_sabor=nom,
                    emoji=emj,
                    stock_actual=stk,
                    incluir_en_publicidad_ws=True,
                )
            )

        torta = Producto(
            categoria="helados",
            nombre="Torta helada",
            emoji="🍰",
            costo_unitario_usd=Decimal("1.20"),
            precio_venta_usd=Decimal("2.00"),
            incluir_en_publicidad_ws=True,
            formato_linea_unica=True,
            orden_publicidad=2,
        )
        db.add(torta)
        db.flush()
        db.add(
            SaborVariante(
                id_producto=torta.id,
                nombre_sabor="Choco-Mantecado",
                emoji="🍰",
                stock_actual=4,
                incluir_en_publicidad_ws=True,
            )
        )

        hielo = Producto(
            categoria="hielo",
            nombre="Bolsa de Hielo",
            emoji="🧊",
            costo_unitario_usd=Decimal("0.00"),
            precio_venta_usd=Decimal("1.00"),
            incluir_en_publicidad_ws=False,
            formato_linea_unica=True,
            orden_publicidad=3,
        )
        db.add(hielo)
        db.flush()
        db.add(
            SaborVariante(
                id_producto=hielo.id,
                nombre_sabor="Cubitos 2kg",
                emoji="🧊",
                stock_actual=10,
                incluir_en_publicidad_ws=False,
            )
        )

        refresco = Producto(
            categoria="refrescos",
            nombre="Refresco 1.5L",
            emoji="🥤",
            costo_unitario_usd=Decimal("1.10"),
            precio_venta_usd=Decimal("1.80"),
            incluir_en_publicidad_ws=False,
            formato_linea_unica=False,
            orden_publicidad=4,
        )
        db.add(refresco)
        db.flush()
        for nom, emj in [("Cola", "🥤"), ("Naranja", "🍊"), ("Manzana", "🍏")]:
            db.add(
                SaborVariante(
                    id_producto=refresco.id,
                    nombre_sabor=nom,
                    emoji=emj,
                    stock_actual=4,
                    incluir_en_publicidad_ws=False,
                )
            )

        jugo = Producto(
            categoria="jugos",
            nombre="Jugo Pasteurizado 1L",
            emoji="🧃",
            costo_unitario_usd=Decimal("0.95"),
            precio_venta_usd=Decimal("1.50"),
            incluir_en_publicidad_ws=False,
            formato_linea_unica=False,
            orden_publicidad=5,
        )
        db.add(jugo)
        db.flush()
        for nom, emj in [("Naranja", "🍊"), ("Durazno", "🍑")]:
            db.add(
                SaborVariante(
                    id_producto=jugo.id,
                    nombre_sabor=nom,
                    emoji=emj,
                    stock_actual=4,
                    incluir_en_publicidad_ws=False,
                )
            )

    db.commit()
