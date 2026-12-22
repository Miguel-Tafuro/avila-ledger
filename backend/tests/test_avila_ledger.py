import os
from datetime import date
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

# Configurar entorno aislado de pruebas antes de importar app
os.environ["DATABASE_URL"] = "sqlite:///./test_avila_ledger.db"
os.environ["APP_ENV"] = "local"
os.environ["ADMIN_EMAIL"] = "owner@test.local"
os.environ["JWT_SECRET_KEY"] = "test_secret_key_min_32_characters_long_12345"
os.environ["SMTP_HOST"] = ""

from app.database import Base, SessionLocal, engine
from app.main import app
from app.config import get_settings
from app.seed import run_seed


@pytest.fixture()
def client():
    engine.dispose()
    if os.path.exists("test_avila_ledger.db"):
        os.remove("test_avila_ledger.db")
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        run_seed(db, get_settings())
    finally:
        db.close()

    with TestClient(app) as tc:
        # Autenticar con Magic Link en modo local
        resp = tc.post("/api/auth/magic-link", json={"email": "owner@test.local"})
        assert resp.status_code == 200
        magic_link = resp.json()["dev_magic_link"]
        assert magic_link is not None
        token = magic_link.split("token=")[1]
        verify_resp = tc.get(f"/api/auth/verify?token={token}")
        assert verify_resp.status_code == 200
        # No puede reutilizarse el mismo Magic Link
        reuse_resp = tc.get(f"/api/auth/verify?token={token}")
        assert reuse_resp.status_code == 401
        yield tc

    Base.metadata.drop_all(bind=engine)
    engine.dispose()
    if os.path.exists("test_avila_ledger.db"):
        os.remove("test_avila_ledger.db")


def test_unauthenticated_blocked(client):
    anon = TestClient(app)
    resp = anon.get("/api/admin/tesoreria/balance")
    assert resp.status_code == 401


def test_wallets_seeded_and_bs_invariant_under_devaluation(client):
    # Fijar tasa inicial a 50.00 Bs/USD
    client.put(
        "/api/admin/tasas/manual",
        json={"tasa_usd_bcv": 50, "tasa_eur_bcv": 54, "tasa_usdt": 55},
    )

    bal = client.get("/api/admin/tesoreria/balance").json()
    tipos = [c["tipo"] for c in bal["cuentas"]]
    assert tipos == ["banco_ves", "efectivo_ves", "efectivo_usd"]

    banco_id = next(c["id"] for c in bal["cuentas"] if c["tipo"] == "banco_ves")
    # Inyectar 10.000 Bs en banco ($200 a tasa 50)
    r_inj = client.post(
        "/api/admin/tesoreria/movimientos",
        json={
            "tipo_movimiento": "inyeccion_capital",
            "id_cuenta_destino": banco_id,
            "monto": 10000,
            "concepto": "Capital inicial en banco",
        },
    )
    assert r_inj.status_code == 201

    bal_50 = client.get("/api/admin/tesoreria/balance").json()
    banco_50 = next(c for c in bal_50["cuentas"] if c["tipo"] == "banco_ves")
    assert banco_50["saldo_actual"] == 10000.0
    assert banco_50["equivalente_usd"] == 200.0

    # Sube tasa BCV a 100.00 Bs/USD (devaluación): el saldo en Bs sigue siendo 10.000,00 exactos
    client.put(
        "/api/admin/tasas/manual",
        json={"tasa_usd_bcv": 100, "tasa_eur_bcv": 108, "tasa_usdt": 110},
    )
    bal_100 = client.get("/api/admin/tesoreria/balance").json()
    banco_100 = next(c for c in bal_100["cuentas"] if c["tipo"] == "banco_ves")
    assert banco_100["saldo_actual"] == 10000.0
    assert banco_100["equivalente_usd"] == 100.0
    assert bal_100["capital_liquido_usd"] == 100.0
    assert bal_100["ganancia_liquida_usd"] == 0.0


def test_overpayment_rounding_and_no_negative_profit(client):
    # Fijar tasa BCV 100 Bs/USD
    client.put("/api/admin/tasas/manual", json={"tasa_usd_bcv": 100, "tasa_eur_bcv": 108, "tasa_usdt": 110})
    bal = client.get("/api/admin/tesoreria/balance").json()
    banco_id = next(c["id"] for c in bal["cuentas"] if c["tipo"] == "banco_ves")

    productos = client.get("/api/admin/inventario/productos").json()
    paleta_prod = next(p for p in productos if "Paletas" in p["nombre"])
    fresa = paleta_prod["sabores"][0]
    stock_inicial = fresa["stock_actual"]

    # 1. Pago de más: 1 paleta ($1.60 = 160 Bs, costo $0.90), cliente transfiere 200 Bs ($2.00)
    f1 = client.post(
        "/api/admin/fiados/agregar",
        json={"es_cliente_eventual": True, "items": [{"id_sabor_variante": fresa["id"], "cantidad": 1}]},
    )
    assert f1.status_code == 201
    v1 = client.post(
        f"/api/admin/fiados/{f1.json()['id']}/pagar",
        json={"pagos": [{"id_cuenta_destino": banco_id, "monto_recibido_nativo": 200}], "es_abono_parcial": False},
    )
    assert v1.status_code == 200
    d1 = v1.json()
    assert d1["monto_recibido_nativo"] == 200.0
    assert d1["impacto_capital_usd"] == 0.90
    assert d1["impacto_ganancia_usd"] == 1.10  # $2.00 - $0.90

    # 2. Descuento por redondeo: 1 paleta ($1.60 = 160 Bs), se acuerda 150 Bs ($1.50 >= costo $0.90)
    f2 = client.post(
        "/api/admin/fiados/agregar",
        json={"es_cliente_eventual": True, "items": [{"id_sabor_variante": fresa["id"], "cantidad": 1}]},
    )
    assert f2.status_code == 201
    v2 = client.post(
        f"/api/admin/fiados/{f2.json()['id']}/pagar",
        json={"pagos": [{"id_cuenta_destino": banco_id, "monto_recibido_nativo": 150}], "es_abono_parcial": False},
    )
    assert v2.status_code == 200
    d2 = v2.json()
    assert d2["impacto_capital_usd"] == 0.90
    assert d2["impacto_ganancia_usd"] == 0.60

    # 3. Rechazar liquidación total por debajo del costo de capital ($0.90 = 90 Bs)
    f3 = client.post(
        "/api/admin/fiados/agregar",
        json={"es_cliente_eventual": True, "items": [{"id_sabor_variante": fresa["id"], "cantidad": 1}]},
    )
    assert f3.status_code == 201
    v_bad = client.post(
        f"/api/admin/fiados/{f3.json()['id']}/pagar",
        json={"pagos": [{"id_cuenta_destino": banco_id, "monto_recibido_nativo": 80}], "es_abono_parcial": False},
    )
    assert v_bad.status_code == 400

    # Verificar stock descontado al generar las 3 facturas
    productos_despues = client.get("/api/admin/inventario/productos").json()
    fresa_despues = next(p for p in productos_despues if p["id"] == paleta_prod["id"])["sabores"][0]
    assert fresa_despues["stock_actual"] == stock_inicial - 3


def test_hielo_zero_cost_is_100_percent_profit(client):
    client.put("/api/admin/tasas/manual", json={"tasa_usd_bcv": 100, "tasa_eur_bcv": 108})
    bal = client.get("/api/admin/tesoreria/balance").json()
    usd_id = next(c["id"] for c in bal["cuentas"] if c["tipo"] == "efectivo_usd")

    productos = client.get("/api/admin/inventario/productos").json()
    hielo = next(p for p in productos if p["categoria"] == "hielo")
    hielo_sabor = hielo["sabores"][0]

    fac = client.post(
        "/api/admin/fiados/agregar",
        json={"es_cliente_eventual": True, "items": [{"id_sabor_variante": hielo_sabor["id"], "cantidad": 2}]},
    )
    assert fac.status_code == 201
    v = client.post(
        f"/api/admin/fiados/{fac.json()['id']}/pagar",
        json={"pagos": [{"id_cuenta_destino": usd_id, "monto_recibido_nativo": 2.00}], "es_abono_parcial": False},
    )
    assert v.status_code == 200
    assert v.json()["impacto_capital_usd"] == 0.0
    assert v.json()["impacto_ganancia_usd"] == 2.0


