import React, { useEffect, useRef, useState } from "react";
import { ArrowLeft, ArrowRight, KeyRound, Mail, RefreshCw, ShieldCheck, Sparkles } from "lucide-react";
import { apiRequest } from "../api";

export default function LoginMagicLink({ onAuthenticated }) {
  const [email, setEmail] = useState("");
  const [otpCode, setOtpCode] = useState("");
  const [loading, setLoading] = useState(false);
  const [verifying, setVerifying] = useState(false);
  const [linkSent, setLinkSent] = useState(false);
  const [statusMsg, setStatusMsg] = useState("");
  const [devLink, setDevLink] = useState("");
  const [devOtp, setDevOtp] = useState("");
  const [cooldown, setCooldown] = useState(0);
  const [error, setError] = useState("");
  const consumedTokenRef = useRef(null);

  const consumeToken = async (token) => {
    if (!token || consumedTokenRef.current === token) return;
    consumedTokenRef.current = token;
    setVerifying(true);
    setError("");
    try {
      const session = await apiRequest("/api/auth/verify", {
        method: "POST",
        body: JSON.stringify({ token })
      });
      window.history.replaceState({}, document.title, window.location.pathname);
      onAuthenticated(session);
    } catch (err) {
      window.history.replaceState({}, document.title, window.location.pathname);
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

  useEffect(() => {
    if (cooldown <= 0) return undefined;
    const timer = setTimeout(() => setCooldown((prev) => Math.max(0, prev - 1)), 1000);
    return () => clearTimeout(timer);
  }, [cooldown]);

  const requestLink = async (e) => {
    if (e) e.preventDefault();
    if (!email.trim()) return;
    setLoading(true);
    setError("");
    setStatusMsg("");
    setDevLink("");
    setDevOtp("");
    try {
      const resp = await apiRequest("/api/auth/magic-link", {
        method: "POST",
        body: JSON.stringify({ email: email.trim() })
      });
      setLinkSent(true);
      setStatusMsg(resp.message);
      setCooldown(30);
      if (resp.dev_magic_link) setDevLink(resp.dev_magic_link);
      if (resp.dev_otp_code) setDevOtp(resp.dev_otp_code);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  const handleVerifyCode = async (e) => {
    e.preventDefault();
    const digits = otpCode.replace(/\D/g, "");
    if (digits.length !== 6) {
      setError("Ingresa el código de 6 dígitos que llegó a tu correo.");
      return;
    }
    setVerifying(true);
    setError("");
    try {
      const session = await apiRequest("/api/auth/verify-code", {
        method: "POST",
        body: JSON.stringify({ email: email.trim(), code: digits })
      });
      onAuthenticated(session);
    } catch (err) {
      setError(err.message);
    } finally {
      setVerifying(false);
    }
  };

  const resetToEmail = () => {
    setLinkSent(false);
    setOtpCode("");
    setStatusMsg("");
    setDevLink("");
    setDevOtp("");
    setError("");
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
          <div className="bg-slate-800/70 border border-slate-700 rounded-2xl p-5 text-center space-y-2">
            <p className="text-sm text-emerald-300 font-semibold">Verificando tu acceso...</p>
            <p className="text-xs text-slate-400">Abriendo sesión segura HttpOnly</p>
          </div>
        ) : !linkSent ? (
          <form onSubmit={requestLink} className="space-y-4">
            <div>
              <label className="block text-xs font-semibold text-slate-300 mb-1.5">
                Correo autorizado del negocio
              </label>
              <div className="relative">
                <Mail className="w-4 h-4 text-slate-400 absolute left-3.5 top-3.5" />
                <input
                  type="email"
                  required
                  autoComplete="email"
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

            <button
              type="submit"
              disabled={loading}
              className="w-full bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-white font-bold py-3 px-4 rounded-xl transition flex items-center justify-center gap-2 min-h-[44px]"
            >
              <Sparkles className="w-4 h-4" />
              <span>{loading ? "Enviando acceso..." : "Enviar Magic Link"}</span>
            </button>

            <p className="text-[11px] text-slate-500 text-center leading-relaxed">
              Te enviaremos un enlace de 1 clic y un código de 6 dígitos para entrar también desde la app instalada en tu teléfono.
            </p>
          </form>
        ) : (
          <div className="space-y-4">
            <div className="bg-emerald-500/15 border border-emerald-500/30 text-emerald-200 text-xs rounded-xl p-3.5 space-y-2">
              <p className="font-medium leading-relaxed">{statusMsg}</p>
              <p className="text-[11px] text-emerald-300/80">
                Correo: <strong className="text-white">{email.trim()}</strong>
              </p>

              {devLink && (
                <div className="pt-1 space-y-2">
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
                  {devOtp && (
                    <p className="text-[11px] text-center text-emerald-300 font-mono">
                      Código local de prueba: <strong>{devOtp.slice(0, 3)} {devOtp.slice(3)}</strong>
                    </p>
                  )}
                </div>
              )}
            </div>

            <form onSubmit={handleVerifyCode} className="space-y-3">
              <div>
                <label className="block text-xs font-semibold text-slate-300 mb-1.5">
                  ¿Prefieres no salir de la app? Ingresa el código de 6 dígitos
                </label>
                <div className="relative">
                  <KeyRound className="w-4 h-4 text-slate-400 absolute left-3.5 top-3.5" />
                  <input
                    type="text"
                    inputMode="numeric"
                    autoComplete="one-time-code"
                    maxLength={7}
                    value={otpCode}
                    onChange={(e) => {
                      const clean = e.target.value.replace(/\D/g, "").slice(0, 6);
                      setOtpCode(clean.length > 3 ? `${clean.slice(0, 3)} ${clean.slice(3)}` : clean);
                    }}
                    placeholder="123 456"
                    className="w-full bg-slate-800 border border-slate-700 rounded-xl pl-10 pr-3 py-3 text-base font-mono tracking-widest text-white text-center focus:outline-none focus:ring-2 focus:ring-emerald-500 min-h-[44px]"
                  />
                </div>
              </div>

              {error && (
                <div className="bg-rose-500/15 border border-rose-500/30 text-rose-300 text-xs rounded-xl p-3">
                  {error}
                </div>
              )}

              <button
                type="submit"
                disabled={verifying || otpCode.replace(/\D/g, "").length !== 6}
                className="w-full bg-emerald-600 hover:bg-emerald-500 disabled:opacity-40 text-white font-bold py-3 px-4 rounded-xl transition flex items-center justify-center gap-2 min-h-[44px]"
              >
                <ShieldCheck className="w-4 h-4" />
                <span>Verificar código y entrar</span>
              </button>
            </form>

            <div className="flex items-center justify-between pt-1 text-xs">
              <button
                type="button"
                onClick={resetToEmail}
                className="text-slate-400 hover:text-white inline-flex items-center gap-1 min-h-[36px]"
              >
                <ArrowLeft className="w-3.5 h-3.5" />
                <span>Cambiar correo</span>
              </button>

              <button
                type="button"
                disabled={loading || cooldown > 0}
                onClick={() => requestLink()}
                className="text-indigo-400 hover:text-indigo-300 disabled:text-slate-500 inline-flex items-center gap-1 min-h-[36px]"
              >
                <RefreshCw className={`w-3.5 h-3.5 ${loading ? "animate-spin" : ""}`} />
                <span>{cooldown > 0 ? `Reenviar en ${cooldown}s` : "Reenviar enlace"}</span>
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
