"""
ml/recommender.py – Problem Recommendation Engine
===================================================
Personalized problem recommendation using user's weakness data.
"""

import logging
from collections import defaultdict

from sqlalchemy.orm import Session

from app.models.user import User
from app.models.coding_profile import CodingProfile
from app.models.platform import Platform
from app.models.submission import Submission, VerdictType
from app.models.problem import Problem, Tag, ProblemTag, DifficultyLevel

logger = logging.getLogger(__name__)

STRONG_THRESHOLD = 70.0
NEEDS_IMPROVEMENT_THRESHOLD = 40.0
MIN_TOPIC_SUBMISSIONS = 3


def get_recommendations(
    db: Session,
    user: User,
    max_count: int = 10,
    focus_weak: bool = True,
    platform_filter: str = None,
) -> dict:
    """User ke liye personalized problem recommendations generate karo."""
    profiles = (
        db.query(CodingProfile)
        .filter(CodingProfile.user_id == user.id)
        .all()
    )

    if not profiles:
        return _insufficient(
            "No coding platforms connected. Connect Codeforces/LeetCode/CodeChef "
            "and sync your profile to get personalized recommendations.",
            total_problems=_count_total_problems(db),
        )

    profile_ids = [p.id for p in profiles]

    # Problems user ne already AC ki hain
    solved_problem_ids = set(
        pid
        for (pid,) in db.query(Submission.problem_id)
        .filter(
            Submission.coding_profile_id.in_(profile_ids),
            Submission.verdict == VerdictType.ACCEPTED,
            Submission.problem_id.isnot(None),
        )
        .distinct()
        .all()
    )

    # Topic-wise performance calculate karo
    topic_perf = _calculate_topic_performance(db, profile_ids)

    weak_topics = []
    medium_topics = []
    for tag_slug, stats in topic_perf.items():
        if stats["total"] < MIN_TOPIC_SUBMISSIONS:
            continue
        rate = (stats["accepted"] / stats["total"]) * 100
        if rate < NEEDS_IMPROVEMENT_THRESHOLD:
            weak_topics.append(tag_slug)
        elif rate < STRONG_THRESHOLD:
            medium_topics.append(tag_slug)

    target_tags = (weak_topics + medium_topics) if focus_weak else []

    # Step 5A: Unsolved candidate problems fetch karo
    problems = _fetch_candidate_problems(
        db=db,
        exclude_ids=solved_problem_ids,
        target_tag_slugs=target_tags,
        platform_filter=platform_filter,
        limit=max_count * 5,
    )

    # Step 5B: Fallback — bina tag filter ke unsolved problems
    if not problems and target_tags:
        problems = _fetch_candidate_problems(
            db=db,
            exclude_ids=solved_problem_ids,
            target_tag_slugs=[],
            platform_filter=platform_filter,
            limit=max_count * 5,
        )

    # Step 5C: Fallback — weak topics ke revision problems
    is_revision_mode = False
    if not problems:
        is_revision_mode = True
        problems = _fetch_candidate_problems(
            db=db,
            exclude_ids=set(),
            target_tag_slugs=target_tags,
            platform_filter=platform_filter,
            limit=max_count * 5,
        )

    total_problems = _count_total_problems(db)

    if not problems:
        return _insufficient(
            "No problems found in the database for the selected filter. "
            "Try selecting 'All Platforms' or sync your Codeforces profile.",
            total_problems=total_problems,
            weak_topics=[t.replace("-", " ").title() for t in weak_topics],
        )

    # Platform map (id -> Platform) kyunki Problem model par direct relationship nahi hai
    platforms_by_id = {p.id: p for p in db.query(Platform).all()}

    scored = _score_problems(
        problems,
        weak_topics,
        medium_topics,
        platforms_by_id,
        is_revision=is_revision_mode,
    )
    scored.sort(key=lambda x: x["priority_score"], reverse=True)
    top = scored[:max_count]

    strategy = (
        "weakness_revision"
        if is_revision_mode
        else ("weakness_based" if (weak_topics or medium_topics) else "topic_coverage")
    )

    return {
        "data_sufficient": True,
        "insufficient_reason": None,
        "strategy": strategy,
        "recommendations": top,
        "weak_topics_identified": [
            t.replace("-", " ").title() for t in (weak_topics + medium_topics)
        ],
        "total_problems_in_db": total_problems,
    }


