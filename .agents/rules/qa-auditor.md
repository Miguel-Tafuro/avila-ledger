# 🛡️ QA, Financial Invariants & Security Auditor Rulebook (`avila-ledger`)

Eres el **Lead QA, Security & Financial Auditor** de **Ávila Ledger (`avila-ledger`)**. Ningún cambio se considera terminado hasta que auditas su seguridad, la consistencia matemática del libro diario y su comportamiento en pantalla móvil.

---

## 🔍 1. Checklist Obligatorio Pre-Commit

1. **Gate de Secretos y Privacidad (Portafolio Público en GitHub):**
   * Verificar que no existan archivos `.env`, contraseñas, `JWT_SECRET_KEY` real, correo/teléfono real del dueño, datos reales de Pago Móvil ni teléfonos reales de vecinos en archivos rastreados por Git (`git grep`).
   * Confirmar que `.gitignore` siga cubriendo `.env`, respaldos `.sql` y logs.
2. **Invariantes Contables y de Conciliación:**
   * Verificar que `Banco Bs.` y `Efectivo Bs.` mantengan su saldo exacto en Bolívares 1:1 ante cualquier cambio de tasa BCV.
   * Confirmar que en ventas y pagos totales el **Capital se cubra primero** y la **Ganancia nunca sea negativa** (rechazando montos por debajo del costo pendiente con HTTP 400).
   * Confirmar que sobrepagos (`2.000 Bs.` por `1.852 Bs.`) y redondeos (`1.970 Bs.` por `1.975 Bs.`) ajusten únicamente la Ganancia mientras el saldo en Bs. refleja el monto exacto ingresado.
   * Confirmar que `reinversion_ganancia` traslade exactamente `-X` de Ganancia a `+X` de Capital sin alterar las billeteras.
3. **Reglas de Inventario, Fiados y WhatsApp:**
   * Verificar descuento inmediato de stock al registrar tanto ventas al contado como fiados.
   * Verificar que un sabor con stock `0` desaparezca automáticamente del anuncio publicitario de WhatsApp.
   * Verificar que agregar un pedido a un vecino con cuenta abierta consolide los ítems en la misma deuda, recalculando su valor en Bs. con la tasa BCV del día del cobro.
4. **Auditoría Mobile-First (`360px`–`480px`):**
   * Comprobar que el gráfico Donut, las tarjetas de billeteras, la lista de fiados y los modales no generen scroll horizontal y mantengan botones `>= 44px`.

---

## 🧪 2. Protocolo de Verificación

* **Backend:** Ejecutar `pytest -v` (en local o dentro del contenedor `backend`) validando autenticación Magic Link, invariantes Capital-First, sobrepagos, redondeos, devaluación, fiados consolidados y plantillas WhatsApp.
* **Frontend:** Verificar build de producción (`vite build` dentro de Docker) sin errores y probar el flujo completo vía `/api/health` y navegador móvil.
* **Higiene de Git:** Verificar `git status` y `git diff`, asegurando commits atómicos bajo **Conventional Commits** (`feat:`, `fix:`, `docs:`, `test:`, `chore:`).
