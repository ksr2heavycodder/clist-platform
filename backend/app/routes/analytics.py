"""
routes/analytics.py – Analytics API Endpoints
===============================================
Yahan sirf HTTP layer hoti hai:
  - Request receive karo
  - Auth check karo (via CurrentUser dependency)
  - Service call karo
  - Response return karo

Business logic is FILE mein NAHI hai → woh analytics_service.py mein hai.
Yeh "Thin Routes, Fat Services" pattern hai.

Endpoints:
  GET /api/analytics/overview    → Platform-wise summary stats
  GET /api/analytics/ratings     → Per-platform rating history
  GET /api/analytics/activity    → Daily/monthly submission heatmap
  GET /api/analytics/weaknesses  → Topic-wise strength analysis

All endpoints require JWT authentication.
"""

import logging
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.utils.dependencies import CurrentUser
from app.schemas.analytics import (
    OverviewResponse,
    RatingHistoryResponse,
    ActivityResponse,
    WeaknessResponse,
)
from app.services.analytics_service import (
    get_overview,
    get_rating_history,
    get_activity,
    get_weaknesses,
)

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────────────────────────
# ROUTER SETUP
# ─────────────────────────────────────────────────────────────────
router = APIRouter()


# ─────────────────────────────────────────────────────────────────
# ENDPOINT 1: Overview
# ─────────────────────────────────────────────────────────────────
@router.get(
    "/overview",
    response_model=OverviewResponse,
    summary="Platform overview stats",
    description=(
        "Returns aggregated statistics across all connected platforms. "
        "Shows total problems solved, submissions, contests, and per-platform breakdown. "
        "Requires JWT authentication."
    ),
)
def overview_stats(
    current_user: CurrentUser,
    db: Session = Depends(get_db),
) -> OverviewResponse:
    """
    GET /api/analytics/overview

    Kya return karta hai?
      - Total connected platforms
      - Total problems solved (all platforms combined)
      - Total submissions
      - Per-platform breakdown (Codeforces stats, LeetCode stats, etc.)
      - Last sync timestamp
    """
    logger.info(f"Overview requested by user_id={current_user.id}")
    return get_overview(db=db, user=current_user)


# ─────────────────────────────────────────────────────────────────
# ENDPOINT 2: Rating History
# ─────────────────────────────────────────────────────────────────
@router.get(
    "/ratings",
    response_model=RatingHistoryResponse,
    summary="Rating history per platform",
    description=(
        "Returns rating history grouped by platform. "
        "IMPORTANT: Ratings from different platforms are NEVER combined – "
        "Codeforces and LeetCode use incompatible rating scales. "
        "Requires JWT authentication."
    ),
)
def rating_history(
    current_user: CurrentUser,
    db: Session = Depends(get_db),
) -> RatingHistoryResponse:
    """
    GET /api/analytics/ratings

    Kya return karta hai?
      - Per-platform rating history list
      - Har entry mein: contest name, date, rating, rating change, rank
      - Sorted oldest to newest (line chart ke liye)

    Frontend use case: Recharts LineChart for rating over time
    """
    logger.info(f"Rating history requested by user_id={current_user.id}")
    return get_rating_history(db=db, user=current_user)


# ─────────────────────────────────────────────────────────────────
# ENDPOINT 3: Activity / Heatmap
# ─────────────────────────────────────────────════════════════════
@router.get(
    "/activity",
    response_model=ActivityResponse,
    summary="Submission activity heatmap data",
    description=(
        "Returns daily and monthly submission activity data. "
        "Suitable for GitHub-style contribution heatmap visualization. "
        "Use 'days' query parameter to control history length (default: 365). "
        "Requires JWT authentication."
    ),
)
def submission_activity(
    current_user: CurrentUser,
    db: Session = Depends(get_db),
    days: int = Query(
        default=365,
        ge=7,        # Minimum 1 week
        le=730,      # Maximum 2 years
        description="Number of days of history to analyze (7-730)",
    ),
) -> ActivityResponse:
    """
    GET /api/analytics/activity?days=365

    Kya return karta hai?
      - daily_activity: GitHub heatmap ke liye per-day submission counts
      - monthly_summary: Bar chart ke liye monthly aggregates
      - Streaks: longest streak, current streak
      - total_days_active: Kitne unique din submission ki?

    Frontend use case: GitHub-style contribution calendar
    """
    logger.info(
        f"Activity requested by user_id={current_user.id}, days={days}"
    )
    return get_activity(db=db, user=current_user, days=days)


# ─────────────────────────────────────────────────────────────────
# ENDPOINT 4: Weaknesses
# ─────────────────────────────────────────────────────────────────
@router.get(
    "/weaknesses",
    response_model=WeaknessResponse,
    summary="Topic-wise weakness analysis",
    description=(
        "Analyzes submission history to identify strong and weak topics. "
        "Topics with fewer than 5 submissions are excluded from analysis. "
        "If insufficient data exists, returns data_sufficient=False with explanation. "
        "Requires JWT authentication."
    ),
)
def topic_weaknesses(
    current_user: CurrentUser,
    db: Session = Depends(get_db),
) -> WeaknessResponse:
    """
    GET /api/analytics/weaknesses

    Kya return karta hai?
      - strong_topics: success_rate >= 70%
      - needs_improvement: 40% <= success_rate < 70%
      - weak_topics: success_rate < 40%
      - data_sufficient: False agar kafi data nahi hai

    Analysis reliable hone ke liye: sync your Codeforces profile first.
    Tags Codeforces API se automatically aate hain.
    """
    logger.info(f"Weakness analysis requested by user_id={current_user.id}")
    return get_weaknesses(db=db, user=current_user)
