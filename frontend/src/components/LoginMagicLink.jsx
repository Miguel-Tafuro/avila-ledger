import React, { useEffect, useState } from "react";
import { Mail, Sparkles, ArrowRight, ShieldCheck } from "lucide-react";
import { apiRequest } from "../api";

export default function LoginMagicLink({ onAuthenticated }) {
  const [email, setEmail] = useState("");
  const [loading, setLoading] = useState(false);
  const [verifying, setVerifying] = useState(false);
  const [statusMsg, setStatusMsg] = useState("");
  const [devLink, setDevLink] = useState("");
  const [error, setError] = useState("");

  const consumeToken = async (token) => {
    setVerifying(true);
    setError("");
    try {
      const session = await apiRequest(`/api/auth/verify?token=${encodeURIComponent(token)}`);
      window.history.replaceState({}, document.title, window.location.pathname);
      onAuthenticated(session);
    } catch (err) {
      setError(err.message);
    } finally {
      setVerifying(false);
    }
  };

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const token = params.get("token");
    if (token) {
      consumeToken(token);
    }
  }, []);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setLoading(true);
    setError("");
    setStatusMsg("");
    setDevLink("");
    try {
      const resp = await apiRequest("/api/auth/magic-link", {
        method: "POST",
        body: JSON.stringify({ email })
      });
      setStatusMsg(resp.message);
      if (resp.dev_magic_link) {
        setDevLink(resp.dev_magic_link);
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-slate-950 flex items-center justify-center p-4">
      <div className="w-full max-w-md bg-slate-900 border border-slate-800 rounded-3xl p-6 space-y-5 shadow-2xl">
        <div className="flex items-center gap-3">
          <div className="w-11 h-11 rounded-2xl bg-emerald-500/15 border border-emerald-500/30 flex items-center justify-center shrink-0">
            <ShieldCheck className="w-6 h-6 text-emerald-400" />
          </div>
          <div className="min-w-0">
            <h1 className="text-xl font-extrabold text-white tracking-tight">Ávila Ledger</h1>
            <p className="text-xs text-slate-400">Tesorería Privada • Acceso sin contraseña</p>
          </div>
        </div>

        {verifying ? (
          <div className="bg-slate-800/70 border border-slate-700 rounded-2xl p-4 text-center text-sm text-emerald-300 font-semibold">
            Verificando tu Magic Link...
          </div>
        ) : (
          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label className="block text-xs font-semibold text-slate-300 mb-1.5">
                Correo autorizado del negocio
              </label>
              <div className="relative">
                <Mail className="w-4 h-4 text-slate-400 absolute left-3.5 top-3.5" />
                <input
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="tu-correo@ejemplo.com"
                  className="w-full bg-slate-800 border border-slate-700 rounded-xl pl-10 pr-3 py-3 text-sm text-white focus:outline-none focus:ring-2 focus:ring-emerald-500 min-h-[44px]"
                />
              </div>
            </div>

            {error && (
              <div className="bg-rose-500/15 border border-rose-500/30 text-rose-300 text-xs rounded-xl p-3">
                {error}
              </div>
            )}

            {statusMsg && (
              <div className="bg-emerald-500/15 border border-emerald-500/30 text-emerald-200 text-xs rounded-xl p-3 space-y-2">
                <p>{statusMsg}</p>
                {devLink && (
                  <button
                    type="button"
                    onClick={() => {
                      const token = new URL(devLink).searchParams.get("token");
                      if (token) consumeToken(token);
                    }}
                    className="w-full bg-emerald-500 hover:bg-emerald-400 text-slate-950 font-bold py-2.5 px-3 rounded-xl flex items-center justify-center gap-2 min-h-[44px]"
                  >
                    <Sparkles className="w-4 h-4" />
                    <span>Entrar ahora (Magic Link Local)</span>
                    <ArrowRight className="w-4 h-4" />
                  </button>
                )}
              </div>
            )}

            <button
              type="submit"
              disabled={loading}
              className="w-full bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-white font-bold py-3 px-4 rounded-xl transition flex items-center justify-center gap-2 min-h-[44px]"
            >
              <Sparkles className="w-4 h-4" />
              <span>{loading ? "Generando enlace..." : "Enviar Magic Link"}</span>
            </button>
          </form>
        )}
      </div>
    </div>
  );
}
