import secrets
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import List, Tuple

from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from .. import models, schemas
from .rates import CARACAS_TZ, get_latest_rate, today_caracas

ZERO = Decimal("0.00")
CENT = Decimal("0.01")
EVENTUAL_VECINO_MARKER = "__sistema_eventual__"


def get_or_create_eventual_vecino(db: Session) -> models.Vecino:
    """Obtiene o crea el registro interno de respaldo para facturas de clientes eventuales."""
    vecino = db.query(models.Vecino).filter_by(notas=EVENTUAL_VECINO_MARKER).first()
    if not vecino:
        vecino = models.Vecino(
            nombre="Cliente eventual",
            telefono=None,
            casa_apto="Venta rápida",
            notas=EVENTUAL_VECINO_MARKER,
        )
        db.add(vecino)
        db.flush()
    return vecino


def q2(value: Decimal | float | int) -> Decimal:
    return Decimal(str(value)).quantize(CENT, rounding=ROUND_HALF_UP)


def native_to_usd(monto_nativo: Decimal, moneda: str, tasa_usd_bcv: Decimal) -> Decimal:
    monto = q2(monto_nativo)
    if moneda == "USD":
        return monto
    if tasa_usd_bcv <= 0:
        raise HTTPException(status_code=400, detail="La tasa BCV USD debe ser mayor a cero.")
    return (monto / tasa_usd_bcv).quantize(CENT, rounding=ROUND_HALF_UP)


def compute_capital_first_split(
    ingreso_usd: Decimal,
    costo_total_usd: Decimal,
    capital_ya_recuperado_usd: Decimal = ZERO,
    es_abono_parcial: bool = False,
) -> Tuple[Decimal, Decimal]:
    """
    Regla Capital-First:
    1. Cubre primero el capital/costo pendiente del producto o deuda.
    2. Todo excedente (incluyendo sobrepagos) o descuento por redondeo afecta la Ganancia.
    3. En liquidaciones totales impide ganancias negativas para proteger el Capital.
    """
    ingreso = q2(ingreso_usd)
    capital_pendiente = max(ZERO, q2(costo_total_usd) - q2(capital_ya_recuperado_usd))

    if not es_abono_parcial and ingreso < capital_pendiente:
        raise HTTPException(
            status_code=400,
            detail=(
                f"El monto recibido (${ingreso:.2f}) no cubre el costo de capital pendiente "
                f"(${capital_pendiente:.2f}). Registra un abono parcial o corrige el monto para evitar ganancia negativa."
            ),
        )

    impacto_capital = min(ingreso, capital_pendiente)
    impacto_ganancia = max(ZERO, q2(ingreso - impacto_capital))
    return q2(impacto_capital), q2(impacto_ganancia)


def _consume_inventory_items(
    db: Session,
    items: List[schemas.CarritoItemInput],
) -> Tuple[List[dict], Decimal, Decimal]:
    """Valida y descuenta stock físico inmediato para ventas de contado o fiados."""
    resolved = []
    subtotal_usd = ZERO
    costo_total_usd = ZERO

    for item in items:
        sabor = (
            db.query(models.SaborVariante)
            .options(joinedload(models.SaborVariante.producto))
            .filter_by(id=item.id_sabor_variante)
            .with_for_update(of=models.SaborVariante)
            .first()
        )
        if not sabor or not sabor.activo or not sabor.producto or not sabor.producto.activo:
            raise HTTPException(status_code=404, detail=f"Producto/sabor #{item.id_sabor_variante} no disponible.")
        if sabor.stock_actual < item.cantidad:
            raise HTTPException(
                status_code=400,
                detail=f"Stock insuficiente para {sabor.producto.nombre} ({sabor.nombre_sabor}): quedan {sabor.stock_actual}.",
            )

        sabor.stock_actual -= item.cantidad
        prod = sabor.producto
        costo_unit = q2(prod.costo_unitario_usd)
        precio_unit = q2(prod.precio_venta_usd)
        linea_sub = q2(precio_unit * item.cantidad)
        linea_costo = q2(costo_unit * item.cantidad)

        subtotal_usd += linea_sub
        costo_total_usd += linea_costo

        etiqueta = (
            f"{prod.emoji} {prod.nombre}"
            if prod.formato_linea_unica
            else f"{prod.emoji} {prod.nombre} ({sabor.emoji} {sabor.nombre_sabor})"
        )
        resolved.append(
            {
                "id_sabor_variante": sabor.id,
                "descripcion": etiqueta.strip(),
                "cantidad": item.cantidad,
                "costo_unitario_usd": costo_unit,
                "precio_unitario_usd": precio_unit,
                "subtotal_usd": linea_sub,
            }
        )

    return resolved, q2(subtotal_usd), q2(costo_total_usd)


