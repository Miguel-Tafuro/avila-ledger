import React, { useEffect, useMemo, useState } from "react";
import { AlertCircle, Trash2, Wallet, X } from "lucide-react";
import { formatBs, formatUsd } from "../api";

let nextLineKey = 1;

function makeKey() {
  nextLineKey += 1;
  return `pago-linea-${nextLineKey}`;
}

export default function ModalCobrarCuenta({
  cuenta,
  cuentas,
  tasaUsdBcv,
  onClose,
  onConfirmPago,
  loading
}) {
  const [lineas, setLineas] = useState([]);
  const [esAbonoParcial, setEsAbonoParcial] = useState(false);

  const tasa = Number(tasaUsdBcv || cuenta?.tasa_usd_bcv_hoy || 1);
  const saldoPendienteUsd = Number(cuenta?.saldo_pendiente_usd || 0);
  const costoTotalUsd = Number(cuenta?.costo_total_usd || 0);
  const capitalRecuperadoUsd = Number(cuenta?.capital_recuperado_usd || 0);
  const capitalPendienteUsd = Math.max(0, Number((costoTotalUsd - capitalRecuperadoUsd).toFixed(2)));
  const saldoPendienteVes = Number((saldoPendienteUsd * tasa).toFixed(2));

  const getWallet = (id) => cuentas.find((c) => String(c.id) === String(id)) || null;

  const usdToNativeStr = (usdAmount, moneda) => {
    const clean = Math.max(0, usdAmount);
    if (clean <= 0.004) return "";
    return moneda === "USD" ? clean.toFixed(2) : (clean * tasa).toFixed(2);
  };

  const nativeToUsd = (rawAmount, moneda) => {
    const num = parseFloat(rawAmount);
    if (!Number.isFinite(num) || num <= 0) return 0;
    return moneda === "USD" ? num : num / tasa;
  };

  useEffect(() => {
    if (!cuenta || !cuentas.length) return;
    const defaultWallet = cuentas.find((c) => c.tipo === "banco_ves") || cuentas[0];
    const initialMonto =
      defaultWallet.moneda === "USD"
        ? Number(cuenta.saldo_pendiente_usd || 0).toFixed(2)
        : Number(cuenta.saldo_pendiente_ves_hoy || saldoPendienteVes).toFixed(2);

    setLineas([
      {
        key: makeKey(),
        id_cuenta_destino: String(defaultWallet.id),
        monto_recibido_nativo: initialMonto,
        referencia_pago: "",
        autoFill: false
      }
    ]);
    setEsAbonoParcial(false);
  }, [cuenta?.id]);

  const resumen = useMemo(() => {
    const totalCubiertoUsd = lineas.reduce((acc, linea) => {
      const w = getWallet(linea.id_cuenta_destino);
      if (!w) return acc;
      return acc + nativeToUsd(linea.monto_recibido_nativo, w.moneda);
    }, 0);

    const totalRounded = Number(totalCubiertoUsd.toFixed(2));
    const faltanteUsd = Math.max(0, Number((saldoPendienteUsd - totalRounded).toFixed(2)));
    const sobrepagoUsd = Math.max(0, Number((totalRounded - saldoPendienteUsd).toFixed(2)));
    const impactoCapitalEst = Math.min(totalRounded, capitalPendienteUsd);
    const impactoGananciaEst = Math.max(0, Number((totalRounded - impactoCapitalEst).toFixed(2)));
    const bajoCapital = !esAbonoParcial && totalRounded + 0.001 < capitalPendienteUsd;

    return {
      totalCubiertoUsd: totalRounded,
      faltanteUsd,
      sobrepagoUsd,
      impactoCapitalEst,
      impactoGananciaEst,
      bajoCapital
    };
  }, [lineas, cuentas, tasa, saldoPendienteUsd, capitalPendienteUsd, esAbonoParcial]);

  if (!cuenta) return null;

  const recalcularAutoFill = (nextLineas, editedIdx) => {
    const autoIdx = nextLineas.findIndex((l, idx) => idx !== editedIdx && l.autoFill);
    if (autoIdx < 0) return nextLineas;

    const sumOtrosUsd = nextLineas.reduce((acc, l, idx) => {
      if (idx === autoIdx) return acc;
      const w = getWallet(l.id_cuenta_destino);
      return w ? acc + nativeToUsd(l.monto_recibido_nativo, w.moneda) : acc;
    }, 0);

    const faltante = Math.max(0, saldoPendienteUsd - sumOtrosUsd);
    const wAuto = getWallet(nextLineas[autoIdx].id_cuenta_destino);
    if (!wAuto) return nextLineas;

    const updated = [...nextLineas];
    updated[autoIdx] = {
      ...updated[autoIdx],
      monto_recibido_nativo: usdToNativeStr(faltante, wAuto.moneda)
    };
    return updated;
  };

  const handleChangeWallet = (idx, newWalletId) => {
    const wNew = getWallet(newWalletId);
    setLineas((prev) => {
      const next = [...prev];
      if (next.length === 1 && wNew) {
        next[idx] = {
          ...next[idx],
          id_cuenta_destino: newWalletId,
          monto_recibido_nativo: usdToNativeStr(saldoPendienteUsd, wNew.moneda)
        };
        return next;
      }

      const sumOtrosUsd = next.reduce((acc, l, i) => {
        if (i === idx) return acc;
        const w = getWallet(l.id_cuenta_destino);
        return w ? acc + nativeToUsd(l.monto_recibido_nativo, w.moneda) : acc;
      }, 0);
      const faltanteParaEsta = Math.max(0, saldoPendienteUsd - sumOtrosUsd);

      next[idx] = {
        ...next[idx],
        id_cuenta_destino: newWalletId,
        monto_recibido_nativo: wNew ? usdToNativeStr(faltanteParaEsta, wNew.moneda) : next[idx].monto_recibido_nativo
      };
      return next;
    });
  };

  const handleChangeMonto = (idx, value) => {
    setLineas((prev) => {
      const next = [...prev];
      next[idx] = {
        ...next[idx],
        monto_recibido_nativo: value,
        autoFill: false
      };
      return recalcularAutoFill(next, idx);
    });
  };

  const handleChangeRef = (idx, value) => {
    setLineas((prev) => {
      const next = [...prev];
      next[idx] = { ...next[idx], referencia_pago: value };
      return next;
    });
  };

  const handleSugerirFaltanteEnLinea = (idx) => {
    setLineas((prev) => {
      const next = [...prev];
      const w = getWallet(next[idx].id_cuenta_destino);
      if (!w) return prev;
      const sumOtrosUsd = next.reduce((acc, l, i) => {
        if (i === idx) return acc;
        const wl = getWallet(l.id_cuenta_destino);
        return wl ? acc + nativeToUsd(l.monto_recibido_nativo, wl.moneda) : acc;
      }, 0);
      const faltante = Math.max(0, saldoPendienteUsd - sumOtrosUsd);
      next[idx] = {
        ...next[idx],
        monto_recibido_nativo: usdToNativeStr(faltante, w.moneda),
        autoFill: false
      };
      return next;
    });
  };

  const handleAgregarLinea = () => {
    const usadas = new Set(lineas.map((l) => String(l.id_cuenta_destino)));
    const siguienteWallet =
      cuentas.find((c) => !usadas.has(String(c.id)) && c.tipo === "efectivo_usd") ||
      cuentas.find((c) => !usadas.has(String(c.id))) ||
      cuentas[0];
    if (!siguienteWallet) return;

    const sumActualUsd = lineas.reduce((acc, l) => {
      const w = getWallet(l.id_cuenta_destino);
      return w ? acc + nativeToUsd(l.monto_recibido_nativo, w.moneda) : acc;
    }, 0);
    const faltanteUsd = Math.max(0, saldoPendienteUsd - sumActualUsd);

    setLineas((prev) => [
      ...prev.map((l) => ({ ...l, autoFill: false })),
      {
        key: makeKey(),
        id_cuenta_destino: String(siguienteWallet.id),
        monto_recibido_nativo: usdToNativeStr(faltanteUsd, siguienteWallet.moneda),
        referencia_pago: "",
        autoFill: true
      }
    ]);
  };

  const handleQuitarLinea = (idx) => {
    if (lineas.length <= 1) return;
    setLineas((prev) => prev.filter((_, i) => i !== idx));
  };

  const todasValidas =
    lineas.length > 0 &&
    lineas.every((l) => {
      const num = parseFloat(l.monto_recibido_nativo);
      return Boolean(l.id_cuenta_destino) && Number.isFinite(num) && num > 0;
    });

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!todasValidas || resumen.bajoCapital) return;
    const payload = {
      pagos: lineas.map((l) => ({
        id_cuenta_destino: Number(l.id_cuenta_destino),
        monto_recibido_nativo: parseFloat(l.monto_recibido_nativo),
        referencia_pago: l.referencia_pago.trim() || null
      })),
      es_abono_parcial: esAbonoParcial
    };
    const ok = await onConfirmPago(cuenta.id, payload);
    if (ok) onClose();
  };

  return (
    <div className="fixed inset-0 bg-black/80 backdrop-blur-sm z-50 flex items-center justify-center p-4">
      <div className="bg-slate-900 border border-slate-800 rounded-2xl max-w-md w-full max-h-[85vh] overflow-y-auto p-5 space-y-4">
        <div className="flex items-center justify-between border-b border-slate-800 pb-3">
          <div className="min-w-0">
            <h3 className="font-bold text-white text-sm truncate">
              Registrar Pago — {cuenta.vecino_nombre}
            </h3>
            {cuenta.es_cliente_eventual && (
              <span className="text-[10px] text-sky-300 font-semibold">Cliente eventual / Venta rápida</span>
            )}
          </div>
          <button
            type="button"
            onClick={onClose}
            className="text-slate-400 hover:text-white p-1.5 min-w-[40px] min-h-[40px] flex items-center justify-center rounded-lg shrink-0"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="bg-slate-950 border border-slate-800 rounded-xl p-3 text-xs space-y-1">
          <div className="flex justify-between">
            <span className="text-slate-400">Deuda pendiente USD:</span>
            <span className="font-mono font-bold text-amber-300">{formatUsd(saldoPendienteUsd)}</span>
          </div>
          <div className="flex justify-between">
            <span className="text-slate-400">A tasa BCV hoy ({tasa.toFixed(2)}):</span>
            <span className="font-mono font-bold text-emerald-400">{formatBs(saldoPendienteVes)}</span>
          </div>
        </div>

        <form onSubmit={handleSubmit} className="space-y-3 text-xs">
          <div className="space-y-2.5">
            {lineas.map((linea, idx) => {
              const wallet = getWallet(linea.id_cuenta_destino);
              const usdLinea = wallet ? nativeToUsd(linea.monto_recibido_nativo, wallet.moneda) : 0;
              const sumOtrosUsd = lineas.reduce((acc, l, i) => {
                if (i === idx) return acc;
                const wl = getWallet(l.id_cuenta_destino);
                return wl ? acc + nativeToUsd(l.monto_recibido_nativo, wl.moneda) : acc;
              }, 0);
              const faltanteParaLinea = Math.max(0, Number((saldoPendienteUsd - sumOtrosUsd).toFixed(2)));

              return (
                <div
                  key={linea.key}
                  className="bg-slate-950/70 border border-slate-800 rounded-xl p-3 space-y-2.5"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[11px] font-bold text-slate-300 flex items-center gap-1.5">
                      <Wallet className="w-3.5 h-3.5 text-emerald-400" />
                      {lineas.length > 1 ? `Billetera #${idx + 1}` : "Billetera receptora *"}
                    </span>
                    <div className="flex items-center gap-1.5">
                      {lineas.length > 1 && faltanteParaLinea > 0.005 && (
                        <button
                          type="button"
                          onClick={() => handleSugerirFaltanteEnLinea(idx)}
                          className="text-[10px] font-semibold bg-indigo-500/15 hover:bg-indigo-500/25 border border-indigo-500/30 text-indigo-300 px-2 py-1 rounded-lg"
                        >
                          Faltante ({wallet?.moneda === "USD"
                            ? formatUsd(faltanteParaLinea)
                            : formatBs(faltanteParaLinea * tasa)})
                        </button>
                      )}
                      {lineas.length > 1 && (
                        <button
                          type="button"
                          onClick={() => handleQuitarLinea(idx)}
                          className="text-rose-400 hover:text-rose-300 p-1 rounded-lg"
                          title="Quitar billetera"
                        >
                          <Trash2 className="w-4 h-4" />
                        </button>
                      )}
                    </div>
                  </div>

                  <select
                    value={linea.id_cuenta_destino}
                    onChange={(e) => handleChangeWallet(idx, e.target.value)}
                    className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-white min-h-[44px]"
                    required
                  >
                    {cuentas.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.nombre} ({c.moneda})
                      </option>
                    ))}
                  </select>

                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                    <div>
                      <label className="block text-slate-400 mb-1">
                        Monto recibido ({wallet?.moneda || "VES"}) *
                      </label>
                      <input
                        type="number"
                        step="0.01"
                        min="0.01"
                        inputMode="decimal"
                        required
                        placeholder={wallet?.moneda === "USD" ? "1.00" : "100.00"}
                        value={linea.monto_recibido_nativo}
                        onChange={(e) => handleChangeMonto(idx, e.target.value)}
                        className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-white font-mono text-sm min-h-[44px]"
                      />
                    </div>
                    <div>
                      <label className="block text-slate-400 mb-1">Referencia (opc.)</label>
                      <input
                        type="text"
                        placeholder="Ej: #Ref 551029"
                        value={linea.referencia_pago}
                        onChange={(e) => handleChangeRef(idx, e.target.value)}
                        className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-white min-h-[44px]"
                      />
                    </div>
                  </div>

                  {wallet?.moneda === "VES" && usdLinea > 0 && (
                    <p className="text-[11px] text-slate-400">
                      Equivale a <span className="font-mono text-emerald-300 font-semibold">{formatUsd(usdLinea)}</span> a BCV de hoy
                    </p>
                  )}
                </div>
              );
            })}
          </div>

          {cuentas.length > 1 && lineas.length < 4 && (
            <button
              type="button"
              onClick={handleAgregarLinea}
              className="w-full bg-slate-800 hover:bg-slate-700 border border-dashed border-indigo-500/50 text-indigo-300 font-bold py-2.5 px-3 rounded-xl flex items-center justify-center gap-1.5 min-h-[44px]"
            >
              <Wallet className="w-4 h-4" />
              <span>+ Agregar otra billetera (Pago mixto)</span>
            </button>
          )}

          {/* Resumen en vivo Capital-First */}
          <div className="bg-slate-950 border border-slate-800 rounded-xl p-3 space-y-1.5">
            <div className="flex items-center justify-between">
              <span className="text-slate-400">Total cubierto (USD):</span>
              <span className="font-mono font-bold text-white text-sm">
                {formatUsd(resumen.totalCubiertoUsd)}
              </span>
            </div>
            <div className="flex items-center justify-between text-[11px]">
              <span className="text-blue-400">
                Capital: <strong className="font-mono">{formatUsd(resumen.impactoCapitalEst)}</strong>
              </span>
              <span className="text-emerald-400">
                Ganancia: <strong className="font-mono">{formatUsd(resumen.impactoGananciaEst)}</strong>
              </span>
            </div>
            {resumen.faltanteUsd > 0.005 && (
              <p className="text-[11px] text-amber-300">
                Faltan <strong className="font-mono">{formatUsd(resumen.faltanteUsd)}</strong> (≈{" "}
                <strong className="font-mono">{formatBs(resumen.faltanteUsd * tasa)}</strong>) respecto al precio de factura.
              </p>
            )}
            {resumen.sobrepagoUsd > 0.005 && (
              <p className="text-[11px] text-emerald-300">
                Sobrepago de <strong className="font-mono">+{formatUsd(resumen.sobrepagoUsd)}</strong> — entra 100% a Ganancia.
              </p>
            )}
            {resumen.bajoCapital && (
              <div className="flex items-start gap-1.5 text-[11px] text-rose-400 font-semibold pt-1">
                <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
                <span>
                  El total ({formatUsd(resumen.totalCubiertoUsd)}) no cubre el capital pendiente (
                  {formatUsd(capitalPendienteUsd)}). Marca abono parcial o ajusta el monto.
                </span>
              </div>
            )}
          </div>

          <label className="flex items-center gap-2 bg-slate-950 border border-slate-800 rounded-xl p-3 cursor-pointer">
            <input
              type="checkbox"
              checked={esAbonoParcial}
              onChange={(e) => setEsAbonoParcial(e.target.checked)}
              className="w-4 h-4 accent-amber-500"
            />
            <span className="text-slate-300">
              Es un abono parcial (dejar cuenta abierta con el resto)
            </span>
          </label>

          <button
            type="submit"
            disabled={loading || !todasValidas || resumen.bajoCapital}
            className="w-full bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 text-white font-bold py-3 rounded-xl min-h-[44px]"
          >
            {loading
              ? "Registrando..."
              : lineas.length > 1
              ? "Confirmar Pago Mixto Exacto"
              : "Confirmar Pago Exacto"}
          </button>
        </form>
      </div>
    </div>
  );
}
