"""
schemas/ai.py – Pydantic Response Schemas for AI/ML Endpoints
==============================================================
Yahan Phase 6 ke teeno AI endpoints ke liye response schemas hain:

  1. RecommendationResponse  → POST /api/ai/recommendations
  2. SkillAnalysisResponse   → GET  /api/ai/skill-analysis
  3. PerformanceResponse     → GET  /api/ai/performance

Important design choices:
  - data_sufficient flag: agar kafi data nahi hai toh user ko clearly batao.
  - confidence: model kitna confident hai? 0.0 (low) → 1.0 (high)
  - method_used: "statistical" vs "ml_model" → transparency ke liye
  - limitations: model ki limitations user ko batao (never oversell AI)
  - No fabricated data: agar data nahi → empty + explanation
"""

from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field


# ═════════════════════════════════════════════════════════════════
# 1. RECOMMENDATIONS SCHEMAS
# POST /api/ai/recommendations
# ═════════════════════════════════════════════════════════════════

class RecommendationRequest(BaseModel):
    """
    Request body for POST /api/ai/recommendations.
    
    max_recommendations: Kitni problems recommend karein? (default 10)
    focus_weak_topics: True → weak topics pe zyada focus karo
    platform_filter: Sirf ek platform ke problems chahiye? (optional)
    """
    max_recommendations: int = Field(
        default=10,
        ge=1,
        le=50,
        description="Number of problems to recommend (1–50)",
    )
    focus_weak_topics: bool = Field(
        default=True,
        description="Prioritize problems in user's weak topic areas",
    )
    platform_filter: Optional[str] = Field(
        default=None,
        description="Filter by platform slug: 'codeforces', 'leetcode', 'codechef'",
    )


class RecommendedProblem(BaseModel):
    """
    Ek recommended problem.
    
    Why recommended? → reason field mein clearly explain karo.
    priority_score: 0.0 (low) → 1.0 (high) – recommendation strength.
    
    NOTE: problem_id/url sirf tab include hoga jab actual DB record ho.
    Fabricated/invented URLs kabhi return nahi karte.
    """
    problem_id: int                           # DB primary key
    title: str
    platform_name: str
    platform_slug: str
    difficulty: str                           # "easy" / "medium" / "hard" / "unknown"
    difficulty_rating: Optional[int] = None   # Codeforces-style numeric rating
    tags: list[str]                           # Topic tags
    url: Optional[str] = None                 # Problem URL (if available)
    reason: str                              # "Yeh problem isliye recommend hai kyunki..."
    priority_score: float                    # 0.0 → 1.0

    model_config = {"from_attributes": True}


class RecommendationResponse(BaseModel):
    """GET /api/ai/recommendations ka response."""
    generated_at: datetime
    data_sufficient: bool
    insufficient_reason: Optional[str] = None
    # Recommendation strategy used
    strategy: str                            # "weakness_based" / "difficulty_progression" / "topic_coverage"
    total_recommended: int
    recommendations: list[RecommendedProblem]
    # Context used for recommendations
    weak_topics_identified: list[str]        # Which topics triggered recommendations
    total_problems_in_db: int                # How many problems are available

    model_config = {"from_attributes": True}


# ═════════════════════════════════════════════════════════════════
# 2. SKILL ANALYSIS SCHEMAS
# GET /api/ai/skill-analysis
# ═════════════════════════════════════════════════════════════════

class TopicTrend(BaseModel):
    """
    Ek topic pe improving/declining trend.
    
    trend: "improving" | "declining" | "stable" | "insufficient_data"
    recent_success_rate: Last 30 days success rate
    overall_success_rate: All-time success rate
    
    How trend is determined?
      recent > overall + 10% → "improving"
      recent < overall - 10% → "declining"
      else → "stable"
    """
    tag_name: str
    tag_slug: str
    overall_success_rate: float
    recent_success_rate: Optional[float] = None   # Last 30 days
    total_submissions: int
    trend: str                                    # "improving" | "declining" | "stable" | "insufficient_data"
    strength_level: str                           # "strong" | "needs_improvement" | "weak"

    model_config = {"from_attributes": True}


