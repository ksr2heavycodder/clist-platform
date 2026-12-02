"""
ml/skill_analyzer.py – Topic-wise Skill Analysis Engine
=========================================================
User ke submission history se topic-wise skill analyze karta hai.

Analysis approach:
  1. STATISTICAL (default, always available):
     - Topic-wise success rate calculate karo
     - Recent (30 days) vs overall compare karo → trend detect karo
     - Consistency score calculate karo (active days / total days ratio)

  2. ML CLUSTERING (only when sufficient data: 200+ submissions):
     - Pandas DataFrame banao with per-topic features
     - StandardScaler se normalize karo
     - KMeans clustering (k=3: strong/medium/weak clusters)
     - Cluster labels assign karo

Why two methods?
  Statistical is always reliable. ML adds value only with enough data.
  Hamesha clearly label karo which method was used.

Data leakage prevention:
  - Per-user filtering mandatory
  - No cross-user data aggregation

Limitations (always returned):
  - Analysis only covers topics where problems have tags (Codeforces)
  - LeetCode/CodeChef manual entries may not have tags
  - Trend requires at least 7 days of data for meaningful comparison
"""

import logging
import warnings
from datetime import datetime, timedelta, timezone
from collections import defaultdict

import numpy as np

from sqlalchemy.orm import Session

from app.models.user import User
from app.models.coding_profile import CodingProfile
from app.models.submission import Submission, VerdictType
from app.models.problem import Problem, Tag, ProblemTag

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────────────────────────
# CONSTANTS
# ─────────────────────────────────────────────────────────────────
MIN_SUBMISSIONS_STATISTICAL = 1     # At least 1 submission to show topic
MIN_SUBMISSIONS_PER_TOPIC = 3       # For topic to be included in analysis
ML_THRESHOLD = 200                  # Total submissions needed for ML clustering
TREND_LOOKBACK_DAYS = 30            # "Recent" = last 30 days

STRONG_THRESHOLD = 70.0
NEEDS_THRESHOLD = 40.0
TREND_DELTA = 10.0                  # ±10% change → trend detected

# Standard limitations to always communicate
STANDARD_LIMITATIONS = [
    "Analysis covers only problems with topic tags (primarily Codeforces data).",
    "LeetCode and CodeChef manual entries may not have topic tags.",
    "Trend detection requires at least 7 days of recent activity.",
    "Confidence improves with more submission history.",
    "This analysis is based on past performance and does not guarantee future results.",
]


def analyze_skills(db: Session, user: User) -> dict:
    """
    User ke skills analyze karo.

    Returns dict with:
      - data_sufficient: bool
      - insufficient_reason: str
      - method_used: "statistical" | "ml_clustering"
      - confidence: float 0.0-1.0
      - topics: list of topic trend dicts
      - overall stats
      - suggestions: list of actionable tips
      - limitations: list of disclaimers
    """
    now = datetime.now(timezone.utc)
    recent_cutoff = now - timedelta(days=TREND_LOOKBACK_DAYS)

    # Step 1: User ke profile IDs
    profile_ids = [
        pid for (pid,) in
        db.query(CodingProfile.id).filter(CodingProfile.user_id == user.id).all()
    ]

    if not profile_ids:
        return _insufficient_response(
            "No coding platforms connected. Connect and sync a platform to enable skill analysis."
        )

    # Step 2: ALL submissions with tags (for overall analysis)
    all_rows = _fetch_tagged_submissions(db, profile_ids, cutoff=None)
    # Step 3: RECENT submissions (for trend comparison)
    recent_rows = _fetch_tagged_submissions(db, profile_ids, cutoff=recent_cutoff)

    if not all_rows:
        return _insufficient_response(
            "No submission data with topic tags found. "
            "Sync your Codeforces profile – it provides tagged submission data automatically."
        )

    # Step 4: Aggregate by topic (overall + recent)
    overall_stats = _aggregate_by_topic(all_rows)
    recent_stats = _aggregate_by_topic(recent_rows)

    # Step 5: Total submission count (for confidence + method selection)
    total_subs = sum(s["total"] for s in overall_stats.values())

    # Step 6: Choose method
    if total_subs >= ML_THRESHOLD:
        method = "ml_clustering"
        topics = _ml_analyze(overall_stats, recent_stats)
    else:
        method = "statistical"
        topics = _statistical_analyze(overall_stats, recent_stats)

    if not topics:
        return _insufficient_response(
            f"Found {total_subs} submissions but none meet the minimum threshold "
            f"of {MIN_SUBMISSIONS_PER_TOPIC} per topic. Keep practicing!"
        )

    # Step 7: Confidence score based on data volume
    confidence = _compute_confidence(total_subs)

    # Step 8: Categorize topics
    strong = [t for t in topics if t["strength_level"] == "strong"]
    weak = [t for t in topics if t["strength_level"] == "weak"]
    improving = [t for t in topics if t["trend"] == "improving"]
    declining = [t for t in topics if t["trend"] == "declining"]

    # Step 9: Overall acceptance rate
    total_accepted = sum(s["accepted"] for s in overall_stats.values())
    overall_rate = (total_accepted / total_subs * 100) if total_subs > 0 else 0.0

    # Step 10: Consistency score (days with submissions / total active days)
    consistency = _compute_consistency(db, profile_ids)

    # Step 11: Actionable suggestions
    suggestions = _generate_suggestions(weak, strong, improving, consistency)

    return {
        "data_sufficient": True,
        "insufficient_reason": None,
        "method_used": method,
        "confidence": round(confidence, 2),
        "total_submissions_analyzed": total_subs,
        "total_topics_analyzed": len(topics),
        "strong_topics": strong,
        "weak_topics": weak,
        "improving_topics": improving,
        "declining_topics": declining,
        "all_topics": sorted(topics, key=lambda t: t["overall_success_rate"]),
        "overall_acceptance_rate": round(overall_rate, 2),
        "consistency_score": round(consistency, 2),
        "suggestions": suggestions,
        "limitations": STANDARD_LIMITATIONS,
    }


