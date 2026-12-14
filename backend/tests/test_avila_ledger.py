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
    v1 = client.post(
        "/api/admin/ventas/contado",
        json={
            "items": [{"id_sabor_variante": fresa["id"], "cantidad": 1}],
            "id_cuenta_destino": banco_id,
            "monto_recibido_nativo": 200,
        },
    )
    assert v1.status_code == 201
    d1 = v1.json()
    assert d1["monto_recibido_nativo"] == 200.0
    assert d1["impacto_capital_usd"] == 0.90
    assert d1["impacto_ganancia_usd"] == 1.10  # $2.00 - $0.90

    # 2. Descuento por redondeo: 1 paleta ($1.60 = 160 Bs), se acuerda 150 Bs ($1.50 >= costo $0.90)
    v2 = client.post(
        "/api/admin/ventas/contado",
        json={
            "items": [{"id_sabor_variante": fresa["id"], "cantidad": 1}],
            "id_cuenta_destino": banco_id,
            "monto_recibido_nativo": 150,
        },
    )
    assert v2.status_code == 201
    d2 = v2.json()
    assert d2["impacto_capital_usd"] == 0.90
    assert d2["impacto_ganancia_usd"] == 0.60

    # 3. Rechazar monto por debajo del costo de capital ($0.90 = 90 Bs)
    v_bad = client.post(
        "/api/admin/ventas/contado",
        json={
            "items": [{"id_sabor_variante": fresa["id"], "cantidad": 1}],
            "id_cuenta_destino": banco_id,
            "monto_recibido_nativo": 80,
        },
    )
    assert v_bad.status_code == 400

    # Verificar stock descontado exactamente en 2 (solo v1 y v2)
    productos_despues = client.get("/api/admin/inventario/productos").json()
    fresa_despues = next(p for p in productos_despues if p["id"] == paleta_prod["id"])["sabores"][0]
    assert fresa_despues["stock_actual"] == stock_inicial - 2


def test_hielo_zero_cost_is_100_percent_profit(client):
    client.put("/api/admin/tasas/manual", json={"tasa_usd_bcv": 100, "tasa_eur_bcv": 108})
    bal = client.get("/api/admin/tesoreria/balance").json()
    usd_id = next(c["id"] for c in bal["cuentas"] if c["tipo"] == "efectivo_usd")

    productos = client.get("/api/admin/inventario/productos").json()
    hielo = next(p for p in productos if p["categoria"] == "hielo")
    hielo_sabor = hielo["sabores"][0]

    v = client.post(
        "/api/admin/ventas/contado",
        json={
            "items": [{"id_sabor_variante": hielo_sabor["id"], "cantidad": 2}],
            "id_cuenta_destino": usd_id,
            "monto_recibido_nativo": 2.00,
        },
    )
    assert v.status_code == 201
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
        json={"id_cuenta_destino": banco_id, "monto_recibido_nativo": 400, "es_abono_parcial": False},
    )
    assert pago.status_code == 200
    assert pago.json()["estado_cuenta"] == "pagada"
    assert pago.json()["impacto_capital_usd"] == 2.20  # 2 * $1.10 costo
    assert pago.json()["impacto_ganancia_usd"] == 1.44  # (400/110 = 3.64) - 2.20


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
