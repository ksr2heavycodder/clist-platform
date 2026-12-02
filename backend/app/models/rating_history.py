"""
models/rating_history.py – Rating History Model
=================================================
Tracks rating over time for a coding profile.

Why track history separately from current rating?
  - coding_profiles.current_rating = sirf abhi ka rating
  - rating_history = har contest ke baad ka rating change
  - Yeh data graph banana ke liye zaroorat hai:
    "Your Codeforces rating over time" → line chart in dashboard

One row = one rating data point
  (after one contest, or at one sync timestamp)
"""

from datetime import datetime
from sqlalchemy import Column, Integer, DateTime, ForeignKey, String, Text
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.database import Base


class RatingHistory(Base):
    __tablename__ = "rating_history"

    id = Column(Integer, primary_key=True, autoincrement=True)

    # ── Foreign Keys ─────────────────────────────────────
    coding_profile_id = Column(
        Integer,
        ForeignKey("coding_profiles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    # Optionally link to the contest that caused this rating change
    contest_participation_id = Column(
        Integer,
        ForeignKey("contest_participations.id", ondelete="SET NULL"),
        nullable=True,
    )

    # ── Rating Data ───────────────────────────────────────
    rating = Column(Integer, nullable=False, comment="Rating value at this point")
    rating_change = Column(
        Integer,
        nullable=True,
        comment="Change from previous rating (+ve or -ve)",
    )
    rank = Column(Integer, nullable=True, comment="Contest rank if applicable")

    # ── Context ───────────────────────────────────────────
    contest_name = Column(
        String(255),
        nullable=True,
        comment="Contest name (denormalized for quick display)",
    )
    recorded_at = Column(
        DateTime,
        nullable=False,
        index=True,
        comment="When this rating was recorded (contest time or sync time)",
    )
    created_at = Column(DateTime, server_default=func.now())

    # ── Relationships ─────────────────────────────────────
    coding_profile = relationship("CodingProfile", back_populates="rating_history")

    def __repr__(self):
        return (
            f"<RatingHistory "
            f"profile={self.coding_profile_id} "
            f"rating={self.rating} "
            f"at={self.recorded_at}>"
        )


