import React, { useEffect, useState } from "react";
import { X, ArrowRightLeft } from "lucide-react";

const TITULOS_MOVIMIENTO = {
  reinversion_ganancia: "Reinversión (Ganancia → Capital)",
  retiro_ganancia: "Retiro de Ganancias",
  retiro_capital: "Retiro de Capital de Trabajo",
  inyeccion_capital: "Inyección / Aporte de Capital",
  gasto_operativo: "Gasto Operativo (Bolsas, Hielo, etc.)",
  transferencia_cuentas: "Transferencia entre Billeteras"
};

export default function ModalMovimientoTesoreria({
  isOpen,
  onClose,
  tipoMovimiento,
  cuentas,
  tasaUsdBcv,
  onConfirm,
  loading
}) {
  const [form, setForm] = useState({
    monto: "",
    monto_destino: "",
    id_cuenta_origen: "",
    id_cuenta_destino: "",
    afecta_a: "capital",
    concepto: "",
    referencia_pago: ""
  });

  useEffect(() => {
    if (isOpen) {
      setForm({
        monto: "",
        monto_destino: "",
        id_cuenta_origen: "",
        id_cuenta_destino: "",
        afecta_a: "capital",
        concepto: "",
        referencia_pago: ""
      });
    }
  }, [isOpen, tipoMovimiento]);

  if (!isOpen) return null;

  const requiereOrigen = [
    "retiro_ganancia",
    "retiro_capital",
    "gasto_operativo",
    "transferencia_cuentas"
  ].includes(tipoMovimiento);

  const requiereDestino = ["transferencia_cuentas", "inyeccion_capital"].includes(tipoMovimiento);

  const cuentaOrigenObj = cuentas.find((c) => String(c.id) === String(form.id_cuenta_origen));
  const cuentaDestinoObj = cuentas.find((c) => String(c.id) === String(form.id_cuenta_destino));

  const etiquetaMoneda =
    tipoMovimiento === "reinversion_ganancia"
      ? "USD ($)"
      : cuentaOrigenObj
      ? cuentaOrigenObj.moneda
      : cuentaDestinoObj
      ? cuentaDestinoObj.moneda
      : "Moneda de la billetera";

  const handleSubmit = (e) => {
    e.preventDefault();
    onConfirm({
      tipo_movimiento: tipoMovimiento,
      id_cuenta_origen: form.id_cuenta_origen ? Number(form.id_cuenta_origen) : null,
      id_cuenta_destino: form.id_cuenta_destino ? Number(form.id_cuenta_destino) : null,
      monto: parseFloat(form.monto),
      monto_destino: form.monto_destino ? parseFloat(form.monto_destino) : null,
      afecta_a: form.afecta_a,
      concepto: form.concepto.trim(),
      referencia_pago: form.referencia_pago.trim() || null
    });
  };

  return (
    <div className="fixed inset-0 bg-black/80 backdrop-blur-sm z-50 flex items-center justify-center p-4">
      <div className="bg-slate-900 border border-slate-800 rounded-2xl max-w-md w-full max-h-[85vh] overflow-y-auto p-5 space-y-4">
        <div className="flex justify-between items-center border-b border-slate-800 pb-3">
          <h3 className="font-bold text-white text-sm">
            {TITULOS_MOVIMIENTO[tipoMovimiento] || tipoMovimiento}
          </h3>
          <button
            type="button"
            onClick={onClose}
            className="text-slate-400 hover:text-white p-1.5 min-h-[40px] min-w-[40px] flex items-center justify-center rounded-lg hover:bg-slate-800"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="space-y-3 text-xs">
          {requiereOrigen && (
            <div>
              <label className="block text-slate-400 mb-1">Billetera de Origen *</label>
              <select
                value={form.id_cuenta_origen}
                onChange={(e) => setForm({ ...form, id_cuenta_origen: e.target.value })}
                className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-white min-h-[44px]"
                required
              >
                <option value="">-- Elige billetera --</option>
                {cuentas.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.nombre} ({c.saldo_actual.toFixed(2)} {c.moneda})
                  </option>
                ))}
              </select>
            </div>
          )}

          {requiereDestino && (
            <div>
              <label className="block text-slate-400 mb-1">Billetera Destino *</label>
              <select
                value={form.id_cuenta_destino}
                onChange={(e) => setForm({ ...form, id_cuenta_destino: e.target.value })}
                className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-white min-h-[44px]"
                required
              >
                <option value="">-- Elige billetera destino --</option>
                {cuentas.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.nombre} ({c.saldo_actual.toFixed(2)} {c.moneda})
                  </option>
                ))}
              </select>
            </div>
          )}

          <div>
            <label className="block text-slate-400 mb-1">Monto ({etiquetaMoneda}) *</label>
            <input
              type="number"
              step="0.01"
              min="0.01"
              inputMode="decimal"
              placeholder="0.00"
              value={form.monto}
              onChange={(e) => setForm({ ...form, monto: e.target.value })}
              className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-white font-mono text-sm min-h-[44px]"
              required
            />
            {cuentaOrigenObj?.moneda === "VES" && form.monto && (
              <p className="text-[11px] text-slate-400 mt-1">
                Equivalente aprox. a BCV: ${(parseFloat(form.monto) / tasaUsdBcv).toFixed(2)}
              </p>
            )}
            {cuentaDestinoObj?.moneda === "VES" && !cuentaOrigenObj && form.monto && (
              <p className="text-[11px] text-slate-400 mt-1">
                Equivalente aprox. a BCV: ${(parseFloat(form.monto) / tasaUsdBcv).toFixed(2)}
              </p>
            )}
          </div>

          {tipoMovimiento === "transferencia_cuentas" && (
            <div className="bg-slate-950/70 border border-slate-800 rounded-xl p-3 space-y-2">
              <label className="text-slate-300 font-semibold flex items-center gap-1.5">
                <ArrowRightLeft className="w-3.5 h-3.5 text-purple-400" />
                Monto Recibido en Destino ({cuentaDestinoObj?.moneda || "Opcional"})
              </label>
              <input
                type="number"
                step="0.01"
                min="0.01"
                inputMode="decimal"
                placeholder="Vacío = conversión automática BCV / 1:1"
                value={form.monto_destino}
                onChange={(e) => setForm({ ...form, monto_destino: e.target.value })}
                className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-white font-mono text-sm min-h-[44px]"
              />
            </div>
          )}

          {tipoMovimiento === "gasto_operativo" && (
            <div>
              <label className="block text-slate-400 mb-1">Descontar contablemente de *</label>
              <div className="grid grid-cols-2 gap-2">
                <button
                  type="button"
                  onClick={() => setForm({ ...form, afecta_a: "capital" })}
                  className={`py-2 px-3 rounded-xl border text-xs font-semibold min-h-[44px] ${
                    form.afecta_a === "capital"
                      ? "bg-blue-600/25 border-blue-500 text-blue-200"
                      : "bg-slate-800 border-slate-700 text-slate-400"
                  }`}
                >
                  Capital
                </button>
                <button
                  type="button"
                  onClick={() => setForm({ ...form, afecta_a: "ganancia" })}
                  className={`py-2 px-3 rounded-xl border text-xs font-semibold min-h-[44px] ${
                    form.afecta_a === "ganancia"
                      ? "bg-emerald-600/25 border-emerald-500 text-emerald-200"
                      : "bg-slate-800 border-slate-700 text-slate-400"
                  }`}
                >
                  Ganancia
                </button>
              </div>
            </div>
          )}

          <div>
            <label className="block text-slate-400 mb-1">Concepto / Motivo *</label>
            <input
              type="text"
              placeholder="Ej: Compra de bolsas de hielo / Reinversión"
              value={form.concepto}
              onChange={(e) => setForm({ ...form, concepto: e.target.value })}
              className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-white min-h-[44px]"
              required
            />
          </div>

          <div>
            <label className="block text-slate-400 mb-1">Referencia (Opcional)</label>
            <input
              type="text"
              placeholder="Ej: #Ref 448120"
              value={form.referencia_pago}
              onChange={(e) => setForm({ ...form, referencia_pago: e.target.value })}
              className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-white min-h-[44px]"
            />
          </div>

          <button
            type="submit"
            disabled={loading}
            className="w-full bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-white font-bold py-3 rounded-xl transition min-h-[44px]"
          >
            {loading ? "Procesando..." : "Confirmar Operación"}
          </button>
        </form>
      </div>
    </div>
  );
}
