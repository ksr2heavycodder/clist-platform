"""
models/coding_profile.py – CodingProfile Model
===============================================
Links a CList user to their account on a coding platform.

One user can have MULTIPLE profiles (one per platform):
  user_id=1 → Codeforces: "tourist"
  user_id=1 → LeetCode: "lee215"
  user_id=1 → CodeChef: "gennady"

Unique constraint: (user_id, platform_id) → ek user ek platform pe
  sirf ek profile connect kar sakta hai.

Ratings are nullable because:
  - CodeChef unrated users ka rating nahi hota.
  - LeetCode contests optional hain.
"""

from datetime import datetime
from sqlalchemy import (
    Column, Integer, String, BigInteger, DateTime,
    Boolean, Text, ForeignKey, UniqueConstraint
)
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.database import Base


class CodingProfile(Base):
    __tablename__ = "coding_profiles"

    # ── Primary Key ───────────────────────────────────────
    id = Column(Integer, primary_key=True, autoincrement=True)

    # ── Foreign Keys ─────────────────────────────────────
    # ON DELETE CASCADE → agar user delete ho, profile bhi delete ho
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    platform_id = Column(
        Integer,
        ForeignKey("platforms.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    # ── Profile Identity ──────────────────────────────────
    platform_username = Column(
        String(100),
        nullable=False,
        comment="Username on that specific platform",
    )
    profile_url = Column(Text, nullable=True)

    # ── Rating Data ───────────────────────────────────────
    # nullable=True because not all platforms have ratings
    current_rating = Column(Integer, nullable=True)
    max_rating = Column(Integer, nullable=True)
    rating_title = Column(
        String(50),
        nullable=True,
        comment="e.g. Expert, Master, Grandmaster on Codeforces",
    )
    global_rank = Column(BigInteger, nullable=True)
    country_rank = Column(BigInteger, nullable=True)

    # ── Problem Stats ─────────────────────────────────────
    problems_solved = Column(Integer, default=0, nullable=False)
    total_submissions = Column(Integer, default=0, nullable=False)
    acceptance_rate = Column(
        String(10),
        nullable=True,
        comment="e.g. '72.5%'",
    )

    # ── Contest Stats ─────────────────────────────────────
    contests_participated = Column(Integer, default=0, nullable=False)

    # ── Sync Status ───────────────────────────────────────
    is_verified = Column(
        Boolean,
        default=False,
        comment="Was the username verified to exist on the platform?",
    )
    last_synced_at = Column(
        DateTime,
        nullable=True,
        comment="Last time we fetched data from the platform API",
    )
    sync_status = Column(
        String(20),
        default="pending",
        comment="pending | syncing | success | failed | manual",
    )
    sync_error = Column(
        Text,
        nullable=True,
        comment="Last sync error message, if any",
    )

    # ── Timestamps ────────────────────────────────────────
    created_at = Column(DateTime, server_default=func.now(), nullable=False)
    updated_at = Column(
        DateTime,
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    # ── Unique Constraint ─────────────────────────────────
    # Composite unique constraint: same user can't add same platform twice
    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "platform_id",
            name="uq_user_platform",
        ),
    )

    # ── Relationships ─────────────────────────────────────
    user = relationship("User", back_populates="coding_profiles")
    platform = relationship("Platform", back_populates="coding_profiles")
    submissions = relationship(
        "Submission",
        back_populates="coding_profile",
        cascade="all, delete-orphan",
    )
    contest_participations = relationship(
        "ContestParticipation",
        back_populates="coding_profile",
        cascade="all, delete-orphan",
    )
    rating_history = relationship(
        "RatingHistory",
        back_populates="coding_profile",
        cascade="all, delete-orphan",
    )

    def __repr__(self):
        return (
            f"<CodingProfile id={self.id} "
            f"user_id={self.user_id} "
            f"username={self.platform_username!r}>"
        )