def _fetch_tagged_submissions(
    db: Session,
    profile_ids: list[int],
    cutoff: datetime = None,
) -> list[tuple]:
    """
    Tagged submissions fetch karo.
    cutoff=None → all time; cutoff=datetime → only after that date.
    """
    query = (
        db.query(Tag.slug, Tag.name, Submission.verdict, Submission.submitted_at)
        .join(Submission.problem)
        .join(ProblemTag, ProblemTag.problem_id == Problem.id)
        .join(Tag, Tag.id == ProblemTag.tag_id)
        .filter(
            Submission.coding_profile_id.in_(profile_ids),
            Submission.problem_id.isnot(None),
        )
    )
    if cutoff:
        query = query.filter(Submission.submitted_at >= cutoff)
    return query.all()


def _aggregate_by_topic(rows: list[tuple]) -> dict:
    """
    Rows → { tag_slug: { total, accepted, name } }
    """
    stats = defaultdict(lambda: {"total": 0, "accepted": 0, "name": ""})
    for slug, name, verdict, _ in rows:
        stats[slug]["name"] = name
        stats[slug]["total"] += 1
        if verdict == VerdictType.ACCEPTED:
            stats[slug]["accepted"] += 1
    return dict(stats)


def _statistical_analyze(
    overall: dict,
    recent: dict,
) -> list[dict]:
    """
    Pure statistical analysis.
    For each topic: success_rate, trend, strength_level.
    """
    topics = []
    for slug, stats in overall.items():
        if stats["total"] < MIN_SUBMISSIONS_PER_TOPIC:
            continue

        overall_rate = (stats["accepted"] / stats["total"]) * 100

        # Recent trend
        recent_rate = None
        trend = "insufficient_data"
        if slug in recent and recent[slug]["total"] >= 2:
            recent_rate = (recent[slug]["accepted"] / recent[slug]["total"]) * 100
            if recent_rate >= overall_rate + TREND_DELTA:
                trend = "improving"
            elif recent_rate <= overall_rate - TREND_DELTA:
                trend = "declining"
            else:
                trend = "stable"

        strength = _strength_label(overall_rate)

        topics.append({
            "tag_name": stats["name"],
            "tag_slug": slug,
            "overall_success_rate": round(overall_rate, 2),
            "recent_success_rate": round(recent_rate, 2) if recent_rate is not None else None,
            "total_submissions": stats["total"],
            "trend": trend,
            "strength_level": strength,
        })

    return topics


def _ml_analyze(overall: dict, recent: dict) -> list[dict]:
    """
    ML clustering when enough data (200+ submissions).
    Uses KMeans to cluster topics into 3 groups.
    Falls back to statistical if sklearn fails.
    """
    try:
        import pandas as pd
        from sklearn.preprocessing import StandardScaler
        from sklearn.cluster import KMeans

        # Build feature DataFrame
        records = []
        for slug, stats in overall.items():
            if stats["total"] < MIN_SUBMISSIONS_PER_TOPIC:
                continue
            rate = (stats["accepted"] / stats["total"]) * 100
            records.append({
                "slug": slug,
                "name": stats["name"],
                "total": stats["total"],
                "rate": rate,
                "log_total": np.log1p(stats["total"]),  # log scale for volume
            })

        if len(records) < 3:
            # Not enough topics for clustering → fall back to statistical
            logger.info("Insufficient topics for clustering, using statistical analysis")
            return _statistical_analyze(overall, recent)

        df = pd.DataFrame(records)
        features = df[["rate", "log_total"]].values

        # Normalize features
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            scaler = StandardScaler()
            features_scaled = scaler.fit_transform(features)

            # KMeans with k=3 (strong / medium / weak clusters)
            # random_state=42 for reproducibility
            km = KMeans(n_clusters=3, random_state=42, n_init=10)
            df["cluster"] = km.fit_predict(features_scaled)

        # Identify which cluster = strong (highest mean rate)
        cluster_means = df.groupby("cluster")["rate"].mean()
        sorted_clusters = cluster_means.sort_values(ascending=False).index.tolist()
        # sorted_clusters[0] = highest rate = strong
        # sorted_clusters[1] = medium
        # sorted_clusters[2] = lowest = weak

        cluster_map = {
            sorted_clusters[0]: "strong",
            sorted_clusters[1]: "needs_improvement",
            sorted_clusters[2]: "weak",
        }

        topics = []
        for _, row in df.iterrows():
            slug = row["slug"]
            overall_rate = row["rate"]
            ml_strength = cluster_map.get(row["cluster"], "needs_improvement")

            # Recent trend (still statistical)
            recent_rate = None
            trend = "insufficient_data"
            if slug in recent and recent[slug]["total"] >= 2:
                recent_rate = (recent[slug]["accepted"] / recent[slug]["total"]) * 100
                if recent_rate >= overall_rate + TREND_DELTA:
                    trend = "improving"
                elif recent_rate <= overall_rate - TREND_DELTA:
                    trend = "declining"
                else:
                    trend = "stable"

            topics.append({
                "tag_name": row["name"],
                "tag_slug": slug,
                "overall_success_rate": round(overall_rate, 2),
                "recent_success_rate": round(recent_rate, 2) if recent_rate is not None else None,
                "total_submissions": int(row["total"]),
                "trend": trend,
                "strength_level": ml_strength,
            })

        logger.info(f"ML clustering completed: {len(topics)} topics analyzed")
        return topics

    except Exception as e:
        logger.warning(f"ML clustering failed ({e}), falling back to statistical analysis")
        return _statistical_analyze(overall, recent)


