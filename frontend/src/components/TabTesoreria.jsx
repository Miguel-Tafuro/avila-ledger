import React, { useCallback, useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  ArrowRightLeft,
  Calendar,
  ChevronLeft,
  ChevronRight,
  Landmark,
  MinusCircle,
  Package,
  PlusCircle,
  RotateCcw,
  Search,
  Tag,
  TrendingUp,
  Users,
  X
} from "lucide-react";
import DonutCapitalGanancia from "./DonutCapitalGanancia";
import ModalMovimientoTesoreria from "./ModalMovimientoTesoreria";
import { apiRequest, formatBs, formatUsd } from "../api";

const PERIODOS_RAPIDOS = [
  { id: "todo", label: "Todo" },
  { id: "hoy", label: "Hoy" },
  { id: "semana", label: "7 días" },
  { id: "mes", label: "Este mes" },
  { id: "ultimo_mes", label: "Últimos 30d" },
  { id: "mes_anterior", label: "Mes anterior" },
  { id: "trimestre", label: "Trimestral" },
  { id: "anio", label: "Anual" }
];

const TIPO_LABELS = {
  pago_fiado: { label: "Cobro", cls: "bg-emerald-500/15 text-emerald-300 border-emerald-500/30" },
  compra_inventario: { label: "Compra lote", cls: "bg-indigo-500/15 text-indigo-300 border-indigo-500/30" },
  consumo_propio: { label: "Regalo / Propio", cls: "bg-pink-500/15 text-pink-300 border-pink-500/30" },
  inyeccion_capital: { label: "Ingreso cap.", cls: "bg-blue-500/15 text-blue-300 border-blue-500/30" },
  inyeccion_ganancia: { label: "Ingreso gan.", cls: "bg-teal-500/15 text-teal-300 border-teal-500/30" },
  retiro_capital: { label: "Retiro cap.", cls: "bg-rose-500/15 text-rose-300 border-rose-500/30" },
  retiro_ganancia: { label: "Retiro gan.", cls: "bg-amber-500/15 text-amber-300 border-amber-500/30" },
  reinversion_ganancia: { label: "Reinversión", cls: "bg-sky-500/15 text-sky-300 border-sky-500/30" },
  capital_a_ganancia: { label: "Cap. → Gan.", cls: "bg-cyan-500/15 text-cyan-300 border-cyan-500/30" },
  gasto_operativo: { label: "Gasto", cls: "bg-orange-500/15 text-orange-300 border-orange-500/30" },
  transferencia_cuentas: { label: "Transferencia", cls: "bg-purple-500/15 text-purple-300 border-purple-500/30" }
};

