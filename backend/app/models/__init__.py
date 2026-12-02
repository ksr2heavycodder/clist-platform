"""
app/models/__init__.py
======================
Is file ko import karne se saare models ek saath load ho jaate hain.
Zaroorat: SQLAlchemy ka Base.metadata.create_all() tabhi kaam karta hai
jab usne saare models dekhe hon.
"""

from app.models.user import User
from app.models.platform import Platform
from app.models.coding_profile import CodingProfile
from app.models.problem import Problem, Tag, ProblemTag
from app.models.submission import Submission
from app.models.contest import Contest, ContestParticipation
from app.models.rating_history import RatingHistory
from app.models.sync_log import SyncLog

__all__ = [
    "User",
    "Platform",
    "CodingProfile",
    "Problem",
    "Tag",
    "ProblemTag",
    "Submission",
    "Contest",
    "ContestParticipation",
    "RatingHistory",
    "SyncLog",
]