def test_fiado_consolidado_descuenta_stock_y_cobra_a_tasa_del_dia(client):
    # Día 1: tasa 100 Bs/USD
    client.put("/api/admin/tasas/manual", json={"tasa_usd_bcv": 100, "tasa_eur_bcv": 108})
    vec = client.post("/api/admin/vecinos", json={"nombre": "Carlos Prueba", "casa_apto": "Casa 12"}).json()

    productos = client.get("/api/admin/inventario/productos").json()
    refresco = next(p for p in productos if p["categoria"] == "refrescos")
    cola = refresco["sabores"][0]
    stock_ini = cola["stock_actual"]

    # Pide 1 refresco ($1.80, costo $1.10) fiado -> stock baja de inmediato, tesorería sigue en 0
    f1 = client.post(
        "/api/admin/fiados/agregar",
        json={"id_vecino": vec["id"], "items": [{"id_sabor_variante": cola["id"], "cantidad": 1}]},
    )
    assert f1.status_code == 201
    assert f1.json()["saldo_pendiente_usd"] == 1.80

    bal_mid = client.get("/api/admin/tesoreria/balance").json()
    assert bal_mid["liquidez_total_usd"] == 0.0
    assert bal_mid["fiados_por_cobrar_usd"] == 1.80

    # Pide otro refresco el día siguiente -> se consolida en la MISMA cuenta abierta
    f2 = client.post(
        "/api/admin/fiados/agregar",
        json={"id_vecino": vec["id"], "items": [{"id_sabor_variante": cola["id"], "cantidad": 1}]},
    )
    assert f2.status_code == 201
    cuenta = f2.json()
    assert cuenta["id"] == f1.json()["id"]
    assert cuenta["saldo_pendiente_usd"] == 3.60
    assert len(cuenta["detalles"]) == 2

    # Stock bajó en 2
    prods_now = client.get("/api/admin/inventario/productos").json()
    cola_now = next(p for p in prods_now if p["id"] == refresco["id"])["sabores"][0]
    assert cola_now["stock_actual"] == stock_ini - 2

    # Día de pago: tasa sube a 110 Bs/USD -> debe 3.60 * 110 = 396 Bs (paga 400 Bs)
    client.put("/api/admin/tasas/manual", json={"tasa_usd_bcv": 110, "tasa_eur_bcv": 118})
    factura = client.get(f"/api/admin/fiados/{cuenta['id']}/factura").json()
    assert factura["total_usd"] == 3.60
    assert factura["total_ves"] == 396.0

    banco_id = next(c["id"] for c in bal_mid["cuentas"] if c["tipo"] == "banco_ves")
    pago = client.post(
        f"/api/admin/fiados/{cuenta['id']}/pagar",
        json={
            "pagos": [{"id_cuenta_destino": banco_id, "monto_recibido_nativo": 400, "referencia_pago": "REF-1001"}],
            "es_abono_parcial": False,
        },
    )
    assert pago.status_code == 200
    assert pago.json()["estado_cuenta"] == "pagada"
    assert pago.json()["impacto_capital_usd"] == 2.20  # 2 * $1.10 costo
    assert pago.json()["impacto_ganancia_usd"] == 1.44  # (400/110 = 3.64) - 2.20
    assert len(pago.json()["pagos"]) == 1
    assert pago.json()["pagos"][0]["referencia_pago"] == "REF-1001"


def test_whatsapp_publicidad_oculta_sabores_agotados(client):
    productos = client.get("/api/admin/inventario/productos").json()
    paletas = next(p for p in productos if "Paletas" in p["nombre"])
    fresa = next(s for s in paletas["sabores"] if "Fresa" in s["nombre_sabor"])

    # Agotar Fresa poniendo stock en 0
    r = client.put(f"/api/admin/inventario/sabores/{fresa['id']}", json={"stock_actual": 0})
    assert r.status_code == 200

    pub = client.get("/api/admin/whatsapp/publicidad").json()
    assert "Fresa rellena" not in pub["mensaje"]
    assert "Brownie relleno" in pub["mensaje"]
    assert "Torta helada" in pub["mensaje"]


def test_soft_delete_producto_y_sabor_preserva_historial(client):
    vec = client.post("/api/admin/vecinos", json={"nombre": "Elena Historial"}).json()
    productos = client.get("/api/admin/inventario/productos").json()
    paletas = next(p for p in productos if "Paletas" in p["nombre"])
    fresa = next(s for s in paletas["sabores"] if "Fresa" in s["nombre_sabor"])
    jugo = next(p for p in productos if p["categoria"] == "jugos")
    jugo_naranja = jugo["sabores"][0]

    # Validar ajuste de stock con @field_validator (delta=0 rechazado, +1 aceptado)
    bad_delta = client.patch(f"/api/admin/inventario/sabores/{fresa['id']}/stock", json={"delta": 0})
    assert bad_delta.status_code == 422
    ok_delta = client.patch(f"/api/admin/inventario/sabores/{fresa['id']}/stock", json={"delta": 1})
    assert ok_delta.status_code == 200
    assert ok_delta.json()["stock_actual"] == fresa["stock_actual"] + 1

    # Crear fiado histórico que referencia ambos sabores antes de eliminarlos lógicamente
    f = client.post(
        "/api/admin/fiados/agregar",
        json={
            "id_vecino": vec["id"],
            "items": [
                {"id_sabor_variante": fresa["id"], "cantidad": 1},
                {"id_sabor_variante": jugo_naranja["id"], "cantidad": 1},
            ],
        },
    )
    assert f.status_code == 201

    # Borrado lógico de un sabor
    del_sabor = client.delete(f"/api/admin/inventario/sabores/{fresa['id']}")
    assert del_sabor.status_code == 204
    # Reintentar borrar el mismo sabor devuelve 404
    assert client.delete(f"/api/admin/inventario/sabores/{fresa['id']}").status_code == 404

    # Borrado lógico de un producto completo
    del_prod = client.delete(f"/api/admin/inventario/productos/{jugo['id']}")
    assert del_prod.status_code == 204

    # Ya no aparecen en catálogo activo ni en publicidad WhatsApp
    prods_activos = client.get("/api/admin/inventario/productos").json()
    assert all(p["id"] != jugo["id"] for p in prods_activos)
    paletas_now = next(p for p in prods_activos if p["id"] == paletas["id"])
    assert all(s["id"] != fresa["id"] for s in paletas_now["sabores"])

    pub = client.get("/api/admin/whatsapp/publicidad").json()
    assert "Fresa rellena" not in pub["mensaje"]

    # No se puede vender ni reponer un sabor borrado lógicamente
    r_vender_borrado = client.post(
        "/api/admin/fiados/agregar",
        json={"id_vecino": vec["id"], "items": [{"id_sabor_variante": fresa["id"], "cantidad": 1}]},
    )
    assert r_vender_borrado.status_code == 404
    r_reponer_borrado = client.post(
        "/api/admin/inventario/reponer",
        json={"items": [{"id_sabor_variante": fresa["id"], "cantidad": 5}], "origen": "carga_directa"},
    )
    assert r_reponer_borrado.status_code == 404

    # El fiado histórico se mantiene intacto
    fiados = client.get("/api/admin/fiados?estado=abierta").json()
    cuenta_elena = next(c for c in fiados if c["id_vecino"] == vec["id"])
    assert len(cuenta_elena["detalles"]) == 2
    assert cuenta_elena["saldo_pendiente_usd"] == 3.10


