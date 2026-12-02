"""
tests/conftest.py – Shared Test Fixtures
=========================================
conftest.py kya hota hai?
  - Pytest ka special file hai.
  - Yahan defined fixtures saare test files mein automatically available hote hain.
  - "Fixture" = ek function jo test ke liye setup karta hai.

Is file mein:
  - Separate in-memory SQLite database → production data NEVER touch hota.
  - TestClient → FastAPI app ko bina real server ke test karte hain.
  - test_user fixture → tests ke liye pre-registered user.

Test Database:
  - SQLite in-memory (":memory:") → sirf test run ke dauran exist karta hai.
  - Test khatam → database automatically delete ho jaata hai.
  - Har test session fresh database se start hota hai.
  - MySQL production database ko koi khatra nahi.
"""

import os
import pytest
from typing import Generator

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, Session
from sqlalchemy.pool import StaticPool

# ── Override DATABASE settings BEFORE importing app ────────────
# Yeh critical hai: .env se MySQL settings load hone se pehle
# hum test database set kar dete hain.
os.environ.setdefault("SECRET_KEY", "test-secret-key-for-pytest-must-be-32-chars-long!")
os.environ.setdefault("DB_HOST", "localhost")
os.environ.setdefault("DB_PORT", "3306")
os.environ.setdefault("DB_USER", "root")
os.environ.setdefault("DB_PASSWORD", "")
os.environ.setdefault("DB_NAME", "clist_test")

from app.database import Base, get_db
from app.main import app as fastapi_app
import app.models  # noqa – register all models

# ─────────────────────────────────────────────────────────────
# IN-MEMORY SQLITE ENGINE FOR TESTS
# ─────────────────────────────────────────────────────────────
# SQLite in-memory database kyun use karte hain?
#   1. MySQL installed nahi ho toh bhi tests chalenge.
#   2. Har test run pe fresh database milta hai.
#   3. Fast hota hai (disk I/O nahi, sab RAM mein).
#   4. Production data kabhi touch nahi hota.
#
# check_same_thread=False → SQLite ko multiple threads allow karo
# StaticPool → ek hi connection share karo (in-memory ke liye zaroorat)
TEST_DATABASE_URL = "sqlite://"  # Pure in-memory, no file

test_engine = create_engine(
    TEST_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)

TestingSessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=test_engine,
)


# ─────────────────────────────────────────────────────────────
# FIXTURES
# ─────────────────────────────────────────────────────────────

@pytest.fixture(scope="session", autouse=True)
def create_test_tables():
    """
    Test session shuru hone pe tables banao.
    Session khatam hone pe drop kar do.
    
    scope="session" → sirf ek baar run hota hai (not per test).
    autouse=True → automatically apply hota hai bina explicitly request kiye.
    """
    Base.metadata.create_all(bind=test_engine)
    yield
    Base.metadata.drop_all(bind=test_engine)


@pytest.fixture()
def db_session() -> Generator[Session, None, None]:
    """
    Har test ke liye fresh database session.
    
    Transaction rollback pattern:
      - Test shuru hone pe transaction begin karo.
      - Test khatam hone pe rollback karo (commit mat karo).
      - Isse ek test ka data doosre test pe affect nahi karta.
    """
    connection = test_engine.connect()
    transaction = connection.begin()
    session = TestingSessionLocal(bind=connection)

    yield session

    # Cleanup: rollback all changes made during the test
    session.close()
    transaction.rollback()
    connection.close()


@pytest.fixture()
def client(db_session: Session) -> Generator[TestClient, None, None]:
    """
    FastAPI TestClient with overridden database dependency.
    
    Dependency Override kya hota hai?
      - FastAPI mein hum production dependency (MySQL) ko
        test dependency (SQLite) se replace kar sakte hain.
      - fastapi_app.dependency_overrides[get_db] = override_get_db
      - Ab saare routes test DB use karenge.
    """
    def override_get_db():
        try:
            yield db_session
        finally:
            pass  # Session cleanup handled by db_session fixture

    fastapi_app.dependency_overrides[get_db] = override_get_db
    with TestClient(fastapi_app) as test_client:
        yield test_client
    fastapi_app.dependency_overrides.clear()


@pytest.fixture()
def registered_user(client: TestClient) -> dict:
    """
    Pre-registered test user.
    
    Returns the JSON response dict from /api/auth/register.
    Tests jo registered user chahiye woh is fixture use karein.
    """
    response = client.post(
        "/api/auth/register",
        json={
            "full_name": "Test User",
            "email": "testuser@example.com",
            "password": "TestPass@123",
            "username": "testuser",
        },
    )
    assert response.status_code == 201, f"Fixture setup failed: {response.json()}"
    return response.json()


@pytest.fixture()
def auth_token(client: TestClient, registered_user: dict) -> str:
    """
    Registered user ka JWT token.
    Protected endpoints test karne ke liye use karo.
    """
    response = client.post(
        "/api/auth/login",
        json={
            "email": "testuser@example.com",
            "password": "TestPass@123",
        },
    )
    assert response.status_code == 200, f"Login fixture failed: {response.json()}"
    return response.json()["access_token"]


@pytest.fixture()
def auth_headers(auth_token: str) -> dict:
    """
    Authorization headers dict.
    Use: client.get("/api/auth/me", headers=auth_headers)
    """
    return {"Authorization": f"Bearer {auth_token}"}

