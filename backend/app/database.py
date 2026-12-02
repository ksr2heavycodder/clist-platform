"""
database.py – CList Database Connection Module
===============================================
Yahan hum MySQL se connection banate hain using SQLAlchemy.

SQLAlchemy kya hai?
  - Ek Python ORM (Object-Relational Mapper) hai.
  - Iska matlab: hum Python classes likhte hain, aur SQLAlchemy
    automatically SQL queries generate karta hai.
  - Direct SQL likhne ki zaroorat nahi padti (but we still can).

Flow:
  1. .env file se DATABASE_URL padho
  2. SQLAlchemy engine banao (yeh actual MySQL connection pool hai)
  3. SessionLocal banao (har request ke liye ek session)
  4. Base class banao (saare models is Base se inherit karenge)
"""

import sys
from sqlalchemy import create_engine, text
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
from sqlalchemy.exc import OperationalError

from app.config import settings

# ─────────────────────────────────────────────────────────────
# DATABASE URL
# ─────────────────────────────────────────────────────────────
# Format: dialect+driver://username:password@host:port/database
# We use pymysql as the pure-Python MySQL driver.
DATABASE_URL = (
    f"mysql+pymysql://{settings.DB_USER}:{settings.DB_PASSWORD}"
    f"@{settings.DB_HOST}:{settings.DB_PORT}/{settings.DB_NAME}"
    f"?charset=utf8mb4"
)

# ─────────────────────────────────────────────────────────────
# ENGINE
# ─────────────────────────────────────────────────────────────
# Enable SSL automatically for cloud MySQL (e.g. Aiven) unless DB_SSL=False,
# while allowing local non-SSL MySQL when DB_HOST is localhost/127.0.0.1.
_use_ssl = (
    settings.DB_SSL
    if settings.DB_SSL is not None
    else settings.DB_HOST not in ("localhost", "127.0.0.1", "")
)
_connect_args: dict = {"connect_timeout": 10}
if _use_ssl:
    _connect_args["ssl"] = {}

engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True,
    pool_recycle=280,
    pool_size=5,
    max_overflow=10,
    pool_timeout=30,
    connect_args=_connect_args,
    echo=settings.DEBUG,  # Print SQL queries in debug mode
)

# ─────────────────────────────────────────────────────────────
# SESSION FACTORY
# ─────────────────────────────────────────────────────────────
# SessionLocal() → creates a new database session.
# autocommit=False → we control when to commit (good practice).
# autoflush=False  → don't auto-flush before every query.
SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
)

# ─────────────────────────────────────────────────────────────
# BASE CLASS
# ─────────────────────────────────────────────────────────────
# All SQLAlchemy models will inherit from this Base.
# It keeps track of all table definitions.
Base = declarative_base()


# ─────────────────────────────────────────────────────────────
# DEPENDENCY – used in FastAPI route handlers
# ─────────────────────────────────────────────────────────────
def get_db():
    """
    FastAPI dependency that provides a database session per request.
    
    Usage in a route:
        @router.get("/items")
        def get_items(db: Session = Depends(get_db)):
            ...
    
    The 'yield' makes it a generator – FastAPI will:
      1. Call get_db(), get a Session
      2. Pass it to your route handler
      3. After the response, resume here and close the session
    
    try/finally ensures the session is ALWAYS closed, even on error.
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# ─────────────────────────────────────────────────────────────
# CONNECTION TEST
# ─────────────────────────────────────────────────────────────
def test_connection() -> bool:
    """
    Test if the database is reachable.
    Returns True on success, False on failure.
    Run this with: python -m app.database
    """
    try:
        with engine.connect() as conn:
            # text() wraps a raw SQL string safely
            result = conn.execute(text("SELECT 1"))
            result.fetchone()
        return True
    except Exception as e:
        print(f"❌ Database connection failed: {e}")
        return False


# ─────────────────────────────────────────────────────────────
# ENTRYPOINT – run directly to test connection
# ─────────────────────────────────────────────────────────────
if __name__ == "__main__":
    from rich.console import Console
    from rich.panel import Panel

    console = Console()
    console.print(Panel("[bold cyan]CList – Database Connection Test[/bold cyan]"))
    console.print(f"[dim]Connecting to:[/dim] [yellow]{settings.DB_HOST}:{settings.DB_PORT}/{settings.DB_NAME}[/yellow]")

    if test_connection():
        console.print("[bold green]✅ Database connection successful![/bold green]")
        sys.exit(0)
    else:
        console.print("[bold red]❌ Database connection failed. Check your .env settings.[/bold red]")
        sys.exit(1)

