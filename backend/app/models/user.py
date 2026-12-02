"""
models/user.py – User Model
============================
Registered users of the CList platform.

Columns explained:
  - id          : Primary key (auto-increment)
  - username    : Unique handle (like @username)
  - email       : Unique email for login
  - password_hash: Hashed password (never store plain text!)
  - full_name   : Optional display name
  - is_active   : Soft-delete / account suspension flag
  - is_verified : Email verification status
  - avatar_url  : Profile picture URL
  - created_at  : When did they register?
  - updated_at  : Last profile update
"""

from datetime import datetime
from sqlalchemy import Column, Integer, String, Boolean, DateTime, Text
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.database import Base


class User(Base):
    """
    SQLAlchemy model = Python class + SQL table, ek saath.
    
    __tablename__ = actual MySQL table naam
    Column(...) = ek column define karta hai
    """
    __tablename__ = "users"

    # ── Primary Key ───────────────────────────────────────
    id = Column(Integer, primary_key=True, index=True, autoincrement=True)

    # ── Identity ─────────────────────────────────────────
    username = Column(
        String(50),
        unique=True,
        nullable=False,
        index=True,
        comment="Unique username handle, e.g. john_doe",
    )
    email = Column(
        String(255),
        unique=True,
        nullable=False,
        index=True,
        comment="Login email address",
    )

    # ── Security ──────────────────────────────────────────
    # NEVER store raw password. Always bcrypt hash.
    password_hash = Column(
        String(255),
        nullable=False,
        comment="bcrypt hashed password",
    )

    # ── Profile ───────────────────────────────────────────
    full_name = Column(String(100), nullable=True)
    avatar_url = Column(Text, nullable=True)
    bio = Column(Text, nullable=True)

    # ── Status Flags ──────────────────────────────────────
    is_active = Column(Boolean, default=True, nullable=False)
    is_verified = Column(Boolean, default=False, nullable=False)

    # ── Timestamps ────────────────────────────────────────
    # server_default=func.now() → MySQL sets the value automatically
    # onupdate=func.now() → MySQL updates it on every row change
    created_at = Column(
        DateTime,
        server_default=func.now(),
        nullable=False,
        comment="Registration timestamp",
    )
    updated_at = Column(
        DateTime,
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
        comment="Last profile update timestamp",
    )

    # ── Relationships ─────────────────────────────────────
    # "back_populates" creates a two-way link between tables.
    # e.g., user.coding_profiles returns all linked profiles.
    coding_profiles = relationship(
        "CodingProfile",
        back_populates="user",
        cascade="all, delete-orphan",  # Delete profiles when user is deleted
    )
    sync_logs = relationship(
        "SyncLog",
        back_populates="user",
        cascade="all, delete-orphan",
    )

    def __repr__(self):
        return f"<User id={self.id} username={self.username!r}>"


