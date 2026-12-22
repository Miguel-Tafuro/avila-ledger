from functools import lru_cache
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_DEV_JWT_SECRET = "dev_only_change_in_production_min_32_chars_secret"


class Settings(BaseSettings):
    """Configuración tipada cargada desde variables de entorno (.env)."""

    app_name: str = "Ávila Ledger"
    app_env: str = "local"  # 'local' | 'production'
    app_base_url: str = "http://localhost:8080"
    database_url: str = "postgresql://avila_user:avila_local_pass@db:5432/avila_ledger_db"

    jwt_secret_key: str = DEFAULT_DEV_JWT_SECRET
    jwt_expire_days: int = 30
    magic_link_expire_minutes: int = 15
    magic_link_rate_limit_enabled: bool = True

    # Admite uno o varios correos separados por coma: "dueño@dominio.com,socio@dominio.com"
    admin_email: str = "admin@migueltafuro.com"
    negocio_nombre: str = "Lomas del Ávila"
    negocio_whatsapp: str = "+584120000000"

    pago_movil_alias_default: str = "Cuenta Principal"
    pago_movil_banco_default: str = "Banco (Configurar)"
    pago_movil_cedula_default: str = "V-00000000"
    pago_movil_telefono_default: str = "04120000000"

    # Proveedor de correo para Magic Link: 'auto' | 'resend' | 'smtp'
    email_provider: str = "auto"
    email_from: str = ""

    # Opción 1 (Recomendada en servidor/VPS): Resend API (HTTPS puerto 443)
    resend_api_key: str = ""

    # Opción 2: SMTP tradicional (STARTTLS puerto 587 o SSL puerto 465)
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    smtp_use_tls: bool = True

    cors_origins: str = "http://localhost:5173,http://localhost:8080,https://app.migueltafuro.com"

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    @property
    def is_production(self) -> bool:
        return self.app_env.strip().lower() == "production"

    @property
    def authorized_admin_emails(self) -> List[str]:
        return [e.strip().lower() for e in self.admin_email.split(",") if e.strip()]

    @property
    def primary_admin_email(self) -> str:
        emails = self.authorized_admin_emails
        return emails[0] if emails else "admin@migueltafuro.com"

    @property
    def effective_cors_origins(self) -> List[str]:
        origins = [o.strip().rstrip("/") for o in self.cors_origins.split(",") if o.strip()]
        base = self.app_base_url.strip().rstrip("/")
        if base and base not in origins:
            origins.append(base)
        return origins

    @property
    def active_email_provider(self) -> str:
        pref = self.email_provider.strip().lower()
        has_resend = bool(self.resend_api_key.strip())
        has_smtp = bool(self.smtp_host.strip())
        if pref == "resend":
            return "resend" if has_resend else "none"
        if pref == "smtp":
            return "smtp" if has_smtp else "none"
        if has_resend:
            return "resend"
        if has_smtp:
            return "smtp"
        return "none"


@lru_cache
def get_settings() -> Settings:
    return Settings()
