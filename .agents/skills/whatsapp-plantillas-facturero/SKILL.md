---
name: whatsapp-plantillas-facturero
description: >-
  Procedimientos y formatos para generar mensajes automáticos de WhatsApp
  basados en el inventario activo (sabores disponibles de helados, jugos,
  refrescos y hielo) y estados de cuenta o facturas consolidadas con tasa BCV
  y datos de Pago Móvil. Usar al implementar o editar el generador de
  publicidad, el facturero o los botones de copiar/compartir por WhatsApp.
---

# Plantillas de WhatsApp y Facturero Consolidado

## 1. Generador de Publicidad desde Inventario

1. Consultar únicamente variantes/sabores activos con `stock_actual > 0` e `incluir_en_publicidad_ws = true`.
2. Ordenar por categoría (`Helados`, `Jugos`, `Refrescos`, `Hielo`) y listar solo los sabores con existencia real para evitar ediciones manuales diarias.
3. Ofrecer:
   * Vista previa editable en el móvil antes de enviar.
   * Botón de **1 toque ("Copiar Publicidad WhatsApp")** usando `navigator.clipboard.writeText(...)` con confirmación visual instantánea.

## 2. Facturero / Estado de Cuenta Consolidado para Vecinos

1. Si el vecino tiene una cuenta abierta de días anteriores y pide un producto nuevo, incluir **todos los ítems pendientes** con su fecha y precio unitario (no solo el último pedido).
2. Calcular dinámicamente con la tasa BCV del día:
   * `{{DETALLE_ITEMS}}` (cantidad, producto/sabor, fecha si es deuda acumulada, subtotal USD)
   * `{{TOTAL_USD}}`
   * `{{TASA_BCV}}`
   * `{{TOTAL_BS}}`
3. Anexar el bloque de **Pago Móvil** leído desde la configuración privada del sistema (placeholders: `{{PAGO_MOVIL_BANCO}}`, `{{PAGO_MOVIL_CEDULA}}`, `{{PAGO_MOVIL_TELEFONO}}` — nunca hardcodear datos reales en código fuente).
4. Incluir dos acciones rápidas en móvil:
   * **Copiar Recibo:** copia el texto formateado al portapapeles.
   * **Enviar por WhatsApp:** abre `https://wa.me/<telefono>?text=<encodeURIComponent(mensaje)>` si el vecino tiene teléfono registrado.
