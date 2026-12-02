"""
schemas/analytics.py – Pydantic Response Schemas for Analytics APIs
======================================================================
Yahan hum define karte hain:
  - Kya data return karein har analytics endpoint pe
  - Exact JSON structure jo frontend ko milegi

Pydantic schemas kya karte hain?
  → SQLAlchemy model (DB row) ko clean JSON mein convert karte hain.
  → Sensitive fields (password_hash) automatically hide ho jaate hain.
  → Response validation: galat data type return nahi ho sakta.

Design decisions:
  - Platform ratings KABHI mix nahi karte (separate PlatformRatingHistory per platform)
  - data_sufficient flag: agar kafi data nahi hai analysis ke liye toh user ko batao
  - Optional fields ke liye None allowed (nullable columns ke liye)
"""

from datetime import date, datetime
from typing import Optional
from pydantic import BaseModel, Field


# ═════════════════════════════════════════════════════════════════
# OVERVIEW ENDPOINT SCHEMAS
# GET /api/analytics/overview
# ═════════════════════════════════════════════════════════════════

class PlatformStat(BaseModel):
    """
    Ek platform (e.g. Codeforces) ka summary stats.
    Overview endpoint mein ek list of these return hoti hai.
    """
    platform_name: str                        # "Codeforces"
    platform_slug: str                        # "codeforces"
    platform_username: str                    # "tourist"
    problems_solved: int
    total_submissions: int
    contests_participated: int
    current_rating: Optional[int] = None      # None if unrated
    max_rating: Optional[int] = None
    rating_title: Optional[str] = None        # "Expert", "Master"
    acceptance_rate: Optional[str] = None     # "72.5%"
    is_verified: bool                         # API-verified or manual?
    sync_status: str                          # "success" / "manual" / "failed"
    last_synced_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class OverviewResponse(BaseModel):
    """
    GET /api/analytics/overview ka response.

    Yeh ek high-level summary hai user ke saare platforms ka.
    Example:
      platforms_connected = 2
      total_problems_solved = 450  (Codeforces 200 + LeetCode 250)
      platform_stats = [CF stats, LC stats]
    """
    platforms_connected: int
    total_problems_solved: int
    total_submissions: int
    total_contests_participated: int
    platform_stats: list[PlatformStat]
    # Last sync kab hua? None agar kabhi sync nahi hua
    last_sync_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


# ═════════════════════════════════════════════════════════════════
# RATINGS ENDPOINT SCHEMAS
# GET /api/analytics/ratings
# ═════════════════════════════════════════════════════════════════

class RatingEntry(BaseModel):
    """
    Ek contest ke baad rating record.
    
    Example:
      contest_name = "Codeforces Round 920"
      recorded_at = 2024-01-15T14:00:00
      rating = 1850
      rating_change = +50
      rank = 342
    """
    contest_name: Optional[str] = None
    recorded_at: datetime
    rating: int
    rating_change: Optional[int] = None   # None if first contest
    rank: Optional[int] = None

    model_config = {"from_attributes": True}


class PlatformRatingHistory(BaseModel):
    """
    Ek platform ka poora rating history.

    WHY separate per platform?
      Codeforces rating 1800 aur LeetCode rating 2100 compare nahi kar sakte.
      Inka scale alag hai. Kabhi combine mat karo.
    """
    platform_name: str
    platform_slug: str
    platform_username: str
    current_rating: Optional[int] = None
    max_rating: Optional[int] = None
    # Oldest to newest (frontend line chart ke liye)
    entries: list[RatingEntry]

    model_config = {"from_attributes": True}


class RatingHistoryResponse(BaseModel):
    """GET /api/analytics/ratings ka response."""
    platforms: list[PlatformRatingHistory]

    model_config = {"from_attributes": True}


# ═════════════════════════════════════════════════════════════════
# ACTIVITY ENDPOINT SCHEMAS
# GET /api/analytics/activity
# ═════════════════════════════════════════════════════════════════

class DailyActivity(BaseModel):
    """
    Ek din ka submission summary.
    GitHub-style heatmap ke liye use hota hai.
    
    Example:
      date = "2024-03-15"
      total = 5       (5 submissions us din)
      accepted = 3    (3 accepted)
      failed = 2      (2 WA/TLE/etc.)
    """
    date: date
    total: int
    accepted: int
    failed: int

    model_config = {"from_attributes": True}


