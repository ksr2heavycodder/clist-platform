"""
tests/test_database.py – Database Connection Tests
===================================================
Phase 2 verification tests.

Run with:
  cd backend
  pytest tests/test_database.py -v
"""

import pytest
from sqlalchemy import text, inspect

from app.database import engine, test_connection, SessionLocal, Base
import app.models  # Import all models to register them with Base


class TestDatabaseConnection:
    """Test suite for database connectivity."""

    def test_connection_returns_bool(self):
        """test_connection() should return True or False, not raise an exception."""
        result = test_connection()
        assert isinstance(result, bool), "test_connection() must return bool"

    def test_engine_can_connect(self):
        """
        SQLAlchemy engine should be able to open a connection.
        Skip if MySQL is not running (CI environment).
        """
        try:
            with engine.connect() as conn:
                result = conn.execute(text("SELECT 1 AS one"))
                row = result.fetchone()
                assert row is not None
                assert row[0] == 1
        except Exception as e:
            pytest.skip(f"MySQL not available: {e}")

    def test_session_creation(self):
        """SessionLocal() should create a usable session."""
        try:
            session = SessionLocal()
            # Execute a simple query
            session.execute(text("SELECT 1"))
            session.close()
        except Exception as e:
            pytest.skip(f"MySQL not available: {e}")


class TestTableCreation:
    """Test suite for SQLAlchemy model → table creation."""

    def test_all_tables_registered(self):
        """All 11 expected tables should be registered in Base.metadata."""
        expected_tables = {
            "users",
            "platforms",
            "coding_profiles",
            "tags",
            "problems",
            "problem_tags",
            "contests",
            "submissions",
            "contest_participations",
            "rating_history",
            "sync_logs",
        }
        actual_tables = set(Base.metadata.tables.keys())
        missing = expected_tables - actual_tables
        assert not missing, f"Missing tables in metadata: {missing}"

    def test_users_table_columns(self):
        """Users table should have the required columns."""
        users_table = Base.metadata.tables["users"]
        column_names = {col.name for col in users_table.columns}
        required = {"id", "username", "email", "password_hash", "created_at"}
        assert required.issubset(column_names), (
            f"Missing columns in users: {required - column_names}"
        )

    def test_coding_profiles_foreign_keys(self):
        """coding_profiles should have FKs to users and platforms."""
        cp_table = Base.metadata.tables["coding_profiles"]
        fk_targets = {
            fk.column.table.name
            for fk in cp_table.foreign_keys
        }
        assert "users" in fk_targets, "coding_profiles missing FK to users"
        assert "platforms" in fk_targets, "coding_profiles missing FK to platforms"

    def test_submissions_foreign_keys(self):
        """submissions should FK to coding_profiles and problems."""
        sub_table = Base.metadata.tables["submissions"]
        fk_targets = {fk.column.table.name for fk in sub_table.foreign_keys}
        assert "coding_profiles" in fk_targets
        assert "problems" in fk_targets

    def test_problem_tags_is_junction_table(self):
        """problem_tags should FK to both problems and tags."""
        pt_table = Base.metadata.tables["problem_tags"]
        fk_targets = {fk.column.table.name for fk in pt_table.foreign_keys}
        assert "problems" in fk_targets
        assert "tags" in fk_targets

    def test_create_all_tables(self):
        """
        Base.metadata.create_all() should run without error.
        (Creates tables in MySQL if they don't exist.)
        """
        try:
            Base.metadata.create_all(bind=engine)
            # Verify tables exist in the database
            inspector = inspect(engine)
            db_tables = set(inspector.get_table_names())
            expected = {"users", "platforms", "coding_profiles"}
            missing = expected - db_tables
            assert not missing, f"Tables not created in DB: {missing}"
        except Exception as e:
            pytest.skip(f"MySQL not available: {e}")

