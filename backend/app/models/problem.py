"""
models/problem.py – Problem, Tag, ProblemTag Models
======================================================
Yahan 3 tables define hain:

1. problems  – Individual coding problems catalog
2. tags      – Topic tags (Arrays, DP, Graphs, etc.)
3. problem_tags – Join table (Many-to-Many relationship)

Many-to-Many kya hota hai?
  - Ek problem ke multiple tags ho sakte hain.
    e.g., "Two Sum" → [Arrays, Hash Map]
  - Ek tag pe multiple problems ho sakti hain.
    e.g., "Arrays" → [Two Sum, Best Time to Buy Stock, ...]
  - Iske liye hum ek JUNCTION TABLE banate hain: problem_tags
"""

from datetime import datetime
from sqlalchemy import (
    Column, Integer, String, Text, Boolean,
    DateTime, ForeignKey, UniqueConstraint, Enum
)
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
import enum

from app.database import Base


# ─────────────────────────────────────────────────────────────
# ENUMS
# ─────────────────────────────────────────────────────────────
class DifficultyLevel(str, enum.Enum):
    """
    Problem difficulty levels.
    str mixin allows JSON serialization automatically.
    """
    EASY = "easy"
    MEDIUM = "medium"
    HARD = "hard"
    VERY_HARD = "very_hard"
    UNKNOWN = "unknown"


# ─────────────────────────────────────────────────────────────
# TAG MODEL
# ─────────────────────────────────────────────────────────────
class Tag(Base):
    """
    Topic tags for problems.
    
    Example rows:
      id=1, name="Arrays",             slug="arrays",              category="data_structure"
      id=2, name="Dynamic Programming", slug="dynamic-programming", category="algorithm"
      id=3, name="Graphs",             slug="graphs",              category="data_structure"
    """
    __tablename__ = "tags"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(
        String(100),
        unique=True,
        nullable=False,
        comment="Human-readable tag name, e.g. 'Dynamic Programming'",
    )
    slug = Column(
        String(100),
        unique=True,
        nullable=False,
        index=True,
        comment="URL-safe, e.g. 'dynamic-programming'",
    )
    category = Column(
        String(50),
        nullable=True,
        comment="data_structure | algorithm | math | misc",
    )
    description = Column(Text, nullable=True)
    created_at = Column(DateTime, server_default=func.now())

    # ── Relationships ─────────────────────────────────────
    # secondary = join table naam
    problems = relationship(
        "Problem",
        secondary="problem_tags",
        back_populates="tags",
    )
    problem_tags = relationship("ProblemTag", back_populates="tag")

    def __repr__(self):
        return f"<Tag id={self.id} name={self.name!r}>"


# ─────────────────────────────────────────────────────────────
# PROBLEM MODEL
# ─────────────────────────────────────────────────────────────
class Problem(Base):
    """
    Coding problem catalog.
    Problems are platform-agnostic where possible.
    platform_problem_id = platform ka apna problem ID/number.
    """
    __tablename__ = "problems"

    id = Column(Integer, primary_key=True, autoincrement=True)

    # ── Problem Identity ─────────────────────────────────
    title = Column(String(255), nullable=False)
    slug = Column(
        String(255),
        nullable=True,
        index=True,
        comment="URL-friendly title, e.g. 'two-sum'",
    )
    platform_id = Column(
        Integer,
        ForeignKey("platforms.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    platform_problem_id = Column(
        String(50),
        nullable=True,
        comment="Platform's own problem number/ID, e.g. '1' for LeetCode Two Sum",
    )
    url = Column(Text, nullable=True)

    # ── Classification ───────────────────────────────────
    difficulty = Column(
        Enum(DifficultyLevel, values_callable=lambda obj: [e.value for e in obj]),
        default=DifficultyLevel.UNKNOWN,
        nullable=False,
    )
    difficulty_rating = Column(
        Integer,
        nullable=True,
        comment="Numeric rating if available, e.g. Codeforces rating 1800",
    )

    # ── Content ──────────────────────────────────────────
    description = Column(Text, nullable=True)
    constraints = Column(Text, nullable=True)
    time_limit_ms = Column(Integer, nullable=True)
    memory_limit_mb = Column(Integer, nullable=True)

    # ── Stats ────────────────────────────────────────────
    total_accepted = Column(Integer, nullable=True)
    total_submissions = Column(Integer, nullable=True)
    acceptance_rate_pct = Column(
        String(10),
        nullable=True,
        comment="e.g. '54.3'",
    )

    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(
        DateTime, server_default=func.now(), onupdate=func.now()
    )

    # ── Unique Constraint ─────────────────────────────────
    # Same problem ID on same platform shouldn't be duplicated
    __table_args__ = (
        UniqueConstraint(
            "platform_id",
            "platform_problem_id",
            name="uq_platform_problem",
        ),
    )

    # ── Relationships ─────────────────────────────────────
    tags = relationship(
        "Tag",
        secondary="problem_tags",
        back_populates="problems",
    )
    problem_tags = relationship(
        "ProblemTag",
        back_populates="problem",
        cascade="all, delete-orphan",
    )
    submissions = relationship("Submission", back_populates="problem")

    def __repr__(self):
        return f"<Problem id={self.id} title={self.title!r} difficulty={self.difficulty}>"


# ─────────────────────────────────────────────────────────────
# PROBLEM_TAGS – Join Table (Many-to-Many)
# ─────────────────────────────────────────────────────────────
class ProblemTag(Base):
    """
    Junction table linking problems to tags.
    
    SQL equivalent:
      INSERT INTO problem_tags (problem_id, tag_id) VALUES (1, 3);
    
    This means: Problem #1 has Tag #3.
    """
    __tablename__ = "problem_tags"

    id = Column(Integer, primary_key=True, autoincrement=True)
    problem_id = Column(
        Integer,
        ForeignKey("problems.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    tag_id = Column(
        Integer,
        ForeignKey("tags.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # Prevent duplicate tag assignments to same problem
    __table_args__ = (
        UniqueConstraint("problem_id", "tag_id", name="uq_problem_tag"),
    )

    # ── Relationships ─────────────────────────────────────
    problem = relationship("Problem", back_populates="problem_tags")
    tag = relationship("Tag", back_populates="problem_tags")

    def __repr__(self):
        return f"<ProblemTag problem_id={self.problem_id} tag_id={self.tag_id}>"


