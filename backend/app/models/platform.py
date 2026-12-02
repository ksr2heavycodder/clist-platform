"""
models/platform.py – Platform Model
=====================================
Supported coding platforms (Codeforces, LeetCode, CodeChef).

Why a separate table?
  - Agar hum future mein naya platform add karein (HackerRank, AtCoder),
    we just insert a new row – no code change needed.
  - coding_profiles table foreign key se platform_id use karta hai.
  - DRY principle: platform name ek jagah define hota hai.
"""

from datetime import datetime
from sqlalchemy import Column, Integer, String, Boolean, DateTime, Text
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.database import Base


class Platform(Base):
    __tablename__ = "platforms"

    id = Column(Integer, primary_key=True, autoincrement=True)

    # ── Platform Identity ─────────────────────────────────
    name = Column(
        String(50),
        unique=True,
        nullable=False,
        comment="e.g. Codeforces, LeetCode, CodeChef",
    )
    slug = Column(
        String(30),
        unique=True,
        nullable=False,
        index=True,
        comment="URL-safe identifier, e.g. 'codeforces', 'leetcode', 'codechef'",
    )
    base_url = Column(
        String(255),
        nullable=False,
        comment="Official website URL",
    )
    api_base_url = Column(
        String(255),
        nullable=True,
        comment="API base URL if available",
    )
    logo_url = Column(Text, nullable=True)

    # ── Integration Status ────────────────────────────────
    is_active = Column(Boolean, default=True, nullable=False)
    supports_api = Column(
        Boolean,
        default=False,
        comment="True if official API integration is available",
    )
    api_notes = Column(
        Text,
        nullable=True,
        comment="Notes on API availability, rate limits, limitations",
    )

    # ── Timestamps ────────────────────────────────────────
    created_at = Column(DateTime, server_default=func.now(), nullable=False)

    # ── Relationships ─────────────────────────────────────
    coding_profiles = relationship("CodingProfile", back_populates="platform")
    contests = relationship("Contest", back_populates="platform")

    def __repr__(self):
        return f"<Platform id={self.id} slug={self.slug!r}>"


