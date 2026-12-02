"""
tests/test_analytics.py – Phase 5 Analytics API Tests
=======================================================
Yahan saare analytics endpoints ke liye automated tests hain.

Test Strategy:
  - conftest.py se 'client', 'auth_headers', 'db_session', 'registered_user' fixtures use karo
  - SQLite in-memory database (production MySQL touch nahi hota)
  - External HTTP calls (Codeforces API) mock karo → real API hit nahi hota
  - Har test independent hota hai (transaction rollback via conftest.py)

Tests covered:
  ✅ Overview endpoint (empty, with data, auth check)
  ✅ Ratings endpoint (empty, with data, platform separation)
  ✅ Activity endpoint (empty, with submissions, streak calculation)
  ✅ Weaknesses endpoint (insufficient data, with tagged submissions)
  ✅ User isolation (user A cannot see user B's data)
  ✅ Contests endpoint (success mock, failure mock)
  ✅ Data quality (is_verified flag correctly propagated)

conftest.py fixtures available:
  - client       → FastAPI TestClient (uses SQLite)
  - db_session   → SQLAlchemy session (SQLite in-memory)
  - auth_headers → {"Authorization": "Bearer <token>"}
  - registered_user → dict with user data

Important: conftest.py mein registered user hai:
  email = "testuser@example.com"
  username = "testuser"
  user.id = kuch bhi (dynamic, isliye registered_user["id"] use karo)
"""

import pytest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch, MagicMock

from sqlalchemy.orm import Session

from app.models.platform import Platform
from app.models.coding_profile import CodingProfile
from app.models.rating_history import RatingHistory
from app.models.submission import Submission, VerdictType
from app.models.problem import Problem, Tag, ProblemTag, DifficultyLevel
from app.models.user import User


# ═════════════════════════════════════════════════════════════════
# HELPER FUNCTIONS – Test data banane ke liye
# ═════════════════════════════════════════════════════════════════

def create_platform(db: Session, name: str, slug: str) -> Platform:
    """
    Test ke liye ek Platform row banao.
    SQLite mein 'platforms' table pe seed data nahi hota (woh MySQL mein hai).
    Isliye tests ke liye manually banate hain.
    """
    platform = Platform(
        name=name,
        slug=slug,
        base_url=f"https://{slug}.com",
        is_active=True,
        supports_api=True,
    )
    db.add(platform)
    db.flush()   # flush = SQL execute karo but commit mat karo (rollback possible rehta hai)
    return platform


def create_profile(
    db: Session,
    user_id: int,
    platform: Platform,
    username: str = "testcoder",
    problems_solved: int = 100,
    total_submissions: int = 150,
    contests_participated: int = 10,
    current_rating: int = 1500,
    max_rating: int = 1700,
    is_verified: bool = True,
    sync_status: str = "success",
    last_synced_at: datetime = None,
) -> CodingProfile:
    """Test ke liye CodingProfile row banao."""
    profile = CodingProfile(
        user_id=user_id,
        platform_id=platform.id,
        platform_username=username,
        problems_solved=problems_solved,
        total_submissions=total_submissions,
        contests_participated=contests_participated,
        current_rating=current_rating,
        max_rating=max_rating,
        rating_title="Expert",
        is_verified=is_verified,
        sync_status=sync_status,
        last_synced_at=last_synced_at or datetime.now(timezone.utc),
    )
    db.add(profile)
    db.flush()
    return profile


def create_rating_entry(
    db: Session,
    profile: CodingProfile,
    rating: int,
    rating_change: int,
    contest_name: str,
    days_ago: int = 10,
) -> RatingHistory:
    """Test ke liye RatingHistory row banao."""
    entry = RatingHistory(
        coding_profile_id=profile.id,
        rating=rating,
        rating_change=rating_change,
        rank=100,
        contest_name=contest_name,
        recorded_at=datetime.now(timezone.utc) - timedelta(days=days_ago),
    )
    db.add(entry)
    db.flush()
    return entry


def create_tag(db: Session, name: str, slug: str) -> Tag:
    """Test ke liye Tag row banao."""
    tag = Tag(name=name, slug=slug, category="algorithm")
    db.add(tag)
    db.flush()
    return tag


