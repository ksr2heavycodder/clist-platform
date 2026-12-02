"""
services/contest_service.py – Upcoming Contests Fetcher
=========================================================
Upcoming Codeforces contests fetch karta hai official API se.

Codeforces API endpoint used:
  GET https://codeforces.com/api/contest.list?gym=false
  → Returns all contests (past + current + upcoming)
  → We filter: status == "BEFORE" (upcoming)

In-Memory Cache kyun?
  - Har request pe Codeforces API call karna slow hoga.
  - Rate limit bhi ho sakta hai.
  - Upcoming contests frequently nahi change hote.
  - Solution: Pehle result cache karo, 30 min baad hi refresh karo.
  - Thread-safe nahi hai (single-process ke liye theek hai).

Error handling:
  - CF API down → empty list return karo + error message
  - Invalid response format → gracefully handle karo
  - Timeout → 10 seconds ke baad fail karo

NOTE: Yeh endpoint auth-required NAHI hai. Upcoming contests public info hai.
"""

import logging
import requests
from datetime import datetime, timezone
from typing import Optional

from app.schemas.analytics import ContestInfo, ContestListResponse

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────────────────────────
# CODEFORCES API CONFIGURATION
# ─────────────────────────────────────────────────────────────────
CF_CONTEST_LIST_URL = "https://codeforces.com/api/contest.list"
CF_CONTEST_BASE_URL = "https://codeforces.com/contest/"

# ─────────────────────────────────────────────────────────────────
# IN-MEMORY CACHE
# ─────────────────────────────────────────────────────────────────
# Cache structure:
#   _cache["data"]       → List[ContestInfo] (last fetched result)
#   _cache["fetched_at"] → datetime (when was it last fetched)
#
# Cache TTL: Kitni der tak cached data valid hai?
# 30 minutes → CF contests frequently nahi change hote
_cache: dict = {
    "data": None,
    "fetched_at": None,
}
CACHE_TTL_MINUTES = 30
MAX_CONTESTS_TO_RETURN = 20   # UI mein itne hi contests show karo


def _is_cache_valid() -> bool:
    """
    Cache valid hai ya nahi check karo.
    
    Valid conditions:
      1. Cache mein data hai (data is not None)
      2. Cache 30 minutes se purana nahi hai
    """
    if _cache["data"] is None or _cache["fetched_at"] is None:
        return False
    
    now = datetime.now(timezone.utc)
    # fetched_at timezone-aware ho sakta hai ya nahi → normalize karo
    fetched_at = _cache["fetched_at"]
    if fetched_at.tzinfo is None:
        fetched_at = fetched_at.replace(tzinfo=timezone.utc)
    
    age_minutes = (now - fetched_at).total_seconds() / 60
    return age_minutes < CACHE_TTL_MINUTES


def _fetch_from_codeforces() -> tuple[list[ContestInfo], Optional[str]]:
    """
    Codeforces API se upcoming contests fetch karo.

    Returns:
        (list_of_contests, error_message_or_None)
        
    API Response Format:
    {
      "status": "OK",
      "result": [
        {
          "id": 1234,
          "name": "Codeforces Round 920 (Div. 1)",
          "type": "CF",
          "phase": "BEFORE",    ← upcoming contest
          "frozen": false,
          "durationSeconds": 7200,
          "startTimeSeconds": 1705320000,  ← Unix timestamp
          ...
        },
        ...
      ]
    }
    """
    try:
        logger.info("Fetching upcoming contests from Codeforces API...")
        
        response = requests.get(
            CF_CONTEST_LIST_URL,
            params={"gym": "false"},   # gym=false → real contests only (no virtual)
            timeout=10,                # 10 seconds timeout
            headers={
                "User-Agent": "CList-Platform/1.0 (Educational Project)"
            }
        )
        response.raise_for_status()   # 4xx/5xx → exception
        
        data = response.json()
        
        # Validate response structure
        if data.get("status") != "OK":
            error_msg = data.get("comment", "Codeforces API returned non-OK status")
            logger.warning(f"CF API non-OK response: {error_msg}")
            return [], error_msg
        
        contests_raw = data.get("result", [])
        
        # Filter: sirf upcoming contests (phase == "BEFORE")
        # Sort by startTimeSeconds (earliest first)
        upcoming = [c for c in contests_raw if c.get("phase") == "BEFORE"]
        upcoming.sort(key=lambda c: c.get("startTimeSeconds", 0))
        
        # Limit to MAX_CONTESTS_TO_RETURN
        upcoming = upcoming[:MAX_CONTESTS_TO_RETURN]
        
        contests: list[ContestInfo] = []
        for c in upcoming:
            contest_id = c.get("id")
            start_ts = c.get("startTimeSeconds")
            
            # startTimeSeconds → Python datetime (UTC)
            if start_ts:
                start_dt = datetime.fromtimestamp(start_ts, tz=timezone.utc)
            else:
                # Agar start time nahi hai toh skip karo
                logger.debug(f"Contest {contest_id} has no startTimeSeconds, skipping")
                continue
            
            contests.append(ContestInfo(
                id=contest_id,
                name=c.get("name", "Unknown Contest"),
                start_time=start_dt,
                duration_seconds=c.get("durationSeconds", 0),
                platform="Codeforces",
                platform_slug="codeforces",
                url=f"{CF_CONTEST_BASE_URL}{contest_id}",
                phase=c.get("phase", "BEFORE"),
            ))
        
        logger.info(f"Fetched {len(contests)} upcoming Codeforces contests.")
        return contests, None
    
    except requests.exceptions.Timeout:
        msg = "Codeforces API request timed out (10s). Try again later."
        logger.error(msg)
        return [], msg
    
    except requests.exceptions.ConnectionError:
        msg = "Cannot connect to Codeforces API. Check your internet connection."
        logger.error(msg)
        return [], msg
    
    except requests.exceptions.HTTPError as e:
        msg = f"Codeforces API returned HTTP error: {e.response.status_code}"
        logger.error(msg)
        return [], msg
    
    except (ValueError, KeyError) as e:
        msg = f"Unexpected Codeforces API response format: {e}"
        logger.error(msg)
        return [], msg


def get_upcoming_contests() -> ContestListResponse:
    """
    Upcoming Codeforces contests return karo.

    Cache logic:
      1. Agar cache valid hai → cached data return karo (fast)
      2. Agar cache expired/empty → CF API call karo → cache karo → return karo
      3. Agar API fail ho → error message ke saath empty list return karo

    Returns:
        ContestListResponse with list of upcoming contests
    """
    # Cache check
    if _is_cache_valid():
        logger.debug("Returning cached contest list.")
        return ContestListResponse(
            total=len(_cache["data"]),
            contests=_cache["data"],
            cached_at=_cache["fetched_at"],
            source_error=None,
        )
    
    # Fresh fetch karo
    contests, error = _fetch_from_codeforces()
    
    # Cache update: even if error, store empty list (avoid hammering CF on failure)
    now = datetime.now(timezone.utc)
    _cache["data"] = contests
    _cache["fetched_at"] = now
    
    return ContestListResponse(
        total=len(contests),
        contests=contests,
        cached_at=now,
        source_error=error,
    )


def clear_contest_cache() -> None:
    """
    Cache manually clear karo.
    Testing ke liye use karo ya admin endpoint ke liye.
    """
    _cache["data"] = None
    _cache["fetched_at"] = None
    logger.info("Contest cache cleared.")