def _compute_confidence(total_subs: int) -> float:
    """
    Confidence score based on total submissions analyzed.
    
    < 50   → low  (0.0–0.3)
    50–200 → medium (0.3–0.7)
    200+   → high (0.7–1.0)
    """
    if total_subs < 50:
        return min(0.3, total_subs / 50 * 0.3)
    elif total_subs < 200:
        return 0.3 + ((total_subs - 50) / 150) * 0.4
    else:
        return min(1.0, 0.7 + (total_subs - 200) / 1000 * 0.3)


def _compute_consistency(db: Session, profile_ids: list[int]) -> float:
    """
    Consistency score: Last 90 days mein kitne unique active days hain?
    Score = (active_days / 90) * 100 → 0 to 100
    """
    cutoff = datetime.now(timezone.utc) - timedelta(days=90)
    rows = (
        db.query(Submission.submitted_at)
        .filter(
            Submission.coding_profile_id.in_(profile_ids),
            Submission.submitted_at >= cutoff,
        )
        .all()
    )

    unique_dates = set()
    for (sub_time,) in rows:
        if sub_time:
            unique_dates.add(sub_time.date() if hasattr(sub_time, 'date') else sub_time)

    return min(100.0, (len(unique_dates) / 90) * 100)


def _strength_label(rate: float) -> str:
    if rate >= STRONG_THRESHOLD:
        return "strong"
    elif rate >= NEEDS_THRESHOLD:
        return "needs_improvement"
    return "weak"


def _generate_suggestions(
    weak: list[dict],
    strong: list[dict],
    improving: list[dict],
    consistency: float,
) -> list[str]:
    """Actionable, data-driven suggestions generate karo."""
    suggestions = []

    if weak:
        names = [t["tag_name"] for t in weak[:3]]
        suggestions.append(
            f"Focus on your weak areas: {', '.join(names)}. "
            "Solve 2–3 easy problems per topic to build a foundation."
        )

    if improving:
        names = [t["tag_name"] for t in improving[:2]]
        suggestions.append(
            f"Great progress on {', '.join(names)}! "
            "Keep the momentum by attempting medium-difficulty problems."
        )

    if not improving and weak:
        suggestions.append(
            "Try to solve at least one problem per weak topic daily to see improvement trends."
        )

    if consistency < 30:
        suggestions.append(
            f"Your consistency score is {consistency:.0f}/100. "
            "Try to solve at least one problem every day for better retention."
        )
    elif consistency >= 70:
        suggestions.append(
            f"Excellent consistency ({consistency:.0f}/100)! "
            "Regular practice is a great habit – keep it up."
        )

    if strong:
        suggestions.append(
            f"You're strong in {', '.join([t['tag_name'] for t in strong[:2]])}. "
            "Consider attempting harder variants to push your ceiling."
        )

    if not suggestions:
        suggestions.append(
            "Start by syncing a Codeforces profile and solving tagged problems "
            "to unlock personalized suggestions."
        )

    return suggestions


def _insufficient_response(reason: str) -> dict:
    return {
        "data_sufficient": False,
        "insufficient_reason": reason,
        "method_used": "none",
        "confidence": 0.0,
        "total_submissions_analyzed": 0,
        "total_topics_analyzed": 0,
        "strong_topics": [],
        "weak_topics": [],
        "improving_topics": [],
        "declining_topics": [],
        "all_topics": [],
        "overall_acceptance_rate": 0.0,
        "consistency_score": 0.0,
        "suggestions": [reason],
        "limitations": STANDARD_LIMITATIONS,
    }