def test_flujo_unificado_cliente_eventual_y_cobro_inmediato(client):
    client.put("/api/admin/tasas/manual", json={"tasa_usd_bcv": 100, "tasa_eur_bcv": 108})
    productos = client.get("/api/admin/inventario/productos").json()
    torta = next(p for p in productos if "Torta" in p["nombre"])
    torta_sabor = torta["sabores"][0]
    hielo = next(p for p in productos if p["categoria"] == "hielo")
    hielo_sabor = hielo["sabores"][0]
    stock_torta_ini = torta_sabor["stock_actual"]
    stock_hielo_ini = hielo_sabor["stock_actual"]

    # Factura 1: cliente eventual con nombre rápido ($2.00, costo $1.20)
    ev1 = client.post(
        "/api/admin/fiados/agregar",
        json={
            "es_cliente_eventual": True,
            "cliente_eventual_nombre": "Visitante Piso 2",
            "items": [{"id_sabor_variante": torta_sabor["id"], "cantidad": 1}],
        },
    )
    assert ev1.status_code == 201
    c1 = ev1.json()
    assert c1["es_cliente_eventual"] is True
    assert c1["vecino_nombre"] == "Visitante Piso 2"
    assert c1["saldo_pendiente_usd"] == 2.00

    # Factura 2: segundo cliente eventual sin nombre -> NO se fusiona con Factura 1
    ev2 = client.post(
        "/api/admin/fiados/agregar",
        json={
            "es_cliente_eventual": True,
            "items": [{"id_sabor_variante": hielo_sabor["id"], "cantidad": 1}],
        },
    )
    assert ev2.status_code == 201
    c2 = ev2.json()
    assert c2["id"] != c1["id"]
    assert c2["es_cliente_eventual"] is True
    assert c2["vecino_nombre"] == "Cliente eventual"

    # El registro interno de cliente eventual no contamina el listado de vecinos guardados
    assert client.get("/api/admin/vecinos").json() == []

    # Stock descontado al instante para ambas facturas
    prods_after = client.get("/api/admin/inventario/productos").json()
    assert next(p for p in prods_after if p["id"] == torta["id"])["sabores"][0]["stock_actual"] == stock_torta_ini - 1
    assert next(p for p in prods_after if p["id"] == hielo["id"])["sabores"][0]["stock_actual"] == stock_hielo_ini - 1

    # Recibo listo para copiar/WhatsApp
    recibo = client.get(f"/api/admin/fiados/{c1['id']}/factura").json()
    assert "Visitante Piso 2" in recibo["mensaje"]
    assert recibo["total_usd"] == 2.00
    assert recibo["total_ves"] == 200.00

    # Cobro inmediato ("Registrar Pago ahora") sobre Factura 1
    bal_ini = client.get("/api/admin/tesoreria/balance").json()
    usd_id = next(c["id"] for c in bal_ini["cuentas"] if c["tipo"] == "efectivo_usd")
    pago = client.post(
        f"/api/admin/fiados/{c1['id']}/pagar",
        json={"pagos": [{"id_cuenta_destino": usd_id, "monto_recibido_nativo": 2.00}], "es_abono_parcial": False},
    )
    assert pago.status_code == 200
    assert pago.json()["estado_cuenta"] == "pagada"
    assert pago.json()["impacto_capital_usd"] == 1.20
    assert pago.json()["impacto_ganancia_usd"] == 0.80

    # Solo Factura 2 sigue abierta en Por Cobrar / Fiados
    abiertas = client.get("/api/admin/fiados?estado=abierta").json()
    assert [c["id"] for c in abiertas] == [c2["id"]]


def test_pago_mixto_multiples_billeteras_capital_first(client):
    # Tasa BCV = 100.00 Bs/USD
    client.put("/api/admin/tasas/manual", json={"tasa_usd_bcv": 100, "tasa_eur_bcv": 108})
    bal_ini = client.get("/api/admin/tesoreria/balance").json()
    banco_id = next(c["id"] for c in bal_ini["cuentas"] if c["tipo"] == "banco_ves")
    usd_id = next(c["id"] for c in bal_ini["cuentas"] if c["tipo"] == "efectivo_usd")

    productos = client.get("/api/admin/inventario/productos").json()
    torta = next(p for p in productos if "Torta" in p["nombre"])
    torta_sabor = torta["sabores"][0]

    # Generar factura por 1 Torta helada ($2.00, costo $1.20)
    cuenta = client.post(
        "/api/admin/fiados/agregar",
        json={
            "es_cliente_eventual": True,
            "cliente_eventual_nombre": "Pago Mixto Test",
            "items": [{"id_sabor_variante": torta_sabor["id"], "cantidad": 1}],
        },
    ).json()

    # 1. Rechazar liquidación total mixta por debajo del capital ($0.50 USD + 50 Bs = $1.00 < $1.20)
    bad = client.post(
        f"/api/admin/fiados/{cuenta['id']}/pagar",
        json={
            "pagos": [
                {"id_cuenta_destino": usd_id, "monto_recibido_nativo": 0.50},
                {"id_cuenta_destino": banco_id, "monto_recibido_nativo": 50.00},
            ],
            "es_abono_parcial": False,
        },
    )
    assert bad.status_code == 400

    # 2. Pago mixto válido con sobrepago en Bs.: $1.00 Efectivo USD + 110.00 Bs. Banco Bs. ($1.10) = $2.10
    ok = client.post(
        f"/api/admin/fiados/{cuenta['id']}/pagar",
        json={
            "pagos": [
                {"id_cuenta_destino": usd_id, "monto_recibido_nativo": 1.00},
                {"id_cuenta_destino": banco_id, "monto_recibido_nativo": 110.00, "referencia_pago": "PM-88421"},
            ],
            "es_abono_parcial": False,
        },
    )
    assert ok.status_code == 200
    body = ok.json()
    assert body["estado_cuenta"] == "pagada"
    assert body["saldo_pendiente_usd"] == 0.0
    assert body["moneda_recibida"] == "MIXTO"
    assert body["ingreso_usd_equivalente"] == 2.10
    assert body["impacto_capital_usd"] == 1.20
    assert body["impacto_ganancia_usd"] == 0.90  # $0.80 margen + $0.10 sobrepago
    assert len(body["pagos"]) == 2
    assert round(sum(p["impacto_capital_usd"] for p in body["pagos"]), 2) == 1.20
    assert round(sum(p["impacto_ganancia_usd"] for p in body["pagos"]), 2) == 0.90

    # Verificar saldos exactos 1:1 en billeteras y Libro Diario auditable
    bal_after = client.get("/api/admin/tesoreria/balance").json()
    b_usd = next(c for c in bal_after["cuentas"] if c["tipo"] == "efectivo_usd")
    b_ves = next(c for c in bal_after["cuentas"] if c["tipo"] == "banco_ves")
    assert b_usd["saldo_actual"] == 1.00
    assert b_ves["saldo_actual"] == 110.00
    assert bal_after["capital_liquido_usd"] == 1.20
    assert bal_after["ganancia_liquida_usd"] == 0.90

    movs = client.get("/api/admin/tesoreria/movimientos").json()
    pagos_mov = [m for m in movs if m["tipo_movimiento"] == "pago_fiado"]
    assert len(pagos_mov) == 2
    assert any(m["referencia_pago"] == "PM-88421" and m["monto_moneda_cuenta"] == 110.00 for m in pagos_mov)

    # 3. Verificar Comprar / Surtir desde Tesorería (cubre ruta reponer con bloqueo)
    rep = client.post(
        "/api/admin/inventario/reponer",
        json={
            "items": [{"id_sabor_variante": torta_sabor["id"], "cantidad": 2}],
            "origen": "compra_tesoreria",
            "id_cuenta_origen": usd_id,
            "monto_pagado_nativo": 1.00,
            "afecta_a": "capital",
        },
    )
    assert rep.status_code == 200
    assert rep.json()["stock_actual"] == torta_sabor["stock_actual"] + 1  # -1 vendido + 2 comprados


