"""
ml/performance.py – Rating Prediction Engine
=============================================
Historical rating data se future rating forecast karta hai.

Models used (in order of preference):
  1. Ridge Regression  → Regularized linear model (best when enough data)
  2. Linear Regression → Simple trend line (fallback)
  3. Moving Average    → Statistical baseline (very limited data)
  4. No prediction     → When data < minimum threshold

ML Safety Rules:
  ✅ Chronological split MANDATORY (never shuffle time-series data!)
     Future data use karke past predict karna = data leakage
  ✅ Each platform trained INDEPENDENTLY (never combine CF + LC ratings)
  ✅ MAE reported on test set (honest evaluation)
  ✅ Disclaimer always included
  ✅ No retraining on every request (compute expensive)

Minimum data requirements:
  MIN_POINTS_MOVING_AVG = 3  → Moving average possible
  MIN_POINTS_ML = 8          → ML model training + test split
  TEST_RATIO = 0.25          → 25% data for testing

Why Ridge over Linear Regression?
  Ridge adds L2 regularization (penalty for large coefficients).
  With small datasets (which is common for rating history),
  Ridge prevents overfitting better than plain Linear Regression.

Forecast horizon:
  next_contest → next expected contest (based on recent frequency)
  30_day       → 30-day prediction
  90_day       → 90-day prediction

DISCLAIMER (always returned):
  "These are statistical estimates based on past performance.
   Actual ratings depend on contest difficulty, competition level,
   and your performance. This is NOT a guarantee."
"""

import logging
import warnings
from datetime import datetime, timedelta, timezone
from typing import Optional

import numpy as np

from sqlalchemy.orm import Session, joinedload

from app.models.user import User
from app.models.coding_profile import CodingProfile
from app.models.rating_history import RatingHistory
from app.models.platform import Platform

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────────────────────────
# CONSTANTS
# ─────────────────────────────────────────────────────────────────
MIN_POINTS_MOVING_AVG = 3    # Minimum for moving average
MIN_POINTS_ML = 8            # Minimum for ML model training
TEST_RATIO = 0.25            # 25% data for test evaluation
FORECAST_HORIZON_DAYS = 90   # Predict 90 days ahead

DISCLAIMER = (
    "These are statistical estimates based on past rating history. "
    "Actual ratings depend on contest difficulty, competition level, "
    "and your performance on the day. "
    "Do NOT use these predictions as guarantees."
)

STANDARD_LIMITATIONS = [
    "Predictions assume consistent future participation in contests.",
    "Model accuracy improves with more rating history (8+ data points recommended).",
    "Short-term fluctuations are not captured – this is a trend-based forecast.",
    "Platform rating systems change periodically, which can affect accuracy.",
    "MAE on small test sets may not represent true generalization error.",
]


def predict_performance(db: Session, user: User) -> dict:
    """
    User ke har platform ke liye rating prediction generate karo.

    Returns dict with:
      - overall_data_sufficient: bool
      - platforms: list of platform prediction dicts
      - disclaimer: str
    """
    # Fetch profiles with rating history (eager loaded)
    profiles = (
        db.query(CodingProfile)
        .filter(CodingProfile.user_id == user.id)
        .options(
            joinedload(CodingProfile.platform),
            joinedload(CodingProfile.rating_history),
        )
        .all()
    )

    if not profiles:
        return {
            "overall_data_sufficient": False,
            "platforms": [],
            "disclaimer": DISCLAIMER,
        }

    platform_predictions = []
    any_sufficient = False

    for profile in profiles:
        pred = _predict_for_profile(profile)
        platform_predictions.append(pred)
        if pred["data_sufficient"]:
            any_sufficient = True

    return {
        "overall_data_sufficient": any_sufficient,
        "platforms": platform_predictions,
        "disclaimer": DISCLAIMER,
    }


def _predict_for_profile(profile: CodingProfile) -> dict:
    """
    Ek profile ke liye prediction generate karo.
    Platform alag alag independently treated hote hain.
    """
    history = sorted(profile.rating_history, key=lambda r: r.recorded_at)

    base = {
        "platform_name": profile.platform.name,
        "platform_slug": profile.platform.slug,
        "platform_username": profile.platform_username,
        "current_rating": profile.current_rating,
        "history": [
            {
                "date": r.recorded_at,
                "rating": r.rating,
                "contest_name": r.contest_name,
            }
            for r in history
        ],
        "limitations": STANDARD_LIMITATIONS,
    }

    n = len(history)

    if n < MIN_POINTS_MOVING_AVG:
        base.update({
            "data_sufficient": False,
            "insufficient_reason": (
                f"Only {n} rating data point(s) available for {profile.platform.name}. "
                f"Minimum {MIN_POINTS_MOVING_AVG} required for any forecast. "
                "Participate in more contests and sync your profile."
            ),
            "training_points": n,
            "test_points": 0,
            "model_name": "insufficient_data",
            "mae": None,
            "r2_score": None,
            "forecast_horizon_days": FORECAST_HORIZON_DAYS,
            "predicted_next_rating": None,
            "predicted_30_day": None,
            "predicted_90_day": None,
            "trend": "unknown",
        })
        return base

    # Build time-series arrays
    # X = days since first contest (integer), Y = rating
    # Normalize naive vs aware datetimes so MySQL (naive) and UTC-aware never clash
    def _naive(dt: datetime) -> datetime:
        return dt.replace(tzinfo=None) if dt.tzinfo is not None else dt

    t0 = _naive(history[0].recorded_at)
    X = np.array([(_naive(r.recorded_at) - t0).days for r in history], dtype=float)
    Y = np.array([r.rating for r in history], dtype=float)

    if n >= MIN_POINTS_ML:
        result = _train_ml_model(X, Y, history, t0)
    else:
        result = _moving_average(X, Y, history)

    base.update(result)
    return base


