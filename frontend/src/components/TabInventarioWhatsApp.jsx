import React, { useEffect, useState } from "react";
import { Check, Copy, CreditCard, Megaphone, Minus, PackagePlus, Plus, Send, Star, Trash2, X } from "lucide-react";
import { copyToClipboard, formatUsd, shareViaWhatsApp } from "../api";

const EMOJIS_SUGERIDOS = ["🍦", "🍓", "🍫", "💛", "🥥", "🫐", "🍰", "🧁", "🧊", "🥤", "🧃", "🍊", "🍑", "🍋", "🍍"];

export default function TabInventarioWhatsApp({
  productos,
  cuentas,
  publicidad,
  configWs,
  pagosMoviles,
  onAjustarStock,
  onReponerStock,
  onCrearProducto,
  onCrearSabor,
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

  // Modales
  const [reponerTarget, setReponerTarget] = useState(null);
  const [formReponer, setFormReponer] = useState({
    cantidad: "6",
    origen: "carga_directa",
    id_cuenta_origen: "",
    monto_pagado_nativo: "",
    afecta_a: "capital"
  });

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

  const [nuevoSaborProd, setNuevoSaborProd] = useState(null);
  const [formSabor, setFormSabor] = useState({
    nombre_sabor: "",
    emoji: "🍓",
    stock_actual: "6",
    incluir_en_publicidad_ws: true
  });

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

  const handleSubmitReponer = async (e) => {
    e.preventDefault();
    const ok = await onReponerStock({
      id_sabor_variante: reponerTarget.sabor.id,
      cantidad: Number(formReponer.cantidad),
      origen: formReponer.origen,
      id_cuenta_origen:
        formReponer.origen === "compra_tesoreria" && formReponer.id_cuenta_origen
          ? Number(formReponer.id_cuenta_origen)
          : null,
      monto_pagado_nativo:
        formReponer.origen === "compra_tesoreria" && formReponer.monto_pagado_nativo
          ? parseFloat(formReponer.monto_pagado_nativo)
          : null,
      afecta_a: formReponer.afecta_a
    });
    if (ok) setReponerTarget(null);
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
      setFormProd({ ...formProd, nombre: "", sabor_inicial_nombre: "" });
    }
  };

  const handleSubmitSabor = async (e) => {
    e.preventDefault();
    const ok = await onCrearSabor({
      id_producto: nuevoSaborProd.id,
      nombre_sabor: formSabor.nombre_sabor,
      emoji: formSabor.emoji,
      stock_actual: Number(formSabor.stock_actual || 0),
      incluir_en_publicidad_ws: formSabor.incluir_en_publicidad_ws
    });
    if (ok) {
      setNuevoSaborProd(null);
      setFormSabor({ ...formSabor, nombre_sabor: "" });
    }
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
          <div className="flex justify-between items-center">
            <h3 className="font-bold text-sm text-white">Productos, Presentaciones y Sabores</h3>
            <button
              type="button"
              onClick={() => setNuevoProdOpen(true)}
              className="bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-bold px-3 py-2 rounded-xl flex items-center gap-1.5 min-h-[40px]"
            >
              <Plus className="w-4 h-4" /> Nuevo Producto
            </button>
          </div>

          {productos.map((prod) => (
            <div key={prod.id} className="bg-slate-900 border border-slate-800 rounded-2xl p-4 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-2.5">
                <div>
                  <h4 className="font-bold text-sm text-white">
                    {prod.emoji} {prod.nombre}
                  </h4>
                  <p className="text-[11px] text-slate-400">
                    Venta: <strong className="text-emerald-400">{formatUsd(prod.precio_venta_usd)}</strong> • Costo:{" "}
                    {formatUsd(prod.costo_unitario_usd)}
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => setNuevoSaborProd(prod)}
                  className="bg-slate-800 hover:bg-slate-700 border border-slate-700 text-indigo-300 text-xs font-semibold px-2.5 py-1.5 rounded-xl flex items-center gap-1 min-h-[38px]"
                >
                  <Plus className="w-3.5 h-3.5" /> Sabor
                </button>
              </div>

              <div className="space-y-2">
                {prod.sabores.map((sab) => (
                  <div
                    key={sab.id}
                    className="bg-slate-950/70 border border-slate-800 rounded-xl p-2.5 flex flex-wrap items-center justify-between gap-2 text-xs"
                  >
                    <div className="flex items-center gap-2 min-w-0">
                      <span className="text-base">{sab.emoji}</span>
                      <span className="font-medium text-slate-100 truncate">{sab.nombre_sabor}</span>
                    </div>

                    <div className="flex items-center gap-1.5 shrink-0">
                      <button
                        type="button"
                        onClick={() => onToggleSaborWs(sab)}
                        className={`px-2 py-1 rounded-lg text-[10px] font-bold border min-h-[34px] ${
                          sab.incluir_en_publicidad_ws
                            ? "bg-emerald-500/15 border-emerald-500/30 text-emerald-300"
                            : "bg-slate-800 border-slate-700 text-slate-500"
                        }`}
                        title="Incluir o excluir del anuncio de WhatsApp"
                      >
                        WS
                      </button>
                      <button
                        type="button"
                        disabled={sab.stock_actual <= 0}
                        onClick={() => onAjustarStock(sab.id, -1)}
                        className="w-9 h-9 rounded-lg bg-slate-800 hover:bg-slate-700 disabled:opacity-40 flex items-center justify-center text-white"
                      >
                        <Minus className="w-3.5 h-3.5" />
                      </button>
                      <span
                        className={`w-8 text-center font-mono font-bold ${
                          sab.stock_actual > 0 ? "text-white" : "text-rose-400"
                        }`}
                      >
                        {sab.stock_actual}
                      </span>
                      <button
                        type="button"
                        onClick={() => onAjustarStock(sab.id, 1)}
                        className="w-9 h-9 rounded-lg bg-slate-800 hover:bg-slate-700 flex items-center justify-center text-white"
                      >
                        <Plus className="w-3.5 h-3.5" />
                      </button>
                      <button
                        type="button"
                        onClick={() => {
                          const defaultW = cuentas.find((c) => c.tipo === "banco_ves") || cuentas[0];
                          setReponerTarget({ prod, sabor: sab });
                          setFormReponer({
                            cantidad: "6",
                            origen: "carga_directa",
                            id_cuenta_origen: defaultW ? String(defaultW.id) : "",
                            monto_pagado_nativo: "",
                            afecta_a: "capital"
                          });
                        }}
                        className="bg-indigo-600/20 hover:bg-indigo-600/30 border border-indigo-500/40 text-indigo-300 px-2.5 py-1.5 rounded-lg font-semibold flex items-center gap-1 min-h-[36px]"
                      >
                        <PackagePlus className="w-3.5 h-3.5" /> Reponer
                      </button>
                    </div>
                  </div>
                ))}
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

      {/* MODAL REPONER LOTE */}
      {reponerTarget && (
        <div className="fixed inset-0 bg-black/80 backdrop-blur-sm z-50 flex items-center justify-center p-4">
          <div className="bg-slate-900 border border-slate-800 rounded-2xl max-w-md w-full max-h-[85vh] overflow-y-auto p-5 space-y-4">
            <div className="flex justify-between items-center border-b border-slate-800 pb-3">
              <h3 className="font-bold text-white text-sm">
                Reponer: {reponerTarget.prod.nombre} ({reponerTarget.sabor.nombre_sabor})
              </h3>
              <button type="button" onClick={() => setReponerTarget(null)} className="text-slate-400 p-1.5">
                <X className="w-5 h-5" />
              </button>
            </div>
            <form onSubmit={handleSubmitReponer} className="space-y-3 text-xs">
              <div>
                <label className="block text-slate-400 mb-1">Unidades a sumar *</label>
                <input
                  type="number"
                  min="1"
                  required
                  value={formReponer.cantidad}
                  onChange={(e) => setFormReponer({ ...formReponer, cantidad: e.target.value })}
                  className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-white font-mono min-h-[44px]"
                />
              </div>
              <div className="grid grid-cols-2 gap-2">
                <button
                  type="button"
                  onClick={() => setFormReponer({ ...formReponer, origen: "carga_directa" })}
                  className={`py-2.5 rounded-xl border font-semibold min-h-[44px] ${
                    formReponer.origen === "carga_directa"
                      ? "bg-indigo-600/25 border-indigo-500 text-indigo-200"
                      : "bg-slate-800 border-slate-700 text-slate-400"
                  }`}
                >
                  Carga Directa
                </button>
                <button
                  type="button"
                  onClick={() => setFormReponer({ ...formReponer, origen: "compra_tesoreria" })}
                  className={`py-2.5 rounded-xl border font-semibold min-h-[44px] ${
                    formReponer.origen === "compra_tesoreria"
                      ? "bg-emerald-600/25 border-emerald-500 text-emerald-200"
                      : "bg-slate-800 border-slate-700 text-slate-400"
                  }`}
                >
                  Compra en Tesorería
                </button>
              </div>
              {formReponer.origen === "compra_tesoreria" && (
                <>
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
                  <input
                    type="number"
                    step="0.01"
                    min="0.01"
                    required
                    placeholder="Monto pagado en la moneda de la billetera"
                    value={formReponer.monto_pagado_nativo}
                    onChange={(e) => setFormReponer({ ...formReponer, monto_pagado_nativo: e.target.value })}
                    className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-white font-mono min-h-[44px]"
                  />
                </>
              )}
              <button
                type="submit"
                className="w-full bg-indigo-600 hover:bg-indigo-500 text-white font-bold py-3 rounded-xl min-h-[44px]"
              >
                Confirmar Reposición
              </button>
            </form>
          </div>
        </div>
      )}

      {/* MODAL NUEVO PRODUCTO */}
      {nuevoProdOpen && (
        <div className="fixed inset-0 bg-black/80 backdrop-blur-sm z-50 flex items-center justify-center p-4">
          <div className="bg-slate-900 border border-slate-800 rounded-2xl max-w-md w-full max-h-[85vh] overflow-y-auto p-5 space-y-4">
            <div className="flex justify-between items-center border-b border-slate-800 pb-3">
              <h3 className="font-bold text-white text-sm">Nuevo Producto / Presentación</h3>
              <button type="button" onClick={() => setNuevoProdOpen(false)} className="text-slate-400 p-1.5">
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
                    required
                    value={formProd.precio_venta_usd}
                    onChange={(e) => setFormProd({ ...formProd, precio_venta_usd: e.target.value })}
                    className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-white font-mono min-h-[44px]"
                  />
                </div>
              </div>
              <input
                type="text"
                placeholder="Primer sabor / variante (opcional)"
                value={formProd.sabor_inicial_nombre}
                onChange={(e) => setFormProd({ ...formProd, sabor_inicial_nombre: e.target.value })}
                className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-white min-h-[44px]"
              />
              <button
                type="submit"
                className="w-full bg-indigo-600 hover:bg-indigo-500 text-white font-bold py-3 rounded-xl min-h-[44px]"
              >
                Crear Producto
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
              <button type="button" onClick={() => setNuevoSaborProd(null)} className="text-slate-400 p-1.5">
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
              <input
                type="text"
                required
                placeholder="Nombre del sabor (Ej: Oreo con arequipe)"
                value={formSabor.nombre_sabor}
                onChange={(e) => setFormSabor({ ...formSabor, nombre_sabor: e.target.value })}
                className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-white min-h-[44px]"
              />
              <input
                type="number"
                min="0"
                placeholder="Stock inicial"
                value={formSabor.stock_actual}
                onChange={(e) => setFormSabor({ ...formSabor, stock_actual: e.target.value })}
                className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-white font-mono min-h-[44px]"
              />
              <button
                type="submit"
                className="w-full bg-indigo-600 hover:bg-indigo-500 text-white font-bold py-3 rounded-xl min-h-[44px]"
              >
                Agregar Sabor
              </button>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
