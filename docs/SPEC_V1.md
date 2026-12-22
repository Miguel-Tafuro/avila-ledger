# Especificación v1.4 — Ávila Ledger (`avila-ledger`)

> Documento vivo de arquitectura y reglas de negocio para el Sistema Contable, Tesorería, Inventario y Facturación (**Lomas del Ávila**).

---

## 1. Alcance de la Versión 1.4 (v1.4) y Roadmap v2

* **v1 / v1.1 / v1.2 / v1.3 / v1.4 (Entrega actual):**
  1. **Autenticación privada Magic Link + Código PWA de 6 dígitos (v1.4):** acceso sin contraseña mediante enlaces de un solo uso y código numérico de 6 dígitos (pensado para la app PWA instalada en teléfono), con envío vía **Resend API** (HTTPS `443`) o **SMTP** (`STARTTLS 587` / `SSL 465`), múltiples correos administradores (`ADMIN_EMAIL`), rate-limiting anti-spam en producción, ocultación automática de `/docs` en producción y CLI operativa (`python -m app.cli check | test-email | magic-link | generate-secret`). Ver [DEPLOY_PRODUCCION.md](DEPLOY_PRODUCCION.md).
  2. **Tesorería estilo ZendroxTech** con gráfico Donut (**Capital vs. Ganancia** en USD BCV), equivalentes en **Bolívares (Bs.)**, **Euros (€)** y **USDT**, **3 billeteras reales** (`Banco Bs.`, `Efectivo Bs.`, `Efectivo USD`), 5 acciones consolidadas (**Inyección** a Capital o Ganancia, **Retiro** con **desborde automático** `Capital ↔ Ganancia`, **Reinversión** bidireccional `Ganancia ↔ Capital`, **Gasto Operativo** y **Transferencia**), soporte de **montos en N partes** (`Monto total de una` o `En distintas partes` con suma dinámica de 2, 3, 4 o más montos), **Rollback atómico (`↩️`)** en cualquier asiento del Libro Diario y **Libro Diario paginado** (`10/20/50/100` por página) con lupa de búsqueda (cliente, producto, sabor, monto, referencia o billetera), filtro multi-etiqueta y calendario (períodos rápidos y día/rango específico).
  3. **Motor de Tasas BCV & USDT:** scraping oficial de `bcv.org.ve` (capturando la tasa del lunes durante sábados/domingos vía `fecha_valor_bcv`), respaldo con `ve.dolarapi.com`, referencia **USDT** vía Binance P2P y edición manual.
  4. **Facturero Unificado + Delivery + Regalo/Consumo Propio + Directorio de Vecinos (v1.3):** un solo flujo ágil para armar el pedido, elegir el destinatario (vecino guardado, registro rápido inline, **Cliente eventual / Venta rápida**, o **`🎁 Regalo / Propio`**), activar opcionalmente **🛵 Delivery con precio personalizado en USD** (reflejado como línea propia en la factura y 100% ganancia) y seleccionar el perfil de **Pago Móvil**. Incluye **Directorio de Vecinos** en la pestaña Fiados para buscar, crear y editar nombre, teléfono, casa/apto y notas; además de **anulación rápida (`↩️`)** de facturas abiertas sin cobros (restaurando stock). En modo **Regalo / Propio**, se descuenta el stock y el costo pasa automáticamente de **Ganancia → Capital** sin mover billeteras reales.
  5. **Pagos Mixtos Multi-Billetera (v1.1+):** un mismo cobro admite múltiples billeteras (por ejemplo `Efectivo USD` + `Banco Bs.`), sumando 1:1 cada moneda nativa a su billetera, calculando el faltante sugerido en vivo y aplicando **Capital-First** sobre el total combinado en USD con asientos auditables en Libro Diario agrupados bajo `grupo_pago_id` para reversión atómica conjunta.
  6. **Inventario Multi-Sabor por Lote, UI Móvil y Publicidad WhatsApp (v1.3):** creación, edición y **borrado lógico (`activo = False`)** de productos y sabores; tarjetas móviles en 2 filas para mostrar nombres completos sin truncamiento; **Comprar / Surtir Lote** a nivel de producto con soporte de **pagos en N partes** desde Tesorería; toggle `WS` visible solo en productos publicitables; ajuste rápido `-` / `+` reservado a conteo físico (sin mover dinero); generador automático de anuncios sin sabores agotados y recibos WhatsApp compactos (emoji de producto + sabor sin repetir títulos largos, fechas `[DD MES]` en español, sin exponer el alias interno de Pago Móvil y enlace directo `web.whatsapp.com/send` en PC para preservar emojis UTF-8).
* **v2 (Planificado):**
  * Catálogo público de solo lectura (`/catalogo`) para consulta de clientes con precios y sabores disponibles en tiempo real.

---

## 2. Reglas Contables e Invariantes

