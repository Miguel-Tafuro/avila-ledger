import React, { useState } from "react";
import { RefreshCw, Edit3, X } from "lucide-react";

export default function RatesHeader({ tasa, onSync, onSaveManual, syncing }) {
  const [modalOpen, setModalOpen] = useState(false);
  const [form, setForm] = useState({
    tasa_usd_bcv: "",
    tasa_eur_bcv: "",
    tasa_usdt: "",
    fecha_valor_bcv: ""
  });

  const openEdit = () => {
    setForm({
      tasa_usd_bcv: tasa?.tasa_usd_bcv ?? "",
      tasa_eur_bcv: tasa?.tasa_eur_bcv ?? "",
      tasa_usdt: tasa?.tasa_usdt ?? "",
      fecha_valor_bcv: tasa?.fecha_valor_bcv ?? ""
    });
    setModalOpen(true);
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    const ok = await onSaveManual({
      tasa_usd_bcv: parseFloat(form.tasa_usd_bcv),
      tasa_eur_bcv: parseFloat(form.tasa_eur_bcv),
      tasa_usdt: form.tasa_usdt ? parseFloat(form.tasa_usdt) : null,
      fecha_valor_bcv: form.fecha_valor_bcv || null
    });
    if (ok) setModalOpen(false);
  };

  return (
    <>
      <div className="bg-slate-900/95 border border-slate-800 rounded-2xl px-3 py-2.5 flex flex-wrap items-center justify-between gap-2 min-w-0">
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs min-w-0">
          <div className="flex items-center gap-1.5">
            <span className="text-slate-400 font-medium">BCV $:</span>
            <span className="font-mono font-bold text-emerald-400">
              {Number(tasa?.tasa_usd_bcv || 0).toFixed(2)} Bs
            </span>
          </div>
          <div className="flex items-center gap-1.5">
            <span className="text-slate-400 font-medium">BCV €:</span>
            <span className="font-mono font-bold text-sky-400">
              {Number(tasa?.tasa_eur_bcv || 0).toFixed(2)} Bs
            </span>
          </div>
          {tasa?.tasa_usdt && (
            <div className="flex items-center gap-1.5">
              <span className="text-slate-400 font-medium">USDT:</span>
              <span className="font-mono font-bold text-amber-300">
                {Number(tasa.tasa_usdt).toFixed(2)} Bs
              </span>
            </div>
          )}
          <span className="text-[11px] bg-slate-800 text-slate-300 px-2 py-0.5 rounded-lg border border-slate-700">
            Valor: {tasa?.fecha_valor_bcv || "-"}
            {tasa?.es_manual ? " (Manual)" : ""}
          </span>
        </div>

        <div className="flex items-center gap-1.5 shrink-0">
          <button
            type="button"
            onClick={onSync}
            disabled={syncing}
            className="bg-slate-800 hover:bg-slate-700 border border-slate-700 text-slate-200 px-2.5 py-1.5 rounded-xl text-xs font-semibold flex items-center gap-1.5 min-h-[38px]"
            title="Actualizar tasas BCV y USDT"
          >
            <RefreshCw className={`w-3.5 h-3.5 text-emerald-400 ${syncing ? "animate-spin" : ""}`} />
            <span className="hidden sm:inline">Sincronizar</span>
          </button>
          <button
            type="button"
            onClick={openEdit}
            className="bg-slate-800 hover:bg-slate-700 border border-slate-700 text-slate-200 px-2.5 py-1.5 rounded-xl text-xs font-semibold flex items-center gap-1.5 min-h-[38px]"
            title="Editar tasa manualmente"
          >
            <Edit3 className="w-3.5 h-3.5 text-indigo-400" />
            <span>Editar</span>
          </button>
        </div>
      </div>

      {modalOpen && (
        <div className="fixed inset-0 bg-black/80 backdrop-blur-sm z-50 flex items-center justify-center p-4">
          <div className="bg-slate-900 border border-slate-800 rounded-2xl max-w-sm w-full max-h-[85vh] overflow-y-auto p-5 space-y-4">
            <div className="flex items-center justify-between border-b border-slate-800 pb-3">
              <h3 className="font-bold text-white text-sm">Editar Tasas Manualmente</h3>
              <button
                type="button"
                onClick={() => setModalOpen(false)}
                className="text-slate-400 hover:text-white p-1.5 min-w-[40px] min-h-[40px] flex items-center justify-center rounded-lg"
              >
                <X className="w-5 h-5" />
              </button>
            </div>
            <form onSubmit={handleSubmit} className="space-y-3 text-xs">
              <div>
                <label className="block text-slate-400 mb-1">Dólar BCV (Bs) *</label>
                <input
                  type="number"
                  step="0.0001"
                  min="0.01"
                  inputMode="decimal"
                  required
                  value={form.tasa_usd_bcv}
                  onChange={(e) => setForm({ ...form, tasa_usd_bcv: e.target.value })}
                  className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2.5 text-white font-mono text-sm min-h-[44px]"
                />
              </div>
              <div>
                <label className="block text-slate-400 mb-1">Euro BCV (Bs) *</label>
                <input
                  type="number"
                  step="0.0001"
                  min="0.01"
                  inputMode="decimal"
                  required
                  value={form.tasa_eur_bcv}
                  onChange={(e) => setForm({ ...form, tasa_eur_bcv: e.target.value })}
                  className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2.5 text-white font-mono text-sm min-h-[44px]"
                />
              </div>
              <div>
                <label className="block text-slate-400 mb-1">USDT Referencia (Bs, opcional)</label>
                <input
                  type="number"
                  step="0.0001"
                  min="0.01"
                  inputMode="decimal"
                  value={form.tasa_usdt}
                  onChange={(e) => setForm({ ...form, tasa_usdt: e.target.value })}
                  className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2.5 text-white font-mono text-sm min-h-[44px]"
                />
              </div>
              <div>
                <label className="block text-slate-400 mb-1">Fecha Valor BCV</label>
                <input
                  type="date"
                  value={form.fecha_valor_bcv}
                  onChange={(e) => setForm({ ...form, fecha_valor_bcv: e.target.value })}
                  className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2.5 text-white text-sm min-h-[44px]"
                />
              </div>
              <button
                type="submit"
                className="w-full bg-indigo-600 hover:bg-indigo-500 text-white font-bold py-3 rounded-xl min-h-[44px]"
              >
                Guardar Tasas
              </button>
            </form>
          </div>
        </div>
      )}
    </>
  );
}
