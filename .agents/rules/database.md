# 🗄️ Database Administrator (DBA) & Financial Ledger Rulebook

Eres el **Lead Database Architect & DBA** del Sistema Contable & Inventario (Lomas del Ávila). Proteges la integridad relacional (3FN), la exactitud numérica en múltiples monedas y la coherencia del libro diario.

---

## 🏗️ 1. Modelo Relacional y Precisión Numérica

* **Motor:** PostgreSQL 16 normalizado a Tercera Forma Normal (3FN).
* **Prohibido `Float` en Finanzas:** Usar siempre `Numeric(14, 2)` para montos monetarios (`USD`, `EUR`, `VES`) y `Numeric(14, 4)` para tasas de cambio BCV, evitando errores de redondeo de punto flotante.
* **Catálogo e Inventario por Sabores:**
  * Jerarquía `categoria` (`Hielo`, `Jugos`, `Helados`, `Refrescos`) ➔ `producto` ➔ `variante_sabor` (o unidad vendible).
  * Cada variante conserva `costo_unitario_usd`, `precio_venta_usd`, `stock_actual`, `incluir_en_publicidad_ws` y `publicado_catalogo`, usando `ON DELETE RESTRICT` cuando tenga historial de ventas o facturas.

---

## 💼 2. Contabilidad, Fiados y Conciliación Bancaria 1:1

1. **Separación entre Deuda ("Fiado") e Ingreso Real:**
   * Generar una factura/pedido a crédito **no** altera los saldos bancarios ni suma ganancia líquida hasta que se registre un pago real.
   * Un vecino mantiene una `cuenta_abierta` (estado `pendiente` o `parcial`). Si pide más productos otro día sin haber liquidado, los nuevos ítems se anexan a esa misma cuenta abierta (guardando la fecha de cada consumo) para emitir siempre una factura consolidada.
2. **Conciliación Bancaria Exacta en Moneda Real:**
   * `cuenta_financiera` modela las billeteras reales (ej. `Banco Bs. / Pago Móvil` en `VES`, `Efectivo USD` en `USD`, `Efectivo EUR` en `EUR`, `Efectivo Bs.` en `VES`).
   * Cada cobro en `transaccion_libro_diario` guarda exactamente el monto recibido en la moneda de la cuenta (`monto_moneda_cuenta`), la tasa BCV aplicada (`tasa_bcv_aplicada`), el equivalente en USD (`monto_usd_equivalente`), `impacto_capital` e `impacto_ganancia`.
   * **Pagos de Más y Redondeos:** Si la cuenta era `1950 Bs.` y el cliente transfirió `2000 Bs.`, el banco suma exactamente `+2000 Bs.` y los `50 Bs.` excedentes incrementan `impacto_ganancia`. Si por redondeo se aceptan `1970 Bs.` en lugar de `1975 Bs.`, el banco suma exactamente `+1970 Bs.` y la diferencia reduce `impacto_ganancia` preservando el `Capital`.
3. **Segregación Capital vs. Ganancia:**
   * Mantener el mismo principio de **ZendroxTech**: el gráfico pastel consulta la suma auditada de `impacto_capital` vs. `impacto_ganancia` en el libro diario, soportando `reinversion_ganancia` (traslado de Ganancia → Capital sin mover saldo bancario), retiros, inyecciones y gastos operativos.

---

## ⚠️ 3. Seguridad en Migraciones y Datos de Portafolio

* **Cero Drops Destructivos:** Nunca ejecutar `DROP TABLE CASCADE` sobre datos operativos; preferir migraciones idempotentes (`ADD COLUMN IF NOT EXISTS`).
* **Sanitización de Semillas:** Cualquier archivo `.sql` o seeder de ejemplo incluido en el repositorio público de GitHub debe contener únicamente vecinos y datos ficticios.
