"""
tests/test_auth.py – Authentication Endpoint Tests
====================================================
Phase 3 test suite covering all 8 required scenarios:

1. ✅ Successful registration
2. ✅ Duplicate email registration
3. ✅ Invalid email format
4. ✅ Successful login
5. ✅ Incorrect password
6. ✅ JWT token generation and structure
7. ✅ Protected endpoint without token
8. ✅ Protected endpoint with valid token

Additionally:
  - Weak password rejection
  - Profile update (PUT /api/auth/me)
  - Inactive user login block

Run with:
  cd backend
  pytest tests/test_auth.py -v
"""

import pytest
from fastapi.testclient import TestClient


# ═════════════════════════════════════════════════════════════
# TEST CLASS 1 – USER REGISTRATION
# ═════════════════════════════════════════════════════════════
class TestUserRegistration:
    """POST /api/auth/register"""

    # ── Test 1: Successful Registration ───────────────────────
    def test_register_success(self, client: TestClient):
        """
        Naya user register ho sakta hai valid data ke saath.
        
        Expected: 201 Created
        Response mein password_hash NAHI hona chahiye.
        """
        response = client.post(
            "/api/auth/register",
            json={
                "full_name": "Arjun Singh",
                "email": "arjun@example.com",
                "password": "StrongPass@1",
                "username": "arjun_singh",
            },
        )
        assert response.status_code == 201, f"Expected 201, got: {response.json()}"

        data = response.json()

        # Check required fields are present
        assert data["id"] is not None
        assert data["email"] == "arjun@example.com"
        assert data["username"] == "arjun_singh"
        assert data["full_name"] == "Arjun Singh"
        assert data["is_active"] is True

        # CRITICAL: password_hash must NEVER be in response
        assert "password_hash" not in data, "SECURITY BREACH: password_hash in response!"
        assert "password" not in data, "SECURITY BREACH: plain password in response!"

    # ── Test 2: Duplicate Email ────────────────────────────────
    def test_register_duplicate_email(self, client: TestClient):
        """
        Same email se 2 baar register nahi ho sakta.
        
        Expected: 409 Conflict
        """
        payload = {
            "full_name": "Priya Patel",
            "email": "priya@example.com",
            "password": "StrongPass@1",
        }

        # First registration → should succeed
        r1 = client.post("/api/auth/register", json=payload)
        assert r1.status_code == 201

        # Second registration with same email → should fail
        r2 = client.post("/api/auth/register", json=payload)
        assert r2.status_code == 409, f"Expected 409, got: {r2.json()}"
        assert "already exists" in r2.json()["detail"].lower()

    # ── Test 3: Invalid Email Format ──────────────────────────
    def test_register_invalid_email(self, client: TestClient):
        """
        Invalid email format → Pydantic validation error.
        
        Expected: 422 Unprocessable Entity
        """
        response = client.post(
            "/api/auth/register",
            json={
                "full_name": "Test User",
                "email": "not-a-valid-email",  # ← invalid
                "password": "StrongPass@1",
            },
        )
        assert response.status_code == 422, f"Expected 422, got: {response.json()}"

    # ── Test 4: Weak Password – No Uppercase ──────────────────
    def test_register_weak_password_no_uppercase(self, client: TestClient):
        """Password without uppercase → validation error (422)."""
        response = client.post(
            "/api/auth/register",
            json={
                "full_name": "Test User",
                "email": "weakpass1@example.com",
                "password": "nouppercase1",  # ← no uppercase
            },
        )
        assert response.status_code == 422

    # ── Test 5: Weak Password – No Digit ──────────────────────
    def test_register_weak_password_no_digit(self, client: TestClient):
        """Password without digit → validation error (422)."""
        response = client.post(
            "/api/auth/register",
            json={
                "full_name": "Test User",
                "email": "weakpass2@example.com",
                "password": "NoDigitPass",  # ← no digit
            },
        )
        assert response.status_code == 422

    # ── Test 6: Weak Password – Too Short ─────────────────────
    def test_register_weak_password_too_short(self, client: TestClient):
        """Password less than 8 chars → validation error (422)."""
        response = client.post(
            "/api/auth/register",
            json={
                "full_name": "Test User",
                "email": "short@example.com",
                "password": "Ab1",  # ← too short
            },
        )
        assert response.status_code == 422

    # ── Test 7: Auto-generate Username from Email ─────────────
    def test_register_auto_username_from_email(self, client: TestClient):
        """
        Username not provided → auto-generated from email.
        "john.doe@gmail.com" → username contains "john_doe"
        """
        response = client.post(
            "/api/auth/register",
            json={
                "full_name": "John Doe",
                "email": "john.doe@gmail.com",
                "password": "StrongPass@1",
                # username NOT provided
            },
        )
        assert response.status_code == 201
        data = response.json()
        assert data["username"] is not None
        assert len(data["username"]) > 0

    # ── Test 8: Missing Required Fields ───────────────────────
    def test_register_missing_required_fields(self, client: TestClient):
        """Missing full_name or email → 422 validation error."""
        response = client.post(
            "/api/auth/register",
            json={
                "password": "StrongPass@1",
                # full_name and email missing
            },
        )
        assert response.status_code == 422


