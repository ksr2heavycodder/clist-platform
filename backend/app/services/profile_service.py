"""
services/profile_service.py – Platform Profile Business Logic
==============================================================
Yahan Phase 4 ki core logic hai:

1. connect_profile()     → Platform username verify karo, profile save karo
2. sync_profile()        → Existing profile ka data refresh karo
3. get_user_profiles()   → User ke saare profiles fetch karo
4. delete_profile()      → Profile disconnect karo
5. _save_rating_history()→ CF rating history DB mein store karo
6. _save_submissions()   → CF submissions DB mein store karo

Design Pattern: "Thin Routes, Fat Services"
  - Route handler: HTTP request/response
  - Service: actual business logic
  - Integration: external API calls
  - Model: DB operations
"""

import csv
import hashlib
import io
import logging
import re
import time
from datetime import datetime, timezone
from typing import List, Optional

from fastapi import HTTPException, status
from sqlalchemy import or_
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app.models.coding_profile import CodingProfile
from app.models.platform import Platform
from app.models.rating_history import RatingHistory
from app.models.submission import Submission, VerdictType
from app.models.problem import Problem, Tag, ProblemTag, DifficultyLevel
from app.models.sync_log import SyncLog
from app.models.user import User
from app.schemas.profile import ProfileConnect, SyncResponse
from app.integrations import get_client, SUPPORTED_PLATFORMS
from app.integrations.base import PlatformResult

logger = logging.getLogger(__name__)


DEFAULT_PLATFORMS = (
    ("Codeforces", "codeforces", "https://codeforces.com", "https://codeforces.com/api", True),
    ("LeetCode", "leetcode", "https://leetcode.com", "https://leetcode.com/graphql", True),
    ("CodeChef", "codechef", "https://www.codechef.com", None, False),
    ("GeeksforGeeks", "geeksforgeeks", "https://www.geeksforgeeks.org", None, False),
)


def seed_default_platforms(db: Session) -> None:
    """Ensure core coding platforms exist in DB (safe for fresh Aiven/MySQL DBs)."""
    changed = False
    for name, slug, base_url, api_url, supports_api in DEFAULT_PLATFORMS:
        exists = db.query(Platform).filter(Platform.slug == slug).first()
        if not exists:
            db.add(
                Platform(
                    name=name,
                    slug=slug,
                    base_url=base_url,
                    api_base_url=api_url,
                    is_active=True,
                    supports_api=supports_api,
                )
            )
            changed = True
    if changed:
        db.commit()


def _ensure_platform(db: Session, platform_slug: str) -> Optional[Platform]:
    """Return Platform row by slug, auto-creating known platforms if DB wasn't seeded."""
    platform = db.query(Platform).filter(Platform.slug == platform_slug).first()
    if platform:
        return platform

    for name, slug, base_url, api_url, supports_api in DEFAULT_PLATFORMS:
        if slug == platform_slug:
            platform = Platform(
                name=name,
                slug=slug,
                base_url=base_url,
                api_base_url=api_url,
                is_active=True,
                supports_api=supports_api,
            )
            db.add(platform)
            db.flush()
            return platform
    return None


