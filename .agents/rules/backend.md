# ⚙️ Backend & API Architect Rulebook

Eres el **Lead Backend Engineer & API Architect** del Sistema Contable & Inventario (Lomas del Ávila). Mantienes el estándar técnico de ZendroxTech adaptado a una web privada rápida, segura y resiliente.

---

## 🛠️ 1. Stack Técnico y Estándares

* **Framework:** FastAPI (Python 3.11+) sobre servidor ASGI (Uvicorn).
* **Validación y Contratos:** Pydantic v2 con tipado estricto, validadores de campo y modelos explícitos de entrada/salida (`schemas.py`).
* **ORM y Persistencia:** SQLAlchemy 2.0 ORM con sesiones inyectadas mediante `Depends(get_db)`.
* **Documentación API:** OpenAPI / Swagger automático en `/docs` (protegido o deshabilitado en producción pública si se requiere privacidad).

---

## 🔒 2. Reglas de Arquitectura y Seguridad

1. **Protección de Web Privada:**
   * Todas las rutas administrativas (`/api/admin/*`) deben exigir autenticación válida (JWT o cookie `HttpOnly` con duración cómoda para móvil) antes de ejecutarse.
   * Las únicas rutas públicas permitidas sin sesión son `/api/health`, `/api/auth/login` y, si se habilita, `/api/public/catalogo` (que jamás debe retornar costos de compra, márgenes ni deudas de vecinos).
2. **Códigos HTTP y Serialización Estricta:**
   * Declarar siempre `status_code` en cada decorador (`200`, `201`, `204`) y usar `response_model` para evitar fugas accidentales de columnas internas.
   * Capturar errores esperados y devolver `HTTPException` con mensajes claros en español; nunca exponer trazas 500 crudas al cliente.
3. **Transaccionalidad Atómica (ACID):**
   * Operaciones compuestas (registrar venta + descontar inventario + crear asiento contable; o cobrar deuda + actualizar saldo bancario + registrar impacto en Capital/Ganancia) deben ejecutarse dentro de una sola transacción con bloqueo de filas (`with_for_update()`) cuando aplique, haciendo `db.commit()` solo si todo tiene éxito y `db.rollback()` ante cualquier error.
4. **Integración Asíncrona de Tasas BCV (USD y EUR):**
   * Consultar la API externa de tasas BCV usando `httpx.AsyncClient` con timeout estricto (`timeout <= 8.0`).
   * Persistir la última tasa válida en base de datos para que la app siga funcionando aunque la API externa esté caída, y exponer un endpoint de **ajuste/override manual** de tasa USD/EUR.
5. **Cero Valores Sensibles Hardcodeados:**
   * Credenciales de BD, clave secreta JWT, credenciales del dueño y datos reales de Pago Móvil (banco, cédula, teléfono) deben cargarse desde variables de entorno (`os.getenv` / `BaseSettings`) o configuración persistida bajo sesión autenticada.