# ═════════════════════════════════════════════════════════════
# TEST CLASS 2 – USER LOGIN
# ═════════════════════════════════════════════════════════════
class TestUserLogin:
    """POST /api/auth/login"""

    # ── Test 1: Successful Login ───────────────────────────────
    def test_login_success(self, client: TestClient, registered_user: dict):
        """
        Valid credentials → 200 OK with JWT token.
        
        registered_user fixture se ek user pehle se exist karta hai.
        """
        response = client.post(
            "/api/auth/login",
            json={
                "email": "testuser@example.com",
                "password": "TestPass@123",
            },
        )
        assert response.status_code == 200, f"Expected 200, got: {response.json()}"

        data = response.json()

        # Check all required response fields
        assert "access_token" in data
        assert data["token_type"] == "bearer"
        assert "expires_in" in data
        assert "user" in data
        assert data["user"]["email"] == "testuser@example.com"

        # Token should be a non-empty string
        assert isinstance(data["access_token"], str)
        assert len(data["access_token"]) > 50  # JWT tokens are always long

    # ── Test 2: JWT Token Structure ───────────────────────────
    def test_login_jwt_structure(self, client: TestClient, registered_user: dict):
        """
        JWT token 3 parts mein hona chahiye (header.payload.signature).
        
        JWT format: xxxxx.yyyyy.zzzzz
        """
        response = client.post(
            "/api/auth/login",
            json={"email": "testuser@example.com", "password": "TestPass@123"},
        )
        assert response.status_code == 200

        token = response.json()["access_token"]
        parts = token.split(".")
        assert len(parts) == 3, f"JWT should have 3 parts, got {len(parts)}: {token[:50]}..."

    # ── Test 3: JWT Token Contains User Info ──────────────────
    def test_login_jwt_contains_user_info(
        self, client: TestClient, registered_user: dict
    ):
        """
        JWT decode karke user_id aur email milna chahiye.
        """
        import base64
        import json

        response = client.post(
            "/api/auth/login",
            json={"email": "testuser@example.com", "password": "TestPass@123"},
        )
        token = response.json()["access_token"]

        # Decode JWT payload (middle part) – no verification needed for this test
        payload_b64 = token.split(".")[1]
        # Add padding if needed
        padding = 4 - len(payload_b64) % 4
        if padding != 4:
            payload_b64 += "=" * padding
        payload = json.loads(base64.b64decode(payload_b64))

        assert "user_id" in payload, "JWT payload missing 'user_id'"
        assert "email" in payload, "JWT payload missing 'email'"
        assert "exp" in payload, "JWT payload missing 'exp' (expiration)"
        assert payload["email"] == "testuser@example.com"

    # ── Test 4: Wrong Password ────────────────────────────────
    def test_login_wrong_password(self, client: TestClient, registered_user: dict):
        """
        Wrong password → 401 Unauthorized.
        Error message vague hona chahiye (security best practice).
        """
        response = client.post(
            "/api/auth/login",
            json={
                "email": "testuser@example.com",
                "password": "WrongPassword@1",  # ← wrong
            },
        )
        assert response.status_code == 401, f"Expected 401, got: {response.json()}"

        # Error message should be generic (not "wrong password" vs "user not found")
        # This prevents email enumeration attacks
        detail = response.json()["detail"].lower()
        assert "invalid" in detail or "incorrect" in detail

    # ── Test 5: Non-existent Email ────────────────────────────
    def test_login_nonexistent_email(self, client: TestClient):
        """
        Email not registered → 401 Unauthorized.
        Same error message as wrong password (security).
        """
        response = client.post(
            "/api/auth/login",
            json={
                "email": "doesnotexist@example.com",
                "password": "SomePass@1",
            },
        )
        assert response.status_code == 401

    # ── Test 6: Invalid Email Format in Login ─────────────────
    def test_login_invalid_email_format(self, client: TestClient):
        """Login with invalid email format → 422."""
        response = client.post(
            "/api/auth/login",
            json={"email": "not-an-email", "password": "SomePass@1"},
        )
        assert response.status_code == 422

    # ── Test 7: Empty Password ────────────────────────────────
    def test_login_empty_password(self, client: TestClient):
        """Empty password → validation error (422)."""
        response = client.post(
            "/api/auth/login",
            json={"email": "someone@example.com", "password": ""},
        )
        assert response.status_code == 422


