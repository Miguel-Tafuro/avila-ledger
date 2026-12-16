import React, { useEffect, useMemo, useState } from "react";
import { Bike, Gift, Minus, Plus, Receipt, ShoppingBag, Trash2, User, UserPlus, Zap } from "lucide-react";
import ModalReciboWhatsApp from "./ModalReciboWhatsApp";
import ModalCobrarCuenta from "./ModalCobrarCuenta";
import { apiRequest, formatBs, formatUsd } from "../api";

export default function TabFactureroPOS({
  productos,
  cuentas,
  vecinos,
  pagosMoviles,
  tasaUsdBcv,
  gananciaLiquidaUsd,
  preselectedVecinoId,
  onClearPreselectedVecino,
  onGenerarFactura,
  onRegistrarConsumoPropio,
  onCrearVecino,
  onPagarFiado,
  loading
}) {
  const [catFiltro, setCatFiltro] = useState("todas");
  const [carrito, setCarrito] = useState([]);

  // Flujo unificado: cliente eventual, vecino guardado o regalo / consumo propio
  const [tipoCliente, setTipoCliente] = useState("eventual"); // 'eventual' | 'vecino' | 'regalo'
  const [clienteEventualNombre, setClienteEventualNombre] = useState("");
  const [motivoRegalo, setMotivoRegalo] = useState("");
  const [idVecino, setIdVecino] = useState("");
  const [nuevoVecinoOpen, setNuevoVecinoOpen] = useState(false);
  const [nuevoVecino, setNuevoVecino] = useState({ nombre: "", telefono: "", casa_apto: "" });

  // Delivery opcional con monto personalizado en USD
  const [incluirDelivery, setIncluirDelivery] = useState(false);
  const [precioDelivery, setPrecioDelivery] = useState("1.00");

  const defaultPm = pagosMoviles.find((p) => p.es_predeterminado) || pagosMoviles[0];
  const [idPagoMovil, setIdPagoMovil] = useState(defaultPm ? String(defaultPm.id) : "");

  const [reciboModal, setReciboModal] = useState(null);
  const [cuentaACobrar, setCuentaACobrar] = useState(null);

  useEffect(() => {
    if (!idPagoMovil && defaultPm) {
      setIdPagoMovil(String(defaultPm.id));
    }
  }, [defaultPm, idPagoMovil]);

  useEffect(() => {
    if (preselectedVecinoId) {
      setTipoCliente("vecino");
      setIdVecino(String(preselectedVecinoId));
      onClearPreselectedVecino?.();
    }
  }, [preselectedVecinoId, onClearPreselectedVecino]);

  const productosFiltrados = useMemo(() => {
    return productos.filter((p) => catFiltro === "todas" || p.categoria === catFiltro);
  }, [productos, catFiltro]);

  const agregarAlCarrito = (prod, sabor) => {
    if (sabor.stock_actual <= 0) return;
    setCarrito((prev) => {
      const idx = prev.findIndex((x) => x.id_sabor === sabor.id);
      if (idx >= 0) {
        const next = [...prev];
        if (next[idx].cantidad < sabor.stock_actual) {
          next[idx] = { ...next[idx], cantidad: next[idx].cantidad + 1 };
        }
        return next;
      }
      return [
        ...prev,
        {
          id_sabor: sabor.id,
          nombre: prod.formato_linea_unica
            ? `${prod.emoji} ${prod.nombre}`
            : `${prod.emoji} ${prod.nombre} (${sabor.emoji} ${sabor.nombre_sabor})`,
          precio_usd: Number(prod.precio_venta_usd),
          costo_usd: Number(prod.costo_unitario_usd),
          stock_max: sabor.stock_actual,
          cantidad: 1
        }
      ];
    });
  };

  const cambiarCantidad = (idSabor, delta) => {
    setCarrito((prev) =>
      prev
        .map((item) => {
          if (item.id_sabor !== idSabor) return item;
          const nextQty = item.cantidad + delta;
          if (nextQty <= 0) return null;
          if (nextQty > item.stock_max) return item;
          return { ...item, cantidad: nextQty };
        })
        .filter(Boolean)
    );
  };

  const subtotalProductosUsd = carrito.reduce((acc, it) => acc + it.precio_usd * it.cantidad, 0);
  const costoTotalUsd = carrito.reduce((acc, it) => acc + it.costo_usd * it.cantidad, 0);
  const deliveryNum =
    tipoCliente !== "regalo" && incluirDelivery ? Math.max(0, parseFloat(precioDelivery) || 0) : 0;
  const totalFacturaUsd = subtotalProductosUsd + deliveryNum;
  const totalBsEsperado = totalFacturaUsd * Number(tasaUsdBcv || 1);

  const cargarReciboParaCuenta = async (cuenta, pmId) => {
    const query = pmId ? `?id_pago_movil=${pmId}` : "";
    const factura = await apiRequest(`/api/admin/fiados/${cuenta.id}/factura${query}`);
    setReciboModal({
      ...factura,
      cuenta,
      selectedPmId: pmId ? Number(pmId) : null
    });
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (carrito.length === 0) return;

    const itemsPayload = carrito.map((c) => ({
      id_sabor_variante: c.id_sabor,
      cantidad: c.cantidad
    }));

    if (tipoCliente === "regalo") {
      const resp = await onRegistrarConsumoPropio({
        items: itemsPayload,
        motivo: motivoRegalo.trim() || null
      });
      if (resp) {
        setCarrito([]);
        setMotivoRegalo("");
      }
      return;
    }

    if (tipoCliente === "vecino" && !idVecino) return;

    const payload =
      tipoCliente === "eventual"
        ? {
            es_cliente_eventual: true,
            cliente_eventual_nombre: clienteEventualNombre.trim() || null,
            delivery_usd: deliveryNum > 0 ? deliveryNum : null,
            items: itemsPayload
          }
        : {
            id_vecino: Number(idVecino),
            es_cliente_eventual: false,
            delivery_usd: deliveryNum > 0 ? deliveryNum : null,
            items: itemsPayload
          };

    const cuentaCreada = await onGenerarFactura(payload);
    if (cuentaCreada) {
      setCarrito([]);
      setIncluirDelivery(false);
      setPrecioDelivery("1.00");
      if (tipoCliente === "eventual") {
        setClienteEventualNombre("");
      }
      await cargarReciboParaCuenta(cuentaCreada, idPagoMovil ? Number(idPagoMovil) : null);
    }
  };

  const handleGuardarVecino = async (e) => {
    e.preventDefault();
    const creado = await onCrearVecino(nuevoVecino);
    if (creado) {
      setTipoCliente("vecino");
      setIdVecino(String(creado.id));
      setNuevoVecino({ nombre: "", telefono: "", casa_apto: "" });
      setNuevoVecinoOpen(false);
    }
  };

  const esRegalo = tipoCliente === "regalo";

  return (
    <div className="space-y-4 min-w-0">
      {/* Selector de categorías */}
      <div className="flex gap-2 overflow-x-auto pb-1">
        {[
          { id: "todas", label: "Todos" },
          { id: "helados", label: "🍦 Helados" },
          { id: "jugos", label: "🧃 Jugos" },
          { id: "refrescos", label: "🥤 Refrescos" },
          { id: "hielo", label: "🧊 Hielo" }
        ].map((cat) => (
          <button
            key={cat.id}
            type="button"
            onClick={() => setCatFiltro(cat.id)}
            className={`px-3.5 py-2 rounded-xl text-xs font-bold shrink-0 border min-h-[40px] ${
              catFiltro === cat.id
                ? "bg-indigo-600 border-indigo-500 text-white"
                : "bg-slate-900 border-slate-800 text-slate-300"
            }`}
          >
            {cat.label}
          </button>
        ))}
      </div>

      {/* Grilla rápida de productos y sabores + Facturero Unificado */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        <div className="lg:col-span-7 space-y-3 min-w-0">
          {productosFiltrados.map((prod) => (
            <div key={prod.id} className="bg-slate-900 border border-slate-800 rounded-2xl p-3.5 space-y-2.5">
              <div className="flex items-center justify-between gap-2">
                <h4 className="font-bold text-sm text-white">
                  {prod.emoji} {prod.nombre}
                </h4>
                <span className="text-xs font-mono font-bold text-emerald-400 bg-emerald-500/10 border border-emerald-500/20 px-2 py-0.5 rounded-lg">
                  {formatUsd(prod.precio_venta_usd)}
                </span>
              </div>

              <div className="flex flex-wrap gap-2">
                {prod.sabores.map((sab) => (
                  <button
                    key={sab.id}
                    type="button"
                    disabled={sab.stock_actual <= 0}
                    onClick={() => agregarAlCarrito(prod, sab)}
                    className={`px-3 py-2 rounded-xl text-xs font-semibold border transition flex items-center gap-1.5 min-h-[44px] ${
                      sab.stock_actual > 0
                        ? "bg-slate-800 hover:bg-slate-700 border-slate-700 text-slate-100 active:scale-95"
                        : "bg-slate-950 border-slate-800 text-slate-600 line-through cursor-not-allowed"
                    }`}
                  >
                    <span>{sab.emoji}</span>
                    <span>{sab.nombre_sabor}</span>
                    <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-slate-900 text-slate-300">
                      {sab.stock_actual}
                    </span>
                  </button>
                ))}
              </div>
            </div>
          ))}
        </div>

        {/* Carrito / Facturero Unificado */}
        <div className="lg:col-span-5 bg-slate-900 border border-slate-800 rounded-2xl p-4 space-y-4 h-fit">
          <div className="flex items-center justify-between">
            <h3 className="font-bold text-sm text-white flex items-center gap-2">
              <ShoppingBag className="w-4 h-4 text-emerald-400" />
              <span>Pedido Actual</span>
            </h3>
            {carrito.length > 0 && (
              <button
                type="button"
                onClick={() => setCarrito([])}
                className="text-xs text-rose-400 hover:text-rose-300 flex items-center gap-1"
              >
                <Trash2 className="w-3.5 h-3.5" /> Vaciar
              </button>
            )}
          </div>

          {carrito.length === 0 ? (
            <p className="text-xs text-slate-400 py-6 text-center border border-dashed border-slate-800 rounded-xl">
              Toca un sabor o producto para armar la factura o registrar un regalo.
            </p>
          ) : (
            <div className="space-y-2">
              {carrito.map((item) => (
                <div
                  key={item.id_sabor}
                  className="bg-slate-950/70 border border-slate-800 rounded-xl p-2.5 flex items-center justify-between gap-2 text-xs"
                >
                  <div className="min-w-0">
                    <p className="font-semibold text-white truncate">{item.nombre}</p>
                    <p className="text-[11px] font-mono text-emerald-400">
                      {esRegalo
                        ? `Costo: ${formatUsd(item.costo_usd * item.cantidad)}`
                        : formatUsd(item.precio_usd * item.cantidad)}
                    </p>
                  </div>
                  <div className="flex items-center gap-1.5 shrink-0">
                    <button
                      type="button"
                      onClick={() => cambiarCantidad(item.id_sabor, -1)}
                      className="w-9 h-9 rounded-lg bg-slate-800 hover:bg-slate-700 flex items-center justify-center text-white"
                    >
                      <Minus className="w-3.5 h-3.5" />
                    </button>
                    <span className="w-6 text-center font-mono font-bold text-white">{item.cantidad}</span>
                    <button
                      type="button"
                      onClick={() => cambiarCantidad(item.id_sabor, 1)}
                      className="w-9 h-9 rounded-lg bg-slate-800 hover:bg-slate-700 flex items-center justify-center text-white"
                    >
                      <Plus className="w-3.5 h-3.5" />
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}

          {/* Resumen de totales */}
          {esRegalo ? (
            <div className="bg-pink-950/25 border border-pink-500/30 rounded-xl p-3 space-y-1 text-xs">
              <div className="flex justify-between">
                <span className="text-pink-200">Costo del regalo (Ganancia → Capital):</span>
                <span className="font-mono font-bold text-white text-sm">{formatUsd(costoTotalUsd)}</span>
              </div>
              <p className="text-[11px] text-slate-300">
                Tu Capital queda intacto (<strong className="text-blue-300">+{formatUsd(costoTotalUsd)}</strong>) y el costo se descuenta de tu Ganancia (<strong className="text-pink-300">-{formatUsd(costoTotalUsd)}</strong>) sin mover billeteras.
              </p>
              {costoTotalUsd > Number(gananciaLiquidaUsd || 0) && costoTotalUsd > 0 && (
                <p className="text-[11px] text-amber-300">
                  Ganancia líquida actual: {formatUsd(gananciaLiquidaUsd)}. La diferencia se cubrirá automáticamente con tus próximas ganancias.
                </p>
              )}
            </div>
          ) : (
            <div className="bg-slate-950 border border-slate-800 rounded-xl p-3 space-y-1 text-xs">
              {deliveryNum > 0 && (
                <>
                  <div className="flex justify-between text-slate-400">
                    <span>Productos:</span>
                    <span className="font-mono">{formatUsd(subtotalProductosUsd)}</span>
                  </div>
                  <div className="flex justify-between text-sky-300">
                    <span>🛵 Delivery:</span>
                    <span className="font-mono">{formatUsd(deliveryNum)}</span>
                  </div>
                </>
              )}
              <div className="flex justify-between">
                <span className="text-slate-400">Total USD:</span>
                <span className="font-mono font-bold text-white text-sm">{formatUsd(totalFacturaUsd)}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-400">Total Bs. (BCV {Number(tasaUsdBcv).toFixed(2)}):</span>
                <span className="font-mono font-bold text-emerald-400 text-sm">{formatBs(totalBsEsperado)}</span>
              </div>
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-3 text-xs">
            <div className="space-y-2">
              <div className="flex items-center justify-between">
                <label className="text-slate-300 font-semibold">¿A quién se factura / registra?</label>
                <button
                  type="button"
                  onClick={() => setNuevoVecinoOpen(!nuevoVecinoOpen)}
                  className="text-indigo-400 hover:text-indigo-300 font-semibold flex items-center gap-1"
                >
                  <UserPlus className="w-3.5 h-3.5" /> Nuevo vecino
                </button>
              </div>

              <div className="grid grid-cols-3 gap-1.5">
                <button
                  type="button"
                  onClick={() => setTipoCliente("eventual")}
                  className={`py-2.5 px-1.5 rounded-xl text-[11px] font-bold border flex items-center justify-center gap-1 min-h-[44px] ${
                    tipoCliente === "eventual"
                      ? "bg-sky-600/20 border-sky-500 text-sky-200"
                      : "bg-slate-800 border-slate-700 text-slate-400"
                  }`}
                >
                  <Zap className="w-3.5 h-3.5 shrink-0" />
                  <span className="truncate">Eventual</span>
                </button>
                <button
                  type="button"
                  onClick={() => setTipoCliente("vecino")}
                  className={`py-2.5 px-1.5 rounded-xl text-[11px] font-bold border flex items-center justify-center gap-1 min-h-[44px] ${
                    tipoCliente === "vecino"
                      ? "bg-indigo-600/20 border-indigo-500 text-indigo-200"
                      : "bg-slate-800 border-slate-700 text-slate-400"
                  }`}
                >
                  <User className="w-3.5 h-3.5 shrink-0" />
                  <span className="truncate">Vecino</span>
                </button>
                <button
                  type="button"
                  onClick={() => setTipoCliente("regalo")}
                  className={`py-2.5 px-1.5 rounded-xl text-[11px] font-bold border flex items-center justify-center gap-1 min-h-[44px] ${
                    tipoCliente === "regalo"
                      ? "bg-pink-600/20 border-pink-500 text-pink-200"
                      : "bg-slate-800 border-slate-700 text-slate-400"
                  }`}
                >
                  <Gift className="w-3.5 h-3.5 shrink-0" />
                  <span className="truncate">Regalo</span>
                </button>
              </div>

              {tipoCliente === "eventual" && (
                <div className="space-y-1.5">
                  <input
                    type="text"
                    placeholder="Cliente eventual / Venta rápida (nombre opcional)"
                    value={clienteEventualNombre}
                    onChange={(e) => setClienteEventualNombre(e.target.value)}
                    className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-white min-h-[44px]"
                  />
                  <p className="text-[11px] text-slate-400">
                    Descuenta stock al instante y crea una cuenta pendiente lista para cobrar ahora o en minutos.
                  </p>
                </div>
              )}

              {tipoCliente === "vecino" && (
                <div className="space-y-1.5">
                  <select
                    value={idVecino}
                    onChange={(e) => setIdVecino(e.target.value)}
                    className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-white min-h-[44px]"
                    required
                  >
                    <option value="">-- Selecciona un vecino --</option>
                    {vecinos.map((v) => (
                      <option key={v.id} value={v.id}>
                        {v.nombre} {v.casa_apto ? `(${v.casa_apto})` : ""}
                      </option>
                    ))}
                  </select>
                  <p className="text-[11px] text-slate-400">
                    Descuenta stock al instante y consolida el pedido en la cuenta abierta del vecino.
                  </p>
                </div>
              )}

              {tipoCliente === "regalo" && (
                <div className="space-y-1.5">
                  <input
                    type="text"
                    placeholder="Motivo / destinatario (opc., ej: Consumo propio, Mamá)"
                    value={motivoRegalo}
                    onChange={(e) => setMotivoRegalo(e.target.value)}
                    className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-white min-h-[44px]"
                  />
                  <p className="text-[11px] text-pink-200/80">
                    Descuenta stock sin generar deuda y repone el capital desde tu ganancia automáticamente.
                  </p>
                </div>
              )}
            </div>

            {/* Opción de Delivery personalizado (solo en facturas, no en regalos) */}
            {!esRegalo && (
              <div className="bg-slate-950/70 border border-slate-800 rounded-xl p-3 space-y-2.5">
                <label className="flex items-center justify-between gap-2 cursor-pointer">
                  <span className="flex items-center gap-2 font-semibold text-slate-200">
                    <Bike className="w-4 h-4 text-sky-400 shrink-0" />
                    <span>Agregar Delivery</span>
                  </span>
                  <input
                    type="checkbox"
                    checked={incluirDelivery}
                    onChange={(e) => setIncluirDelivery(e.target.checked)}
                    className="w-4 h-4 accent-sky-500"
                  />
                </label>

                {incluirDelivery && (
                  <div className="space-y-2 pt-1 border-t border-slate-800">
                    <div className="flex items-center gap-2">
                      <label className="text-slate-400 shrink-0">Precio Delivery ($):</label>
                      <input
                        type="number"
                        step="0.01"
                        min="0.01"
                        inputMode="decimal"
                        required
                        value={precioDelivery}
                        onChange={(e) => setPrecioDelivery(e.target.value)}
                        className="flex-1 bg-slate-800 border border-slate-700 rounded-xl px-3 py-1.5 text-white font-mono text-sm min-h-[40px]"
                      />
                    </div>
                    <div className="flex flex-wrap gap-1.5">
                      {["0.50", "1.00", "1.50", "2.00"].map((val) => (
                        <button
                          key={val}
                          type="button"
                          onClick={() => setPrecioDelivery(val)}
                          className={`px-2.5 py-1 rounded-lg text-[11px] font-mono font-bold border min-h-[32px] ${
                            precioDelivery === val
                              ? "bg-sky-600/25 border-sky-500 text-sky-200"
                              : "bg-slate-800 border-slate-700 text-slate-300"
                          }`}
                        >
                          ${val}
                        </button>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            )}

            {!esRegalo && pagosMoviles.length > 0 && (
              <div>
                <label className="block text-slate-400 mb-1">Pago Móvil para el recibo</label>
                <select
                  value={idPagoMovil}
                  onChange={(e) => setIdPagoMovil(e.target.value)}
                  className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-white min-h-[44px]"
                >
                  {pagosMoviles.map((pm) => (
                    <option key={pm.id} value={pm.id}>
                      {pm.alias} ({pm.banco})
                    </option>
                  ))}
                </select>
              </div>
            )}

            <button
              type="submit"
              disabled={
                loading ||
                carrito.length === 0 ||
                (tipoCliente === "vecino" && !idVecino) ||
                (!esRegalo && incluirDelivery && deliveryNum <= 0)
              }
              className={`w-full disabled:opacity-50 text-white font-bold py-3 px-4 rounded-xl flex items-center justify-center gap-2 min-h-[44px] ${
                esRegalo
                  ? "bg-pink-600 hover:bg-pink-500"
                  : "bg-emerald-600 hover:bg-emerald-500"
              }`}
            >
              {esRegalo ? <Gift className="w-4 h-4" /> : <Receipt className="w-4 h-4" />}
              <span>{esRegalo ? "Registrar Regalo / Consumo" : "Generar Factura"}</span>
            </button>
          </form>

          {nuevoVecinoOpen && (
            <form
              onSubmit={handleGuardarVecino}
              className="bg-slate-950 border border-slate-800 rounded-xl p-3 space-y-2 text-xs"
            >
              <p className="font-bold text-white">Registrar Nuevo Vecino</p>
              <input
                type="text"
                required
                placeholder="Nombre del vecino *"
                value={nuevoVecino.nombre}
                onChange={(e) => setNuevoVecino({ ...nuevoVecino, nombre: e.target.value })}
                className="w-full bg-slate-800 border border-slate-700 rounded-lg px-3 py-2 text-white min-h-[40px]"
              />
              <div className="grid grid-cols-2 gap-2">
                <input
                  type="text"
                  placeholder="WhatsApp (ej: +584...)"
                  value={nuevoVecino.telefono}
                  onChange={(e) => setNuevoVecino({ ...nuevoVecino, telefono: e.target.value })}
                  className="bg-slate-800 border border-slate-700 rounded-lg px-3 py-2 text-white min-h-[40px]"
                />
                <input
                  type="text"
                  placeholder="Casa / Apto"
                  value={nuevoVecino.casa_apto}
                  onChange={(e) => setNuevoVecino({ ...nuevoVecino, casa_apto: e.target.value })}
                  className="bg-slate-800 border border-slate-700 rounded-lg px-3 py-2 text-white min-h-[40px]"
                />
              </div>
              <button
                type="submit"
                disabled={loading}
                className="w-full bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-white font-bold py-2 rounded-lg min-h-[40px]"
              >
                Guardar Vecino
              </button>
            </form>
          )}
        </div>
      </div>

      <ModalReciboWhatsApp
        isOpen={Boolean(reciboModal)}
        onClose={() => setReciboModal(null)}
        titulo={reciboModal?.titulo}
        mensaje={reciboModal?.mensaje || ""}
        telefonoDestino={reciboModal?.telefono_destino}
        pagosMoviles={pagosMoviles}
        selectedPmId={reciboModal?.selectedPmId}
        onChangePagoMovil={(pmId) => cargarReciboParaCuenta(reciboModal.cuenta, pmId)}
        onRegistrarPagoAhora={
          reciboModal?.cuenta
            ? () => {
                const target = reciboModal.cuenta;
                setReciboModal(null);
                setCuentaACobrar(target);
              }
            : null
        }
      />

      <ModalCobrarCuenta
        cuenta={cuentaACobrar}
        cuentas={cuentas}
        tasaUsdBcv={tasaUsdBcv}
        loading={loading}
        onClose={() => setCuentaACobrar(null)}
        onConfirmPago={onPagarFiado}
      />
    </div>
  );
}
