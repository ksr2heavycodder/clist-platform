"""
models/submission.py – Submission Model
=========================================
Records each time a user submits a solution to a problem.

Key columns:
  - verdict: AC (Accepted), WA (Wrong Answer), TLE, MLE, RE, CE, etc.
  - language: C++, Python, Java, etc.
  - points: For partial scoring (CodeChef, IOI-style problems)
  - submitted_at: When was the submission made on the platform?

Why track submissions?
  → For AI analysis: submission success rate, language preferences,
    problem-solving patterns over time, weak topics.
"""

from datetime import datetime
from sqlalchemy import (
    Column, Integer, String, BigInteger, DateTime,
    Boolean, Text, ForeignKey, Enum, Float
)
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
import enum

from app.database import Base


class VerdictType(str, enum.Enum):
    """
    Submission verdict types.
    
    AC  = Accepted (correct solution)
    WA  = Wrong Answer
    TLE = Time Limit Exceeded
    MLE = Memory Limit Exceeded
    RE  = Runtime Error
    CE  = Compilation Error
    PE  = Presentation Error
    SK  = Skipped (some platforms)
    """
    ACCEPTED = "AC"
    WRONG_ANSWER = "WA"
    TIME_LIMIT = "TLE"
    MEMORY_LIMIT = "MLE"
    RUNTIME_ERROR = "RE"
    COMPILE_ERROR = "CE"
    PRESENTATION_ERROR = "PE"
    PARTIAL = "PARTIAL"
    SKIPPED = "SK"
    UNKNOWN = "UNKNOWN"


class Submission(Base):
    __tablename__ = "submissions"

    id = Column(Integer, primary_key=True, autoincrement=True)

    # ── Foreign Keys ─────────────────────────────────────
    coding_profile_id = Column(
        Integer,
        ForeignKey("coding_profiles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    problem_id = Column(
        Integer,
        ForeignKey("problems.id", ondelete="SET NULL"),
        nullable=True,  # Can be null if problem is unknown/untracked
        index=True,
    )

    # ── Platform Submission ID ────────────────────────────
    # Unique ID assigned by the platform (to avoid duplicate imports)
    platform_submission_id = Column(
        String(100),
        nullable=True,
        index=True,
        comment="Platform's own submission ID for deduplication",
    )

    # ── Submission Details ────────────────────────────────
    verdict = Column(
        Enum(VerdictType, values_callable=lambda obj: [e.value for e in obj]),
        default=VerdictType.UNKNOWN,
        nullable=False,
    )
    language = Column(
        String(50),
        nullable=True,
        comment="e.g. 'C++17', 'Python3', 'Java'",
    )
    runtime_ms = Column(Integer, nullable=True)
    memory_kb = Column(Integer, nullable=True)
    points = Column(
        Float,
        nullable=True,
        comment="Partial score (e.g. CodeChef partial scoring)",
    )

    # ── Context ───────────────────────────────────────────
    is_in_contest = Column(
        Boolean,
        default=False,
        comment="Was this submitted during a contest?",
    )
    contest_id = Column(
        Integer,
        ForeignKey("contests.id", ondelete="SET NULL"),
        nullable=True,
    )

    # ── Timestamps ────────────────────────────────────────
    # submitted_at = when it was submitted on the platform
    # (may differ from when WE fetched it)
    submitted_at = Column(
        DateTime,
        nullable=False,
        comment="Timestamp of submission on the platform",
    )
    fetched_at = Column(
        DateTime,
        server_default=func.now(),
        comment="Timestamp of when we fetched this submission",
    )

    # ── Relationships ─────────────────────────────────────
    coding_profile = relationship("CodingProfile", back_populates="submissions")
    problem = relationship("Problem", back_populates="submissions")

    def __repr__(self):
        return (
            f"<Submission id={self.id} "
            f"verdict={self.verdict} "
            f"problem_id={self.problem_id}>"
        )



