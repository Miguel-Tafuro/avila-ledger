import React, { useEffect, useState } from "react";
import { AlertCircle, ArrowRightLeft, Plus, Trash2, X } from "lucide-react";
import { formatUsd } from "../api";

const TITULOS_MOVIMIENTO = {
  inyeccion: "Inyección / Ingreso de Dinero",
  retiro: "Retiro de Dinero",
  reinversion: "Reinversión / Reclasificación",
  gasto_operativo: "Gasto Operativo (Bolsas, Insumos, etc.)",
  transferencia_cuentas: "Transferencia entre Billeteras"
};

export default function ModalMovimientoTesoreria({
  isOpen,
  onClose,
  tipoMovimiento,
  cuentas,
  tasaUsdBcv,
  capitalDisponibleUsd = 0,
  gananciaDisponibleUsd = 0,
  onConfirm,
  loading
}) {
  const [enPartes, setEnPartes] = useState(false);
  const [partes, setPartes] = useState(["", ""]);
  const [direccionReinv, setDireccionReinv] = useState("ganancia_a_capital"); // 'ganancia_a_capital' | 'capital_a_ganancia'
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
      setEnPartes(false);
      setPartes(["", ""]);
      setDireccionReinv("ganancia_a_capital");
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

  const requiereOrigen = ["retiro", "gasto_operativo", "transferencia_cuentas"].includes(tipoMovimiento);
  const requiereDestino = ["transferencia_cuentas", "inyeccion"].includes(tipoMovimiento);
  const permitePartes = ["retiro", "gasto_operativo", "inyeccion"].includes(tipoMovimiento);

  const cuentaOrigenObj = cuentas.find((c) => String(c.id) === String(form.id_cuenta_origen));
  const cuentaDestinoObj = cuentas.find((c) => String(c.id) === String(form.id_cuenta_destino));

  const etiquetaMoneda =
    tipoMovimiento === "reinversion"
      ? "USD ($)"
      : cuentaOrigenObj
      ? cuentaOrigenObj.moneda
      : cuentaDestinoObj
      ? cuentaDestinoObj.moneda
      : "Moneda de la billetera";

  const tasa = Number(tasaUsdBcv || 1);
  const partesValidas = partes
    .map((v) => parseFloat(v))
    .filter((n) => Number.isFinite(n) && n > 0);
  const montoTotalSumado =
    enPartes && permitePartes
      ? partesValidas.reduce((acc, n) => acc + n, 0)
      : parseFloat(form.monto) || 0;

  const monedaSalida = cuentaOrigenObj?.moneda || "USD";
  const montoSalidaUsd =
    requiereOrigen && montoTotalSumado > 0
      ? monedaSalida === "USD"
        ? montoTotalSumado
        : montoTotalSumado / tasa
      : 0;

  const capDisp = Math.max(0, Number(capitalDisponibleUsd || 0));
  const ganDisp = Math.max(0, Number(gananciaDisponibleUsd || 0));

  // Previsualización en vivo de desborde automático para retiros y gastos operativos
  let desbordeInfo = null;
  if (["retiro", "gasto_operativo"].includes(tipoMovimiento) && montoSalidaUsd > 0.005) {
    if (form.afecta_a === "ganancia" && montoSalidaUsd > ganDisp + 0.005) {
      const desdeGan = Math.min(montoSalidaUsd, ganDisp);
      const extraCap = Math.max(0, montoSalidaUsd - desdeGan);
      desbordeInfo = {
        origenNombre: "Ganancia",
        otroNombre: "Capital",
        disponible: ganDisp,
        desdeOrigen: desdeGan,
        desdeOtro: extraCap
      };
    } else if (form.afecta_a === "capital" && montoSalidaUsd > capDisp + 0.005) {
      const desdeCap = Math.min(montoSalidaUsd, capDisp);
      const extraGan = Math.max(0, montoSalidaUsd - desdeCap);
      desbordeInfo = {
        origenNombre: "Capital",
        otroNombre: "Ganancia",
        disponible: capDisp,
        desdeOrigen: desdeCap,
        desdeOtro: extraGan
      };
    }
  }

  const resolveTipoPayload = () => {
    if (tipoMovimiento === "inyeccion") {
      return form.afecta_a === "ganancia" ? "inyeccion_ganancia" : "inyeccion_capital";
    }
    if (tipoMovimiento === "retiro") {
      return form.afecta_a === "ganancia" ? "retiro_ganancia" : "retiro_capital";
    }
    if (tipoMovimiento === "reinversion") {
      return direccionReinv === "capital_a_ganancia" ? "capital_a_ganancia" : "reinversion_ganancia";
    }
    return tipoMovimiento;
  };

  const handleSubmit = (e) => {
    e.preventDefault();
    if (montoTotalSumado <= 0) return;

    const payload = {
      tipo_movimiento: resolveTipoPayload(),
      id_cuenta_origen: form.id_cuenta_origen ? Number(form.id_cuenta_origen) : null,
      id_cuenta_destino: form.id_cuenta_destino ? Number(form.id_cuenta_destino) : null,
      monto: enPartes && permitePartes ? null : parseFloat(form.monto),
      partes_monto: enPartes && permitePartes ? partesValidas : null,
      monto_destino: form.monto_destino ? parseFloat(form.monto_destino) : null,
      afecta_a: form.afecta_a,
      concepto: form.concepto.trim(),
      referencia_pago: form.referencia_pago.trim() || null
    };
    onConfirm(payload);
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
          {/* Selector de dirección en Reinversión / Reclasificación */}
          {tipoMovimiento === "reinversion" && (
            <div className="space-y-1.5">
              <label className="block text-slate-400">Dirección del traslado (sin mover billeteras) *</label>
              <div className="grid grid-cols-2 gap-2">
                <button
                  type="button"
                  onClick={() => setDireccionReinv("ganancia_a_capital")}
                  className={`py-2.5 px-2.5 rounded-xl border text-left min-h-[52px] ${
                    direccionReinv === "ganancia_a_capital"
                      ? "bg-blue-600/25 border-blue-500 text-blue-100"
                      : "bg-slate-800 border-slate-700 text-slate-400"
                  }`}
                >
                  <span className="block font-bold text-xs">Ganancia → Capital</span>
                  <span className="block text-[10px] opacity-80 font-mono">Disp: {formatUsd(ganDisp)}</span>
                </button>
                <button
                  type="button"
                  onClick={() => setDireccionReinv("capital_a_ganancia")}
                  className={`py-2.5 px-2.5 rounded-xl border text-left min-h-[52px] ${
                    direccionReinv === "capital_a_ganancia"
                      ? "bg-emerald-600/25 border-emerald-500 text-emerald-100"
                      : "bg-slate-800 border-slate-700 text-slate-400"
                  }`}
                >
                  <span className="block font-bold text-xs">Capital → Ganancia</span>
                  <span className="block text-[10px] opacity-80 font-mono">Disp: {formatUsd(capDisp)}</span>
                </button>
              </div>
            </div>
          )}

          {/* Selector de fondo destino en Inyección */}
          {tipoMovimiento === "inyeccion" && (
            <div className="space-y-1.5">
              <label className="block text-slate-400">¿A qué fondo entra este dinero? *</label>
              <div className="grid grid-cols-2 gap-2">
                <button
                  type="button"
                  onClick={() => setForm({ ...form, afecta_a: "capital" })}
                  className={`py-2.5 px-3 rounded-xl border text-xs font-bold min-h-[44px] ${
                    form.afecta_a === "capital"
                      ? "bg-blue-600/25 border-blue-500 text-blue-200"
                      : "bg-slate-800 border-slate-700 text-slate-400"
                  }`}
                >
                  Sumar a Capital
                </button>
                <button
                  type="button"
                  onClick={() => setForm({ ...form, afecta_a: "ganancia" })}
                  className={`py-2.5 px-3 rounded-xl border text-xs font-bold min-h-[44px] ${
                    form.afecta_a === "ganancia"
                      ? "bg-emerald-600/25 border-emerald-500 text-emerald-200"
                      : "bg-slate-800 border-slate-700 text-slate-400"
                  }`}
                >
                  Sumar a Ganancia
                </button>
              </div>
            </div>
          )}

          {/* Selector de fondo origen en Retiro o Gasto Operativo */}
          {["retiro", "gasto_operativo"].includes(tipoMovimiento) && (
            <div className="space-y-1.5">
              <label className="block text-slate-400">
                {tipoMovimiento === "retiro"
                  ? "¿De qué fondo quieres retirar? *"
                  : "Descontar contablemente de *"}
              </label>
              <div className="grid grid-cols-2 gap-2">
                <button
                  type="button"
                  onClick={() => setForm({ ...form, afecta_a: "capital" })}
                  className={`py-2 px-3 rounded-xl border text-left min-h-[50px] ${
                    form.afecta_a === "capital"
                      ? "bg-blue-600/25 border-blue-500 text-blue-100"
                      : "bg-slate-800 border-slate-700 text-slate-400"
                  }`}
                >
                  <span className="block text-xs font-bold">Capital</span>
                  <span className="block text-[10px] font-mono opacity-80">Disp: {formatUsd(capDisp)}</span>
                </button>
                <button
                  type="button"
                  onClick={() => setForm({ ...form, afecta_a: "ganancia" })}
                  className={`py-2 px-3 rounded-xl border text-left min-h-[50px] ${
                    form.afecta_a === "ganancia"
                      ? "bg-emerald-600/25 border-emerald-500 text-emerald-100"
                      : "bg-slate-800 border-slate-700 text-slate-400"
                  }`}
                >
                  <span className="block text-xs font-bold">Ganancia</span>
                  <span className="block text-[10px] font-mono opacity-80">Disp: {formatUsd(ganDisp)}</span>
                </button>
              </div>
            </div>
          )}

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

          {permitePartes && (
            <div className="grid grid-cols-2 gap-2">
              <button
                type="button"
                onClick={() => setEnPartes(false)}
                className={`py-2 px-2.5 rounded-xl border text-[11px] font-semibold min-h-[42px] ${
                  !enPartes
                    ? "bg-indigo-600/25 border-indigo-500 text-indigo-200"
                    : "bg-slate-800 border-slate-700 text-slate-400"
                }`}
              >
                Monto total de una
              </button>
              <button
                type="button"
                onClick={() => {
                  setEnPartes(true);
                  if (partes.every((p) => !p) && form.monto) {
                    setPartes([form.monto, ""]);
                  }
                }}
                className={`py-2 px-2.5 rounded-xl border text-[11px] font-semibold min-h-[42px] ${
                  enPartes
                    ? "bg-emerald-600/25 border-emerald-500 text-emerald-200"
                    : "bg-slate-800 border-slate-700 text-slate-400"
                }`}
              >
                En distintas partes
              </button>
            </div>
          )}

          {enPartes && permitePartes ? (
            <div className="space-y-2 bg-slate-950/60 border border-slate-800 rounded-xl p-3">
              <p className="text-[11px] text-slate-400">
                Anota cada parte ({etiquetaMoneda}) — se sumarán automáticamente:
              </p>
              {partes.map((val, idx) => (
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
                      const next = [...partes];
                      next[idx] = e.target.value;
                      setPartes(next);
                    }}
                    className="flex-1 bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-white font-mono text-sm min-h-[42px]"
                  />
                  {partes.length > 2 && (
                    <button
                      type="button"
                      onClick={() => setPartes((prev) => prev.filter((_, i) => i !== idx))}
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
                onClick={() => setPartes((prev) => [...prev, ""])}
                className="w-full bg-slate-800 hover:bg-slate-700 border border-dashed border-slate-600 text-indigo-300 font-semibold py-2 rounded-xl flex items-center justify-center gap-1 min-h-[38px]"
              >
                <Plus className="w-3.5 h-3.5" /> Agregar otra parte
              </button>
            </div>
          ) : (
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
            </div>
          )}

          {montoTotalSumado > 0 && (
            <div className="bg-slate-950/80 border border-slate-800 rounded-xl px-3 py-2 text-[11px] text-slate-300 space-y-0.5">
              {enPartes && permitePartes && partesValidas.length > 1 && (
                <p className="break-words">
                  Total ({partesValidas.length} partes):{" "}
                  <strong className="font-mono text-white">
                    {partesValidas.map((n) => n.toFixed(2)).join(" + ")} = {montoTotalSumado.toFixed(2)}{" "}
                    {etiquetaMoneda}
                  </strong>
                </p>
              )}
              {(cuentaOrigenObj?.moneda === "VES" ||
                (cuentaDestinoObj?.moneda === "VES" && !cuentaOrigenObj)) && (
                <p className="text-slate-400">
                  Equivalente aprox. a BCV:{" "}
                  <strong className="font-mono text-emerald-300">
                    ${(montoTotalSumado / tasa).toFixed(2)}
                  </strong>
                </p>
              )}
            </div>
          )}

          {/* Aviso en vivo de desborde automático Capital <-> Ganancia */}
          {desbordeInfo && (
            <div className="bg-amber-950/35 border border-amber-500/40 rounded-xl p-3 flex items-start gap-2 text-[11px] text-amber-200">
              <AlertCircle className="w-4 h-4 text-amber-400 shrink-0 mt-0.5" />
              <p className="leading-relaxed">
                <strong>Desborde automático:</strong> tu {desbordeInfo.origenNombre} disponible es{" "}
                <strong className="font-mono">{formatUsd(desbordeInfo.disponible)}</strong>. Se descontarán{" "}
                <strong className="font-mono">{formatUsd(desbordeInfo.desdeOrigen)}</strong> de{" "}
                {desbordeInfo.origenNombre} y el resto (
                <strong className="font-mono">{formatUsd(desbordeInfo.desdeOtro)}</strong>) saldrá automáticamente de{" "}
                <strong>{desbordeInfo.otroNombre}</strong>.
              </p>
            </div>
          )}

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

          <div>
            <label className="block text-slate-400 mb-1">Concepto / Motivo *</label>
            <input
              type="text"
              placeholder={
                tipoMovimiento === "inyeccion"
                  ? "Ej: Aporte de capital / Ingreso extra"
                  : tipoMovimiento === "retiro"
                  ? "Ej: Compra al mayor / Retiro personal"
                  : tipoMovimiento === "reinversion"
                  ? direccionReinv === "capital_a_ganancia"
                    ? "Ej: Ajuste manual Capital → Ganancia"
                    : "Ej: Reinversión de ganancias en stock"
                  : "Ej: Compra de bolsas de hielo / Traspaso"
              }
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
            disabled={loading || montoTotalSumado <= 0}
            className="w-full bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-white font-bold py-3 rounded-xl transition min-h-[44px]"
          >
            {loading ? "Procesando..." : "Confirmar Operación"}
          </button>
        </form>
      </div>
    </div>
  );
}