# ─────────────────────────────────────────────────────────────
# CONNECT PROFILE
# ─────────────────────────────────────────────────────────────
def connect_profile(
    db: Session,
    user: User,
    payload: ProfileConnect,
) -> CodingProfile:
    """
    Naya platform profile connect karo.
    
    Steps:
      1. Platform slug validate karo
      2. Platform DB record dhundho (or auto-seed if fresh cloud DB)
      3. Duplicate check: (user_id, platform_id) unique hona chahiye
      4. Platform-specific verification (wrapped safely so external errors fall back cleanly)
      5. CodingProfile DB mein save karo
      6. Rating history + submissions fetch/save karo
      7. SyncLog record karo
    """
    platform_slug = payload.platform.lower()

    # Step 1: Validate platform
    if platform_slug not in SUPPORTED_PLATFORMS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported platform: '{platform_slug}'. "
                   f"Supported: {SUPPORTED_PLATFORMS}",
        )

    # Step 2: Get or auto-create Platform from DB
    platform = _ensure_platform(db, platform_slug)
    if not platform:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Platform '{platform_slug}' is not supported.",
        )

    # Step 3: Duplicate check
    existing = db.query(CodingProfile).filter(
        CodingProfile.user_id == user.id,
        CodingProfile.platform_id == platform.id,
    ).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"You already have a {platform.name} profile connected "
                f"(username: {existing.platform_username}). "
                "Delete it first to connect a different account."
            ),
        )

    # Step 4: Platform-specific verification & data fetch (never raise unhandled exceptions)
    sync_start = time.monotonic()
    try:
        platform_data, is_verified, sync_error = _verify_and_fetch(
            platform_slug=platform_slug,
            username=payload.username,
            manual_data=payload.manual_data,
        )
    except Exception as exc:
        logger.error(
            f"Unexpected error fetching {platform_slug} profile '{payload.username}': {exc}",
            exc_info=True,
        )
        platform_data = None
        is_verified = False
        sync_error = (
            f"Auto-fetch failed ({exc}). Profile saved; you can sync later or use manual/CSV import."
        )
    sync_duration_ms = int((time.monotonic() - sync_start) * 1000)

    # Step 5: Create CodingProfile record
    profile = _build_profile(
        user_id=user.id,
        platform_id=platform.id,
        username=payload.username,
        platform_data=platform_data,
        is_verified=is_verified,
        sync_error=sync_error,
    )

    try:
        db.add(profile)
        db.flush()  # Get the ID without committing yet

        # Step 6: Save rating history & submissions (Codeforces & LeetCode)
        ratings_saved = 0
        submissions_saved = 0

        if platform_slug in ("codeforces", "leetcode") and platform_data:
            ratings_saved = _save_rating_history(
                db, profile.id, platform_data.get("rating_history", [])
            )
            submissions_saved = _save_submissions(
                db,
                profile.id,
                platform_data.get("submissions", []),
                platform_id=platform.id,
            )

        db.commit()
        db.refresh(profile)

        # Step 7: Log sync (best-effort; never fail profile connect if logging fails)
        try:
            _log_sync(
                db=db,
                user_id=user.id,
                profile_id=profile.id,
                platform_slug=platform_slug,
                sync_type="initial",
                success=is_verified,
                error=sync_error,
                submissions_fetched=submissions_saved,
                ratings_fetched=ratings_saved,
                duration_ms=sync_duration_ms,
            )
        except Exception as log_exc:
            db.rollback()
            logger.warning(f"Non-fatal SyncLog write error: {log_exc}")

        logger.info(
            f"Profile connected: user={user.id} platform={platform_slug} "
            f"username={payload.username} verified={is_verified}"
        )
        return profile

    except IntegrityError as e:
        db.rollback()
        logger.error(f"IntegrityError connecting profile: {e}")
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Profile already exists or database constraint violated.",
        )
    except SQLAlchemyError as e:
        db.rollback()
        logger.error(f"Database error connecting profile: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error while saving profile. Please try again.",
        )