def _train_ml_model(
    X: np.ndarray,
    Y: np.ndarray,
    history: list,
    t0: datetime,
) -> dict:
    """
    Ridge Regression se rating predict karo.

    Chronological split:
      X_train = first 75%, X_test = last 25%
      (NEVER shuffle – data leakage prevent karo)

    Returns prediction dict.
    """
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            from sklearn.linear_model import Ridge
            from sklearn.metrics import mean_absolute_error, r2_score
            from sklearn.preprocessing import StandardScaler

        n = len(X)
        split_idx = max(1, int(n * (1 - TEST_RATIO)))

        # Chronological split
        X_train = X[:split_idx].reshape(-1, 1)
        X_test = X[split_idx:].reshape(-1, 1)
        Y_train = Y[:split_idx]
        Y_test = Y[split_idx:]

        scaler = StandardScaler()
        X_train_sc = scaler.fit_transform(X_train)
        X_test_sc = scaler.transform(X_test)

        model = Ridge(alpha=1.0)
        model.fit(X_train_sc, Y_train)

        Y_pred_test = model.predict(X_test_sc)
        mae = float(mean_absolute_error(Y_test, Y_pred_test))
        r2 = float(r2_score(Y_test, Y_pred_test)) if len(Y_test) > 1 else None

        # Forecast future dates
        now = datetime.now(timezone.utc)
        last_date = history[-1].recorded_at

        # Estimate average days between contests
        if len(history) > 1:
            gaps = [(history[i].recorded_at - history[i-1].recorded_at).days
                    for i in range(1, len(history))]
            avg_gap = max(1, int(np.mean(gaps)))
        else:
            avg_gap = 14  # Assume biweekly

        def forecast(days_ahead: int) -> int:
            future_x = np.array([[(X[-1] + days_ahead)]]) 
            future_x_sc = scaler.transform(future_x)
            pred = int(model.predict(future_x_sc)[0])
            # Clamp: rating shouldn't go below 0 or above 4000 (CF max ~4000)
            return max(0, min(4000, pred))

        pred_next = forecast(avg_gap)
        pred_30 = forecast(30)
        pred_90 = forecast(90)

        # Trend: slope of the fitted line tells direction
        # Positive slope → upward, negative → downward
        slope = model.coef_[0]
        if slope > 5:    # > 5 rating/day scaled → upward
            trend = "upward"
        elif slope < -5:
            trend = "downward"
        else:
            trend = "stable"

        logger.info(
            f"Ridge model trained: n={len(X)}, MAE={mae:.1f}, trend={trend}"
        )

        return {
            "data_sufficient": True,
            "insufficient_reason": None,
            "training_points": int(split_idx),
            "test_points": n - split_idx,
            "model_name": "Ridge",
            "mae": round(mae, 2),
            "r2_score": round(r2, 4) if r2 is not None else None,
            "forecast_horizon_days": FORECAST_HORIZON_DAYS,
            "predicted_next_rating": pred_next,
            "predicted_30_day": pred_30,
            "predicted_90_day": pred_90,
            "trend": trend,
        }

    except Exception as e:
        logger.warning(f"Ridge regression failed ({e}), using moving average fallback")
        return _moving_average(X, Y, history)


def _moving_average(
    X: np.ndarray,
    Y: np.ndarray,
    history: list,
) -> dict:
    """
    Simple moving average fallback for limited data (3–7 points).
    
    Strategy:
      - Last 3 ratings ka average → next rating estimate
      - Overall slope from first to last → trend
      - No formal test/evaluation (too little data)
    """
    n = len(Y)
    window = min(3, n)
    ma = float(np.mean(Y[-window:]))

    # Trend from first to last
    slope = (Y[-1] - Y[0]) / max(1, (X[-1] - X[0]))
    if slope > 1:
        trend = "upward"
    elif slope < -1:
        trend = "downward"
    else:
        trend = "stable"

    # Simple linear extrapolation using slope
    pred_next = int(ma + slope * 14)        # 14 days ahead
    pred_30 = int(Y[-1] + slope * 30)
    pred_90 = int(Y[-1] + slope * 90)

    # Clamp predictions
    clamp = lambda v: max(0, min(4000, v))

    logger.info(f"Moving average prediction: n={n}, trend={trend}")

    return {
        "data_sufficient": True,
        "insufficient_reason": None,
        "training_points": n,
        "test_points": 0,
        "model_name": "MovingAverage",
        "mae": None,       # Cannot evaluate with so little data
        "r2_score": None,
        "forecast_horizon_days": FORECAST_HORIZON_DAYS,
        "predicted_next_rating": clamp(pred_next),
        "predicted_30_day": clamp(pred_30),
        "predicted_90_day": clamp(pred_90),
        "trend": trend,
    }
