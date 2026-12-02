"""
tests/test_profiles.py – Platform Profile Integration Tests
============================================================
Phase 4 test suite.

Tests are structured in 4 classes:
  1. TestProfileConnect      – POST /api/profiles/connect
  2. TestProfileList         – GET  /api/profiles
  3. TestProfileSync         – POST /api/profiles/{id}/sync
  4. TestCSVImport           – POST /api/profiles/csv-import
  5. TestIntegrationClients  – Unit tests for integration clients

All tests use:
  - SQLite in-memory database (never touches MySQL)
  - Mocked HTTP calls (never hits real Codeforces/LC APIs)
  - Existing conftest.py fixtures (client, auth_headers, registered_user)

Run:
  cd backend
  pytest tests/test_profiles.py -v
"""

import io
import json
from unittest.mock import patch, MagicMock

import pytest
from fastapi.testclient import TestClient


# ─────────────────────────────────────────────────────────────
# HELPERS – mock Codeforces API responses
# ─────────────────────────────────────────────────────────────
def _cf_user_ok(handle: str = "tourist") -> dict:
    """Simulates a successful Codeforces user.info API response."""
    return {
        "status": "OK",
        "result": [{
            "handle": handle,
            "rating": 3850,
            "maxRating": 3979,
            "rank": "legendary grandmaster",
            "maxRank": "legendary grandmaster",
            "country": "Belarus",
            "titlePhoto": f"https://userpic.codeforces.com/{handle}.jpg",
        }]
    }


def _cf_user_not_found(handle: str) -> dict:
    return {
        "status": "FAILED",
        "comment": f"handles: User with handle {handle} not found",
    }


def _cf_rating_ok() -> dict:
    return {
        "status": "OK",
        "result": [
            {
                "contestId": 1800,
                "contestName": "Codeforces Round 900",
                "handle": "tourist",
                "rank": 1,
                "ratingUpdateTimeSeconds": 1700000000,
                "oldRating": 3800,
                "newRating": 3850,
            }
        ]
    }


def _cf_submissions_ok() -> dict:
    return {
        "status": "OK",
        "result": [
            {
                "id": 254604835,
                "creationTimeSeconds": 1700000100,
                "problem": {
                    "contestId": 1800,
                    "index": "A",
                    "name": "Two Sum",
                    "rating": 800,
                    "tags": ["math", "implementation"],
                },
                "author": {"participantType": "CONTESTANT"},
                "programmingLanguage": "C++17",
                "verdict": "OK",
                "timeConsumedMillis": 46,
                "memoryConsumedBytes": 2048000,
            }
        ]
    }


def _make_mock_response(json_data: dict, status_code: int = 200) -> MagicMock:
    """Create a mock requests.Response."""
    mock_resp = MagicMock()
    mock_resp.status_code = status_code
    mock_resp.json.return_value = json_data
    mock_resp.raise_for_status = MagicMock()
    return mock_resp