def test_consumo_propio_regalo_descuenta_stock_y_cubre_capital_desde_ganancia(client):
    client.put("/api/admin/tasas/manual", json={"tasa_usd_bcv": 100, "tasa_eur_bcv": 108})
    bal_ini = client.get("/api/admin/tesoreria/balance").json()
    usd_id = next(c["id"] for c in bal_ini["cuentas"] if c["tipo"] == "efectivo_usd")

    # Capital inicial $5.00 + ganancia $2.00 (2 bolsas de hielo costo $0.00) -> liquidez $7.00
    client.post(
        "/api/admin/tesoreria/movimientos",
        json={
            "tipo_movimiento": "inyeccion_capital",
            "id_cuenta_destino": usd_id,
            "monto": 5.00,
            "concepto": "Capital base",
        },
    )
    productos = client.get("/api/admin/inventario/productos").json()
    hielo_sabor = next(p for p in productos if p["categoria"] == "hielo")["sabores"][0]
    paletas = next(p for p in productos if "Paletas" in p["nombre"])
    fresa = paletas["sabores"][0]
    stock_fresa_ini = fresa["stock_actual"]

    fac_hielo = client.post(
        "/api/admin/fiados/agregar",
        json={"es_cliente_eventual": True, "items": [{"id_sabor_variante": hielo_sabor["id"], "cantidad": 2}]},
    ).json()
    client.post(
        f"/api/admin/fiados/{fac_hielo['id']}/pagar",
        json={"pagos": [{"id_cuenta_destino": usd_id, "monto_recibido_nativo": 2.00}], "es_abono_parcial": False},
    )

    # Regalar / consumir 1 paleta (costo $0.90): stock baja -1, Capital sube +$0.90, Ganancia baja -$0.90, billetera intacta
    reg = client.post(
        "/api/admin/inventario/consumo-propio",
        json={"items": [{"id_sabor_variante": fresa["id"], "cantidad": 1}], "motivo": "Para familiar"},
    )
    assert reg.status_code == 201
    body = reg.json()
    assert body["costo_total_usd"] == 0.90
    assert body["impacto_capital_usd"] == 0.90
    assert body["impacto_ganancia_usd"] == -0.90

    prods_after = client.get("/api/admin/inventario/productos").json()
    fresa_after = next(p for p in prods_after if p["id"] == paletas["id"])["sabores"][0]
    assert fresa_after["stock_actual"] == stock_fresa_ini - 1

    bal_after = client.get("/api/admin/tesoreria/balance").json()
    usd_wallet = next(c for c in bal_after["cuentas"] if c["tipo"] == "efectivo_usd")
    assert usd_wallet["saldo_actual"] == 7.00
    assert bal_after["capital_liquido_usd"] == 5.90
    assert bal_after["ganancia_liquida_usd"] == 1.10
    assert client.get("/api/admin/fiados?estado=abierta").json() == []


def test_reponer_lote_multi_sabor_en_un_solo_pago_con_comision(client):
    client.put("/api/admin/tasas/manual", json={"tasa_usd_bcv": 100, "tasa_eur_bcv": 108})
    bal_ini = client.get("/api/admin/tesoreria/balance").json()
    banco_id = next(c["id"] for c in bal_ini["cuentas"] if c["tipo"] == "banco_ves")

    client.post(
        "/api/admin/tesoreria/movimientos",
        json={
            "tipo_movimiento": "inyeccion_capital",
            "id_cuenta_destino": banco_id,
            "monto": 5000.00,
            "concepto": "Fondo banco",
        },
    )

    productos = client.get("/api/admin/inventario/productos").json()
    paletas = next(p for p in productos if "Paletas" in p["nombre"])
    s0, s1, s2 = paletas["sabores"][0], paletas["sabores"][1], paletas["sabores"][2]

    # Comprar 20 paletas repartidas en 3 sabores en 1 solo pago (1800 Bs + 5.40 Bs comisión = 1805.40 Bs)
    rep = client.post(
        "/api/admin/inventario/reponer",
        json={
            "items": [
                {"id_sabor_variante": s0["id"], "cantidad": 5},
                {"id_sabor_variante": s1["id"], "cantidad": 10},
                {"id_sabor_variante": s2["id"], "cantidad": 5},
            ],
            "origen": "compra_tesoreria",
            "id_cuenta_origen": banco_id,
            "monto_pagado_nativo": 1800.00,
            "monto_comision_nativo": 5.40,
            "afecta_a": "capital",
            "referencia_pago": "PM-LOTE-20",
        },
    )
    assert rep.status_code == 200
    assert rep.json()["total_unidades_agregadas"] == 20

    prods_after = client.get("/api/admin/inventario/productos").json()
    pal_after = next(p for p in prods_after if p["id"] == paletas["id"])
    stock_map = {s["id"]: s["stock_actual"] for s in pal_after["sabores"]}
    assert stock_map[s0["id"]] == s0["stock_actual"] + 5
    assert stock_map[s1["id"]] == s1["stock_actual"] + 10
    assert stock_map[s2["id"]] == s2["stock_actual"] + 5

    bal_after = client.get("/api/admin/tesoreria/balance").json()
    banco = next(c for c in bal_after["cuentas"] if c["tipo"] == "banco_ves")
    assert banco["saldo_actual"] == 3194.60

    movs = client.get("/api/admin/tesoreria/movimientos").json()
    compra_mov = next(m for m in movs if m["tipo_movimiento"] == "compra_inventario")
    assert compra_mov["monto_moneda_cuenta"] == 1805.40
    assert "1800.00 + 5.40 = 1805.40" in compra_mov["concepto"]


def test_retiro_capital_en_dos_partes_con_comision_pago_movil(client):
    client.put("/api/admin/tasas/manual", json={"tasa_usd_bcv": 100, "tasa_eur_bcv": 108})
    bal_ini = client.get("/api/admin/tesoreria/balance").json()
    banco_id = next(c["id"] for c in bal_ini["cuentas"] if c["tipo"] == "banco_ves")

    client.post(
        "/api/admin/tesoreria/movimientos",
        json={
            "tipo_movimiento": "inyeccion_capital",
            "id_cuenta_destino": banco_id,
            "monto": 2000.00,
            "concepto": "Capital inicial",
        },
    )

    ret = client.post(
        "/api/admin/tesoreria/movimientos",
        json={
            "tipo_movimiento": "retiro_capital",
            "id_cuenta_origen": banco_id,
            "monto": 1000.00,
            "monto_comision": 3.00,
            "concepto": "Pago mayorista",
            "referencia_pago": "PM-9910",
        },
    )
    assert ret.status_code == 201
    assert ret.json()["monto_total_moneda_cuenta"] == 1003.00

    bal_after = client.get("/api/admin/tesoreria/balance").json()
    banco = next(c for c in bal_after["cuentas"] if c["tipo"] == "banco_ves")
    assert banco["saldo_actual"] == 997.00

    movs = client.get("/api/admin/tesoreria/movimientos").json()
    ret_mov = next(m for m in movs if m["tipo_movimiento"] == "retiro_capital")
    assert ret_mov["monto_moneda_cuenta"] == 1003.00
    assert ret_mov["impacto_capital"] == -10.03
    assert "1000.00 + 3.00 = 1003.00" in ret_mov["concepto"]


def test_factura_con_delivery_personalizado_y_ganancia_100_porciento(client):
    client.put("/api/admin/tasas/manual", json={"tasa_usd_bcv": 100, "tasa_eur_bcv": 108})
    bal_ini = client.get("/api/admin/tesoreria/balance").json()
    usd_id = next(c["id"] for c in bal_ini["cuentas"] if c["tipo"] == "efectivo_usd")

    productos = client.get("/api/admin/inventario/productos").json()
    paletas = next(p for p in productos if "Paletas" in p["nombre"])
    fresa = paletas["sabores"][0]

    # 1 Paleta ($1.60, costo $0.90) + Delivery personalizado $1.50 = $3.10 total
    fac = client.post(
        "/api/admin/fiados/agregar",
        json={
            "es_cliente_eventual": True,
            "cliente_eventual_nombre": "Cliente Edificio B",
            "delivery_usd": 1.50,
            "items": [{"id_sabor_variante": fresa["id"], "cantidad": 1}],
        },
    )
    assert fac.status_code == 201
    cuenta = fac.json()
    assert cuenta["saldo_pendiente_usd"] == 3.10
    assert cuenta["costo_total_usd"] == 0.90
    assert len(cuenta["detalles"]) == 2
    det_del = next(d for d in cuenta["detalles"] if d["id_sabor_variante"] is None)
    assert det_del["descripcion_item"] == "🛵 Delivery"
    assert det_del["subtotal_usd"] == 1.50

    recibo = client.get(f"/api/admin/fiados/{cuenta['id']}/factura").json()
    assert "🛵 Delivery — 1,5$" in recibo["mensaje"]
    assert recibo["total_usd"] == 3.10
    assert recibo["total_ves"] == 310.00

    # Al cobrar $3.10: Capital $0.90, Ganancia $2.20 ($0.70 margen paleta + $1.50 delivery)
    pago = client.post(
        f"/api/admin/fiados/{cuenta['id']}/pagar",
        json={"pagos": [{"id_cuenta_destino": usd_id, "monto_recibido_nativo": 3.10}], "es_abono_parcial": False},
    )
    assert pago.status_code == 200
    assert pago.json()["impacto_capital_usd"] == 0.90
    assert pago.json()["impacto_ganancia_usd"] == 2.20