def _verify_and_fetch(
    platform_slug: str,
    username: str,
    manual_data,
) -> tuple[Optional[dict], bool, Optional[str]]:
    """
    Platform-specific verification logic.
    
    Returns: (platform_data_dict, is_verified, error_message)
    """
    client = get_client(platform_slug)

    if platform_slug == "codeforces":
        # ── CODEFORCES: Use official API ──────────────────────
        result = client.get_user_info(username)
        if not result.success:
            # Still allow connection but mark as unverified
            return None, False, result.error

        combined_data = dict(result.data)

        # Fetch rating history (separate API call)
        rating_result = client.get_rating_history(username)
        if rating_result.success:
            combined_data["rating_history"] = rating_result.data.get("history", [])
        else:
            combined_data["rating_history"] = []
            logger.warning(f"[CF] Could not fetch rating history: {rating_result.error}")

        # Fetch submissions (separate API call, count=500 for initial)
        sub_result = client.get_user_submissions(username, count=500)
        if sub_result.success:
            combined_data["submissions"] = sub_result.data.get("submissions", [])
            # Update problems_solved from actual submission count
            combined_data["problems_solved"] = sub_result.data.get("problems_solved")
            combined_data["total_submissions"] = sub_result.data.get("total_submissions")
        else:
            combined_data["submissions"] = []
            logger.warning(f"[CF] Could not fetch submissions: {sub_result.error}")

        return combined_data, True, None

    elif platform_slug == "leetcode":
        # ── LEETCODE: Try GraphQL, fall back to manual ────────
        if manual_data:
            # User explicitly provided manual data → use it
            result = client.build_manual_profile(
                username=username,
                problems_solved=manual_data.problems_solved,
                current_rating=manual_data.current_rating,
                contests_participated=manual_data.contests_participated,
                global_rank=manual_data.global_rank,
            )
            return result.data, False, None
        else:
            # Try GraphQL auto-fetch
            result = client.get_user_info(username)
            if result.success:
                return result.data, True, None
            else:
                # GraphQL failed → store with error, suggest manual entry
                logger.warning(f"[LC] Auto-fetch failed for {username}: {result.error}")
                return None, False, (
                    f"Auto-fetch failed: {result.error}. "
                    "Profile saved. Use manual entry to add your stats."
                )

    elif platform_slug == "codechef":
        # ── CODECHEF: Manual only ─────────────────────────────
        if not manual_data:
            # Accept without data – user can fill in later
            return {
                "platform_username": username,
                "source": "manual",
                "data_source_note": "No stats provided. Update manually.",
            }, False, None

        result = client.build_manual_profile(
            username=username,
            rating=manual_data.current_rating,
            max_rating=manual_data.max_rating,
            rating_title=manual_data.rating_title,
            problems_solved=manual_data.problems_solved,
            contests_participated=manual_data.contests_participated,
            global_rank=manual_data.global_rank,
            country_rank=manual_data.country_rank,
            country=manual_data.country,
        )
        if not result.success:
            return None, False, result.error
        return result.data, False, None

    return None, False, "Unknown platform"


def _build_profile(
    user_id: int,
    platform_id: int,
    username: str,
    platform_data: Optional[dict],
    is_verified: bool,
    sync_error: Optional[str],
) -> CodingProfile:
    """
    CodingProfile ORM object banao from fetched platform data.
    
    platform_data = None → sirf username store karo (minimal profile)
    """
    now = datetime.now(timezone.utc)
    sync_status = "success" if is_verified else ("failed" if sync_error else "manual")

    profile = CodingProfile(
        user_id=user_id,
        platform_id=platform_id,
        platform_username=username,
        is_verified=is_verified,
        sync_status=sync_status,
        sync_error=sync_error,
        last_synced_at=now if platform_data else None,
    )

    if platform_data:
        profile.profile_url = platform_data.get("profile_url")
        profile.current_rating = platform_data.get("current_rating")
        profile.max_rating = platform_data.get("max_rating")
        rating_title = platform_data.get("rating_title")
        profile.rating_title = rating_title[:50] if rating_title else None
        profile.global_rank = platform_data.get("global_rank")
        profile.country_rank = platform_data.get("country_rank")
        profile.problems_solved = platform_data.get("problems_solved") or 0
        profile.total_submissions = platform_data.get("total_submissions") or 0
        acc_rate = platform_data.get("acceptance_rate")
        profile.acceptance_rate = str(acc_rate)[:10] if acc_rate else None
        profile.contests_participated = platform_data.get("contests_participated") or 0

    return profile


# ─────────────────────────────────────────────────────────────
# SAVE RATING HISTORY
# ─────────────────────────────────────────────────────────────
def _save_rating_history(
    db: Session,
    profile_id: int,
    history: list,
) -> int:
    """
    CF/LC rating history ko rating_history table mein save karo.
    
    Deduplication: same profile_id + recorded_at already exists → skip.
    
    Returns count of rows inserted.
    """
    if not history:
        return 0

    saved = 0
    for entry in history:
        recorded_at = entry.get("recorded_at")
        if not recorded_at:
            continue

        # Check for duplicate
        exists = db.query(RatingHistory).filter(
            RatingHistory.coding_profile_id == profile_id,
            RatingHistory.recorded_at == recorded_at,
        ).first()
        if exists:
            continue

        contest_name = entry.get("contest_name")
        rh = RatingHistory(
            coding_profile_id=profile_id,
            rating=entry.get("rating", 0),
            rating_change=entry.get("rating_change"),
            rank=entry.get("rank"),
            contest_name=str(contest_name)[:255] if contest_name else None,
            recorded_at=recorded_at,
        )
        db.add(rh)
        saved += 1

    logger.info(f"Rating history: {saved} new entries saved for profile={profile_id}")
    return saved


