export async function apiRequest(path, options = {}) {
  const res = await fetch(path, {
    credentials: "include",
    headers: {
      "Content-Type": "application/json",
      ...(options.headers || {})
    },
    ...options
  });

  if (res.status === 204) {
    return null;
  }

  let data = null;
  try {
    data = await res.json();
  } catch {
    data = null;
  }

  if (!res.ok) {
    const err = new Error(data?.detail || `Error HTTP ${res.status}`);
    err.status = res.status;
    throw err;
  }

  return data;
}

export function formatBs(value) {
  const num = Number(value || 0);
  return `${num.toLocaleString("es-VE", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2
  })} Bs.`;
}

export function formatUsd(value) {
  return `$${Number(value || 0).toFixed(2)}`;
}

export async function copyToClipboard(text) {
  if (navigator.clipboard && window.isSecureContext) {
    await navigator.clipboard.writeText(text);
    return;
  }
  const textarea = document.createElement("textarea");
  textarea.value = text;
  textarea.style.position = "fixed";
  textarea.style.opacity = "0";
  document.body.appendChild(textarea);
  textarea.focus();
  textarea.select();
  document.execCommand("copy");
  document.body.removeChild(textarea);
}

export async function shareViaWhatsApp(text, phone = "") {
  const cleanPhone = String(phone || "").replace(/[^\d]/g, "");
  const encodedText = encodeURIComponent(text);
  const isMobile = /Android|iPhone|iPad|iPod/i.test(navigator.userAgent || "");

  // En escritorio, wa.me redirige por una ruta que corrompe emojis UTF-8 de 4 bytes en WhatsApp Web/Desktop.
  // Abrir web.whatsapp.com/send directo conserva todos los emojis intactos y además copiamos respaldo al portapapeles.
  if (!isMobile) {
    try {
      await copyToClipboard(text);
    } catch {
      // Respaldo opcional
    }
    const desktopUrl = cleanPhone
      ? `https://web.whatsapp.com/send?phone=${cleanPhone}&text=${encodedText}`
      : `https://web.whatsapp.com/send?text=${encodedText}`;
    window.open(desktopUrl, "_blank", "noopener,noreferrer");
    return;
  }

  if (cleanPhone) {
    window.open(
      `https://api.whatsapp.com/send?phone=${cleanPhone}&text=${encodedText}`,
      "_blank",
      "noopener,noreferrer"
    );
    return;
  }
  if (navigator.share) {
    try {
      await navigator.share({ text });
      return;
    } catch {
      // Usuario canceló o navegador no soportó share de texto
    }
  }
  window.open(`https://api.whatsapp.com/send?text=${encodedText}`, "_blank", "noopener,noreferrer");
}