def test_efecto_cambiario_es_diario_y_no_acumula_historico(client):
    from datetime import datetime, timedelta, timezone
    from app import models

    # Simular historial de 3 días: hace 2 días (50), ayer (80), hoy (100)
    db = SessionLocal()
    try:
        now = datetime.now(timezone.utc)
        hace_2_dias = now - timedelta(days=2)
        ayer = now - timedelta(days=1)

        db.add(
            models.TasaCambio(
                fecha_valor_bcv=hace_2_dias.date(),
                tasa_usd_bcv=Decimal("50.0000"),
                tasa_eur_bcv=Decimal("54.0000"),
                fuente="bcv_oficial",
                es_manual=False,
                creado_en=hace_2_dias,
            )
        )
        db.add(
            models.TasaCambio(
                fecha_valor_bcv=ayer.date(),
                tasa_usd_bcv=Decimal("80.0000"),
                tasa_eur_bcv=Decimal("86.0000"),
                fuente="bcv_oficial",
                es_manual=False,
                creado_en=ayer,
            )
        )
        banco = db.query(models.CuentaFinanciera).filter_by(tipo="banco_ves").first()
        banco.saldo_actual = Decimal("10000.00")
        db.add(
            models.TransaccionLibroDiario(
                fecha=hace_2_dias,
                tipo_movimiento="inyeccion_capital",
                id_cuenta_destino=banco.id,
                moneda_operacion="VES",
                monto_moneda_cuenta=Decimal("10000.00"),
                tasa_bcv_aplicada=Decimal("50.0000"),
                monto_usd_equivalente=Decimal("200.00"),
                impacto_capital=Decimal("200.00"),
                impacto_ganancia=Decimal("0.00"),
                concepto="Capital hace 2 días",
            )
        )
        db.commit()
    finally:
        db.close()

    # Hoy la tasa sube de 80 (ayer) a 100 (hoy):
    # Históricamente 10.000 Bs pasaron de $200 a $100 (-$100), pero el efecto DIARIO (80 -> 100) es -$25.00 exactos
    client.put("/api/admin/tasas/manual", json={"tasa_usd_bcv": 100, "tasa_eur_bcv": 108})
    bal = client.get("/api/admin/tesoreria/balance").json()
    assert bal["tasa_usd_bcv_anterior"] == 80.0
    assert bal["ajuste_cambiario_usd"] == -25.0  # (10000/100 = 100) - (10000/80 = 125)

    # Ingresar 5.000 Bs adicionales HOY a tasa 100 NO debe alterar la pérdida diaria (-$25.00)
    banco_id = next(c["id"] for c in bal["cuentas"] if c["tipo"] == "banco_ves")
    client.post(
        "/api/admin/tesoreria/movimientos",
        json={
            "tipo_movimiento": "inyeccion_capital",
            "id_cuenta_destino": banco_id,
            "monto": 5000.00,
            "concepto": "Ingreso hoy a tasa de hoy",
        },
    )
    bal_after = client.get("/api/admin/tesoreria/balance").json()
    assert bal_after["ajuste_cambiario_usd"] == -25.0

    # Si hoy la tasa vuelve a ser igual a la de ayer (80 -> 80), el efecto diario es 0.00
    client.put("/api/admin/tasas/manual", json={"tasa_usd_bcv": 80, "tasa_eur_bcv": 86})
    bal_same = client.get("/api/admin/tesoreria/balance").json()
    assert bal_same["ajuste_cambiario_usd"] == 0.0


def test_libro_diario_paginado_busqueda_y_filtros_fecha(client):
    from datetime import datetime, timedelta, timezone
    from app import models
    from app.services.rates import CARACAS_TZ, today_caracas

    client.put("/api/admin/tasas/manual", json={"tasa_usd_bcv": 100, "tasa_eur_bcv": 108})
    bal = client.get("/api/admin/tesoreria/balance").json()
    banco_id = next(c["id"] for c in bal["cuentas"] if c["tipo"] == "banco_ves")
    usd_id = next(c["id"] for c in bal["cuentas"] if c["tipo"] == "efectivo_usd")

    # 1. Crear factura a vecino con producto específico ("Torta helada") y pagarla -> genera 1 pago_fiado
    vec = client.post("/api/admin/vecinos", json={"nombre": "Lucia Busqueda"}).json()
    productos = client.get("/api/admin/inventario/productos").json()
    torta = next(p for p in productos if "Torta" in p["nombre"])
    torta_sabor = torta["sabores"][0]

    cuenta = client.post(
        "/api/admin/fiados/agregar",
        json={"id_vecino": vec["id"], "items": [{"id_sabor_variante": torta_sabor["id"], "cantidad": 1}]},
    ).json()
    p_resp = client.post(
        f"/api/admin/fiados/{cuenta['id']}/pagar",
        json={
            "pagos": [{"id_cuenta_destino": banco_id, "monto_recibido_nativo": 200.00, "referencia_pago": "REF-TORTA-99"}],
            "es_abono_parcial": False,
        },
    )
    assert p_resp.status_code == 200

    # 2. Crear 12 inyecciones adicionales para probar paginación (total 13 asientos hoy)
    for i in range(12):
        r = client.post(
            "/api/admin/tesoreria/movimientos",
            json={
                "tipo_movimiento": "inyeccion_capital",
                "id_cuenta_destino": usd_id,
                "monto": 1.00 + i,
                "concepto": f"Aporte prueba #{i + 1}",
            },
        )
        assert r.status_code == 201

    # 3. Insertar 1 asiento antiguo (hace 45 días) y 1 muy antiguo (hace 120 días) para probar períodos y día específico
    hoy = today_caracas()
    d_45 = hoy - timedelta(days=45)
    d_120 = hoy - timedelta(days=120)
    db = SessionLocal()
    try:
        for d_target, label, amt in [
            (d_45, "Movimiento hace 45 dias", Decimal("7.77")),
            (d_120, "Movimiento hace 120 dias", Decimal("9.99")),
        ]:
            dt_utc = datetime(d_target.year, d_target.month, d_target.day, 12, 0, tzinfo=CARACAS_TZ).astimezone(timezone.utc)
            db.add(
                models.TransaccionLibroDiario(
                    fecha=dt_utc.replace(tzinfo=None),
                    tipo_movimiento="inyeccion_capital",
                    id_cuenta_destino=usd_id,
                    moneda_operacion="USD",
                    monto_moneda_cuenta=amt,
                    tasa_bcv_aplicada=Decimal("100.0000"),
                    monto_usd_equivalente=amt,
                    impacto_capital=amt,
                    impacto_ganancia=Decimal("0.00"),
                    concepto=label,
                )
            )
        db.commit()
    finally:
        db.close()

    # Paginación: 15 totales, page_size=10 -> página 1 tiene 10, página 2 tiene 5
    p1 = client.get("/api/admin/tesoreria/movimientos/paginado?page=1&page_size=10").json()
    assert p1["total"] == 15
    assert p1["total_pages"] == 2
    assert len(p1["items"]) == 10

    p2 = client.get("/api/admin/tesoreria/movimientos/paginado?page=2&page_size=10").json()
    assert p2["page"] == 2
    assert len(p2["items"]) == 5

    # Búsqueda por nombre de cliente
    q_cli = client.get("/api/admin/tesoreria/movimientos/paginado?q=Lucia").json()
    assert q_cli["total"] == 1
    assert q_cli["items"][0]["referencia_pago"] == "REF-TORTA-99"

    # Búsqueda por nombre de producto dentro de un pago_fiado (vía DetalleCuentaVecino)
    q_prod = client.get("/api/admin/tesoreria/movimientos/paginado?q=Torta").json()
    assert q_prod["total"] == 1
    assert "Lucia Busqueda" in q_prod["items"][0]["concepto"]

    # Búsqueda por monto exacto en formato coma venezolana ("7,77")
    q_amt = client.get("/api/admin/tesoreria/movimientos/paginado?q=7,77").json()
    assert q_amt["total"] == 1
    assert q_amt["items"][0]["concepto"] == "Movimiento hace 45 dias"

    # Filtro por período "hoy" (13), "trimestre" (14: hoy + hace 45d) y "anio" (15: todos)
    assert client.get("/api/admin/tesoreria/movimientos/paginado?periodo=hoy").json()["total"] == 13
    assert client.get("/api/admin/tesoreria/movimientos/paginado?periodo=trimestre").json()["total"] == 14
    assert client.get("/api/admin/tesoreria/movimientos/paginado?periodo=anio").json()["total"] == 15

    # Filtro por día específico (solo fecha_desde = d_45)
    q_day = client.get(f"/api/admin/tesoreria/movimientos/paginado?fecha_desde={d_45.isoformat()}").json()
    assert q_day["total"] == 1
    assert q_day["items"][0]["concepto"] == "Movimiento hace 45 dias"

    # Filtro por rango de fechas (d_120 .. d_45 -> 2 registros)
    q_range = client.get(
        f"/api/admin/tesoreria/movimientos/paginado?fecha_desde={d_120.isoformat()}&fecha_hasta={d_45.isoformat()}"
    ).json()
    assert q_range["total"] == 2

    # Filtro por una etiqueta (pago_fiado -> 1) y por múltiples etiquetas (pago_fiado,inyeccion_capital -> 15)
    q_tag_one = client.get("/api/admin/tesoreria/movimientos/paginado?tipo_movimiento=pago_fiado").json()
    assert q_tag_one["total"] == 1
    assert q_tag_one["items"][0]["tipo_movimiento"] == "pago_fiado"

    q_tag_multi = client.get(
        "/api/admin/tesoreria/movimientos/paginado?tipo_movimiento=pago_fiado,inyeccion_capital"
    ).json()
    assert q_tag_multi["total"] == 15

    q_tag_empty = client.get("/api/admin/tesoreria/movimientos/paginado?tipo_movimiento=gasto_operativo").json()
    assert q_tag_empty["total"] == 0


