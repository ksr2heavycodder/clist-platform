"""
Alembic env.py – Migration Environment Configuration
=====================================================
Alembic kya karta hai?
  - Database schema changes ko version-control karta hai.
  - Jaise Git code ke liye hai, Alembic database ke liye hai.
  - "Migration" = ek script jo schema change karta hai.
  
Workflow:
  1. Model change karo (e.g., naya column add karo)
  2. alembic revision --autogenerate -m "add column"
  3. Alembic detect karta hai kya change hua
  4. alembic upgrade head – change apply karo MySQL pe

env.py:
  - Alembic ko batata hai kahan se DB URL aaye
  - Kaise models detect kare (target_metadata)
"""

import os
import sys
from logging.config import fileConfig

from sqlalchemy import engine_from_config, pool
from alembic import context

# Add backend/ to path so we can import app.*
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.config import settings
from app.database import Base
import app.models  # noqa – import all models so Alembic sees them

# Alembic Config object (reads alembic.ini)
config = context.config

# Override sqlalchemy.url with our dynamic DATABASE_URL
DATABASE_URL = (
    f"mysql+pymysql://{settings.DB_USER}:{settings.DB_PASSWORD}"
    f"@{settings.DB_HOST}:{settings.DB_PORT}/{settings.DB_NAME}"
    f"?charset=utf8mb4"
)
config.set_main_option("sqlalchemy.url", DATABASE_URL)

# Setup logging from alembic.ini
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# This is what Alembic compares against to detect changes
target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """
    'Offline' mode: generate SQL script without connecting to DB.
    Useful for reviewing what will change before applying.
    """
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """
    'Online' mode: connect to DB and apply migrations immediately.
    This is what 'alembic upgrade head' uses.
    """
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()