def registrar_venta_contado(db: Session, datos: schemas.VentaContadoCreate) -> Tuple[models.VentaContado, List[dict]]:
    cuenta = (
        db.query(models.CuentaFinanciera)
        .filter_by(id=datos.id_cuenta_destino)
        .with_for_update()
        .first()
    )
    if not cuenta or not cuenta.activa:
        raise HTTPException(status_code=404, detail="Billetera receptora no encontrada.")

    tasa = get_latest_rate(db)
    tasa_usd = Decimal(str(tasa.tasa_usd_bcv))

    resolved_items, subtotal_usd, costo_total_usd = _consume_inventory_items(db, datos.items)
    monto_esperado_ves = q2(subtotal_usd * tasa_usd)

    if datos.monto_recibido_nativo is not None:
        monto_recibido = q2(datos.monto_recibido_nativo)
    else:
        monto_recibido = subtotal_usd if cuenta.moneda == "USD" else monto_esperado_ves

    ingreso_usd = native_to_usd(monto_recibido, cuenta.moneda, tasa_usd)
    imp_cap, imp_gan = compute_capital_first_split(ingreso_usd, costo_total_usd, ZERO, es_abono_parcial=False)

    resumen_texto = " | ".join(
        f"{it['cantidad']}x {it['descripcion']} (${it['subtotal_usd']:.2f})" for it in resolved_items
    )
    numero_recibo = f"REC-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}-{secrets.token_hex(2).upper()}"

    venta = models.VentaContado(
        numero_recibo=numero_recibo,
        cliente_nombre=datos.cliente_nombre.strip() if datos.cliente_nombre else None,
        id_cuenta_destino=cuenta.id,
        id_pago_movil=datos.id_pago_movil,
        subtotal_usd=subtotal_usd,
        costo_total_usd=costo_total_usd,
        tasa_usd_bcv=tasa_usd,
        monto_esperado_ves=monto_esperado_ves,
        monto_recibido_nativo=monto_recibido,
        moneda_recibida=cuenta.moneda,
        ingreso_usd_equivalente=ingreso_usd,
        impacto_capital_usd=imp_cap,
        impacto_ganancia_usd=imp_gan,
        referencia_pago=datos.referencia_pago,
        resumen_items=resumen_texto,
    )
    db.add(venta)
    db.flush()

    cuenta.saldo_actual = q2(Decimal(str(cuenta.saldo_actual)) + monto_recibido)

    asiento = models.TransaccionLibroDiario(
        tipo_movimiento="venta_contado",
        id_cuenta_destino=cuenta.id,
        id_venta_contado=venta.id,
        moneda_operacion=cuenta.moneda,
        monto_moneda_cuenta=monto_recibido,
        tasa_bcv_aplicada=tasa_usd,
        monto_usd_equivalente=ingreso_usd,
        impacto_capital=imp_cap,
        impacto_ganancia=imp_gan,
        concepto=f"Venta {numero_recibo} ({cuenta.nombre}): {resumen_texto[:140]}",
        referencia_pago=datos.referencia_pago,
    )
    db.add(asiento)
    db.commit()
    db.refresh(venta)
    return venta, resolved_items


def agregar_a_fiado_vecino(db: Session, datos: schemas.FiadoAgregarRequest) -> models.CuentaVecino:
    if datos.es_cliente_eventual:
        vecino = get_or_create_eventual_vecino(db)
        etiqueta = (
            datos.cliente_eventual_nombre.strip()
            if datos.cliente_eventual_nombre and datos.cliente_eventual_nombre.strip()
            else "Cliente eventual"
        )
    else:
        vecino = db.query(models.Vecino).filter_by(id=datos.id_vecino).first()
        if not vecino or vecino.notas == EVENTUAL_VECINO_MARKER:
            raise HTTPException(status_code=404, detail="Vecino no encontrado.")
        etiqueta = None

    resolved_items, subtotal_add, costo_add = _consume_inventory_items(db, datos.items)

    if datos.es_cliente_eventual:
        # Cada venta rápida / cliente eventual genera su propia cuenta pendiente independiente
        cuenta_abierta = models.CuentaVecino(
            id_vecino=vecino.id,
            etiqueta_cliente=etiqueta,
            estado="abierta",
            subtotal_usd=ZERO,
            costo_total_usd=ZERO,
            capital_recuperado_usd=ZERO,
            saldo_pendiente_usd=ZERO,
        )
        db.add(cuenta_abierta)
        db.flush()
    else:
        cuenta_abierta = (
            db.query(models.CuentaVecino)
            .filter_by(id_vecino=vecino.id, estado="abierta")
            .with_for_update()
            .first()
        )
        if not cuenta_abierta:
            cuenta_abierta = models.CuentaVecino(
                id_vecino=vecino.id,
                etiqueta_cliente=None,
                estado="abierta",
                subtotal_usd=ZERO,
                costo_total_usd=ZERO,
                capital_recuperado_usd=ZERO,
                saldo_pendiente_usd=ZERO,
            )
            db.add(cuenta_abierta)
            db.flush()

    for it in resolved_items:
        db.add(
            models.DetalleCuentaVecino(
                id_cuenta_vecino=cuenta_abierta.id,
                id_sabor_variante=it["id_sabor_variante"],
                descripcion_item=it["descripcion"],
                cantidad=it["cantidad"],
                costo_unitario_usd=it["costo_unitario_usd"],
                precio_unitario_usd=it["precio_unitario_usd"],
                subtotal_usd=it["subtotal_usd"],
            )
        )

    delivery_usd = (
        q2(datos.delivery_usd)
        if datos.delivery_usd is not None and Decimal(str(datos.delivery_usd)) > ZERO
        else ZERO
    )
    if delivery_usd > ZERO:
        db.add(
            models.DetalleCuentaVecino(
                id_cuenta_vecino=cuenta_abierta.id,
                id_sabor_variante=None,
                descripcion_item="🛵 Delivery",
                cantidad=1,
                costo_unitario_usd=ZERO,
                precio_unitario_usd=delivery_usd,
                subtotal_usd=delivery_usd,
            )
        )
        subtotal_add = q2(subtotal_add + delivery_usd)

    cuenta_abierta.subtotal_usd = q2(Decimal(str(cuenta_abierta.subtotal_usd)) + subtotal_add)
    cuenta_abierta.costo_total_usd = q2(Decimal(str(cuenta_abierta.costo_total_usd)) + costo_add)
    cuenta_abierta.saldo_pendiente_usd = q2(Decimal(str(cuenta_abierta.saldo_pendiente_usd)) + subtotal_add)

    db.commit()
    db.refresh(cuenta_abierta)
    return cuenta_abierta


