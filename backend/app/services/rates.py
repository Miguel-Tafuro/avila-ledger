import logging
import re
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Optional, Tuple

import httpx
from bs4 import BeautifulSoup
from sqlalchemy.orm import Session

from ..models import TasaCambio

logger = logging.getLogger("avila_ledger.rates")

CARACAS_TZ = timezone(timedelta(hours=-4))
MESES_ES = {
    "enero": 1,
    "febrero": 2,
    "marzo": 3,
    "abril": 4,
    "mayo": 5,
    "junio": 6,
    "julio": 7,
    "agosto": 8,
    "septiembre": 9,
    "setiembre": 9,
    "octubre": 10,
    "noviembre": 11,
    "diciembre": 12,
}


def today_caracas() -> date:
    return datetime.now(CARACAS_TZ).date()


def _parse_venezuelan_number(raw_text: str) -> Optional[Decimal]:
    cleaned = re.sub(r"[^\d,\.]", "", raw_text.strip())
    if not cleaned:
        return None
    # Formato BCV oficial suele venir como 52,45120000
    if "," in cleaned and "." in cleaned:
        cleaned = cleaned.replace(".", "").replace(",", ".")
    elif "," in cleaned:
        cleaned = cleaned.replace(",", ".")
    try:
        val = Decimal(cleaned).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
        return val if val > 0 else None
    except Exception:
        return None


def _parse_bcv_fecha_valor(raw_text: str) -> Optional[date]:
    match = re.search(r"(\d{1,2})\s+([A-Za-záéíóúñÁÉÍÓÚÑ]+)\s+(\d{4})", raw_text)
    if not match:
        return None
    day = int(match.group(1))
    month_name = match.group(2).lower()
    year = int(match.group(3))
    month = MESES_ES.get(month_name)
    if not month:
        return None
    try:
        return date(year, month, day)
    except ValueError:
        return None


async def _fetch_bcv_direct(client: httpx.AsyncClient) -> Tuple[Optional[Decimal], Optional[Decimal], Optional[date]]:
    """
    Consulta directamente bcv.org.ve para capturar USD, EUR y la Fecha Valor oficial
    (los fines de semana BCV publica allí la tasa válida para el lunes).
    """
    try:
        resp = await client.get("https://www.bcv.org.ve/", headers={"User-Agent": "Mozilla/5.0"})
        if resp.status_code != 200:
            return None, None, None
        soup = BeautifulSoup(resp.text, "html.parser")
        usd_el = soup.select_one("#dolar strong")
        eur_el = soup.select_one("#euro strong")
        date_el = soup.select_one(".pull-right.dinpro.center .date-display-single, .date-display-single")

        usd_rate = _parse_venezuelan_number(usd_el.get_text()) if usd_el else None
        eur_rate = _parse_venezuelan_number(eur_el.get_text()) if eur_el else None
        fecha_valor = _parse_bcv_fecha_valor(date_el.get_text()) if date_el else None
        return usd_rate, eur_rate, fecha_valor
    except Exception as exc:
        logger.warning("No se pudo consultar bcv.org.ve directamente: %s", exc)
        return None, None, None


async def _fetch_dolarapi_rates(
    client: httpx.AsyncClient,
) -> Tuple[Optional[Decimal], Optional[Decimal], Optional[Decimal]]:
    """Respaldo vía ve.dolarapi.com para USD oficial, EUR oficial y paralelo."""
    usd_oficial = None
    eur_oficial = None
    paralelo = None
    try:
        r_dolares = await client.get("https://ve.dolarapi.com/v1/dolares")
        if r_dolares.status_code == 200:
            for item in r_dolares.json():
                fuente = (item.get("fuente") or "").lower()
                promedio = item.get("promedio")
                if promedio:
                    val = Decimal(str(promedio)).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
                    if fuente == "oficial":
                        usd_oficial = val
                    elif fuente == "paralelo":
                        paralelo = val
    except Exception as exc:
        logger.warning("Fallo consultando ve.dolarapi.com/v1/dolares: %s", exc)

    try:
        r_eur = await client.get("https://ve.dolarapi.com/v1/euros/oficial")
        if r_eur.status_code == 200:
            promedio_eur = r_eur.json().get("promedio")
            if promedio_eur:
                eur_oficial = Decimal(str(promedio_eur)).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
    except Exception as exc:
        logger.warning("Fallo consultando ve.dolarapi.com/v1/euros/oficial: %s", exc)

    return usd_oficial, eur_oficial, paralelo