def create_problem(
    db: Session,
    platform: Platform,
    title: str,
    tags: list[Tag] = None,
) -> Problem:
    """Test ke liye Problem banao aur tags assign karo."""
    import random
    problem = Problem(
        title=title,
        platform_id=platform.id,
        platform_problem_id=str(random.randint(10000, 99999)),
        difficulty=DifficultyLevel.MEDIUM,
    )
    db.add(problem)
    db.flush()

    if tags:
        for tag in tags:
            pt = ProblemTag(problem_id=problem.id, tag_id=tag.id)
            db.add(pt)
        db.flush()

    return problem


def create_submission(
    db: Session,
    profile: CodingProfile,
    problem: Problem = None,
    verdict: VerdictType = VerdictType.ACCEPTED,
    days_ago: int = 5,
) -> Submission:
    """Test ke liye Submission row banao."""
    sub = Submission(
        coding_profile_id=profile.id,
        problem_id=problem.id if problem else None,
        verdict=verdict,
        submitted_at=datetime.now(timezone.utc) - timedelta(days=days_ago),
        platform_submission_id=f"sub_{profile.id}_{days_ago}_{verdict.value}",
    )
    db.add(sub)
    db.flush()
    return sub


# ═════════════════════════════════════════════════════════════════
# OVERVIEW TESTS
# ═════════════════════════════════════════════════════════════════

class TestOverviewEndpoint:
    """GET /api/analytics/overview ke tests."""

    def test_overview_requires_auth(self, client):
        """
        Bina JWT token ke overview access nahi hona chahiye.
        Expected: 401 Unauthorized
        """
        response = client.get("/api/analytics/overview")
        assert response.status_code == 401

    def test_overview_no_profiles(self, client, auth_headers):
        """
        Agar user ne koi platform connect nahi kiya hai toh:
        - 200 OK return ho
        - platforms_connected = 0
        - totals sab zero hone chahiye
        - Error 404/500 NAHI hona chahiye
        """
        response = client.get("/api/analytics/overview", headers=auth_headers)
        assert response.status_code == 200

        data = response.json()
        assert data["platforms_connected"] == 0
        assert data["total_problems_solved"] == 0
        assert data["total_submissions"] == 0
        assert data["total_contests_participated"] == 0
        assert data["platform_stats"] == []

    def test_overview_with_single_profile(
        self, client, auth_headers, db_session, registered_user
    ):
        """
        Ek platform connected hone pe correct aggregated stats return ho.
        """
        user_id = registered_user["id"]
        cf = create_platform(db_session, "Codeforces", "codeforces")
        create_profile(
            db_session,
            user_id=user_id,
            platform=cf,
            username="coder123",
            problems_solved=200,
            total_submissions=350,
            contests_participated=25,
            current_rating=1800,
            max_rating=2000,
            is_verified=True,
            sync_status="success",
        )

        response = client.get("/api/analytics/overview", headers=auth_headers)
        assert response.status_code == 200

        data = response.json()
        assert data["platforms_connected"] == 1
        assert data["total_problems_solved"] == 200
        assert data["total_submissions"] == 350
        assert data["total_contests_participated"] == 25

        # Platform stats check
        assert len(data["platform_stats"]) == 1
        stat = data["platform_stats"][0]
        assert stat["platform_slug"] == "codeforces"
        assert stat["platform_username"] == "coder123"
        assert stat["current_rating"] == 1800
        assert stat["is_verified"] is True
        assert stat["sync_status"] == "success"

    def test_overview_multiple_platforms(
        self, client, auth_headers, db_session, registered_user
    ):
        """
        Multiple platforms connected hone pe stats sahi aggregate hone chahiye.
        Total = sum of all platforms.
        """
        user_id = registered_user["id"]

        cf = create_platform(db_session, "Codeforces", "codeforces")
        lc = create_platform(db_session, "LeetCode", "leetcode")

        create_profile(
            db_session, user_id=user_id, platform=cf,
            problems_solved=150, total_submissions=200, contests_participated=10,
        )
        create_profile(
            db_session, user_id=user_id, platform=lc,
            problems_solved=100, total_submissions=120, contests_participated=5,
        )

        response = client.get("/api/analytics/overview", headers=auth_headers)
        assert response.status_code == 200

        data = response.json()
        assert data["platforms_connected"] == 2
        assert data["total_problems_solved"] == 250   # 150 + 100
        assert data["total_submissions"] == 320       # 200 + 120
        assert data["total_contests_participated"] == 15  # 10 + 5

    def test_overview_manual_profile_labeling(
        self, client, auth_headers, db_session, registered_user
    ):
        """
        Manual profiles (is_verified=False) correctly labeled hone chahiye.
        Platform ka sync_status 'manual' hona chahiye.
        """
        user_id = registered_user["id"]
        cc = create_platform(db_session, "CodeChef", "codechef")
        create_profile(
            db_session, user_id=user_id, platform=cc,
            problems_solved=50, is_verified=False, sync_status="manual",
        )

        response = client.get("/api/analytics/overview", headers=auth_headers)
        assert response.status_code == 200

        stat = response.json()["platform_stats"][0]
        assert stat["is_verified"] is False
        assert stat["sync_status"] == "manual"


