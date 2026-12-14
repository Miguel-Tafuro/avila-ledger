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
    """Aplica migraciones aditivas idempotentes (v1.1+) sin pérdida de datos."""
    inspector = inspect(db_engine)
    if "cuenta_vecino" in inspector.get_table_names():
        columns = {col["name"] for col in inspector.get_columns("cuenta_vecino")}
        if "etiqueta_cliente" not in columns:
            with db_engine.begin() as conn:
                conn.execute(text("ALTER TABLE cuenta_vecino ADD COLUMN etiqueta_cliente VARCHAR(120)"))


def get_db():
    """Inyecta una sesión SQLAlchemy por petición y garantiza su cierre."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
