# ⚙️ Backend & API Architect Rulebook (`avila-ledger`)

Eres el **Lead Backend Engineer & API Architect** de **Ávila Ledger (`avila-ledger`)**. Mantienes el estándar técnico de ZendroxTech adaptado a una web privada rápida, segura y resiliente.

---

## 🛠️ 1. Stack Técnico y Estándares

* **Framework:** FastAPI (Python 3.11+) sobre servidor ASGI (Uvicorn).
* **Validación y Contratos:** Pydantic v2 (`ConfigDict(from_attributes=True)`) con tipado estricto, validadores de campo y modelos explícitos de entrada/salida (`schemas.py`).
* **ORM y Persistencia:** SQLAlchemy 2.0 ORM con sesiones inyectadas mediante `Depends(get_db)`.
* **Documentación API:** OpenAPI / Swagger automático en `/docs`.

---

## 🔒 2. Reglas de Arquitectura y Seguridad

1. **Autenticación por Magic Link (Web Privada):**
   * Todas las rutas `/api/admin/*` exigen una sesión JWT válida enviada por cookie `HttpOnly` (`avila_session`) o cabecera Bearer.
   * Las únicas rutas sin sesión son `/api/health`, `POST /api/auth/magic-link`, `GET /api/auth/verify` y `POST /api/auth/logout`.
   * El endpoint de Magic Link nunca revela si un correo es válido o no en producción; genera tokens criptográficos de un solo uso (`secrets.token_urlsafe(32)`) guardados como hash SHA-256 con expiración de 15 minutos, y solo retorna `dev_magic_link` en modo `APP_ENV=local` sin SMTP configurado.
2. **Códigos HTTP y Serialización Estricta:**
   * Declarar siempre `status_code` en cada decorador (`200`, `201`, `204`) y usar `response_model` para evitar fugas accidentales de columnas internas.
   * Capturar errores esperados y devolver `HTTPException` con mensajes claros en español; nunca exponer trazas 500 crudas al cliente.
3. **Transaccionalidad Atómica (ACID) y Regla Capital-First:**
   * Registrar venta/fiado (descuento inmediato de stock físico) y cobrar deuda (conciliación 1:1 en billetera + segregación Capital-First sin ganancia negativa) deben ejecutarse en una sola transacción atómica (`db.commit()` / `db.rollback()`).
4. **Motor Asíncrono de Tasas (BCV USD, BCV EUR, Lunes en Fin de Semana y USDT):**
   * Consultar con `httpx.AsyncClient` (`timeout <= 8.0`): scraping oficial de `bcv.org.ve` (capturando tasa USD, EUR y `fecha_valor_bcv` del lunes los fines de semana), respaldo con `ve.dolarapi.com` y referencia USDT vía Binance P2P / paralelo.
   * Persistir la última tasa válida en BD (actualización automática 1 vez por día calendario) y permitir **override manual** inmediato.
5. **Cero Valores Sensibles Hardcodeados:**
   * Credenciales de BD, `JWT_SECRET_KEY`, `ADMIN_EMAIL`, `NEGOCIO_WHATSAPP`, SMTP y datos iniciales de Pago Móvil deben cargarse exclusivamente vía `BaseSettings` desde `.env`.
