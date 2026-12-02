"""
routes/ai.py – AI/ML API Endpoints
=====================================
Phase 6 ke AI endpoints.

All endpoints require JWT authentication:
  POST /api/ai/recommendations  → Personalized problem recommendations
  GET  /api/ai/skill-analysis   → Topic-wise skill analysis  
  GET  /api/ai/performance      → Rating prediction per platform

Pattern: Thin routes → fat services → ML modules.
Route handlers: auth check + call service + return response.
No ML logic here.

Error handling:
  Services handle ML failures internally.
  Routes never return 500 from ML errors – always a graceful response.
"""

import logging
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.utils.dependencies import CurrentUser
from app.schemas.ai import (
    RecommendationRequest,
    RecommendationResponse,
    SkillAnalysisResponse,
    PerformanceResponse,
)
from app.services.ai_service import (
    get_recommendations,
    get_skill_analysis,
    get_performance_prediction,
)

logger = logging.getLogger(__name__)

router = APIRouter()


# ─────────────────────────────────────────────────────────────────
# ENDPOINT 1: Problem Recommendations
# ─────────────────────────────────────────────────────────────────
@router.post(
    "/recommendations",
    response_model=RecommendationResponse,
    summary="Personalized problem recommendations",
    description=(
        "Recommends unsolved problems based on your weak topics, "
        "submission history, and difficulty level. "
        "Uses content-based filtering (your data only – privacy safe). "
        "Returns data_sufficient=False if not enough data exists. "
        "Requires JWT authentication."
    ),
)
def recommendations(
    request: RecommendationRequest,
    current_user: CurrentUser,
    db: Session = Depends(get_db),
) -> RecommendationResponse:
    """
    POST /api/ai/recommendations

    Request body:
      {
        "max_recommendations": 10,
        "focus_weak_topics": true,
        "platform_filter": "codeforces"   // optional
      }

    Kya return karta hai?
      - Prioritized list of recommended problems
      - Reason for each recommendation
      - priority_score: 0.0 (low) → 1.0 (high)
      - weak_topics_identified: Topics triggering recommendations

    Data requirements:
      - At least 1 connected platform
      - Problems in DB (sync Codeforces for best results)
    """
    logger.info(
        f"Recommendations requested: user_id={current_user.id}, "
        f"max={request.max_recommendations}, focus_weak={request.focus_weak_topics}"
    )
    return get_recommendations(db=db, user=current_user, request=request)


# ─────────────────────────────────────────────────────────────────
# ENDPOINT 2: Skill Analysis
# ─────────────────────────────────────────────────────────────────
@router.get(
    "/skill-analysis",
    response_model=SkillAnalysisResponse,
    summary="Topic-wise skill analysis",
    description=(
        "Analyzes your submission history to identify strong, weak, improving, "
        "and declining topics. "
        "Uses statistical analysis (always) or ML clustering (200+ submissions). "
        "Includes confidence score and actionable suggestions. "
        "Requires JWT authentication."
    ),
)
def skill_analysis(
    current_user: CurrentUser,
    db: Session = Depends(get_db),
) -> SkillAnalysisResponse:
    """
    GET /api/ai/skill-analysis

    Kya return karta hai?
      - method_used: "statistical" or "ml_clustering"
      - confidence: 0.0–1.0 (how reliable is this analysis?)
      - strong_topics / weak_topics / improving_topics / declining_topics
      - consistency_score: 0–100 (how regularly do you practice?)
      - suggestions: Actionable tips based on your data
      - limitations: What this analysis cannot do

    Best results: Sync Codeforces → tagged problems → topic analysis
    """
    logger.info(f"Skill analysis requested: user_id={current_user.id}")
    return get_skill_analysis(db=db, user=current_user)


# ─────────────────────────────────────────────────────────────────
# ENDPOINT 3: Performance Prediction
# ─────────────────────────────────────────────────────────────────
@router.get(
    "/performance",
    response_model=PerformanceResponse,
    summary="Rating prediction per platform",
    description=(
        "Forecasts future rating trends for each connected platform. "
        "Uses Ridge Regression (8+ data points) or Moving Average (3–7 points). "
        "Platforms are ALWAYS predicted independently – ratings are never combined. "
        "Includes MAE evaluation metric and model limitations. "
        "Requires JWT authentication."
    ),
)
def performance_prediction(
    current_user: CurrentUser,
    db: Session = Depends(get_db),
) -> PerformanceResponse:
    """
    GET /api/ai/performance

    Kya return karta hai?
      - Per-platform prediction (Codeforces, LeetCode, CodeChef separately)
      - model_name: Ridge / MovingAverage / insufficient_data
      - mae: Mean Absolute Error on test set (lower = more accurate)
      - predicted_next_rating / predicted_30_day / predicted_90_day
      - trend: "upward" / "downward" / "stable" / "unknown"
      - disclaimer: Always present (predictions are estimates, not guarantees)

    ⚠️ IMPORTANT: Ratings from different platforms are NEVER combined.
    Codeforces rating 1800 ≠ LeetCode rating 1800 (different scales).
    """
    logger.info(f"Performance prediction requested: user_id={current_user.id}")
    return get_performance_prediction(db=db, user=current_user)
