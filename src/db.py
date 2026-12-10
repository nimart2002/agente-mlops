"""Conexión a PostgreSQL y sesión de base de datos (SQLModel)."""

from sqlmodel import Session, SQLModel, create_engine

from config import DATABASE_URL

if not DATABASE_URL:
    raise RuntimeError(
        "Falta DATABASE_URL. Copia .env.example a .env y rellénala con la "
        "External Database URL de tu Postgres de Render."
    )

engine = create_engine(DATABASE_URL, echo=False)


def crear_tablas() -> None:
    """Crea las tablas que no existan todavía (no migra, solo crea)."""
    SQLModel.metadata.create_all(engine)


def get_session():
    with Session(engine) as session:
        yield session