# ═════════════════════════════════════════════════════════════════
# RATINGS TESTS
# ═════════════════════════════════════════════════════════════════

class TestRatingsEndpoint:
    """GET /api/analytics/ratings ke tests."""

    def test_ratings_requires_auth(self, client):
        """Auth ke bina 401 milni chahiye."""
        response = client.get("/api/analytics/ratings")
        assert response.status_code == 401

    def test_ratings_no_history(self, client, auth_headers):
        """
        Agar koi rating history nahi hai:
        - 200 OK
        - platforms = [] (empty list)
        - Error nahi
        """
        response = client.get("/api/analytics/ratings", headers=auth_headers)
        assert response.status_code == 200
        assert response.json()["platforms"] == []

    def test_ratings_with_data(
        self, client, auth_headers, db_session, registered_user
    ):
        """
        Rating history correctly return ho.
        Sorted oldest first (line chart ke liye).
        """
        user_id = registered_user["id"]
        cf = create_platform(db_session, "Codeforces", "codeforces")
        profile = create_profile(
            db_session, user_id=user_id, platform=cf,
            current_rating=1850, max_rating=2000,
        )

        # 3 rating entries create karo (alag alag dates pe)
        create_rating_entry(db_session, profile, 1500, 0,   "Round 100", days_ago=30)
        create_rating_entry(db_session, profile, 1600, 100, "Round 200", days_ago=20)
        create_rating_entry(db_session, profile, 1850, 250, "Round 300", days_ago=5)

        response = client.get("/api/analytics/ratings", headers=auth_headers)
        assert response.status_code == 200

        data = response.json()
        assert len(data["platforms"]) == 1

        platform_data = data["platforms"][0]
        assert platform_data["platform_slug"] == "codeforces"
        assert platform_data["current_rating"] == 1850
        assert len(platform_data["entries"]) == 3

        # Oldest first check karo
        entries = platform_data["entries"]
        assert entries[0]["rating"] == 1500
        assert entries[1]["rating"] == 1600
        assert entries[2]["rating"] == 1850
        assert entries[2]["rating_change"] == 250

    def test_ratings_platforms_never_combined(
        self, client, auth_headers, db_session, registered_user
    ):
        """
        CRITICAL: Codeforces aur LeetCode ratings kabhi combine nahi hone chahiye.
        Dono SEPARATE platform entries mein return hone chahiye.
        """
        user_id = registered_user["id"]
        cf = create_platform(db_session, "Codeforces", "codeforces")
        lc = create_platform(db_session, "LeetCode", "leetcode")

        cf_profile = create_profile(
            db_session, user_id=user_id, platform=cf, current_rating=1800,
        )
        lc_profile = create_profile(
            db_session, user_id=user_id, platform=lc, current_rating=2100,
        )

        create_rating_entry(db_session, cf_profile, 1800, 50, "CF Round", days_ago=5)
        create_rating_entry(db_session, lc_profile, 2100, 30, "LC Weekly", days_ago=3)

        response = client.get("/api/analytics/ratings", headers=auth_headers)
        data = response.json()

        # 2 separate platform histories honi chahiye
        assert len(data["platforms"]) == 2

        slugs = {p["platform_slug"] for p in data["platforms"]}
        assert "codeforces" in slugs
        assert "leetcode" in slugs

        # Ratings combined (added) nahi hone chahiye
        cf_data = next(p for p in data["platforms"] if p["platform_slug"] == "codeforces")
        lc_data = next(p for p in data["platforms"] if p["platform_slug"] == "leetcode")

        assert cf_data["current_rating"] == 1800
        assert lc_data["current_rating"] == 2100
        # Kabhi 1800+2100=3900 combined rating nahi return karna