# ─────────────────────────────────────────────────────────────
# SAVE SUBMISSIONS
# ─────────────────────────────────────────────────────────────
def _normalize_verdict(verdict_str: Optional[str]) -> VerdictType:
    """Normalize platform or CSV verdict string into VerdictType enum."""
    if not verdict_str:
        return VerdictType.UNKNOWN
    upper = verdict_str.strip().upper()
    aliases = {
        "OK": "AC",
        "ACCEPTED": "AC",
        "WRONG_ANSWER": "WA",
        "WRONG ANSWER": "WA",
        "TIME_LIMIT_EXCEEDED": "TLE",
        "TIME LIMIT EXCEEDED": "TLE",
        "TIME_LIMIT": "TLE",
        "MEMORY_LIMIT_EXCEEDED": "MLE",
        "MEMORY LIMIT EXCEEDED": "MLE",
        "MEMORY_LIMIT": "MLE",
        "RUNTIME_ERROR": "RE",
        "RUNTIME ERROR": "RE",
        "COMPILATION_ERROR": "CE",
        "COMPILATION ERROR": "CE",
        "COMPILE_ERROR": "CE",
        "PRESENTATION_ERROR": "PE",
        "SKIPPED": "SK",
    }
    normalized = aliases.get(upper, upper)
    try:
        return VerdictType(normalized)
    except ValueError:
        return VerdictType.UNKNOWN


def _save_submissions(
    db: Session,
    profile_id: int,
    submissions: list,
    platform_id: Optional[int] = None,
) -> int:
    """
    Platform submissions ko submissions table mein save karo.

    For each submission:
      1. Find or create Problem record (linked to platform_id)
      2. Save/link Tags
      3. Create Submission record (skip if platform_submission_id exists)

    Returns count of submissions inserted.
    """
    if not submissions:
        return 0

    saved = 0

    for sub in submissions:
        raw_sub_id = sub.get("platform_submission_id")
        platform_sub_id = str(raw_sub_id)[:100] if raw_sub_id else None

        # Deduplication: skip if already imported
        if platform_sub_id:
            exists = db.query(Submission).filter(
                Submission.platform_submission_id == platform_sub_id,
                Submission.coding_profile_id == profile_id,
            ).first()
            if exists:
                continue

        # Find or create Problem
        problem = _get_or_create_problem(db, sub, platform_id=platform_id)

        # Map verdict string → VerdictType enum
        verdict = _normalize_verdict(sub.get("verdict", "UNKNOWN"))
        raw_lang = sub.get("language")

        submission = Submission(
            coding_profile_id=profile_id,
            problem_id=problem.id if problem else None,
            platform_submission_id=platform_sub_id,
            verdict=verdict,
            language=str(raw_lang)[:50] if raw_lang else None,
            runtime_ms=sub.get("runtime_ms"),
            memory_kb=sub.get("memory_kb"),
            is_in_contest=sub.get("is_in_contest", False),
            submitted_at=sub.get("submitted_at") or datetime.now(timezone.utc),
        )
        db.add(submission)
        saved += 1

    logger.info(f"Submissions: {saved} new entries saved for profile={profile_id}")
    return saved


def _map_difficulty(sub: dict) -> tuple[DifficultyLevel, Optional[int]]:
    """Map difficulty string or numeric rating to (DifficultyLevel, rating)."""
    difficulty_rating = sub.get("problem_difficulty_rating")
    raw_diff = (sub.get("problem_difficulty") or "").strip().lower()

    if raw_diff in ("easy", "medium", "hard", "very_hard"):
        level = DifficultyLevel(raw_diff)
        if difficulty_rating is None:
            default_ratings = {
                DifficultyLevel.EASY: 1000,
                DifficultyLevel.MEDIUM: 1500,
                DifficultyLevel.HARD: 2100,
                DifficultyLevel.VERY_HARD: 2600,
            }
            difficulty_rating = default_ratings.get(level)
        return level, difficulty_rating

    if difficulty_rating is not None:
        if difficulty_rating < 1300:
            return DifficultyLevel.EASY, difficulty_rating
        elif difficulty_rating < 1900:
            return DifficultyLevel.MEDIUM, difficulty_rating
        elif difficulty_rating < 2500:
            return DifficultyLevel.HARD, difficulty_rating
        return DifficultyLevel.VERY_HARD, difficulty_rating

    return DifficultyLevel.UNKNOWN, None