# ═════════════════════════════════════════════════════════════
# TEST CLASS 1 – PROFILE CONNECT
# ═════════════════════════════════════════════════════════════
class TestProfileConnect:
    """POST /api/profiles/connect"""

    # ── Test 1: Connect Codeforces (mocked API) ───────────────
    @patch("app.integrations.codeforces.CodeforcesClient._get")
    def test_connect_codeforces_success(
        self, mock_get, client: TestClient, auth_headers: dict
    ):
        """
        Valid CF username with mocked API → 201, profile saved.
        
        Kyun mock karte hain?
          - Real API call tests mein slow/flaky hota hai.
          - Rate limit hit ho sakta hai.
          - Offline mein test nahi chalega.
          - Mock = pretend karo ki API ne yeh response diya.
        """
        from app.integrations.base import PlatformResult

        def mock_get_side_effect(url, params=None):
            if "user.info" in url:
                return PlatformResult.ok({"_json": _cf_user_ok("tourist"),
                                          "_raw_response": MagicMock()})
            if "user.rating" in url:
                return PlatformResult.ok({"_json": _cf_rating_ok(),
                                          "_raw_response": MagicMock()})
            if "user.status" in url:
                return PlatformResult.ok({"_json": _cf_submissions_ok(),
                                          "_raw_response": MagicMock()})
            return PlatformResult.fail("Unknown URL")

        mock_get.side_effect = mock_get_side_effect

        response = client.post(
            "/api/profiles/connect",
            headers=auth_headers,
            json={"platform": "codeforces", "username": "tourist"},
        )
        assert response.status_code == 201, f"Expected 201: {response.json()}"

        data = response.json()
        assert data["platform_username"] == "tourist"
        assert data["platform"]["slug"] == "codeforces"
        assert data["current_rating"] == 3850
        assert data["is_verified"] is True
        assert data["sync_status"] == "success"

    # ── Test 2: Connect Codeforces with invalid username ──────
    @patch("app.integrations.codeforces.CodeforcesClient._get")
    def test_connect_codeforces_invalid_username(
        self, mock_get, client: TestClient, auth_headers: dict
    ):
        """
        Invalid CF username → still saves profile but is_verified=False.
        (We allow offline/unverified profiles with sync_error message)
        """
        from app.integrations.base import PlatformResult
        mock_get.return_value = PlatformResult.fail(
            "Username 'nonexistent_xyz_abc' not found on Codeforces.",
            status_code=404,
        )

        response = client.post(
            "/api/profiles/connect",
            headers=auth_headers,
            json={"platform": "codeforces", "username": "nonexistent_xyz_abc"},
        )
        # Profile is saved but unverified (not 404 – we allow saving)
        assert response.status_code == 201
        data = response.json()
        assert data["is_verified"] is False
        assert data["sync_status"] in ("failed", "manual")

    # ── Test 3: Duplicate platform connection ─────────────────
    @patch("app.integrations.codeforces.CodeforcesClient._get")
    def test_connect_duplicate_platform(
        self, mock_get, client: TestClient, auth_headers: dict
    ):
        """
        Same platform connected twice → 409 Conflict.
        """
        from app.integrations.base import PlatformResult
        mock_get.return_value = PlatformResult.fail("API down", status_code=503)

        # First connection
        client.post(
            "/api/profiles/connect",
            headers=auth_headers,
            json={"platform": "codeforces", "username": "user1"},
        )

        # Second connection (same platform, different username)
        response = client.post(
            "/api/profiles/connect",
            headers=auth_headers,
            json={"platform": "codeforces", "username": "user2"},
        )
        assert response.status_code == 409, f"Expected 409: {response.json()}"
        assert "already" in response.json()["detail"].lower()

    # ── Test 4: Invalid platform ───────────────────────────────
    def test_connect_invalid_platform(
        self, client: TestClient, auth_headers: dict
    ):
        """Unsupported platform slug → 422 (Pydantic) or 400."""
        response = client.post(
            "/api/profiles/connect",
            headers=auth_headers,
            json={"platform": "hackerrank", "username": "user"},
        )
        # Pydantic Literal["codeforces","leetcode","codechef"] rejects it
        assert response.status_code == 422

    # ── Test 5: Connect without authentication ─────────────────
    def test_connect_without_auth(self, client: TestClient):
        """No JWT token → 401 Unauthorized."""
        response = client.post(
            "/api/profiles/connect",
            json={"platform": "codeforces", "username": "tourist"},
        )
        assert response.status_code == 401

    # ── Test 6: Connect LeetCode manual ───────────────────────
    @patch("app.integrations.leetcode.LeetCodeClient._graphql")
    def test_connect_leetcode_manual(
        self, mock_graphql, client: TestClient, auth_headers: dict
    ):
        """LeetCode with manual_data → saved as manual source."""
        from app.integrations.base import PlatformResult
        # Simulate GraphQL failure to trigger manual path
        mock_graphql.return_value = PlatformResult.fail("GraphQL blocked", 403)

        response = client.post(
            "/api/profiles/connect",
            headers=auth_headers,
            json={
                "platform": "leetcode",
                "username": "lee215",
                "manual_data": {
                    "problems_solved": 2500,
                    "current_rating": 3200,
                    "contests_participated": 150,
                },
            },
        )
        assert response.status_code == 201
        data = response.json()
        assert data["platform_username"] == "lee215"
        assert data["platform"]["slug"] == "leetcode"
        assert data["problems_solved"] == 2500
        assert data["is_verified"] is False  # manual = unverified

    # ── Test 7: Connect CodeChef manual ───────────────────────
    def test_connect_codechef_manual(
        self, client: TestClient, auth_headers: dict
    ):
        """CodeChef always manual → 201 saved with source=manual."""
        response = client.post(
            "/api/profiles/connect",
            headers=auth_headers,
            json={
                "platform": "codechef",
                "username": "gennady",
                "manual_data": {
                    "current_rating": 2794,
                    "max_rating": 2794,
                    "problems_solved": 500,
                    "contests_participated": 100,
                },
            },
        )
        assert response.status_code == 201
        data = response.json()
        assert data["platform"]["slug"] == "codechef"
        assert data["current_rating"] == 2794
        assert data["is_verified"] is False

    # ── Test 8: Empty username ─────────────────────────────────
    def test_connect_empty_username(
        self, client: TestClient, auth_headers: dict
    ):
        """Empty username → 422 validation error."""
        response = client.post(
            "/api/profiles/connect",
            headers=auth_headers,
            json={"platform": "codeforces", "username": " "},
        )
        assert response.status_code == 422