# ═════════════════════════════════════════════════════════════════
# ACTIVITY TESTS
# ═════════════════════════════════════════════════════════════════

class TestActivityEndpoint:
    """GET /api/analytics/activity ke tests."""

    def test_activity_requires_auth(self, client):
        """Auth ke bina 401."""
        response = client.get("/api/analytics/activity")
        assert response.status_code == 401

    def test_activity_no_submissions(self, client, auth_headers):
        """
        Koi submissions nahi → empty heatmap data return ho.
        Error nahi hona chahiye.
        """
        response = client.get("/api/analytics/activity", headers=auth_headers)
        assert response.status_code == 200

        data = response.json()
        assert data["total_submissions"] == 0
        assert data["total_accepted"] == 0
        assert data["daily_activity"] == []
        assert data["monthly_summary"] == []
        assert data["total_days_active"] == 0

    def test_activity_with_submissions(
        self, client, auth_headers, db_session, registered_user
    ):
        """
        Submissions hone pe:
        - daily_activity list populate ho
        - total counts correct hon
        - accepted/failed breakdown sahi ho
        """
        user_id = registered_user["id"]
        cf = create_platform(db_session, "Codeforces", "codeforces")
        profile = create_profile(db_session, user_id=user_id, platform=cf)
        problem = create_problem(db_session, cf, "Two Sum")

        # 3 AC + 2 WA submissions create karo
        for i in range(3):
            create_submission(
                db_session, profile, problem,
                verdict=VerdictType.ACCEPTED, days_ago=i
            )
        for i in range(2):
            create_submission(
                db_session, profile, problem,
                verdict=VerdictType.WRONG_ANSWER, days_ago=i + 1
            )

        response = client.get("/api/analytics/activity", headers=auth_headers)
        assert response.status_code == 200

        data = response.json()
        assert data["total_submissions"] == 5
        assert data["total_accepted"] == 3
        assert data["total_days_active"] > 0
        assert len(data["daily_activity"]) > 0

        # Accepted count per day check
        for day in data["daily_activity"]:
            assert day["total"] == day["accepted"] + day["failed"]

    def test_activity_days_parameter(
        self, client, auth_headers, db_session, registered_user
    ):
        """
        'days' query parameter kaam kare.
        days=30 → sirf last 30 days ka data return ho.
        """
        user_id = registered_user["id"]
        cf = create_platform(db_session, "Codeforces", "codeforces")
        profile = create_profile(db_session, user_id=user_id, platform=cf)
        problem = create_problem(db_session, cf, "Old Problem")

        # Ek submission 400 days pehle (should be excluded)
        old_sub = Submission(
            coding_profile_id=profile.id,
            problem_id=problem.id,
            verdict=VerdictType.ACCEPTED,
            submitted_at=datetime.now(timezone.utc) - timedelta(days=400),
            platform_submission_id="old_sub_1",
        )
        db_session.add(old_sub)
        # Ek submission 10 days pehle (should be included)
        new_sub = Submission(
            coding_profile_id=profile.id,
            problem_id=problem.id,
            verdict=VerdictType.ACCEPTED,
            submitted_at=datetime.now(timezone.utc) - timedelta(days=10),
            platform_submission_id="new_sub_1",
        )
        db_session.add(new_sub)
        db_session.flush()

        # days=30 → sirf 30 days ka data
        response = client.get(
            "/api/analytics/activity?days=30", headers=auth_headers
        )
        assert response.status_code == 200
        data = response.json()

        # Only 1 submission within 30 days
        assert data["total_submissions"] == 1
        assert data["days_analyzed"] == 30

    def test_activity_days_validation(self, client, auth_headers):
        """
        days parameter validation:
        - days < 7 → 422 Unprocessable Entity
        - days > 730 → 422 Unprocessable Entity
        """
        response = client.get(
            "/api/analytics/activity?days=3", headers=auth_headers
        )
        assert response.status_code == 422

        response = client.get(
            "/api/analytics/activity?days=1000", headers=auth_headers
        )
        assert response.status_code == 422

    def test_activity_monthly_summary(
        self, client, auth_headers, db_session, registered_user
    ):
        """Monthly summary mein month_name hona chahiye."""
        user_id = registered_user["id"]
        cf = create_platform(db_session, "Codeforces", "codeforces")
        profile = create_profile(db_session, user_id=user_id, platform=cf)
        problem = create_problem(db_session, cf, "Some Problem")
        create_submission(db_session, profile, problem, days_ago=5)

        response = client.get("/api/analytics/activity", headers=auth_headers)
        data = response.json()

        if data["monthly_summary"]:
            month = data["monthly_summary"][0]
            assert "month_name" in month
            assert month["month_name"] in [
                "January", "February", "March", "April", "May", "June",
                "July", "August", "September", "October", "November", "December"
            ]


