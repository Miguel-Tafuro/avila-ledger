import React, { useState } from "react";
import {
  ArrowRightLeft,
  DollarSign,
  Landmark,
  MinusCircle,
  Package,
  PlusCircle,
  Tag,
  TrendingUp,
  Users
} from "lucide-react";
import DonutCapitalGanancia from "./DonutCapitalGanancia";
import ModalMovimientoTesoreria from "./ModalMovimientoTesoreria";
import { formatBs, formatUsd } from "../api";

export default function TabTesoreria({ balance, movimientos, onCrearMovimiento, loading }) {
  const [tipoModal, setTipoModal] = useState(null);

  const handleConfirm = async (payload) => {
    const ok = await onCrearMovimiento(payload);
    if (ok) setTipoModal(null);
  };

  const acciones = [
    {
      id: "inyeccion_capital",
      titulo: "Inyección Capital",
      sub: "Aporte a billetera",
      icon: PlusCircle,
      color: "text-emerald-400"
    },
    {
      id: "retiro_capital",
      titulo: "Retiro Capital",
      sub: "Salida fondo base",
      icon: MinusCircle,
      color: "text-rose-400"
    },
    {
      id: "reinversion_ganancia",
      titulo: "Reinversión",
      sub: "Ganancia → Capital",
      icon: TrendingUp,
      color: "text-blue-400"
    },
    {
      id: "retiro_ganancia",
      titulo: "Retiro Ganancias",
      sub: "Utilidad del dueño",
      icon: DollarSign,
      color: "text-emerald-400"
    },
    {
      id: "gasto_operativo",
      titulo: "Gasto Operativo",
      sub: "Bolsas, insumos",
      icon: Tag,
      color: "text-amber-400"
    },
    {
      id: "transferencia_cuentas",
      titulo: "Transferencia",
      sub: "Entre billeteras",
      icon: ArrowRightLeft,
      color: "text-purple-400"
    }
  ];

  return (
    <div className="space-y-5 min-w-0">
      <DonutCapitalGanancia balance={balance} />

      {/* KPIs Patrimoniales */}
      <div className="grid grid-cols-2 lg:grid-cols-3 gap-3">
        <div className="bg-slate-900 border border-slate-800 rounded-2xl p-4 min-w-0">
          <div className="flex items-center justify-between text-[11px] font-semibold text-purple-400 uppercase">
            <span>Stock al Costo</span>
            <Package className="w-4 h-4 shrink-0" />
          </div>
          <p className="text-lg font-black text-white font-mono mt-1">
            {formatUsd(balance?.valor_costo_inventario_usd || 0)}
          </p>
          <p className="text-[11px] text-slate-400">
            Venta est.: {formatUsd(balance?.valor_venta_inventario_usd || 0)}
          </p>
        </div>

        <div className="bg-slate-900 border border-slate-800 rounded-2xl p-4 min-w-0">
          <div className="flex items-center justify-between text-[11px] font-semibold text-amber-400 uppercase">
            <span>Fiados por Cobrar</span>
            <Users className="w-4 h-4 shrink-0" />
          </div>
          <p className="text-lg font-black text-amber-300 font-mono mt-1">
            {formatUsd(balance?.fiados_por_cobrar_usd || 0)}
          </p>
          <p className="text-[11px] text-slate-400 truncate">
            {formatBs(balance?.fiados_por_cobrar_ves || 0)}
          </p>
        </div>

        <div className="col-span-2 lg:col-span-1 bg-slate-900 border border-indigo-500/30 rounded-2xl p-4 min-w-0">
          <div className="flex items-center justify-between text-[11px] font-semibold text-indigo-300 uppercase">
            <span>Patrimonio Total</span>
            <Landmark className="w-4 h-4 shrink-0" />
          </div>
          <p className="text-lg font-black text-white font-mono mt-1">
            {formatUsd(balance?.patrimonio_real_costo_usd || 0)}
          </p>
          <p className="text-[11px] text-slate-400">Liquidez + Inventario + Fiados</p>
        </div>
      </div>

      {/* Billeteras Reales + Botones de Tesorería */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        <div className="lg:col-span-5 bg-slate-900 border border-slate-800 rounded-2xl p-4 space-y-3 min-w-0">
          <h3 className="font-bold text-sm text-white">Billeteras Reales (Saldo Exacto 1:1)</h3>
          <div className="space-y-2.5">
            {(balance?.cuentas || []).map((c) => (
              <div
                key={c.id}
                className="flex items-center justify-between gap-2 p-3 bg-slate-800/60 rounded-xl border border-slate-700/60 min-w-0"
              >
                <div className="min-w-0">
                  <p className="text-sm font-semibold text-white truncate">{c.nombre}</p>
                  <p className="text-[11px] text-slate-400">
                    {c.moneda === "VES"
                      ? `Equiv. BCV hoy: ${formatUsd(c.equivalente_usd)}`
                      : "Divisa física"}
                  </p>
                </div>
                <span className="text-sm font-mono font-bold text-emerald-400 shrink-0">
                  {c.moneda === "VES" ? formatBs(c.saldo_actual) : formatUsd(c.saldo_actual)}
                </span>
              </div>
            ))}
          </div>
        </div>

        <div className="lg:col-span-7 bg-slate-900 border border-slate-800 rounded-2xl p-4 space-y-3 min-w-0">
          <h3 className="font-bold text-sm text-white">Movimientos de Tesorería</h3>
          <div className="grid grid-cols-2 sm:grid-cols-3 gap-2.5">
            {acciones.map((ac) => {
              const Icon = ac.icon;
              return (
                <button
                  key={ac.id}
                  type="button"
                  onClick={() => setTipoModal(ac.id)}
                  className="p-3 bg-slate-800 hover:bg-slate-700 border border-slate-700 rounded-xl text-left transition min-h-[76px]"
                >
                  <Icon className={`w-4 h-4 ${ac.color} mb-1`} />
                  <p className="text-xs font-bold text-white">{ac.titulo}</p>
                  <p className="text-[10px] text-slate-400">{ac.sub}</p>
                </button>
              );
            })}
          </div>
        </div>
      </div>

      {/* Libro Diario */}
      <div className="bg-slate-900 border border-slate-800 rounded-2xl p-4 space-y-3 min-w-0">
        <h3 className="font-bold text-sm text-white">Libro Diario Reciente</h3>
        {movimientos.length === 0 ? (
          <p className="text-xs text-slate-400 py-4 text-center">
            Aún no hay transacciones registradas.
          </p>
        ) : (
          <div className="space-y-2">
            {movimientos.slice(0, 20).map((m) => (
              <div
                key={m.id}
                className="bg-slate-950/60 border border-slate-800 rounded-xl p-3 flex flex-col sm:flex-row sm:items-center justify-between gap-2 text-xs"
              >
                <div className="min-w-0 space-y-0.5">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span className="font-mono text-[10px] px-1.5 py-0.5 rounded bg-slate-800 text-slate-300">
                      {m.tipo_movimiento}
                    </span>
                    <span className="text-[11px] text-slate-400">
                      {new Date(m.fecha).toLocaleDateString("es-VE")}
                    </span>
                  </div>
                  <p className="text-slate-200 font-medium break-words">{m.concepto}</p>
                </div>
                <div className="flex items-center gap-3 shrink-0 font-mono text-xs">
                  <span className="font-bold text-white">
                    {m.moneda_operacion === "VES"
                      ? formatBs(m.monto_moneda_cuenta)
                      : formatUsd(m.monto_moneda_cuenta)}
                  </span>
                  {m.impacto_capital !== 0 && (
                    <span className={m.impacto_capital > 0 ? "text-blue-400" : "text-rose-400"}>
                      Cap {m.impacto_capital > 0 ? "+" : ""}
                      {formatUsd(m.impacto_capital)}
                    </span>
                  )}
                  {m.impacto_ganancia !== 0 && (
                    <span className={m.impacto_ganancia > 0 ? "text-emerald-400" : "text-rose-400"}>
                      Gan {m.impacto_ganancia > 0 ? "+" : ""}
                      {formatUsd(m.impacto_ganancia)}
                    </span>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      <ModalMovimientoTesoreria
        isOpen={Boolean(tipoModal)}
        onClose={() => setTipoModal(null)}
        tipoMovimiento={tipoModal}
        cuentas={balance?.cuentas || []}
        tasaUsdBcv={balance?.tasa_usd_bcv || 1}
        onConfirm={handleConfirm}
        loading={loading}
      />
    </div>
  );
}
