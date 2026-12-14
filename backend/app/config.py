from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Configuración tipada cargada desde variables de entorno (.env)."""

    app_name: str = "Ávila Ledger"
    app_env: str = "local"  # 'local' | 'production'
    app_base_url: str = "http://localhost:8080"
    database_url: str = "postgresql://avila_user:avila_local_pass@db:5432/avila_ledger_db"

    jwt_secret_key: str = "dev_only_change_in_production_min_32_chars_secret"
    jwt_expire_days: int = 30
    magic_link_expire_minutes: int = 15

    admin_email: str = "admin@migueltafuro.com"
    negocio_nombre: str = "Lomas del Ávila"
    negocio_whatsapp: str = "+584120000000"

    pago_movil_alias_default: str = "Cuenta Principal"
    pago_movil_banco_default: str = "Banco (Configurar)"
    pago_movil_cedula_default: str = "V-00000000"
    pago_movil_telefono_default: str = "04120000000"

    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    smtp_use_tls: bool = True

    cors_origins: str = "http://localhost:5173,http://localhost:8080,https://app.migueltafuro.com"

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")


@lru_cache
def get_settings() -> Settings:
    return Settings()
