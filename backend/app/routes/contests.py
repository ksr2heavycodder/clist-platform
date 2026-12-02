"""
routes/contests.py – Contests API Endpoints
=============================================
Upcoming Codeforces contests fetch karta hai.

Yeh endpoint PUBLIC hai (no JWT required):
  - Upcoming contests publicly available information hai.
  - Login ke bina bhi koi dekh sakta hai.
  - API ke through Codeforces se real-time data aata hai.

Design: No auth dependency → anyone can call it.
Caching: 30-minute in-memory cache (contest_service.py mein hai).
"""

import logging
from fastapi import APIRouter

from app.schemas.analytics import ContestListResponse
from app.services.contest_service import get_upcoming_contests

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get(
    "/upcoming",
    response_model=ContestListResponse,
    summary="Upcoming Codeforces contests",
    description=(
        "Fetches upcoming Codeforces contests from the official Codeforces API. "
        "Results are cached for 30 minutes to avoid rate limiting. "
        "If the Codeforces API is unavailable, returns an empty list with an error message. "
        "This endpoint does NOT require authentication."
    ),
)
def upcoming_contests() -> ContestListResponse:
    """
    GET /api/contests/upcoming

    Kya return karta hai?
      - Upcoming Codeforces contests (phase == 'BEFORE')
      - Contest name, start time, duration, URL
      - Sorted by start time (earliest first)
      - Maximum 20 contests

    Cache behavior:
      - Pehli call → Codeforces API hit karo
      - Next 30 min → cached result return karo
      - 30 min baad → fresh fetch karo

    Error handling:
      - CF API down → source_error field mein message, empty contests list
      - Timeout → same behavior
    """
    logger.info("Upcoming contests requested (public endpoint)")
    return get_upcoming_contests()