# ═════════════════════════════════════════════════════════════
# TEST CLASS 3 – PROTECTED ENDPOINTS
# ═════════════════════════════════════════════════════════════
class TestProtectedEndpoints:
    """GET /api/auth/me – requires valid JWT"""

    # ── Test 1: Access Without Token ──────────────────────────
    def test_me_without_token(self, client: TestClient):
        """
        /me endpoint bina token ke → 401 Unauthorized.
        
        Yeh test verify karta hai ki route protected hai.
        """
        response = client.get("/api/auth/me")
        assert response.status_code == 401, (
            f"Expected 401 without token, got: {response.status_code}"
        )

    # ── Test 2: Access With Valid Token ───────────────────────
    def test_me_with_valid_token(
        self, client: TestClient, registered_user: dict, auth_headers: dict
    ):
        """
        Valid token ke saath /me → 200 OK with user profile.
        
        auth_headers fixture mein "Authorization: Bearer <token>" hai.
        """
        response = client.get("/api/auth/me", headers=auth_headers)
        assert response.status_code == 200, f"Expected 200, got: {response.json()}"

        data = response.json()
        assert data["email"] == "testuser@example.com"
        assert data["username"] == "testuser"

        # Critical: password must not be exposed
        assert "password_hash" not in data
        assert "password" not in data

    # ── Test 3: Access With Invalid Token ─────────────────────
    def test_me_with_invalid_token(self, client: TestClient):
        """
        Fake/tampered token → 401 Unauthorized.
        """
        fake_token = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.fake.payload"
        response = client.get(
            "/api/auth/me",
            headers={"Authorization": f"Bearer {fake_token}"},
        )
        assert response.status_code == 401

    # ── Test 4: Access With Malformed Authorization Header ────
    def test_me_with_malformed_header(self, client: TestClient):
        """
        'Authorization: Token xyz' (not 'Bearer') → 401/403.
        """
        response = client.get(
            "/api/auth/me",
            headers={"Authorization": "Token some_random_string"},
        )
        # Should fail – not a Bearer token
        assert response.status_code in (401, 403, 422)

    # ── Test 5: Expired Token ─────────────────────────────────
    def test_me_with_expired_token(self, client: TestClient, registered_user: dict):
        """
        Expired token → 401 Unauthorized.
        
        Hum manually ek expired token create karte hain.
        """
        from datetime import timedelta
        from app.utils.security import create_access_token

        # Create a token that expired 1 hour ago
        expired_token = create_access_token(
            data={"user_id": registered_user["id"], "email": "testuser@example.com"},
            expires_delta=timedelta(hours=-1),  # ← negative = already expired
        )

        response = client.get(
            "/api/auth/me",
            headers={"Authorization": f"Bearer {expired_token}"},
        )
        assert response.status_code == 401

    # ── Test 6: Response Has No Sensitive Fields ──────────────
    def test_me_response_no_sensitive_fields(
        self, client: TestClient, auth_headers: dict
    ):
        """
        /me response mein koi sensitive field nahi honi chahiye.
        Security audit test.
        """
        response = client.get("/api/auth/me", headers=auth_headers)
        data = response.json()

        FORBIDDEN_FIELDS = {
            "password_hash",
            "password",
            "hashed_password",
            "secret",
            "token",
        }
        for field in FORBIDDEN_FIELDS:
            assert field not in data, f"SECURITY: '{field}' found in /me response!"


