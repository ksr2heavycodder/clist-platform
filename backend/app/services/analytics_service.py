"""
services/analytics_service.py – Analytics Business Logic
==========================================================
Yahan saari analytics logic hoti hai.

Design Pattern: "Thin Routes, Fat Services"
  - Route handler sirf HTTP concern handle karta hai (auth, params, response format).
  - Business logic (DB queries, calculations) yahan hoti hai.
  - Yeh pattern testing easy banata hai: service ko independently test karo.

Is file mein 4 main functions hain:
  1. get_overview()      → User ke saare profiles ka summary
  2. get_rating_history()→ Per-platform rating history (NEVER combined)
  3. get_activity()      → Daily/monthly submission heatmap data
  4. get_weaknesses()    → Topic-wise strength/weakness analysis

Important rules jo hum follow karte hain:
  ✅ User isolation: Ek user doosre ka data nahi dekh sakta
  ✅ No N+1 queries: joinedload use karo
  ✅ Never combine ratings across platforms
  ✅ Return meaningful empty state (not errors) when no data
  ✅ Label data quality: is_verified=True/False
"""

import logging
import calendar
from datetime import datetime, timedelta, timezone, date as date_type
from typing import Optional
from collections import defaultdict

from sqlalchemy.orm import Session, joinedload
from sqlalchemy import func, case, cast
# SQLite mein Date type nahi hota, isliye Python-side grouping karte hain.
# MySQL pe yeh optimized SQL mein convert ho jaata hai.

from app.models.user import User
from app.models.coding_profile import CodingProfile
from app.models.rating_history import RatingHistory
from app.models.submission import Submission, VerdictType
from app.models.problem import Problem, Tag, ProblemTag
from app.models.platform import Platform
from app.schemas.analytics import (
    OverviewResponse, PlatformStat,
    RatingHistoryResponse, PlatformRatingHistory, RatingEntry,
    ActivityResponse, DailyActivity, MonthlyActivity,
    WeaknessResponse, TopicStat,
)

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────────────────────────
# CONSTANTS
# ─────────────────────────────────────────────────────────────────
# Weakness analysis ke liye minimum submissions per topic.
# Agar kisi topic pe sirf 1-2 submissions hain, toh "weak" label
# misleading hoga. Isliye minimum threshold set karte hain.
MIN_SUBMISSIONS_PER_TOPIC = 5

# Strength level thresholds
STRONG_THRESHOLD = 70.0       # >= 70% success rate → strong
NEEDS_IMPROVEMENT_THRESHOLD = 40.0  # >= 40% but < 70% → needs improvement
# < 40% → weak

MONTH_NAMES = [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December"
]


# ═════════════════════════════════════════════════════════════════
# 1. OVERVIEW
# ═════════════════════════════════════════════════════════════════

def get_overview(db: Session, user: User) -> OverviewResponse:
    """
    User ke saare connected platforms ka high-level summary.

    Query strategy:
      1. User ke saare coding_profiles fetch karo (with platform joined)
      2. Har profile ka stats aggregate karo
      3. Last sync time find karo (sabse recent)

    Args:
        db: SQLAlchemy database session
        user: Currently authenticated User object

    Returns:
        OverviewResponse with aggregated stats
    """
    # Ek query mein saare profiles + platform info fetch karo.
    # joinedload → "eager loading": platform bhi saath mein aata hai.
    # Iske bina N+1 problem hota: 3 profiles = 3+1=4 queries.
    # joinedload se = sirf 1 query (JOIN ke saath).
    profiles = (
        db.query(CodingProfile)
        .filter(CodingProfile.user_id == user.id)
        .options(joinedload(CodingProfile.platform))
        .all()
    )

    if not profiles:
        return OverviewResponse(
            platforms_connected=0,
            total_problems_solved=0,
            total_submissions=0,
            total_contests_participated=0,
            platform_stats=[],
            last_sync_at=None,
        )

    # Aggregate across all profiles
    total_problems = sum(p.problems_solved or 0 for p in profiles)
    total_submissions = sum(p.total_submissions or 0 for p in profiles)
    total_contests = sum(p.contests_participated or 0 for p in profiles)

    # Last sync: sabse recent sync time dhundho
    sync_times = [p.last_synced_at for p in profiles if p.last_synced_at]
    last_sync = max(sync_times) if sync_times else None

    # Per-platform stats list banao
    platform_stats = []
    for profile in profiles:
        platform_stats.append(PlatformStat(
            platform_name=profile.platform.name,
            platform_slug=profile.platform.slug,
            platform_username=profile.platform_username,
            problems_solved=profile.problems_solved or 0,
            total_submissions=profile.total_submissions or 0,
            contests_participated=profile.contests_participated or 0,
            current_rating=profile.current_rating,
            max_rating=profile.max_rating,
            rating_title=profile.rating_title,
            acceptance_rate=profile.acceptance_rate,
            is_verified=profile.is_verified,
            sync_status=profile.sync_status,
            last_synced_at=profile.last_synced_at,
        ))

    return OverviewResponse(
        platforms_connected=len(profiles),
        total_problems_solved=total_problems,
        total_submissions=total_submissions,
        total_contests_participated=total_contests,
        platform_stats=platform_stats,
        last_sync_at=last_sync,
    )