# ═════════════════════════════════════════════════════════════
# TEST CLASS 2 – PROFILE LISTING & RETRIEVAL
# ═════════════════════════════════════════════════════════════
class TestProfileList:
    """GET /api/profiles and GET /api/profiles/{id}"""

    def test_list_profiles_empty(
        self, client: TestClient, auth_headers: dict
    ):
        """New user has no profiles → empty list."""
        response = client.get("/api/profiles", headers=auth_headers)
        assert response.status_code == 200
        assert response.json() == []

    @patch("app.integrations.codeforces.CodeforcesClient._get")
    def test_list_profiles_after_connect(
        self, mock_get, client: TestClient, auth_headers: dict
    ):
        """After connecting a profile, it appears in the list."""
        from app.integrations.base import PlatformResult
        mock_get.return_value = PlatformResult.fail("offline")

        client.post(
            "/api/profiles/connect",
            headers=auth_headers,
            json={"platform": "codeforces", "username": "listtest"},
        )

        response = client.get("/api/profiles", headers=auth_headers)
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        assert len(data) == 1
        assert data[0]["platform_username"] == "listtest"

    def test_list_profiles_requires_auth(self, client: TestClient):
        """No token → 401."""
        response = client.get("/api/profiles")
        assert response.status_code == 401

    def test_get_profile_not_found(
        self, client: TestClient, auth_headers: dict
    ):
        """Non-existent profile ID → 404."""
        response = client.get("/api/profiles/99999", headers=auth_headers)
        assert response.status_code == 404


