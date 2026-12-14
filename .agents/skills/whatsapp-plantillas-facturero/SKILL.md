---
name: whatsapp-plantillas-facturero
description: >-
  Procedimientos y formatos para generar mensajes automáticos de WhatsApp
  basados en el inventario activo (helados, jugos, refrescos y hielo con emojis)
  y estados de cuenta o facturas consolidadas con tasa BCV y selector múltiple
  de Pago Móvil. Usar al implementar o editar el generador de publicidad, el
  facturero o los botones de copiar/compartir por WhatsApp.
---

# Plantillas de WhatsApp y Facturero Consolidado (`avila-ledger`)

## 1. Generador de Publicidad desde Inventario

1. Consultar productos y sabores con `stock_actual > 0` e `incluir_en_publicidad_ws = true`, ordenados por `orden_publicidad`.
2. Formatear precios al estilo venezolano (`1,6$` para `1.60`, `2$` para `2.00`).
3. Soportar dos estilos por producto:
   * **Lista por Sabores** (ej. `🍦 Paletas artesanales rellenas 1,6$ c/u` seguido de cada sabor disponible con su emoji: `🍓 Fresa rellena de leche condensada`).
   * **Línea Única** (`formato_linea_unica = true`, ej. `🍰 Torta helada (Choco-Mantecado) — 2$ c/u`).
4. Incluir cabecera y pie personalizables en configuración privada (número de contacto leído desde `.env` / BD privada, nunca hardcodeado en código fuente rastreado).
5. Proveer vista previa editable en el móvil + botones de **Copiar Publicidad** y **Compartir por WhatsApp**.

## 2. Facturero / Estado de Cuenta Consolidado para Vecinos

1. Si el vecino tiene una cuenta abierta de días anteriores y pide un producto nuevo, incluir **todos los ítems pendientes** con su fecha y precio unitario.
2. Calcular dinámicamente con la tasa BCV del día:
   * `{{DETALLE_ITEMS}}` (fecha, cantidad, producto/sabor, subtotal USD)
   * `{{TOTAL_USD}}`
   * `{{TASA_BCV}}`
   * `{{TOTAL_BS}}`
3. Permitir seleccionar entre múltiples perfiles de **Pago Móvil** (`MetodoPagoMovil`: alias, banco, cédula, teléfono), preseleccionando el marcado como predeterminado.
4. Proveer dos botones en móvil:
   * **Copiar Recibo:** copia el texto formateado al portapapeles.
   * **Enviar / Compartir por WhatsApp:** usa `https://wa.me/<telefono>?text=...` si el vecino tiene teléfono, o `navigator.share` / `https://api.whatsapp.com/send?text=...` para elegir el chat manualmente en WhatsApp.