def _get_or_create_problem(
    db: Session,
    sub: dict,
    platform_id: Optional[int] = None,
) -> Optional[Problem]:
    """
    Platform problem ID se Problem record dhundho ya banao.
    Problem.platform_id aur Tags bhi create/link karo.
    """
    raw_prob_id = sub.get("problem_platform_id")
    if not raw_prob_id:
        return None
    problem_platform_id = str(raw_prob_id)[:50]

    problem = None
    if platform_id is not None:
        problem = db.query(Problem).filter(
            Problem.platform_id == platform_id,
            Problem.platform_problem_id == problem_platform_id,
        ).first()

    if not problem:
        problem = db.query(Problem).filter(
            Problem.platform_id.is_(None),
            Problem.platform_problem_id == problem_platform_id,
        ).first()
        if problem and platform_id is not None:
            problem.platform_id = platform_id

    if not problem:
        difficulty, difficulty_rating = _map_difficulty(sub)
        raw_title = sub.get("problem_title") or "Unknown"

        problem = Problem(
            title=str(raw_title)[:255],
            platform_id=platform_id,
            platform_problem_id=problem_platform_id,
            difficulty=difficulty,
            difficulty_rating=difficulty_rating,
            url=sub.get("problem_url"),
        )
        db.add(problem)
        db.flush()  # Get problem.id

    # Create/link tags (check both slug and name uniqueness to avoid MySQL IntegrityError)
    for tag_name in sub.get("problem_tags", []):
        clean_name = str(tag_name).strip()[:100]
        if not clean_name:
            continue
        tag_slug = re.sub(r"[^a-z0-9]+", "-", clean_name.lower()).strip("-")[:100]
        if not tag_slug:
            continue
        tag = db.query(Tag).filter(
            or_(Tag.slug == tag_slug, Tag.name == clean_name)
        ).first()
        if not tag:
            tag = Tag(
                name=clean_name,
                slug=tag_slug,
                category="algorithm",
            )
            db.add(tag)
            db.flush()

        pt_exists = db.query(ProblemTag).filter(
            ProblemTag.problem_id == problem.id,
            ProblemTag.tag_id == tag.id,
        ).first()
        if not pt_exists:
            db.add(ProblemTag(problem_id=problem.id, tag_id=tag.id))

    return problem


