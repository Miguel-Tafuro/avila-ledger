from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import declarative_base, sessionmaker
from .config import get_settings

settings = get_settings()

connect_args = {"check_same_thread": False} if settings.database_url.startswith("sqlite") else {}

engine = create_engine(
    settings.database_url,
    pool_pre_ping=True,
    connect_args=connect_args,
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def ensure_schema_migrations(db_engine=engine) -> None:
    """Aplica migraciones aditivas idempotentes (v1.1 / v1.2+) sin pérdida de datos."""
    inspector = inspect(db_engine)
    table_names = set(inspector.get_table_names())

    if "cuenta_vecino" in table_names:
        columns = {col["name"] for col in inspector.get_columns("cuenta_vecino")}
        if "etiqueta_cliente" not in columns:
            with db_engine.begin() as conn:
                conn.execute(text("ALTER TABLE cuenta_vecino ADD COLUMN etiqueta_cliente VARCHAR(120)"))

    if "detalle_cuenta_vecino" in table_names and db_engine.dialect.name == "postgresql":
        det_cols = {col["name"]: col for col in inspector.get_columns("detalle_cuenta_vecino")}
        sabor_col = det_cols.get("id_sabor_variante")
        if sabor_col and not sabor_col.get("nullable", True):
            with db_engine.begin() as conn:
                conn.execute(text("ALTER TABLE detalle_cuenta_vecino ALTER COLUMN id_sabor_variante DROP NOT NULL"))

    if "transaccion_libro_diario" in table_names:
        tx_cols = {col["name"] for col in inspector.get_columns("transaccion_libro_diario")}
        if "metadata_json" not in tx_cols:
            with db_engine.begin() as conn:
                conn.execute(text("ALTER TABLE transaccion_libro_diario ADD COLUMN metadata_json TEXT"))

    if "magic_link_token" in table_names:
        ml_cols = {col["name"] for col in inspector.get_columns("magic_link_token")}
        if "otp_hash" not in ml_cols:
            with db_engine.begin() as conn:
                conn.execute(text("ALTER TABLE magic_link_token ADD COLUMN otp_hash VARCHAR(128)"))
        if "otp_intentos" not in ml_cols:
            with db_engine.begin() as conn:
                conn.execute(text("ALTER TABLE magic_link_token ADD COLUMN otp_intentos INTEGER NOT NULL DEFAULT 0"))


def get_db():
    """Inyecta una sesión SQLAlchemy por petición y garantiza su cierre."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