# ═════════════════════════════════════════════════════════════════
# 2. RATING HISTORY
# ═════════════════════════════════════════════════════════════════

def get_rating_history(db: Session, user: User) -> RatingHistoryResponse:
    """
    Per-platform rating history fetch karo.

    ⚠️ CRITICAL RULE: Ratings from different platforms KABHI combine mat karo.
    Codeforces rating 1800 aur LeetCode rating 2100 compare nahi kar sakte –
    dono ka scale alag hai, judging criteria alag hai.

    Query strategy:
      1. User ke profiles with rating_history eagerly loaded
      2. Har platform ke liye separate PlatformRatingHistory object
      3. Entries sorted by recorded_at (oldest first → line chart ke liye)

    Args:
        db: SQLAlchemy session
        user: Authenticated user

    Returns:
        RatingHistoryResponse with separate history per platform
    """
    profiles = (
        db.query(CodingProfile)
        .filter(CodingProfile.user_id == user.id)
        .options(
            joinedload(CodingProfile.platform),
            joinedload(CodingProfile.rating_history),
        )
        .all()
    )

    platform_histories = []

    for profile in profiles:
        # rating_history already loaded (no extra query thanks to joinedload)
        # Sort by date: oldest first (line chart: left=old, right=new)
        sorted_history = sorted(
            profile.rating_history,
            key=lambda r: r.recorded_at
        )

        entries = [
            RatingEntry(
                contest_name=rh.contest_name,
                recorded_at=rh.recorded_at,
                rating=rh.rating,
                rating_change=rh.rating_change,
                rank=rh.rank,
            )
            for rh in sorted_history
        ]

        platform_histories.append(PlatformRatingHistory(
            platform_name=profile.platform.name,
            platform_slug=profile.platform.slug,
            platform_username=profile.platform_username,
            current_rating=profile.current_rating,
            max_rating=profile.max_rating,
            entries=entries,
        ))

    return RatingHistoryResponse(platforms=platform_histories)


# ═════════════════════════════════════════════════════════════════
# 3. ACTIVITY (GitHub-style heatmap)
# ═════════════════════════════════════════════════════════════════

def get_activity(db: Session, user: User, days: int = 365) -> ActivityResponse:
    """
    Daily submission activity – GitHub contribution heatmap ke liye.

    Strategy:
      1. User ke saare coding_profile IDs nikalo
      2. Un profiles ke submissions fetch karo within date range
      3. Python side pe group by date (SQLite + MySQL dono compatible)
      4. Monthly summary bhi calculate karo
      5. Streaks calculate karo

    Args:
        db: SQLAlchemy session
        user: Authenticated user
        days: Kitne din ka history chahiye (default 365 = 1 year)

    Returns:
        ActivityResponse with daily/monthly breakdowns
    """
    # Cutoff date: aaj se 'days' pehle
    # timezone-aware datetime use karo
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(days=days)

    # Step 1: User ke profile IDs (sirf IDs → fast subquery)
    profile_ids = (
        db.query(CodingProfile.id)
        .filter(CodingProfile.user_id == user.id)
        .all()
    )
    profile_ids = [pid[0] for pid in profile_ids]

    if not profile_ids:
        return _empty_activity_response(days)

    # Step 2: Submissions within date range
    # Submission model mein submitted_at column hai
    submissions = (
        db.query(
            Submission.submitted_at,
            Submission.verdict,
        )
        .filter(
            Submission.coding_profile_id.in_(profile_ids),
            Submission.submitted_at >= cutoff,
        )
        .all()
    )

    if not submissions:
        return _empty_activity_response(days)

    # Step 3: Group by date (Python side – both SQLite and MySQL compatible)
    # date_counts = {date_obj: {"total": N, "accepted": N}}
    date_counts: dict[date_type, dict] = defaultdict(
        lambda: {"total": 0, "accepted": 0, "failed": 0}
    )

    for sub_time, verdict in submissions:
        # submitted_at → extract just the date part
        if isinstance(sub_time, datetime):
            sub_date = sub_time.date()
        else:
            sub_date = sub_time  # already a date

        date_counts[sub_date]["total"] += 1
        if verdict == VerdictType.ACCEPTED:
            date_counts[sub_date]["accepted"] += 1
        else:
            date_counts[sub_date]["failed"] += 1

    # Step 4: Build daily activity list (sorted by date)
    daily_activity = [
        DailyActivity(
            date=d,
            total=counts["total"],
            accepted=counts["accepted"],
            failed=counts["failed"],
        )
        for d, counts in sorted(date_counts.items())
    ]

    # Step 5: Monthly summary
    month_counts: dict[tuple, dict] = defaultdict(
        lambda: {"total": 0, "accepted": 0}
    )
    for activity in daily_activity:
        key = (activity.date.year, activity.date.month)
        month_counts[key]["total"] += activity.total
        month_counts[key]["accepted"] += activity.accepted

    monthly_summary = [
        MonthlyActivity(
            year=year,
            month=month,
            month_name=MONTH_NAMES[month - 1],
            total=counts["total"],
            accepted=counts["accepted"],
        )
        for (year, month), counts in sorted(month_counts.items())
    ]

    # Step 6: Calculate streaks
    longest_streak, current_streak = _calculate_streaks(
        set(a.date for a in daily_activity)
    )

    total_accepted = sum(a.accepted for a in daily_activity)
    total_total = sum(a.total for a in daily_activity)

    return ActivityResponse(
        days_analyzed=days,
        total_submissions=total_total,
        total_accepted=total_accepted,
        total_days_active=len(daily_activity),
        longest_streak=longest_streak,
        current_streak=current_streak,
        daily_activity=daily_activity,
        monthly_summary=monthly_summary,
    )