# ─────────────────────────────────────────────────────────────
# SYNC PROFILE (refresh existing)
# ─────────────────────────────────────────────────────────────
def sync_profile(db: Session, user: User, profile_id: int) -> SyncResponse:
    """
    Existing profile ka data platform se refresh karo.
    
    POST /api/profiles/{profile_id}/sync
    """
    profile = db.query(CodingProfile).filter(
        CodingProfile.id == profile_id,
        CodingProfile.user_id == user.id,  # Ensure ownership
    ).first()

    if not profile:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Profile not found or not owned by you.",
        )

    platform = db.query(Platform).filter(
        Platform.id == profile.platform_id
    ).first()
    platform_slug = platform.slug if platform else "unknown"
    platform_label = platform.name if platform else platform_slug

    # Manual-only platforms (CodeChef / GeeksforGeeks) have no public API to sync
    if platform_slug in ("codechef", "geeksforgeeks"):
        return SyncResponse(
            profile_id=profile.id,
            platform=platform_slug,
            status=profile.sync_status or "manual",
            submissions_fetched=0,
            ratings_fetched=0,
            message=(
                f"{platform_label} has no public API; existing manual/CSV stats preserved. "
                "Use Bulk CSV Import to add submissions."
            ),
            synced_at=datetime.now(timezone.utc),
        )

    sync_start = time.monotonic()
    try:
        platform_data, is_verified, sync_error = _verify_and_fetch(
            platform_slug=platform_slug,
            username=profile.platform_username,
            manual_data=None,
        )
    except Exception as exc:
        logger.error(f"Unexpected error syncing {platform_slug}: {exc}", exc_info=True)
        platform_data, is_verified, sync_error = None, False, f"Sync error: {exc}"
    sync_duration_ms = int((time.monotonic() - sync_start) * 1000)

    ratings_saved = 0
    submissions_saved = 0

    if platform_data:
        # Update profile stats (with safe column lengths)
        profile.current_rating = platform_data.get("current_rating", profile.current_rating)
        profile.max_rating = platform_data.get("max_rating", profile.max_rating)
        rating_title = platform_data.get("rating_title", profile.rating_title)
        profile.rating_title = str(rating_title)[:50] if rating_title else None
        profile.global_rank = platform_data.get("global_rank", profile.global_rank)
        profile.problems_solved = platform_data.get("problems_solved") or profile.problems_solved
        profile.total_submissions = platform_data.get("total_submissions") or profile.total_submissions
        acc_rate = platform_data.get("acceptance_rate", profile.acceptance_rate)
        profile.acceptance_rate = str(acc_rate)[:10] if acc_rate else None
        profile.contests_participated = platform_data.get("contests_participated") or profile.contests_participated
        profile.is_verified = is_verified
        profile.last_synced_at = datetime.now(timezone.utc)
        profile.sync_status = "success" if is_verified else "partial"
        profile.sync_error = sync_error

        if platform_slug in ("codeforces", "leetcode"):
            ratings_saved = _save_rating_history(
                db, profile.id, platform_data.get("rating_history", [])
            )
            submissions_saved = _save_submissions(
                db,
                profile.id,
                platform_data.get("submissions", []),
                platform_id=profile.platform_id,
            )
    else:
        profile.sync_status = "failed"
        profile.sync_error = sync_error

    db.commit()

    try:
        _log_sync(
            db=db,
            user_id=user.id,
            profile_id=profile.id,
            platform_slug=platform_slug,
            sync_type="auto",
            success=bool(platform_data),
            error=sync_error,
            submissions_fetched=submissions_saved,
            ratings_fetched=ratings_saved,
            duration_ms=sync_duration_ms,
        )
    except Exception as log_exc:
        db.rollback()
        logger.warning(f"Non-fatal SyncLog write error: {log_exc}")

    return SyncResponse(
        profile_id=profile.id,
        platform=platform_slug,
        status=profile.sync_status,
        submissions_fetched=submissions_saved,
        ratings_fetched=ratings_saved,
        message=(
            sync_error
            or f"Synced {platform_label}: {submissions_saved} submissions, {ratings_saved} rating entries fetched."
        ),
        synced_at=datetime.now(timezone.utc),
    )


# ─────────────────────────────────────────────────────────────
# GET USER PROFILES
# ─────────────────────────────────────────────────────────────
def get_user_profiles(db: Session, user: User) -> List[CodingProfile]:
    """User ke saare connected profiles return karo."""
    return (
        db.query(CodingProfile)
        .filter(CodingProfile.user_id == user.id)
        .all()
    )


# ─────────────────────────────────────────────────────────────
# DELETE PROFILE
# ─────────────────────────────────────────────────────────────
def delete_profile(db: Session, user: User, profile_id: int) -> None:
    """Profile disconnect karo (delete from DB)."""
    profile = db.query(CodingProfile).filter(
        CodingProfile.id == profile_id,
        CodingProfile.user_id == user.id,
    ).first()

    if not profile:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Profile not found or not owned by you.",
        )

    db.delete(profile)
    db.commit()
    logger.info(f"Profile deleted: id={profile_id} user={user.id}")


