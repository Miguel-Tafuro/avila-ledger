import React, { useCallback, useEffect, useState } from "react";
import { LogOut, Package, PieChart, Receipt, Users } from "lucide-react";
import LoginMagicLink from "./components/LoginMagicLink";
import RatesHeader from "./components/RatesHeader";
import TabTesoreria from "./components/TabTesoreria";
import TabFactureroPOS from "./components/TabFactureroPOS";
import TabFiadosVecinos from "./components/TabFiadosVecinos";
import TabInventarioWhatsApp from "./components/TabInventarioWhatsApp";
import { apiRequest } from "./api";

export default function App() {
  const [authChecked, setAuthChecked] = useState(false);
  const [session, setSession] = useState(null);
  const [activeTab, setActiveTab] = useState("tesoreria");
  const [preselectedVecinoId, setPreselectedVecinoId] = useState(null);
  const [loading, setLoading] = useState(false);
  const [syncingRates, setSyncingRates] = useState(false);
  const [toast, setToast] = useState(null);

  const [tasa, setTasa] = useState(null);
  const [balance, setBalance] = useState(null);
  const [ledgerRefreshKey, setLedgerRefreshKey] = useState(0);
  const [productos, setProductos] = useState([]);
  const [vecinos, setVecinos] = useState([]);
  const [fiados, setFiados] = useState([]);
  const [publicidad, setPublicidad] = useState(null);
  const [configWs, setConfigWs] = useState(null);
  const [pagosMoviles, setPagosMoviles] = useState([]);

  const notify = (msg, type = "ok") => {
    setToast({ msg, type });
    setTimeout(() => setToast(null), 3500);
  };

  const loadAll = useCallback(async () => {
    try {
      const [tRes, bRes, pRes, vRes, fRes, pubRes, cfgRes, pmRes] = await Promise.all([
        apiRequest("/api/admin/tasas/actual?auto_sync=true"),
        apiRequest("/api/admin/tesoreria/balance"),
        apiRequest("/api/admin/inventario/productos"),
        apiRequest("/api/admin/vecinos"),
        apiRequest("/api/admin/fiados?estado=abierta"),
        apiRequest("/api/admin/whatsapp/publicidad"),
        apiRequest("/api/admin/whatsapp/configuracion"),
        apiRequest("/api/admin/pagos-moviles")
      ]);
      setTasa(tRes);
      setBalance(bRes);
      setProductos(pRes);
      setVecinos(vRes);
      setFiados(fRes);
      setPublicidad(pubRes);
      setConfigWs(cfgRes);
      setPagosMoviles(pmRes);
      setLedgerRefreshKey((k) => k + 1);
    } catch (err) {
      if (err.status === 401) {
        setSession(null);
      } else {
        notify(err.message, "err");
      }
    }
  }, []);

  useEffect(() => {
    (async () => {
      try {
        const me = await apiRequest("/api/auth/me");
        setSession(me);
        if (new URLSearchParams(window.location.search).has("token")) {
          window.history.replaceState({}, document.title, window.location.pathname);
        }
      } catch {
        setSession(null);
      } finally {
        setAuthChecked(true);
      }
    })();
  }, []);

  useEffect(() => {
    if (session) {
      loadAll();
    }
  }, [session, loadAll]);

  const handleSyncRates = async () => {
    setSyncingRates(true);
    try {
      await apiRequest("/api/admin/tasas/sincronizar", { method: "POST" });
      await loadAll();
      notify("Tasas BCV / USDT actualizadas.");
    } catch (err) {
      notify(err.message, "err");
    } finally {
      setSyncingRates(false);
    }
  };

  const handleSaveManualRates = async (payload) => {
    setLoading(true);
    try {
      await apiRequest("/api/admin/tasas/manual", {
        method: "PUT",
        body: JSON.stringify(payload)
      });
      await loadAll();
      notify("Tasa manual guardada.");
      return true;
    } catch (err) {
      notify(err.message, "err");
      return false;
    } finally {
      setLoading(false);
    }
  };

  const runAction = async (fn, successMsg) => {
    setLoading(true);
    try {
      const res = await fn();
      await loadAll();
      const toastMsg = typeof successMsg === "function" ? successMsg(res) : successMsg;
      if (toastMsg) notify(toastMsg);
      return res ?? true;
    } catch (err) {
      notify(err.message, "err");
      return null;
    } finally {
      setLoading(false);
    }
  };

  const handleLogout = async () => {
    await apiRequest("/api/auth/logout", { method: "POST" });
    setSession(null);
  };

  if (!authChecked) {
    return (
      <div className="min-h-screen bg-slate-950 flex items-center justify-center text-slate-400 text-sm">
        Cargando Ávila Ledger...
      </div>
    );
  }

  if (!session) {
    return <LoginMagicLink onAuthenticated={(s) => setSession(s)} />;
  }

  const navItems = [
    { id: "tesoreria", label: "Tesorería", icon: PieChart },
    { id: "pos", label: "Facturar", icon: Receipt },
    { id: "fiados", label: `Fiados (${fiados.length})`, icon: Users },
    { id: "inventario", label: "Inventario", icon: Package }
  ];

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 pb-24 md:pb-10 overflow-x-hidden">
      <header className="sticky top-0 z-30 bg-slate-950/95 backdrop-blur-md border-b border-slate-800">
        <div className="max-w-5xl mx-auto px-4 py-3 space-y-2.5">
          <div className="flex items-center justify-between gap-2">
            <div className="min-w-0">
              <h1 className="text-base font-extrabold text-white tracking-tight truncate">
                Ávila Ledger <span className="text-emerald-400">• {session.negocio_nombre}</span>
              </h1>
            </div>

            <div className="hidden md:flex items-center gap-1.5">
              {navItems.map((item) => {
                const Icon = item.icon;
                return (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => setActiveTab(item.id)}
                    className={`px-3 py-2 rounded-xl text-xs font-bold flex items-center gap-1.5 min-h-[38px] ${
                      activeTab === item.id
                        ? "bg-indigo-600 text-white"
                        : "bg-slate-900 text-slate-300 hover:bg-slate-800 border border-slate-800"
                    }`}
                  >
                    <Icon className="w-4 h-4" />
                    <span>{item.label}</span>
                  </button>
                );
              })}
            </div>

            <button
              type="button"
              onClick={handleLogout}
              className="bg-slate-900 hover:bg-slate-800 border border-slate-800 text-slate-300 p-2 rounded-xl min-h-[38px] min-w-[38px] flex items-center justify-center"
              title="Cerrar sesión"
            >
              <LogOut className="w-4 h-4" />
            </button>
          </div>

          <RatesHeader
            tasa={tasa}
            onSync={handleSyncRates}
            onSaveManual={handleSaveManualRates}
            syncing={syncingRates}
          />
        </div>
      </header>

      {toast && (
        <div
          className={`fixed top-28 right-4 left-4 sm:left-auto sm:max-w-sm z-50 px-4 py-3 rounded-2xl border text-xs font-bold shadow-2xl ${
            toast.type === "err"
              ? "bg-rose-950/95 border-rose-500/50 text-rose-200"
              : "bg-emerald-950/95 border-emerald-500/50 text-emerald-200"
          }`}
        >
          {toast.msg}
        </div>
      )}

      <main className="max-w-5xl mx-auto px-4 py-5 min-w-0">
        {activeTab === "tesoreria" && (
          <TabTesoreria
            balance={balance}
            ledgerRefreshKey={ledgerRefreshKey}
            loading={loading}
            onCrearMovimiento={(payload) =>
              runAction(
                () =>
                  apiRequest("/api/admin/tesoreria/movimientos", {
                    method: "POST",
                    body: JSON.stringify(payload)
                  }),
                (res) => res?.message || "Operación contable registrada."
              )
            }
            onRevertirMovimiento={(idTx) =>
              runAction(
                () =>
                  apiRequest(`/api/admin/tesoreria/movimientos/${idTx}/revertir`, {
                    method: "POST"
                  }),
                (res) => res?.message || "Operación revertida."
              )
            }
          />
        )}

        {activeTab === "pos" && (
          <TabFactureroPOS
            productos={productos}
            cuentas={balance?.cuentas || []}
            vecinos={vecinos}
            pagosMoviles={pagosMoviles}
            tasaUsdBcv={tasa?.tasa_usd_bcv || 1}
            gananciaLiquidaUsd={balance?.ganancia_liquida_usd || 0}
            loading={loading}
            preselectedVecinoId={preselectedVecinoId}
            onClearPreselectedVecino={() => setPreselectedVecinoId(null)}
            onGenerarFactura={(payload) =>
              runAction(
                () =>
                  apiRequest("/api/admin/fiados/agregar", {
                    method: "POST",
                    body: JSON.stringify(payload)
                  }),
                "Factura generada y stock descontado."
              )
            }
            onRegistrarConsumoPropio={(payload) =>
              runAction(
                () =>
                  apiRequest("/api/admin/inventario/consumo-propio", {
                    method: "POST",
                    body: JSON.stringify(payload)
                  }),
                "Regalo / consumo registrado (Ganancia → Capital)."
              )
            }
            onCrearVecino={(payload) =>
              runAction(
                () =>
                  apiRequest("/api/admin/vecinos", {
                    method: "POST",
                    body: JSON.stringify(payload)
                  }),
                "Vecino registrado."
              )
            }
            onPagarFiado={(idCuenta, payload) =>
              runAction(
                () =>
                  apiRequest(`/api/admin/fiados/${idCuenta}/pagar`, {
                    method: "POST",
                    body: JSON.stringify(payload)
                  }),
                "Pago registrado en Libro Diario."
              )
            }
          />
        )}

        {activeTab === "fiados" && (
          <TabFiadosVecinos
            fiados={fiados}
            vecinos={vecinos}
            cuentas={balance?.cuentas || []}
            pagosMoviles={pagosMoviles}
            tasaUsdBcv={tasa?.tasa_usd_bcv || 1}
            loading={loading}
            onGoToPOS={(vecinoId) => {
              if (vecinoId) setPreselectedVecinoId(vecinoId);
              setActiveTab("pos");
            }}
            onPagarFiado={(idCuenta, payload) =>
              runAction(
                () =>
                  apiRequest(`/api/admin/fiados/${idCuenta}/pagar`, {
                    method: "POST",
                    body: JSON.stringify(payload)
                  }),
                "Pago registrado en Libro Diario."
              )
            }
            onAnularFiado={(idCuenta) =>
              runAction(
                () =>
                  apiRequest(`/api/admin/fiados/${idCuenta}/anular`, {
                    method: "DELETE"
                  }),
                (res) => res?.message || "Factura anulada y stock restaurado."
              )
            }
            onCrearVecino={(payload) =>
              runAction(
                () =>
                  apiRequest("/api/admin/vecinos", {
                    method: "POST",
                    body: JSON.stringify(payload)
                  }),
                "Vecino registrado."
              )
            }
            onEditarVecino={(idVecino, payload) =>
              runAction(
                () =>
                  apiRequest(`/api/admin/vecinos/${idVecino}`, {
                    method: "PUT",
                    body: JSON.stringify(payload)
                  }),
                "Datos del vecino actualizados."
              )
            }
          />
        )}

        {activeTab === "inventario" && (
          <TabInventarioWhatsApp
            productos={productos}
            cuentas={balance?.cuentas || []}
            tasaUsdBcv={tasa?.tasa_usd_bcv || 1}
            capitalDisponibleUsd={balance?.capital_liquido_usd || 0}
            gananciaDisponibleUsd={balance?.ganancia_liquida_usd || 0}
            publicidad={publicidad}
            configWs={configWs}
            pagosMoviles={pagosMoviles}
            loading={loading}
            onAjustarStock={(idSabor, delta) =>
              runAction(() =>
                apiRequest(`/api/admin/inventario/sabores/${idSabor}/stock`, {
                  method: "PATCH",
                  body: JSON.stringify({ delta })
                })
              )
            }
            onReponerStock={(payload) =>
              runAction(
                () =>
                  apiRequest("/api/admin/inventario/reponer", {
                    method: "POST",
                    body: JSON.stringify(payload)
                  }),
                "Compra / surtido aplicado."
              )
            }
            onCrearProducto={(payload) =>
              runAction(
                () =>
                  apiRequest("/api/admin/inventario/productos", {
                    method: "POST",
                    body: JSON.stringify(payload)
                  }),
                "Producto creado."
              )
            }
            onEditarProducto={(idProducto, payload) =>
              runAction(
                () =>
                  apiRequest(`/api/admin/inventario/productos/${idProducto}`, {
                    method: "PUT",
                    body: JSON.stringify(payload)
                  }),
                "Producto actualizado."
              )
            }
            onEliminarProducto={(idProducto) =>
              runAction(
                () => apiRequest(`/api/admin/inventario/productos/${idProducto}`, { method: "DELETE" }),
                "Producto eliminado del catálogo activo."
              )
            }
            onCrearSabor={(payload) =>
              runAction(
                () =>
                  apiRequest("/api/admin/inventario/sabores", {
                    method: "POST",
                    body: JSON.stringify(payload)
                  }),
                "Sabor agregado."
              )
            }
            onEditarSabor={(idSabor, payload) =>
              runAction(
                () =>
                  apiRequest(`/api/admin/inventario/sabores/${idSabor}`, {
                    method: "PUT",
                    body: JSON.stringify(payload)
                  }),
                "Sabor actualizado."
              )
            }
            onEliminarSabor={(idSabor) =>
              runAction(
                () => apiRequest(`/api/admin/inventario/sabores/${idSabor}`, { method: "DELETE" }),
                "Sabor eliminado del catálogo activo."
              )
            }
            onToggleSaborWs={(sabor) =>
              runAction(() =>
                apiRequest(`/api/admin/inventario/sabores/${sabor.id}`, {
                  method: "PUT",
                  body: JSON.stringify({ incluir_en_publicidad_ws: !sabor.incluir_en_publicidad_ws })
                })
              )
            }
            onGuardarConfigWs={(payload) =>
              runAction(
                () =>
                  apiRequest("/api/admin/whatsapp/configuracion", {
                    method: "PUT",
                    body: JSON.stringify(payload)
                  }),
                "Plantilla de WhatsApp actualizada."
              )
            }
            onCrearPagoMovil={(payload) =>
              runAction(
                () =>
                  apiRequest("/api/admin/pagos-moviles", {
                    method: "POST",
                    body: JSON.stringify(payload)
                  }),
                "Pago Móvil guardado."
              )
            }
            onMarcarDefaultPm={(id) =>
              runAction(
                () => apiRequest(`/api/admin/pagos-moviles/${id}/predeterminado`, { method: "PATCH" }),
                "Pago Móvil principal actualizado."
              )
            }
            onEliminarPm={(id) =>
              runAction(
                () => apiRequest(`/api/admin/pagos-moviles/${id}`, { method: "DELETE" }),
                "Pago Móvil eliminado."
              )
            }
          />
        )}
      </main>

      {/* Navegación Inferior Móvil */}
      <nav className="md:hidden fixed bottom-0 left-0 right-0 bg-slate-900/95 backdrop-blur-md border-t border-slate-800 grid grid-cols-4 py-1.5 z-40">
        {navItems.map((item) => {
          const Icon = item.icon;
          const active = activeTab === item.id;
          return (
            <button
              key={item.id}
              type="button"
              onClick={() => setActiveTab(item.id)}
              className={`flex flex-col items-center justify-center gap-0.5 py-1.5 text-[11px] font-semibold min-h-[48px] ${
                active ? "text-emerald-400" : "text-slate-400"
              }`}
            >
              <Icon className="w-5 h-5" />
              <span className="truncate max-w-full px-1">{item.label}</span>
            </button>
          );
        })}
      </nav>
    </div>
  );
}
