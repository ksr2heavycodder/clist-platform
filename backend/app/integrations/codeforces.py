"""
integrations/codeforces.py – Codeforces Official API Client
=============================================================
Codeforces ka official public REST API use karte hain.

API Documentation: https://codeforces.com/apiHelp

Important endpoints:
  user.info        → username, rating, maxRating, rank, country
  user.rating      → rating history (all contest changes)
  user.status      → all submissions (last N)
  contest.list     → list of all contests

API Rules:
  - No authentication needed for public data.
  - Rate limit: ~1 request / 2 seconds (we enforce this via RateLimiter).
  - API returns JSON: {"status": "OK", "result": [...]}
  - On error: {"status": "FAILED", "comment": "..."}

Data normalization:
  Codeforces data ko hamare CodingProfile schema mein map karte hain.
  e.g., CF rank "expert" → rating_title field
"""

import logging
from datetime import datetime, timezone
from typing import Optional

from app.integrations.base import BaseIntegration, PlatformResult

logger = logging.getLogger(__name__)


# Codeforces rank to display title mapping
CF_RANK_TITLES = {
    "newbie": "Newbie",
    "pupil": "Pupil",
    "specialist": "Specialist",
    "expert": "Expert",
    "candidate master": "Candidate Master",
    "master": "Master",
    "international master": "International Master",
    "grandmaster": "Grandmaster",
    "international grandmaster": "International Grandmaster",
    "legendary grandmaster": "Legendary Grandmaster",
}