class SkillAnalysisResponse(BaseModel):
    """
    GET /api/ai/skill-analysis ka response.
    
    method_used: Kaunsa analysis method use kiya?
      "statistical"   → Simple aggregation (kafi data nahi tha ML ke liye)
      "ml_clustering" → K-means/DBSCAN topic clustering (kafi data tha)
    
    confidence: Analysis pe kitna confidence hai?
      0.0–0.3 → Low (< 50 submissions total)
      0.3–0.7 → Medium (50–200 submissions)
      0.7–1.0 → High (200+ submissions)
    """
    analyzed_at: datetime
    data_sufficient: bool
    insufficient_reason: Optional[str] = None
    method_used: str                             # "statistical" | "ml_clustering"
    confidence: float                            # 0.0 to 1.0
    total_submissions_analyzed: int
    total_topics_analyzed: int

    # Topic categorization
    strong_topics: list[TopicTrend]
    weak_topics: list[TopicTrend]
    improving_topics: list[TopicTrend]
    declining_topics: list[TopicTrend]
    all_topics: list[TopicTrend]

    # Overall stats
    overall_acceptance_rate: float               # Across all submissions
    consistency_score: float                     # How consistent is daily practice? 0–100
    # AI-generated improvement suggestions
    suggestions: list[str]
    limitations: list[str]                      # Model limitations user ko batao

    model_config = {"from_attributes": True}


# ═════════════════════════════════════════════════════════════════
# 3. PERFORMANCE PREDICTION SCHEMAS
# GET /api/ai/performance
# ═════════════════════════════════════════════════════════════════

class RatingDataPoint(BaseModel):
    """Historical rating data point (for context)."""
    date: datetime
    rating: int
    contest_name: Optional[str] = None

    model_config = {"from_attributes": True}


class PlatformPrediction(BaseModel):
    """
    Ek platform ke liye rating prediction.
    
    model_name: Kaunsa ML model use kiya?
      "LinearRegression"     → Simple linear trend
      "Ridge"                → Regularized linear (overfitting prevent)
      "MovingAverage"        → Statistical moving average
      "insufficient_data"    → Data nahi tha → no prediction
    
    mae: Mean Absolute Error on test set (lower is better)
      e.g., mae=50 means predictions are off by ~50 rating points on average.
    
    forecast: List of predicted rating points (future dates)
    forecast_horizon_days: Kitne din aage predict kar rahe hain?
    
    DISCLAIMER: Yeh sirf ek statistical estimate hai.
    Future ratings actual performance aur contest difficulty pe depend karte hain.
    """
    platform_name: str
    platform_slug: str
    platform_username: str
    current_rating: Optional[int] = None

    # Data quality
    data_sufficient: bool
    insufficient_reason: Optional[str] = None
    training_points: int                         # How many rating history points used
    test_points: int                             # How many points used for evaluation

    # Model info
    model_name: str                              # e.g., "Ridge"
    mae: Optional[float] = None                 # Mean Absolute Error on test set
    r2_score: Optional[float] = None            # R² score (1.0 = perfect, 0 = baseline)

    # Forecast
    forecast_horizon_days: int
    predicted_next_rating: Optional[int] = None   # Single next-contest prediction
    predicted_30_day: Optional[int] = None         # 30-day forecast
    predicted_90_day: Optional[int] = None         # 90-day forecast
    trend: str                                     # "upward" | "downward" | "stable" | "unknown"

    # Historical data (for chart)
    history: list[RatingDataPoint]

    limitations: list[str]

    model_config = {"from_attributes": True}


class PerformanceResponse(BaseModel):
    """
    GET /api/ai/performance ka response.
    
    Ratings are NEVER combined across platforms.
    Each platform gets its own independent prediction model.
    """
    generated_at: datetime
    overall_data_sufficient: bool
    platforms: list[PlatformPrediction]
    # Global disclaimer – always present
    disclaimer: str

    model_config = {"from_attributes": True}
