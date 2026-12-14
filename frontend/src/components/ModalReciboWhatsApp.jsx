import React, { useState } from "react";
import { Check, Copy, Send, X } from "lucide-react";
import { copyToClipboard, shareViaWhatsApp } from "../api";

export default function ModalReciboWhatsApp({
  isOpen,
  onClose,
  titulo,
  mensaje,
  telefonoDestino,
  pagosMoviles,
  selectedPmId,
  onChangePagoMovil,
  onRegistrarPagoAhora
}) {
  const [copied, setCopied] = useState(false);

  if (!isOpen) return null;

  const handleCopy = async () => {
    await copyToClipboard(mensaje);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  return (
    <div className="fixed inset-0 bg-black/80 backdrop-blur-sm z-50 flex items-center justify-center p-4">
      <div className="bg-slate-900 border border-slate-800 rounded-2xl max-w-md w-full max-h-[85vh] overflow-y-auto p-5 space-y-4">
        <div className="flex items-center justify-between border-b border-slate-800 pb-3">
          <h3 className="font-bold text-white text-sm truncate">{titulo || "Factura para WhatsApp"}</h3>
          <button
            type="button"
            onClick={onClose}
            className="text-slate-400 hover:text-white p-1.5 min-w-[40px] min-h-[40px] flex items-center justify-center rounded-lg shrink-0"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {pagosMoviles && pagosMoviles.length > 0 && onChangePagoMovil && (
          <div className="text-xs">
            <label className="block text-slate-400 mb-1">Pago Móvil en la factura</label>
            <select
              value={selectedPmId || ""}
              onChange={(e) => onChangePagoMovil(e.target.value ? Number(e.target.value) : null)}
              className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-white min-h-[44px]"
            >
              {pagosMoviles.map((pm) => (
                <option key={pm.id} value={pm.id}>
                  {pm.alias} — {pm.banco}
                </option>
              ))}
            </select>
          </div>
        )}

        <pre className="bg-slate-950 border border-slate-800 rounded-2xl p-3.5 text-xs text-slate-200 whitespace-pre-wrap font-sans leading-relaxed">
          {mensaje}
        </pre>

        <div className="grid grid-cols-2 gap-2.5">
          <button
            type="button"
            onClick={handleCopy}
            className="bg-slate-800 hover:bg-slate-700 border border-slate-700 text-white font-bold py-3 px-3 rounded-xl text-xs flex items-center justify-center gap-2 min-h-[44px]"
          >
            {copied ? <Check className="w-4 h-4 text-emerald-400" /> : <Copy className="w-4 h-4" />}
            <span>{copied ? "¡Copiado!" : "Copiar Recibo"}</span>
          </button>
          <button
            type="button"
            onClick={() => shareViaWhatsApp(mensaje, telefonoDestino)}
            className="bg-sky-600 hover:bg-sky-500 text-white font-bold py-3 px-3 rounded-xl text-xs flex items-center justify-center gap-2 min-h-[44px]"
          >
            <Send className="w-4 h-4" />
            <span>Enviar por WhatsApp</span>
          </button>
        </div>

        {onRegistrarPagoAhora && (
          <div className="space-y-1.5 pt-1 border-t border-slate-800">
            <button
              type="button"
              onClick={onRegistrarPagoAhora}
              className="w-full bg-emerald-600 hover:bg-emerald-500 text-white font-bold py-3 px-4 rounded-xl text-xs flex items-center justify-center gap-2 min-h-[44px]"
            >
              <span>✅ Registrar Pago ahora</span>
            </button>
            <p className="text-[11px] text-slate-400 text-center">
              Si pagará luego, cierra esta ventana: queda pendiente en Fiados / Por Cobrar.
            </p>
          </div>
        )}
      </div>
    </div>
  );
}