def test_inyeccion_ganancia_reclasificacion_y_desborde_automatico(client):
    client.put("/api/admin/tasas/manual", json={"tasa_usd_bcv": 100, "tasa_eur_bcv": 108})
    bal_ini = client.get("/api/admin/tesoreria/balance").json()
    usd_id = next(c["id"] for c in bal_ini["cuentas"] if c["tipo"] == "efectivo_usd")

    # 1. Inyección a Capital ($11.25) e Inyección directa a Ganancia ($9.00) -> liquidez $20.25
    r_cap = client.post(
        "/api/admin/tesoreria/movimientos",
        json={
            "tipo_movimiento": "inyeccion_capital",
            "id_cuenta_destino": usd_id,
            "monto": 11.25,
            "concepto": "Capital inicial",
        },
    )
    assert r_cap.status_code == 201

    r_gan = client.post(
        "/api/admin/tesoreria/movimientos",
        json={
            "tipo_movimiento": "inyeccion_ganancia",
            "id_cuenta_destino": usd_id,
            "monto": 9.00,
            "concepto": "Ingreso extra a ganancia",
        },
    )
    assert r_gan.status_code == 201

    b1 = client.get("/api/admin/tesoreria/balance").json()
    assert b1["capital_liquido_usd"] == 11.25
    assert b1["ganancia_liquida_usd"] == 9.00

    # 2. Desborde Ganancia -> Capital: retiro de $12.00 desde Ganancia (solo hay $9.00) -> $9.00 Gan + $3.00 Cap
    r_burger = client.post(
        "/api/admin/tesoreria/movimientos",
        json={
            "tipo_movimiento": "retiro_ganancia",
            "id_cuenta_origen": usd_id,
            "monto": 12.00,
            "concepto": "Hamburguesa",
        },
    )
    assert r_burger.status_code == 201
    jb = r_burger.json()
    assert jb["impacto_ganancia_usd"] == -9.00
    assert jb["impacto_capital_usd"] == -3.00
    assert jb["desborde_usd"] == 3.00

    b2 = client.get("/api/admin/tesoreria/balance").json()
    assert b2["capital_liquido_usd"] == 8.25
    assert b2["ganancia_liquida_usd"] == 0.00
    assert b2["liquidez_total_usd"] == 8.25

    # 3. Reclasificación manual Capital -> Ganancia ($5.00 sin mover billeteras)
    r_c2g = client.post(
        "/api/admin/tesoreria/movimientos",
        json={
            "tipo_movimiento": "capital_a_ganancia",
            "monto": 5.00,
            "concepto": "Ajuste manual cap a gan",
        },
    )
    assert r_c2g.status_code == 201

    b3 = client.get("/api/admin/tesoreria/balance").json()
    assert b3["capital_liquido_usd"] == 3.25
    assert b3["ganancia_liquida_usd"] == 5.00
    assert b3["liquidez_total_usd"] == 8.25

    # 4. Desborde Capital -> Ganancia: compra/retiro de $6.00 desde Capital (solo hay $3.25) -> $3.25 Cap + $2.75 Gan
    r_compra = client.post(
        "/api/admin/tesoreria/movimientos",
        json={
            "tipo_movimiento": "retiro_capital",
            "id_cuenta_origen": usd_id,
            "monto": 6.00,
            "concepto": "Compra grande mercancía",
        },
    )
    assert r_compra.status_code == 201
    jc = r_compra.json()
    assert jc["impacto_capital_usd"] == -3.25
    assert jc["impacto_ganancia_usd"] == -2.75
    assert jc["desborde_usd"] == 2.75

    b4 = client.get("/api/admin/tesoreria/balance").json()
    assert b4["capital_liquido_usd"] == 0.00
    assert b4["ganancia_liquida_usd"] == 2.25
    assert b4["liquidez_total_usd"] == 2.25


def test_montos_en_n_partes_tesoreria_y_compra_lote(client):
    client.put("/api/admin/tasas/manual", json={"tasa_usd_bcv": 100, "tasa_eur_bcv": 108})
    bal_ini = client.get("/api/admin/tesoreria/balance").json()
    banco_id = next(c["id"] for c in bal_ini["cuentas"] if c["tipo"] == "banco_ves")

    # 1. Inyección en 3 partes (1000 + 500 + 250 = 1750 Bs = $17.50)
    r_inj = client.post(
        "/api/admin/tesoreria/movimientos",
        json={
            "tipo_movimiento": "inyeccion_capital",
            "id_cuenta_destino": banco_id,
            "partes_monto": [1000, 500, 250],
            "concepto": "Aporte fraccionado",
        },
    )
    assert r_inj.status_code == 201
    assert r_inj.json()["monto_total_moneda_cuenta"] == 1750.00

    # 2. Retiro de capital en 4 partes (300 + 150 + 50 + 2.50 = 502.50 Bs = $5.03)
    r_ret = client.post(
        "/api/admin/tesoreria/movimientos",
        json={
            "tipo_movimiento": "retiro_capital",
            "id_cuenta_origen": banco_id,
            "partes_monto": [300, 150, 50, 2.50],
            "concepto": "Gasto multi-cuota",
        },
    )
    assert r_ret.status_code == 201
    assert r_ret.json()["monto_total_moneda_cuenta"] == 502.50

    # 3. Compra de lote en inventario en 3 partes (400 + 200 + 3.00 = 603.00 Bs)
    productos = client.get("/api/admin/inventario/productos").json()
    paletas = next(p for p in productos if "Paletas" in p["nombre"])
    s0, s1 = paletas["sabores"][0], paletas["sabores"][1]
    r_rep = client.post(
        "/api/admin/inventario/reponer",
        json={
            "items": [
                {"id_sabor_variante": s0["id"], "cantidad": 4},
                {"id_sabor_variante": s1["id"], "cantidad": 6},
            ],
            "origen": "compra_tesoreria",
            "id_cuenta_origen": banco_id,
            "partes_monto": [400, 200, 3.00],
            "afecta_a": "capital",
        },
    )
    assert r_rep.status_code == 200
    assert r_rep.json()["total_unidades_agregadas"] == 10

    bal_after = client.get("/api/admin/tesoreria/balance").json()
    banco = next(c for c in bal_after["cuentas"] if c["tipo"] == "banco_ves")
    assert banco["saldo_actual"] == 644.50  # 1750 - 502.50 - 603.00

    movs = client.get("/api/admin/tesoreria/movimientos").json()
    compra_mov = next(m for m in movs if m["tipo_movimiento"] == "compra_inventario")
    assert "400.00 + 200.00 + 3.00 = 603.00" in compra_mov["concepto"]