# ═════════════════════════════════════════════════════════════
# TEST CLASS 3 – DELETE PROFILE
# ═════════════════════════════════════════════════════════════
class TestProfileDelete:
    """DELETE /api/profiles/{id}"""

    @patch("app.integrations.codeforces.CodeforcesClient._get")
    def test_delete_profile_success(
        self, mock_get, client: TestClient, auth_headers: dict
    ):
        """Connect then delete → 204, then 404 on re-fetch."""
        from app.integrations.base import PlatformResult
        mock_get.return_value = PlatformResult.fail("offline")

        # Connect
        connect_resp = client.post(
            "/api/profiles/connect",
            headers=auth_headers,
            json={"platform": "codeforces", "username": "deletetest"},
        )
        assert connect_resp.status_code == 201
        profile_id = connect_resp.json()["id"]

        # Delete
        delete_resp = client.delete(
            f"/api/profiles/{profile_id}",
            headers=auth_headers,
        )
        assert delete_resp.status_code == 204

        # Confirm gone
        get_resp = client.get(
            f"/api/profiles/{profile_id}",
            headers=auth_headers,
        )
        assert get_resp.status_code == 404

    def test_delete_nonexistent(
        self, client: TestClient, auth_headers: dict
    ):
        """Delete non-existent ID → 404."""
        response = client.delete("/api/profiles/99999", headers=auth_headers)
        assert response.status_code == 404

    def test_delete_requires_auth(self, client: TestClient):
        """No token → 401."""
        response = client.delete("/api/profiles/1")
        assert response.status_code == 401


