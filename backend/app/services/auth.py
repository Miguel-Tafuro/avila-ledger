import hashlib
import logging
import secrets
import smtplib
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from typing import Optional

import jwt
from fastapi import Cookie, Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from ..config import Settings, get_settings
from ..database import get_db
from ..models import MagicLinkToken

logger = logging.getLogger("avila_ledger.auth")
SESSION_COOKIE_NAME = "avila_session"


def _hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def _send_magic_link_email(to_email: str, magic_url: str, settings: Settings) -> bool:
    """Envía el enlace mágico vía SMTP cuando el servidor de correo está configurado."""
    if not settings.smtp_host.strip():
        return False

    msg = EmailMessage()
    msg["Subject"] = f"Tu acceso a {settings.app_name}"
    msg["From"] = settings.smtp_from or settings.smtp_user or settings.admin_email
    msg["To"] = to_email
    msg.set_content(
        f"Hola,\n\nUsa este enlace único (válido por {settings.magic_link_expire_minutes} minutos) "
        f"para entrar a {settings.app_name}:\n\n{magic_url}\n\n"
        f"Si no solicitaste este acceso, ignora este mensaje."
    )
    msg.add_alternative(
        f"""
        <html>
          <body style="font-family: Inter, Arial, sans-serif; background:#0f172a; color:#f8fafc; padding:24px;">
            <div style="max-width:480px; margin:auto; background:#1e293b; border-radius:16px; padding:24px; border:1px solid #334155;">
              <h2 style="margin-top:0; color:#34d399;">{settings.app_name}</h2>
              <p>Haz clic en el botón para iniciar sesión de forma segura (expira en {settings.magic_link_expire_minutes} min):</p>
              <p style="margin:24px 0;">
                <a href="{magic_url}" style="background:#10b981; color:#022c22; padding:12px 20px; border-radius:10px; text-decoration:none; font-weight:700;">
                  Entrar a {settings.app_name}
                </a>
              </p>
              <p style="font-size:12px; color:#94a3b8;">Si el botón no funciona, copia este enlace:<br/>{magic_url}</p>
            </div>
          </body>
        </html>
        """,
        subtype="html",
    )

    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as server:
        if settings.smtp_use_tls:
            server.starttls()
        if settings.smtp_user and settings.smtp_password:
            server.login(settings.smtp_user, settings.smtp_password)
        server.send_message(msg)
    return True


def request_magic_link(email: str, db: Session, settings: Settings) -> Optional[str]:
    """
    Genera un Magic Link de un solo uso para el correo administrador autorizado.
    Retorna el enlace directo solo en entorno local sin SMTP configurado.
    """
    normalized_input = email.strip().lower()
    normalized_admin = settings.admin_email.strip().lower()

    if normalized_input != normalized_admin:
        logger.warning("Intento de Magic Link para correo no autorizado.")
        return None

    raw_token = secrets.token_urlsafe(32)
    token_hash = _hash_token(raw_token)
    expires_at = datetime.now(timezone.utc) + timedelta(minutes=settings.magic_link_expire_minutes)

    db.add(
        MagicLinkToken(
            email=normalized_admin,
            token_hash=token_hash,
            expira_en=expires_at,
            usado=False,
        )
    )
    db.commit()

    base_url = settings.app_base_url.rstrip("/")
    magic_url = f"{base_url}/?token={raw_token}"

    sent = False
    try:
        sent = _send_magic_link_email(normalized_admin, magic_url, settings)
    except Exception as exc:
        logger.error("Error enviando correo SMTP de Magic Link: %s", exc)

    if not sent:
        logger.info("MAGIC LINK [%s]: %s", settings.app_env, magic_url)

    if settings.app_env.lower() == "local" and not sent:
        return magic_url
    return None


def verify_magic_link_token(raw_token: str, db: Session, settings: Settings) -> str:
    """Valida y consume el token de un solo uso y emite un JWT de sesión."""
    token_hash = _hash_token(raw_token.strip())
    record = db.query(MagicLinkToken).filter_by(token_hash=token_hash).first()

    if not record or record.usado:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="El enlace de acceso es inválido o ya fue utilizado.",
        )

    expira = record.expira_en
    if expira.tzinfo is None:
        expira = expira.replace(tzinfo=timezone.utc)

    if datetime.now(timezone.utc) > expira:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="El enlace de acceso expiró. Solicita uno nuevo.",
        )

    record.usado = True
    db.commit()

    now = datetime.now(timezone.utc)
    payload = {
        "sub": record.email,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(days=settings.jwt_expire_days)).timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm="HS256")


def set_session_cookie(response: Response, jwt_token: str, settings: Settings) -> None:
    is_prod = settings.app_env.lower() == "production"
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=jwt_token,
        httponly=True,
        secure=is_prod,
        samesite="lax",
        max_age=settings.jwt_expire_days * 86400,
        path="/",
    )


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(key=SESSION_COOKIE_NAME, path="/")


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
        if not email or email.lower() != settings.admin_email.strip().lower():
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