def _calculate_topic_performance(db: Session, profile_ids: list[int]) -> dict:
    """User ke submissions se topic-wise performance nikalo."""
    rows = (
        db.query(
            Tag.slug,
            Tag.name,
            Submission.verdict,
        )
        .join(Submission.problem)
        .join(ProblemTag, ProblemTag.problem_id == Problem.id)
        .join(Tag, Tag.id == ProblemTag.tag_id)
        .filter(
            Submission.coding_profile_id.in_(profile_ids),
            Submission.problem_id.isnot(None),
        )
        .all()
    )

    perf = defaultdict(lambda: {"total": 0, "accepted": 0, "name": ""})
    for slug, name, verdict in rows:
        perf[slug]["name"] = name
        perf[slug]["total"] += 1
        if verdict == VerdictType.ACCEPTED:
            perf[slug]["accepted"] += 1
    return dict(perf)


def _fetch_candidate_problems(
    db: Session,
    exclude_ids: set[int],
    target_tag_slugs: list[str],
    platform_filter: str,
    limit: int,
) -> list[Problem]:
    """Candidate problems fetch karo."""
    query = db.query(Problem).filter(Problem.is_active == True)

    if exclude_ids:
        query = query.filter(Problem.id.notin_(exclude_ids))

    if platform_filter:
        platform = (
            db.query(Platform)
            .filter(Platform.slug == platform_filter.lower())
            .first()
        )
        if not platform:
            return []
        query = query.filter(Problem.platform_id == platform.id)

    if target_tag_slugs:
        matching_ids = [
            pid
            for (pid,) in db.query(ProblemTag.problem_id)
            .join(Tag, Tag.id == ProblemTag.tag_id)
            .filter(Tag.slug.in_(target_tag_slugs))
            .distinct()
            .all()
        ]
        if not matching_ids:
            return []
        query = query.filter(Problem.id.in_(matching_ids))

    return query.limit(limit).all()


def _score_problems(
    problems: list[Problem],
    weak_tags: list[str],
    medium_tags: list[str],
    platforms_by_id: dict[int, Platform],
    is_revision: bool = False,
) -> list[dict]:
    """Har problem ko priority score assign karo."""
    scored = []

    weak_set = set(weak_tags)
    medium_set = set(medium_tags)

    for problem in problems:
        prob_tag_slugs = [pt.tag.slug for pt in problem.problem_tags if pt.tag]
        score = 0.0
        reason_parts = []

        weak_overlap = weak_set & set(prob_tag_slugs)
        medium_overlap = medium_set & set(prob_tag_slugs)

        if weak_overlap:
            score += 0.5
            topic_names = [t.replace("-", " ").title() for t in weak_overlap]
            reason_parts.append(
                f"Covers your weak area(s): {', '.join(topic_names)}"
            )
        if medium_overlap:
            score += 0.3
            topic_names = [t.replace("-", " ").title() for t in medium_overlap]
            reason_parts.append(
                f"Helps improve: {', '.join(topic_names)}"
            )

        if problem.difficulty == DifficultyLevel.MEDIUM:
            score += 0.2
            reason_parts.append("Medium difficulty – good for skill growth")
        elif problem.difficulty == DifficultyLevel.EASY:
            score += 0.1
            reason_parts.append("Easy – good for building confidence")
        elif problem.difficulty == DifficultyLevel.HARD:
            score += 0.15
            reason_parts.append("Hard – challenge yourself")

        if len(weak_overlap) > 1:
            score += 0.1 * (len(weak_overlap) - 1)

        if is_revision:
            reason_parts.append("Recommended for weak-topic revision")
        elif not reason_parts:
            reason_parts.append("Unsolved problem in your connected platforms")

        score = min(1.0, score)
        plat = platforms_by_id.get(problem.platform_id)

        scored.append({
            "problem_id": problem.id,
            "title": problem.title,
            "platform_name": plat.name if plat else "Codeforces",
            "platform_slug": plat.slug if plat else "codeforces",
            "difficulty": problem.difficulty.value if problem.difficulty else "unknown",
            "difficulty_rating": problem.difficulty_rating,
            "tags": [pt.tag.name for pt in problem.problem_tags if pt.tag],
            "url": problem.url,
            "reason": ". ".join(reason_parts) + ".",
            "priority_score": round(score, 3),
        })

    return scored


def _count_total_problems(db: Session) -> int:
    """Total problems in the database."""
    return db.query(Problem).filter(Problem.is_active == True).count()


def _insufficient(
    reason: str, total_problems: int = 0, weak_topics: list = None
) -> dict:
    """Insufficient data response structure."""
    return {
        "data_sufficient": False,
        "insufficient_reason": reason,
        "strategy": "none",
        "recommendations": [],
        "weak_topics_identified": weak_topics or [],
        "total_problems_in_db": total_problems,
    }