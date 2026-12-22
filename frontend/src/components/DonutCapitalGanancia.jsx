import React from "react";
import { formatBs, formatUsd } from "../api";

export default function DonutCapitalGanancia({ balance }) {
  const capital = Number(balance?.capital_liquido_usd || 0);
  const ganancia = Number(balance?.ganancia_liquida_usd || 0);
  const total = capital + ganancia;

  const pctCap = total > 0 ? (capital / total) * 100 : 50;
  const pctGan = total > 0 ? (ganancia / total) * 100 : 50;

  const radius = 58;
  const circumference = 2 * Math.PI * radius;
  const capStroke = total > 0 ? (capital / total) * circumference : 0;
  const ganStroke = total > 0 ? (ganancia / total) * circumference : 0;

  return (
    <div className="bg-slate-900 border border-slate-800 rounded-3xl p-5 flex flex-col md:flex-row items-center gap-6">
      <div className="relative w-44 h-44 shrink-0 flex items-center justify-center">
        <svg viewBox="0 0 150 150" className="w-full h-full -rotate-90">
          <circle
            cx="75"
            cy="75"
            r={radius}
            fill="none"
            stroke="#1e293b"
            strokeWidth="18"
          />
          {total > 0 && (
            <>
              <circle
                cx="75"
                cy="75"
                r={radius}
                fill="none"
                stroke="#3b82f6"
                strokeWidth="18"
                strokeDasharray={`${capStroke} ${circumference}`}
                strokeLinecap="butt"
              />
              <circle
                cx="75"
                cy="75"
                r={radius}
                fill="none"
                stroke="#10b981"
                strokeWidth="18"
                strokeDasharray={`${ganStroke} ${circumference}`}
                strokeDashoffset={-capStroke}
                strokeLinecap="butt"
              />
            </>
          )}
        </svg>
        <div className="absolute inset-0 flex flex-col items-center justify-center text-center px-4">
          <span className="text-[11px] text-slate-400 font-semibold uppercase">Liquidez BCV</span>
          <span className="text-xl font-black text-white font-mono">
            {formatUsd(balance?.liquidez_total_usd || 0)}
          </span>
        </div>
      </div>

      <div className="flex-1 w-full min-w-0 space-y-4">
        <div className="grid grid-cols-2 gap-3">
          <div className="bg-blue-950/35 border border-blue-500/30 rounded-2xl p-3 min-w-0">
            <div className="flex items-center justify-between gap-1">
              <span className="text-xs font-semibold text-blue-300">Capital</span>
              <span className="text-[11px] font-mono text-blue-200">{pctCap.toFixed(0)}%</span>
            </div>
            <p className="text-lg font-black text-white font-mono mt-1">{formatUsd(capital)}</p>
          </div>
          <div className="bg-emerald-950/35 border border-emerald-500/30 rounded-2xl p-3 min-w-0">
            <div className="flex items-center justify-between gap-1">
              <span className="text-xs font-semibold text-emerald-300">Ganancia</span>
              <span className="text-[11px] font-mono text-emerald-200">{pctGan.toFixed(0)}%</span>
            </div>
            <p className="text-lg font-black text-emerald-300 font-mono mt-1">{formatUsd(ganancia)}</p>
          </div>
        </div>

        <div className="bg-slate-950/70 border border-slate-800 rounded-2xl p-3 grid grid-cols-3 gap-2 text-center min-w-0">
          <div className="min-w-0">
            <span className="block text-[10px] text-slate-400 uppercase">En Bolívares</span>
            <span className="text-xs font-bold text-slate-100 font-mono truncate block">
              {formatBs(balance?.liquidez_total_ves || 0)}
            </span>
          </div>
          <div className="min-w-0 border-x border-slate-800 px-1">
            <span className="block text-[10px] text-slate-400 uppercase">En Euros BCV</span>
            <span className="text-xs font-bold text-sky-300 font-mono block">
              €{Number(balance?.liquidez_total_eur || 0).toFixed(2)}
            </span>
          </div>
          <div className="min-w-0">
            <span className="block text-[10px] text-slate-400 uppercase">En USDT</span>
            <span className="text-xs font-bold text-amber-300 font-mono block">
              {balance?.liquidez_total_usdt != null
                ? `${Number(balance.liquidez_total_usdt).toFixed(2)} USDT`
                : "N/D"}
            </span>
          </div>
        </div>

        {Math.abs(Number(balance?.ajuste_cambiario_usd || 0)) >= 0.01 && (
          <p className="text-[11px] text-amber-300/90">
            Efecto cambiario de hoy
            {balance?.tasa_usd_bcv_anterior
              ? ` (BCV ${Number(balance.tasa_usd_bcv_anterior).toFixed(2)} → ${Number(balance.tasa_usd_bcv).toFixed(2)})`
              : ""}
            :{" "}
            <strong className="font-mono">
              {Number(balance.ajuste_cambiario_usd) > 0 ? "+" : ""}
              {formatUsd(balance.ajuste_cambiario_usd)}
            </strong>{" "}
            (Capital protegido primero).
          </p>
        )}
      </div>
    </div>
  );
}
