import hashlib
import hmac
import logging
import secrets
import smtplib
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from typing import Optional, Tuple

import httpx
import jwt
from fastapi import Cookie, Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from ..config import DEFAULT_DEV_JWT_SECRET, Settings, get_settings
from ..database import get_db
from ..models import MagicLinkToken

logger = logging.getLogger("avila_ledger.auth")
SESSION_COOKIE_NAME = "avila_session"
MAX_OTP_ATTEMPTS = 5
RATE_LIMIT_WINDOW_MINUTES = 15
RATE_LIMIT_MAX_REQUESTS = 5
RATE_LIMIT_COOLDOWN_SECONDS = 30


def _hash_value(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _format_otp_display(otp_code: str) -> str:
    return f"{otp_code[:3]} {otp_code[3:]}"


def _resolve_sender(settings: Settings, provider: str) -> str:
    explicit = (settings.email_from or settings.smtp_from).strip()
    if explicit:
        return explicit
    if provider == "resend":
        return f"{settings.app_name} <onboarding@resend.dev>"
    if settings.smtp_user.strip():
        return f"{settings.app_name} <{settings.smtp_user.strip()}>"
    return f"{settings.app_name} <{settings.primary_admin_email}>"


def _build_magic_link_email_bodies(
    magic_url: str,
    otp_code: str,
    settings: Settings,
) -> Tuple[str, str, str]:
    otp_pretty = _format_otp_display(otp_code)
    subject = f"Código {otp_pretty} — Tu acceso a {settings.app_name}"
    text_body = (
        f"Hola,\n\n"
        f"Solicitaste acceso a {settings.app_name} ({settings.negocio_nombre}).\n\n"
        f"Opción 1 — Enlace rápido (1 clic):\n{magic_url}\n\n"
        f"Opción 2 — Código para la app instalada (PWA):\n{otp_pretty}\n\n"
        f"Este acceso es de un solo uso y expira en {settings.magic_link_expire_minutes} minutos.\n"
        f"Si no solicitaste este acceso, ignora este correo."
    )
    html_body = f"""
    <html>
      <body style="margin:0; padding:24px; font-family:Inter, -apple-system, BlinkMacSystemFont, Arial, sans-serif; background:#020617; color:#f8fafc;">
        <div style="max-width:480px; margin:0 auto; background:#0f172a; border-radius:20px; padding:28px; border:1px solid #1e293b;">
          <div style="font-size:12px; font-weight:700; letter-spacing:0.08em; text-transform:uppercase; color:#34d399; margin-bottom:6px;">
            Acceso privado sin contraseña
          </div>
          <h2 style="margin:0 0 12px 0; font-size:22px; color:#ffffff;">{settings.app_name}</h2>
          <p style="margin:0 0 20px 0; font-size:14px; line-height:1.5; color:#cbd5e1;">
            Usa el botón para entrar en un clic o escribe el código de 6 dígitos directamente si abres la app desde la pantalla de inicio de tu teléfono.
          </p>

          <div style="text-align:center; margin:24px 0;">
            <a href="{magic_url}" style="display:inline-block; background:#10b981; color:#022c22; padding:14px 26px; border-radius:12px; text-decoration:none; font-weight:800; font-size:15px;">
              Entrar a {settings.app_name}
            </a>
          </div>

          <div style="background:#1e293b; border:1px solid #334155; border-radius:14px; padding:16px; text-align:center; margin:20px 0;">
            <div style="font-size:11px; text-transform:uppercase; letter-spacing:0.08em; color:#94a3b8; margin-bottom:6px;">
              Código de acceso para PWA / Teléfono
            </div>
            <div style="font-size:30px; font-weight:800; letter-spacing:0.18em; color:#34d399; font-family:monospace;">
              {otp_pretty}
            </div>
          </div>

          <p style="margin:16px 0 0 0; font-size:12px; line-height:1.5; color:#94a3b8;">
            Válido por <strong>{settings.magic_link_expire_minutes} minutos</strong> y de un solo uso.
            Si el botón no funciona, copia este enlace:<br/>
            <span style="word-break:break-all; color:#64748b;">{magic_url}</span>
          </p>
        </div>
      </body>
    </html>
    """.strip()
    return subject, text_body, html_body


def _send_via_resend(to_email: str, subject: str, text_body: str, html_body: str, settings: Settings) -> bool:
    sender = _resolve_sender(settings, "resend")
    payload = {
        "from": sender,
        "to": [to_email],
        "subject": subject,
        "text": text_body,
        "html": html_body,
    }
    resp = httpx.post(
        "https://api.resend.com/emails",
        headers={
            "Authorization": f"Bearer {settings.resend_api_key.strip()}",
            "Content-Type": "application/json",
        },
        json=payload,
        timeout=12.0,
    )
    if resp.status_code >= 400:
        raise RuntimeError(f"Resend API HTTP {resp.status_code}: {resp.text[:300]}")
    return True


def _send_via_smtp(to_email: str, subject: str, text_body: str, html_body: str, settings: Settings) -> bool:
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = _resolve_sender(settings, "smtp")
    msg["To"] = to_email
    msg.set_content(text_body)
    msg.add_alternative(html_body, subtype="html")

    host = settings.smtp_host.strip()
    port = int(settings.smtp_port)

    if port == 465:
        with smtplib.SMTP_SSL(host, port, timeout=12) as server:
            if settings.smtp_user and settings.smtp_password:
                server.login(settings.smtp_user, settings.smtp_password)
            server.send_message(msg)
    else:
        with smtplib.SMTP(host, port, timeout=12) as server:
            server.ehlo()
            if settings.smtp_use_tls:
                server.starttls()
                server.ehlo()
            if settings.smtp_user and settings.smtp_password:
                server.login(settings.smtp_user, settings.smtp_password)
            server.send_message(msg)
    return True


def send_magic_link_email(to_email: str, magic_url: str, otp_code: str, settings: Settings) -> Tuple[bool, str]:
    """
    Envía el Magic Link + código de 6 dígitos usando el proveedor activo (Resend o SMTP).
    Retorna (enviado, proveedor_usado).
    """
    provider = settings.active_email_provider
    if provider == "none":
        return False, "none"

    subject, text_body, html_body = _build_magic_link_email_bodies(magic_url, otp_code, settings)
    if provider == "resend":
        return _send_via_resend(to_email, subject, text_body, html_body, settings), "resend"
    if provider == "smtp":
        return _send_via_smtp(to_email, subject, text_body, html_body, settings), "smtp"
    return False, "none"


def validate_production_security(settings: Settings) -> list[str]:
    """Audita configuración crítica al iniciar en producción y registra advertencias claras."""
    warnings: list[str] = []
    if not settings.is_production:
        return warnings

    if (
        settings.jwt_secret_key == DEFAULT_DEV_JWT_SECRET
        or len(settings.jwt_secret_key.strip()) < 32
    ):
        warnings.append(
            "JWT_SECRET_KEY usa un valor por defecto o menor a 32 caracteres. "
            "Genera uno seguro con: docker compose exec backend python -m app.cli generate-secret"
        )
    if not settings.app_base_url.strip().lower().startswith("https://"):
        warnings.append(
            f"APP_BASE_URL ({settings.app_base_url}) no usa HTTPS. "
            "Las cookies Secure en producción requieren https:// (ej. https://app.migueltafuro.com)."
        )
    if settings.active_email_provider == "none":
        warnings.append(
            "No hay proveedor de correo configurado (RESEND_API_KEY o SMTP_HOST). "
            "Los Magic Links no podrán enviarse por correo en producción."
        )
    for w in warnings:
        logger.warning("SECURITY CHECK [production]: %s", w)
    return warnings


def _prune_old_tokens(db: Session) -> None:
    cutoff = datetime.now(timezone.utc) - timedelta(hours=24)
    db.query(MagicLinkToken).filter(MagicLinkToken.creado_en < cutoff).delete(synchronize_session=False)


def _check_rate_limit(email: str, db: Session, settings: Settings) -> None:
    if not (settings.is_production and settings.magic_link_rate_limit_enabled):
        return
    now = datetime.now(timezone.utc)
    window_start = now - timedelta(minutes=RATE_LIMIT_WINDOW_MINUTES)
    recent = (
        db.query(MagicLinkToken)
        .filter(MagicLinkToken.email == email, MagicLinkToken.creado_en >= window_start)
        .order_by(MagicLinkToken.creado_en.desc())
        .all()
    )
    if recent:
        last_created = _as_utc(recent[0].creado_en)
        elapsed = (now - last_created).total_seconds()
        if elapsed < RATE_LIMIT_COOLDOWN_SECONDS:
            wait_s = max(1, int(RATE_LIMIT_COOLDOWN_SECONDS - elapsed))
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Espera {wait_s} segundos antes de solicitar otro enlace.",
            )
    if len(recent) >= RATE_LIMIT_MAX_REQUESTS:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Demasiadas solicitudes recientes. Intenta nuevamente en unos minutos.",
        )