def test_rollback_atomico_compra_lote_cobro_mixto_regalo_y_anulacion_factura(client):
    client.put("/api/admin/tasas/manual", json={"tasa_usd_bcv": 100, "tasa_eur_bcv": 108})
    bal_ini = client.get("/api/admin/tesoreria/balance").json()
    banco_id = next(c["id"] for c in bal_ini["cuentas"] if c["tipo"] == "banco_ves")
    usd_id = next(c["id"] for c in bal_ini["cuentas"] if c["tipo"] == "efectivo_usd")

    # Capital base: 2000 Bs ($20.00) + $5.00 USD -> liquidez $25.00
    client.post(
        "/api/admin/tesoreria/movimientos",
        json={"tipo_movimiento": "inyeccion_capital", "id_cuenta_destino": banco_id, "monto": 2000, "concepto": "Base Bs"},
    )
    client.post(
        "/api/admin/tesoreria/movimientos",
        json={"tipo_movimiento": "inyeccion_capital", "id_cuenta_destino": usd_id, "monto": 5, "concepto": "Base USD"},
    )

    productos = client.get("/api/admin/inventario/productos").json()
    paletas = next(p for p in productos if "Paletas" in p["nombre"])
    s0, s1 = paletas["sabores"][0], paletas["sabores"][1]
    stock0_ini, stock1_ini = s0["stock_actual"], s1["stock_actual"]

    # --- A. Rollback de Compra de Lote ---
    client.post(
        "/api/admin/inventario/reponer",
        json={
            "items": [
                {"id_sabor_variante": s0["id"], "cantidad": 5},
                {"id_sabor_variante": s1["id"], "cantidad": 3},
            ],
            "origen": "compra_tesoreria",
            "id_cuenta_origen": banco_id,
            "partes_monto": [700, 20],
            "afecta_a": "capital",
        },
    )
    movs = client.get("/api/admin/tesoreria/movimientos").json()
    compra_tx = next(m for m in movs if m["tipo_movimiento"] == "compra_inventario")

    rev_compra = client.post(f"/api/admin/tesoreria/movimientos/{compra_tx['id']}/revertir")
    assert rev_compra.status_code == 200
    assert rev_compra.json()["stock_ajustado"] is True
    assert rev_compra.json()["transacciones_eliminadas"] == 1

    # Stock y saldo banco restaurados al 100%
    p_after_c = next(p for p in client.get("/api/admin/inventario/productos").json() if p["id"] == paletas["id"])
    s_map = {s["id"]: s["stock_actual"] for s in p_after_c["sabores"]}
    assert s_map[s0["id"]] == stock0_ini
    assert s_map[s1["id"]] == stock1_ini
    b_after_c = client.get("/api/admin/tesoreria/balance").json()
    assert next(c for c in b_after_c["cuentas"] if c["id"] == banco_id)["saldo_actual"] == 2000.00
    assert b_after_c["capital_liquido_usd"] == 25.00

    # --- B. Rollback de Cobro Mixto (Efectivo USD + Banco Bs.) reabre la factura ---
    vec = client.post("/api/admin/vecinos", json={"nombre": "Pedro Rollback", "casa_apto": "2-B"}).json()
    cuenta = client.post(
        "/api/admin/fiados/agregar",
        json={"id_vecino": vec["id"], "items": [{"id_sabor_variante": s0["id"], "cantidad": 2}]},  # $3.20 (costo $1.80)
    ).json()
    assert cuenta["saldo_pendiente_usd"] == 3.20

    pago = client.post(
        f"/api/admin/fiados/{cuenta['id']}/pagar",
        json={
            "pagos": [
                {"id_cuenta_destino": usd_id, "monto_recibido_nativo": 1.20},
                {"id_cuenta_destino": banco_id, "monto_recibido_nativo": 200.00, "referencia_pago": "PM-RB"},
            ],
            "es_abono_parcial": False,
        },
    )
    assert pago.status_code == 200
    assert pago.json()["estado_cuenta"] == "pagada"

    # Revertir cualquiera de los dos asientos del pago mixto revierte ambos en bloque y reabre la cuenta
    movs_p = client.get("/api/admin/tesoreria/movimientos").json()
    pago_tx = next(m for m in movs_p if m["tipo_movimiento"] == "pago_fiado")
    rev_pago = client.post(f"/api/admin/tesoreria/movimientos/{pago_tx['id']}/revertir")
    assert rev_pago.status_code == 200
    assert rev_pago.json()["transacciones_eliminadas"] == 2
    assert rev_pago.json()["cuenta_vecino_reabierta"] is True

    # Billeteras y Capital/Ganancia exactamente como antes del cobro
    b_after_p = client.get("/api/admin/tesoreria/balance").json()
    assert next(c for c in b_after_p["cuentas"] if c["id"] == banco_id)["saldo_actual"] == 2000.00
    assert next(c for c in b_after_p["cuentas"] if c["id"] == usd_id)["saldo_actual"] == 5.00
    assert b_after_p["capital_liquido_usd"] == 25.00
    assert b_after_p["ganancia_liquida_usd"] == 0.00

    # La factura volvió a Por Cobrar / Fiados con saldo completo $3.20
    abiertas = client.get("/api/admin/fiados?estado=abierta").json()
    c_reabierta = next(c for c in abiertas if c["id"] == cuenta["id"])
    assert c_reabierta["saldo_pendiente_usd"] == 3.20

    # --- C. Anulación de Factura Abierta restaura el stock ---
    anul = client.delete(f"/api/admin/fiados/{cuenta['id']}/anular")
    assert anul.status_code == 200
    assert client.get("/api/admin/fiados?estado=abierta").json() == []
    p_after_a = next(p for p in client.get("/api/admin/inventario/productos").json() if p["id"] == paletas["id"])
    assert next(s for s in p_after_a["sabores"] if s["id"] == s0["id"])["stock_actual"] == stock0_ini

    # --- D. Rollback de Regalo / Consumo Propio ---
    client.post(
        "/api/admin/tesoreria/movimientos",
        json={"tipo_movimiento": "inyeccion_ganancia", "id_cuenta_destino": usd_id, "monto": 3.00, "concepto": "Ganancia"},
    )
    client.post(
        "/api/admin/inventario/consumo-propio",
        json={"items": [{"id_sabor_variante": s0["id"], "cantidad": 1}], "motivo": "Prueba rollback"},
    )
    movs_r = client.get("/api/admin/tesoreria/movimientos").json()
    reg_tx = next(m for m in movs_r if m["tipo_movimiento"] == "consumo_propio")
    rev_reg = client.post(f"/api/admin/tesoreria/movimientos/{reg_tx['id']}/revertir")
    assert rev_reg.status_code == 200
    assert rev_reg.json()["stock_ajustado"] is True

    p_after_r = next(p for p in client.get("/api/admin/inventario/productos").json() if p["id"] == paletas["id"])
    assert next(s for s in p_after_r["sabores"] if s["id"] == s0["id"])["stock_actual"] == stock0_ini
    b_after_r = client.get("/api/admin/tesoreria/balance").json()
    assert b_after_r["capital_liquido_usd"] == 25.00
    assert b_after_r["ganancia_liquida_usd"] == 3.00


