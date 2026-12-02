"""
integrations/leetcode.py – LeetCode Integration
=================================================
Fetches profile stats, contest ranking history, and recent accepted
submissions (with topic tags) via LeetCode's public GraphQL endpoint.
"""

import logging
import time
from datetime import datetime, timezone
from typing import Optional

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from app.integrations.base import BaseIntegration, PlatformResult

logger = logging.getLogger(__name__)

LC_USER_PROFILE_QUERY = """
query getUserProfile($username: String!) {
  matchedUser(username: $username) {
    username
    profile {
      ranking
      userAvatar
      realName
      countryName
    }
    submitStats {
      acSubmissionNum {
        difficulty
        count
        submissions
      }
      totalSubmissionNum {
        difficulty
        count
        submissions
      }
    }
    tagProblemCounts {
      advanced {
        tagName
        tagSlug
        problemsSolved
      }
      intermediate {
        tagName
        tagSlug
        problemsSolved
      }
      fundamental {
        tagName
        tagSlug
        problemsSolved
      }
    }
  }
}
"""

LC_CONTEST_QUERY = """
query getUserContestRanking($username: String!) {
  userContestRanking(username: $username) {
    attendedContestsCount
    rating
    globalRanking
    totalParticipants
    topPercentage
  }
  userContestRankingHistory(username: $username) {
    attended
    rating
    ranking
    contest {
      title
      startTime
    }
  }
}
"""

LC_RECENT_SUBMISSIONS_QUERY = """
query getRecentSubmissions($username: String!, $limit: Int!) {
  recentAcSubmissionList(username: $username, limit: $limit) {
    id
    title
    titleSlug
    timestamp
  }
}
"""

LC_QUESTION_DETAIL_QUERY = """
query getQuestionDetail($titleSlug: String!) {
  question(titleSlug: $titleSlug) {
    questionFrontendId
    title
    difficulty
    topicTags {
      name
      slug
    }
  }
}
"""