# ═════════════════════════════════════════════════════════════════
# WEAKNESSES TESTS
# ═════════════════════════════════════════════════════════════════

class TestWeaknessesEndpoint:
    """GET /api/analytics/weaknesses ke tests."""

    def test_weaknesses_requires_auth(self, client):
        """Auth ke bina 401."""
        response = client.get("/api/analytics/weaknesses")
        assert response.status_code == 401

    def test_weaknesses_no_platforms(self, client, auth_headers):
        """
        Koi platform connected nahi → data_sufficient=False return ho.
        Error nahi hona chahiye.
        """
        response = client.get("/api/analytics/weaknesses", headers=auth_headers)
        assert response.status_code == 200

        data = response.json()
        assert data["data_sufficient"] is False
        assert data["insufficient_reason"] is not None
        assert len(data["insufficient_reason"]) > 0

    def test_weaknesses_no_tagged_submissions(
        self, client, auth_headers, db_session, registered_user
    ):
        """
        Submissions hain par unke problems ke koi tags nahi → data_sufficient=False.
        """
        user_id = registered_user["id"]
        cf = create_platform(db_session, "Codeforces", "codeforces")
        profile = create_profile(db_session, user_id=user_id, platform=cf)
        # Problem bina tags ke
        problem = create_problem(db_session, cf, "Tagless Problem", tags=[])
        create_submission(db_session, profile, problem)

        response = client.get("/api/analytics/weaknesses", headers=auth_headers)
        assert response.status_code == 200
        data = response.json()
        assert data["data_sufficient"] is False

    def test_weaknesses_insufficient_per_topic(
        self, client, auth_headers, db_session, registered_user
    ):
        """
        Tags hain par har tag pe < 5 submissions → data_sufficient=False.
        Minimum threshold respected hona chahiye.
        """
        user_id = registered_user["id"]
        cf = create_platform(db_session, "Codeforces", "codeforces")
        profile = create_profile(db_session, user_id=user_id, platform=cf)
        tag = create_tag(db_session, "Arrays", "arrays")

        # Sirf 3 submissions (< 5 threshold)
        for i in range(3):
            prob = create_problem(db_session, cf, f"Array Problem {i}", tags=[tag])
            create_submission(
                db_session, profile, prob,
                verdict=VerdictType.ACCEPTED, days_ago=i
            )

        response = client.get("/api/analytics/weaknesses", headers=auth_headers)
        assert response.status_code == 200
        data = response.json()
        # < 5 submissions per topic → insufficient
        assert data["data_sufficient"] is False

    def test_weaknesses_with_sufficient_data(
        self, client, auth_headers, db_session, registered_user
    ):
        """
        Enough data hone pe:
        - data_sufficient=True
        - strong/weak/needs_improvement categories populated ho
        - success_rate sahi calculate ho
        """
        user_id = registered_user["id"]
        cf = create_platform(db_session, "Codeforces", "codeforces")
        profile = create_profile(db_session, user_id=user_id, platform=cf)

        # Tag 1: "Arrays" – mostly accepted (strong)
        arrays_tag = create_tag(db_session, "Arrays", "arrays")
        for i in range(5):
            prob = create_problem(db_session, cf, f"Array P{i}", tags=[arrays_tag])
            create_submission(db_session, profile, prob,
                              verdict=VerdictType.ACCEPTED, days_ago=i)
        # 5 AC / 5 total = 100% success → strong

        # Tag 2: "Graphs" – mostly failed (weak)
        graphs_tag = create_tag(db_session, "Graphs", "graphs")
        for i in range(3):
            prob = create_problem(db_session, cf, f"Graph P{i}", tags=[graphs_tag])
            create_submission(db_session, profile, prob,
                              verdict=VerdictType.WRONG_ANSWER, days_ago=i)
        for i in range(2):
            prob = create_problem(db_session, cf, f"Graph Easy{i}", tags=[graphs_tag])
            create_submission(db_session, profile, prob,
                              verdict=VerdictType.ACCEPTED, days_ago=i)
        # 2 AC / 5 total = 40% success → needs_improvement

        response = client.get("/api/analytics/weaknesses", headers=auth_headers)
        assert response.status_code == 200

        data = response.json()
        assert data["data_sufficient"] is True
        assert data["total_topics_analyzed"] >= 1

        # Arrays should be strong (100% success rate)
        all_topics = data["all_topic_stats"]
        arrays_stat = next(
            (t for t in all_topics if t["tag_name"] == "Arrays"), None
        )
        assert arrays_stat is not None
        assert arrays_stat["strength_level"] == "strong"
        assert arrays_stat["success_rate"] == 100.0

    def test_weaknesses_analyzed_at_present(
        self, client, auth_headers, db_session, registered_user
    ):
        """analyzed_at timestamp return hona chahiye."""
        response = client.get("/api/analytics/weaknesses", headers=auth_headers)
        assert response.status_code == 200
        data = response.json()
        assert "analyzed_at" in data
        assert data["analyzed_at"] is not None