def test_editar_vecino_y_formato_recibo_whatsapp_v13(client):
    import re

    client.put("/api/admin/tasas/manual", json={"tasa_usd_bcv": 100, "tasa_eur_bcv": 108})

    # 1. Crear y editar datos de un vecino
    v = client.post(
        "/api/admin/vecinos",
        json={"nombre": "Ana Inicial", "telefono": "0414-0000000", "casa_apto": "1-A"},
    ).json()
    v_upd = client.put(
        f"/api/admin/vecinos/{v['id']}",
        json={
            "nombre": "Ana Actualizada",
            "telefono": "0424-1112233",
            "casa_apto": "4-C",
            "notas": "Prefiere delivery",
        },
    )
    assert v_upd.status_code == 200
    vd = v_upd.json()
    assert vd["nombre"] == "Ana Actualizada"
    assert vd["telefono"] == "0424-1112233"
    assert vd["casa_apto"] == "4-C"
    assert vd["notas"] == "Prefiere delivery"

    # Crear perfil Pago Móvil con alias interno que NO debe aparecer en la factura al cliente
    pm = client.post(
        "/api/admin/pagos-moviles",
        json={
            "alias": "Alias Interno Secreto BNC",
            "banco": "0191 - BNC",
            "cedula_rif": "V-12345678",
            "telefono": "0412-5556677",
            "es_predeterminado": True,
        },
    )
    assert pm.status_code == 201
    pm_id = pm.json()["id"]

    # 2. Facturar 2 sabores de Paletas + 1 Refresco
    productos = client.get("/api/admin/inventario/productos").json()
    paletas = next(p for p in productos if "Paletas" in p["nombre"])
    fresa = next(s for s in paletas["sabores"] if "Fresa" in s["nombre_sabor"])
    brownie = next(s for s in paletas["sabores"] if "Brownie" in s["nombre_sabor"])

    cuenta = client.post(
        "/api/admin/fiados/agregar",
        json={
            "id_vecino": v["id"],
            "items": [
                {"id_sabor_variante": fresa["id"], "cantidad": 1},
                {"id_sabor_variante": brownie["id"], "cantidad": 2},
            ],
        },
    ).json()

    # Verificar etiquetas compactas en API (sin repetir "Paletas artesanales rellenas")
    descs = [d["descripcion_item"] for d in cuenta["detalles"]]
    assert all("Paletas artesanales" not in d for d in descs)
    assert any("Fresa" in d and "🍦" in d for d in descs)
    assert any("Brownie" in d and "🍦" in d for d in descs)

    # Verificar recibo WhatsApp: sin nombre repetitivo, fecha [DD MES], sin alias interno de Pago Móvil
    recibo = client.get(f"/api/admin/fiados/{cuenta['id']}/factura?id_pago_movil={pm_id}").json()
    msg = recibo["mensaje"]
    assert "Paletas artesanales" not in msg
    assert "Fresa" in msg and "Brownie" in msg
    assert re.search(r"\[\d{2} (ENE|FEB|MAR|ABR|MAY|JUN|JUL|AGO|SEP|OCT|NOV|DIC)\]", msg)
    assert "Alias Interno Secreto BNC" not in msg
    assert "💳 *Datos de Pago Móvil:*" in msg
    assert "0191 - BNC" in msg


def test_magic_link_codigo_6_digitos_y_proteccion_intentos(client):
    anon = TestClient(app)

    # 1. Solicitar acceso en modo local: devuelve link + código de 6 dígitos
    r = anon.post("/api/auth/magic-link", json={"email": "owner@test.local"})
    assert r.status_code == 200
    body = r.json()
    assert body["dev_magic_link"] is not None
    assert body["dev_otp_code"] is not None and len(body["dev_otp_code"]) == 6
    token = body["dev_magic_link"].split("token=")[1]
    otp = body["dev_otp_code"]

    # 2. Código incorrecto rechazado
    bad = anon.post("/api/auth/verify-code", json={"email": "owner@test.local", "code": "000000" if otp != "000000" else "999999"})
    assert bad.status_code == 401

    # 3. Verificar con el código de 6 dígitos (con espacio intermedio como en el correo)
    ok = anon.post("/api/auth/verify-code", json={"email": "owner@test.local", "code": f"{otp[:3]} {otp[3:]}"})
    assert ok.status_code == 200
    assert ok.json()["authenticated"] is True
    assert ok.json()["email"] == "owner@test.local"

    # 4. Usar el código consume automáticamente el Magic Link hermano (un solo uso)
    reuse_link = anon.post("/api/auth/verify", json={"token": token})
    assert reuse_link.status_code == 401

    # 5. Bloqueo tras 5 intentos fallidos de código
    r2 = anon.post("/api/auth/magic-link", json={"email": "owner@test.local"}).json()
    wrong_otp = "111111" if r2["dev_otp_code"] != "111111" else "222222"
    for _ in range(5):
        resp_fail = anon.post("/api/auth/verify-code", json={"email": "owner@test.local", "code": wrong_otp})
        assert resp_fail.status_code == 401
    # El 6to intento incluso con el código correcto ya fue bloqueado
    resp_locked = anon.post("/api/auth/verify-code", json={"email": "owner@test.local", "code": r2["dev_otp_code"]})
    assert resp_locked.status_code == 401


def test_magic_link_produccion_rate_limit_multi_admin_y_proveedores(client, monkeypatch):
    from app.config import Settings
    from app.services import auth as auth_svc

    prod_cfg = Settings(
        app_env="production",
        app_base_url="https://app.migueltafuro.com",
        jwt_secret_key="x" * 48,
        admin_email="owner@migueltafuro.com, socio@migueltafuro.com",
        email_provider="resend",
        resend_api_key="re_test_123",
        email_from="Ávila Ledger <acceso@migueltafuro.com>",
    )

    sent_payloads = []

    class FakeResp:
        status_code = 200
        text = '{"id":"em_123"}'

    def fake_httpx_post(url, headers=None, json=None, timeout=None):
        sent_payloads.append({"url": url, "headers": headers, "json": json})
        return FakeResp()

    monkeypatch.setattr(auth_svc.httpx, "post", fake_httpx_post)

    db = SessionLocal()
    try:
        # 1. Correo secundario autorizado envía vía Resend API y NUNCA expone dev_link/dev_otp en producción
        dev_link, dev_otp, email_sent = auth_svc.request_magic_link("socio@migueltafuro.com", db, prod_cfg)
        assert email_sent is True
        assert dev_link is None
        assert dev_otp is None
        assert len(sent_payloads) == 1
        assert sent_payloads[0]["url"] == "https://api.resend.com/emails"
        assert sent_payloads[0]["json"]["to"] == ["socio@migueltafuro.com"]
        assert "https://app.migueltafuro.com/?token=" in sent_payloads[0]["json"]["text"]

        # 2. Rate-limit inmediato en producción (cooldown de 30s -> HTTP 429)
        with pytest.raises(Exception) as exc_info:
            auth_svc.request_magic_link("socio@migueltafuro.com", db, prod_cfg)
        assert getattr(exc_info.value, "status_code", None) == 429

        # 3. Correo no autorizado retorna silenciosamente (sin enumeración de usuarios)
        d_l, d_o, e_s = auth_svc.request_magic_link("intruso@otro.com", db, prod_cfg)
        assert (d_l, d_o, e_s) == (None, None, False)

        # 4. SMTP SSL (puerto 465) usa SMTP_SSL
        smtp_ssl_calls = []

        class FakeSMTPSSL:
            def __init__(self, host, port, timeout=None):
                smtp_ssl_calls.append(("init", host, port))
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def login(self, u, p):
                smtp_ssl_calls.append(("login", u))
            def send_message(self, msg):
                smtp_ssl_calls.append(("send", msg["To"]))

        monkeypatch.setattr(auth_svc.smtplib, "SMTP_SSL", FakeSMTPSSL)
        smtp_cfg = Settings(
            app_env="production",
            app_base_url="https://app.migueltafuro.com",
            jwt_secret_key="y" * 48,
            admin_email="owner@migueltafuro.com",
            email_provider="smtp",
            smtp_host="smtp.gmail.com",
            smtp_port=465,
            smtp_user="owner@gmail.com",
            smtp_password="app_password_test",
            smtp_use_tls=False,
        )
        ok_smtp, prov = auth_svc.send_magic_link_email("owner@migueltafuro.com", "https://app.migueltafuro.com/?token=abc", "123456", smtp_cfg)
        assert ok_smtp is True
        assert prov == "smtp"
        assert ("init", "smtp.gmail.com", 465) in smtp_ssl_calls
        assert ("send", "owner@migueltafuro.com") in smtp_ssl_calls
    finally:
        db.close()