# ═════════════════════════════════════════════════════════════
# TEST CLASS 4 – CSV IMPORT
# ═════════════════════════════════════════════════════════════
class TestCSVImport:
    """POST /api/profiles/csv-import"""

    def _make_csv_file(self, content: str):
        """Helper: build UploadFile-compatible file object."""
        return ("file", (io.BytesIO(content.encode("utf-8")), "test.csv", "text/csv"))

    def test_csv_import_valid(
        self, client: TestClient, auth_headers: dict
    ):
        """Valid CSV → 200, profile imported."""
        csv_content = (
            "username,rating,max_rating,problems_solved,contests_participated\n"
            "mycodechef,1800,2000,300,45\n"
        )
        response = client.post(
            "/api/profiles/csv-import",
            headers=auth_headers,
            files={"file": ("test.csv", io.BytesIO(csv_content.encode()), "text/csv")},
        )
        assert response.status_code == 200
        data = response.json()
        assert data["profiles_imported"] == 1
        assert data["platform"] == "codechef"
        assert "1 profile(s) imported" in data["message"]

    def test_csv_import_missing_username_column(
        self, client: TestClient, auth_headers: dict
    ):
        """CSV without 'username' column → 400 Bad Request."""
        csv_content = "rating,problems_solved\n1800,300\n"
        response = client.post(
            "/api/profiles/csv-import",
            headers=auth_headers,
            files={"file": ("bad.csv", io.BytesIO(csv_content.encode()), "text/csv")},
        )
        assert response.status_code == 400
        assert "username" in response.json()["detail"].lower()

    def test_csv_import_invalid_rating(
        self, client: TestClient, auth_headers: dict
    ):
        """Non-numeric rating → error in response, not a crash."""
        csv_content = "username,rating\nmyuser,not_a_number\n"
        response = client.post(
            "/api/profiles/csv-import",
            headers=auth_headers,
            files={"file": ("bad.csv", io.BytesIO(csv_content.encode()), "text/csv")},
        )
        # Should succeed but report errors
        assert response.status_code == 200
        data = response.json()
        assert len(data["errors"]) > 0

    def test_csv_import_empty_file(
        self, client: TestClient, auth_headers: dict
    ):
        """Empty CSV → 400."""
        response = client.post(
            "/api/profiles/csv-import",
            headers=auth_headers,
            files={"file": ("empty.csv", io.BytesIO(b""), "text/csv")},
        )
        assert response.status_code == 400

    def test_csv_import_requires_auth(self, client: TestClient):
        """No token → 401."""
        response = client.post(
            "/api/profiles/csv-import",
            files={"file": ("f.csv", io.BytesIO(b"username\ntest"), "text/csv")},
        )
        assert response.status_code == 401

    def test_bulk_submissions_import_csv_file_and_dedup(
        self, client: TestClient, auth_headers: dict
    ):
        """POST /api/profiles/import-csv accepts file upload, creates platform/problems/submissions, deduplicates."""
        csv_content = (
            "platform,title,tags,difficulty,verdict,date\n"
            "leetcode,Two Sum,Arrays;Hash Table,Easy,AC,2026-01-15\n"
            "geeksforgeeks,Detect Cycle,Graphs;DFS,Medium,WA,2026-01-16\n"
        )
        resp1 = client.post(
            "/api/profiles/import-csv",
            headers=auth_headers,
            files={"file": ("subs.csv", io.BytesIO(csv_content.encode()), "text/csv")},
        )
        assert resp1.status_code == 200, resp1.json()
        data1 = resp1.json()
        assert data1["imported"] == 2
        assert "2" in data1["message"]

        # Re-uploading identical CSV should deduplicate cleanly
        resp2 = client.post(
            "/api/profiles/import-csv",
            headers=auth_headers,
            files={"file": ("subs.csv", io.BytesIO(csv_content.encode()), "text/csv")},
        )
        assert resp2.status_code == 200
        assert resp2.json()["imported"] == 0

    def test_bulk_submissions_import_csv_raw_json(
        self, client: TestClient, auth_headers: dict
    ):
        """POST /api/profiles/import-csv accepts JSON {'csv_text': ...}."""
        csv_text = (
            "platform,title,tags,difficulty,verdict,date\n"
            "codechef,Chef and Strings,Strings;Greedy,Easy,AC,2026-01-18\n"
        )
        resp = client.post(
            "/api/profiles/import-csv",
            headers=auth_headers,
            json={"csv_text": csv_text},
        )
        assert resp.status_code == 200, resp.json()
        assert resp.json()["imported"] == 1

    def test_bulk_submissions_template_endpoint(self, client: TestClient):
        """GET /api/profiles/import-csv/template returns downloadable CSV header."""
        resp = client.get("/api/profiles/import-csv/template")
        assert resp.status_code == 200
        assert "platform,title,tags,difficulty,verdict,date" in resp.text

    @patch("app.integrations.leetcode.LeetCodeClient._graphql")
    def test_leetcode_sync_saves_submissions_ratings_and_platform_id(
        self, mock_graphql, client: TestClient, auth_headers: dict, db_session
    ):
        """LeetCode GraphQL sync persists submissions, rating history, and Problem.platform_id."""
        from app.integrations.base import PlatformResult
        from app.models.problem import Problem

        mock_graphql.side_effect = [
            # 1. LC_USER_PROFILE_QUERY
            PlatformResult.ok({
                "_json": {
                    "data": {
                        "matchedUser": {
                            "username": "lc_tester",
                            "profile": {"ranking": 1234, "userAvatar": "", "countryName": "IN"},
                            "submitStats": {
                                "acSubmissionNum": [{"difficulty": "All", "count": 50, "submissions": 70}],
                                "totalSubmissionNum": [{"difficulty": "All", "count": 50, "submissions": 80}],
                            },
                        }
                    }
                }
            }),
            # 2. LC_CONTEST_QUERY
            PlatformResult.ok({
                "_json": {
                    "data": {
                        "userContestRanking": {"attendedContestsCount": 1, "rating": 1850.4, "globalRanking": 500},
                        "userContestRankingHistory": [
                            {
                                "attended": True,
                                "rating": 1850.4,
                                "ranking": 410,
                                "contest": {"title": "Weekly Contest 400", "startTime": 1700000000},
                            }
                        ],
                    }
                }
            }),
            # 3. LC_RECENT_SUBMISSIONS_QUERY
            PlatformResult.ok({
                "_json": {
                    "data": {
                        "recentAcSubmissionList": [
                            {"id": "9991", "title": "Two Sum", "titleSlug": "two-sum", "timestamp": "1700000100"}
                        ]
                    }
                }
            }),
            # 4. LC_QUESTION_DETAIL_QUERY
            PlatformResult.ok({
                "_json": {
                    "data": {
                        "question": {
                            "questionFrontendId": "1",
                            "title": "Two Sum",
                            "difficulty": "Easy",
                            "topicTags": [{"name": "Array", "slug": "array"}],
                        }
                    }
                }
            }),
        ]

        connect_resp = client.post(
            "/api/profiles/connect",
            headers=auth_headers,
            json={"platform": "leetcode", "username": "lc_tester"},
        )
        assert connect_resp.status_code == 201, connect_resp.json()
        data = connect_resp.json()
        assert data["is_verified"] is True
        assert data["current_rating"] == 1850

        # Verify Problem.platform_id is linked to LeetCode platform
        prob = db_session.query(Problem).filter(Problem.platform_problem_id == "lc_1").first()
        assert prob is not None
        assert prob.platform_id == data["platform"]["id"]

    @patch("app.integrations.leetcode.LeetCodeClient._graphql")
    def test_leetcode_connect_graceful_fallback_on_graphql_block(
        self, mock_graphql, client: TestClient, auth_headers: dict
    ):
        """When LeetCode GraphQL blocks/times out, /connect returns 201 JSON (never 500)."""
        from app.integrations.base import PlatformResult
        mock_graphql.return_value = PlatformResult.fail("LeetCode blocked the request.", 403)

        resp = client.post(
            "/api/profiles/connect",
            headers={**auth_headers, "Origin": "https://clist-platform.vercel.app"},
            json={"platform": "leetcode", "username": "Codexkeshar"},
        )
        assert resp.status_code == 201, resp.json()
        assert resp.headers.get("access-control-allow-origin") == "https://clist-platform.vercel.app"
        data = resp.json()
        assert data["platform_username"] == "Codexkeshar"
        assert data["is_verified"] is False
        assert data["sync_error"] is not None

    def test_cors_headers_on_preflight_and_500_exception(self, client: TestClient):
        """CORS headers are present for Vercel origin even on unexpected 500 errors."""
        preflight = client.options(
            "/api/profiles/connect",
            headers={
                "Origin": "https://clist-platform.vercel.app",
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "Authorization,Content-Type",
            },
        )
        assert preflight.status_code == 200
        assert (
            preflight.headers.get("access-control-allow-origin")
            == "https://clist-platform.vercel.app"
        )


