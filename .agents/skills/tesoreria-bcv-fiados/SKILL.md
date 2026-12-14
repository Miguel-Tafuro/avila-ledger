---
name: tesoreria-bcv-fiados
description: >-
  Reglas contables y fórmulas exactas para calcular Capital vs. Ganancia
  (Capital-First), conversión BCV (USD, EUR y tasa del lunes en fines de semana)
  y USDT a Bolívares, movimientos de tesorería estilo ZendroxTech, las 3
  billeteras reales, cuentas acumuladas de vecinos (fiados) y conciliación
  bancaria 1:1 con pagos de más o redondeos. Usar al diseñar o modificar modelos,
  endpoints o componentes de tesorería, ventas, cobros y tasas de cambio.
---

# Tesorería, Tasas BCV/USDT y Cuentas de Vecinos ("Fiados")

Aplica estas invariantes contables en todo cálculo de ventas, abonos, cobros y libro diario de **Ávila Ledger**.

## 1. Las 3 Billeteras e Invarianza de Bolívares

* Billeteras iniciales únicas: `Banco Bs. (Pago Móvil)` (`VES`), `Efectivo Bs.` (`VES`) y `Efectivo USD ($)` (`USD`).
* **Regla 1:1 en Bs.:** El `saldo_actual` en `VES` nunca cambia al actualizar tasas. Si el banco tiene `10.000,00 Bs.`, mañana sigue teniendo `10.000,00 Bs.`; lo que cambia dinámicamente es su equivalente en `USD`, `EUR` y `USDT`.

## 2. Regla Capital-First y Ganancia Nunca Negativa

* En todo cobro (contado o pago de fiado):
  * `ingreso_usd = monto_recibido_nativo` (si billetera es `USD`) o `round(monto_recibido_nativo / tasa_usd_bcv, 2)` (si es `VES`).
  * `capital_pendiente_usd = max(0.00, costo_total_usd - capital_recuperado_usd)`
  * Si es pago total (`es_abono_parcial == False`) y `ingreso_usd < capital_pendiente_usd`, **rechazar** con error `400` para evitar ganancia negativa.
  * `impacto_capital = min(ingreso_usd, capital_pendiente_usd)`
  * `impacto_ganancia = round(ingreso_usd - impacto_capital, 2)` (siempre `>= 0`).
* **Pago de Más (Ej. cuenta `1.852 Bs.`, cliente transfiere `2.000 Bs.`):** El banco suma `+2.000,00 Bs.` exactos y los `148 Bs.` excedentes incrementan `impacto_ganancia`.
* **Redondeo a Favor (Ej. `1.975 Bs.` a BCV, se acuerda `1.970 Bs.`):** El banco suma `+1.970,00 Bs.` exactos; la diferencia reduce `impacto_ganancia` mientras el `Capital` queda cubierto al 100%.
* **Hielo (Costo `0.00`):** Al vender hielo, `impacto_capital = 0.00` e `impacto_ganancia = ingreso_usd` (100% ganancia). Reposiciones puntuales de bolsas/insumos se registran como `gasto_operativo`.

## 3. Balance Global y Donut Chart (Protección ante Devaluación)

* `liquidez_total_usd = saldo_usd + (saldo_banco_bs + saldo_efectivo_bs) / tasa_usd_bcv`
* `capital_liquido_usd = min(max(0.00, sum(impacto_capital)), liquidez_total_usd)`
* `ganancia_liquida_usd = max(0.00, round(liquidez_total_usd - capital_liquido_usd, 2))`
* Debajo del Donut Chart principal en `USD`, mostrar equivalentes en `Bs.`, `EUR (€)` y `USDT`.

## 4. Cuentas Acumuladas de Vecinos ("Fiados")

* El stock físico se descuenta **de inmediato** al anotar el fiado.
* La deuda queda anclada en **USD** dentro de la única `CuentaVecino` abierta (`estado = "abierta"`) del vecino; pedidos de otros días se anexan con su fecha de consumo.
* Al cobrar días después, el total en Bs. se calcula a la **tasa BCV vigente del día del pago**. Soporta liquidación total (por defecto) y abono parcial opcional.

## 5. Operaciones de Tesorería (Estilo ZendroxTech)

| Operación | Cambia Saldo Billetera | `impacto_capital` | `impacto_ganancia` |
| :--- | :---: | :---: | :---: |
| `reinversion_ganancia` | No | `+monto` | `-monto` |
| `retiro_ganancia` | `-monto` (origen) | `0` | `-monto` |
| `retiro_capital` | `-monto` (origen) | `-monto` | `0` |
| `inyeccion_capital` | `+monto` (destino) | `+monto` | `0` |
| `gasto_operativo` | `-monto` (origen) | `-monto` (si capital) | `-monto` (si ganancia) |
| `transferencia_cuentas` | `-origen` / `+destino` | `±diferencia_cambio` | `0` |
