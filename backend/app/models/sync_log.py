"""
models/sync_log.py – Sync Log Model
=====================================
Audit trail for every data synchronization attempt.

Why log syncs?
  - Debug karna aasaan ho jata hai: "Kyun data fetch nahi hua?"
  - Rate limiting track kar sakte hain.
  - User ko dikhate hain: "Last synced: 2 hours ago"
  - Failed syncs ka error message store karte hain.

One row = one sync attempt for one user+platform.
"""

from datetime import datetime
from sqlalchemy import (
    Column, Integer, String, DateTime,
    Text, ForeignKey, Boolean
)
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.database import Base


class SyncLog(Base):
    __tablename__ = "sync_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)

    # ── Foreign Keys ─────────────────────────────────────
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    coding_profile_id = Column(
        Integer,
        ForeignKey("coding_profiles.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )

    # ── Sync Details ──────────────────────────────────────
    platform_slug = Column(
        String(30),
        nullable=False,
        comment="e.g. 'codeforces', 'leetcode', 'codechef'",
    )
    sync_type = Column(
        String(30),
        default="auto",
        comment="auto | manual | csv_import | initial",
    )

    # ── Status ───────────────────────────────────────────
    status = Column(
        String(20),
        nullable=False,
        default="started",
        comment="started | success | failed | partial",
    )
    is_success = Column(Boolean, default=False)

    # ── Results ───────────────────────────────────────────
    submissions_fetched = Column(Integer, default=0)
    contests_fetched = Column(Integer, default=0)
    ratings_fetched = Column(Integer, default=0)
    error_message = Column(
        Text,
        nullable=True,
        comment="Error details if sync failed",
    )
    response_summary = Column(
        Text,
        nullable=True,
        comment="JSON summary of API response metadata",
    )

    # ── Timestamps ────────────────────────────────────────
    started_at = Column(
        DateTime,
        server_default=func.now(),
        nullable=False,
    )
    completed_at = Column(DateTime, nullable=True)
    duration_ms = Column(
        Integer,
        nullable=True,
        comment="Total sync duration in milliseconds",
    )

    # ── Relationships ─────────────────────────────────────
    user = relationship("User", back_populates="sync_logs")

    def __repr__(self):
        return (
            f"<SyncLog id={self.id} "
            f"user={self.user_id} "
            f"platform={self.platform_slug!r} "
            f"status={self.status!r}>"
        )


