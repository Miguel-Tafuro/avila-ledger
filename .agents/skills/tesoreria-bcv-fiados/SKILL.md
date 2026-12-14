---
name: tesoreria-bcv-fiados
description: >-
  Reglas contables y fórmulas exactas para calcular Capital vs. Ganancia,
  conversión BCV (USD y EUR a Bolívares), movimientos de tesorería estilo
  ZendroxTech, cuentas acumuladas de vecinos (fiados) y conciliación bancaria
  1:1 con pagos de más o redondeos. Usar al diseñar o modificar modelos,
  endpoints o componentes de tesorería, ventas, cobros y tasas de cambio.
---

# Tesorería, Tasas BCV y Cuentas de Vecinos ("Fiados")

Aplica estas invariantes contables en todo cálculo de ventas, abonos, cobros y libro diario.

## 1. Segregación Capital vs. Ganancia

* **Venta de Contado Exacta:**
  * `costo_total_usd = sum(cantidad * costo_unitario_usd)`
  * `impacto_capital = costo_total_usd`
  * `impacto_ganancia = ingreso_usd_equivalente - costo_total_usd`
* **Pago de Más (Ej. factura `1950 Bs.`, cliente transfiere `2000 Bs.`):**
  * La cuenta bancaria en Bs. recibe exactamente `+2000.00 Bs.` (conciliación 1:1 con el banco).
  * Los `50.00 Bs.` excedentes (convertidos a USD a la tasa BCV del momento) incrementan `impacto_ganancia`, manteniendo intacto `impacto_capital`.
* **Descuento por Redondeo (Ej. `1975 Bs.` a BCV, se acuerda `1970 Bs.`):**
  * La cuenta bancaria recibe exactamente `+1970.00 Bs.`.
  * La diferencia (`-5.00 Bs.` en USD) se absorbe reduciendo `impacto_ganancia`, protegiendo el `impacto_capital` siempre que el ingreso cubra el costo del producto.
* **Pago en Divisa Física (`USD` o `EUR`):**
  * Si paga en efectivo `USD` o `EUR`, se suma el monto exacto a la billetera correspondiente (`Efectivo USD` o `Efectivo EUR`). Si es `EUR`, su equivalente en USD usa la relación `tasa_eur_bcv / tasa_usd_bcv`.

## 2. Abonos y Cuentas Acumuladas ("Fiados")

* **Deuda Anclada en USD:** Cada ítem fiado se registra con su `costo_unitario_usd` y `precio_venta_usd` en la cuenta abierta del vecino.
* **Consolidación Multi-Día:** Si el vecino pide más productos antes de saldar, se añaden a su misma cuenta abierta conservando fecha de cada consumo; al momento de cobrar, el total en Bs. se calcula con la tasa BCV vigente del día del pago.
* **Abonos Parciales:** Dividir cada abono proporcionalmente entre recuperación de Capital y Ganancia (`ratio_capital = costo_pendiente / saldo_pendiente`), cerrando al centavo en el pago final (patrón `calcular_division_proporcional` de ZendroxTech).

## 3. Operaciones de Tesorería (Estilo ZendroxTech)

| Operación | Cambia Saldo Billetera | `impacto_capital` | `impacto_ganancia` |
| :--- | :---: | :---: | :---: |
| `reinversion_ganancia` | No | `+monto` | `-monto` |
| `retiro_ganancia` | `-monto` (origen) | `0` | `-monto` |
| `retiro_capital` | `-monto` (origen) | `-monto` | `0` |
| `inyeccion_capital` | `+monto` (destino) | `+monto` | `0` |
| `gasto_operativo` | `-monto` (origen) | `-monto` (si capital) | `-monto` (si ganancia) |
| `transferencia_cuentas` | `-origen` / `+destino` | `±diferencia_cambio` | `0` |