def registrar_consumo_propio(
    db: Session,
    datos: schemas.ConsumoPropioRequest,
) -> schemas.ConsumoPropioResponse:
    """
    Registra un regalo o consumo propio descontando stock físico inmediato y
    trasladando su costo exacto de Ganancia -> Capital (sin mover billeteras reales),
    de modo que el Capital de Trabajo nunca se pierda por consumir inventario.
    """
    tasa = get_latest_rate(db)
    tasa_usd = Decimal(str(tasa.tasa_usd_bcv))

    resolved_items, _subtotal_venta, costo_total_usd = _consume_inventory_items(db, datos.items)
    resumen_texto = " | ".join(f"{it['cantidad']}x {it['descripcion']}" for it in resolved_items)
    motivo_clean = datos.motivo.strip() if datos.motivo and datos.motivo.strip() else None

    if motivo_clean:
        concepto = f"Regalo / Consumo propio ({motivo_clean}): {resumen_texto}"[:255]
    else:
        concepto = f"Regalo / Consumo propio: {resumen_texto}"[:255]

    imp_cap = costo_total_usd
    imp_gan = ZERO if costo_total_usd == ZERO else -costo_total_usd

    asiento = models.TransaccionLibroDiario(
        tipo_movimiento="consumo_propio",
        moneda_operacion="USD",
        monto_moneda_cuenta=costo_total_usd,
        tasa_bcv_aplicada=tasa_usd,
        monto_usd_equivalente=costo_total_usd,
        impacto_capital=imp_cap,
        impacto_ganancia=imp_gan,
        concepto=concepto,
        notas=motivo_clean,
    )
    db.add(asiento)
    db.commit()
    db.refresh(asiento)

    return schemas.ConsumoPropioResponse(
        message=(
            f"Regalo / consumo registrado (stock descontado; Ganancia -${costo_total_usd:.2f} → Capital +${costo_total_usd:.2f})."
            if costo_total_usd > ZERO
            else "Regalo / consumo registrado (stock descontado; producto de costo $0.00)."
        ),
        id_transaccion=asiento.id,
        costo_total_usd=float(costo_total_usd),
        impacto_capital_usd=float(imp_cap),
        impacto_ganancia_usd=float(imp_gan),
        resumen_items=resumen_texto,
    )