class MonthlyActivity(BaseModel):
    """Monthly aggregated activity."""
    year: int
    month: int
    month_name: str    # "January", "February"...
    total: int
    accepted: int

    model_config = {"from_attributes": True}


class ActivityResponse(BaseModel):
    """
    GET /api/analytics/activity ka response.
    
    days_analyzed: Kitne din ka data show kar rahe hain (default 365)
    daily_activity: GitHub heatmap ke liye per-day data
    monthly_summary: Bar chart ke liye per-month aggregate
    total_days_active: Kitne unique din submission ki?
    longest_streak: Consecutive days with ≥1 submission
    current_streak: Current active streak
    """
    days_analyzed: int
    total_submissions: int
    total_accepted: int
    total_days_active: int
    longest_streak: int
    current_streak: int
    daily_activity: list[DailyActivity]
    monthly_summary: list[MonthlyActivity]

    model_config = {"from_attributes": True}


# ═════════════════════════════════════════════════════════════════
# WEAKNESSES ENDPOINT SCHEMAS
# GET /api/analytics/weaknesses
# ═════════════════════════════════════════════════════════════════

class TopicStat(BaseModel):
    """
    Ek topic (tag) ka performance breakdown.
    
    strength_level kaise decide hota hai?
      success_rate >= 70%  → "strong"
      success_rate >= 40%  → "needs_improvement"
      success_rate < 40%   → "weak"
    
    total_attempted: Is topic pe kitni baar try kiya
    accepted: Kitni baar AC aaya
    """
    tag_name: str
    tag_slug: str
    total_attempted: int
    accepted: int
    failed: int
    success_rate: float              # 0.0 to 100.0 (percentage)
    strength_level: str              # "strong" | "needs_improvement" | "weak"

    model_config = {"from_attributes": True}


class WeaknessResponse(BaseModel):
    """
    GET /api/analytics/weaknesses ka response.
    
    data_sufficient: Agar False hai, toh analysis reliable nahi hai.
    insufficient_reason: User ko batao kyun data sufficient nahi hai.
    
    min_submissions_threshold: Minimum submissions per topic to be analyzed.
      (Agar sirf 1-2 submission hai kisi topic pe, toh "weak" label galat hoga)
    
    Topics are split into 3 categories:
      strong_topics: success_rate >= 70%
      needs_improvement: 40% <= success_rate < 70%
      weak_topics: success_rate < 40%
    """
    analyzed_at: datetime
    data_sufficient: bool
    insufficient_reason: Optional[str] = None    # Only set when data_sufficient=False
    min_submissions_threshold: int               # What threshold we used
    total_topics_analyzed: int
    strong_topics: list[TopicStat]
    needs_improvement: list[TopicStat]
    weak_topics: list[TopicStat]
    all_topic_stats: list[TopicStat]             # Full list for custom sorting

    model_config = {"from_attributes": True}


# ═════════════════════════════════════════════════════════════════
# CONTESTS ENDPOINT SCHEMAS
# GET /api/contests/upcoming
# ═════════════════════════════════════════════════════════════════

class ContestInfo(BaseModel):
    """
    Ek upcoming contest ka details.
    Currently only Codeforces supported (official API available).
    
    duration_seconds: Contest length in seconds (e.g. 7200 = 2 hours)
    start_time: When contest starts (UTC)
    """
    id: int
    name: str
    start_time: datetime
    duration_seconds: int
    platform: str            # "Codeforces"
    platform_slug: str       # "codeforces"
    url: str                 # Direct link to contest
    phase: str               # "BEFORE" (upcoming), "CODING" (live), etc.

    model_config = {"from_attributes": True}


class ContestListResponse(BaseModel):
    """GET /api/contests/upcoming ka response."""
    total: int
    contests: list[ContestInfo]
    # Cache info: when did we last fetch from CF API?
    cached_at: Optional[datetime] = None
    # Agar CF API fail ho → error message show karo, empty list return karo
    source_error: Optional[str] = None

    model_config = {"from_attributes": True}