def create_magic_link_credentials(
    email: str,
    db: Session,
    settings: Settings,
) -> Tuple[str, str]:
    """Crea y persiste un nuevo par (magic_url, otp_code) de un solo uso."""
    _prune_old_tokens(db)
    raw_token = secrets.token_urlsafe(32)
    otp_code = f"{secrets.randbelow(1_000_000):06d}"
    expires_at = datetime.now(timezone.utc) + timedelta(minutes=settings.magic_link_expire_minutes)

    db.add(
        MagicLinkToken(
            email=email,
            token_hash=_hash_value(raw_token),
            otp_hash=_hash_value(otp_code),
            otp_intentos=0,
            expira_en=expires_at,
            usado=False,
        )
    )
    db.commit()

    base_url = settings.app_base_url.rstrip("/")
    magic_url = f"{base_url}/?token={raw_token}"
    return magic_url, otp_code


def request_magic_link(
    email: str,
    db: Session,
    settings: Settings,
) -> Tuple[Optional[str], Optional[str], bool]:
    """
    Genera un Magic Link + código de 6 dígitos para un correo administrador autorizado.
    Retorna (dev_magic_link, dev_otp_code, email_sent).
    En producción NUNCA expone dev_magic_link ni dev_otp_code ni los escribe en logs.
    """
    normalized_input = email.strip().lower()
    if normalized_input not in settings.authorized_admin_emails:
        logger.warning("Intento de Magic Link para correo no autorizado.")
        return None, None, False

    _check_rate_limit(normalized_input, db, settings)
    magic_url, otp_code = create_magic_link_credentials(normalized_input, db, settings)

    sent = False
    provider = "none"
    try:
        sent, provider = send_magic_link_email(normalized_input, magic_url, otp_code, settings)
    except Exception as exc:
        logger.error("Error enviando Magic Link por correo (%s): %s", settings.active_email_provider, exc)

    if sent:
        logger.info("Magic Link enviado vía %s a correo autorizado.", provider)
        return None, None, True

    if not settings.is_production:
        logger.info("MAGIC LINK [local]: %s | OTP: %s", magic_url, otp_code)
        return magic_url, otp_code, False

    logger.error(
        "No se pudo enviar el Magic Link en producción (proveedor=%s). "
        "Verifica RESEND_API_KEY o SMTP_* en .env o ejecuta: python -m app.cli check",
        settings.active_email_provider,
    )
    return None, None, False


