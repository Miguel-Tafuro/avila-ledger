from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import json
import math
from typing import List, Optional

from fastapi import Depends, FastAPI, HTTPException, Query, Response, status
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import String, cast, exists, func, or_
from sqlalchemy.orm import Session, aliased, joinedload

from . import models, schemas
from .config import Settings, get_settings
from .database import Base, SessionLocal, engine, ensure_schema_migrations, get_db
from .seed import run_seed
from .services import accounting, auth, rates, whatsapp


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(bind=engine)
    ensure_schema_migrations(engine)
    cfg = get_settings()
    auth.validate_production_security(cfg)
    db = SessionLocal()
    try:
        run_seed(db, cfg)
    finally:
        db.close()
    yield


settings = get_settings()
app = FastAPI(
    title="Ávila Ledger API",
    version="1.4.0",
    description="API de Tesorería Capital-First, Tasas BCV/USDT, Inventario por Sabores, Facturero WhatsApp y Fiados.",
    lifespan=lifespan,
    docs_url=None if settings.is_production else "/docs",
    redoc_url=None if settings.is_production else "/redoc",
    openapi_url=None if settings.is_production else "/openapi.json",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.effective_cors_origins or ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# =============================================================================
# 1. HEALTH & MAGIC LINK AUTHENTICATION
# =============================================================================

@app.get("/api/health")
def health_check(cfg: Settings = Depends(get_settings)):
    return {
        "status": "ok",
        "app": "Ávila Ledger",
        "version": "1.4.0",
        "env": cfg.app_env,
        "email_provider": cfg.active_email_provider,
        "timestamp": datetime.now(timezone.utc),
    }


@app.post("/api/auth/magic-link", response_model=schemas.MagicLinkResponse)
def send_magic_link(
    datos: schemas.MagicLinkRequest,
    db: Session = Depends(get_db),
    cfg: Settings = Depends(get_settings),
):
    dev_link, dev_otp, email_sent = auth.request_magic_link(datos.email, db, cfg)
    return schemas.MagicLinkResponse(
        message=(
            f"Si el correo está autorizado, recibirás un enlace y un código de 6 dígitos "
            f"válidos por {cfg.magic_link_expire_minutes} minutos."
        ),
        email_sent=email_sent,
        expires_in_minutes=cfg.magic_link_expire_minutes,
        dev_magic_link=dev_link,
        dev_otp_code=dev_otp,
    )


@app.get("/api/auth/verify", response_model=schemas.AuthSessionResponse)
def verify_magic_link(
    token: str = Query(..., min_length=10),
    response: Response = None,
    db: Session = Depends(get_db),
    cfg: Settings = Depends(get_settings),
):
    jwt_token, email = auth.verify_magic_link_token(token, db, cfg)
    auth.set_session_cookie(response, jwt_token, cfg)
    return schemas.AuthSessionResponse(
        authenticated=True,
        email=email,
        negocio_nombre=cfg.negocio_nombre,
    )


@app.post("/api/auth/verify", response_model=schemas.AuthSessionResponse)
def verify_magic_link_post(
    datos: schemas.MagicLinkTokenVerifyRequest,
    response: Response,
    db: Session = Depends(get_db),
    cfg: Settings = Depends(get_settings),
):
    jwt_token, email = auth.verify_magic_link_token(datos.token, db, cfg)
    auth.set_session_cookie(response, jwt_token, cfg)
    return schemas.AuthSessionResponse(
        authenticated=True,
        email=email,
        negocio_nombre=cfg.negocio_nombre,
    )


@app.post("/api/auth/verify-code", response_model=schemas.AuthSessionResponse)
def verify_magic_link_code_endpoint(
    datos: schemas.MagicLinkCodeVerifyRequest,
    response: Response,
    db: Session = Depends(get_db),
    cfg: Settings = Depends(get_settings),
):
    jwt_token, email = auth.verify_magic_link_code(datos.email, datos.code, db, cfg)
    auth.set_session_cookie(response, jwt_token, cfg)
    return schemas.AuthSessionResponse(
        authenticated=True,
        email=email,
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
def logout(
    response: Response,
    cfg: Settings = Depends(get_settings),
):
    auth.clear_session_cookie(response, cfg)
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


def _serialize_movimiento(r: models.TransaccionLibroDiario) -> schemas.TransaccionLibroDiarioResponse:
    return schemas.TransaccionLibroDiarioResponse(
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


def _to_db_utc(dt_utc: datetime, db: Session) -> datetime:
    """Ajusta tzinfo según dialecto (naive UTC en SQLite, aware UTC en PostgreSQL)."""
    bind = db.get_bind()
    if bind is not None and bind.dialect.name == "sqlite":
        return dt_utc.astimezone(timezone.utc).replace(tzinfo=None)
    return dt_utc.astimezone(timezone.utc)


def _resolver_rango_fechas_caracas(
    periodo: str,
    fecha_desde: Optional[date],
    fecha_hasta: Optional[date],
) -> tuple[Optional[datetime], Optional[datetime]]:
    """Convierte períodos rápidos o día/rango específico en límites UTC [inicio, fin_exclusivo)."""
    hoy = rates.today_caracas()

    if fecha_desde is not None or fecha_hasta is not None:
        start_d = fecha_desde or fecha_hasta
        end_d = fecha_hasta or fecha_desde
        if end_d < start_d:
            start_d, end_d = end_d, start_d
        inicio = datetime(start_d.year, start_d.month, start_d.day, tzinfo=rates.CARACAS_TZ).astimezone(timezone.utc)
        fin_excl = datetime(end_d.year, end_d.month, end_d.day, tzinfo=rates.CARACAS_TZ) + timedelta(days=1)
        return inicio, fin_excl.astimezone(timezone.utc)

    if periodo == "hoy":
        inicio = datetime(hoy.year, hoy.month, hoy.day, tzinfo=rates.CARACAS_TZ)
        return inicio.astimezone(timezone.utc), (inicio + timedelta(days=1)).astimezone(timezone.utc)

    if periodo == "semana":
        start_d = hoy - timedelta(days=6)
        inicio = datetime(start_d.year, start_d.month, start_d.day, tzinfo=rates.CARACAS_TZ)
        fin = datetime(hoy.year, hoy.month, hoy.day, tzinfo=rates.CARACAS_TZ) + timedelta(days=1)
        return inicio.astimezone(timezone.utc), fin.astimezone(timezone.utc)

    if periodo == "mes":
        inicio = datetime(hoy.year, hoy.month, 1, tzinfo=rates.CARACAS_TZ)
        fin = datetime(hoy.year, hoy.month, hoy.day, tzinfo=rates.CARACAS_TZ) + timedelta(days=1)
        return inicio.astimezone(timezone.utc), fin.astimezone(timezone.utc)

    if periodo == "mes_anterior":
        primer_dia_este_mes = date(hoy.year, hoy.month, 1)
        ultimo_dia_mes_ant = primer_dia_este_mes - timedelta(days=1)
        inicio = datetime(ultimo_dia_mes_ant.year, ultimo_dia_mes_ant.month, 1, tzinfo=rates.CARACAS_TZ)
        fin = datetime(primer_dia_este_mes.year, primer_dia_este_mes.month, 1, tzinfo=rates.CARACAS_TZ)
        return inicio.astimezone(timezone.utc), fin.astimezone(timezone.utc)

    if periodo == "ultimo_mes":
        start_d = hoy - timedelta(days=29)
        inicio = datetime(start_d.year, start_d.month, start_d.day, tzinfo=rates.CARACAS_TZ)
        fin = datetime(hoy.year, hoy.month, hoy.day, tzinfo=rates.CARACAS_TZ) + timedelta(days=1)
        return inicio.astimezone(timezone.utc), fin.astimezone(timezone.utc)

    if periodo == "trimestre":
        start_d = hoy - timedelta(days=89)
        inicio = datetime(start_d.year, start_d.month, start_d.day, tzinfo=rates.CARACAS_TZ)
        fin = datetime(hoy.year, hoy.month, hoy.day, tzinfo=rates.CARACAS_TZ) + timedelta(days=1)
        return inicio.astimezone(timezone.utc), fin.astimezone(timezone.utc)

    if periodo == "anio":
        start_d = hoy - timedelta(days=364)
        inicio = datetime(start_d.year, start_d.month, start_d.day, tzinfo=rates.CARACAS_TZ)
        fin = datetime(hoy.year, hoy.month, hoy.day, tzinfo=rates.CARACAS_TZ) + timedelta(days=1)
        return inicio.astimezone(timezone.utc), fin.astimezone(timezone.utc)

    return None, None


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
    return [_serialize_movimiento(r) for r in rows]


@app.get("/api/admin/tesoreria/movimientos/paginado", response_model=schemas.LibroDiarioPaginadoResponse)
def listar_movimientos_libro_diario_paginado(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100),
    q: Optional[str] = Query(default=None, max_length=120),
    periodo: str = Query(
        default="todo",
        pattern="^(todo|hoy|semana|mes|mes_anterior|ultimo_mes|trimestre|anio|personalizado)$",
    ),
    fecha_desde: Optional[date] = Query(default=None),
    fecha_hasta: Optional[date] = Query(default=None),
    tipo_movimiento: Optional[str] = Query(default=None, max_length=300),
    db: Session = Depends(get_db),
    _admin: str = Depends(auth.get_current_admin),
):
    tx = models.TransaccionLibroDiario
    query = db.query(tx)

    inicio_utc, fin_excl_utc = _resolver_rango_fechas_caracas(periodo, fecha_desde, fecha_hasta)
    if inicio_utc is not None:
        query = query.filter(tx.fecha >= _to_db_utc(inicio_utc, db))
    if fin_excl_utc is not None:
        query = query.filter(tx.fecha < _to_db_utc(fin_excl_utc, db))

    if tipo_movimiento and tipo_movimiento.strip():
        tipos = [t.strip() for t in tipo_movimiento.split(",") if t.strip() and t.strip() != "todos"]
        if tipos:
            query = query.filter(tx.tipo_movimiento.in_(tipos))

    if q and q.strip():
        term = q.strip()
        pattern = f"%{term}%"
        c_orig_alias = aliased(models.CuentaFinanciera)
        c_dest_alias = aliased(models.CuentaFinanciera)
        det_exists = exists().where(
            models.DetalleCuentaVecino.id_cuenta_vecino == tx.id_cuenta_vecino,
            or_(
                models.DetalleCuentaVecino.descripcion_item.ilike(pattern),
                exists().where(
                    models.SaborVariante.id == models.DetalleCuentaVecino.id_sabor_variante,
                    or_(
                        models.SaborVariante.nombre_sabor.ilike(pattern),
                        exists().where(
                            models.Producto.id == models.SaborVariante.id_producto,
                            models.Producto.nombre.ilike(pattern),
                        ),
                    ),
                ),
            ),
        )
        vecino_exists = exists().where(
            models.CuentaVecino.id == tx.id_cuenta_vecino,
            or_(
                models.CuentaVecino.etiqueta_cliente.ilike(pattern),
                exists().where(
                    models.Vecino.id == models.CuentaVecino.id_vecino,
                    models.Vecino.nombre.ilike(pattern),
                ),
            ),
        )
        wallet_orig_exists = exists().where(
            c_orig_alias.id == tx.id_cuenta_origen,
            c_orig_alias.nombre.ilike(pattern),
        )
        wallet_dest_exists = exists().where(
            c_dest_alias.id == tx.id_cuenta_destino,
            c_dest_alias.nombre.ilike(pattern),
        )

        conds = [
            tx.concepto.ilike(pattern),
            tx.referencia_pago.ilike(pattern),
            tx.notas.ilike(pattern),
            tx.tipo_movimiento.ilike(pattern),
            cast(tx.monto_moneda_cuenta, String).ilike(pattern),
            cast(tx.monto_usd_equivalente, String).ilike(pattern),
            det_exists,
            vecino_exists,
            wallet_orig_exists,
            wallet_dest_exists,
        ]

        # Soporte para búsqueda numérica en formato venezolano o punto decimal (ej. "1,60" o "1.60" o "$2")
        num_clean = term.replace("$", "").replace("Bs.", "").replace("Bs", "").strip()
        if "," in num_clean and "." in num_clean:
            num_norm = num_clean.replace(".", "").replace(",", ".")
        else:
            num_norm = num_clean.replace(",", ".")
        try:
            num_val = accounting.q2(Decimal(num_norm))
            if num_val.is_finite() and abs(num_val) < Decimal("1000000000000"):
                conds.append(tx.monto_moneda_cuenta == num_val)
                conds.append(tx.monto_usd_equivalente == num_val)
        except Exception:
            pass

        query = query.filter(or_(*conds))

    agg = query.with_entities(
        func.count(tx.id),
        func.coalesce(func.sum(tx.impacto_capital), 0),
        func.coalesce(func.sum(tx.impacto_ganancia), 0),
    ).first()
    total = int(agg[0] or 0) if agg else 0
    res_cap = float(accounting.q2(agg[1] or 0)) if agg else 0.0
    res_gan = float(accounting.q2(agg[2] or 0)) if agg else 0.0

    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1
    safe_page = min(page, total_pages)
    offset = (safe_page - 1) * page_size

    rows = (
        query.options(
            joinedload(tx.cuenta_origen),
            joinedload(tx.cuenta_destino),
        )
        .order_by(tx.fecha.desc(), tx.id.desc())
        .offset(offset)
        .limit(page_size)
        .all()
    )

    return schemas.LibroDiarioPaginadoResponse(
        items=[_serialize_movimiento(r) for r in rows],
        total=total,
        page=safe_page,
        page_size=page_size,
        total_pages=total_pages,
        resumen_capital_usd=res_cap,
        resumen_ganancia_usd=res_gan,
    )


@app.post("/api/admin/tesoreria/movimientos", status_code=status.HTTP_201_CREATED)
def crear_movimiento_tesoreria(
    datos: schemas.MovimientoTesoreriaCreate,
    db: Session = Depends(get_db),
    _admin: str = Depends(auth.get_current_admin),
):
    return accounting.registrar_movimiento_tesoreria(db, datos)


@app.post(
    "/api/admin/tesoreria/movimientos/{id_transaccion}/revertir",
    response_model=schemas.RevertirMovimientoResponse,
)
def revertir_movimiento_tesoreria(
    id_transaccion: int,
    db: Session = Depends(get_db),
    _admin: str = Depends(auth.get_current_admin),
):
    return accounting.revertir_movimiento_libro_diario(db, id_transaccion)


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
    qty_by_sabor = {}
    for it in datos.items:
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
        partes_pago = [accounting.q2(p) for p in datos.get_partes_pago()]
        if not datos.id_cuenta_origen or not partes_pago:
            raise HTTPException(
                status_code=400,
                detail="Para descontar de Tesorería indica la billetera origen y el monto pagado.",
            )
        billetera = db.query(models.CuentaFinanciera).filter_by(id=datos.id_cuenta_origen).with_for_update().first()
        if not billetera or not billetera.activa:
            raise HTTPException(status_code=404, detail="Billetera origen no encontrada.")
        monto_total = accounting.q2(sum(partes_pago))
        if Decimal(str(billetera.saldo_actual)) < monto_total:
            raise HTTPException(status_code=400, detail=f"Saldo insuficiente en {billetera.nombre}.")

        tasa = rates.get_latest_rate(db)
        tasa_usd = Decimal(str(tasa.tasa_usd_bcv))
        usd_eq = accounting.native_to_usd(monto_total, billetera.moneda, tasa_usd)
        # Calcular desborde automático ANTES de mutar el saldo de la billetera
        imp_cap, imp_gan, desborde_usd = accounting.calcular_impacto_salida_con_desborde(
            db, usd_eq, datos.afecta_a, tasa_usd
        )
        billetera.saldo_actual = accounting.q2(Decimal(str(billetera.saldo_actual)) - monto_total)

        sufijos = []
        if len(partes_pago) > 1:
            partes_txt = " + ".join(f"{p:.2f}" for p in partes_pago)
            sufijos.append(f"{partes_txt} = {monto_total:.2f} {billetera.moneda}")
        if desborde_usd > accounting.ZERO:
            if datos.afecta_a == "ganancia":
                sufijos.append(f"Gan -${abs(imp_gan):.2f} + desborde Cap -${abs(imp_cap):.2f}")
            else:
                sufijos.append(f"Cap -${abs(imp_cap):.2f} + desborde Gan -${abs(imp_gan):.2f}")
        sufijo_txt = f" [{' | '.join(sufijos)}]" if sufijos else ""
        concepto = f"Compra lote +{total_unidades} {resumen_prod} ({resumen_sab}){sufijo_txt}"[:255]

        meta_compra = json.dumps(
            {
                "items": [
                    {"id_sabor_variante": sid, "cantidad": qty_by_sabor[sid]}
                    for sid in sorted_ids
                ]
            }
        )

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
                metadata_json=meta_compra,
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
# 5. UNIFIED INVOICING & CONSOLIDATED NEIGHBOR TABS ("FIADOS")
# =============================================================================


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
        telefono=datos.telefono.strip() if datos.telefono and datos.telefono.strip() else None,
        casa_apto=datos.casa_apto.strip() if datos.casa_apto and datos.casa_apto.strip() else None,
        notas=datos.notas.strip() if datos.notas and datos.notas.strip() else None,
    )
    db.add(vecino)
    db.commit()
    db.refresh(vecino)
    return vecino


@app.put("/api/admin/vecinos/{id_vecino}", response_model=schemas.VecinoResponse)
def actualizar_vecino(
    id_vecino: int,
    datos: schemas.VecinoUpdate,
    db: Session = Depends(get_db),
    _admin: str = Depends(auth.get_current_admin),
):
    vecino = db.query(models.Vecino).filter_by(id=id_vecino).first()
    if not vecino or vecino.notas == accounting.EVENTUAL_VECINO_MARKER:
        raise HTTPException(status_code=404, detail="Vecino no encontrado.")
    for field, val in datos.model_dump(exclude_unset=True).items():
        if field == "nombre":
            if val is not None and val.strip():
                vecino.nombre = val.strip()
        else:
            cleaned = val.strip() if isinstance(val, str) else val
            setattr(vecino, field, cleaned if cleaned else None)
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

    detalles_resp = []
    for d in cuenta.detalles:
        if d.id_sabor_variante is not None and d.sabor_variante and d.sabor_variante.producto:
            desc_compacta = accounting.format_compact_item_label(d.sabor_variante.producto, d.sabor_variante)
        else:
            desc_compacta = d.descripcion_item
        detalles_resp.append(
            schemas.DetalleCuentaVecinoResponse(
                id=d.id,
                id_sabor_variante=d.id_sabor_variante,
                descripcion_item=desc_compacta,
                cantidad=d.cantidad,
                costo_unitario_usd=float(d.costo_unitario_usd),
                precio_unitario_usd=float(d.precio_unitario_usd),
                subtotal_usd=float(d.subtotal_usd),
                fecha_consumo=d.fecha_consumo,
            )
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
        detalles=detalles_resp,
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
        joinedload(models.CuentaVecino.detalles)
        .joinedload(models.DetalleCuentaVecino.sabor_variante)
        .joinedload(models.SaborVariante.producto),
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
        .options(
            joinedload(models.CuentaVecino.vecino),
            joinedload(models.CuentaVecino.detalles)
            .joinedload(models.DetalleCuentaVecino.sabor_variante)
            .joinedload(models.SaborVariante.producto),
        )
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


@app.delete("/api/admin/fiados/{id_cuenta_vecino}/anular")
def anular_fiado_abierto(
    id_cuenta_vecino: int,
    db: Session = Depends(get_db),
    _admin: str = Depends(auth.get_current_admin),
):
    return accounting.anular_cuenta_vecino_abierta(db, id_cuenta_vecino)


@app.get("/api/admin/fiados/{id_cuenta_vecino}/factura", response_model=schemas.ReciboWhatsAppResponse)
def obtener_factura_fiado(
    id_cuenta_vecino: int,
    id_pago_movil: Optional[int] = Query(default=None),
    db: Session = Depends(get_db),
    _admin: str = Depends(auth.get_current_admin),
):
    cuenta = (
        db.query(models.CuentaVecino)
        .options(
            joinedload(models.CuentaVecino.vecino),
            joinedload(models.CuentaVecino.detalles)
            .joinedload(models.DetalleCuentaVecino.sabor_variante)
            .joinedload(models.SaborVariante.producto),
        )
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