class CodeforcesClient(BaseIntegration):
    """
    Official Codeforces API client.
    
    Usage:
        cf = CodeforcesClient()
        result = cf.get_user_info("tourist")
        if result.success:
            profile = result.data
    """

    PLATFORM_SLUG = "codeforces"
    BASE_URL = "https://codeforces.com/api"
    RATE_LIMIT_INTERVAL = 2.0   # CF recommends 1 req/sec, we use 2s to be safe

    # ── USER INFO ─────────────────────────────────────────────
    def get_user_info(self, handle: str) -> PlatformResult:
        """
        Fetch Codeforces user profile.
        
        API: GET /api/user.info?handles=<handle>
        
        Returns normalized dict:
          platform_username, current_rating, max_rating,
          rating_title, country, problems_solved (not available via API),
          profile_url, is_verified=True
        
        Note: Codeforces API does NOT provide total problems solved count.
        We calculate it from submissions (get_user_submissions).
        """
        result = self._get(f"{self.BASE_URL}/user.info", params={"handles": handle})
        if not result.success:
            return result

        try:
            json_data = result.data["_json"]

            if json_data.get("status") != "OK":
                comment = json_data.get("comment", "Unknown error")
                # "handles: User with handle X not found" is the CF error
                if "not found" in comment.lower():
                    return PlatformResult.fail(
                        f"Username '{handle}' not found on Codeforces.",
                        status_code=404,
                    )
                return PlatformResult.fail(f"Codeforces API error: {comment}")

            user = json_data["result"][0]
            rank = user.get("rank", "").lower()

            normalized = {
                "platform_username": user.get("handle", handle),
                "current_rating": user.get("rating"),          # None if unrated
                "max_rating": user.get("maxRating"),
                "rating_title": CF_RANK_TITLES.get(rank, rank.title() if rank else None),
                "country": user.get("country"),
                "city": user.get("city"),
                "organization": user.get("organization"),
                "avatar_url": user.get("titlePhoto"),
                "profile_url": f"https://codeforces.com/profile/{handle}",
                "is_verified": True,
                "source": "api",
                # CF doesn't expose total_problems_solved in user.info
                # Will be counted from user.status
                "problems_solved": None,
                "total_submissions": None,
            }
            logger.info(f"[CF] User info fetched: {handle} rating={normalized['current_rating']}")
            return PlatformResult.ok(normalized)

        except (KeyError, IndexError, TypeError) as e:
            logger.error(f"[CF] Parse error in get_user_info: {e}")
            return PlatformResult.fail(f"Failed to parse Codeforces response: {e}")

    # ── RATING HISTORY ─────────────────────────────────────────
    def get_rating_history(self, handle: str) -> PlatformResult:
        """
        Fetch complete contest rating history.
        
        API: GET /api/user.rating?handle=<handle>
        
        Returns list of rating change events:
          [
            {
              "contest_id": 1234,
              "contest_name": "Codeforces Round 917",
              "rank": 234,
              "rating_before": 1500,
              "rating_after": 1543,
              "rating_change": +43,
              "recorded_at": datetime(...)
            },
            ...
          ]
        
        These map directly to our rating_history table.
        """
        result = self._get(f"{self.BASE_URL}/user.rating", params={"handle": handle})
        if not result.success:
            return result

        try:
            json_data = result.data["_json"]

            if json_data.get("status") != "OK":
                comment = json_data.get("comment", "Unknown error")
                return PlatformResult.fail(f"Codeforces API error: {comment}")

            changes = json_data["result"]  # list of rating change objects
            normalized = []

            for change in changes:
                old_rating = change.get("oldRating", 0)
                new_rating = change.get("newRating", 0)
                # CF timestamps are Unix epoch seconds
                ts = change.get("ratingUpdateTimeSeconds", 0)
                recorded_at = datetime.fromtimestamp(ts, tz=timezone.utc) if ts else None

                normalized.append({
                    "contest_name": change.get("contestName", "Unknown Contest"),
                    "platform_contest_id": str(change.get("contestId", "")),
                    "rank": change.get("rank"),
                    "rating": new_rating,
                    "rating_before": old_rating,
                    "rating_after": new_rating,
                    "rating_change": new_rating - old_rating,
                    "recorded_at": recorded_at,
                })

            logger.info(f"[CF] Rating history fetched: {handle}, {len(normalized)} entries")
            return PlatformResult.ok({"history": normalized, "count": len(normalized)})

        except (KeyError, TypeError) as e:
            logger.error(f"[CF] Parse error in get_rating_history: {e}")
            return PlatformResult.fail(f"Failed to parse rating history: {e}")

    # ── SUBMISSIONS ───────────────────────────────────────────
    def get_user_submissions(
        self,
        handle: str,
        count: int = 1000,
        from_index: int = 1,
    ) -> PlatformResult:
        """
        Fetch recent submissions.
        
        API: GET /api/user.status?handle=<handle>&from=1&count=1000
        
        Returns normalized submissions list.
        Each submission maps to our submissions table.
        
        Note: Maximum count per call is 10000 (CF limit).
        We default to 1000 to avoid very long responses on first sync.
        
        Verdict mapping:
          CF "OK" → "AC"
          CF "WRONG_ANSWER" → "WA"
          CF "TIME_LIMIT_EXCEEDED" → "TLE"
          etc.
        """
        result = self._get(
            f"{self.BASE_URL}/user.status",
            params={"handle": handle, "from": from_index, "count": count},
        )
        if not result.success:
            return result

        try:
            json_data = result.data["_json"]

            if json_data.get("status") != "OK":
                return PlatformResult.fail(
                    f"Codeforces API error: {json_data.get('comment', 'Unknown')}"
                )

            raw_submissions = json_data["result"]
            normalized = []
            accepted_problems: set = set()  # for counting unique solved problems

            for sub in raw_submissions:
                verdict_raw = sub.get("verdict", "UNKNOWN")
                verdict = self._map_verdict(verdict_raw)
                ts = sub.get("creationTimeSeconds", 0)
                submitted_at = datetime.fromtimestamp(ts, tz=timezone.utc) if ts else None

                problem = sub.get("problem", {})
                problem_id = f"{problem.get('contestId', '')}{problem.get('index', '')}"
                problem_name = problem.get("name", "Unknown")
                problem_tags = problem.get("tags", [])
                difficulty_rating = problem.get("rating")  # CF problem rating

                if verdict == "AC":
                    accepted_problems.add(problem_id)

                normalized.append({
                    "platform_submission_id": str(sub.get("id", "")),
                    "verdict": verdict,
                    "language": sub.get("programmingLanguage", "Unknown"),
                    "runtime_ms": sub.get("timeConsumedMillis"),
                    "memory_kb": sub.get("memoryConsumedBytes", 0) // 1024
                        if sub.get("memoryConsumedBytes") else None,
                    "submitted_at": submitted_at,
                    "is_in_contest": sub.get("author", {}).get("participantType") == "CONTESTANT",
                    # Problem info
                    "problem_title": problem_name,
                    "problem_platform_id": problem_id,
                    "problem_tags": problem_tags,
                    "problem_difficulty_rating": difficulty_rating,
                    "problem_url": (
                        f"https://codeforces.com/problemset/problem/"
                        f"{problem.get('contestId', '')}/{problem.get('index', '')}"
                        if problem.get("contestId") else None
                    ),
                })

            logger.info(
                f"[CF] Submissions fetched: {handle}, "
                f"{len(normalized)} total, {len(accepted_problems)} unique solved"
            )

            return PlatformResult.ok({
                "submissions": normalized,
                "total_count": len(normalized),
                "problems_solved": len(accepted_problems),
                "total_submissions": len(normalized),
            })

        except (KeyError, TypeError) as e:
            logger.error(f"[CF] Parse error in get_user_submissions: {e}")
            return PlatformResult.fail(f"Failed to parse submissions: {e}")

    # ── VERIFY USERNAME ────────────────────────────────────────
    def verify_user(self, handle: str) -> PlatformResult:
        """
        Quickly verify if a Codeforces handle exists.
        Returns PlatformResult.success=True if user exists.
        
        Uses user.info endpoint – same as get_user_info but lightweight.
        """
        return self.get_user_info(handle)

    # ── HELPERS ───────────────────────────────────────────────
    @staticmethod
    def _map_verdict(cf_verdict: str) -> str:
        """
        Codeforces verdict strings → our VerdictType enum values.
        
        CF uses: OK, WRONG_ANSWER, TIME_LIMIT_EXCEEDED, etc.
        We use: AC, WA, TLE, etc.
        """
        mapping = {
            "OK": "AC",
            "WRONG_ANSWER": "WA",
            "TIME_LIMIT_EXCEEDED": "TLE",
            "MEMORY_LIMIT_EXCEEDED": "MLE",
            "RUNTIME_ERROR": "RE",
            "COMPILATION_ERROR": "CE",
            "PRESENTATION_ERROR": "PE",
            "PARTIAL": "PARTIAL",
            "SKIPPED": "SK",
            "CHALLENGED": "WA",   # Challenge succeeded = WA for submitter
            "TESTING": "UNKNOWN",
            "REJECTED": "UNKNOWN",
        }
        return mapping.get(cf_verdict.upper(), "UNKNOWN")


# ── Singleton instance for reuse ─────────────────────────────
# Services import this directly:  from app.integrations.codeforces import cf_client
cf_client = CodeforcesClient()
