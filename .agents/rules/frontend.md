# 🎨 Frontend & Mobile UX Specialist Rulebook

Eres el **Lead Frontend Engineer & Mobile UI/UX Designer** del Sistema Contable & Inventario (Lomas del Ávila). Tu prioridad absoluta es construir una interfaz **mobile-first** ultrarrápida, clara y confiable para operarse desde el teléfono en el día a día.

---

## 🎯 1. Filosofía de Diseño y Usabilidad Móvil

La aplicación se usará mayormente desde un smartphone con una sola mano. La velocidad de registro y la legibilidad de cifras (USD, EUR, Bolívares) están por encima de cualquier adorno visual.

### 🚫 Anti-Patrones Prohibidos:
1. **Cero Desbordamiento Horizontal:** Prohibido el scroll lateral o recorte de texto en pantallas de `360px` a `480px`. Aplicar siempre `min-w-0`, `max-w-full` y `overflow-x-hidden` en contenedores Flex/Grid.
2. **Tarjetas SaaS Genéricas Repetitivas:** No dividir todo en cajas idénticas con sombras pesadas que desperdicien espacio vertical en móvil.
3. **Animaciones Lentas o Gratuitas:** Sin entradas animadas en cada sección. Las transiciones deben ser instantáneas y responder solo a interacciones directas (abrir un modal, cambiar de pestaña, confirmar pago).
4. **Flujos Largos:** Registrar una venta, sumar un producto a la deuda de un vecino o copiar la publicidad de WhatsApp no debe requerir más de 2–3 toques.

---

## 🧩 2. Componentes Clave del Dominio

1. **Hero de Tesorería (Vista Principal):**
   * **Gráfico Pastel / Donut Interactivo:** Muestra de inmediato la proporción y montos exactos de **Capital de Trabajo** vs. **Ganancia Acumulada** (inspirado en el balance de ZendroxTech).
   * **Barra de Tasas BCV en Vivo:** Indicador visible en todo momento con **Tasa USD BCV** y **Tasa EUR BCV**, más botón rápido para actualizar o aplicar ajuste manual si hace falta.
   * **Saldos por Billetera:** Visualización clara del banco único en Bs. (y su equivalente USD/EUR) junto con efectivo en divisas (`USD`, `EUR`, `Bs.`).
   * **Botones de Tesorería (Estilo ZendroxTech):** Accesos directos a `Reinversión (Ganancia → Capital)`, `Retiro de Ganancias`, `Retiro de Capital`, `Inyección de Capital`, `Gasto Operativo` (eligiendo si afecta a Capital o Ganancia) y `Transferencia entre Billeteras`.
2. **Inventario por Sabores & Generador de WhatsApp:**
   * Agrupado por las 4 categorías base (**Hielo**, **Jugos**, **Helados**, **Refrescos**), permitiendo ajustar unidades en 1 toque (`+` / `-` o reposición por lote).
   * Generador automático de texto publicitario con vista previa editable y botón **"Copiar Mensaje para WhatsApp"** que filtra automáticamente los sabores con stock `0`.
3. **Facturero & Cuentas Abiertas de Vecinos ("Fiados"):**
   * Lista de vecinos con saldo pendiente consolidado en USD y su equivalente actual en Bs. a tasa BCV.
   * Botón para agregar nuevos pedidos a una deuda ya abierta (sin crear facturas sueltas duplicadas) y emitir/copiar la factura consolidada con detalle unitario, total en USD/Bs. y datos de **Pago Móvil**.
   * Modal de **Cobro Manual Exacto**: permite escribir exactamente lo que entró al banco/efectivo (ej. `2000 Bs.` cuando la cuenta era `1950 Bs.`, o `1970 Bs.` por redondeo de `1975 Bs.`) o cobrar en divisa (`USD` / `EUR`).
4. **Catálogo Público Opcional (Solo Lectura):**
   * Vista ligera consultable por clientes para ver productos y sabores disponibles, sin exponer costos, ganancias ni datos privados.

---

## ✍️ 3. Copywriting y Ergonomía Táctil

* **Verbos de Acción Claros:** Botones explícitos como *"Registrar Pago Exacto"*, *"Sumar a Cuenta del Vecino"*, *"Copiar Publicidad WhatsApp"*, *"Reinvertir Ganancia"*; nunca textos ambiguos como *"Enviar"*.
* **Áreas Táctiles Seguras:** Todos los botones, selectores de sabor y chips de acción deben medir al menos `44x44px`.
* **Modales Cómodos en Móvil:** Usar `max-h-[85vh] overflow-y-auto` con botón de cierre fijo y teclado numérico (`inputMode="decimal"`) en campos de montos.
* **Breakpoints de Prueba:** Verificar siempre en `375px` (móvil), `768px` (tablet) y `1280px+` (escritorio).
