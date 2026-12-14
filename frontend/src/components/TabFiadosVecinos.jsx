import React, { useState } from "react";
import { CheckCircle2, FileText, Plus, UserCheck, X } from "lucide-react";
import ModalReciboWhatsApp from "./ModalReciboWhatsApp";
import { apiRequest, formatBs, formatUsd } from "../api";

export default function TabFiadosVecinos({
  fiados,
  cuentas,
  pagosMoviles,
  tasaUsdBcv,
  onPagarFiado,
  onGoToPOS,
  loading
}) {
  const [cuentaACobrar, setCuentaACobrar] = useState(null);
  const [formPago, setFormPago] = useState({
    id_cuenta_destino: "",
    monto_recibido_nativo: "",
    es_abono_parcial: false,
    referencia_pago: ""
  });

  const [facturaData, setFacturaData] = useState(null);
  const [facturaPmId, setFacturaPmId] = useState(null);

  const abrirCobro = (cuenta) => {
    const defaultBilletera = cuentas.find((c) => c.tipo === "banco_ves") || cuentas[0];
    setCuentaACobrar(cuenta);
    setFormPago({
      id_cuenta_destino: defaultBilletera ? String(defaultBilletera.id) : "",
      monto_recibido_nativo:
        defaultBilletera?.moneda === "USD"
          ? cuenta.saldo_pendiente_usd.toFixed(2)
          : cuenta.saldo_pendiente_ves_hoy.toFixed(2),
      es_abono_parcial: false,
      referencia_pago: ""
    });
  };

  const handleWalletChange = (newId) => {
    const w = cuentas.find((c) => String(c.id) === String(newId));
    setFormPago((prev) => ({
      ...prev,
      id_cuenta_destino: newId,
      monto_recibido_nativo:
        w?.moneda === "USD"
          ? cuentaACobrar.saldo_pendiente_usd.toFixed(2)
          : cuentaACobrar.saldo_pendiente_ves_hoy.toFixed(2)
    }));
  };

  const handleConfirmPago = async (e) => {
    e.preventDefault();
    const ok = await onPagarFiado(cuentaACobrar.id, {
      id_cuenta_destino: Number(formPago.id_cuenta_destino),
      monto_recibido_nativo: parseFloat(formPago.monto_recibido_nativo),
      es_abono_parcial: formPago.es_abono_parcial,
      referencia_pago: formPago.referencia_pago.trim() || null
    });
    if (ok) setCuentaACobrar(null);
  };

  const abrirFactura = async (cuenta, pmId = null) => {
    const query = pmId ? `?id_pago_movil=${pmId}` : "";
    const resp = await apiRequest(`/api/admin/fiados/${cuenta.id}/factura${query}`);
    setFacturaData({ ...resp, id_cuenta_vecino: cuenta.id, cuentaRef: cuenta });
    setFacturaPmId(pmId);
  };

  const totalPorCobrarUsd = fiados.reduce((acc, c) => acc + Number(c.saldo_pendiente_usd), 0);

  return (
    <div className="space-y-4 min-w-0">
      <div className="bg-slate-900 border border-slate-800 rounded-2xl p-4 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h3 className="font-bold text-sm text-white">Cuentas Abiertas de Vecinos ("Fiados")</h3>
          <p className="text-xs text-slate-400">
            Consolidado en USD — convertido automáticamente a Bs. a tasa BCV del día ({Number(tasaUsdBcv).toFixed(2)})
          </p>
        </div>
        <div className="text-right">
          <span className="text-xs text-slate-400 block">Total en la calle</span>
          <span className="text-lg font-black font-mono text-amber-300">
            {formatUsd(totalPorCobrarUsd)}
          </span>
        </div>
      </div>

      {fiados.length === 0 ? (
        <div className="bg-slate-900 border border-slate-800 rounded-2xl p-8 text-center space-y-3">
          <UserCheck className="w-8 h-8 text-emerald-400 mx-auto" />
          <p className="text-sm font-semibold text-white">¡No hay cuentas pendientes!</p>
          <p className="text-xs text-slate-400">
            Cuando fíes un producto en la pestaña Facturar, aparecerá consolidado aquí.
          </p>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {fiados.map((cuenta) => (
            <div
              key={cuenta.id}
              className="bg-slate-900 border border-slate-800 rounded-2xl p-4 flex flex-col justify-between space-y-3 min-w-0"
            >
              <div className="space-y-2.5">
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <h4 className="font-bold text-base text-white truncate">{cuenta.vecino_nombre}</h4>
                    {cuenta.vecino_casa_apto && (
                      <p className="text-xs text-slate-400">{cuenta.vecino_casa_apto}</p>
                    )}
                  </div>
                  <div className="text-right shrink-0">
                    <p className="text-base font-black font-mono text-amber-300">
                      {formatUsd(cuenta.saldo_pendiente_usd)}
                    </p>
                    <p className="text-xs font-mono text-emerald-400">
                      {formatBs(cuenta.saldo_pendiente_ves_hoy)}
                    </p>
                  </div>
                </div>

                <div className="bg-slate-950/70 border border-slate-800 rounded-xl p-2.5 space-y-1.5 max-h-40 overflow-y-auto text-xs">
                  {cuenta.detalles.map((d) => (
                    <div key={d.id} className="flex justify-between gap-2 text-slate-300">
                      <span className="truncate">
                        <span className="text-slate-500 font-mono mr-1">
                          [{new Date(d.fecha_consumo).toLocaleDateString("es-VE", { day: "2-digit", month: "2-digit" })}]
                        </span>
                        {d.cantidad}x {d.descripcion_item}
                      </span>
                      <span className="font-mono shrink-0 text-white">{formatUsd(d.subtotal_usd)}</span>
                    </div>
                  ))}
                </div>
              </div>

              <div className="grid grid-cols-3 gap-2 pt-1">
                <button
                  type="button"
                  onClick={onGoToPOS}
                  className="bg-slate-800 hover:bg-slate-700 border border-slate-700 text-slate-200 py-2.5 px-2 rounded-xl text-xs font-semibold flex items-center justify-center gap-1 min-h-[44px]"
                >
                  <Plus className="w-3.5 h-3.5" /> Sumar
                </button>
                <button
                  type="button"
                  onClick={() => abrirFactura(cuenta)}
                  className="bg-indigo-600/20 hover:bg-indigo-600/30 border border-indigo-500/40 text-indigo-200 py-2.5 px-2 rounded-xl text-xs font-semibold flex items-center justify-center gap-1 min-h-[44px]"
                >
                  <FileText className="w-3.5 h-3.5" /> Factura
                </button>
                <button
                  type="button"
                  onClick={() => abrirCobro(cuenta)}
                  className="bg-emerald-600 hover:bg-emerald-500 text-white py-2.5 px-2 rounded-xl text-xs font-bold flex items-center justify-center gap-1 min-h-[44px]"
                >
                  <CheckCircle2 className="w-3.5 h-3.5" /> Cobrar
                </button>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Modal Cobro Exacto */}
      {cuentaACobrar && (
        <div className="fixed inset-0 bg-black/80 backdrop-blur-sm z-50 flex items-center justify-center p-4">
          <div className="bg-slate-900 border border-slate-800 rounded-2xl max-w-md w-full max-h-[85vh] overflow-y-auto p-5 space-y-4">
            <div className="flex items-center justify-between border-b border-slate-800 pb-3">
              <h3 className="font-bold text-white text-sm">
                Registrar Pago — {cuentaACobrar.vecino_nombre}
              </h3>
              <button
                type="button"
                onClick={() => setCuentaACobrar(null)}
                className="text-slate-400 hover:text-white p-1.5 min-w-[40px] min-h-[40px] flex items-center justify-center rounded-lg"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <div className="bg-slate-950 border border-slate-800 rounded-xl p-3 text-xs space-y-1">
              <div className="flex justify-between">
                <span className="text-slate-400">Deuda actual USD:</span>
                <span className="font-mono font-bold text-amber-300">
                  {formatUsd(cuentaACobrar.saldo_pendiente_usd)}
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-400">A tasa BCV de hoy:</span>
                <span className="font-mono font-bold text-emerald-400">
                  {formatBs(cuentaACobrar.saldo_pendiente_ves_hoy)}
                </span>
              </div>
            </div>

            <form onSubmit={handleConfirmPago} className="space-y-3 text-xs">
              <div>
                <label className="block text-slate-400 mb-1">Billetera receptora *</label>
                <select
                  value={formPago.id_cuenta_destino}
                  onChange={(e) => handleWalletChange(e.target.value)}
                  className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-white min-h-[44px]"
                  required
                >
                  {cuentas.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.nombre} ({c.moneda})
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="block text-slate-400 mb-1">Monto exacto recibido *</label>
                <input
                  type="number"
                  step="0.01"
                  min="0.01"
                  inputMode="decimal"
                  required
                  value={formPago.monto_recibido_nativo}
                  onChange={(e) => setFormPago({ ...formPago, monto_recibido_nativo: e.target.value })}
                  className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-white font-mono text-sm min-h-[44px]"
                />
              </div>

              <label className="flex items-center gap-2 bg-slate-950 border border-slate-800 rounded-xl p-3 cursor-pointer">
                <input
                  type="checkbox"
                  checked={formPago.es_abono_parcial}
                  onChange={(e) => setFormPago({ ...formPago, es_abono_parcial: e.target.checked })}
                  className="w-4 h-4 accent-amber-500"
                />
                <span className="text-slate-300">
                  Es un abono parcial (dejar cuenta abierta con el resto)
                </span>
              </label>

              <div>
                <label className="block text-slate-400 mb-1">Referencia bancaria (opcional)</label>
                <input
                  type="text"
                  placeholder="Ej: #Ref 551029"
                  value={formPago.referencia_pago}
                  onChange={(e) => setFormPago({ ...formPago, referencia_pago: e.target.value })}
                  className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-white min-h-[44px]"
                />
              </div>

              <button
                type="submit"
                disabled={loading}
                className="w-full bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 text-white font-bold py-3 rounded-xl min-h-[44px]"
              >
                {loading ? "Registrando..." : "Confirmar Pago Exacto"}
              </button>
            </form>
          </div>
        </div>
      )}

      <ModalReciboWhatsApp
        isOpen={Boolean(facturaData)}
        onClose={() => setFacturaData(null)}
        titulo={facturaData?.titulo}
        mensaje={facturaData?.mensaje || ""}
        telefonoDestino={facturaData?.telefono_destino}
        pagosMoviles={pagosMoviles}
        selectedPmId={facturaPmId}
        onChangePagoMovil={(pmId) => abrirFactura(facturaData.cuentaRef, pmId)}
      />
    </div>
  );
}
