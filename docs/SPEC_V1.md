# Especificación v1 — Ávila Ledger (`avila-ledger`)

> Documento vivo de arquitectura y reglas de negocio para el Sistema Contable, Tesorería, Inventario y Facturación (**Lomas del Ávila**).

---

## 1. Alcance de la Versión 1 (v1) y Roadmap v2

* **v1 (Entrega actual):**
  1. Autenticación privada sin contraseña mediante **Magic Link** (`ADMIN_EMAIL` vía `.env`).
  2. **Tesorería estilo ZendroxTech** con gráfico Donut (**Capital vs. Ganancia** en USD BCV), equivalentes en **Bolívares (Bs.)**, **Euros (€)** y **USDT**, **3 billeteras reales** (`Banco Bs.`, `Efectivo Bs.`, `Efectivo USD`) e historial de Libro Diario.
  3. **Motor de Tasas BCV & USDT:** scraping oficial de `bcv.org.ve` (capturando la tasa del lunes durante sábados/domingos vía `fecha_valor_bcv`), respaldo con `ve.dolarapi.com`, referencia **USDT** vía Binance P2P y edición manual.
  4. **Facturero POS Rápido:** ventas al contado con registro manual exacto del monto recibido (sobrepagos y redondeos) y cuentas acumuladas de vecinos (**"Fiados"**) con descuento inmediato de stock.
  5. **Inventario y Publicidad WhatsApp:** productos con precio fijo por presentación/marca, variantes por sabor con emojis, reposición desde Tesorería o carga directa, generador automático de anuncios sin sabores agotados y gestión de múltiples perfiles de **Pago Móvil**.
* **v2 (Planificado):**
  * Catálogo público de solo lectura (`/catalogo`) para consulta de clientes con precios y sabores disponibles en tiempo real.

---

## 2. Reglas Contables e Invariantes

1. **Invarianza 1:1 en Bolívares:** Los saldos de `Banco Bs.` y `Efectivo Bs.` solo cambian por transacciones reales registradas manualmente. Ante devaluación o variación de tasa BCV, `10.000,00 Bs.` siguen siendo `10.000,00 Bs.`; cambia únicamente su equivalente en `USD`, `EUR` y `USDT`.
2. **Regla Capital-First (Ganancia Nunca Negativa):**
   * En ventas al contado y cobros de fiados, el ingreso en moneda nativa se convierte a USD a la tasa BCV del día del pago y cubre primero el costo pendiente (`impacto_capital = min(ingreso_usd, capital_pendiente_usd)`).
   * Todo excedente (incluyendo pagos de más como `2.000 Bs.` por `1.852 Bs.`) o ajuste por redondeo (`1.970 Bs.` por `1.975 Bs.`) afecta exclusivamente a `impacto_ganancia`.
   * En liquidaciones totales, el sistema bloquea cobros que no cubran el costo de capital para impedir ganancia negativa.
3. **Protección del Capital ante Devaluación:** En el balance global, la liquidez real consolidada en USD cubre primero el capital acumulado (`min(capital_nominal, liquidez_total_usd)`) y el resto representa la ganancia líquida real en USD.
4. **Hielo con Costo Cero:** Las bolsas de hielo congeladas en casa tienen `costo_unitario_usd = 0.00`, por lo que el 100% de su ingreso entra a Ganancia; compras puntuales de bolsas o insumos se registran como `gasto_operativo` o `compra_inventario`.

---

## 3. Flujo de Inventario, Fiados y WhatsApp

* **Descuento Inmediato:** Al entregar un producto (tanto de contado como fiado), `stock_actual` disminuye al instante y los sabores en `0` dejan de aparecer en la publicidad de WhatsApp.
* **Deudas Consolidadas por Vecino:** Cada vecino mantiene como máximo una cuenta abierta. Consumos de distintos días se anexan a esa misma cuenta con su fecha y precio en USD, recalculándose en Bs. a la tasa BCV del día en que el vecino paga.
* **Facturero Multi-Pago Móvil:** Cada factura consolida todos los ítems pendientes, permite elegir el perfil de Pago Móvil configurado y ofrece botones de **Copiar** y **Compartir por WhatsApp**.

---

## 4. Seguridad y Privacidad (GitHub Portfolio & `app.migueltafuro.com`)

* El repositorio público en GitHub no contiene credenciales, correos reales, teléfonos reales ni datos bancarios reales; todo vive en `.env` (ignorado por Git) o en tablas privadas de PostgreSQL.
* En producción (`APP_ENV=production` bajo `https://app.migueltafuro.com`), la sesión se emite mediante cookie `HttpOnly` + `Secure` y los enlaces mágicos se envían únicamente por correo SMTP.