def pagar_cuenta_vecino(
    db: Session,
    id_cuenta_vecino: int,
    datos: schemas.PagarFiadoRequest,
) -> schemas.PagarFiadoResponse:
    cuenta_vecino = (
        db.query(models.CuentaVecino)
        .options(joinedload(models.CuentaVecino.vecino))
        .filter_by(id=id_cuenta_vecino)
        .with_for_update(of=models.CuentaVecino)
        .first()
    )
    if not cuenta_vecino:
        raise HTTPException(status_code=404, detail="Cuenta de vecino no encontrada.")
    if cuenta_vecino.estado != "abierta":
        raise HTTPException(status_code=400, detail="Esta cuenta ya fue saldada.")

    wallet_ids = sorted({linea.id_cuenta_destino for linea in datos.pagos})
    billeteras_rows = (
        db.query(models.CuentaFinanciera)
        .filter(models.CuentaFinanciera.id.in_(wallet_ids), models.CuentaFinanciera.activa.is_(True))
        .order_by(models.CuentaFinanciera.id.asc())
        .with_for_update()
        .all()
    )
    billeteras_map = {b.id: b for b in billeteras_rows}
    for linea in datos.pagos:
        if linea.id_cuenta_destino not in billeteras_map:
            raise HTTPException(
                status_code=404,
                detail=f"Billetera receptora #{linea.id_cuenta_destino} no encontrada.",
            )

    tasa = get_latest_rate(db)
    tasa_usd = Decimal(str(tasa.tasa_usd_bcv))

    lineas_calc = []
    ingreso_usd_total = ZERO
    for linea in datos.pagos:
        billetera = billeteras_map[linea.id_cuenta_destino]
        monto_nativo = q2(linea.monto_recibido_nativo)
        ingreso_usd_linea = native_to_usd(monto_nativo, billetera.moneda, tasa_usd)
        ingreso_usd_total = q2(ingreso_usd_total + ingreso_usd_linea)
        lineas_calc.append(
            {
                "billetera": billetera,
                "monto_nativo": monto_nativo,
                "ingreso_usd": ingreso_usd_linea,
                "referencia_pago": linea.referencia_pago.strip() if linea.referencia_pago and linea.referencia_pago.strip() else None,
            }
        )

    imp_cap_total, imp_gan_total = compute_capital_first_split(
        ingreso_usd=ingreso_usd_total,
        costo_total_usd=Decimal(str(cuenta_vecino.costo_total_usd)),
        capital_ya_recuperado_usd=Decimal(str(cuenta_vecino.capital_recuperado_usd)),
        es_abono_parcial=datos.es_abono_parcial,
    )

    cuenta_vecino.capital_recuperado_usd = q2(Decimal(str(cuenta_vecino.capital_recuperado_usd)) + imp_cap_total)

    if datos.es_abono_parcial:
        nuevo_saldo = max(ZERO, q2(Decimal(str(cuenta_vecino.saldo_pendiente_usd)) - ingreso_usd_total))
        cuenta_vecino.saldo_pendiente_usd = nuevo_saldo
        if nuevo_saldo <= Decimal("0.01"):
            cuenta_vecino.saldo_pendiente_usd = ZERO
            cuenta_vecino.estado = "pagada"
            cuenta_vecino.cerrada_en = datetime.now(timezone.utc)
    else:
        cuenta_vecino.saldo_pendiente_usd = ZERO
        cuenta_vecino.estado = "pagada"
        cuenta_vecino.cerrada_en = datetime.now(timezone.utc)

    nombre_cliente = (
        cuenta_vecino.etiqueta_cliente
        or (cuenta_vecino.vecino.nombre if cuenta_vecino.vecino else f"Vecino #{cuenta_vecino.id_vecino}")
    )
    accion = "Abono fiado" if datos.es_abono_parcial and cuenta_vecino.estado == "abierta" else "Liquidación fiado"
    es_mixto = len(lineas_calc) > 1

    capital_restante_a_asignar = imp_cap_total
    pagos_resp: List[schemas.PagoLineaResponse] = []

    for idx, item in enumerate(lineas_calc, start=1):
        billetera = item["billetera"]
        monto_nativo = item["monto_nativo"]
        ingreso_linea = item["ingreso_usd"]

        cap_linea = min(ingreso_linea, capital_restante_a_asignar)
        gan_linea = q2(ingreso_linea - cap_linea)
        capital_restante_a_asignar = q2(capital_restante_a_asignar - cap_linea)

        billetera.saldo_actual = q2(Decimal(str(billetera.saldo_actual)) + monto_nativo)

        concepto = (
            f"{accion} mixto ({idx}/{len(lineas_calc)}) {nombre_cliente} ({billetera.nombre})"
            if es_mixto
            else f"{accion} {nombre_cliente} ({billetera.nombre})"
        )

        db.add(
            models.TransaccionLibroDiario(
                tipo_movimiento="pago_fiado",
                id_cuenta_destino=billetera.id,
                id_cuenta_vecino=cuenta_vecino.id,
                moneda_operacion=billetera.moneda,
                monto_moneda_cuenta=monto_nativo,
                tasa_bcv_aplicada=tasa_usd,
                monto_usd_equivalente=ingreso_linea,
                impacto_capital=cap_linea,
                impacto_ganancia=gan_linea,
                concepto=concepto,
                referencia_pago=item["referencia_pago"],
                notas=datos.notas,
            )
        )

        pagos_resp.append(
            schemas.PagoLineaResponse(
                id_cuenta_destino=billetera.id,
                cuenta_nombre=billetera.nombre,
                moneda_recibida=billetera.moneda,
                monto_recibido_nativo=float(monto_nativo),
                ingreso_usd_equivalente=float(ingreso_linea),
                impacto_capital_usd=float(cap_linea),
                impacto_ganancia_usd=float(gan_linea),
                referencia_pago=item["referencia_pago"],
            )
        )

    db.commit()

    monedas = {p.moneda_recibida for p in pagos_resp}
    if len(monedas) == 1:
        moneda_resumen = next(iter(monedas))
        monto_nativo_resumen = float(q2(sum(Decimal(str(p.monto_recibido_nativo)) for p in pagos_resp)))
    else:
        moneda_resumen = "MIXTO"
        monto_nativo_resumen = float(ingreso_usd_total)

    if es_mixto:
        detalle_str = " + ".join(f"{p.monto_recibido_nativo:.2f} {p.moneda_recibida}" for p in pagos_resp)
        msg = f"{accion} mixto registrado ({detalle_str} ≈ ${ingreso_usd_total:.2f})."
    else:
        p0 = pagos_resp[0]
        msg = f"{accion} registrado ({p0.monto_recibido_nativo:.2f} {p0.moneda_recibida} ≈ ${ingreso_usd_total:.2f})."

    return schemas.PagarFiadoResponse(
        message=msg,
        estado_cuenta=cuenta_vecino.estado,
        saldo_pendiente_usd=float(cuenta_vecino.saldo_pendiente_usd),
        monto_recibido_nativo=monto_nativo_resumen,
        moneda_recibida=moneda_resumen,
        ingreso_usd_equivalente=float(ingreso_usd_total),
        impacto_capital_usd=float(imp_cap_total),
        impacto_ganancia_usd=float(imp_gan_total),
        pagos=pagos_resp,
    )