def _issue_session_jwt(email: str, settings: Settings) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": email,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(days=settings.jwt_expire_days)).timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm="HS256")


def verify_magic_link_token(raw_token: str, db: Session, settings: Settings) -> Tuple[str, str]:
    """Valida y consume el token de un solo uso y emite (jwt_token, email)."""
    token_hash = _hash_value(raw_token.strip())
    record = db.query(MagicLinkToken).filter_by(token_hash=token_hash).with_for_update().first()

    if not record or record.usado:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="El enlace de acceso es inválido o ya fue utilizado.",
        )

    if datetime.now(timezone.utc) > _as_utc(record.expira_en):
        record.usado = True
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="El enlace de acceso expiró. Solicita uno nuevo.",
        )

    record.usado = True
    db.commit()
    return _issue_session_jwt(record.email, settings), record.email


def verify_magic_link_code(email: str, code: str, db: Session, settings: Settings) -> Tuple[str, str]:
    """Valida y consume el código de 6 dígitos (ideal para PWA instalada en móvil)."""
    normalized_email = email.strip().lower()
    if normalized_email not in settings.authorized_admin_emails:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Código inválido o expirado.",
        )

    digits = "".join(ch for ch in code if ch.isdigit())
    if len(digits) != 6:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El código debe tener 6 dígitos.",
        )

    record = (
        db.query(MagicLinkToken)
        .filter(
            MagicLinkToken.email == normalized_email,
            MagicLinkToken.usado.is_(False),
            MagicLinkToken.otp_hash.is_not(None),
        )
        .order_by(MagicLinkToken.id.desc())
        .with_for_update()
        .first()
    )
    if not record:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="No hay un código activo. Solicita un nuevo Magic Link.",
        )

    if datetime.now(timezone.utc) > _as_utc(record.expira_en):
        record.usado = True
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="El código expiró. Solicita un nuevo enlace.",
        )

    if record.otp_intentos >= MAX_OTP_ATTEMPTS:
        record.usado = True
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Demasiados intentos fallidos. Solicita un nuevo enlace.",
        )

    provided_hash = _hash_value(digits)
    if not hmac.compare_digest(record.otp_hash or "", provided_hash):
        record.otp_intentos += 1
        if record.otp_intentos >= MAX_OTP_ATTEMPTS:
            record.usado = True
        db.commit()
        restantes = max(0, MAX_OTP_ATTEMPTS - record.otp_intentos)
        detail = (
            "Código incorrecto. Solicita un nuevo enlace."
            if restantes == 0
            else f"Código incorrecto ({restantes} intento(s) restante(s))."
        )
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=detail)

    record.usado = True
    db.commit()
    return _issue_session_jwt(record.email, settings), record.email


