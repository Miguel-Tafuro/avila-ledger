import React, { useEffect, useState } from "react";
import {
  AlertTriangle,
  Check,
  Copy,
  CreditCard,
  Megaphone,
  Minus,
  PackagePlus,
  Pencil,
  Plus,
  Send,
  Star,
  Trash2,
  X
} from "lucide-react";
import { copyToClipboard, formatUsd, shareViaWhatsApp } from "../api";

const EMOJIS_SUGERIDOS = ["🍦", "🍓", "🍫", "💛", "🥥", "🫐", "🍰", "🧁", "🧊", "🥤", "🧃", "🍊", "🍑", "🍋", "🍍"];

export default function TabInventarioWhatsApp({
  productos,
  cuentas,
  tasaUsdBcv,
  capitalDisponibleUsd = 0,
  gananciaDisponibleUsd = 0,
  publicidad,
  configWs,
  pagosMoviles,
  onAjustarStock,
  onReponerStock,
  onCrearProducto,
  onEditarProducto,
  onEliminarProducto,
  onCrearSabor,
  onEditarSabor,
  onEliminarSabor,
  onToggleSaborWs,
  onGuardarConfigWs,
  onCrearPagoMovil,
  onMarcarDefaultPm,
  onEliminarPm,
  loading
}) {
  const [subTab, setSubTab] = useState("stock"); // 'stock' | 'whatsapp' | 'pagos'
  const [mensajeEditable, setMensajeEditable] = useState("");
  const [copied, setCopied] = useState(false);

  // Modal Comprar / Surtir lote a nivel de Producto (multi-sabor en 1 solo pago o varias partes)
  const [reponerProd, setReponerProd] = useState(null);
  const [cantidadesLote, setCantidadesLote] = useState({});
  const [reponerEnPartes, setReponerEnPartes] = useState(false);
  const [partesReponer, setPartesReponer] = useState(["", ""]);
  const [formReponer, setFormReponer] = useState({
    origen: "compra_tesoreria",
    id_cuenta_origen: "",
    monto_pagado_nativo: "",
    afecta_a: "capital",
    referencia_pago: ""
  });

  // Modal Nuevo Producto
  const [nuevoProdOpen, setNuevoProdOpen] = useState(false);
  const [formProd, setFormProd] = useState({
    categoria: "helados",
    nombre: "",
    emoji: "🍦",
    costo_unitario_usd: "0.00",
    precio_venta_usd: "1.60",
    incluir_en_publicidad_ws: true,
    formato_linea_unica: false,
    sabor_inicial_nombre: "",
    sabor_inicial_emoji: "✨",
    sabor_inicial_stock: "0"
  });

  // Modal Editar Producto
  const [editProdTarget, setEditProdTarget] = useState(null);
  const [formEditProd, setFormEditProd] = useState({
    categoria: "helados",
    nombre: "",
    emoji: "🍦",
    costo_unitario_usd: "0.00",
    precio_venta_usd: "1.60",
    incluir_en_publicidad_ws: true,
    formato_linea_unica: false
  });

  // Modal Nuevo Sabor
  const [nuevoSaborProd, setNuevoSaborProd] = useState(null);
  const [formSabor, setFormSabor] = useState({
    nombre_sabor: "",
    emoji: "🍓",
    stock_actual: "6",
    incluir_en_publicidad_ws: true
  });

  // Modal Editar Sabor
  const [editSaborTarget, setEditSaborTarget] = useState(null);
  const [formEditSabor, setFormEditSabor] = useState({
    nombre_sabor: "",
    emoji: "🍓",
    stock_actual: "0"
  });

  // Modal Confirmación Borrado Lógico (Producto o Sabor)
  const [deleteConfirm, setDeleteConfirm] = useState(null);

  const [formConfig, setFormConfig] = useState({
    encabezado_publicidad_ws: "",
    pie_publicidad_ws: "",
    telefono_whatsapp: ""
  });

  const [formPm, setFormPm] = useState({
    alias: "",
    banco: "",
    cedula_rif: "",
    telefono: "",
    es_predeterminado: false
  });

  useEffect(() => {
    setMensajeEditable(publicidad?.mensaje || "");
  }, [publicidad]);

  useEffect(() => {
    if (configWs) {
      setFormConfig({
        encabezado_publicidad_ws: configWs.encabezado_publicidad_ws || "",
        pie_publicidad_ws: configWs.pie_publicidad_ws || "",
        telefono_whatsapp: configWs.telefono_whatsapp || ""
      });
    }
  }, [configWs]);

  const handleCopyAd = async () => {
    await copyToClipboard(mensajeEditable);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const abrirEditarProducto = (prod) => {
    setEditProdTarget(prod);
    setFormEditProd({
      categoria: prod.categoria,
      nombre: prod.nombre,
      emoji: prod.emoji || "📦",
      costo_unitario_usd: Number(prod.costo_unitario_usd).toFixed(2),
      precio_venta_usd: Number(prod.precio_venta_usd).toFixed(2),
      incluir_en_publicidad_ws: Boolean(prod.incluir_en_publicidad_ws),
      formato_linea_unica: Boolean(prod.formato_linea_unica)
    });
  };

  const abrirEditarSabor = (prod, sab) => {
    setEditSaborTarget({ prod, sab });
    setFormEditSabor({
      nombre_sabor: sab.nombre_sabor,
      emoji: sab.emoji || "✨",
      stock_actual: String(sab.stock_actual)
    });
  };

  const abrirComprarLote = (prod) => {
    const defaultW = cuentas.find((c) => c.tipo === "banco_ves") || cuentas[0];
    const initQty = {};
    prod.sabores.forEach((s) => {
      initQty[s.id] = prod.sabores.length === 1 ? "6" : "0";
    });
    setReponerProd(prod);
    setCantidadesLote(initQty);
    setReponerEnPartes(false);
    setPartesReponer(["", ""]);
    setFormReponer({
      origen: "compra_tesoreria",
      id_cuenta_origen: defaultW ? String(defaultW.id) : "",
      monto_pagado_nativo: "",
      afecta_a: "capital",
      referencia_pago: ""
    });
  };

  const cambiarCantidadLote = (saborId, delta) => {
    setCantidadesLote((prev) => {
      const actual = Math.max(0, parseInt(prev[saborId] || "0", 10) || 0);
      return { ...prev, [saborId]: String(Math.max(0, actual + delta)) };
    });
  };

  const handleSubmitReponer = async (e) => {
    e.preventDefault();
    if (!reponerProd) return;
    const itemsLote = Object.entries(cantidadesLote)
      .map(([idSabor, val]) => ({
        id_sabor_variante: Number(idSabor),
        cantidad: parseInt(val || "0", 10) || 0
      }))
      .filter((it) => it.cantidad > 0);

    if (itemsLote.length === 0) return;

    const partesValidas = partesReponer
      .map((v) => parseFloat(v))
      .filter((n) => Number.isFinite(n) && n > 0);

    const esCompra = formReponer.origen === "compra_tesoreria";
    if (esCompra && reponerEnPartes && partesValidas.length === 0) return;

    const ok = await onReponerStock({
      items: itemsLote,
      origen: formReponer.origen,
      id_cuenta_origen: esCompra && formReponer.id_cuenta_origen ? Number(formReponer.id_cuenta_origen) : null,
      monto_pagado_nativo:
        esCompra && !reponerEnPartes && formReponer.monto_pagado_nativo
          ? parseFloat(formReponer.monto_pagado_nativo)
          : null,
      partes_monto: esCompra && reponerEnPartes ? partesValidas : null,
      afecta_a: formReponer.afecta_a,
      referencia_pago: formReponer.referencia_pago.trim() || null
    });
    if (ok) setReponerProd(null);
  };

  const handleSubmitProd = async (e) => {
    e.preventDefault();
    const ok = await onCrearProducto({
      ...formProd,
      costo_unitario_usd: parseFloat(formProd.costo_unitario_usd),
      precio_venta_usd: parseFloat(formProd.precio_venta_usd),
      sabor_inicial_stock: Number(formProd.sabor_inicial_stock || 0)
    });
    if (ok) {
      setNuevoProdOpen(false);
      setFormProd({
        categoria: "helados",
        nombre: "",
        emoji: "🍦",
        costo_unitario_usd: "0.00",
        precio_venta_usd: "1.60",
        incluir_en_publicidad_ws: true,
        formato_linea_unica: false,
        sabor_inicial_nombre: "",
        sabor_inicial_emoji: "✨",
        sabor_inicial_stock: "0"
      });
    }
  };

  const handleSubmitEditProd = async (e) => {
    e.preventDefault();
    if (!editProdTarget) return;
    const ok = await onEditarProducto(editProdTarget.id, {
      categoria: formEditProd.categoria,
      nombre: formEditProd.nombre,
      emoji: formEditProd.emoji,
      costo_unitario_usd: parseFloat(formEditProd.costo_unitario_usd),
      precio_venta_usd: parseFloat(formEditProd.precio_venta_usd),
      incluir_en_publicidad_ws: formEditProd.incluir_en_publicidad_ws,
      formato_linea_unica: formEditProd.formato_linea_unica
    });
    if (ok) setEditProdTarget(null);
  };

  const handleSubmitSabor = async (e) => {
    e.preventDefault();
    const ok = await onCrearSabor({
      id_producto: nuevoSaborProd.id,
      nombre_sabor: formSabor.nombre_sabor,
      emoji: formSabor.emoji,
      stock_actual: Number(formSabor.stock_actual || 0),
      incluir_en_publicidad_ws: Boolean(nuevoSaborProd.incluir_en_publicidad_ws)
    });
    if (ok) {
      setNuevoSaborProd(null);
      setFormSabor({ ...formSabor, nombre_sabor: "" });
    }
  };

  const handleSubmitEditSabor = async (e) => {
    e.preventDefault();
    if (!editSaborTarget) return;
    const ok = await onEditarSabor(editSaborTarget.sab.id, {
      nombre_sabor: formEditSabor.nombre_sabor,
      emoji: formEditSabor.emoji,
      stock_actual: Number(formEditSabor.stock_actual)
    });
    if (ok) setEditSaborTarget(null);
  };

  const handleConfirmDelete = async () => {
    if (!deleteConfirm) return;
    let ok = false;
    if (deleteConfirm.type === "producto") {
      ok = await onEliminarProducto(deleteConfirm.id);
    } else {
      ok = await onEliminarSabor(deleteConfirm.id);
    }
    if (ok) setDeleteConfirm(null);
  };

  const handleSubmitPm = async (e) => {
    e.preventDefault();
    const ok = await onCrearPagoMovil(formPm);
    if (ok) {
      setFormPm({ alias: "", banco: "", cedula_rif: "", telefono: "", es_predeterminado: false });
    }
  };

  return (
    <div className="space-y-4 min-w-0">
      <div className="grid grid-cols-3 gap-2">
        <button
          type="button"
          onClick={() => setSubTab("stock")}
          className={`py-2.5 px-2 rounded-xl text-xs font-bold border min-h-[44px] ${
            subTab === "stock"
              ? "bg-indigo-600 border-indigo-500 text-white"
              : "bg-slate-900 border-slate-800 text-slate-300"
          }`}
        >
          Stock & Sabores
        </button>
        <button
          type="button"
          onClick={() => setSubTab("whatsapp")}
          className={`py-2.5 px-2 rounded-xl text-xs font-bold border min-h-[44px] ${
            subTab === "whatsapp"
              ? "bg-emerald-600 border-emerald-500 text-white"
              : "bg-slate-900 border-slate-800 text-slate-300"
          }`}
        >
          Publicidad WS
        </button>
        <button
          type="button"
          onClick={() => setSubTab("pagos")}
          className={`py-2.5 px-2 rounded-xl text-xs font-bold border min-h-[44px] ${
            subTab === "pagos"
              ? "bg-sky-600 border-sky-500 text-white"
              : "bg-slate-900 border-slate-800 text-slate-300"
          }`}
        >
          Pagos Móviles
        </button>
      </div>

      {/* SUBTAB 1: INVENTARIO */}
      {subTab === "stock" && (
        <div className="space-y-4">
          <div className="flex flex-wrap justify-between items-center gap-2">
            <h3 className="font-bold text-sm text-white">Productos, Presentaciones y Sabores</h3>
            <button
              type="button"
              onClick={() => setNuevoProdOpen(true)}
              className="bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-bold px-3 py-2 rounded-xl flex items-center gap-1.5 min-h-[44px]"
            >
              <Plus className="w-4 h-4" /> Nuevo Producto
            </button>
          </div>

          <div className="bg-slate-900/80 border border-slate-800 rounded-xl px-3.5 py-2.5 text-[11px] text-slate-300 space-y-1">
            <p>
              <strong className="text-indigo-300">Comprar / Surtir Lote (en cada producto):</strong> ingresa varios sabores juntos en un solo pago desde Tesorería (+ comisión Pago Móvil opcional).
            </p>
            <p>
              <strong className="text-white">- / + Conteo físico:</strong> solo corrige descuadres reales (sin mover dinero). Para regalos o consumo propio usa <strong className="text-pink-300">Facturar → Regalo / Propio</strong>.
            </p>
          </div>

          {productos.map((prod) => (
            <div key={prod.id} className="bg-slate-900 border border-slate-800 rounded-2xl p-4 space-y-3 min-w-0">
              <div className="flex flex-wrap items-start justify-between gap-2 border-b border-slate-800 pb-3">
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <h4 className="font-bold text-sm text-white break-words">
                      {prod.emoji} {prod.nombre}
                    </h4>
                    {prod.incluir_en_publicidad_ws && (
                      <span className="text-[10px] font-bold bg-emerald-500/15 border border-emerald-500/30 text-emerald-300 px-1.5 py-0.5 rounded-md">
                        Publicidad WS
                      </span>
                    )}
                  </div>
                  <p className="text-[11px] text-slate-400 mt-0.5">
                    Venta: <strong className="text-emerald-400">{formatUsd(prod.precio_venta_usd)}</strong> • Costo:{" "}
                    {formatUsd(prod.costo_unitario_usd)}
                  </p>
                </div>

                <div className="flex flex-wrap items-center gap-1.5 shrink-0">
                  <button
                    type="button"
                    disabled={prod.sabores.length === 0}
                    onClick={() => abrirComprarLote(prod)}
                    className="bg-indigo-600/20 hover:bg-indigo-600/30 disabled:opacity-40 border border-indigo-500/40 text-indigo-200 text-xs font-bold px-3 py-1.5 rounded-xl flex items-center gap-1.5 min-h-[40px]"
                    title="Comprar o surtir varios sabores de este producto en un solo pago"
                  >
                    <PackagePlus className="w-3.5 h-3.5" /> Comprar / Surtir
                  </button>
                  <button
                    type="button"
                    onClick={() => setNuevoSaborProd(prod)}
                    className="bg-slate-800 hover:bg-slate-700 border border-slate-700 text-slate-200 text-xs font-semibold px-2.5 py-1.5 rounded-xl flex items-center gap-1 min-h-[40px]"
                  >
                    <Plus className="w-3.5 h-3.5" /> Sabor
                  </button>
                  <button
                    type="button"
                    onClick={() => abrirEditarProducto(prod)}
                    className="w-10 h-10 rounded-xl bg-slate-800 hover:bg-slate-700 border border-slate-700 text-slate-200 flex items-center justify-center"
                    title="Editar producto"
                    aria-label={`Editar ${prod.nombre}`}
                  >
                    <Pencil className="w-4 h-4" />
                  </button>
                  <button
                    type="button"
                    onClick={() =>
                      setDeleteConfirm({
                        type: "producto",
                        id: prod.id,
                        label: `${prod.emoji} ${prod.nombre}`
                      })
                    }
                    className="w-10 h-10 rounded-xl bg-slate-800 hover:bg-rose-600/30 border border-slate-700 text-rose-400 flex items-center justify-center"
                    title="Eliminar producto"
                    aria-label={`Eliminar ${prod.nombre}`}
                  >
                    <Trash2 className="w-4 h-4" />
                  </button>
                </div>
              </div>

              <div className="space-y-2">
                {prod.sabores.length === 0 ? (
                  <p className="text-xs text-slate-500 py-2 text-center">
                    Sin sabores activos. Usa "+ Sabor" para agregar variantes.
                  </p>
                ) : (
                  prod.sabores.map((sab) => (
                    <div
                      key={sab.id}
                      className="bg-slate-950/70 border border-slate-800 rounded-xl p-3 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2.5 text-xs"
                    >
                      <div className="flex items-start gap-2 min-w-0">
                        <span className="text-base shrink-0 leading-snug">{sab.emoji}</span>
                        <span className="font-semibold text-slate-100 break-words leading-snug">
                          {sab.nombre_sabor}
                        </span>
                      </div>

                      <div className="flex items-center justify-between sm:justify-end gap-2 pt-2 sm:pt-0 border-t sm:border-t-0 border-slate-800/70 shrink-0">
                        <div
                          className="flex items-center gap-1 bg-slate-900 border border-slate-800 rounded-lg p-0.5"
                          title="Ajuste rápido de conteo físico (sin mover dinero)"
                        >
                          <button
                            type="button"
                            disabled={sab.stock_actual <= 0}
                            onClick={() => onAjustarStock(sab.id, -1)}
                            className="w-9 h-9 rounded-md bg-slate-800 hover:bg-slate-700 disabled:opacity-40 flex items-center justify-center text-white"
                            title="Restar 1 unidad (conteo físico, sin mover dinero)"
                          >
                            <Minus className="w-3.5 h-3.5" />
                          </button>
                          <span
                            className={`w-8 text-center font-mono font-bold text-xs ${
                              sab.stock_actual > 0 ? "text-white" : "text-rose-400"
                            }`}
                          >
                            {sab.stock_actual}
                          </span>
                          <button
                            type="button"
                            onClick={() => onAjustarStock(sab.id, 1)}
                            className="w-9 h-9 rounded-md bg-slate-800 hover:bg-slate-700 flex items-center justify-center text-white"
                            title="Sumar 1 unidad (conteo físico, sin mover dinero)"
                          >
                            <Plus className="w-3.5 h-3.5" />
                          </button>
                        </div>

                        <div className="flex items-center gap-1.5">
                          {prod.incluir_en_publicidad_ws && (
                            <button
                              type="button"
                              onClick={() => onToggleSaborWs(sab)}
                              className={`px-2.5 py-1 rounded-lg text-[10px] font-bold border min-h-[38px] ${
                                sab.incluir_en_publicidad_ws
                                  ? "bg-emerald-500/15 border-emerald-500/30 text-emerald-300"
                                  : "bg-slate-800 border-slate-700 text-slate-500"
                              }`}
                              title="Incluir o excluir este sabor del anuncio de WhatsApp"
                            >
                              WS
                            </button>
                          )}
                          <button
                            type="button"
                            onClick={() => abrirEditarSabor(prod, sab)}
                            className="w-9 h-9 rounded-lg bg-slate-800 hover:bg-slate-700 border border-slate-700 text-slate-200 flex items-center justify-center"
                            title="Editar sabor"
                            aria-label={`Editar sabor ${sab.nombre_sabor}`}
                          >
                            <Pencil className="w-3.5 h-3.5" />
                          </button>
                          <button
                            type="button"
                            onClick={() =>
                              setDeleteConfirm({
                                type: "sabor",
                                id: sab.id,
                                label: `${sab.emoji} ${sab.nombre_sabor} (${prod.nombre})`
                              })
                            }
                            className="w-9 h-9 rounded-lg bg-slate-800 hover:bg-rose-600/30 border border-slate-700 text-rose-400 flex items-center justify-center"
                            title="Eliminar sabor"
                            aria-label={`Eliminar sabor ${sab.nombre_sabor}`}
                          >
                            <Trash2 className="w-3.5 h-3.5" />
                          </button>
                        </div>
                      </div>
                    </div>
                  ))
                )}
              </div>
            </div>
          ))}
        </div>
      )}

      {/* SUBTAB 2: PUBLICIDAD WHATSAPP */}
      {subTab === "whatsapp" && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
          <div className="lg:col-span-7 bg-slate-900 border border-slate-800 rounded-2xl p-4 space-y-3">
            <div className="flex items-center justify-between">
              <h3 className="font-bold text-sm text-white flex items-center gap-2">
                <Megaphone className="w-4 h-4 text-emerald-400" />
                <span>Anuncio Automático (Solo Stock &gt; 0)</span>
              </h3>
              <span className="text-[11px] text-emerald-300 bg-emerald-500/10 px-2 py-0.5 rounded-lg">
                {publicidad?.sabores_activos_count || 0} sabores activos
              </span>
            </div>

            <textarea
              rows={13}
              value={mensajeEditable}
              onChange={(e) => setMensajeEditable(e.target.value)}
              className="w-full bg-slate-950 border border-slate-800 rounded-2xl p-3.5 text-xs text-slate-100 leading-relaxed font-sans focus:outline-none focus:ring-2 focus:ring-emerald-500"
            />

            <div className="grid grid-cols-2 gap-2.5">
              <button
                type="button"
                onClick={handleCopyAd}
                className="bg-slate-800 hover:bg-slate-700 border border-slate-700 text-white font-bold py-3 rounded-xl text-xs flex items-center justify-center gap-2 min-h-[44px]"
              >
                {copied ? <Check className="w-4 h-4 text-emerald-400" /> : <Copy className="w-4 h-4" />}
                <span>{copied ? "¡Copiado!" : "Copiar Publicidad"}</span>
              </button>
              <button
                type="button"
                onClick={() => shareViaWhatsApp(mensajeEditable)}
                className="bg-emerald-600 hover:bg-emerald-500 text-white font-bold py-3 rounded-xl text-xs flex items-center justify-center gap-2 min-h-[44px]"
              >
                <Send className="w-4 h-4" />
                <span>Enviar a WhatsApp</span>
              </button>
            </div>
          </div>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              onGuardarConfigWs(formConfig);
            }}
            className="lg:col-span-5 bg-slate-900 border border-slate-800 rounded-2xl p-4 space-y-3 text-xs h-fit"
          >
            <h4 className="font-bold text-sm text-white">Plantilla Base de Cabecera y Pie</h4>
            <div>
              <label className="block text-slate-400 mb-1">Encabezado</label>
              <textarea
                rows={3}
                value={formConfig.encabezado_publicidad_ws}
                onChange={(e) => setFormConfig({ ...formConfig, encabezado_publicidad_ws: e.target.value })}
                className="w-full bg-slate-800 border border-slate-700 rounded-xl p-2.5 text-white"
              />
            </div>
            <div>
              <label className="block text-slate-400 mb-1">Pie de mensaje</label>
              <textarea
                rows={3}
                value={formConfig.pie_publicidad_ws}
                onChange={(e) => setFormConfig({ ...formConfig, pie_publicidad_ws: e.target.value })}
                className="w-full bg-slate-800 border border-slate-700 rounded-xl p-2.5 text-white"
              />
            </div>
            <button
              type="submit"
              disabled={loading}
              className="w-full bg-indigo-600 hover:bg-indigo-500 text-white font-bold py-2.5 rounded-xl min-h-[44px]"
            >
              Guardar Plantilla
            </button>
          </form>
        </div>
      )}

      {/* SUBTAB 3: PAGOS MOVILES */}
      {subTab === "pagos" && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
          <div className="lg:col-span-7 space-y-2.5">
            {pagosMoviles.map((pm) => (
              <div
                key={pm.id}
                className="bg-slate-900 border border-slate-800 rounded-2xl p-4 flex items-center justify-between gap-3 text-xs"
              >
                <div className="space-y-0.5 min-w-0">
                  <div className="flex items-center gap-2">
                    <CreditCard className="w-4 h-4 text-sky-400 shrink-0" />
                    <span className="font-bold text-white truncate">{pm.alias}</span>
                    {pm.es_predeterminado && (
                      <span className="text-[10px] bg-emerald-500/20 text-emerald-300 px-2 py-0.5 rounded-full font-bold">
                        Principal
                      </span>
                    )}
                  </div>
                  <p className="text-slate-300">
                    {pm.banco} • {pm.cedula_rif} • {pm.telefono}
                  </p>
                </div>
                <div className="flex items-center gap-1.5 shrink-0">
                  {!pm.es_predeterminado && (
                    <button
                      type="button"
                      onClick={() => onMarcarDefaultPm(pm.id)}
                      className="p-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-amber-300 min-h-[40px]"
                      title="Marcar como principal"
                    >
                      <Star className="w-4 h-4" />
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={() => onEliminarPm(pm.id)}
                    className="p-2 rounded-xl bg-slate-800 hover:bg-rose-600/30 text-rose-400 min-h-[40px]"
                    title="Eliminar"
                  >
                    <Trash2 className="w-4 h-4" />
                  </button>
                </div>
              </div>
            ))}
          </div>

          <form
            onSubmit={handleSubmitPm}
            className="lg:col-span-5 bg-slate-900 border border-slate-800 rounded-2xl p-4 space-y-3 text-xs h-fit"
          >
            <h4 className="font-bold text-sm text-white">Agregar Nuevo Pago Móvil</h4>
            <input
              type="text"
              required
              placeholder="Alias (Ej: Pago Móvil Banesco)"
              value={formPm.alias}
              onChange={(e) => setFormPm({ ...formPm, alias: e.target.value })}
              className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-white min-h-[44px]"
            />
            <input
              type="text"
              required
              placeholder="Banco (Ej: Banesco / Mercantil)"
              value={formPm.banco}
              onChange={(e) => setFormPm({ ...formPm, banco: e.target.value })}
              className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-white min-h-[44px]"
            />
            <input
              type="text"
              required
              placeholder="Cédula o RIF (Ej: V-12345678)"
              value={formPm.cedula_rif}
              onChange={(e) => setFormPm({ ...formPm, cedula_rif: e.target.value })}
              className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-white min-h-[44px]"
            />
            <input
              type="text"
              required
              placeholder="Teléfono (Ej: 04141234567)"
              value={formPm.telefono}
              onChange={(e) => setFormPm({ ...formPm, telefono: e.target.value })}
              className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-white min-h-[44px]"
            />
            <label className="flex items-center gap-2 text-slate-300">
              <input
                type="checkbox"
                checked={formPm.es_predeterminado}
                onChange={(e) => setFormPm({ ...formPm, es_predeterminado: e.target.checked })}
                className="w-4 h-4 accent-emerald-500"
              />
              <span>Usar como predeterminado</span>
            </label>
            <button
              type="submit"
              disabled={loading}
              className="w-full bg-sky-600 hover:bg-sky-500 text-white font-bold py-3 rounded-xl min-h-[44px]"
            >
              Guardar Pago Móvil
            </button>
          </form>
        </div>
      )}

      {/* MODAL COMPRAR / SURTIR LOTE MULTI-SABOR */}
      {reponerProd && (() => {
        const totalUnidades = Object.values(cantidadesLote).reduce(
          (acc, v) => acc + (parseInt(v || "0", 10) || 0),
          0
        );
        const costoRefUsd = totalUnidades * Number(reponerProd.costo_unitario_usd || 0);
        const walletSel = cuentas.find((c) => String(c.id) === String(formReponer.id_cuenta_origen));
        const partesValidas = partesReponer
          .map((v) => parseFloat(v))
          .filter((n) => Number.isFinite(n) && n > 0);
        const montoTotalNativo = reponerEnPartes
          ? partesValidas.reduce((acc, n) => acc + n, 0)
          : parseFloat(formReponer.monto_pagado_nativo) || 0;
        const tasa = Number(tasaUsdBcv || 1);
        const totalUsdEq = walletSel?.moneda === "USD" ? montoTotalNativo : montoTotalNativo / tasa;

        return (
          <div className="fixed inset-0 bg-black/80 backdrop-blur-sm z-50 flex items-center justify-center p-4">
            <div className="bg-slate-900 border border-slate-800 rounded-2xl max-w-md w-full max-h-[85vh] overflow-y-auto p-5 space-y-4">
              <div className="flex justify-between items-center border-b border-slate-800 pb-3">
                <div className="min-w-0">
                  <h3 className="font-bold text-white text-sm truncate">
                    Comprar / Surtir Lote — {reponerProd.emoji} {reponerProd.nombre}
                  </h3>
                  <p className="text-[11px] text-slate-400">
                    Anota las unidades de cada sabor en un solo pago
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => setReponerProd(null)}
                  className="text-slate-400 hover:text-white p-1.5 min-w-[40px] min-h-[40px] flex items-center justify-center rounded-lg shrink-0"
                >
                  <X className="w-5 h-5" />
                </button>
              </div>

              <form onSubmit={handleSubmitReponer} className="space-y-3 text-xs">
                <div className="space-y-1.5 max-h-52 overflow-y-auto pr-1">
                  {reponerProd.sabores.map((sab) => {
                    const qtyVal = cantidadesLote[sab.id] ?? "0";
                    return (
                      <div
                        key={sab.id}
                        className="bg-slate-950/70 border border-slate-800 rounded-xl p-2 flex items-center justify-between gap-2"
                      >
                        <div className="min-w-0">
                          <p className="font-semibold text-slate-100 truncate">
                            {sab.emoji} {sab.nombre_sabor}
                          </p>
                          <p className="text-[10px] text-slate-400">Stock actual: {sab.stock_actual}</p>
                        </div>
                        <div className="flex items-center gap-1 shrink-0">
                          <button
                            type="button"
                            onClick={() => cambiarCantidadLote(sab.id, -1)}
                            className="w-9 h-9 rounded-lg bg-slate-800 hover:bg-slate-700 text-white flex items-center justify-center"
                          >
                            <Minus className="w-3.5 h-3.5" />
                          </button>
                          <input
                            type="number"
                            min="0"
                            inputMode="numeric"
                            value={qtyVal}
                            onChange={(e) =>
                              setCantidadesLote((prev) => ({ ...prev, [sab.id]: e.target.value }))
                            }
                            className="w-14 text-center bg-slate-800 border border-slate-700 rounded-lg py-1.5 text-white font-mono text-xs min-h-[36px]"
                          />
                          <button
                            type="button"
                            onClick={() => cambiarCantidadLote(sab.id, 1)}
                            className="w-9 h-9 rounded-lg bg-slate-800 hover:bg-slate-700 text-white flex items-center justify-center"
                          >
                            <Plus className="w-3.5 h-3.5" />
                          </button>
                        </div>
                      </div>
                    );
                  })}
                </div>

                <div className="bg-slate-950 border border-slate-800 rounded-xl p-3 flex items-center justify-between">
                  <span className="text-slate-300 font-semibold">
                    Total lote: <strong className="text-white font-mono">{totalUnidades} uds</strong>
                  </span>
                  <span className="text-slate-400">
                    Costo ref.: <strong className="text-emerald-400 font-mono">{formatUsd(costoRefUsd)}</strong>
                  </span>
                </div>

                <div className="grid grid-cols-2 gap-2">
                  <button
                    type="button"
                    onClick={() => setFormReponer({ ...formReponer, origen: "compra_tesoreria" })}
                    className={`py-2.5 px-2 rounded-xl border font-semibold min-h-[44px] ${
                      formReponer.origen === "compra_tesoreria"
                        ? "bg-emerald-600/25 border-emerald-500 text-emerald-200"
                        : "bg-slate-800 border-slate-700 text-slate-400"
                    }`}
                  >
                    Descontar de Tesorería
                  </button>
                  <button
                    type="button"
                    onClick={() => setFormReponer({ ...formReponer, origen: "carga_directa" })}
                    className={`py-2.5 px-2 rounded-xl border font-semibold min-h-[44px] ${
                      formReponer.origen === "carga_directa"
                        ? "bg-indigo-600/25 border-indigo-500 text-indigo-200"
                        : "bg-slate-800 border-slate-700 text-slate-400"
                    }`}
                  >
                    Surtido Sin Pago (Carga)
                  </button>
                </div>

                {formReponer.origen === "compra_tesoreria" && (
                  <>
                    <div>
                      <label className="block text-slate-400 mb-1">Billetera con la que pagaste *</label>
                      <select
                        value={formReponer.id_cuenta_origen}
                        onChange={(e) => setFormReponer({ ...formReponer, id_cuenta_origen: e.target.value })}
                        className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-white min-h-[44px]"
                        required
                      >
                        {cuentas.map((c) => (
                          <option key={c.id} value={c.id}>
                            {c.nombre} ({c.saldo_actual.toFixed(2)} {c.moneda})
                          </option>
                        ))}
                      </select>
                    </div>
                    <div className="grid grid-cols-2 gap-2">
                      <button
                        type="button"
                        onClick={() => setReponerEnPartes(false)}
                        className={`py-2 px-2.5 rounded-xl border text-[11px] font-semibold min-h-[40px] ${
                          !reponerEnPartes
                            ? "bg-indigo-600/25 border-indigo-500 text-indigo-200"
                            : "bg-slate-800 border-slate-700 text-slate-400"
                        }`}
                      >
                        Monto total de una
                      </button>
                      <button
                        type="button"
                        onClick={() => {
                          setReponerEnPartes(true);
                          if (partesReponer.every((p) => !p) && formReponer.monto_pagado_nativo) {
                            setPartesReponer([formReponer.monto_pagado_nativo, ""]);
                          }
                        }}
                        className={`py-2 px-2.5 rounded-xl border text-[11px] font-semibold min-h-[40px] ${
                          reponerEnPartes
                            ? "bg-emerald-600/25 border-emerald-500 text-emerald-200"
                            : "bg-slate-800 border-slate-700 text-slate-400"
                        }`}
                      >
                        En distintas partes
                      </button>
                    </div>

                    {reponerEnPartes ? (
                      <div className="space-y-2 bg-slate-950/60 border border-slate-800 rounded-xl p-3">
                        <p className="text-[11px] text-slate-400">
                          Anota cada parte ({walletSel?.moneda || "VES"}) — se sumarán automáticamente:
                        </p>
                        {partesReponer.map((val, idx) => (
                          <div key={idx} className="flex items-center gap-2">
                            <span className="text-[11px] text-slate-400 font-semibold w-14 shrink-0">
                              Parte #{idx + 1}
                            </span>
                            <input
                              type="number"
                              step="0.01"
                              min="0.01"
                              inputMode="decimal"
                              placeholder="0.00"
                              required={idx === 0}
                              value={val}
                              onChange={(e) => {
                                const next = [...partesReponer];
                                next[idx] = e.target.value;
                                setPartesReponer(next);
                              }}
                              className="flex-1 bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-white font-mono min-h-[42px]"
                            />
                            {partesReponer.length > 2 && (
                              <button
                                type="button"
                                onClick={() => setPartesReponer((prev) => prev.filter((_, i) => i !== idx))}
                                className="w-10 h-10 rounded-xl bg-slate-800 hover:bg-rose-600/30 text-rose-400 flex items-center justify-center shrink-0"
                                title="Quitar parte"
                              >
                                <Trash2 className="w-4 h-4" />
                              </button>
                            )}
                          </div>
                        ))}
                        <button
                          type="button"
                          onClick={() => setPartesReponer((prev) => [...prev, ""])}
                          className="w-full bg-slate-800 hover:bg-slate-700 border border-dashed border-slate-600 text-indigo-300 font-semibold py-2 rounded-xl flex items-center justify-center gap-1 min-h-[38px]"
                        >
                          <Plus className="w-3.5 h-3.5" /> Agregar otra parte
                        </button>
                      </div>
                    ) : (
                      <div>
                        <label className="block text-slate-400 mb-1">
                          Monto total pagado ({walletSel?.moneda || "VES"}) *
                        </label>
                        <input
                          type="number"
                          step="0.01"
                          min="0.01"
                          inputMode="decimal"
                          required
                          placeholder="Ej: 1500.00"
                          value={formReponer.monto_pagado_nativo}
                          onChange={(e) =>
                            setFormReponer({ ...formReponer, monto_pagado_nativo: e.target.value })
                          }
                          className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-white font-mono min-h-[44px]"
                        />
                      </div>
                    )}

                    {montoTotalNativo > 0 && (
                      <div className="bg-slate-950/90 border border-slate-800 rounded-xl px-3 py-2 text-[11px] text-slate-300 flex flex-wrap justify-between gap-1">
                        <span className="break-words">
                          Total a descontar:{" "}
                          <strong className="font-mono text-white">
                            {montoTotalNativo.toFixed(2)} {walletSel?.moneda || ""}
                          </strong>
                          {reponerEnPartes && partesValidas.length > 1 && (
                            <span className="text-slate-400">
                              {" "}
                              ({partesValidas.map((n) => n.toFixed(2)).join(" + ")})
                            </span>
                          )}
                        </span>
                        {walletSel?.moneda === "VES" && (
                          <span className="font-mono text-emerald-300">≈ {formatUsd(totalUsdEq)}</span>
                        )}
                      </div>
                    )}

                    <div className="grid grid-cols-2 gap-2">
                      <button
                        type="button"
                        onClick={() => setFormReponer({ ...formReponer, afecta_a: "capital" })}
                        className={`py-2 px-2 rounded-xl border font-semibold min-h-[46px] text-left ${
                          formReponer.afecta_a === "capital"
                            ? "bg-blue-600/25 border-blue-500 text-blue-200"
                            : "bg-slate-800 border-slate-700 text-slate-400"
                        }`}
                      >
                        <span className="block">Sale de Capital</span>
                        <span className="block text-[10px] font-mono opacity-80">
                          Disp: {formatUsd(capitalDisponibleUsd)}
                        </span>
                      </button>
                      <button
                        type="button"
                        onClick={() => setFormReponer({ ...formReponer, afecta_a: "ganancia" })}
                        className={`py-2 px-2 rounded-xl border font-semibold min-h-[46px] text-left ${
                          formReponer.afecta_a === "ganancia"
                            ? "bg-emerald-600/25 border-emerald-500 text-emerald-200"
                            : "bg-slate-800 border-slate-700 text-slate-400"
                        }`}
                      >
                        <span className="block">Sale de Ganancia</span>
                        <span className="block text-[10px] font-mono opacity-80">
                          Disp: {formatUsd(gananciaDisponibleUsd)}
                        </span>
                      </button>
                    </div>

                    {totalUsdEq > 0 &&
                      ((formReponer.afecta_a === "capital" && totalUsdEq > Number(capitalDisponibleUsd || 0) + 0.005) ||
                        (formReponer.afecta_a === "ganancia" && totalUsdEq > Number(gananciaDisponibleUsd || 0) + 0.005)) && (
                        <div className="bg-amber-950/35 border border-amber-500/40 rounded-xl px-3 py-2 text-[11px] text-amber-200">
                          <strong>Desborde automático:</strong> excede el saldo en{" "}
                          {formReponer.afecta_a === "capital" ? "Capital" : "Ganancia"}; el faltante saldrá automáticamente de{" "}
                          <strong>{formReponer.afecta_a === "capital" ? "Ganancia" : "Capital"}</strong>.
                        </div>
                      )}
                    <input
                      type="text"
                      placeholder="Referencia bancaria (opcional)"
                      value={formReponer.referencia_pago}
                      onChange={(e) => setFormReponer({ ...formReponer, referencia_pago: e.target.value })}
                      className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-white min-h-[44px]"
                    />
                  </>
                )}

                <button
                  type="submit"
                  disabled={loading || totalUnidades <= 0}
                  className="w-full bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-white font-bold py-3 rounded-xl min-h-[44px]"
                >
                  Confirmar Surtido ({totalUnidades} uds)
                </button>
              </form>
            </div>
          </div>
        );
      })()}

      {/* MODAL NUEVO PRODUCTO */}
      {nuevoProdOpen && (
        <div className="fixed inset-0 bg-black/80 backdrop-blur-sm z-50 flex items-center justify-center p-4">
          <div className="bg-slate-900 border border-slate-800 rounded-2xl max-w-md w-full max-h-[85vh] overflow-y-auto p-5 space-y-4">
            <div className="flex justify-between items-center border-b border-slate-800 pb-3">
              <h3 className="font-bold text-white text-sm">Nuevo Producto / Presentación</h3>
              <button
                type="button"
                onClick={() => setNuevoProdOpen(false)}
                className="text-slate-400 hover:text-white p-1.5 min-w-[40px] min-h-[40px] flex items-center justify-center rounded-lg"
              >
                <X className="w-5 h-5" />
              </button>
            </div>
            <form onSubmit={handleSubmitProd} className="space-y-3 text-xs">
              <select
                value={formProd.categoria}
                onChange={(e) => setFormProd({ ...formProd, categoria: e.target.value })}
                className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-white min-h-[44px]"
              >
                <option value="helados">🍦 Helados</option>
                <option value="jugos">🧃 Jugos</option>
                <option value="refrescos">🥤 Refrescos</option>
                <option value="hielo">🧊 Hielo</option>
              </select>
              <div className="flex gap-2">
                <input
                  type="text"
                  value={formProd.emoji}
                  onChange={(e) => setFormProd({ ...formProd, emoji: e.target.value })}
                  className="w-16 text-center bg-slate-800 border border-slate-700 rounded-xl px-2 py-2 text-lg min-h-[44px]"
                />
                <input
                  type="text"
                  required
                  placeholder="Ej: Tinitas artesanales / Refresco 2L"
                  value={formProd.nombre}
                  onChange={(e) => setFormProd({ ...formProd, nombre: e.target.value })}
                  className="flex-1 bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-white min-h-[44px]"
                />
              </div>
              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label className="block text-slate-400 mb-1">Costo Unit. ($)</label>
                  <input
                    type="number"
                    step="0.01"
                    min="0"
                    inputMode="decimal"
                    required
                    value={formProd.costo_unitario_usd}
                    onChange={(e) => setFormProd({ ...formProd, costo_unitario_usd: e.target.value })}
                    className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-white font-mono min-h-[44px]"
                  />
                </div>
                <div>
                  <label className="block text-slate-400 mb-1">Precio Venta ($)</label>
                  <input
                    type="number"
                    step="0.01"
                    min="0.01"
                    inputMode="decimal"
                    required
                    value={formProd.precio_venta_usd}
                    onChange={(e) => setFormProd({ ...formProd, precio_venta_usd: e.target.value })}
                    className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-white font-mono min-h-[44px]"
                  />
                </div>
              </div>
              <label className="flex items-center gap-2 bg-slate-950 border border-slate-800 rounded-xl p-2.5 cursor-pointer">
                <input
                  type="checkbox"
                  checked={formProd.incluir_en_publicidad_ws}
                  onChange={(e) => setFormProd({ ...formProd, incluir_en_publicidad_ws: e.target.checked })}
                  className="w-4 h-4 accent-emerald-500"
                />
                <span className="text-slate-200">Incluir en publicidad de WhatsApp</span>
              </label>
              <label className="flex items-center gap-2 bg-slate-950 border border-slate-800 rounded-xl p-2.5 cursor-pointer">
                <input
                  type="checkbox"
                  checked={formProd.formato_linea_unica}
                  onChange={(e) => setFormProd({ ...formProd, formato_linea_unica: e.target.checked })}
                  className="w-4 h-4 accent-indigo-500"
                />
                <span className="text-slate-200">Formato de línea única en anuncio WS</span>
              </label>
              <input
                type="text"
                placeholder="Primer sabor / variante (opcional)"
                value={formProd.sabor_inicial_nombre}
                onChange={(e) => setFormProd({ ...formProd, sabor_inicial_nombre: e.target.value })}
                className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-white min-h-[44px]"
              />
              <button
                type="submit"
                disabled={loading}
                className="w-full bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-white font-bold py-3 rounded-xl min-h-[44px]"
              >
                Crear Producto
              </button>
            </form>
          </div>
        </div>
      )}

      {/* MODAL EDITAR PRODUCTO */}
      {editProdTarget && (
        <div className="fixed inset-0 bg-black/80 backdrop-blur-sm z-50 flex items-center justify-center p-4">
          <div className="bg-slate-900 border border-slate-800 rounded-2xl max-w-md w-full max-h-[85vh] overflow-y-auto p-5 space-y-4">
            <div className="flex justify-between items-center border-b border-slate-800 pb-3">
              <h3 className="font-bold text-white text-sm">Editar Producto</h3>
              <button
                type="button"
                onClick={() => setEditProdTarget(null)}
                className="text-slate-400 hover:text-white p-1.5 min-w-[40px] min-h-[40px] flex items-center justify-center rounded-lg"
              >
                <X className="w-5 h-5" />
              </button>
            </div>
            <form onSubmit={handleSubmitEditProd} className="space-y-3 text-xs">
              <div>
                <label className="block text-slate-400 mb-1">Categoría</label>
                <select
                  value={formEditProd.categoria}
                  onChange={(e) => setFormEditProd({ ...formEditProd, categoria: e.target.value })}
                  className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-white min-h-[44px]"
                >
                  <option value="helados">🍦 Helados</option>
                  <option value="jugos">🧃 Jugos</option>
                  <option value="refrescos">🥤 Refrescos</option>
                  <option value="hielo">🧊 Hielo</option>
                </select>
              </div>
              <div className="flex gap-2">
                <input
                  type="text"
                  value={formEditProd.emoji}
                  onChange={(e) => setFormEditProd({ ...formEditProd, emoji: e.target.value })}
                  className="w-16 text-center bg-slate-800 border border-slate-700 rounded-xl px-2 py-2 text-lg min-h-[44px]"
                />
                <input
                  type="text"
                  required
                  placeholder="Nombre del producto"
                  value={formEditProd.nombre}
                  onChange={(e) => setFormEditProd({ ...formEditProd, nombre: e.target.value })}
                  className="flex-1 bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-white min-h-[44px]"
                />
              </div>
              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label className="block text-slate-400 mb-1">Costo Unit. ($)</label>
                  <input
                    type="number"
                    step="0.01"
                    min="0"
                    inputMode="decimal"
                    required
                    value={formEditProd.costo_unitario_usd}
                    onChange={(e) => setFormEditProd({ ...formEditProd, costo_unitario_usd: e.target.value })}
                    className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-white font-mono min-h-[44px]"
                  />
                </div>
                <div>
                  <label className="block text-slate-400 mb-1">Precio Venta ($)</label>
                  <input
                    type="number"
                    step="0.01"
                    min="0.01"
                    inputMode="decimal"
                    required
                    value={formEditProd.precio_venta_usd}
                    onChange={(e) => setFormEditProd({ ...formEditProd, precio_venta_usd: e.target.value })}
                    className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-white font-mono min-h-[44px]"
                  />
                </div>
              </div>
              <label className="flex items-center gap-2 bg-slate-950 border border-slate-800 rounded-xl p-2.5 cursor-pointer">
                <input
                  type="checkbox"
                  checked={formEditProd.incluir_en_publicidad_ws}
                  onChange={(e) => setFormEditProd({ ...formEditProd, incluir_en_publicidad_ws: e.target.checked })}
                  className="w-4 h-4 accent-emerald-500"
                />
                <span className="text-slate-200">Incluir en publicidad de WhatsApp</span>
              </label>
              <label className="flex items-center gap-2 bg-slate-950 border border-slate-800 rounded-xl p-2.5 cursor-pointer">
                <input
                  type="checkbox"
                  checked={formEditProd.formato_linea_unica}
                  onChange={(e) => setFormEditProd({ ...formEditProd, formato_linea_unica: e.target.checked })}
                  className="w-4 h-4 accent-indigo-500"
                />
                <span className="text-slate-200">Formato de línea única en anuncio WS</span>
              </label>
              <button
                type="submit"
                disabled={loading}
                className="w-full bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 text-white font-bold py-3 rounded-xl min-h-[44px]"
              >
                Guardar Cambios
              </button>
            </form>
          </div>
        </div>
      )}

      {/* MODAL NUEVO SABOR CON EMOJIS */}
      {nuevoSaborProd && (
        <div className="fixed inset-0 bg-black/80 backdrop-blur-sm z-50 flex items-center justify-center p-4">
          <div className="bg-slate-900 border border-slate-800 rounded-2xl max-w-md w-full max-h-[85vh] overflow-y-auto p-5 space-y-4">
            <div className="flex justify-between items-center border-b border-slate-800 pb-3">
              <h3 className="font-bold text-white text-sm">Agregar Sabor a {nuevoSaborProd.nombre}</h3>
              <button
                type="button"
                onClick={() => setNuevoSaborProd(null)}
                className="text-slate-400 hover:text-white p-1.5 min-w-[40px] min-h-[40px] flex items-center justify-center rounded-lg"
              >
                <X className="w-5 h-5" />
              </button>
            </div>
            <form onSubmit={handleSubmitSabor} className="space-y-3 text-xs">
              <div>
                <label className="block text-slate-400 mb-1">Elige un emoji rápido</label>
                <div className="flex flex-wrap gap-1.5">
                  {EMOJIS_SUGERIDOS.map((em) => (
                    <button
                      key={em}
                      type="button"
                      onClick={() => setFormSabor({ ...formSabor, emoji: em })}
                      className={`w-9 h-9 rounded-lg border text-base flex items-center justify-center ${
                        formSabor.emoji === em
                          ? "bg-indigo-600/30 border-indigo-500"
                          : "bg-slate-800 border-slate-700"
                      }`}
                    >
                      {em}
                    </button>
                  ))}
                </div>
              </div>
              <div className="flex gap-2">
                <input
                  type="text"
                  value={formSabor.emoji}
                  onChange={(e) => setFormSabor({ ...formSabor, emoji: e.target.value })}
                  className="w-16 text-center bg-slate-800 border border-slate-700 rounded-xl px-2 py-2 text-lg min-h-[44px]"
                />
                <input
                  type="text"
                  required
                  placeholder="Nombre del sabor (Ej: Oreo con arequipe)"
                  value={formSabor.nombre_sabor}
                  onChange={(e) => setFormSabor({ ...formSabor, nombre_sabor: e.target.value })}
                  className="flex-1 bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-white min-h-[44px]"
                />
              </div>
              <input
                type="number"
                min="0"
                inputMode="numeric"
                placeholder="Stock inicial"
                value={formSabor.stock_actual}
                onChange={(e) => setFormSabor({ ...formSabor, stock_actual: e.target.value })}
                className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-white font-mono min-h-[44px]"
              />
              <button
                type="submit"
                disabled={loading}
                className="w-full bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-white font-bold py-3 rounded-xl min-h-[44px]"
              >
                Agregar Sabor
              </button>
            </form>
          </div>
        </div>
      )}

      {/* MODAL EDITAR SABOR */}
      {editSaborTarget && (
        <div className="fixed inset-0 bg-black/80 backdrop-blur-sm z-50 flex items-center justify-center p-4">
          <div className="bg-slate-900 border border-slate-800 rounded-2xl max-w-md w-full max-h-[85vh] overflow-y-auto p-5 space-y-4">
            <div className="flex justify-between items-center border-b border-slate-800 pb-3">
              <h3 className="font-bold text-white text-sm">
                Editar Sabor — {editSaborTarget.prod.nombre}
              </h3>
              <button
                type="button"
                onClick={() => setEditSaborTarget(null)}
                className="text-slate-400 hover:text-white p-1.5 min-w-[40px] min-h-[40px] flex items-center justify-center rounded-lg"
              >
                <X className="w-5 h-5" />
              </button>
            </div>
            <form onSubmit={handleSubmitEditSabor} className="space-y-3 text-xs">
              <div>
                <label className="block text-slate-400 mb-1">Emoji del sabor</label>
                <div className="flex flex-wrap gap-1.5">
                  {EMOJIS_SUGERIDOS.map((em) => (
                    <button
                      key={em}
                      type="button"
                      onClick={() => setFormEditSabor({ ...formEditSabor, emoji: em })}
                      className={`w-9 h-9 rounded-lg border text-base flex items-center justify-center ${
                        formEditSabor.emoji === em
                          ? "bg-indigo-600/30 border-indigo-500"
                          : "bg-slate-800 border-slate-700"
                      }`}
                    >
                      {em}
                    </button>
                  ))}
                </div>
              </div>
              <div className="flex gap-2">
                <input
                  type="text"
                  value={formEditSabor.emoji}
                  onChange={(e) => setFormEditSabor({ ...formEditSabor, emoji: e.target.value })}
                  className="w-16 text-center bg-slate-800 border border-slate-700 rounded-xl px-2 py-2 text-lg min-h-[44px]"
                />
                <input
                  type="text"
                  required
                  placeholder="Nombre del sabor"
                  value={formEditSabor.nombre_sabor}
                  onChange={(e) => setFormEditSabor({ ...formEditSabor, nombre_sabor: e.target.value })}
                  className="flex-1 bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-white min-h-[44px]"
                />
              </div>
              <div>
                <label className="block text-slate-400 mb-1">Stock físico actual (unidades)</label>
                <input
                  type="number"
                  min="0"
                  inputMode="numeric"
                  required
                  value={formEditSabor.stock_actual}
                  onChange={(e) => setFormEditSabor({ ...formEditSabor, stock_actual: e.target.value })}
                  className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-white font-mono min-h-[44px]"
                />
              </div>
              <button
                type="submit"
                disabled={loading}
                className="w-full bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 text-white font-bold py-3 rounded-xl min-h-[44px]"
              >
                Guardar Sabor
              </button>
            </form>
          </div>
        </div>
      )}

      {/* MODAL CONFIRMAR ELIMINACION (BORRADO LOGICO) */}
      {deleteConfirm && (
        <div className="fixed inset-0 bg-black/80 backdrop-blur-sm z-50 flex items-center justify-center p-4">
          <div className="bg-slate-900 border border-rose-500/40 rounded-2xl max-w-sm w-full p-5 space-y-4">
            <div className="flex items-start gap-3">
              <div className="w-10 h-10 rounded-xl bg-rose-500/15 border border-rose-500/30 text-rose-400 flex items-center justify-center shrink-0">
                <AlertTriangle className="w-5 h-5" />
              </div>
              <div className="space-y-1">
                <h3 className="font-bold text-white text-sm">
                  ¿Eliminar {deleteConfirm.type === "producto" ? "producto" : "sabor"}?
                </h3>
                <p className="text-xs text-slate-300 font-semibold">{deleteConfirm.label}</p>
                <p className="text-[11px] text-slate-400 leading-relaxed">
                  Se ocultará del inventario, facturero y publicidad WhatsApp sin borrar el historial de ventas ni fiados pasados.
                </p>
              </div>
            </div>
            <div className="grid grid-cols-2 gap-2.5">
              <button
                type="button"
                onClick={() => setDeleteConfirm(null)}
                className="bg-slate-800 hover:bg-slate-700 border border-slate-700 text-slate-200 font-bold py-2.5 rounded-xl text-xs min-h-[44px]"
              >
                Cancelar
              </button>
              <button
                type="button"
                disabled={loading}
                onClick={handleConfirmDelete}
                className="bg-rose-600 hover:bg-rose-500 disabled:opacity-50 text-white font-bold py-2.5 rounded-xl text-xs min-h-[44px]"
              >
                Sí, eliminar
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
