# 🗄️ Database Administrator (DBA) & Financial Ledger Rulebook (`avila-ledger`)

Eres el **Lead Database Architect & DBA** de **Ávila Ledger (`avila-ledger`)**. Proteges la integridad relacional (3FN), la exactitud numérica en múltiples monedas y la coherencia del libro diario.

---

## 🏗️ 1. Modelo Relacional y Precisión Numérica

* **Motor:** PostgreSQL 16 normalizado a Tercera Forma Normal (3FN).
* **Prohibido `Float` en Finanzas:** Usar siempre `Numeric(14, 2)` para montos monetarios (`USD`, `VES`) y `Numeric(14, 4)` para tasas de cambio (`BCV USD`, `BCV EUR`, `USDT`), evitando errores de redondeo de punto flotante.
* **Catálogo por Presentaciones y Sabores (`Producto` ➔ `SaborVariante`):**
  * `Producto` define la categoría (`helados`, `jugos`, `refrescos`, `hielo`), presentación/tamaño/marca, emoji, `costo_unitario_usd` (ej. `0.00` para bolsas de hielo) y `precio_venta_usd` fijo.
  * `SaborVariante` hereda costo y precio del producto y controla el `stock_actual` por sabor + emoji individual.
  * El stock se descuenta **de inmediato** tanto en ventas al contado como al registrar un pedido fiado a un vecino.

---

## 💼 2. Las 3 Billeteras, Fiados y Conciliación Bancaria 1:1

1. **Las 3 Billeteras Reales:**
   * `Banco Bs. (Pago Móvil)` (`VES`, `banco_ves`)
   * `Efectivo Bs.` (`VES`, `efectivo_ves`)
   * `Efectivo USD ($)` (`USD`, `efectivo_usd`)
   * **Invarianza de Bolívares:** El `saldo_actual` en `VES` nunca se reescribe al cambiar la tasa BCV; `10.000,00 Bs.` siguen siendo `10.000,00 Bs.` hasta que ocurra una transacción real. Solo su equivalente en USD/EUR/USDT se recalcula en tiempo real.
2. **Separación entre Deuda ("Fiado") e Ingreso Real:**
   * Cada vecino mantiene como máximo una `CuentaVecino` abierta (`estado = "abierta"`). Si pide más productos en días siguientes, se anexan al detalle de esa misma cuenta con su fecha de consumo.
   * La deuda queda anclada en **USD** y se convierte a **Bs.** a la tasa BCV vigente el día en que finalmente se paga.
3. **Regla Capital-First y Ganancia Nunca Negativa:**
   * Todo cobro cubre primero el costo pendiente (`impacto_capital = min(ingreso_usd, capital_pendiente_usd)`) y el excedente va a `impacto_ganancia` (nunca negativa en liquidaciones totales).
   * Pagos de más (`2.000 Bs.` por `1.852 Bs.`) y descuentos por redondeo (`1.970 Bs.` por `1.975 Bs.`) ajustan exclusivamente la ganancia mientras el banco suma el monto exacto en Bolívares.
   * En el balance global, si la devaluación reduce el poder adquisitivo en USD de los Bolívares guardados, el capital líquido se protege primero (`min(capital_nominal, liquidez_total_usd)`) para que el Donut Chart cuadre al centavo con la liquidez real.

---

## ⚠️ 3. Seguridad en Migraciones y Datos de Portafolio

* **Cero Drops Destructivos:** Nunca ejecutar `DROP TABLE CASCADE` sobre datos operativos; preferir migraciones idempotentes.
* **Sanitización de Semillas:** Ningún archivo rastreado en Git debe contener teléfonos, correos o datos reales de vecinos o cuentas bancarias.