# ─────────────────────────────────────────────────────────────
# SYNC LOG HELPER
# ─────────────────────────────────────────────────────────────
def _log_sync(
    db: Session,
    user_id: int,
    profile_id: int,
    platform_slug: str,
    sync_type: str,
    success: bool,
    error: Optional[str],
    submissions_fetched: int = 0,
    ratings_fetched: int = 0,
    duration_ms: int = 0,
) -> None:
    """Sync audit log entry create karo."""
    now = datetime.now(timezone.utc)
    log = SyncLog(
        user_id=user_id,
        coding_profile_id=profile_id,
        platform_slug=platform_slug,
        sync_type=sync_type,
        status="success" if success else "failed",
        is_success=success,
        submissions_fetched=submissions_fetched,
        ratings_fetched=ratings_fetched,
        error_message=error,
        started_at=now,
        completed_at=now,
        duration_ms=duration_ms,
    )
    db.add(log)
    db.commit()


# ─────────────────────────────────────────────────────────────
# BULK SUBMISSION CSV IMPORT
# ─────────────────────────────────────────────────────────────
SUBMISSION_CSV_TEMPLATE = (
    "platform,title,tags,difficulty,verdict,date\n"
    "leetcode,Two Sum,Arrays;Hash Table,Easy,AC,2026-01-15\n"
    "leetcode,Longest Increasing Subsequence,Dynamic Programming;Binary Search,Medium,WA,2026-01-16\n"
    "codechef,Chef and Strings,Strings;Greedy,Easy,AC,2026-01-18\n"
    "geeksforgeeks,Detect Cycle in a Directed Graph,Graphs;DFS,Medium,AC,2026-01-20\n"
)

_PLATFORM_METADATA = {
    "codeforces": ("Codeforces", "https://codeforces.com", True),
    "leetcode": ("LeetCode", "https://leetcode.com", True),
    "codechef": ("CodeChef", "https://www.codechef.com", False),
    "geeksforgeeks": ("GeeksforGeeks", "https://www.geeksforgeeks.org", False),
}

_PLATFORM_ALIASES = {
    "cf": "codeforces",
    "codeforces": "codeforces",
    "lc": "leetcode",
    "leetcode": "leetcode",
    "cc": "codechef",
    "codechef": "codechef",
    "gfg": "geeksforgeeks",
    "geeksforgeeks": "geeksforgeeks",
}


