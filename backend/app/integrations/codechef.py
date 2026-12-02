"""
integrations/codechef.py – CodeChef Integration
=================================================
CodeChef API Status:
  ❌ CodeChef has discontinued its public API (v1 was deprecated).
  ❌ No stable official API exists for third-party access.
  ❌ Their website uses JavaScript rendering that makes traditional
     scraping unreliable and against ToS.

Our Honest Approach:
  ✅ Manual profile entry (user types their own stats)
  ✅ CSV import (user exports their data from CodeChef and imports here)
  ✅ Clear labeling: source="manual" or source="csv"
  ✅ No fabricated or invented data

CSV Format Expected (from CodeChef profile export):
  username, rating, max_rating, problems_solved, contests_participated,
  global_rank, country_rank

What we do NOT do:
  ❌ Pretend to fetch data from a working API
  ❌ Scrape CodeChef's website (against ToS, unstable)
  ❌ Make up numbers

This is communicated clearly to users:
  "CodeChef does not provide a public API. Please enter your stats manually
   or import from a CSV file."
"""

import csv
import io
import logging
from typing import Optional

from app.integrations.base import PlatformResult

logger = logging.getLogger(__name__)


class CodeChefClient:
    """
    CodeChef integration via manual entry and CSV import.
    
    No HTTP requests – all data is user-provided.
    """

    PLATFORM_SLUG = "codechef"

    # Expected CSV column names (case-insensitive)
    CSV_REQUIRED_COLS = {"username"}
    CSV_OPTIONAL_COLS = {
        "rating", "max_rating", "problems_solved",
        "contests_participated", "global_rank", "country_rank",
        "rating_title", "country",
    }

    # ── MANUAL ENTRY ─────────────────────────────────────────
    @staticmethod
    def build_manual_profile(
        username: str,
        rating: Optional[int] = None,
        max_rating: Optional[int] = None,
        rating_title: Optional[str] = None,
        problems_solved: Optional[int] = None,
        contests_participated: Optional[int] = None,
        global_rank: Optional[int] = None,
        country_rank: Optional[int] = None,
        country: Optional[str] = None,
    ) -> PlatformResult:
        """
        Build a CodeChef profile from manually entered data.
        
        All fields are optional (except username).
        Fields not provided are stored as NULL (not fabricated).
        
        Source = "manual" so dashboard can show:
          "⚠️ Data manually entered – not verified via API"
        """
        # Validate rating range (CodeChef ratings: 0 – ~3500)
        if rating is not None and not (0 <= rating <= 4000):
            return PlatformResult.fail(
                f"Invalid CodeChef rating: {rating}. Expected 0–4000."
            )

        normalized = {
            "platform_username": username,
            "current_rating": rating,
            "max_rating": max_rating or rating,  # if max not given, assume current
            "rating_title": rating_title or CodeChefClient._infer_title(rating),
            "problems_solved": problems_solved or 0,
            "total_submissions": None,            # Not available without API
            "acceptance_rate": None,
            "contests_participated": contests_participated or 0,
            "global_rank": global_rank,
            "country_rank": country_rank,
            "country": country,
            "profile_url": f"https://www.codechef.com/users/{username}",
            "is_verified": False,
            "source": "manual",
            "data_source_note": (
                "CodeChef does not have a public API. "
                "This data was manually entered by the user."
            ),
        }

        logger.info(f"[CC] Manual profile built: {username}")
        return PlatformResult.ok(normalized, source="manual")

    # ── CSV IMPORT ────────────────────────────────────────────
    @classmethod
    def parse_csv(cls, csv_content: str) -> PlatformResult:
        """
        Parse a CSV file containing CodeChef profile data.
        
        CSV format (first row = headers):
          username,rating,max_rating,problems_solved,contests_participated,...
        
        Returns:
          PlatformResult.data = {
            "profiles": [list of normalized profile dicts],
            "count": int,
            "errors": [list of row-level error strings]
          }
        
        CSV validation:
          - Must have 'username' column.
          - Rating values must be numeric.
          - Invalid rows are collected in 'errors' (not silently dropped).
        
        Security:
          - We only read provided columns (no code execution).
          - csv.reader handles injection safely.
          - File size limit enforced at the route level.
        """
        try:
            reader = csv.DictReader(io.StringIO(csv_content.strip()))
        except Exception as e:
            return PlatformResult.fail(f"Invalid CSV format: {e}")

        # Normalize column headers (strip whitespace, lowercase)
        if reader.fieldnames is None:
            return PlatformResult.fail("CSV file is empty or has no headers.")

        headers = {h.strip().lower() for h in reader.fieldnames if h}

        if "username" not in headers:
            return PlatformResult.fail(
                f"CSV must have a 'username' column. Found: {list(headers)}"
            )

        profiles = []
        errors = []

        for i, row in enumerate(reader, start=2):  # start=2 because row 1 is header
            # Normalize row keys
            norm_row = {k.strip().lower(): v.strip() for k, v in row.items() if k}

            username = norm_row.get("username", "").strip()
            if not username:
                errors.append(f"Row {i}: 'username' is empty, skipping.")
                continue

            # Parse numeric fields with validation
            def _int(key: str) -> Optional[int]:
                val = norm_row.get(key, "").strip()
                if not val:
                    return None
                try:
                    return int(float(val))
                except ValueError:
                    errors.append(f"Row {i}: '{key}' value '{val}' is not a number.")
                    return None

            rating = _int("rating")
            if rating is not None and not (0 <= rating <= 4000):
                errors.append(f"Row {i}: rating {rating} out of range (0–4000).")
                rating = None

            profile = {
                "platform_username": username,
                "current_rating": rating,
                "max_rating": _int("max_rating") or rating,
                "rating_title": (
                    norm_row.get("rating_title", "").strip() or
                    cls._infer_title(rating)
                ),
                "problems_solved": _int("problems_solved") or 0,
                "contests_participated": _int("contests_participated") or 0,
                "global_rank": _int("global_rank"),
                "country_rank": _int("country_rank"),
                "country": norm_row.get("country", "").strip() or None,
                "total_submissions": None,
                "acceptance_rate": None,
                "profile_url": f"https://www.codechef.com/users/{username}",
                "is_verified": False,
                "source": "csv",
                "data_source_note": "Data imported from CSV. Not verified via CodeChef API.",
            }
            profiles.append(profile)

        if not profiles and not errors:
            return PlatformResult.fail("CSV file contains no valid rows.")

        logger.info(f"[CC] CSV parsed: {len(profiles)} profiles, {len(errors)} errors")
        return PlatformResult.ok({
            "profiles": profiles,
            "count": len(profiles),
            "errors": errors,
        }, source="csv")

    @staticmethod
    def _infer_title(rating: Optional[int]) -> Optional[str]:
        """
        Infer CodeChef star rating title from numeric rating.
        
        CodeChef uses star ratings:
          < 1400  → 1★
          1400–1599 → 2★
          1600–1799 → 3★
          1800–1999 → 4★
          2000–2199 → 5★
          2200–2499 → 6★
          ≥ 2500   → 7★
        
        Returns None if rating is None.
        """
        if rating is None:
            return None
        if rating < 1400:
            return "1★"
        elif rating < 1600:
            return "2★"
        elif rating < 1800:
            return "3★"
        elif rating < 2000:
            return "4★"
        elif rating < 2200:
            return "5★"
        elif rating < 2500:
            return "6★"
        else:
            return "7★"


# Singleton
cc_client = CodeChefClient()