async def _fetch_binance_p2p_usdt(client: httpx.AsyncClient) -> Optional[Decimal]:
    """Calcula promedio de anuncios P2P USDT/VES en Binance como referencia en vivo."""
    try:
        payload = {
            "fiat": "VES",
            "page": 1,
            "rows": 5,
            "tradeType": "SELL",
            "asset": "USDT",
            "countries": [],
            "proMerchantAds": False,
            "shieldMerchantAds": False,
            "publisherType": None,
            "payTypes": [],
        }
        resp = await client.post(
            "https://p2p.binance.com/bapi/c2c/v2/friendly/c2c/adv/search",
            json=payload,
            headers={"Content-Type": "application/json", "User-Agent": "Mozilla/5.0"},
        )
        if resp.status_code != 200:
            return None
        ads = resp.json().get("data") or []
        prices = [Decimal(str(ad["adv"]["price"])) for ad in ads if ad.get("adv", {}).get("price")]
        if not prices:
            return None
        avg = sum(prices) / Decimal(len(prices))
        return avg.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
    except Exception as exc:
        logger.warning("No se pudo obtener referencia Binance P2P USDT: %s", exc)
        return None


async def sync_rates_from_providers(db: Session, force: bool = False) -> TasaCambio:
    """
    Sincroniza BCV (USD, EUR, fecha valor incluyendo tasa del lunes en fines de semana)
    y referencia USDT. Conserva caché diario si ya se sincronizó hoy o hay ajuste manual.
    """
    latest = db.query(TasaCambio).order_by(TasaCambio.id.desc()).first()
    hoy = today_caracas()

    if not force and latest:
        creado_local = (
            latest.creado_en.astimezone(CARACAS_TZ).date()
            if latest.creado_en and latest.creado_en.tzinfo
            else (latest.creado_en.date() if latest.creado_en else hoy)
        )
        if creado_local == hoy and (latest.es_manual or latest.fecha_valor_bcv >= hoy):
            return latest

    async with httpx.AsyncClient(timeout=8.0, verify=False) as client:
        bcv_usd, bcv_eur, bcv_fecha = await _fetch_bcv_direct(client)
        api_usd, api_eur, api_paralelo = await _fetch_dolarapi_rates(client)
        usdt_p2p = await _fetch_binance_p2p_usdt(client)

    usd_final = bcv_usd or api_usd or (Decimal(str(latest.tasa_usd_bcv)) if latest else Decimal("50.0000"))
    eur_final = bcv_eur or api_eur or (Decimal(str(latest.tasa_eur_bcv)) if latest else Decimal("54.0000"))
    usdt_final = usdt_p2p or api_paralelo or (Decimal(str(latest.tasa_usdt)) if latest and latest.tasa_usdt else None)
    fecha_final = bcv_fecha or hoy

    if bcv_usd and bcv_eur:
        fuente = "bcv_oficial+binance_p2p" if usdt_p2p else "bcv_oficial"
    elif api_usd:
        fuente = "dolarapi+binance_p2p" if usdt_p2p else "dolarapi"
    else:
        fuente = "cache_respaldo"

    nuevo = TasaCambio(
        fecha_valor_bcv=fecha_final,
        tasa_usd_bcv=usd_final,
        tasa_eur_bcv=eur_final,
        tasa_usdt=usdt_final,
        fuente=fuente,
        es_manual=False,
    )
    db.add(nuevo)
    db.commit()
    db.refresh(nuevo)
    return nuevo


def get_latest_rate(db: Session) -> TasaCambio:
    latest = db.query(TasaCambio).order_by(TasaCambio.id.desc()).first()
    if not latest:
        latest = TasaCambio(
            fecha_valor_bcv=today_caracas(),
            tasa_usd_bcv=Decimal("50.0000"),
            tasa_eur_bcv=Decimal("54.0000"),
            tasa_usdt=Decimal("55.0000"),
            fuente="inicial",
            es_manual=False,
        )
        db.add(latest)
        db.commit()
        db.refresh(latest)
    return latest