def _calcular_saldos_liquidos_actuales(db: Session, tasa_usd: Decimal) -> Tuple[Decimal, Decimal]:
    """Calcula (capital_liquido_usd, ganancia_liquida_usd) disponibles antes de registrar una salida."""
    cuentas = db.query(models.CuentaFinanciera).filter_by(activa=True).all()
    liquidez_total_usd = q2(
        sum(native_to_usd(q2(c.saldo_actual), c.moneda, tasa_usd) for c in cuentas)
    )
    cap_nom = q2(db.query(func.coalesce(func.sum(models.TransaccionLibroDiario.impacto_capital), 0)).scalar() or 0)
    capital_base = max(ZERO, cap_nom)
    capital_liquido_usd = min(capital_base, liquidez_total_usd)
    ganancia_liquida_usd = max(ZERO, q2(liquidez_total_usd - capital_liquido_usd))
    return capital_liquido_usd, ganancia_liquida_usd


def calcular_impacto_salida_con_desborde(
    db: Session,
    usd_eq: Decimal,
    origen_preferido: str,
    tasa_usd: Decimal,
) -> Tuple[Decimal, Decimal, Decimal]:
    """
    Descuenta `usd_eq` primero del fondo preferido ('capital' o 'ganancia').
    Si el monto excede lo disponible en ese fondo, el excedente se descuenta
    automáticamente del otro fondo para reflejar con exactitud de dónde salió el dinero.
    Retorna (impacto_capital, impacto_ganancia, monto_desborde_usd).
    """
    cap_disp, gan_disp = _calcular_saldos_liquidos_actuales(db, tasa_usd)
    monto = q2(usd_eq)

    if origen_preferido == "ganancia":
        desde_gan = min(monto, gan_disp)
        desborde = q2(monto - desde_gan)
        imp_gan = ZERO if desde_gan == ZERO else -desde_gan
        imp_cap = ZERO if desborde == ZERO else -desborde
        return imp_cap, imp_gan, desborde

    desde_cap = min(monto, cap_disp)
    desborde = q2(monto - desde_cap)
    imp_cap = ZERO if desde_cap == ZERO else -desde_cap
    imp_gan = ZERO if desborde == ZERO else -desborde
    return imp_cap, imp_gan, desborde


