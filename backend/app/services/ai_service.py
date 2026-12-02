"""
services/ai_service.py – AI/ML Service Layer
=============================================
Yeh service layer ML engine modules aur FastAPI routes ke beech ka bridge hai.

Responsibilities:
  1. ML modules se raw dicts lena
  2. Pydantic schemas mein convert karna
  3. Error handling (agar ML module fail ho)
  4. Logging

ML modules directly route mein call mat karo.
Thin routes → fat services → ML modules.

Error handling philosophy:
  ML code complex hota hai aur unexpected exceptions aa sakte hain.
  Har ML call try/except mein wrap karo.
  Agar ML fail ho → "data_sufficient=False" with explanation return karo.
  KABHI 500 Internal Server Error nahi aana chahiye sirf ML failure se.
"""

import logging
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.models.user import User
from app.ml import recommender, skill_analyzer, performance
from app.schemas.ai import (
    RecommendationRequest,
    RecommendationResponse,
    RecommendedProblem,
    SkillAnalysisResponse,
    TopicTrend,
    PerformanceResponse,
    PlatformPrediction,
    RatingDataPoint,
)

logger = logging.getLogger(__name__)


# ═════════════════════════════════════════════════════════════════
# 1. RECOMMENDATIONS
# ═════════════════════════════════════════════════════════════════

def get_recommendations(
    db: Session,
    user: User,
    request: RecommendationRequest,
) -> RecommendationResponse:
    """
    Problem recommendations generate karo.
    
    ML module se raw dict lo → Pydantic schema mein convert karo.
    Errors → data_sufficient=False response return karo.
    """
    now = datetime.now(timezone.utc)

    try:
        result = recommender.get_recommendations(
            db=db,
            user=user,
            max_count=request.max_recommendations,
            focus_weak=request.focus_weak_topics,
            platform_filter=request.platform_filter,
        )
    except Exception as e:
        logger.error(f"Recommendation engine failed for user_id={user.id}: {e}")
        return RecommendationResponse(
            generated_at=now,
            data_sufficient=False,
            insufficient_reason=f"Recommendation engine encountered an error. Please try again.",
            strategy="none",
            total_recommended=0,
            recommendations=[],
            weak_topics_identified=[],
            total_problems_in_db=0,
        )

    # Convert raw dicts to Pydantic models
    recommendations = [
        RecommendedProblem(
            problem_id=p["problem_id"],
            title=p["title"],
            platform_name=p["platform_name"],
            platform_slug=p["platform_slug"],
            difficulty=p["difficulty"],
            difficulty_rating=p.get("difficulty_rating"),
            tags=p.get("tags", []),
            url=p.get("url"),
            reason=p["reason"],
            priority_score=p["priority_score"],
        )
        for p in result.get("recommendations", [])
    ]

    return RecommendationResponse(
        generated_at=now,
        data_sufficient=result["data_sufficient"],
        insufficient_reason=result.get("insufficient_reason"),
        strategy=result["strategy"],
        total_recommended=len(recommendations),
        recommendations=recommendations,
        weak_topics_identified=result.get("weak_topics_identified", []),
        total_problems_in_db=result.get("total_problems_in_db", 0),
    )


# ═════════════════════════════════════════════════════════════════
# 2. SKILL ANALYSIS
# ═════════════════════════════════════════════════════════════════

def get_skill_analysis(db: Session, user: User) -> SkillAnalysisResponse:
    """
    Topic-wise skill analysis return karo.
    
    Statistical analysis (always available) ya ML clustering (high data).
    """
    now = datetime.now(timezone.utc)

    try:
        result = skill_analyzer.analyze_skills(db=db, user=user)
    except Exception as e:
        logger.error(f"Skill analyzer failed for user_id={user.id}: {e}")
        return SkillAnalysisResponse(
            analyzed_at=now,
            data_sufficient=False,
            insufficient_reason="Skill analysis encountered an error. Please try again.",
            method_used="none",
            confidence=0.0,
            total_submissions_analyzed=0,
            total_topics_analyzed=0,
            strong_topics=[],
            weak_topics=[],
            improving_topics=[],
            declining_topics=[],
            all_topics=[],
            overall_acceptance_rate=0.0,
            consistency_score=0.0,
            suggestions=[],
            limitations=[],
        )

    def to_topic_trend(t: dict) -> TopicTrend:
        return TopicTrend(
            tag_name=t["tag_name"],
            tag_slug=t["tag_slug"],
            overall_success_rate=t["overall_success_rate"],
            recent_success_rate=t.get("recent_success_rate"),
            total_submissions=t["total_submissions"],
            trend=t["trend"],
            strength_level=t["strength_level"],
        )

    return SkillAnalysisResponse(
        analyzed_at=now,
        data_sufficient=result["data_sufficient"],
        insufficient_reason=result.get("insufficient_reason"),
        method_used=result["method_used"],
        confidence=result["confidence"],
        total_submissions_analyzed=result["total_submissions_analyzed"],
        total_topics_analyzed=result["total_topics_analyzed"],
        strong_topics=[to_topic_trend(t) for t in result["strong_topics"]],
        weak_topics=[to_topic_trend(t) for t in result["weak_topics"]],
        improving_topics=[to_topic_trend(t) for t in result["improving_topics"]],
        declining_topics=[to_topic_trend(t) for t in result["declining_topics"]],
        all_topics=[to_topic_trend(t) for t in result["all_topics"]],
        overall_acceptance_rate=result["overall_acceptance_rate"],
        consistency_score=result["consistency_score"],
        suggestions=result["suggestions"],
        limitations=result["limitations"],
    )


# ═════════════════════════════════════════════════════════════════
# 3. PERFORMANCE PREDICTION
# ═════════════════════════════════════════════════════════════════

def get_performance_prediction(db: Session, user: User) -> PerformanceResponse:
    """
    Per-platform rating prediction generate karo.
    
    Each platform has its own independent model.
    Ratings kabhi combine nahi hote.
    """
    now = datetime.now(timezone.utc)

    try:
        result = performance.predict_performance(db=db, user=user)
    except Exception as e:
        logger.error(f"Performance predictor failed for user_id={user.id}: {e}")
        return PerformanceResponse(
            generated_at=now,
            overall_data_sufficient=False,
            platforms=[],
            disclaimer=performance.DISCLAIMER,
        )

    platform_preds = []
    for p in result.get("platforms", []):
        history = [
            RatingDataPoint(
                date=h["date"],
                rating=h["rating"],
                contest_name=h.get("contest_name"),
            )
            for h in p.get("history", [])
        ]
        platform_preds.append(PlatformPrediction(
            platform_name=p["platform_name"],
            platform_slug=p["platform_slug"],
            platform_username=p["platform_username"],
            current_rating=p.get("current_rating"),
            data_sufficient=p["data_sufficient"],
            insufficient_reason=p.get("insufficient_reason"),
            training_points=p.get("training_points", 0),
            test_points=p.get("test_points", 0),
            model_name=p.get("model_name", "none"),
            mae=p.get("mae"),
            r2_score=p.get("r2_score"),
            forecast_horizon_days=p.get("forecast_horizon_days", 90),
            predicted_next_rating=p.get("predicted_next_rating"),
            predicted_30_day=p.get("predicted_30_day"),
            predicted_90_day=p.get("predicted_90_day"),
            trend=p.get("trend", "unknown"),
            history=history,
            limitations=p.get("limitations", []),
        ))

    return PerformanceResponse(
        generated_at=now,
        overall_data_sufficient=result["overall_data_sufficient"],
        platforms=platform_preds,
        disclaimer=result["disclaimer"],
    )