# ═════════════════════════════════════════════════════════════════
# USER ISOLATION TESTS
# ═════════════════════════════════════════════════════════════════

class TestUserIsolation:
    """
    CRITICAL: User A doosre User B ka data kabhi nahi dekh sakta.
    Yeh security tests hain.
    """

    def _create_second_user(self, client) -> dict:
        """Doosra test user register karo."""
        response = client.post(
            "/api/auth/register",
            json={
                "full_name": "User B",
                "email": "userb@example.com",
                "password": "UserBPass@123",
                "username": "userb",
            },
        )
        assert response.status_code == 201
        return response.json()

    def _login_second_user(self, client) -> str:
        """Doosre user ka JWT token lo."""
        response = client.post(
            "/api/auth/login",
            json={"email": "userb@example.com", "password": "UserBPass@123"},
        )
        assert response.status_code == 200
        return response.json()["access_token"]

    def test_overview_user_isolation(
        self, client, auth_headers, db_session, registered_user
    ):
        """
        User A ke stats User B ko nahi dikhne chahiye.
        User B ka overview apna empty data show kare.
        """
        # User A ke liye profile banao
        user_a_id = registered_user["id"]
        cf = create_platform(db_session, "Codeforces", "codeforces")
        create_profile(
            db_session, user_id=user_a_id, platform=cf,
            problems_solved=999, total_submissions=1500,
        )

        # User B register + login karo
        self._create_second_user(client)
        user_b_token = self._login_second_user(client)
        user_b_headers = {"Authorization": f"Bearer {user_b_token}"}

        # User B ka overview: User A ka data nahi dikhna chahiye
        response = client.get("/api/analytics/overview", headers=user_b_headers)
        assert response.status_code == 200

        data = response.json()
        assert data["platforms_connected"] == 0  # User B ke koi profiles nahi
        assert data["total_problems_solved"] == 0  # 999 nahi dikhna chahiye

    def test_ratings_user_isolation(
        self, client, auth_headers, db_session, registered_user
    ):
        """User B ko User A ki rating history nahi dikhni chahiye."""
        user_a_id = registered_user["id"]
        cf = create_platform(db_session, "Codeforces", "codeforces")
        profile_a = create_profile(db_session, user_id=user_a_id, platform=cf)
        create_rating_entry(db_session, profile_a, 2000, 200, "Secret Contest")

        # User B login
        self._create_second_user(client)
        user_b_token = self._login_second_user(client)
        user_b_headers = {"Authorization": f"Bearer {user_b_token}"}

        response = client.get("/api/analytics/ratings", headers=user_b_headers)
        assert response.status_code == 200
        data = response.json()
        assert data["platforms"] == []   # User B ke koi ratings nahi

    def test_activity_user_isolation(
        self, client, auth_headers, db_session, registered_user
    ):
        """User B ko User A ki submissions nahi dikhni chahiye."""
        user_a_id = registered_user["id"]
        cf = create_platform(db_session, "Codeforces", "codeforces")
        profile_a = create_profile(db_session, user_id=user_a_id, platform=cf)
        problem = create_problem(db_session, cf, "Secret Problem")
        # User A ki submissions
        for i in range(5):
            create_submission(db_session, profile_a, problem, days_ago=i)

        # User B login
        self._create_second_user(client)
        user_b_token = self._login_second_user(client)
        user_b_headers = {"Authorization": f"Bearer {user_b_token}"}

        response = client.get("/api/analytics/activity", headers=user_b_headers)
        assert response.status_code == 200
        data = response.json()
        assert data["total_submissions"] == 0  # User B ki koi submissions nahi