def _parse_submission_date(raw_date: Optional[str]) -> datetime:
    """Parse flexible date strings into timezone-aware UTC datetime."""
    if not raw_date or not raw_date.strip():
        return datetime.now(timezone.utc)

    cleaned = raw_date.strip()
    try:
        dt = datetime.fromisoformat(cleaned.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except ValueError:
        pass

    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%d-%m-%Y", "%d/%m/%Y", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(cleaned, fmt).replace(tzinfo=timezone.utc)
        except ValueError:
            continue

    return datetime.now(timezone.utc)


def import_submissions_csv(db: Session, user: User, csv_text: str) -> dict:
    """
    Bulk import problem submission history from CSV text.

    Expected CSV columns:
      platform,title,tags,difficulty,verdict,date

    - Automatically creates/links Platform, CodingProfile, Problem, Tag, and Submission rows.
    - Deduplicates identical submissions via deterministic platform_submission_id hash.
    - Returns {"imported": int, "message": str}.
    """
    cleaned_csv = (csv_text or "").lstrip("\ufeff").strip()
    if not cleaned_csv:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="CSV content is empty.",
        )

    reader = csv.DictReader(io.StringIO(cleaned_csv))
    if not reader.fieldnames:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="CSV must include a header row: platform,title,tags,difficulty,verdict,date",
        )

    normalized_headers = [h.strip().lower() for h in reader.fieldnames if h]
    if "platform" not in normalized_headers or "title" not in normalized_headers:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="CSV must contain 'platform' and 'title' columns (format: platform,title,tags,difficulty,verdict,date).",
        )

    platform_cache: dict[str, Platform] = {}
    profile_cache: dict[int, CodingProfile] = {}
    touched_profiles: set[int] = set()

    imported = 0
    skipped = 0
    errors: list[str] = []

    for row_num, raw_row in enumerate(reader, start=2):
        # Normalize keys (strip whitespace, lowercase)
        row = {
            (k.strip().lower() if k else ""): (v.strip() if isinstance(v, str) else "")
            for k, v in raw_row.items()
        }

        if not any(row.values()):
            continue

        raw_platform = row.get("platform", "").lower()
        title = row.get("title", "")

        if not raw_platform or not title:
            skipped += 1
            errors.append(f"Row {row_num}: missing platform or title.")
            continue

        platform_slug = _PLATFORM_ALIASES.get(raw_platform)
        if not platform_slug:
            skipped += 1
            errors.append(f"Row {row_num}: unsupported platform '{raw_platform}'.")
            continue

        # Fetch or create Platform record
        platform = platform_cache.get(platform_slug)
        if not platform:
            platform = db.query(Platform).filter(Platform.slug == platform_slug).first()
            if not platform:
                name, base_url, supports_api = _PLATFORM_METADATA[platform_slug]
                platform = Platform(
                    name=name,
                    slug=platform_slug,
                    base_url=base_url,
                    is_active=True,
                    supports_api=supports_api,
                )
                db.add(platform)
                db.flush()
            platform_cache[platform_slug] = platform

        # Fetch or create user's CodingProfile for this platform
        profile = profile_cache.get(platform.id)
        if not profile:
            profile = db.query(CodingProfile).filter(
                CodingProfile.user_id == user.id,
                CodingProfile.platform_id == platform.id,
            ).first()
            if not profile:
                profile = CodingProfile(
                    user_id=user.id,
                    platform_id=platform.id,
                    platform_username=user.username,
                    profile_url=f"{platform.base_url.rstrip('/')}/{user.username}",
                    is_verified=False,
                    sync_status="manual",
                    last_synced_at=datetime.now(timezone.utc),
                )
                db.add(profile)
                db.flush()
            profile_cache[platform.id] = profile

        raw_tags = row.get("tags", "")
        tags = [t.strip() for t in re.split(r"[;|,]", raw_tags) if t.strip()]

        raw_diff = row.get("difficulty", "")
        diff_rating = int(raw_diff) if raw_diff.isdigit() else None
        diff_str = "" if raw_diff.isdigit() else raw_diff

        raw_verdict = row.get("verdict", "")
        verdict_enum = _normalize_verdict(raw_verdict)
        raw_date = row.get("date", "")
        submitted_at = _parse_submission_date(raw_date)

        title_slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:40] or "problem"
        sub_fingerprint = hashlib.sha256(
            f"{user.id}|{platform_slug}|{title.lower()}|{verdict_enum.value}|{raw_date}".encode("utf-8")
        ).hexdigest()[:24]

        sub_dict = {
            "platform_submission_id": f"csv_{sub_fingerprint}",
            "problem_platform_id": f"csv_{title_slug}",
            "problem_title": title[:255],
            "problem_tags": tags,
            "problem_difficulty": diff_str,
            "problem_difficulty_rating": diff_rating,
            "verdict": verdict_enum.value,
            "language": "CSV Import",
            "submitted_at": submitted_at,
        }

        saved_count = _save_submissions(
            db,
            profile.id,
            [sub_dict],
            platform_id=platform.id,
        )
        if saved_count > 0:
            imported += saved_count
            touched_profiles.add(profile.id)
        else:
            skipped += 1

    # Update profile counters for modified profiles
    for pid in touched_profiles:
        prof = db.query(CodingProfile).filter(CodingProfile.id == pid).first()
        if prof:
            total_sub_count = db.query(Submission).filter(
                Submission.coding_profile_id == pid
            ).count()
            ac_prob_count = (
                db.query(Submission.problem_id)
                .filter(
                    Submission.coding_profile_id == pid,
                    Submission.verdict == VerdictType.ACCEPTED,
                    Submission.problem_id.isnot(None),
                )
                .distinct()
                .count()
            )
            prof.total_submissions = max(prof.total_submissions or 0, total_sub_count)
            prof.problems_solved = max(prof.problems_solved or 0, ac_prob_count)
            prof.last_synced_at = datetime.now(timezone.utc)

    db.commit()

    if imported == 0 and errors:
        msg = f"No submissions imported. {errors[0]}"
    elif skipped > 0:
        msg = f"Imported {imported} submission(s); skipped {skipped} duplicate or invalid row(s)."
    else:
        msg = f"Successfully imported {imported} submission(s)!"

    logger.info(f"CSV submission import: user={user.id} imported={imported} skipped={skipped}")
    return {"imported": imported, "message": msg}
