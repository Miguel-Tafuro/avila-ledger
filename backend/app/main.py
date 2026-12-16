from contextlib import asynccontextmanager
from datetime import datetime, timezone
from decimal import Decimal
from typing import List, Optional

from fastapi import Depends, FastAPI, HTTPException, Query, Response, status
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import or_
from sqlalchemy.orm import Session, joinedload

from . import models, schemas
from .config import Settings, get_settings
from .database import Base, SessionLocal, engine, ensure_schema_migrations, get_db
from .seed import run_seed
from .services import accounting, auth, rates, whatsapp


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(bind=engine)
    ensure_schema_migrations(engine)
    db = SessionLocal()
    try:
        run_seed(db, get_settings())
    finally:
        db.close()
    yield


settings = get_settings()
app = FastAPI(
    title="Ávila Ledger API",
    version="1.2.0",
    description="API de Tesorería Capital-First, Tasas BCV/USDT, Inventario por Sabores, Facturero WhatsApp y Fiados.",
    lifespan=lifespan,
)

origins = [o.strip() for o in settings.cors_origins.split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins or ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# =============================================================================
# 1. HEALTH & MAGIC LINK AUTHENTICATION
# =============================================================================

@app.get("/api/health")
def health_check():
    return {"status": "ok", "app": "Ávila Ledger", "version": "1.2.0", "timestamp": datetime.now(timezone.utc)}


@app.post("/api/auth/magic-link", response_model=schemas.MagicLinkResponse)
def send_magic_link(
    datos: schemas.MagicLinkRequest,
    db: Session = Depends(get_db),
    cfg: Settings = Depends(get_settings),
):
    dev_link = auth.request_magic_link(datos.email, db, cfg)
    return schemas.MagicLinkResponse(
        message="Si el correo está autorizado, recibirás un Magic Link válido por 15 minutos.",
        dev_magic_link=dev_link,
    )


@app.get("/api/auth/verify", response_model=schemas.AuthSessionResponse)
def verify_magic_link(
    token: str = Query(..., min_length=10),
    response: Response = None,
    db: Session = Depends(get_db),
    cfg: Settings = Depends(get_settings),
):
    jwt_token = auth.verify_magic_link_token(token, db, cfg)
    auth.set_session_cookie(response, jwt_token, cfg)
    return schemas.AuthSessionResponse(
        authenticated=True,
        email=cfg.admin_email,
        negocio_nombre=cfg.negocio_nombre,
    )


@app.get("/api/auth/me", response_model=schemas.AuthSessionResponse)
def auth_me(
    admin_email: str = Depends(auth.get_current_admin),
    cfg: Settings = Depends(get_settings),
):
    return schemas.AuthSessionResponse(
        authenticated=True,
        email=admin_email,
        negocio_nombre=cfg.negocio_nombre,
    )


@app.post("/api/auth/logout")
def logout(response: Response):
    auth.clear_session_cookie(response)
    return {"message": "Sesión cerrada."}


# =============================================================================
# 2. EXCHANGE RATES (BCV USD, BCV EUR, LUNES & USDT)
# =============================================================================

@app.get("/api/admin/tasas/actual", response_model=schemas.TasaCambioResponse)
async def get_tasa_actual(
    auto_sync: bool = Query(default=True),
    db: Session = Depends(get_db),
    _admin: str = Depends(auth.get_current_admin),
):
    if auto_sync:
        return await rates.sync_rates_from_providers(db, force=False)
    return rates.get_latest_rate(db)


@app.post("/api/admin/tasas/sincronizar", response_model=schemas.TasaCambioResponse)
async def sincronizar_tasas(
    db: Session = Depends(get_db),
    _admin: str = Depends(auth.get_current_admin),
):
    return await rates.sync_rates_from_providers(db, force=True)


@app.put("/api/admin/tasas/manual", response_model=schemas.TasaCambioResponse)
def editar_tasa_manual(
    datos: schemas.TasaCambioManualUpdate,
    db: Session = Depends(get_db),
    _admin: str = Depends(auth.get_current_admin),
):
    nuevo = models.TasaCambio(
        fecha_valor_bcv=datos.fecha_valor_bcv or rates.today_caracas(),
        tasa_usd_bcv=datos.tasa_usd_bcv,
        tasa_eur_bcv=datos.tasa_eur_bcv,
        tasa_usdt=datos.tasa_usdt,
        fuente="ajuste_manual",
        es_manual=True,
    )
    db.add(nuevo)
    db.commit()
    db.refresh(nuevo)
    return nuevo


# =============================================================================
# 3. TREASURY & GENERAL LEDGER
# =============================================================================

@app.get("/api/admin/tesoreria/balance", response_model=schemas.BalanceTesoreriaResponse)
def get_balance_tesoreria(
    db: Session = Depends(get_db),
    _admin: str = Depends(auth.get_current_admin),
):
    return accounting.calcular_balance_tesoreria(db)


@app.get("/api/admin/tesoreria/movimientos", response_model=List[schemas.TransaccionLibroDiarioResponse])
def listar_movimientos_libro_diario(
    limite: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    _admin: str = Depends(auth.get_current_admin),
):
    rows = (
        db.query(models.TransaccionLibroDiario)
        .options(
            joinedload(models.TransaccionLibroDiario.cuenta_origen),
            joinedload(models.TransaccionLibroDiario.cuenta_destino),
        )
        .order_by(models.TransaccionLibroDiario.id.desc())
        .limit(limite)
        .all()
    )
    return [
        schemas.TransaccionLibroDiarioResponse(
            id=r.id,
            fecha=r.fecha,
            tipo_movimiento=r.tipo_movimiento,
            cuenta_origen=r.cuenta_origen.nombre if r.cuenta_origen else None,
            cuenta_destino=r.cuenta_destino.nombre if r.cuenta_destino else None,
            moneda_operacion=r.moneda_operacion,
            monto_moneda_cuenta=float(r.monto_moneda_cuenta),
            tasa_bcv_aplicada=float(r.tasa_bcv_aplicada),
            monto_usd_equivalente=float(r.monto_usd_equivalente),
            impacto_capital=float(r.impacto_capital),
            impacto_ganancia=float(r.impacto_ganancia),
            concepto=r.concepto,
            referencia_pago=r.referencia_pago,
            notas=r.notas,
        )
        for r in rows
    ]


@app.post("/api/admin/tesoreria/movimientos", status_code=status.HTTP_201_CREATED)
def crear_movimiento_tesoreria(
    datos: schemas.MovimientoTesoreriaCreate,
    db: Session = Depends(get_db),
    _admin: str = Depends(auth.get_current_admin),
):
    return accounting.registrar_movimiento_tesoreria(db, datos)


# =============================================================================
# 4. INVENTORY (PRODUCTS, FLAVORS & RESTOCKING)
# =============================================================================

@app.get("/api/admin/inventario/productos", response_model=List[schemas.ProductoResponse])
def listar_productos(
    incluir_inactivos: bool = Query(default=False),
    db: Session = Depends(get_db),
    _admin: str = Depends(auth.get_current_admin),
):
    q = db.query(models.Producto).options(joinedload(models.Producto.sabores))
    if not incluir_inactivos:
        q = q.filter(models.Producto.activo.is_(True))
    productos = q.order_by(models.Producto.orden_publicidad.asc(), models.Producto.id.asc()).all()
    if not incluir_inactivos:
        for p in productos:
            p.sabores = [s for s in p.sabores if s.activo]
    return productos


@app.post("/api/admin/inventario/productos", response_model=schemas.ProductoResponse, status_code=status.HTTP_201_CREATED)
def crear_producto(
    datos: schemas.ProductoCreate,
    db: Session = Depends(get_db),
    _admin: str = Depends(auth.get_current_admin),
):
    prod = models.Producto(
        categoria=datos.categoria,
        nombre=datos.nombre.strip(),
        emoji=datos.emoji.strip() or "📦",
        costo_unitario_usd=datos.costo_unitario_usd,
        precio_venta_usd=datos.precio_venta_usd,
        incluir_en_publicidad_ws=datos.incluir_en_publicidad_ws,
        formato_linea_unica=datos.formato_linea_unica,
        orden_publicidad=datos.orden_publicidad,
    )
    db.add(prod)
    db.flush()

    if datos.sabor_inicial_nombre and datos.sabor_inicial_nombre.strip():
        db.add(
            models.SaborVariante(
                id_producto=prod.id,
                nombre_sabor=datos.sabor_inicial_nombre.strip(),
                emoji=(datos.sabor_inicial_emoji or prod.emoji).strip(),
                stock_actual=datos.sabor_inicial_stock,
                incluir_en_publicidad_ws=datos.incluir_en_publicidad_ws,
            )
        )
    db.commit()
    db.refresh(prod)
    return prod


@app.put("/api/admin/inventario/productos/{id_producto}", response_model=schemas.ProductoResponse)
def actualizar_producto(
    id_producto: int,
    datos: schemas.ProductoUpdate,
    db: Session = Depends(get_db),
    _admin: str = Depends(auth.get_current_admin),
):
    prod = db.query(models.Producto).options(joinedload(models.Producto.sabores)).filter_by(id=id_producto).first()
    if not prod:
        raise HTTPException(status_code=404, detail="Producto no encontrado.")
    for field, val in datos.model_dump(exclude_unset=True).items():
        setattr(prod, field, val.strip() if isinstance(val, str) else val)
    db.commit()
    db.refresh(prod)
    prod.sabores = [s for s in prod.sabores if s.activo]
    return prod


@app.delete("/api/admin/inventario/productos/{id_producto}", status_code=status.HTTP_204_NO_CONTENT)
def eliminar_producto(
    id_producto: int,
    db: Session = Depends(get_db),
    _admin: str = Depends(auth.get_current_admin),
):
    prod = (
        db.query(models.Producto)
        .options(joinedload(models.Producto.sabores))
        .filter_by(id=id_producto, activo=True)
        .first()
    )
    if not prod:
        raise HTTPException(status_code=404, detail="Producto no encontrado.")
    prod.activo = False
    for sabor in prod.sabores:
        sabor.activo = False
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@app.post("/api/admin/inventario/sabores", response_model=schemas.SaborVarianteResponse, status_code=status.HTTP_201_CREATED)
def crear_sabor(
    datos: schemas.SaborVarianteCreate,
    db: Session = Depends(get_db),
    _admin: str = Depends(auth.get_current_admin),
):
    prod = db.query(models.Producto).filter_by(id=datos.id_producto, activo=True).first()
    if not prod:
        raise HTTPException(status_code=404, detail="Producto padre no encontrado.")
    sabor = models.SaborVariante(
        id_producto=prod.id,
        nombre_sabor=datos.nombre_sabor.strip(),
        emoji=datos.emoji.strip() or "✨",
        stock_actual=datos.stock_actual,
        incluir_en_publicidad_ws=datos.incluir_en_publicidad_ws,
    )
    db.add(sabor)
    db.commit()
    db.refresh(sabor)
    return sabor


@app.put("/api/admin/inventario/sabores/{id_sabor}", response_model=schemas.SaborVarianteResponse)
def actualizar_sabor(
    id_sabor: int,
    datos: schemas.SaborVarianteUpdate,
    db: Session = Depends(get_db),
    _admin: str = Depends(auth.get_current_admin),
):
    sabor = db.query(models.SaborVariante).filter_by(id=id_sabor).first()
    if not sabor:
        raise HTTPException(status_code=404, detail="Sabor no encontrado.")
    for field, val in datos.model_dump(exclude_unset=True).items():
        setattr(sabor, field, val.strip() if isinstance(val, str) else val)
    db.commit()
    db.refresh(sabor)
    return sabor


@app.delete("/api/admin/inventario/sabores/{id_sabor}", status_code=status.HTTP_204_NO_CONTENT)
def eliminar_sabor(
    id_sabor: int,
    db: Session = Depends(get_db),
    _admin: str = Depends(auth.get_current_admin),
):
    sabor = db.query(models.SaborVariante).filter_by(id=id_sabor, activo=True).first()
    if not sabor:
        raise HTTPException(status_code=404, detail="Sabor no encontrado.")
    sabor.activo = False
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@app.patch("/api/admin/inventario/sabores/{id_sabor}/stock", response_model=schemas.SaborVarianteResponse)
def ajustar_stock_rapido(
    id_sabor: int,
    datos: schemas.SaborAjusteStock,
    db: Session = Depends(get_db),
    _admin: str = Depends(auth.get_current_admin),
):
    sabor = db.query(models.SaborVariante).filter_by(id=id_sabor, activo=True).with_for_update().first()
    if not sabor:
        raise HTTPException(status_code=404, detail="Sabor no encontrado.")
    nuevo = sabor.stock_actual + datos.delta
    if nuevo < 0:
        raise HTTPException(status_code=400, detail="El stock no puede quedar negativo.")
    sabor.stock_actual = nuevo
    db.commit()
    db.refresh(sabor)
    return sabor


@app.post("/api/admin/inventario/reponer")
def reponer_inventario(
    datos: schemas.ReponerStockRequest,
    db: Session = Depends(get_db),
    _admin: str = Depends(auth.get_current_admin),
):
    items_raw = datos.get_normalized_items()
    qty_by_sabor = {}
    for it in items_raw:
        qty_by_sabor[it.id_sabor_variante] = qty_by_sabor.get(it.id_sabor_variante, 0) + it.cantidad

    sorted_ids = sorted(qty_by_sabor.keys())
    sabores_rows = (
        db.query(models.SaborVariante)
        .options(joinedload(models.SaborVariante.producto))
        .filter(models.SaborVariante.id.in_(sorted_ids))
        .order_by(models.SaborVariante.id.asc())
        .with_for_update(of=models.SaborVariante)
        .all()
    )
    sabores_map = {s.id: s for s in sabores_rows}

    total_unidades = 0
    productos_nombres = []
    detalle_sabores = []
    sabores_actualizados = []

    for sid in sorted_ids:
        sabor = sabores_map.get(sid)
        if not sabor or not sabor.activo or not sabor.producto or not sabor.producto.activo:
            raise HTTPException(status_code=404, detail=f"Variante de inventario #{sid} no encontrada.")
        qty = qty_by_sabor[sid]
        sabor.stock_actual += qty
        total_unidades += qty
        if sabor.producto.nombre not in productos_nombres:
            productos_nombres.append(sabor.producto.nombre)
        detalle_sabores.append(f"{qty}x {sabor.nombre_sabor}")
        sabores_actualizados.append(
            {
                "id_sabor_variante": sabor.id,
                "nombre_sabor": sabor.nombre_sabor,
                "stock_actual": sabor.stock_actual,
            }
        )

    resumen_prod = ", ".join(productos_nombres)
    resumen_sab = ", ".join(detalle_sabores)

    if datos.origen == "compra_tesoreria":
        if not datos.id_cuenta_origen or datos.monto_pagado_nativo is None:
            raise HTTPException(
                status_code=400,
                detail="Para descontar de Tesorería indica la billetera origen y el monto pagado.",
            )
        billetera = db.query(models.CuentaFinanciera).filter_by(id=datos.id_cuenta_origen).with_for_update().first()
        if not billetera or not billetera.activa:
            raise HTTPException(status_code=404, detail="Billetera origen no encontrada.")
        monto_base = accounting.q2(datos.monto_pagado_nativo)
        comision = (
            accounting.q2(datos.monto_comision_nativo)
            if datos.monto_comision_nativo is not None and Decimal(str(datos.monto_comision_nativo)) > accounting.ZERO
            else accounting.ZERO
        )
        monto_total = accounting.q2(monto_base + comision)
        if Decimal(str(billetera.saldo_actual)) < monto_total:
            raise HTTPException(status_code=400, detail=f"Saldo insuficiente en {billetera.nombre}.")

        tasa = rates.get_latest_rate(db)
        tasa_usd = Decimal(str(tasa.tasa_usd_bcv))
        usd_eq = accounting.native_to_usd(monto_total, billetera.moneda, tasa_usd)
        billetera.saldo_actual = accounting.q2(Decimal(str(billetera.saldo_actual)) - monto_total)

        imp_cap = -usd_eq if datos.afecta_a == "capital" else accounting.ZERO
        imp_gan = -usd_eq if datos.afecta_a == "ganancia" else accounting.ZERO

        sufijo_com = (
            f" [{monto_base:.2f} + {comision:.2f} com. = {monto_total:.2f} {billetera.moneda}]"
            if comision > accounting.ZERO
            else ""
        )
        concepto = f"Compra lote +{total_unidades} {resumen_prod} ({resumen_sab}){sufijo_com}"[:255]

        db.add(
            models.TransaccionLibroDiario(
                tipo_movimiento="compra_inventario",
                id_cuenta_origen=billetera.id,
                moneda_operacion=billetera.moneda,
                monto_moneda_cuenta=monto_total,
                tasa_bcv_aplicada=tasa_usd,
                monto_usd_equivalente=usd_eq,
                impacto_capital=imp_cap,
                impacto_ganancia=imp_gan,
                concepto=concepto,
                referencia_pago=datos.referencia_pago,
                notas=datos.notas,
            )
        )

    db.commit()
    return {
        "message": f"Surtido aplicado: +{total_unidades} uds en {resumen_prod} ({resumen_sab}).",
        "total_unidades_agregadas": total_unidades,
        "stock_actual": sabores_actualizados[0]["stock_actual"] if len(sabores_actualizados) == 1 else None,
        "sabores_actualizados": sabores_actualizados,
    }


@app.post(
    "/api/admin/inventario/consumo-propio",
    response_model=schemas.ConsumoPropioResponse,
    status_code=status.HTTP_201_CREATED,
)
def registrar_consumo_propio_endpoint(
    datos: schemas.ConsumoPropioRequest,
    db: Session = Depends(get_db),
    _admin: str = Depends(auth.get_current_admin),
):
    return accounting.registrar_consumo_propio(db, datos)


# =============================================================================
# 5. POS CASH SALES & CONSOLIDATED NEIGHBOR TABS ("FIADOS")
# =============================================================================

@app.post("/api/admin/ventas/contado", response_model=schemas.VentaContadoResponse, status_code=status.HTTP_201_CREATED)
def crear_venta_contado(
    datos: schemas.VentaContadoCreate,
    db: Session = Depends(get_db),
    _admin: str = Depends(auth.get_current_admin),
):
    venta, resolved_items = accounting.registrar_venta_contado(db, datos)
    texto_ws = whatsapp.generar_recibo_venta_whatsapp(
        db=db,
        items=resolved_items,
        subtotal_usd=Decimal(str(venta.subtotal_usd)),
        tasa_usd_bcv=Decimal(str(venta.tasa_usd_bcv)),
        numero_recibo=venta.numero_recibo,
        cliente_nombre=venta.cliente_nombre,
        id_pago_movil=venta.id_pago_movil,
    )
    return schemas.VentaContadoResponse(
        id=venta.id,
        numero_recibo=venta.numero_recibo,
        cliente_nombre=venta.cliente_nombre,
        subtotal_usd=float(venta.subtotal_usd),
        costo_total_usd=float(venta.costo_total_usd),
        tasa_usd_bcv=float(venta.tasa_usd_bcv),
        monto_esperado_ves=float(venta.monto_esperado_ves),
        monto_recibido_nativo=float(venta.monto_recibido_nativo),
        moneda_recibida=venta.moneda_recibida,
        ingreso_usd_equivalente=float(venta.ingreso_usd_equivalente),
        impacto_capital_usd=float(venta.impacto_capital_usd),
        impacto_ganancia_usd=float(venta.impacto_ganancia_usd),
        resumen_items=venta.resumen_items,
        texto_recibo_whatsapp=texto_ws,
        creado_en=venta.creado_en,
    )


@app.get("/api/admin/vecinos", response_model=List[schemas.VecinoResponse])
def listar_vecinos(
    db: Session = Depends(get_db),
    _admin: str = Depends(auth.get_current_admin),
):
    return (
        db.query(models.Vecino)
        .filter(
            or_(
                models.Vecino.notas.is_(None),
                models.Vecino.notas != accounting.EVENTUAL_VECINO_MARKER,
            )
        )
        .order_by(models.Vecino.nombre.asc())
        .all()
    )


@app.post("/api/admin/vecinos", response_model=schemas.VecinoResponse, status_code=status.HTTP_201_CREATED)
def crear_vecino(
    datos: schemas.VecinoCreate,
    db: Session = Depends(get_db),
    _admin: str = Depends(auth.get_current_admin),
):
    vecino = models.Vecino(
        nombre=datos.nombre.strip(),
        telefono=datos.telefono.strip() if datos.telefono else None,
        casa_apto=datos.casa_apto.strip() if datos.casa_apto else None,
        notas=datos.notas.strip() if datos.notas else None,
    )
    db.add(vecino)
    db.commit()
    db.refresh(vecino)
    return vecino


def _serialize_cuenta_vecino(cuenta: models.CuentaVecino, tasa_usd: Decimal) -> schemas.CuentaVecinoResponse:
    saldo_usd = accounting.q2(cuenta.saldo_pendiente_usd)
    es_eventual = bool(cuenta.etiqueta_cliente) or (
        cuenta.vecino is not None and cuenta.vecino.notas == accounting.EVENTUAL_VECINO_MARKER
    )
    nombre_mostrar = (
        cuenta.etiqueta_cliente
        or (cuenta.vecino.nombre if cuenta.vecino else f"Vecino #{cuenta.id_vecino}")
    )
    return schemas.CuentaVecinoResponse(
        id=cuenta.id,
        id_vecino=cuenta.id_vecino,
        vecino_nombre=nombre_mostrar,
        vecino_telefono=None if es_eventual else (cuenta.vecino.telefono if cuenta.vecino else None),
        vecino_casa_apto=None if es_eventual else (cuenta.vecino.casa_apto if cuenta.vecino else None),
        es_cliente_eventual=es_eventual,
        estado=cuenta.estado,
        subtotal_usd=float(cuenta.subtotal_usd),
        costo_total_usd=float(cuenta.costo_total_usd),
        capital_recuperado_usd=float(cuenta.capital_recuperado_usd),
        saldo_pendiente_usd=float(saldo_usd),
        saldo_pendiente_ves_hoy=float(accounting.q2(saldo_usd * tasa_usd)),
        tasa_usd_bcv_hoy=float(tasa_usd),
        abierta_en=cuenta.abierta_en,
        cerrada_en=cuenta.cerrada_en,
        detalles=[
            schemas.DetalleCuentaVecinoResponse(
                id=d.id,
                id_sabor_variante=d.id_sabor_variante,
                descripcion_item=d.descripcion_item,
                cantidad=d.cantidad,
                costo_unitario_usd=float(d.costo_unitario_usd),
                precio_unitario_usd=float(d.precio_unitario_usd),
                subtotal_usd=float(d.subtotal_usd),
                fecha_consumo=d.fecha_consumo,
            )
            for d in cuenta.detalles
        ],
    )


@app.get("/api/admin/fiados", response_model=List[schemas.CuentaVecinoResponse])
def listar_fiados(
    estado: str = Query(default="abierta", pattern="^(abierta|pagada|todas)$"),
    db: Session = Depends(get_db),
    _admin: str = Depends(auth.get_current_admin),
):
    tasa = rates.get_latest_rate(db)
    tasa_usd = Decimal(str(tasa.tasa_usd_bcv))

    q = db.query(models.CuentaVecino).options(
        joinedload(models.CuentaVecino.vecino),
        joinedload(models.CuentaVecino.detalles),
    )
    if estado != "todas":
        q = q.filter(models.CuentaVecino.estado == estado)
    cuentas = q.order_by(models.CuentaVecino.abierta_en.desc()).all()
    return [_serialize_cuenta_vecino(c, tasa_usd) for c in cuentas]


@app.post("/api/admin/fiados/agregar", response_model=schemas.CuentaVecinoResponse, status_code=status.HTTP_201_CREATED)
def agregar_pedido_fiado(
    datos: schemas.FiadoAgregarRequest,
    db: Session = Depends(get_db),
    _admin: str = Depends(auth.get_current_admin),
):
    cuenta = accounting.agregar_a_fiado_vecino(db, datos)
    cuenta = (
        db.query(models.CuentaVecino)
        .options(joinedload(models.CuentaVecino.vecino), joinedload(models.CuentaVecino.detalles))
        .filter_by(id=cuenta.id)
        .first()
    )
    tasa = rates.get_latest_rate(db)
    return _serialize_cuenta_vecino(cuenta, Decimal(str(tasa.tasa_usd_bcv)))


@app.post("/api/admin/fiados/{id_cuenta_vecino}/pagar", response_model=schemas.PagarFiadoResponse)
def pagar_fiado(
    id_cuenta_vecino: int,
    datos: schemas.PagarFiadoRequest,
    db: Session = Depends(get_db),
    _admin: str = Depends(auth.get_current_admin),
):
    return accounting.pagar_cuenta_vecino(db, id_cuenta_vecino, datos)


@app.get("/api/admin/fiados/{id_cuenta_vecino}/factura", response_model=schemas.ReciboWhatsAppResponse)
def obtener_factura_fiado(
    id_cuenta_vecino: int,
    id_pago_movil: Optional[int] = Query(default=None),
    db: Session = Depends(get_db),
    _admin: str = Depends(auth.get_current_admin),
):
    cuenta = (
        db.query(models.CuentaVecino)
        .options(joinedload(models.CuentaVecino.vecino), joinedload(models.CuentaVecino.detalles))
        .filter_by(id=id_cuenta_vecino)
        .first()
    )
    if not cuenta:
        raise HTTPException(status_code=404, detail="Cuenta de vecino no encontrada.")
    mensaje, total_usd, total_ves, tasa_usd = whatsapp.generar_recibo_fiado_whatsapp(db, cuenta, id_pago_movil)
    es_eventual = bool(cuenta.etiqueta_cliente) or (
        cuenta.vecino is not None and cuenta.vecino.notas == accounting.EVENTUAL_VECINO_MARKER
    )
    nombre_mostrar = (
        cuenta.etiqueta_cliente
        or (cuenta.vecino.nombre if cuenta.vecino else f"Vecino #{cuenta.id_vecino}")
    )
    titulo = f"Factura — {nombre_mostrar}" if es_eventual else f"Estado de Cuenta — {nombre_mostrar}"
    return schemas.ReciboWhatsAppResponse(
        titulo=titulo,
        mensaje=mensaje,
        total_usd=total_usd,
        total_ves=total_ves,
        tasa_usd_bcv=tasa_usd,
        telefono_destino=None if es_eventual else (cuenta.vecino.telefono if cuenta.vecino else None),
    )


# =============================================================================
# 6. WHATSAPP ADS, CONFIGURATION & PAGO MOVIL PROFILES
# =============================================================================

@app.get("/api/admin/whatsapp/publicidad", response_model=schemas.PublicidadWhatsAppResponse)
def get_publicidad_whatsapp(
    db: Session = Depends(get_db),
    _admin: str = Depends(auth.get_current_admin),
):
    mensaje, sabores_cnt, prods_cnt = whatsapp.generar_publicidad_whatsapp(db)
    return schemas.PublicidadWhatsAppResponse(
        mensaje=mensaje,
        sabores_activos_count=sabores_cnt,
        productos_incluidos_count=prods_cnt,
    )


@app.get("/api/admin/whatsapp/configuracion", response_model=schemas.ConfiguracionPublicidadResponse)
def get_configuracion_whatsapp(
    db: Session = Depends(get_db),
    _admin: str = Depends(auth.get_current_admin),
):
    cfg = db.query(models.ConfiguracionNegocio).first()
    if not cfg:
        raise HTTPException(status_code=404, detail="Configuración no inicializada.")
    return cfg


@app.put("/api/admin/whatsapp/configuracion", response_model=schemas.ConfiguracionPublicidadResponse)
def update_configuracion_whatsapp(
    datos: schemas.ConfiguracionPublicidadUpdate,
    db: Session = Depends(get_db),
    _admin: str = Depends(auth.get_current_admin),
):
    cfg = db.query(models.ConfiguracionNegocio).first()
    if not cfg:
        raise HTTPException(status_code=404, detail="Configuración no inicializada.")
    for field, val in datos.model_dump(exclude_unset=True).items():
        if val is not None:
            setattr(cfg, field, val.strip())
    db.commit()
    db.refresh(cfg)
    return cfg


@app.get("/api/admin/pagos-moviles", response_model=List[schemas.MetodoPagoMovilResponse])
def listar_pagos_moviles(
    db: Session = Depends(get_db),
    _admin: str = Depends(auth.get_current_admin),
):
    return (
        db.query(models.MetodoPagoMovil)
        .filter_by(activo=True)
        .order_by(models.MetodoPagoMovil.es_predeterminado.desc(), models.MetodoPagoMovil.id.asc())
        .all()
    )


@app.post("/api/admin/pagos-moviles", response_model=schemas.MetodoPagoMovilResponse, status_code=status.HTTP_201_CREATED)
def crear_pago_movil(
    datos: schemas.MetodoPagoMovilCreate,
    db: Session = Depends(get_db),
    _admin: str = Depends(auth.get_current_admin),
):
    if datos.es_predeterminado:
        db.query(models.MetodoPagoMovil).update({models.MetodoPagoMovil.es_predeterminado: False})
    pm = models.MetodoPagoMovil(
        alias=datos.alias.strip(),
        banco=datos.banco.strip(),
        cedula_rif=datos.cedula_rif.strip(),
        telefono=datos.telefono.strip(),
        es_predeterminado=datos.es_predeterminado,
        activo=True,
    )
    db.add(pm)
    db.commit()
    db.refresh(pm)
    return pm


@app.patch("/api/admin/pagos-moviles/{id_pm}/predeterminado", response_model=schemas.MetodoPagoMovilResponse)
def marcar_pago_movil_predeterminado(
    id_pm: int,
    db: Session = Depends(get_db),
    _admin: str = Depends(auth.get_current_admin),
):
    pm = db.query(models.MetodoPagoMovil).filter_by(id=id_pm, activo=True).first()
    if not pm:
        raise HTTPException(status_code=404, detail="Pago Móvil no encontrado.")
    db.query(models.MetodoPagoMovil).update({models.MetodoPagoMovil.es_predeterminado: False})
    pm.es_predeterminado = True
    db.commit()
    db.refresh(pm)
    return pm


@app.delete("/api/admin/pagos-moviles/{id_pm}", status_code=status.HTTP_204_NO_CONTENT)
def eliminar_pago_movil(
    id_pm: int,
    db: Session = Depends(get_db),
    _admin: str = Depends(auth.get_current_admin),
):
    pm = db.query(models.MetodoPagoMovil).filter_by(id=id_pm, activo=True).first()
    if not pm:
        raise HTTPException(status_code=404, detail="Pago Móvil no encontrado.")
    pm.activo = False
    pm.es_predeterminado = False
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