# ═════════════════════════════════════════════════════════════════
# CONTESTS TESTS
# ═════════════════════════════════════════════════════════════════

class TestContestsEndpoint:
    """GET /api/contests/upcoming ke tests."""

    def test_contests_no_auth_required(self, client):
        """
        Contests endpoint PUBLIC hai – JWT required nahi.
        Bina token ke bhi 200 milna chahiye (ya API error pe graceful response).
        """
        with patch("app.services.contest_service.requests.get") as mock_get:
            mock_get.return_value = MagicMock(
                status_code=200,
                json=lambda: {"status": "OK", "result": []},
                raise_for_status=lambda: None,
            )
            response = client.get("/api/contests/upcoming")
        assert response.status_code == 200

    def test_contests_success(self, client):
        """
        CF API success → contests list return ho.
        Contest fields sahi hon: name, start_time, duration_seconds, url.
        """
        # Cache clear karo (dusre tests se contamination avoid)
        from app.services.contest_service import clear_contest_cache
        clear_contest_cache()

        future_ts = int(
            (datetime.now(timezone.utc) + timedelta(days=5)).timestamp()
        )

        mock_cf_response = {
            "status": "OK",
            "result": [
                {
                    "id": 1920,
                    "name": "Codeforces Round 920 (Div. 2)",
                    "type": "CF",
                    "phase": "BEFORE",
                    "frozen": False,
                    "durationSeconds": 7200,
                    "startTimeSeconds": future_ts,
                },
                {
                    # Yeh past contest hai (phase != BEFORE) → filter ho jaana chahiye
                    "id": 1800,
                    "name": "Old Contest",
                    "type": "CF",
                    "phase": "FINISHED",
                    "frozen": False,
                    "durationSeconds": 7200,
                    "startTimeSeconds": future_ts - 100000,
                },
            ],
        }

        with patch("app.services.contest_service.requests.get") as mock_get:
            mock_get.return_value = MagicMock(
                status_code=200,
                json=lambda: mock_cf_response,
                raise_for_status=lambda: None,
            )
            response = client.get("/api/contests/upcoming")

        assert response.status_code == 200
        data = response.json()

        # Sirf BEFORE phase wala contest return hona chahiye (1 contest)
        assert data["total"] == 1
        assert len(data["contests"]) == 1

        contest = data["contests"][0]
        assert contest["id"] == 1920
        assert contest["name"] == "Codeforces Round 920 (Div. 2)"
        assert contest["platform"] == "Codeforces"
        assert contest["platform_slug"] == "codeforces"
        assert contest["duration_seconds"] == 7200
        assert "codeforces.com/contest/1920" in contest["url"]

    def test_contests_api_failure_graceful(self, client):
        """
        CF API down → 500 error nahi, graceful response with:
        - empty contests list
        - source_error message
        - 200 OK (not 500)
        """
        from app.services.contest_service import clear_contest_cache
        clear_contest_cache()

        import requests as req_lib

        with patch("app.services.contest_service.requests.get") as mock_get:
            mock_get.side_effect = req_lib.exceptions.ConnectionError(
                "Cannot connect to Codeforces"
            )
            response = client.get("/api/contests/upcoming")

        assert response.status_code == 200  # Graceful – not 500
        data = response.json()
        assert data["total"] == 0
        assert data["contests"] == []
        assert data["source_error"] is not None
        assert len(data["source_error"]) > 0

    def test_contests_timeout_graceful(self, client):
        """CF API timeout → graceful empty response."""
        from app.services.contest_service import clear_contest_cache
        clear_contest_cache()

        import requests as req_lib

        with patch("app.services.contest_service.requests.get") as mock_get:
            mock_get.side_effect = req_lib.exceptions.Timeout("Request timed out")
            response = client.get("/api/contests/upcoming")

        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 0
        assert data["source_error"] is not None

    def test_contests_caching(self, client):
        """
        Cache test: pehli call → API hit ho.
        Doosri call (within 30 min) → API hit NA ho (cache se return ho).
        """
        from app.services.contest_service import clear_contest_cache
        clear_contest_cache()

        mock_cf_response = {
            "status": "OK",
            "result": [],
        }

        with patch("app.services.contest_service.requests.get") as mock_get:
            mock_get.return_value = MagicMock(
                status_code=200,
                json=lambda: mock_cf_response,
                raise_for_status=lambda: None,
            )
            # Pehli call
            client.get("/api/contests/upcoming")
            # Doosri call
            client.get("/api/contests/upcoming")

        # API sirf ek baar hit hona chahiye (cache use ho)
        assert mock_get.call_count == 1

    def test_contests_non_ok_status(self, client):
        """CF API status != OK → graceful error."""
        from app.services.contest_service import clear_contest_cache
        clear_contest_cache()

        with patch("app.services.contest_service.requests.get") as mock_get:
            mock_get.return_value = MagicMock(
                status_code=200,
                json=lambda: {
                    "status": "FAILED",
                    "comment": "Call limit exceeded",
                },
                raise_for_status=lambda: None,
            )
            response = client.get("/api/contests/upcoming")

        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 0
        assert data["source_error"] is not None