def set_session_cookie(response: Response, jwt_token: str, settings: Settings) -> None:
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=jwt_token,
        httponly=True,
        secure=settings.is_production,
        samesite="lax",
        max_age=settings.jwt_expire_days * 86400,
        path="/",
    )


def clear_session_cookie(response: Response, settings: Optional[Settings] = None) -> None:
    response.delete_cookie(
        key=SESSION_COOKIE_NAME,
        path="/",
        httponly=True,
        secure=settings.is_production if settings else False,
        samesite="lax",
    )


def get_current_admin(
    request: Request,
    avila_session: Optional[str] = Cookie(default=None),
    settings: Settings = Depends(get_settings),
) -> str:
    """Dependencia FastAPI que exige sesión válida vía cookie HttpOnly o Bearer token."""
    token = avila_session
    if not token:
        auth_header = request.headers.get("Authorization", "")
        if auth_header.startswith("Bearer "):
            token = auth_header.split(" ", 1)[1].strip()

    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sesión requerida. Inicia sesión con tu Magic Link.",
        )

    try:
        decoded = jwt.decode(token, settings.jwt_secret_key, algorithms=["HS256"])
        email = decoded.get("sub")
        if not email or email.lower() not in settings.authorized_admin_emails:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Sesión no autorizada.",
            )
        return email
    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Tu sesión expiró. Solicita un nuevo Magic Link.",
        )
    except jwt.InvalidTokenError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token de sesión inválido.",
        )
