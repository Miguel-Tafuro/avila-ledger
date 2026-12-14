from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import List, Tuple

from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from .. import models, schemas
from .rates import get_latest_rate

ZERO = Decimal("0.00")
CENT = Decimal("0.01")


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
            .with_for_update()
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
    cuenta = db.query(models.CuentaFinanciera).filter_by(id_cuenta=datos.id_cuenta_destino) if hasattr(models.CuentaFinanciera, "id_cuenta") else db.query(models.CuentaFinanciera).filter_by(id=datos.id_cuenta_destino)
    cuenta = cuenta.with_for_update().first()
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
    numero_recibo = f"REC-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}"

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
    vecino = db.query(models.Vecino).filter_by(id=datos.id_vecino).first()
    if not vecino:
        raise HTTPException(status_code=404, detail="Vecino no encontrado.")

    resolved_items, subtotal_add, costo_add = _consume_inventory_items(db, datos.items)

    cuenta_abierta = (
        db.query(models.CuentaVecino)
        .filter_by(id_vecino=vecino.id, estado="abierta")
        .with_for_update()
        .first()
    )
    if not cuenta_abierta:
        cuenta_abierta = models.CuentaVecino(
            id_vecino=vecino.id,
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

    cuenta_abierta.subtotal_usd = q2(Decimal(str(cuenta_abierta.subtotal_usd)) + subtotal_add)
    cuenta_abierta.costo_total_usd = q2(Decimal(str(cuenta_abierta.costo_total_usd)) + costo_add)
    cuenta_abierta.saldo_pendiente_usd = q2(Decimal(str(cuenta_abierta.saldo_pendiente_usd)) + subtotal_add)

    db.commit()
    db.refresh(cuenta_abierta)
    return cuenta_abierta


def pagar_cuenta_vecino(
    db: Session,
    id_cuenta_vecino: int,
    datos: schemas.PagarFiadoRequest,
) -> schemas.PagarFiadoResponse:
    cuenta_vecino = (
        db.query(models.CuentaVecino)
        .options(joinedload(models.CuentaVecino.vecino))
        .filter_by(id=id_cuenta_vecino)
        .with_for_update()
        .first()
    )
    if not cuenta_vecino:
        raise HTTPException(status_code=404, detail="Cuenta de vecino no encontrada.")
    if cuenta_vecino.estado != "abierta":
        raise HTTPException(status_code=400, detail="Esta cuenta ya fue saldada.")

    billetera = db.query(models.CuentaFinanciera).filter_by(id=datos.id_cuenta_destino).with_for_update().first()
    if not billetera or not billetera.activa:
        raise HTTPException(status_code=404, detail="Billetera receptora no encontrada.")

    tasa = get_latest_rate(db)
    tasa_usd = Decimal(str(tasa.tasa_usd_bcv))

    monto_recibido = q2(datos.monto_recibido_nativo)
    ingreso_usd = native_to_usd(monto_recibido, billetera.moneda, tasa_usd)

    imp_cap, imp_gan = compute_capital_first_split(
        ingreso_usd=ingreso_usd,
        costo_total_usd=Decimal(str(cuenta_vecino.costo_total_usd)),
        capital_ya_recuperado_usd=Decimal(str(cuenta_vecino.capital_recuperado_usd)),
        es_abono_parcial=datos.es_abono_parcial,
    )

    billetera.saldo_actual = q2(Decimal(str(billetera.saldo_actual)) + monto_recibido)
    cuenta_vecino.capital_recuperado_usd = q2(Decimal(str(cuenta_vecino.capital_recuperado_usd)) + imp_cap)

    if datos.es_abono_parcial:
        nuevo_saldo = max(ZERO, q2(Decimal(str(cuenta_vecino.saldo_pendiente_usd)) - ingreso_usd))
        cuenta_vecino.saldo_pendiente_usd = nuevo_saldo
        if nuevo_saldo <= Decimal("0.01"):
            cuenta_vecino.saldo_pendiente_usd = ZERO
            cuenta_vecino.estado = "pagada"
            cuenta_vecino.cerrada_en = datetime.now(timezone.utc)
    else:
        cuenta_vecino.saldo_pendiente_usd = ZERO
        cuenta_vecino.estado = "pagada"
        cuenta_vecino.cerrada_en = datetime.now(timezone.utc)

    nombre_vecino = cuenta_vecino.vecino.nombre if cuenta_vecino.vecino else f"Vecino #{cuenta_vecino.id_vecino}"
    accion = "Abono fiado" if datos.es_abono_parcial and cuenta_vecino.estado == "abierta" else "Liquidación fiado"

    asiento = models.TransaccionLibroDiario(
        tipo_movimiento="pago_fiado",
        id_cuenta_destino=billetera.id,
        id_cuenta_vecino=cuenta_vecino.id,
        moneda_operacion=billetera.moneda,
        monto_moneda_cuenta=monto_recibido,
        tasa_bcv_aplicada=tasa_usd,
        monto_usd_equivalente=ingreso_usd,
        impacto_capital=imp_cap,
        impacto_ganancia=imp_gan,
        concepto=f"{accion} {nombre_vecino} ({billetera.nombre})",
        referencia_pago=datos.referencia_pago,
        notas=datos.notas,
    )
    db.add(asiento)
    db.commit()

    return schemas.PagarFiadoResponse(
        message=f"{accion} registrado ({monto_recibido:.2f} {billetera.moneda} ≈ ${ingreso_usd:.2f}).",
        estado_cuenta=cuenta_vecino.estado,
        saldo_pendiente_usd=float(cuenta_vecino.saldo_pendiente_usd),
        monto_recibido_nativo=float(monto_recibido),
        moneda_recibida=billetera.moneda,
        ingreso_usd_equivalente=float(ingreso_usd),
        impacto_capital_usd=float(imp_cap),
        impacto_ganancia_usd=float(imp_gan),
    )


def registrar_movimiento_tesoreria(db: Session, datos: schemas.MovimientoTesoreriaCreate) -> dict:
    tasa = get_latest_rate(db)
    tasa_usd = Decimal(str(tasa.tasa_usd_bcv))
    monto = q2(datos.monto)

    if datos.tipo_movimiento == "reinversion_ganancia":
        asiento = models.TransaccionLibroDiario(
            tipo_movimiento="reinversion_ganancia",
            moneda_operacion="USD",
            monto_moneda_cuenta=monto,
            tasa_bcv_aplicada=tasa_usd,
            monto_usd_equivalente=monto,
            impacto_capital=monto,
            impacto_ganancia=-monto,
            concepto=datos.concepto,
            referencia_pago=datos.referencia_pago,
            notas=datos.notas,
        )
        db.add(asiento)
        db.commit()
        db.refresh(asiento)
        return {"message": f"Reinversión de ${monto:.2f} (Ganancia → Capital) registrada.", "id_transaccion": asiento.id}

    if datos.tipo_movimiento in ("retiro_ganancia", "retiro_capital", "gasto_operativo"):
        if not datos.id_cuenta_origen:
            raise HTTPException(status_code=400, detail="Selecciona la billetera de origen.")
        cuenta = db.query(models.CuentaFinanciera).filter_by(id=datos.id_cuenta_origen).with_for_update().first()
        if not cuenta or not cuenta.activa:
            raise HTTPException(status_code=404, detail="Billetera origen no encontrada.")
        if Decimal(str(cuenta.saldo_actual)) < monto:
            raise HTTPException(status_code=400, detail=f"Saldo insuficiente en {cuenta.nombre}.")

        cuenta.saldo_actual = q2(Decimal(str(cuenta.saldo_actual)) - monto)
        usd_eq = native_to_usd(monto, cuenta.moneda, tasa_usd)

        if datos.tipo_movimiento == "retiro_ganancia" or (
            datos.tipo_movimiento == "gasto_operativo" and datos.afecta_a == "ganancia"
        ):
            imp_cap, imp_gan = ZERO, -usd_eq
        else:
            imp_cap, imp_gan = -usd_eq, ZERO

        asiento = models.TransaccionLibroDiario(
            tipo_movimiento=datos.tipo_movimiento,
            id_cuenta_origen=cuenta.id,
            moneda_operacion=cuenta.moneda,
            monto_moneda_cuenta=monto,
            tasa_bcv_aplicada=tasa_usd,
            monto_usd_equivalente=usd_eq,
            impacto_capital=imp_cap,
            impacto_ganancia=imp_gan,
            concepto=datos.concepto,
            referencia_pago=datos.referencia_pago,
            notas=datos.notas,
        )
        db.add(asiento)
        db.commit()
        db.refresh(asiento)
        return {"message": "Operación registrada en el Libro Diario.", "id_transaccion": asiento.id}

    if datos.tipo_movimiento == "inyeccion_capital":
        if not datos.id_cuenta_destino:
            raise HTTPException(status_code=400, detail="Selecciona la billetera destino.")
        cuenta = db.query(models.CuentaFinanciera).filter_by(id=datos.id_cuenta_destino).with_for_update().first()
        if not cuenta or not cuenta.activa:
            raise HTTPException(status_code=404, detail="Billetera destino no encontrada.")

        cuenta.saldo_actual = q2(Decimal(str(cuenta.saldo_actual)) + monto)
        usd_eq = native_to_usd(monto, cuenta.moneda, tasa_usd)

        asiento = models.TransaccionLibroDiario(
            tipo_movimiento="inyeccion_capital",
            id_cuenta_destino=cuenta.id,
            moneda_operacion=cuenta.moneda,
            monto_moneda_cuenta=monto,
            tasa_bcv_aplicada=tasa_usd,
            monto_usd_equivalente=usd_eq,
            impacto_capital=usd_eq,
            impacto_ganancia=ZERO,
            concepto=datos.concepto,
            referencia_pago=datos.referencia_pago,
            notas=datos.notas,
        )
        db.add(asiento)
        db.commit()
        db.refresh(asiento)
        return {"message": f"Inyección de capital (+${usd_eq:.2f}) registrada.", "id_transaccion": asiento.id}

    if datos.tipo_movimiento == "transferencia_cuentas":
        if not datos.id_cuenta_origen or not datos.id_cuenta_destino:
            raise HTTPException(status_code=400, detail="Indica billetera origen y destino.")
        if datos.id_cuenta_origen == datos.id_cuenta_destino:
            raise HTTPException(status_code=400, detail="Origen y destino deben ser diferentes.")

        c_orig = db.query(models.CuentaFinanciera).filter_by(id=datos.id_cuenta_origen).with_for_update().first()
        c_dest = db.query(models.CuentaFinanciera).filter_by(id=datos.id_cuenta_destino).with_for_update().first()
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
    ajuste_cambiario_usd = q2(liquidez_total_usd - (cap_nom + gan_nom))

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
        valor_costo_inventario_usd=float(valor_costo_inv),
        valor_venta_inventario_usd=float(valor_venta_inv),
        fiados_por_cobrar_usd=float(fiados_usd),
        fiados_por_cobrar_ves=float(fiados_ves),
        patrimonio_real_costo_usd=float(patrimonio_real),
        cuentas=cuentas_resp,
    )