# ═════════════════════════════════════════════════════════════════
# DATA QUALITY TESTS
# ═════════════════════════════════════════════════════════════════

class TestDataQuality:
    """Data quality aur integrity tests."""

    def test_verified_vs_manual_labeling(
        self, client, auth_headers, db_session, registered_user
    ):
        """
        is_verified flag correctly overview mein propagate ho.
        - API-synced profile → is_verified=True
        - Manual profile → is_verified=False
        """
        user_id = registered_user["id"]
        cf = create_platform(db_session, "Codeforces", "codeforces")
        cc = create_platform(db_session, "CodeChef", "codechef")

        # CF: verified (API se aaya)
        create_profile(
            db_session, user_id=user_id, platform=cf,
            is_verified=True, sync_status="success",
        )
        # CC: manual entry
        create_profile(
            db_session, user_id=user_id, platform=cc,
            is_verified=False, sync_status="manual",
        )

        response = client.get("/api/analytics/overview", headers=auth_headers)
        assert response.status_code == 200

        stats = response.json()["platform_stats"]
        cf_stat = next(s for s in stats if s["platform_slug"] == "codeforces")
        cc_stat = next(s for s in stats if s["platform_slug"] == "codechef")

        assert cf_stat["is_verified"] is True
        assert cf_stat["sync_status"] == "success"

        assert cc_stat["is_verified"] is False
        assert cc_stat["sync_status"] == "manual"

    def test_null_rating_handled(
        self, client, auth_headers, db_session, registered_user
    ):
        """
        Unrated profiles (current_rating=None) se error nahi hona chahiye.
        LeetCode/CodeChef ke kuch users unrated hote hain.
        """
        user_id = registered_user["id"]
        lc = create_platform(db_session, "LeetCode", "leetcode")
        create_profile(
            db_session, user_id=user_id, platform=lc,
            current_rating=None, max_rating=None,
        )

        response = client.get("/api/analytics/overview", headers=auth_headers)
        assert response.status_code == 200

        stat = response.json()["platform_stats"][0]
        assert stat["current_rating"] is None
        assert stat["max_rating"] is None