export default function TabTesoreria({
  balance,
  ledgerRefreshKey,
  onCrearMovimiento,
  onRevertirMovimiento,
  loading
}) {
  const [tipoModal, setTipoModal] = useState(null);
  const [rollbackTarget, setRollbackTarget] = useState(null);

  // Estado del Libro Diario paginado + lupa + etiquetas + calendario
  const [searchOpen, setSearchOpen] = useState(false);
  const [tagsOpen, setTagsOpen] = useState(false);
  const [calendarOpen, setCalendarOpen] = useState(false);
  const [searchInput, setSearchInput] = useState("");
  const [debouncedQ, setDebouncedQ] = useState("");
  const [periodo, setPeriodo] = useState("todo");
  const [fechaDesde, setFechaDesde] = useState("");
  const [fechaHasta, setFechaHasta] = useState("");
  const [tiposSeleccionados, setTiposSeleccionados] = useState([]);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);

  const [ledgerData, setLedgerData] = useState({
    items: [],
    total: 0,
    page: 1,
    page_size: 10,
    total_pages: 1,
    resumen_capital_usd: 0,
    resumen_ganancia_usd: 0
  });
  const [loadingLedger, setLoadingLedger] = useState(false);
  const searchInputRef = useRef(null);

  // Debounce de búsqueda
  useEffect(() => {
    const timer = setTimeout(() => {
      setDebouncedQ(searchInput.trim());
      setPage(1);
    }, 250);
    return () => clearTimeout(timer);
  }, [searchInput]);

  useEffect(() => {
    if (searchOpen) {
      setTimeout(() => searchInputRef.current?.focus(), 50);
    }
  }, [searchOpen]);

  const fetchLedger = useCallback(async () => {
    setLoadingLedger(true);
    try {
      const params = new URLSearchParams({
        page: String(page),
        page_size: String(pageSize),
        periodo
      });
      if (debouncedQ) params.set("q", debouncedQ);
      if (fechaDesde) params.set("fecha_desde", fechaDesde);
      if (fechaHasta) params.set("fecha_hasta", fechaHasta);
      if (tiposSeleccionados.length > 0) params.set("tipo_movimiento", tiposSeleccionados.join(","));

      const resp = await apiRequest(`/api/admin/tesoreria/movimientos/paginado?${params.toString()}`);
      setLedgerData(resp);
    } catch {
      // Mantiene última vista válida si hay error de red transitorio
    } finally {
      setLoadingLedger(false);
    }
  }, [page, pageSize, periodo, debouncedQ, fechaDesde, fechaHasta, tiposSeleccionados]);

  useEffect(() => {
    fetchLedger();
  }, [fetchLedger, ledgerRefreshKey]);

  const handleConfirm = async (payload) => {
    const ok = await onCrearMovimiento(payload);
    if (ok) {
      setTipoModal(null);
      setPage(1);
    }
  };

  const handleSelectPeriodo = (pid) => {
    setPeriodo(pid);
    setFechaDesde("");
    setFechaHasta("");
    setPage(1);
  };

  const handleChangeFechaDesde = (val) => {
    setFechaDesde(val);
    setPeriodo(val || fechaHasta ? "personalizado" : "todo");
    setPage(1);
  };

  const handleChangeFechaHasta = (val) => {
    setFechaHasta(val);
    setPeriodo(fechaDesde || val ? "personalizado" : "todo");
    setPage(1);
  };

  const toggleTipoEtiqueta = (tipoKey) => {
    setTiposSeleccionados((prev) =>
      prev.includes(tipoKey) ? prev.filter((t) => t !== tipoKey) : [...prev, tipoKey]
    );
    setPage(1);
  };

  const limpiarFiltros = () => {
    setSearchInput("");
    setDebouncedQ("");
    setPeriodo("todo");
    setFechaDesde("");
    setFechaHasta("");
    setTiposSeleccionados([]);
    setPage(1);
  };

  const hayFiltroFecha = periodo !== "todo" || Boolean(fechaDesde) || Boolean(fechaHasta);
  const hayFiltroEtiquetas = tiposSeleccionados.length > 0;
  const hayFiltroActivo = Boolean(debouncedQ) || hayFiltroFecha || hayFiltroEtiquetas;

  const etiquetaPeriodoActual = () => {
    if (fechaDesde && fechaHasta && fechaDesde !== fechaHasta) return `${fechaDesde} → ${fechaHasta}`;
    if (fechaDesde || fechaHasta) return `Día ${fechaDesde || fechaHasta}`;
    return PERIODOS_RAPIDOS.find((p) => p.id === periodo)?.label || "Todo";
  };

  const rangoDesdeIdx = ledgerData.total === 0 ? 0 : (ledgerData.page - 1) * ledgerData.page_size + 1;
  const rangoHastaIdx = Math.min(ledgerData.total, ledgerData.page * ledgerData.page_size);

  const acciones = [
    {
      id: "inyeccion",
      titulo: "Inyección",
      sub: "Capital o Ganancia",
      icon: PlusCircle,
      color: "text-emerald-400"
    },
    {
      id: "retiro",
      titulo: "Retiro",
      sub: "Capital o Ganancia",
      icon: MinusCircle,
      color: "text-rose-400"
    },
    {
      id: "reinversion",
      titulo: "Reinversión",
      sub: "Ganancia ↔ Capital",
      icon: TrendingUp,
      color: "text-blue-400"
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
      color: "text-purple-400",
      spanMobile: true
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
                  className={`p-3 bg-slate-800 hover:bg-slate-700 border border-slate-700 rounded-xl text-left transition min-h-[76px] ${
                    ac.spanMobile ? "col-span-2 sm:col-span-1" : ""
                  }`}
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

      {/* Libro Diario Paginado + Lupa + Calendario */}
      <div className="bg-slate-900 border border-slate-800 rounded-2xl p-4 space-y-3 min-w-0">
        {/* Cabecera con Lupa, Calendario y Cantidad por página */}
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2 min-w-0">
            <h3 className="font-bold text-sm text-white">Libro Diario</h3>
            <span className="text-[11px] font-mono bg-slate-800 border border-slate-700 text-slate-300 px-2 py-0.5 rounded-lg">
              {ledgerData.total}
            </span>
          </div>

          <div className="flex items-center gap-1.5 shrink-0">
            <button
              type="button"
              onClick={() => setSearchOpen((prev) => !prev)}
              className={`min-w-[40px] min-h-[40px] px-2.5 rounded-xl border flex items-center justify-center gap-1.5 text-xs font-semibold transition ${
                searchOpen || debouncedQ
                  ? "bg-indigo-600/25 border-indigo-500 text-indigo-200"
                  : "bg-slate-800 hover:bg-slate-700 border-slate-700 text-slate-300"
              }`}
              title="Buscar por cliente, producto, monto o referencia"
              aria-label="Buscar en Libro Diario"
            >
              <Search className="w-4 h-4" />
              <span className="hidden sm:inline">Buscar</span>
            </button>

            <button
              type="button"
              onClick={() => setTagsOpen((prev) => !prev)}
              className={`min-w-[40px] min-h-[40px] px-2.5 rounded-xl border flex items-center justify-center gap-1.5 text-xs font-semibold transition ${
                tagsOpen || hayFiltroEtiquetas
                  ? "bg-amber-600/25 border-amber-500 text-amber-200"
                  : "bg-slate-800 hover:bg-slate-700 border-slate-700 text-slate-300"
              }`}
              title="Filtrar por etiquetas (Cobro, Retiro, Compra lote, etc.)"
              aria-label="Filtrar Libro Diario por etiquetas"
            >
              <Tag className="w-4 h-4" />
              <span className="hidden sm:inline">
                Etiquetas{hayFiltroEtiquetas ? ` (${tiposSeleccionados.length})` : ""}
              </span>
              {hayFiltroEtiquetas && (
                <span className="sm:hidden text-[10px] font-mono bg-amber-500/30 px-1.5 rounded">
                  {tiposSeleccionados.length}
                </span>
              )}
            </button>

            <button
              type="button"
              onClick={() => setCalendarOpen((prev) => !prev)}
              className={`min-w-[40px] min-h-[40px] px-2.5 rounded-xl border flex items-center justify-center gap-1.5 text-xs font-semibold transition ${
                calendarOpen || hayFiltroFecha
                  ? "bg-emerald-600/25 border-emerald-500 text-emerald-200"
                  : "bg-slate-800 hover:bg-slate-700 border-slate-700 text-slate-300"
              }`}
              title="Filtrar por período, día específico o rango de fechas"
              aria-label="Filtrar Libro Diario por fecha"
            >
              <Calendar className="w-4 h-4" />
              <span className="hidden sm:inline">Fechas</span>
            </button>

            <select
              value={pageSize}
              onChange={(e) => {
                setPageSize(Number(e.target.value));
                setPage(1);
              }}
              aria-label="Registros por página"
              className="bg-slate-800 border border-slate-700 rounded-xl px-2.5 py-2 text-xs font-semibold text-slate-200 min-h-[40px]"
            >
              <option value={10}>10 / pág</option>
              <option value={20}>20 / pág</option>
              <option value={50}>50 / pág</option>
              <option value={100}>100 / pág</option>
            </select>
          </div>
        </div>

        {/* Panel de Búsqueda (Lupa) */}
        {searchOpen && (
          <div className="relative">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
            <input
              ref={searchInputRef}
              type="text"
              value={searchInput}
              onChange={(e) => setSearchInput(e.target.value)}
              placeholder="Buscar cliente, producto, monto (ej: 1.60), ref o billetera..."
              className="w-full bg-slate-950 border border-slate-700 focus:border-indigo-500 focus:outline-none rounded-xl pl-9 pr-10 py-2.5 text-xs text-white min-h-[44px]"
            />
            {searchInput && (
              <button
                type="button"
                onClick={() => {
                  setSearchInput("");
                  setDebouncedQ("");
                  setPage(1);
                }}
                className="absolute right-2 top-1/2 -translate-y-1/2 text-slate-400 hover:text-white p-1.5"
                title="Limpiar búsqueda"
              >
                <X className="w-4 h-4" />
              </button>
            )}
          </div>
        )}

        {/* Panel de Filtro por Etiquetas (selección única o múltiple) */}
        {tagsOpen && (
          <div className="bg-slate-950/80 border border-slate-800 rounded-xl p-3 space-y-2 text-xs">
            <div className="flex items-center justify-between gap-2">
              <p className="text-[11px] font-semibold text-slate-400">
                Filtrar por etiquetas (puedes elegir una o varias)
              </p>
              {hayFiltroEtiquetas && (
                <button
                  type="button"
                  onClick={() => {
                    setTiposSeleccionados([]);
                    setPage(1);
                  }}
                  className="text-[11px] text-amber-300 hover:text-amber-200 font-semibold"
                >
                  Ver todas
                </button>
              )}
            </div>
            <div className="flex flex-wrap gap-1.5">
              <button
                type="button"
                onClick={() => {
                  setTiposSeleccionados([]);
                  setPage(1);
                }}
                className={`px-2.5 py-1.5 rounded-lg text-[11px] font-semibold border min-h-[34px] ${
                  !hayFiltroEtiquetas
                    ? "bg-white/15 border-white/40 text-white"
                    : "bg-slate-900 border-slate-700 text-slate-400 hover:bg-slate-800"
                }`}
              >
                Todas
              </button>
              {Object.entries(TIPO_LABELS).map(([key, info]) => {
                const selected = tiposSeleccionados.includes(key);
                return (
                  <button
                    key={key}
                    type="button"
                    onClick={() => toggleTipoEtiqueta(key)}
                    className={`px-2.5 py-1.5 rounded-lg text-[11px] font-semibold border min-h-[34px] transition ${
                      selected
                        ? `${info.cls} ring-1 ring-white/40`
                        : "bg-slate-900 border-slate-700 text-slate-300 hover:bg-slate-800"
                    }`}
                  >
                    {info.label}
                  </button>
                );
              })}
            </div>
          </div>
        )}

        {/* Panel de Calendario / Períodos / Rango */}
        {calendarOpen && (
          <div className="bg-slate-950/80 border border-slate-800 rounded-xl p-3 space-y-3 text-xs">
            <div className="space-y-1.5">
              <p className="text-[11px] font-semibold text-slate-400">Período rápido</p>
              <div className="flex flex-wrap gap-1.5">
                {PERIODOS_RAPIDOS.map((p) => {
                  const active = periodo === p.id && !fechaDesde && !fechaHasta;
                  return (
                    <button
                      key={p.id}
                      type="button"
                      onClick={() => handleSelectPeriodo(p.id)}
                      className={`px-2.5 py-1.5 rounded-lg text-[11px] font-semibold border min-h-[34px] ${
                        active
                          ? "bg-emerald-600/25 border-emerald-500 text-emerald-200"
                          : "bg-slate-900 border-slate-700 text-slate-300 hover:bg-slate-800"
                      }`}
                    >
                      {p.label}
                    </button>
                  );
                })}
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 pt-2 border-t border-slate-800">
              <div>
                <label className="block text-[11px] text-slate-400 mb-1">Día específico / Desde</label>
                <input
                  type="date"
                  value={fechaDesde}
                  onChange={(e) => handleChangeFechaDesde(e.target.value)}
                  className="w-full bg-slate-900 border border-slate-700 rounded-xl px-3 py-2 text-white text-xs min-h-[40px]"
                />
              </div>
              <div>
                <label className="block text-[11px] text-slate-400 mb-1">Hasta (vacío = solo 1 día)</label>
                <input
                  type="date"
                  value={fechaHasta}
                  onChange={(e) => handleChangeFechaHasta(e.target.value)}
                  className="w-full bg-slate-900 border border-slate-700 rounded-xl px-3 py-2 text-white text-xs min-h-[40px]"
                />
              </div>
            </div>
          </div>
        )}

        {/* Resumen de filtros activos */}
        {hayFiltroActivo && (
          <div className="bg-slate-950/70 border border-indigo-500/25 rounded-xl px-3 py-2 flex flex-wrap items-center justify-between gap-2 text-[11px]">
            <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-slate-300">
              {hayFiltroFecha && (
                <span>
                  Fechas: <strong className="text-white">{etiquetaPeriodoActual()}</strong>
                </span>
              )}
              {hayFiltroEtiquetas && (
                <span>
                  Etiquetas:{" "}
                  <strong className="text-amber-300">
                    {tiposSeleccionados.map((k) => TIPO_LABELS[k]?.label || k).join(", ")}
                  </strong>
                </span>
              )}
              {debouncedQ && (
                <span>
                  Búsqueda: <strong className="text-indigo-300">"{debouncedQ}"</strong>
                </span>
              )}
              <span className="font-mono text-blue-400">
                Cap {ledgerData.resumen_capital_usd >= 0 ? "+" : ""}
                {formatUsd(ledgerData.resumen_capital_usd)}
              </span>
              <span className="font-mono text-emerald-400">
                Gan {ledgerData.resumen_ganancia_usd >= 0 ? "+" : ""}
                {formatUsd(ledgerData.resumen_ganancia_usd)}
              </span>
            </div>
            <button
              type="button"
              onClick={limpiarFiltros}
              className="text-rose-300 hover:text-rose-200 font-semibold flex items-center gap-1"
            >
              <X className="w-3.5 h-3.5" /> Limpiar
            </button>
          </div>
        )}

        {/* Listado de transacciones */}
        {loadingLedger && ledgerData.items.length === 0 ? (
          <p className="text-xs text-slate-400 py-6 text-center">Cargando movimientos...</p>
        ) : ledgerData.items.length === 0 ? (
          <p className="text-xs text-slate-400 py-6 text-center border border-dashed border-slate-800 rounded-xl">
            {hayFiltroActivo
              ? "No hay movimientos que coincidan con tu búsqueda o filtro de fechas."
              : "Aún no hay transacciones registradas."}
          </p>
        ) : (
          <div className={`space-y-2 transition-opacity ${loadingLedger ? "opacity-60" : "opacity-100"}`}>
            {ledgerData.items.map((m) => {
              const badge = TIPO_LABELS[m.tipo_movimiento] || {
                label: m.tipo_movimiento,
                cls: "bg-slate-800 text-slate-300 border-slate-700"
              };
              return (
                <div
                  key={m.id}
                  className="bg-slate-950/60 border border-slate-800 rounded-xl p-3 flex flex-col sm:flex-row sm:items-center justify-between gap-2 text-xs"
                >
                  <div className="min-w-0 space-y-1">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <button
                        type="button"
                        onClick={() => toggleTipoEtiqueta(m.tipo_movimiento)}
                        title="Clic para filtrar por esta etiqueta"
                        className={`font-semibold text-[10px] px-2 py-0.5 rounded-md border hover:brightness-125 transition ${badge.cls}`}
                      >
                        {badge.label}
                      </button>
                      <span className="text-[11px] text-slate-400 font-mono">
                        {new Date(m.fecha).toLocaleDateString("es-VE", {
                          day: "2-digit",
                          month: "2-digit",
                          year: "2-digit"
                        })}{" "}
                        {new Date(m.fecha).toLocaleTimeString("es-VE", {
                          hour: "2-digit",
                          minute: "2-digit"
                        })}
                      </span>
                      {m.referencia_pago && (
                        <span className="text-[10px] font-mono bg-slate-800 text-slate-300 px-1.5 py-0.5 rounded">
                          Ref: {m.referencia_pago}
                        </span>
                      )}
                    </div>
                    <p className="text-slate-200 font-medium break-words">{m.concepto}</p>
                  </div>
                  <div className="flex flex-wrap items-center justify-between sm:justify-end gap-3 shrink-0 font-mono text-xs">
                    <div className="flex flex-wrap items-center gap-3">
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
                    <button
                      type="button"
                      onClick={() => setRollbackTarget(m)}
                      className="w-9 h-9 rounded-lg bg-slate-800 hover:bg-rose-600/30 border border-slate-700 text-slate-300 hover:text-rose-300 flex items-center justify-center shrink-0"
                      title="Deshacer / revertir esta operación (Rollback)"
                      aria-label="Revertir operación"
                    >
                      <RotateCcw className="w-3.5 h-3.5" />
                    </button>
                  </div>
                </div>
              );
            })}
          </div>
        )}

        {/* Controles de paginación */}
        {ledgerData.total > 0 && (
          <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-slate-800 text-xs">
            <span className="text-[11px] text-slate-400">
              Mostrando <strong className="text-slate-200 font-mono">{rangoDesdeIdx}–{rangoHastaIdx}</strong> de{" "}
              <strong className="text-slate-200 font-mono">{ledgerData.total}</strong>
            </span>

            <div className="flex items-center gap-1.5">
              <button
                type="button"
                disabled={ledgerData.page <= 1 || loadingLedger}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
                className="bg-slate-800 hover:bg-slate-700 disabled:opacity-40 border border-slate-700 text-slate-200 px-3 py-2 rounded-xl font-semibold flex items-center gap-1 min-h-[40px]"
              >
                <ChevronLeft className="w-4 h-4" />
                <span>Anterior</span>
              </button>
              <span className="font-mono text-[11px] text-slate-300 px-2">
                {ledgerData.page} / {ledgerData.total_pages}
              </span>
              <button
                type="button"
                disabled={ledgerData.page >= ledgerData.total_pages || loadingLedger}
                onClick={() => setPage((p) => Math.min(ledgerData.total_pages, p + 1))}
                className="bg-slate-800 hover:bg-slate-700 disabled:opacity-40 border border-slate-700 text-slate-200 px-3 py-2 rounded-xl font-semibold flex items-center gap-1 min-h-[40px]"
              >
                <span>Siguiente</span>
                <ChevronRight className="w-4 h-4" />
              </button>
            </div>
          </div>
        )}
      </div>

      <ModalMovimientoTesoreria
        isOpen={Boolean(tipoModal)}
        onClose={() => setTipoModal(null)}
        tipoMovimiento={tipoModal}
        cuentas={balance?.cuentas || []}
        tasaUsdBcv={balance?.tasa_usd_bcv || 1}
        capitalDisponibleUsd={balance?.capital_liquido_usd || 0}
        gananciaDisponibleUsd={balance?.ganancia_liquida_usd || 0}
        onConfirm={handleConfirm}
        loading={loading}
      />

      {/* Modal Confirmar Rollback / Revertir Movimiento */}
      {rollbackTarget && (
        <div className="fixed inset-0 bg-black/80 backdrop-blur-sm z-50 flex items-center justify-center p-4">
          <div className="bg-slate-900 border border-rose-500/40 rounded-2xl max-w-md w-full p-5 space-y-4">
            <div className="flex items-start gap-3">
              <div className="w-10 h-10 rounded-xl bg-rose-500/15 border border-rose-500/30 text-rose-400 flex items-center justify-center shrink-0">
                <AlertTriangle className="w-5 h-5" />
              </div>
              <div className="space-y-1 min-w-0">
                <h3 className="font-bold text-white text-sm">¿Deshacer (Rollback) esta operación?</h3>
                <p className="text-xs text-slate-200 font-semibold break-words">{rollbackTarget.concepto}</p>
                <p className="text-xs font-mono text-amber-300">
                  {rollbackTarget.moneda_operacion === "VES"
                    ? formatBs(rollbackTarget.monto_moneda_cuenta)
                    : formatUsd(rollbackTarget.monto_moneda_cuenta)}
                </p>
                <p className="text-[11px] text-slate-400 leading-relaxed pt-1">
                  {rollbackTarget.tipo_movimiento === "pago_fiado"
                    ? "Se descontará este pago de las billeteras (incluyendo todas las partes si fue pago mixto), se revertirá Capital/Ganancia y la factura volverá a quedar abierta en Por Cobrar."
                    : rollbackTarget.tipo_movimiento === "compra_inventario"
                    ? "Se devolverá el dinero a la billetera, se restaurará Capital/Ganancia y se restará del inventario el lote comprado."
                    : rollbackTarget.tipo_movimiento === "consumo_propio"
                    ? "Se devolverán las unidades al inventario y se revertirá el traspaso Ganancia → Capital."
                    : "Se restaurarán los saldos de las billeteras afectadas y los valores de Capital y Ganancia."}
                </p>
              </div>
            </div>

            <div className="grid grid-cols-2 gap-2.5">
              <button
                type="button"
                onClick={() => setRollbackTarget(null)}
                className="bg-slate-800 hover:bg-slate-700 border border-slate-700 text-slate-200 font-bold py-2.5 rounded-xl text-xs min-h-[44px]"
              >
                Cancelar
              </button>
              <button
                type="button"
                disabled={loading}
                onClick={async () => {
                  const ok = await onRevertirMovimiento(rollbackTarget.id);
                  if (ok) setRollbackTarget(null);
                }}
                className="bg-rose-600 hover:bg-rose-500 disabled:opacity-50 text-white font-bold py-2.5 rounded-xl text-xs flex items-center justify-center gap-1.5 min-h-[44px]"
              >
                <RotateCcw className="w-3.5 h-3.5" />
                <span>Sí, deshacer</span>
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