class LeetCodeClient(BaseIntegration):
    PLATFORM_SLUG = "leetcode"
    BASE_URL = "https://leetcode.com"
    GRAPHQL_URL = "https://leetcode.com/graphql"
    TIMEOUT = 6
    RATE_LIMIT_INTERVAL = 0.25

    def __init__(self):
        super().__init__()
        self.session.headers.update({
            "Content-Type": "application/json",
            "Referer": "https://leetcode.com",
            "Origin": "https://leetcode.com",
        })

    def _build_session(self) -> requests.Session:
        """Use fast fail-safe retry policy so Render's 30s timeout is never exceeded."""
        session = requests.Session()
        retry = Retry(
            total=1,
            backoff_factor=0.3,
            status_forcelist=[502, 503, 504],
            allowed_methods=["GET", "POST"],
        )
        adapter = HTTPAdapter(max_retries=retry)
        session.mount("https://", adapter)
        session.mount("http://", adapter)
        session.headers.update({
            "User-Agent": "Mozilla/5.0 (compatible; CList-Platform/1.0)",
            "Accept": "application/json",
        })
        return session

    def _graphql(self, query: str, variables: dict) -> PlatformResult:
        self.rate_limiter.wait()
        try:
            response = self.session.post(
                self.GRAPHQL_URL,
                json={"query": query, "variables": variables},
                timeout=self.TIMEOUT,
            )
            if response.status_code == 403:
                return PlatformResult.fail(
                    "LeetCode blocked the request. Use manual entry instead.",
                    status_code=403,
                )
            if response.status_code == 429:
                return PlatformResult.fail("LeetCode rate limit hit.", status_code=429)
            if response.status_code >= 400:
                return PlatformResult.fail(
                    f"LeetCode returned HTTP {response.status_code}",
                    status_code=response.status_code,
                )
            return PlatformResult.ok({"_json": response.json()})
        except requests.Timeout:
            return PlatformResult.fail("LeetCode request timed out.")
        except requests.ConnectionError:
            return PlatformResult.fail("Could not connect to LeetCode.")
        except Exception as e:
            return PlatformResult.fail(f"LeetCode request failed: {e}")

    def get_user_info(self, username: str) -> PlatformResult:
        result = self._graphql(
            LC_USER_PROFILE_QUERY,
            variables={"username": username},
        )
        if not result.success:
            return result

        try:
            json_data = result.data["_json"]
            if "errors" in json_data and not (json_data.get("data") or {}).get("matchedUser"):
                err = json_data["errors"][0].get("message", "GraphQL error")
                return PlatformResult.fail(f"LeetCode: {err}")

            matched = (json_data.get("data") or {}).get("matchedUser")
            if matched is None:
                return PlatformResult.fail(
                    f"Username '{username}' not found on LeetCode.",
                    status_code=404,
                )

            profile = matched.get("profile") or {}
            submit_stats = matched.get("submitStats") or {}
            ac_counts = {
                s["difficulty"]: s["count"]
                for s in (submit_stats.get("acSubmissionNum") or [])
                if isinstance(s, dict) and "difficulty" in s and "count" in s
            }
            total_counts = {
                s["difficulty"]: s["submissions"]
                for s in (submit_stats.get("totalSubmissionNum") or [])
                if isinstance(s, dict) and "difficulty" in s and "submissions" in s
            }

            problems_solved = ac_counts.get("All", 0)
            total_submissions_all = total_counts.get("All", 0)

            acc_rate = (
                f"{(problems_solved / total_submissions_all * 100):.1f}%"
                if total_submissions_all > 0
                else None
            )

            normalized = {
                "platform_username": matched.get("username", username),
                "current_rating": None,
                "max_rating": None,
                "rating_title": None,
                "global_rank": profile.get("ranking"),
                "problems_solved": problems_solved,
                "problems_easy": ac_counts.get("Easy", 0),
                "problems_medium": ac_counts.get("Medium", 0),
                "problems_hard": ac_counts.get("Hard", 0),
                "total_submissions": total_submissions_all,
                "acceptance_rate": acc_rate,
                "avatar_url": profile.get("userAvatar"),
                "country": profile.get("countryName"),
                "profile_url": f"https://leetcode.com/{username}/",
                "is_verified": True,
                "source": "leetcode_graphql",
                "rating_history": [],
                "submissions": [],
            }

            # 1. Fetch contest rating + history (best-effort)
            contest_result = self._get_contest_info(username)
            if contest_result.success:
                normalized.update(contest_result.data)

            # 2. Fetch recent AC submissions + tags (capped to stay fast on Render)
            subs = self._get_recent_submissions_with_tags(
                username, limit=10, time_budget_seconds=8.0
            )
            normalized["submissions"] = subs

            logger.info(
                f"[LC] User info fetched: {username} solved={problems_solved}, "
                f"recent_subs={len(subs)}, contests={len(normalized['rating_history'])}"
            )
            return PlatformResult.ok(normalized)

        except (KeyError, TypeError) as e:
            logger.error(f"[LC] Parse error: {e}")
            return PlatformResult.fail(f"Failed to parse LeetCode response: {e}")

    def _get_contest_info(self, username: str) -> PlatformResult:
        result = self._graphql(LC_CONTEST_QUERY, variables={"username": username})
        if not result.success:
            return result

        try:
            data = result.data["_json"].get("data") or {}
            contest_data = data.get("userContestRanking") or {}
            raw_history = data.get("userContestRankingHistory") or []

            history = []
            prev_rating = None
            max_rating = None

            for item in raw_history:
                if not item.get("attended"):
                    continue
                rating = int(round(item.get("rating", 0)))
                if max_rating is None or rating > max_rating:
                    max_rating = rating
                change = (rating - prev_rating) if prev_rating is not None else None
                prev_rating = rating

                contest_meta = item.get("contest") or {}
                start_ts = contest_meta.get("startTime")
                recorded_at = (
                    datetime.fromtimestamp(start_ts, tz=timezone.utc)
                    if start_ts
                    else datetime.now(timezone.utc)
                )

                history.append({
                    "contest_name": contest_meta.get("title", "LeetCode Contest"),
                    "recorded_at": recorded_at,
                    "rating": rating,
                    "rating_change": change,
                    "rank": item.get("ranking"),
                })

            current_rating = (
                int(round(contest_data["rating"]))
                if contest_data.get("rating") is not None
                else None
            )
            if current_rating and (max_rating is None or current_rating > max_rating):
                max_rating = current_rating

            return PlatformResult.ok({
                "current_rating": current_rating,
                "max_rating": max_rating,
                "contests_participated": contest_data.get("attendedContestsCount", len(history)),
                "global_rank": contest_data.get("globalRanking"),
                "rating_history": history,
            })
        except Exception as e:
            logger.warning(f"[LC] Contest parse warning: {e}")
            return PlatformResult.fail("Could not fetch contest info")

    def _get_recent_submissions_with_tags(
        self,
        username: str,
        limit: int = 10,
        time_budget_seconds: float = 8.0,
    ) -> list[dict]:
        """Fetch recent accepted submissions and enrich each with difficulty + topic tags."""
        deadline = time.monotonic() + time_budget_seconds
        res = self._graphql(
            LC_RECENT_SUBMISSIONS_QUERY,
            variables={"username": username, "limit": limit},
        )
        if not res.success:
            return []

        raw_list = (
            (res.data["_json"].get("data") or {})
            .get("recentAcSubmissionList")
            or []
        )

        # Map LC difficulty string to CF-style numeric rating for recommender compatibility
        diff_rating_map = {"Easy": 1000, "Medium": 1500, "Hard": 2100}
        tag_cache: dict[str, dict] = {}
        submissions = []
        rate_limited = False

        for item in raw_list:
            slug = item.get("titleSlug")
            if not slug:
                continue

            if slug not in tag_cache:
                if not rate_limited and time.monotonic() < deadline:
                    q_res = self._graphql(
                        LC_QUESTION_DETAIL_QUERY,
                        variables={"titleSlug": slug},
                    )
                    if q_res.success:
                        q_data = (
                            (q_res.data["_json"].get("data") or {})
                            .get("question")
                            or {}
                        )
                        tag_cache[slug] = {
                            "frontend_id": q_data.get("questionFrontendId") or slug,
                            "difficulty": q_data.get("difficulty", "Medium"),
                            "tags": [
                                t["name"]
                                for t in (q_data.get("topicTags") or [])
                                if t.get("name")
                            ],
                        }
                    else:
                        if q_res.status_code in (403, 429):
                            rate_limited = True
                            logger.warning(
                                "[LC] Rate-limited while fetching question tags; "
                                "using fallback metadata for remaining submissions."
                            )
                        tag_cache[slug] = {
                            "frontend_id": slug,
                            "difficulty": "Medium",
                            "tags": [],
                        }
                else:
                    tag_cache[slug] = {
                        "frontend_id": slug,
                        "difficulty": "Medium",
                        "tags": [],
                    }

            meta = tag_cache[slug]
            ts = item.get("timestamp")
            submitted_at = (
                datetime.fromtimestamp(int(ts), tz=timezone.utc)
                if ts
                else datetime.now(timezone.utc)
            )

            submissions.append({
                "platform_submission_id": f"lc_{item.get('id')}",
                "problem_platform_id": f"lc_{meta['frontend_id']}",
                "problem_title": item.get("title", slug),
                "problem_url": f"https://leetcode.com/problems/{slug}/",
                "problem_difficulty": meta["difficulty"],
                "problem_difficulty_rating": diff_rating_map.get(meta["difficulty"], 1500),
                "problem_tags": meta["tags"],
                "verdict": "AC",
                "language": "LeetCode",
                "submitted_at": submitted_at,
            })

        return submissions

    def verify_user(self, username: str) -> PlatformResult:
        return self.get_user_info(username)

    @staticmethod
    def build_manual_profile(
        username: str,
        problems_solved: Optional[int] = None,
        current_rating: Optional[int] = None,
        contests_participated: Optional[int] = None,
        global_rank: Optional[int] = None,
    ) -> PlatformResult:
        normalized = {
            "platform_username": username,
            "current_rating": current_rating,
            "max_rating": current_rating,
            "rating_title": None,
            "problems_solved": problems_solved or 0,
            "total_submissions": None,
            "acceptance_rate": None,
            "contests_participated": contests_participated or 0,
            "global_rank": global_rank,
            "profile_url": f"https://leetcode.com/{username}/",
            "is_verified": False,
            "source": "manual",
            "rating_history": [],
            "submissions": [],
        }
        return PlatformResult.ok(normalized, source="manual")


lc_client = LeetCodeClient()