import React, { useMemo, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  FileText,
  Home,
  Pencil,
  Phone,
  Plus,
  RotateCcw,
  Search,
  UserCheck,
  UserPlus,
  Users,
  X
} from "lucide-react";
import ModalReciboWhatsApp from "./ModalReciboWhatsApp";
import ModalCobrarCuenta from "./ModalCobrarCuenta";
import { apiRequest, formatBs, formatUsd } from "../api";

const MESES_ABREV = ["ENE", "FEB", "MAR", "ABR", "MAY", "JUN", "JUL", "AGO", "SEP", "OCT", "NOV", "DIC"];

function formatFechaCorta(isoDate) {
  if (!isoDate) return "";
  const dt = new Date(isoDate);
  if (Number.isNaN(dt.getTime())) return "";
  const day = String(dt.getDate()).padStart(2, "0");
  const mon = MESES_ABREV[dt.getMonth()] || "";
  return `${day} ${mon}`;
}

export default function TabFiadosVecinos({
  fiados,
  vecinos = [],
  cuentas,
  pagosMoviles,
  tasaUsdBcv,
  onPagarFiado,
  onAnularFiado,
  onCrearVecino,
  onEditarVecino,
  onGoToPOS,
  loading
}) {
  const [subTab, setSubTab] = useState("cuentas"); // 'cuentas' | 'vecinos'
  const [cuentaACobrar, setCuentaACobrar] = useState(null);
  const [cuentaAAnular, setCuentaAAnular] = useState(null);
  const [facturaData, setFacturaData] = useState(null);
  const [facturaPmId, setFacturaPmId] = useState(null);

  // Directorio de vecinos
  const [busquedaVecino, setBusquedaVecino] = useState("");
  const [nuevoVecinoOpen, setNuevoVecinoOpen] = useState(false);
  const [formNuevoVecino, setFormNuevoVecino] = useState({
    nombre: "",
    telefono: "",
    casa_apto: "",
    notas: ""
  });
  const [vecinoAEditar, setVecinoAEditar] = useState(null);
  const [formEditarVecino, setFormEditarVecino] = useState({
    nombre: "",
    telefono: "",
    casa_apto: "",
    notas: ""
  });

  const abrirFactura = async (cuenta, pmId = null) => {
    const defaultPm = pagosMoviles.find((p) => p.es_predeterminado) || pagosMoviles[0];
    const effectivePmId = pmId ?? (defaultPm ? defaultPm.id : null);
    const query = effectivePmId ? `?id_pago_movil=${effectivePmId}` : "";
    const resp = await apiRequest(`/api/admin/fiados/${cuenta.id}/factura${query}`);
    setFacturaData({ ...resp, id_cuenta_vecino: cuenta.id, cuentaRef: cuenta });
    setFacturaPmId(effectivePmId);
  };

  const abrirEditarVecino = (v) => {
    setVecinoAEditar(v);
    setFormEditarVecino({
      nombre: v.nombre || "",
      telefono: v.telefono || "",
      casa_apto: v.casa_apto || "",
      notas: v.notas || ""
    });
  };

  const handleSubmitNuevoVecino = async (e) => {
    e.preventDefault();
    const ok = await onCrearVecino({
      nombre: formNuevoVecino.nombre,
      telefono: formNuevoVecino.telefono || null,
      casa_apto: formNuevoVecino.casa_apto || null,
      notas: formNuevoVecino.notas || null
    });
    if (ok) {
      setFormNuevoVecino({ nombre: "", telefono: "", casa_apto: "", notas: "" });
      setNuevoVecinoOpen(false);
    }
  };

  const handleSubmitEditarVecino = async (e) => {
    e.preventDefault();
    if (!vecinoAEditar) return;
    const ok = await onEditarVecino(vecinoAEditar.id, {
      nombre: formEditarVecino.nombre,
      telefono: formEditarVecino.telefono,
      casa_apto: formEditarVecino.casa_apto,
      notas: formEditarVecino.notas
    });
    if (ok) setVecinoAEditar(null);
  };

  const deudaPorVecino = useMemo(() => {
    const map = {};
    fiados.forEach((f) => {
      if (!f.es_cliente_eventual) {
        map[f.id_vecino] = (map[f.id_vecino] || 0) + Number(f.saldo_pendiente_usd || 0);
      }
    });
    return map;
  }, [fiados]);

  const vecinosFiltrados = useMemo(() => {
    const q = busquedaVecino.trim().toLowerCase();
    if (!q) return vecinos;
    return vecinos.filter((v) =>
      [v.nombre, v.casa_apto, v.telefono, v.notas]
        .filter(Boolean)
        .some((field) => String(field).toLowerCase().includes(q))
    );
  }, [vecinos, busquedaVecino]);

  const totalPorCobrarUsd = fiados.reduce((acc, c) => acc + Number(c.saldo_pendiente_usd), 0);

  return (
    <div className="space-y-4 min-w-0">
      {/* Sub-pestañas: Por Cobrar | Directorio de Vecinos */}
      <div className="grid grid-cols-2 gap-2">
        <button
          type="button"
          onClick={() => setSubTab("cuentas")}
          className={`py-2.5 px-3 rounded-xl text-xs font-bold border min-h-[44px] flex items-center justify-center gap-1.5 ${
            subTab === "cuentas"
              ? "bg-amber-600 border-amber-500 text-white"
              : "bg-slate-900 border-slate-800 text-slate-300"
          }`}
        >
          <FileText className="w-4 h-4" />
          <span>Por Cobrar ({fiados.length})</span>
        </button>
        <button
          type="button"
          onClick={() => setSubTab("vecinos")}
          className={`py-2.5 px-3 rounded-xl text-xs font-bold border min-h-[44px] flex items-center justify-center gap-1.5 ${
            subTab === "vecinos"
              ? "bg-indigo-600 border-indigo-500 text-white"
              : "bg-slate-900 border-slate-800 text-slate-300"
          }`}
        >
          <Users className="w-4 h-4" />
          <span>Vecinos ({vecinos.length})</span>
        </button>
      </div>

      {/* SUBTAB 1: CUENTAS POR COBRAR */}
      {subTab === "cuentas" && (
        <div className="space-y-4">
          <div className="bg-slate-900 border border-slate-800 rounded-2xl p-4 flex flex-wrap items-center justify-between gap-3">
            <div>
              <h3 className="font-bold text-sm text-white">Por Cobrar / Fiados</h3>
              <p className="text-xs text-slate-400">
                Cuentas abiertas en USD — convertidas automáticamente a Bs. a tasa BCV del día (
                {Number(tasaUsdBcv).toFixed(2)})
              </p>
            </div>
            <div className="text-right">
              <span className="text-xs text-slate-400 block">Total por cobrar</span>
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
                Cuando generes una factura en la pestaña Facturar y quede pendiente de pago, aparecerá aquí.
              </p>
            </div>
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              {fiados.map((cuenta) => {
                const sinAbonos =
                  Number(cuenta.capital_recuperado_usd || 0) === 0 &&
                  Math.abs(Number(cuenta.subtotal_usd) - Number(cuenta.saldo_pendiente_usd)) < 0.01;
                return (
                  <div
                    key={cuenta.id}
                    className="bg-slate-900 border border-slate-800 rounded-2xl p-4 flex flex-col justify-between space-y-3 min-w-0"
                  >
                    <div className="space-y-2.5">
                      <div className="flex items-start justify-between gap-2">
                        <div className="min-w-0">
                          <div className="flex flex-wrap items-center gap-1.5">
                            <h4 className="font-bold text-base text-white break-words">
                              {cuenta.vecino_nombre}
                            </h4>
                            {cuenta.es_cliente_eventual && (
                              <span className="text-[10px] font-bold bg-sky-500/15 border border-sky-500/30 text-sky-300 px-1.5 py-0.5 rounded-md">
                                Venta rápida
                              </span>
                            )}
                          </div>
                          {cuenta.vecino_casa_apto && (
                            <p className="text-xs text-slate-400">{cuenta.vecino_casa_apto}</p>
                          )}
                        </div>
                        <div className="flex items-start gap-2 shrink-0">
                          <div className="text-right">
                            <p className="text-base font-black font-mono text-amber-300">
                              {formatUsd(cuenta.saldo_pendiente_usd)}
                            </p>
                            <p className="text-xs font-mono text-emerald-400">
                              {formatBs(cuenta.saldo_pendiente_ves_hoy)}
                            </p>
                          </div>
                          {sinAbonos && onAnularFiado && (
                            <button
                              type="button"
                              onClick={() => setCuentaAAnular(cuenta)}
                              className="w-9 h-9 rounded-lg bg-slate-800 hover:bg-rose-600/30 border border-slate-700 text-slate-400 hover:text-rose-300 flex items-center justify-center shrink-0"
                              title="Anular factura y devolver stock al inventario"
                              aria-label="Anular factura"
                            >
                              <RotateCcw className="w-3.5 h-3.5" />
                            </button>
                          )}
                        </div>
                      </div>

                      <div className="bg-slate-950/70 border border-slate-800 rounded-xl p-2.5 space-y-2 max-h-52 overflow-y-auto text-xs">
                        {cuenta.detalles.map((d) => (
                          <div key={d.id} className="flex items-start justify-between gap-2 text-slate-200">
                            <div className="min-w-0 break-words leading-snug">
                              <span className="text-[10px] text-slate-400 font-mono mr-1.5">
                                [{formatFechaCorta(d.fecha_consumo)}]
                              </span>
                              <span>
                                {d.id_sabor_variante == null
                                  ? d.descripcion_item
                                  : `${d.cantidad}x ${d.descripcion_item}`}
                              </span>
                            </div>
                            <span className="font-mono shrink-0 text-white font-semibold">
                              {formatUsd(d.subtotal_usd)}
                            </span>
                          </div>
                        ))}
                      </div>
                    </div>

                    <div className={`grid ${cuenta.es_cliente_eventual ? "grid-cols-2" : "grid-cols-3"} gap-2 pt-1`}>
                      {!cuenta.es_cliente_eventual && (
                        <button
                          type="button"
                          onClick={() => onGoToPOS(cuenta.id_vecino)}
                          className="bg-slate-800 hover:bg-slate-700 border border-slate-700 text-slate-200 py-2.5 px-2 rounded-xl text-xs font-semibold flex items-center justify-center gap-1 min-h-[44px]"
                        >
                          <Plus className="w-3.5 h-3.5" /> Sumar
                        </button>
                      )}
                      <button
                        type="button"
                        onClick={() => abrirFactura(cuenta)}
                        className="bg-indigo-600/20 hover:bg-indigo-600/30 border border-indigo-500/40 text-indigo-200 py-2.5 px-2 rounded-xl text-xs font-semibold flex items-center justify-center gap-1 min-h-[44px]"
                      >
                        <FileText className="w-3.5 h-3.5" /> Factura
                      </button>
                      <button
                        type="button"
                        onClick={() => setCuentaACobrar(cuenta)}
                        className="bg-emerald-600 hover:bg-emerald-500 text-white py-2.5 px-2 rounded-xl text-xs font-bold flex items-center justify-center gap-1 min-h-[44px]"
                      >
                        <CheckCircle2 className="w-3.5 h-3.5" /> Cobrar
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      )}

      {/* SUBTAB 2: DIRECTORIO DE VECINOS */}
      {subTab === "vecinos" && (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 className="font-bold text-sm text-white">Directorio de Vecinos</h3>
              <p className="text-xs text-slate-400">
                Edita nombres, teléfonos, apartamentos o notas cuando cambien.
              </p>
            </div>
            <button
              type="button"
              onClick={() => setNuevoVecinoOpen(true)}
              className="bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-bold px-3 py-2 rounded-xl flex items-center gap-1.5 min-h-[42px]"
            >
              <UserPlus className="w-4 h-4" /> Nuevo Vecino
            </button>
          </div>

          <div className="relative">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
            <input
              type="text"
              value={busquedaVecino}
              onChange={(e) => setBusquedaVecino(e.target.value)}
              placeholder="Buscar vecino por nombre, apartamento o teléfono..."
              className="w-full bg-slate-900 border border-slate-800 focus:border-indigo-500 focus:outline-none rounded-xl pl-9 pr-10 py-2.5 text-xs text-white min-h-[44px]"
            />
            {busquedaVecino && (
              <button
                type="button"
                onClick={() => setBusquedaVecino("")}
                className="absolute right-2 top-1/2 -translate-y-1/2 text-slate-400 hover:text-white p-1.5"
              >
                <X className="w-4 h-4" />
              </button>
            )}
          </div>

          {vecinosFiltrados.length === 0 ? (
            <div className="bg-slate-900 border border-slate-800 rounded-2xl p-8 text-center text-xs text-slate-400">
              {vecinos.length === 0
                ? "Aún no tienes vecinos guardados."
                : "Ningún vecino coincide con tu búsqueda."}
            </div>
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              {vecinosFiltrados.map((v) => {
                const deuda = deudaPorVecino[v.id] || 0;
                return (
                  <div
                    key={v.id}
                    className="bg-slate-900 border border-slate-800 rounded-2xl p-4 flex items-start justify-between gap-3 text-xs min-w-0"
                  >
                    <div className="space-y-1.5 min-w-0">
                      <div className="flex flex-wrap items-center gap-2">
                        <h4 className="font-bold text-sm text-white break-words">{v.nombre}</h4>
                        {deuda > 0 && (
                          <span className="text-[10px] font-mono font-bold bg-amber-500/15 border border-amber-500/30 text-amber-300 px-2 py-0.5 rounded-full">
                            Debe {formatUsd(deuda)}
                          </span>
                        )}
                      </div>
                      <div className="flex flex-wrap gap-x-3 gap-y-1 text-slate-400">
                        <span className="flex items-center gap-1">
                          <Home className="w-3.5 h-3.5 text-slate-500 shrink-0" />
                          {v.casa_apto || "Sin apto/casa"}
                        </span>
                        <span className="flex items-center gap-1 font-mono">
                          <Phone className="w-3.5 h-3.5 text-slate-500 shrink-0" />
                          {v.telefono || "Sin teléfono"}
                        </span>
                      </div>
                      {v.notas && <p className="text-[11px] text-slate-400 break-words">{v.notas}</p>}
                    </div>

                    <button
                      type="button"
                      onClick={() => abrirEditarVecino(v)}
                      className="w-10 h-10 rounded-xl bg-slate-800 hover:bg-slate-700 border border-slate-700 text-slate-200 flex items-center justify-center shrink-0"
                      title={`Editar datos de ${v.nombre}`}
                      aria-label={`Editar ${v.nombre}`}
                    >
                      <Pencil className="w-4 h-4" />
                    </button>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      )}

      {/* Modal Nuevo Vecino */}
      {nuevoVecinoOpen && (
        <div className="fixed inset-0 bg-black/80 backdrop-blur-sm z-50 flex items-center justify-center p-4">
          <div className="bg-slate-900 border border-slate-800 rounded-2xl max-w-md w-full max-h-[85vh] overflow-y-auto p-5 space-y-4">
            <div className="flex justify-between items-center border-b border-slate-800 pb-3">
              <h3 className="font-bold text-white text-sm">Registrar Nuevo Vecino</h3>
              <button
                type="button"
                onClick={() => setNuevoVecinoOpen(false)}
                className="text-slate-400 hover:text-white p-1.5 min-w-[40px] min-h-[40px] flex items-center justify-center rounded-lg"
              >
                <X className="w-5 h-5" />
              </button>
            </div>
            <form onSubmit={handleSubmitNuevoVecino} className="space-y-3 text-xs">
              <div>
                <label className="block text-slate-400 mb-1">Nombre completo *</label>
                <input
                  type="text"
                  required
                  placeholder="Ej: María Pérez"
                  value={formNuevoVecino.nombre}
                  onChange={(e) => setFormNuevoVecino({ ...formNuevoVecino, nombre: e.target.value })}
                  className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-white min-h-[44px]"
                />
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                <div>
                  <label className="block text-slate-400 mb-1">Teléfono WhatsApp</label>
                  <input
                    type="text"
                    placeholder="Ej: +584141234567"
                    value={formNuevoVecino.telefono}
                    onChange={(e) => setFormNuevoVecino({ ...formNuevoVecino, telefono: e.target.value })}
                    className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-white min-h-[44px]"
                  />
                </div>
                <div>
                  <label className="block text-slate-400 mb-1">Casa / Apartamento</label>
                  <input
                    type="text"
                    placeholder="Ej: Piso 3, Apto 3-B"
                    value={formNuevoVecino.casa_apto}
                    onChange={(e) => setFormNuevoVecino({ ...formNuevoVecino, casa_apto: e.target.value })}
                    className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-white min-h-[44px]"
                  />
                </div>
              </div>
              <div>
                <label className="block text-slate-400 mb-1">Notas (opcional)</label>
                <textarea
                  rows={2}
                  placeholder="Ej: Prefiere pago móvil / entrega en puerta"
                  value={formNuevoVecino.notas}
                  onChange={(e) => setFormNuevoVecino({ ...formNuevoVecino, notas: e.target.value })}
                  className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-white"
                />
              </div>
              <button
                type="submit"
                disabled={loading}
                className="w-full bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-white font-bold py-3 rounded-xl min-h-[44px]"
              >
                Guardar Vecino
              </button>
            </form>
          </div>
        </div>
      )}

      {/* Modal Editar Vecino */}
      {vecinoAEditar && (
        <div className="fixed inset-0 bg-black/80 backdrop-blur-sm z-50 flex items-center justify-center p-4">
          <div className="bg-slate-900 border border-slate-800 rounded-2xl max-w-md w-full max-h-[85vh] overflow-y-auto p-5 space-y-4">
            <div className="flex justify-between items-center border-b border-slate-800 pb-3">
              <h3 className="font-bold text-white text-sm">Editar Datos del Vecino</h3>
              <button
                type="button"
                onClick={() => setVecinoAEditar(null)}
                className="text-slate-400 hover:text-white p-1.5 min-w-[40px] min-h-[40px] flex items-center justify-center rounded-lg"
              >
                <X className="w-5 h-5" />
              </button>
            </div>
            <form onSubmit={handleSubmitEditarVecino} className="space-y-3 text-xs">
              <div>
                <label className="block text-slate-400 mb-1">Nombre completo *</label>
                <input
                  type="text"
                  required
                  value={formEditarVecino.nombre}
                  onChange={(e) => setFormEditarVecino({ ...formEditarVecino, nombre: e.target.value })}
                  className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-white min-h-[44px]"
                />
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                <div>
                  <label className="block text-slate-400 mb-1">Teléfono WhatsApp</label>
                  <input
                    type="text"
                    placeholder="Ej: +584141234567"
                    value={formEditarVecino.telefono}
                    onChange={(e) => setFormEditarVecino({ ...formEditarVecino, telefono: e.target.value })}
                    className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-white min-h-[44px]"
                  />
                </div>
                <div>
                  <label className="block text-slate-400 mb-1">Casa / Apartamento</label>
                  <input
                    type="text"
                    placeholder="Ej: Piso 3, Apto 3-B"
                    value={formEditarVecino.casa_apto}
                    onChange={(e) => setFormEditarVecino({ ...formEditarVecino, casa_apto: e.target.value })}
                    className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-white min-h-[44px]"
                  />
                </div>
              </div>
              <div>
                <label className="block text-slate-400 mb-1">Notas (opcional)</label>
                <textarea
                  rows={2}
                  value={formEditarVecino.notas}
                  onChange={(e) => setFormEditarVecino({ ...formEditarVecino, notas: e.target.value })}
                  className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-white"
                />
              </div>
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

      {/* Modal Confirmar Anulación de Factura Abierta */}
      {cuentaAAnular && (
        <div className="fixed inset-0 bg-black/80 backdrop-blur-sm z-50 flex items-center justify-center p-4">
          <div className="bg-slate-900 border border-rose-500/40 rounded-2xl max-w-sm w-full p-5 space-y-4">
            <div className="flex items-start gap-3">
              <div className="w-10 h-10 rounded-xl bg-rose-500/15 border border-rose-500/30 text-rose-400 flex items-center justify-center shrink-0">
                <AlertTriangle className="w-5 h-5" />
              </div>
              <div className="space-y-1">
                <h3 className="font-bold text-white text-sm">¿Anular esta cuenta abierta?</h3>
                <p className="text-xs text-slate-200 font-semibold">
                  {cuentaAAnular.vecino_nombre} — {formatUsd(cuentaAAnular.saldo_pendiente_usd)}
                </p>
                <p className="text-[11px] text-slate-400 leading-relaxed">
                  Se eliminará la factura pendiente y todas las unidades volverán automáticamente al inventario.
                </p>
              </div>
            </div>
            <div className="grid grid-cols-2 gap-2.5">
              <button
                type="button"
                onClick={() => setCuentaAAnular(null)}
                className="bg-slate-800 hover:bg-slate-700 border border-slate-700 text-slate-200 font-bold py-2.5 rounded-xl text-xs min-h-[44px]"
              >
                Cancelar
              </button>
              <button
                type="button"
                disabled={loading}
                onClick={async () => {
                  const ok = await onAnularFiado(cuentaAAnular.id);
                  if (ok) setCuentaAAnular(null);
                }}
                className="bg-rose-600 hover:bg-rose-500 disabled:opacity-50 text-white font-bold py-2.5 rounded-xl text-xs min-h-[44px]"
              >
                Sí, anular
              </button>
            </div>
          </div>
        </div>
      )}

      <ModalCobrarCuenta
        cuenta={cuentaACobrar}
        cuentas={cuentas}
        tasaUsdBcv={tasaUsdBcv}
        loading={loading}
        onClose={() => setCuentaACobrar(null)}
        onConfirmPago={onPagarFiado}
      />

      <ModalReciboWhatsApp
        isOpen={Boolean(facturaData)}
        onClose={() => setFacturaData(null)}
        titulo={facturaData?.titulo}
        mensaje={facturaData?.mensaje || ""}
        telefonoDestino={facturaData?.telefono_destino}
        pagosMoviles={pagosMoviles}
        selectedPmId={facturaPmId}
        onChangePagoMovil={(pmId) => abrirFactura(facturaData.cuentaRef, pmId)}
        onRegistrarPagoAhora={
          facturaData?.cuentaRef
            ? () => {
                const target = facturaData.cuentaRef;
                setFacturaData(null);
                setCuentaACobrar(target);
              }
            : null
        }
      />
    </div>
  );
}
