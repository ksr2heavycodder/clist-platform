"""
models/contest.py – Contest and ContestParticipation Models
============================================================
Two tables:

1. contests              – Contest catalog (from platforms)
2. contest_participations – User's participation records per contest

Relationship:
  User → (via coding_profile) → ContestParticipation → Contest
"""

from datetime import datetime
from sqlalchemy import (
    Column, Integer, String, BigInteger, DateTime,
    Boolean, Text, ForeignKey, Enum, Float, UniqueConstraint
)
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
import enum

from app.database import Base


class ContestType(str, enum.Enum):
    """Contest format types."""
    ICPC = "icpc"           # Team-based, IOI/ICPC format
    IOI = "ioi"             # Individual, partial scoring
    CF_RATED = "cf_rated"   # Codeforces rated round
    CF_UNRATED = "cf_unrated"
    LC_WEEKLY = "lc_weekly" # LeetCode weekly contest
    LC_BIWEEKLY = "lc_biweekly"
    CC_LONG = "cc_long"     # CodeChef long challenge
    CC_SHORT = "cc_short"
    OTHER = "other"


# ─────────────────────────────────────────────────────────────
# CONTEST MODEL
# ─────────────────────────────────────────────────────────────
class Contest(Base):
    """
    Master catalog of coding contests.
    
    platform_contest_id = platform's own contest ID.
    e.g., Codeforces Round #917 → platform_contest_id = "1920"
    """
    __tablename__ = "contests"

    id = Column(Integer, primary_key=True, autoincrement=True)

    # ── Identity ─────────────────────────────────────────
    name = Column(String(255), nullable=False)
    platform_id = Column(
        Integer,
        ForeignKey("platforms.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    platform_contest_id = Column(
        String(100),
        nullable=True,
        index=True,
        comment="Platform's own contest ID",
    )
    contest_url = Column(Text, nullable=True)

    # ── Classification ───────────────────────────────────
    contest_type = Column(
        Enum(ContestType, values_callable=lambda obj: [e.value for e in obj]),
        default=ContestType.OTHER,
        nullable=False,
    )
    is_rated = Column(Boolean, default=True)

    # ── Schedule ─────────────────────────────────────────
    start_time = Column(DateTime, nullable=True, index=True)
    end_time = Column(DateTime, nullable=True)
    duration_seconds = Column(Integer, nullable=True)

    # ── Status ───────────────────────────────────────────
    status = Column(
        String(20),
        default="upcoming",
        comment="upcoming | running | finished",
    )

    total_participants = Column(Integer, nullable=True)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())

    __table_args__ = (
        UniqueConstraint(
            "platform_id",
            "platform_contest_id",
            name="uq_platform_contest",
        ),
    )

    # ── Relationships ─────────────────────────────────────
    platform = relationship("Platform", back_populates="contests")
    participations = relationship(
        "ContestParticipation",
        back_populates="contest",
        cascade="all, delete-orphan",
    )

    def __repr__(self):
        return f"<Contest id={self.id} name={self.name!r} status={self.status}>"


# ─────────────────────────────────────────────────────────────
# CONTEST PARTICIPATION MODEL
# ─────────────────────────────────────────────────────────────
class ContestParticipation(Base):
    """
    Records a user's participation in a specific contest.
    
    Tracks:
      - Rank achieved
      - Rating before and after
      - Rating change (delta)
      - Problems solved
    """
    __tablename__ = "contest_participations"

    id = Column(Integer, primary_key=True, autoincrement=True)

    # ── Foreign Keys ─────────────────────────────────────
    coding_profile_id = Column(
        Integer,
        ForeignKey("coding_profiles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    contest_id = Column(
        Integer,
        ForeignKey("contests.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # ── Performance ───────────────────────────────────────
    rank = Column(BigInteger, nullable=True)
    problems_solved = Column(Integer, nullable=True)
    total_problems = Column(Integer, nullable=True)
    penalty_time = Column(Integer, nullable=True, comment="Penalty in minutes")

    # ── Rating Changes ────────────────────────────────────
    rating_before = Column(Integer, nullable=True)
    rating_after = Column(Integer, nullable=True)
    rating_change = Column(
        Integer,
        nullable=True,
        comment="Positive = improved, Negative = declined",
    )

    is_rated_participation = Column(Boolean, default=True)

    # ── Timestamps ────────────────────────────────────────
    participated_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, server_default=func.now())

    # Prevent duplicate participation records
    __table_args__ = (
        UniqueConstraint(
            "coding_profile_id",
            "contest_id",
            name="uq_profile_contest",
        ),
    )

    # ── Relationships ─────────────────────────────────────
    coding_profile = relationship(
        "CodingProfile", back_populates="contest_participations"
    )
    contest = relationship("Contest", back_populates="participations")

    def __repr__(self):
        return (
            f"<ContestParticipation "
            f"profile={self.coding_profile_id} "
            f"contest={self.contest_id} "
            f"rank={self.rank} "
            f"Δrating={self.rating_change}>"
        )