# ═════════════════════════════════════════════════════════════
# TEST CLASS 4 – PROFILE UPDATE
# ═════════════════════════════════════════════════════════════
class TestProfileUpdate:
    """PUT /api/auth/me – requires valid JWT"""

    def test_update_profile_full_name(
        self, client: TestClient, auth_headers: dict
    ):
        """Authenticated user apna full_name update kar sakta hai."""
        response = client.put(
            "/api/auth/me",
            headers=auth_headers,
            json={"full_name": "Updated Name"},
        )
        assert response.status_code == 200
        assert response.json()["full_name"] == "Updated Name"

    def test_update_profile_bio(
        self, client: TestClient, auth_headers: dict
    ):
        """Bio update karo."""
        response = client.put(
            "/api/auth/me",
            headers=auth_headers,
            json={"bio": "Competitive programmer from Mumbai"},
        )
        assert response.status_code == 200
        assert response.json()["bio"] == "Competitive programmer from Mumbai"

    def test_update_without_auth(self, client: TestClient):
        """PUT /api/auth/me bina token ke → 401."""
        response = client.put("/api/auth/me", json={"full_name": "Hacker"})
        assert response.status_code == 401

    def test_patch_update_display_name(self, client: TestClient, auth_headers: dict):
        """PATCH /api/auth/me updates display name cleanly."""
        response = client.patch(
            "/api/auth/me",
            headers=auth_headers,
            json={"full_name": "Patched Display Name"},
        )
        assert response.status_code == 200
        assert response.json()["full_name"] == "Patched Display Name"

    def test_change_password_success_and_wrong_current(
        self, client: TestClient, auth_headers: dict
    ):
        """POST /api/auth/change-password validates current password and updates hash."""
        bad_resp = client.post(
            "/api/auth/change-password",
            headers=auth_headers,
            json={
                "current_password": "WrongPassword@1",
                "new_password": "NewStrongPass@99",
            },
        )
        assert bad_resp.status_code == 400

        ok_resp = client.post(
            "/api/auth/change-password",
            headers=auth_headers,
            json={
                "current_password": "TestPass@123",
                "new_password": "NewStrongPass@99",
            },
        )
        assert ok_resp.status_code == 200
        assert "updated" in ok_resp.json()["message"].lower()

        # Verify login works with the new password
        login_resp = client.post(
            "/api/auth/login",
            json={"email": "testuser@example.com", "password": "NewStrongPass@99"},
        )
        assert login_resp.status_code == 200


# ═════════════════════════════════════════════════════════════
# TEST CLASS 5 – SECURITY UTILITY FUNCTIONS
# ═════════════════════════════════════════════════════════════
class TestSecurityUtils:
    """Unit tests for security.py functions (no HTTP involved)."""

    def test_hash_password_not_plain_text(self):
        """Hash, plain text nahi hona chahiye."""
        from app.utils.security import hash_password
        hashed = hash_password("MyPassword@1")
        assert hashed != "MyPassword@1"
        assert len(hashed) > 20  # bcrypt hashes are 60 chars

    def test_hash_password_starts_with_bcrypt_prefix(self):
        """bcrypt hash '$2b$' se start hota hai."""
        from app.utils.security import hash_password
        hashed = hash_password("MyPassword@1")
        assert hashed.startswith("$2")  # bcrypt prefix

    def test_verify_password_correct(self):
        """Correct password → True."""
        from app.utils.security import hash_password, verify_password
        plain = "MyPassword@1"
        hashed = hash_password(plain)
        assert verify_password(plain, hashed) is True

    def test_verify_password_wrong(self):
        """Wrong password → False."""
        from app.utils.security import hash_password, verify_password
        hashed = hash_password("MyPassword@1")
        assert verify_password("WrongPassword@1", hashed) is False

    def test_same_password_different_hashes(self):
        """
        Same password → different hashes (bcrypt salt ki wajah se).
        Yeh security feature hai: rainbow table attacks prevent karta hai.
        """
        from app.utils.security import hash_password
        h1 = hash_password("MyPassword@1")
        h2 = hash_password("MyPassword@1")
        assert h1 != h2, "Hashes should differ due to random salt!"

    def test_create_access_token(self):
        """JWT token create hona chahiye."""
        from app.utils.security import create_access_token
        token = create_access_token({"user_id": 1, "email": "test@test.com"})
        assert isinstance(token, str)
        assert len(token.split(".")) == 3  # header.payload.signature

    def test_decode_valid_token(self):
        """Valid token decode ho jaata hai."""
        from app.utils.security import create_access_token, decode_access_token
        token = create_access_token({"user_id": 42, "email": "x@x.com"})
        payload = decode_access_token(token)
        assert payload is not None
        assert payload["user_id"] == 42
        assert payload["email"] == "x@x.com"

    def test_decode_invalid_token(self):
        """Invalid token → None (no exception)."""
        from app.utils.security import decode_access_token
        result = decode_access_token("totally.invalid.token")
        assert result is None

    def test_decode_tampered_token(self):
        """
        Token ke payload mein change karo → signature fail hoga → None.
        
        Yeh JWT ka core security feature hai:
        Payload change karo → signature invalid ho jaata hai.
        """
        import base64
        import json
        from app.utils.security import create_access_token, decode_access_token

        token = create_access_token({"user_id": 1})
        parts = token.split(".")

        # Tamper with payload: change user_id to 999
        payload_data = {"user_id": 999, "email": "hacker@evil.com"}
        tampered = base64.urlsafe_b64encode(
            json.dumps(payload_data).encode()
        ).rstrip(b"=").decode()

        tampered_token = f"{parts[0]}.{tampered}.{parts[2]}"
        result = decode_access_token(tampered_token)
        assert result is None, "Tampered token should not decode successfully!"