1. **Invarianza 1:1 en Bolívares:** Los saldos de `Banco Bs.` y `Efectivo Bs.` solo cambian por transacciones reales registradas manualmente. Ante devaluación o variación de tasa BCV, `10.000,00 Bs.` siguen siendo `10.000,00 Bs.`; cambia únicamente su equivalente en `USD`, `EUR` y `USDT`.
2. **Regla Capital-First (Ganancia Nunca Negativa) — Individual y Pagos Mixtos:**
   * En cada cobro (de una sola billetera o **pago mixto** con varias billeteras vía `pagos: List[PagoLineaInput]`), cada línea se acredita 1:1 en la moneda nativa de su billetera y se convierte a USD a la tasa BCV vigente del día del pago.
   * La validación y segregación **Capital-First** se evalúan sobre el **total equivalente en USD** sumado de todas las líneas (`impacto_capital = min(ingreso_total_usd, capital_pendiente_usd)`).
   * Todo excedente (incluyendo pagos de más como `2.000 Bs.` por `1.852 Bs.`) o ajuste por redondeo (`1.970 Bs.` por `1.975 Bs.`) afecta exclusivamente a `impacto_ganancia`.
   * En liquidaciones totales, el sistema bloquea cobros cuya suma en USD no cubra el costo de capital pendiente para impedir ganancia negativa.
   * En pagos mixtos, el capital recuperado se reparte secuencialmente en asientos individuales por billetera en `TransaccionLibroDiario` manteniendo suma exacta al centavo.
3. **Protección del Capital ante Devaluación y Efecto Cambiario Diario:** En el balance global, la liquidez real consolidada en USD cubre primero el capital acumulado (`min(capital_nominal, liquidez_total_usd)`) y el resto representa la ganancia líquida real en USD. El indicador de **efecto cambiario** es **diario** (compara únicamente la tasa BCV del día anterior contra la tasa BCV vigente sobre los Bolívares mantenidos antes del cambio de tasa de hoy, sin acumular variaciones de meses anteriores).
4. **Hielo con Costo Cero:** Las bolsas de hielo congeladas en casa tienen `costo_unitario_usd = 0.00`, por lo que el 100% de su ingreso entra a Ganancia; compras puntuales de bolsas o insumos se registran como `gasto_operativo` o `compra_inventario`.
5. **Regalo / Consumo Propio (v1.2):** Al consumir o regalar productos del inventario (`consumo_propio`), el stock se descuenta de inmediato y se registra automáticamente `impacto_capital = +costo_total_usd` e `impacto_ganancia = -costo_total_usd` sin alterar el saldo real de las billeteras, protegiendo el Capital de Trabajo.
6. **Delivery Personalizado (v1.2):** Se almacena como línea independiente en `DetalleCuentaVecino` (`id_sabor_variante = NULL`, `costo_unitario_usd = 0.00`), sumándose al total de la factura y entrando 100% a Ganancia al cobrarse.
7. **Bloqueos Transaccionales Seguros en PostgreSQL 16 (v1.1+):** Toda consulta con carga ansiosa (`joinedload`) y bloqueo de fila especifica explícitamente la tabla principal (`.with_for_update(of=models.<ModeloPrincipal>)`) para cumplir con PostgreSQL 16 sin errores sobre `LEFT OUTER JOIN`.
8. **Rollback Atómico de Operaciones (v1.3):** Cada asiento del Libro Diario guarda metadatos estructurados (`metadata_json`) para revertirse de forma atómica (`POST /api/admin/tesoreria/movimientos/{id}/revertir`): devuelve o descuenta saldos exactos en billeteras, restaura Capital/Ganancia, descuenta o repone stock en compras de lote (`compra_inventario`) y regalos (`consumo_propio`), y reabre automáticamente la factura en **Por Cobrar / Fiados** al revertir un cobro simple o mixto (`pago_fiado`). Las facturas abiertas sin abonos también pueden anularse (`DELETE /api/admin/fiados/{id}/anular`) restaurando el stock.

---

## 3. Flujo de Inventario, Facturación Unificada, Fiados y WhatsApp

* **Descuento Inmediato y Borrado Lógico:** Al generar una factura, `stock_actual` disminuye al instante y los sabores en `0` dejan de aparecer en la publicidad de WhatsApp. Eliminar un producto o sabor aplica `activo = False` para preservar referencias históricas en `DetalleCuentaVecino`.
* **Conteo Físico vs. Comprar / Surtir:** Los botones `-` / `+` realizan ajustes rápidos de conteo físico sin afectar Tesorería; **Comprar / Surtir** suma lotes al inventario y opcionalmente registra el egreso (`compra_inventario`) desde una billetera real.
* **Cuentas Consolidadas vs. Clientes Eventuales:**
  * Cada vecino guardado mantiene como máximo una cuenta abierta: consumos de distintos días se anexan a esa misma cuenta con su fecha y precio en USD, recalculándose en Bs. a la tasa BCV del día del pago.
  * Cada factura marcada como **Cliente eventual / Venta rápida** crea una cuenta pendiente independiente (`etiqueta_cliente`) que puede liquidarse al instante desde el modal de recibo (**"✅ Registrar Pago ahora"**) o quedar pendiente en **Por Cobrar / Fiados**.
* **Facturero Multi-Pago Móvil:** Cada factura permite elegir el perfil de Pago Móvil configurado y ofrece botones de **Copiar Recibo**, **Enviar por WhatsApp** y **Registrar Pago ahora**.

---

## 4. Seguridad y Privacidad (GitHub Portfolio & `app.migueltafuro.com`)

* El repositorio público en GitHub no contiene credenciales, correos reales, teléfonos reales ni datos bancarios reales; todo vive en `.env` (ignorado por Git) o en tablas privadas de PostgreSQL.
* En producción (`APP_ENV=production` bajo `https://app.migueltafuro.com`), la sesión se emite mediante cookie `HttpOnly` + `Secure` y los enlaces mágicos se envían únicamente por correo SMTP.