def _empty_activity_response(days: int) -> ActivityResponse:
    """No data hone pe empty but valid response."""
    return ActivityResponse(
        days_analyzed=days,
        total_submissions=0,
        total_accepted=0,
        total_days_active=0,
        longest_streak=0,
        current_streak=0,
        daily_activity=[],
        monthly_summary=[],
    )


def _calculate_streaks(active_dates: set[date_type]) -> tuple[int, int]:
    """
    Consecutive submission streak calculate karo.

    longest_streak: Kabhi bhi longest consecutive days
    current_streak: Aaj se peeche kitne continuous days hain

    Algorithm:
      1. Active dates ko sorted list mein convert karo
      2. Sequential dates dhundho (gap 1 din ka hona chahiye)
      3. Max streak track karo

    Args:
        active_dates: Set of dates with at least 1 submission

    Returns:
        (longest_streak, current_streak) tuple
    """
    if not active_dates:
        return 0, 0

    sorted_dates = sorted(active_dates)
    today = datetime.now(timezone.utc).date()

    # Longest streak: iterate through sorted dates
    longest = 1
    current_run = 1
    for i in range(1, len(sorted_dates)):
        if (sorted_dates[i] - sorted_dates[i - 1]).days == 1:
            current_run += 1
            longest = max(longest, current_run)
        else:
            current_run = 1

    # Current streak: start from today, go backwards
    # Agar aaj ya kal submission ki ho toh streak active hai
    current_streak = 0
    check_date = today
    while check_date in active_dates:
        current_streak += 1
        check_date -= timedelta(days=1)

    # Agar aaj nahi submit kiya toh check karo kal se
    if current_streak == 0:
        check_date = today - timedelta(days=1)
        while check_date in active_dates:
            current_streak += 1
            check_date -= timedelta(days=1)

    return longest, current_streak


# ═════════════════════════════════════════════════════════════════
# 4. WEAKNESSES (Topic-wise analysis)
# ═════════════════════════════════════════════════════════════════