def registrar_movimiento_tesoreria(db: Session, datos: schemas.MovimientoTesoreriaCreate) -> dict:
    tasa = get_latest_rate(db)
    tasa_usd = Decimal(str(tasa.tasa_usd_bcv))
    monto = q2(datos.monto)

    if datos.tipo_movimiento in ("reinversion_ganancia", "capital_a_ganancia"):
        es_reinv = datos.tipo_movimiento == "reinversion_ganancia"
        imp_cap = monto if es_reinv else -monto
        imp_gan = -monto if es_reinv else monto
        asiento = models.TransaccionLibroDiario(
            tipo_movimiento=datos.tipo_movimiento,
            moneda_operacion="USD",
            monto_moneda_cuenta=monto,
            tasa_bcv_aplicada=tasa_usd,
            monto_usd_equivalente=monto,
            impacto_capital=imp_cap,
            impacto_ganancia=imp_gan,
            concepto=datos.concepto,
            referencia_pago=datos.referencia_pago,
            notas=datos.notas,
        )
        db.add(asiento)
        db.commit()
        db.refresh(asiento)
        msg = (
            f"Reinversión de ${monto:.2f} (Ganancia → Capital) registrada."
            if es_reinv
            else f"Reclasificación de ${monto:.2f} (Capital → Ganancia) registrada."
        )
        return {"message": msg, "id_transaccion": asiento.id}

    if datos.tipo_movimiento in ("retiro_ganancia", "retiro_capital", "gasto_operativo"):
        if not datos.id_cuenta_origen:
            raise HTTPException(status_code=400, detail="Selecciona la billetera de origen.")
        cuenta = db.query(models.CuentaFinanciera).filter_by(id=datos.id_cuenta_origen).with_for_update().first()
        if not cuenta or not cuenta.activa:
            raise HTTPException(status_code=404, detail="Billetera origen no encontrada.")

        comision = (
            q2(datos.monto_comision)
            if datos.monto_comision is not None and Decimal(str(datos.monto_comision)) > ZERO
            else ZERO
        )
        monto_total = q2(monto + comision)

        if Decimal(str(cuenta.saldo_actual)) < monto_total:
            raise HTTPException(status_code=400, detail=f"Saldo insuficiente en {cuenta.nombre}.")

        usd_eq = native_to_usd(monto_total, cuenta.moneda, tasa_usd)
        origen_pref = (
            "ganancia"
            if (
                datos.tipo_movimiento == "retiro_ganancia"
                or (datos.tipo_movimiento == "gasto_operativo" and datos.afecta_a == "ganancia")
            )
            else "capital"
        )
        # Calcular desborde ANTES de mutar el saldo de la billetera
        imp_cap, imp_gan, desborde_usd = calcular_impacto_salida_con_desborde(db, usd_eq, origen_pref, tasa_usd)

        cuenta.saldo_actual = q2(Decimal(str(cuenta.saldo_actual)) - monto_total)

        sufijos = []
        if comision > ZERO:
            sufijos.append(f"{monto:.2f} + {comision:.2f} com. = {monto_total:.2f} {cuenta.moneda}")
        if desborde_usd > ZERO:
            if origen_pref == "ganancia":
                sufijos.append(f"Gan -${abs(imp_gan):.2f} + desborde Cap -${abs(imp_cap):.2f}")
            else:
                sufijos.append(f"Cap -${abs(imp_cap):.2f} + desborde Gan -${abs(imp_gan):.2f}")

        concepto_final = (
            f"{datos.concepto} ({' | '.join(sufijos)})"[:255]
            if sufijos
            else datos.concepto
        )

        asiento = models.TransaccionLibroDiario(
            tipo_movimiento=datos.tipo_movimiento,
            id_cuenta_origen=cuenta.id,
            moneda_operacion=cuenta.moneda,
            monto_moneda_cuenta=monto_total,
            tasa_bcv_aplicada=tasa_usd,
            monto_usd_equivalente=usd_eq,
            impacto_capital=imp_cap,
            impacto_ganancia=imp_gan,
            concepto=concepto_final,
            referencia_pago=datos.referencia_pago,
            notas=datos.notas,
        )
        db.add(asiento)
        db.commit()
        db.refresh(asiento)

        if desborde_usd > ZERO:
            msg_out = (
                f"Retiro registrado con desborde automático: "
                f"Gan -${abs(imp_gan):.2f} y Cap -${abs(imp_cap):.2f}."
            )
        elif comision > ZERO:
            msg_out = f"Operación registrada ({monto:.2f} + {comision:.2f} com. = {monto_total:.2f} {cuenta.moneda})."
        else:
            msg_out = "Operación registrada en el Libro Diario."

        return {
            "message": msg_out,
            "id_transaccion": asiento.id,
            "monto_total_moneda_cuenta": float(monto_total),
            "impacto_capital_usd": float(imp_cap),
            "impacto_ganancia_usd": float(imp_gan),
            "desborde_usd": float(desborde_usd),
        }

    if datos.tipo_movimiento in ("inyeccion_capital", "inyeccion_ganancia"):
        if not datos.id_cuenta_destino:
            raise HTTPException(status_code=400, detail="Selecciona la billetera destino.")
        cuenta = db.query(models.CuentaFinanciera).filter_by(id=datos.id_cuenta_destino).with_for_update().first()
        if not cuenta or not cuenta.activa:
            raise HTTPException(status_code=404, detail="Billetera destino no encontrada.")

        cuenta.saldo_actual = q2(Decimal(str(cuenta.saldo_actual)) + monto)
        usd_eq = native_to_usd(monto, cuenta.moneda, tasa_usd)
        es_cap = datos.tipo_movimiento == "inyeccion_capital"

        asiento = models.TransaccionLibroDiario(
            tipo_movimiento=datos.tipo_movimiento,
            id_cuenta_destino=cuenta.id,
            moneda_operacion=cuenta.moneda,
            monto_moneda_cuenta=monto,
            tasa_bcv_aplicada=tasa_usd,
            monto_usd_equivalente=usd_eq,
            impacto_capital=usd_eq if es_cap else ZERO,
            impacto_ganancia=ZERO if es_cap else usd_eq,
            concepto=datos.concepto,
            referencia_pago=datos.referencia_pago,
            notas=datos.notas,
        )
        db.add(asiento)
        db.commit()
        db.refresh(asiento)
        destino_txt = "capital" if es_cap else "ganancia"
        return {"message": f"Ingreso a {destino_txt} (+${usd_eq:.2f}) registrado.", "id_transaccion": asiento.id}

    if datos.tipo_movimiento == "transferencia_cuentas":
        if not datos.id_cuenta_origen or not datos.id_cuenta_destino:
            raise HTTPException(status_code=400, detail="Indica billetera origen y destino.")
        if datos.id_cuenta_origen == datos.id_cuenta_destino:
            raise HTTPException(status_code=400, detail="Origen y destino deben ser diferentes.")

        cuentas_tr = (
            db.query(models.CuentaFinanciera)
            .filter(models.CuentaFinanciera.id.in_(sorted([datos.id_cuenta_origen, datos.id_cuenta_destino])))
            .order_by(models.CuentaFinanciera.id.asc())
            .with_for_update()
            .all()
        )
        cuentas_map = {c.id: c for c in cuentas_tr}
        c_orig = cuentas_map.get(datos.id_cuenta_origen)
        c_dest = cuentas_map.get(datos.id_cuenta_destino)
        if not c_orig or not c_dest:
            raise HTTPException(status_code=404, detail="Billetera no encontrada.")
        if Decimal(str(c_orig.saldo_actual)) < monto:
            raise HTTPException(status_code=400, detail=f"Saldo insuficiente en {c_orig.nombre}.")

        if datos.monto_destino is not None:
            monto_dest = q2(datos.monto_destino)
        elif c_orig.moneda == c_dest.moneda:
            monto_dest = monto
        elif c_orig.moneda == "VES" and c_dest.moneda == "USD":
            monto_dest = native_to_usd(monto, "VES", tasa_usd)
        else:
            monto_dest = q2(monto * tasa_usd)

        c_orig.saldo_actual = q2(Decimal(str(c_orig.saldo_actual)) - monto)
        c_dest.saldo_actual = q2(Decimal(str(c_dest.saldo_actual)) + monto_dest)

        usd_salida = native_to_usd(monto, c_orig.moneda, tasa_usd)
        usd_entrada = native_to_usd(monto_dest, c_dest.moneda, tasa_usd)
        diff_usd = q2(usd_entrada - usd_salida)

        asiento = models.TransaccionLibroDiario(
            tipo_movimiento="transferencia_cuentas",
            id_cuenta_origen=c_orig.id,
            id_cuenta_destino=c_dest.id,
            moneda_operacion=c_orig.moneda,
            monto_moneda_cuenta=monto,
            tasa_bcv_aplicada=tasa_usd,
            monto_usd_equivalente=usd_entrada,
            impacto_capital=diff_usd if abs(diff_usd) >= Decimal("0.01") else ZERO,
            impacto_ganancia=ZERO,
            concepto=f"{datos.concepto} ({c_orig.nombre} → {c_dest.nombre}: {monto:.2f} {c_orig.moneda} → {monto_dest:.2f} {c_dest.moneda})",
            referencia_pago=datos.referencia_pago,
            notas=datos.notas,
        )
        db.add(asiento)
        db.commit()
        db.refresh(asiento)
        return {"message": "Transferencia entre billeteras registrada.", "id_transaccion": asiento.id}

    raise HTTPException(status_code=400, detail="Tipo de movimiento inválido.")