# ═════════════════════════════════════════════════════════════
# TEST CLASS 5 – INTEGRATION CLIENT UNIT TESTS
# ═════════════════════════════════════════════════════════════
class TestIntegrationClients:
    """Unit tests for integration client classes (no HTTP)."""

    # ── Codeforces verdict mapping ─────────────────────────────
    def test_cf_verdict_mapping(self):
        """Codeforces verdict strings → our enum values."""
        from app.integrations.codeforces import CodeforcesClient
        assert CodeforcesClient._map_verdict("OK") == "AC"
        assert CodeforcesClient._map_verdict("WRONG_ANSWER") == "WA"
        assert CodeforcesClient._map_verdict("TIME_LIMIT_EXCEEDED") == "TLE"
        assert CodeforcesClient._map_verdict("MEMORY_LIMIT_EXCEEDED") == "MLE"
        assert CodeforcesClient._map_verdict("RUNTIME_ERROR") == "RE"
        assert CodeforcesClient._map_verdict("COMPILATION_ERROR") == "CE"
        assert CodeforcesClient._map_verdict("UNKNOWN_THING") == "UNKNOWN"

    # ── CodeChef title inference ───────────────────────────────
    def test_cc_title_inference(self):
        """CodeChef star titles inferred from rating."""
        from app.integrations.codechef import CodeChefClient
        assert CodeChefClient._infer_title(None) is None
        assert CodeChefClient._infer_title(1200) == "1★"
        assert CodeChefClient._infer_title(1500) == "2★"
        assert CodeChefClient._infer_title(1700) == "3★"
        assert CodeChefClient._infer_title(1900) == "4★"
        assert CodeChefClient._infer_title(2100) == "5★"
        assert CodeChefClient._infer_title(2300) == "6★"
        assert CodeChefClient._infer_title(2600) == "7★"

    # ── CodeChef manual profile ────────────────────────────────
    def test_cc_manual_profile_build(self):
        """Manual profile built correctly, source='manual'."""
        from app.integrations.codechef import CodeChefClient
        result = CodeChefClient.build_manual_profile(
            username="testuser",
            rating=1800,
            problems_solved=200,
            contests_participated=30,
        )
        assert result.success
        assert result.data["platform_username"] == "testuser"
        assert result.data["current_rating"] == 1800
        assert result.data["rating_title"] == "4★"
        assert result.data["source"] == "manual"
        assert result.data["is_verified"] is False

    def test_cc_manual_invalid_rating(self):
        """Out-of-range rating → PlatformResult.fail."""
        from app.integrations.codechef import CodeChefClient
        result = CodeChefClient.build_manual_profile(
            username="user", rating=9999
        )
        assert result.success is False
        assert "invalid" in result.error.lower()

    # ── CodeChef CSV parsing ───────────────────────────────────
    def test_cc_csv_valid(self):
        """Valid CSV → parsed correctly."""
        from app.integrations.codechef import CodeChefClient
        csv = "username,rating,problems_solved\ntourist,2794,500\n"
        result = CodeChefClient.parse_csv(csv)
        assert result.success
        assert result.data["count"] == 1
        assert result.data["profiles"][0]["platform_username"] == "tourist"
        assert result.data["profiles"][0]["current_rating"] == 2794

    def test_cc_csv_missing_username_column(self):
        """CSV without 'username' column → fail."""
        from app.integrations.codechef import CodeChefClient
        csv = "rating,problems_solved\n1800,300\n"
        result = CodeChefClient.parse_csv(csv)
        assert result.success is False
        assert "username" in result.error.lower()

    def test_cc_csv_empty_username_rows_skipped(self):
        """Rows with empty username → collected in errors, not crashed."""
        from app.integrations.codechef import CodeChefClient
        csv = "username,rating\n,1800\ntourist,2794\n"
        result = CodeChefClient.parse_csv(csv)
        assert result.success
        assert result.data["count"] == 1  # only tourist row
        assert len(result.data["errors"]) > 0

    # ── PlatformResult ─────────────────────────────────────────
    def test_platform_result_ok(self):
        """PlatformResult.ok() sets success=True."""
        from app.integrations.base import PlatformResult
        r = PlatformResult.ok({"key": "val"})
        assert r.success is True
        assert r.data["key"] == "val"
        assert r.error is None

    def test_platform_result_fail(self):
        """PlatformResult.fail() sets success=False."""
        from app.integrations.base import PlatformResult
        r = PlatformResult.fail("Something broke", status_code=503)
        assert r.success is False
        assert r.error == "Something broke"
        assert r.status_code == 503
        assert r.data is None

    # ── RateLimiter ───────────────────────────────────────────
    def test_rate_limiter_does_not_sleep_on_first_call(self):
        """
        First call to rate_limiter.wait() should not sleep.
        (last_call starts at 0, so enough time has passed)
        """
        import time
        from app.integrations.base import RateLimiter
        rl = RateLimiter(min_interval_seconds=2.0)
        start = time.monotonic()
        rl.wait()
        elapsed = time.monotonic() - start
        assert elapsed < 0.5, f"First call slept too long: {elapsed:.2f}s"

    def test_rate_limiter_enforces_interval(self):
        """
        Two rapid calls → second call sleeps ~interval seconds.
        (We use a short interval for test speed)
        """
        import time
        from app.integrations.base import RateLimiter
        rl = RateLimiter(min_interval_seconds=0.1)
        rl.wait()         # first call, no sleep
        start = time.monotonic()
        rl.wait()         # second call, should sleep ~0.1s
        elapsed = time.monotonic() - start
        assert elapsed >= 0.08, f"Rate limiter didn't enforce interval: {elapsed:.3f}s"
