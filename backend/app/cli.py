"""
Utilidad CLI operativa para administración y verificación de Magic Link en servidor.

Uso dentro del contenedor:
  docker compose exec backend python -m app.cli check
  docker compose exec backend python -m app.cli test-email
  docker compose exec backend python -m app.cli magic-link
  docker compose exec backend python -m app.cli generate-secret
"""

import argparse
import secrets
import sys

from sqlalchemy import text

from .config import DEFAULT_DEV_JWT_SECRET, get_settings
from .database import Base, SessionLocal, engine, ensure_schema_migrations
from .services import auth


def cmd_check() -> int:
    cfg = get_settings()
    ok = True
    print("=== Ávila Ledger — Diagnóstico de Magic Link y Producción ===")
    print(f"APP_ENV          : {cfg.app_env}")
    print(f"APP_BASE_URL     : {cfg.app_base_url}")
    print(f"ADMIN_EMAIL(s)   : {', '.join(cfg.authorized_admin_emails)}")
    print(f"Proveedor correo : {cfg.active_email_provider}")

    if cfg.jwt_secret_key == DEFAULT_DEV_JWT_SECRET or len(cfg.jwt_secret_key.strip()) < 32:
        msg = "JWT_SECRET_KEY es el valor por defecto o mide menos de 32 caracteres."
        print(f"[{'ERROR' if cfg.is_production else 'AVISO'}] {msg}")
        if cfg.is_production:
            ok = False
    else:
        print(f"[OK] JWT_SECRET_KEY segura ({len(cfg.jwt_secret_key.strip())} caracteres)")

    if cfg.is_production and not cfg.app_base_url.strip().lower().startswith("https://"):
        print("[ERROR] APP_BASE_URL debe iniciar con https:// en producción (cookies Secure).")
        ok = False
    else:
        print("[OK] APP_BASE_URL coherente con APP_ENV")

    if cfg.active_email_provider == "none":
        level = "ERROR" if cfg.is_production else "AVISO"
        print(f"[{level}] Sin proveedor de correo configurado (RESEND_API_KEY o SMTP_HOST).")
        if cfg.is_production:
            ok = False
    elif cfg.active_email_provider == "resend":
        remitente = auth._resolve_sender(cfg, "resend")
        print(f"[OK] Resend API configurado (remitente: {remitente})")
    else:
        remitente = auth._resolve_sender(cfg, "smtp")
        modo = "SSL directo (465)" if int(cfg.smtp_port) == 465 else ("STARTTLS" if cfg.smtp_use_tls else "sin TLS")
        print(f"[OK] SMTP configurado ({cfg.smtp_host}:{cfg.smtp_port}, {modo}, remitente: {remitente})")

    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        print("[OK] Conexión a base de datos operativa")
    except Exception as exc:
        print(f"[ERROR] Fallo conectando a la base de datos: {exc}")
        ok = False

    if not cfg.is_production:
        print(
            "Resultado: ENTORNO LOCAL OPERATIVO "
            "(para servidor, configura APP_ENV=production, APP_BASE_URL=https://... y RESEND_API_KEY o SMTP_*)"
        )
        return 0 if ok else 1

    print("Resultado:", "LISTO PARA PRODUCCIÓN" if ok else "REVISA LOS ERRORES ANTERIORES")
    return 0 if ok else 1


def cmd_test_email(target_email: str | None) -> int:
    cfg = get_settings()
    if cfg.active_email_provider == "none":
        print("[ERROR] Configura RESEND_API_KEY o SMTP_HOST en .env antes de probar el envío.")
        return 1

    email = (target_email or cfg.primary_admin_email).strip().lower()
    if email not in cfg.authorized_admin_emails:
        print(f"[ERROR] El correo '{email}' no está en ADMIN_EMAIL ({', '.join(cfg.authorized_admin_emails)}).")
        return 1

    Base.metadata.create_all(bind=engine)
    ensure_schema_migrations(engine)
    db = SessionLocal()
    try:
        magic_url, otp_code = auth.create_magic_link_credentials(email, db, cfg)
        sent, provider = auth.send_magic_link_email(email, magic_url, otp_code, cfg)
        if sent:
            print(f"[OK] Correo de prueba enviado vía '{provider}' a {email}.")
            print(f"     Revisa tu bandeja de entrada o spam (válido por {cfg.magic_link_expire_minutes} min).")
            return 0
        print("[ERROR] El proveedor no pudo enviar el correo.")
        return 1
    except Exception as exc:
        print(f"[ERROR] Fallo enviando correo vía '{cfg.active_email_provider}': {exc}")
        return 1
    finally:
        db.close()


def cmd_magic_link(target_email: str | None) -> int:
    """Genera un Magic Link + código de emergencia directamente desde SSH."""
    cfg = get_settings()
    email = (target_email or cfg.primary_admin_email).strip().lower()
    if email not in cfg.authorized_admin_emails:
        print(f"[ERROR] El correo '{email}' no está en ADMIN_EMAIL ({', '.join(cfg.authorized_admin_emails)}).")
        return 1

    Base.metadata.create_all(bind=engine)
    ensure_schema_migrations(engine)
    db = SessionLocal()
    try:
        magic_url, otp_code = auth.create_magic_link_credentials(email, db, cfg)
        print(f"Acceso único generado para: {email} (expira en {cfg.magic_link_expire_minutes} min)")
        print(f"Magic Link : {magic_url}")
        print(f"Código PWA : {otp_code[:3]} {otp_code[3:]}")
        return 0
    finally:
        db.close()


def cmd_generate_secret() -> int:
    print(secrets.token_urlsafe(48))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="CLI operativa de Ávila Ledger")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("check", help="Verifica que el entorno y Magic Link estén listos para producción")

    p_test = sub.add_parser("test-email", help="Envía un Magic Link real de prueba a ADMIN_EMAIL")
    p_test.add_argument("--email", default=None, help="Correo destino (debe estar en ADMIN_EMAIL)")

    p_ml = sub.add_parser("magic-link", help="Genera un Magic Link + código de emergencia por SSH")
    p_ml.add_argument("--email", default=None, help="Correo destino (debe estar en ADMIN_EMAIL)")

    sub.add_parser("generate-secret", help="Genera una JWT_SECRET_KEY criptográficamente segura")

    args = parser.parse_args()
    if args.command == "check":
        return cmd_check()
    if args.command == "test-email":
        return cmd_test_email(args.email)
    if args.command == "magic-link":
        return cmd_magic_link(args.email)
    if args.command == "generate-secret":
        return cmd_generate_secret()
    return 1


if __name__ == "__main__":
    sys.exit(main())