def _as_utc(dt: datetime | None) -> datetime:
    if dt is None:
        return datetime.now(timezone.utc)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _calcular_efecto_cambiario_diario(
    db: Session,
    tasa_actual: models.TasaCambio,
    cuentas: List[models.CuentaFinanciera],
) -> Tuple[Decimal, Decimal | None]:
    """
    Calcula únicamente el efecto cambiario diario (tasa BCV del día anterior → tasa BCV actual)
    sobre los Bolívares que ya se mantenían antes del cambio de tasa de hoy.
    """
    tasa_hoy_usd = Decimal(str(tasa_actual.tasa_usd_bcv))
    hoy = today_caracas()
    inicio_hoy_utc = datetime(hoy.year, hoy.month, hoy.day, tzinfo=CARACAS_TZ).astimezone(timezone.utc)

    tasas_reales = (
        db.query(models.TasaCambio)
        .filter(~models.TasaCambio.fuente.in_(["semilla_inicial", "inicial"]))
        .order_by(models.TasaCambio.id.desc())
        .limit(60)
        .all()
    )
    if not tasas_reales:
        return ZERO, None

    tasas_antes_de_hoy = [r for r in tasas_reales if _as_utc(r.creado_en) < inicio_hoy_utc]
    tasa_anterior_row = tasas_antes_de_hoy[0] if tasas_antes_de_hoy else None

    if tasa_anterior_row is not None:
        tasa_ant_usd = Decimal(str(tasa_anterior_row.tasa_usd_bcv))
        if tasa_ant_usd == tasa_hoy_usd:
            return ZERO, tasa_ant_usd
        # Primer instante de hoy en que cambió la tasa respecto al cierre del día anterior
        cambios_hoy = [
            r
            for r in tasas_reales
            if _as_utc(r.creado_en) >= inicio_hoy_utc and Decimal(str(r.tasa_usd_bcv)) != tasa_ant_usd
        ]
        cutoff_utc = min(_as_utc(r.creado_en) for r in cambios_hoy) if cambios_hoy else _as_utc(tasa_actual.creado_en)
    else:
        # Mismo primer día de uso: solo si hubo una tasa real distinta anterior a la actual
        prev_hoy = next(
            (r for r in tasas_reales if r.id < tasa_actual.id and Decimal(str(r.tasa_usd_bcv)) != tasa_hoy_usd),
            None,
        )
        if not prev_hoy:
            return ZERO, None
        tasa_ant_usd = Decimal(str(prev_hoy.tasa_usd_bcv))
        cutoff_utc = _as_utc(tasa_actual.creado_en)

    ves_wallet_ids = {c.id for c in cuentas if c.moneda == "VES"}
    saldo_ves_actual = q2(sum(Decimal(str(c.saldo_actual)) for c in cuentas if c.moneda == "VES"))

    # Reconstruir los Bs. que ya existían antes del cambio de tasa de hoy (restando flujos ya operados a la tasa nueva)
    txs_recientes = (
        db.query(models.TransaccionLibroDiario)
        .order_by(models.TransaccionLibroDiario.id.desc())
        .limit(500)
        .all()
    )
    saldo_ves_base = saldo_ves_actual
    for tx in txs_recientes:
        tx_utc = _as_utc(tx.fecha)
        if tx_utc < cutoff_utc:
            continue
        tasa_tx = Decimal(str(tx.tasa_bcv_aplicada))
        if tasa_tx == tasa_ant_usd:
            continue

        orig_ves = tx.id_cuenta_origen in ves_wallet_ids
        dest_ves = tx.id_cuenta_destino in ves_wallet_ids
        monto_tx = q2(tx.monto_moneda_cuenta)

        if dest_ves and not orig_ves:
            if tx.tipo_movimiento == "transferencia_cuentas" and tx.moneda_operacion == "USD":
                ves_agregado = q2(Decimal(str(tx.monto_usd_equivalente)) * tasa_tx)
                saldo_ves_base = q2(saldo_ves_base - ves_agregado)
            else:
                saldo_ves_base = q2(saldo_ves_base - monto_tx)
        elif orig_ves and not dest_ves:
            saldo_ves_base = q2(saldo_ves_base + monto_tx)

    saldo_ves_base = max(ZERO, saldo_ves_base)
    if saldo_ves_base <= ZERO:
        return ZERO, tasa_ant_usd

    usd_ayer = native_to_usd(saldo_ves_base, "VES", tasa_ant_usd)
    usd_hoy = native_to_usd(saldo_ves_base, "VES", tasa_hoy_usd)
    return q2(usd_hoy - usd_ayer), tasa_ant_usd