def get_weaknesses(db: Session, user: User) -> WeaknessResponse:
    """
    Topic-wise strength/weakness analysis karo.

    Kaise kaam karta hai?
      1. User ke submissions → problems → tags join karo
      2. Har tag ke liye: total_attempted, accepted, failed count karo
      3. success_rate = (accepted / total_attempted) * 100
      4. MIN_SUBMISSIONS_PER_TOPIC se kam → analysis mein include mat karo
      5. strength_level assign karo based on success_rate

    WHY minimum threshold?
      Agar kisi topic pe sirf 2 submissions hain aur dono WA aaye,
      toh success_rate = 0%. Lekin yeh data reliable nahi hai.
      Minimum 5 submissions zaroor hone chahiye reliable analysis ke liye.

    Args:
        db: SQLAlchemy session
        user: Authenticated user

    Returns:
        WeaknessResponse with categorized topic stats
    """
    now = datetime.now(timezone.utc)

    # Step 1: User ke profile IDs
    profile_ids = (
        db.query(CodingProfile.id)
        .filter(CodingProfile.user_id == user.id)
        .all()
    )
    profile_ids = [pid[0] for pid in profile_ids]

    if not profile_ids:
        return WeaknessResponse(
            analyzed_at=now,
            data_sufficient=False,
            insufficient_reason=(
                "No coding platforms connected. "
                "Connect a platform (Codeforces/LeetCode/CodeChef) and sync your data."
            ),
            min_submissions_threshold=MIN_SUBMISSIONS_PER_TOPIC,
            total_topics_analyzed=0,
            strong_topics=[],
            needs_improvement=[],
            weak_topics=[],
            all_topic_stats=[],
        )

    # Step 2: Submissions with tag info
    # Join chain: Submission → Problem → ProblemTag → Tag
    # Filter: only submissions with a known problem (problem_id IS NOT NULL)
    # aur problem ka tag hona chahiye
    rows = (
        db.query(
            Tag.name.label("tag_name"),
            Tag.slug.label("tag_slug"),
            Submission.verdict.label("verdict"),
        )
        .join(Submission.problem)                    # Submission → Problem
        .join(Problem.problem_tags)                  # Problem → ProblemTag
        .join(ProblemTag.tag)                        # ProblemTag → Tag
        .filter(
            Submission.coding_profile_id.in_(profile_ids),
            Submission.problem_id.isnot(None),       # Unknown problems skip karo
        )
        .all()
    )

    if not rows:
        return WeaknessResponse(
            analyzed_at=now,
            data_sufficient=False,
            insufficient_reason=(
                "No submission data with problem tags found. "
                "Sync your Codeforces profile to fetch tagged submissions, "
                f"then try again once you have at least {MIN_SUBMISSIONS_PER_TOPIC} "
                "submissions per topic."
            ),
            min_submissions_threshold=MIN_SUBMISSIONS_PER_TOPIC,
            total_topics_analyzed=0,
            strong_topics=[],
            needs_improvement=[],
            weak_topics=[],
            all_topic_stats=[],
        )

    # Step 3: Aggregate by tag (Python side)
    tag_stats: dict[str, dict] = defaultdict(
        lambda: {"slug": "", "total": 0, "accepted": 0, "failed": 0}
    )
    for tag_name, tag_slug, verdict in rows:
        tag_stats[tag_name]["slug"] = tag_slug
        tag_stats[tag_name]["total"] += 1
        if verdict == VerdictType.ACCEPTED:
            tag_stats[tag_name]["accepted"] += 1
        else:
            tag_stats[tag_name]["failed"] += 1

    # Step 4: Filter by minimum threshold and assign strength level
    all_stats: list[TopicStat] = []
    skipped_topics = 0

    for tag_name, counts in tag_stats.items():
        if counts["total"] < MIN_SUBMISSIONS_PER_TOPIC:
            skipped_topics += 1
            continue   # Insufficient data for this tag

        success_rate = (counts["accepted"] / counts["total"]) * 100.0

        if success_rate >= STRONG_THRESHOLD:
            strength = "strong"
        elif success_rate >= NEEDS_IMPROVEMENT_THRESHOLD:
            strength = "needs_improvement"
        else:
            strength = "weak"

        all_stats.append(TopicStat(
            tag_name=tag_name,
            tag_slug=counts["slug"],
            total_attempted=counts["total"],
            accepted=counts["accepted"],
            failed=counts["failed"],
            success_rate=round(success_rate, 2),
            strength_level=strength,
        ))

    # Sort: sabse weak pehle (ascending success_rate)
    all_stats.sort(key=lambda t: t.success_rate)

    # Check if we have enough topics for meaningful analysis
    if not all_stats:
        return WeaknessResponse(
            analyzed_at=now,
            data_sufficient=False,
            insufficient_reason=(
                f"Insufficient data: {skipped_topics} topics found but each has fewer than "
                f"{MIN_SUBMISSIONS_PER_TOPIC} submissions. "
                f"Keep solving problems and sync again."
            ),
            min_submissions_threshold=MIN_SUBMISSIONS_PER_TOPIC,
            total_topics_analyzed=0,
            strong_topics=[],
            needs_improvement=[],
            weak_topics=[],
            all_topic_stats=[],
        )

    # Step 5: Categorize into strong / needs_improvement / weak
    strong = [t for t in all_stats if t.strength_level == "strong"]
    needs_imp = [t for t in all_stats if t.strength_level == "needs_improvement"]
    weak = [t for t in all_stats if t.strength_level == "weak"]

    return WeaknessResponse(
        analyzed_at=now,
        data_sufficient=True,
        insufficient_reason=None,
        min_submissions_threshold=MIN_SUBMISSIONS_PER_TOPIC,
        total_topics_analyzed=len(all_stats),
        strong_topics=strong,
        needs_improvement=needs_imp,
        weak_topics=weak,
        all_topic_stats=all_stats,
    )