def calcular_balance_tesoreria(db: Session) -> schemas.BalanceTesoreriaResponse:
    tasa = get_latest_rate(db)
    tasa_usd = Decimal(str(tasa.tasa_usd_bcv))
    tasa_eur = Decimal(str(tasa.tasa_eur_bcv))
    tasa_usdt = Decimal(str(tasa.tasa_usdt)) if tasa.tasa_usdt else None

    cuentas = db.query(models.CuentaFinanciera).filter_by(activa=True).order_by(models.CuentaFinanciera.id.asc()).all()

    liquidez_total_usd = ZERO
    cuentas_resp = []
    for c in cuentas:
        saldo = q2(c.saldo_actual)
        eq_usd = native_to_usd(saldo, c.moneda, tasa_usd)
        liquidez_total_usd += eq_usd
        cuentas_resp.append(
            schemas.CuentaFinancieraResponse(
                id=c.id,
                nombre=c.nombre,
                tipo=c.tipo,
                moneda=c.moneda,
                saldo_actual=float(saldo),
                equivalente_usd=float(eq_usd),
                activa=c.activa,
            )
        )

    liquidez_total_usd = q2(liquidez_total_usd)
    liquidez_total_ves = q2(liquidez_total_usd * tasa_usd)
    liquidez_total_eur = q2(liquidez_total_ves / tasa_eur) if tasa_eur > 0 else ZERO
    liquidez_total_usdt = q2(liquidez_total_ves / tasa_usdt) if (tasa_usdt and tasa_usdt > 0) else None

    cap_nom = q2(db.query(func.coalesce(func.sum(models.TransaccionLibroDiario.impacto_capital), 0)).scalar() or 0)
    gan_nom = q2(db.query(func.coalesce(func.sum(models.TransaccionLibroDiario.impacto_ganancia), 0)).scalar() or 0)

    # Regla Capital-First: ante devaluación del Bs., el capital líquido se protege primero
    capital_base = max(ZERO, cap_nom)
    capital_liquido_usd = min(capital_base, liquidez_total_usd)
    ganancia_liquida_usd = max(ZERO, q2(liquidez_total_usd - capital_liquido_usd))
    ajuste_cambiario_usd, tasa_ant_usd = _calcular_efecto_cambiario_diario(db, tasa, cuentas)

    inv_rows = (
        db.query(
            func.coalesce(func.sum(models.SaborVariante.stock_actual * models.Producto.costo_unitario_usd), 0),
            func.coalesce(func.sum(models.SaborVariante.stock_actual * models.Producto.precio_venta_usd), 0),
        )
        .join(models.Producto, models.SaborVariante.id_producto == models.Producto.id)
        .filter(models.SaborVariante.activo.is_(True), models.Producto.activo.is_(True))
        .first()
    )
    valor_costo_inv = q2(inv_rows[0] or 0) if inv_rows else ZERO
    valor_venta_inv = q2(inv_rows[1] or 0) if inv_rows else ZERO

    fiados_usd = q2(
        db.query(func.coalesce(func.sum(models.CuentaVecino.saldo_pendiente_usd), 0))
        .filter(models.CuentaVecino.estado == "abierta")
        .scalar()
        or 0
    )
    fiados_ves = q2(fiados_usd * tasa_usd)
    patrimonio_real = q2(liquidez_total_usd + valor_costo_inv + fiados_usd)

    return schemas.BalanceTesoreriaResponse(
        tasa_usd_bcv=float(tasa_usd),
        tasa_eur_bcv=float(tasa_eur),
        tasa_usdt=float(tasa_usdt) if tasa_usdt else None,
        fecha_valor_bcv=tasa.fecha_valor_bcv,
        liquidez_total_usd=float(liquidez_total_usd),
        liquidez_total_ves=float(liquidez_total_ves),
        liquidez_total_eur=float(liquidez_total_eur),
        liquidez_total_usdt=float(liquidez_total_usdt) if liquidez_total_usdt is not None else None,
        capital_liquido_usd=float(capital_liquido_usd),
        ganancia_liquida_usd=float(ganancia_liquida_usd),
        capital_nominal_usd=float(cap_nom),
        ganancia_nominal_usd=float(gan_nom),
        ajuste_cambiario_usd=float(ajuste_cambiario_usd),
        tasa_usd_bcv_anterior=float(tasa_ant_usd) if tasa_ant_usd is not None else None,
        valor_costo_inventario_usd=float(valor_costo_inv),
        valor_venta_inventario_usd=float(valor_venta_inv),
        fiados_por_cobrar_usd=float(fiados_usd),
        fiados_por_cobrar_ves=float(fiados_ves),
        patrimonio_real_costo_usd=float(patrimonio_real),
        cuentas=cuentas_resp,
    )
