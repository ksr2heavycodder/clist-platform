"""
routes/auth.py – Authentication Route Handlers
===============================================
Yahan FastAPI route handlers hain.

Route handler ka kaam:
  1. HTTP request receive karo
  2. Input validate karo (Pydantic automatically karta hai)
  3. Service function call karo (actual logic wahan hai)
  4. HTTP response return karo

Endpoints:
  POST /api/auth/register → register_user()
  POST /api/auth/login    → login_user()
  GET  /api/auth/me       → get_current_active_user() (protected)
  PUT  /api/auth/me       → update_user_profile() (protected)

Tags=["Authentication"] → Swagger UI mein group hoga
"""

import logging

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas.user import (
    UserRegister,
    UserLogin,
    UserResponse,
    TokenResponse,
    UserUpdate,
    ChangePasswordRequest,
    MessageResponse,
)
from app.services.auth_service import (
    register_user,
    login_user,
    update_user_profile,
    change_user_password,
)
from app.utils.dependencies import CurrentUser

logger = logging.getLogger(__name__)

# APIRouter – is module ke saare routes is router mein hain
# prefix="/api/auth" → main.py mein set hota hai
router = APIRouter()


# ─────────────────────────────────────────────────────────────
# POST /api/auth/register
# ─────────────────────────────────────────────────────────────
@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new user",
    description=(
        "Create a new CList account. "
        "Returns the created user profile (without password). "
        "Use POST /api/auth/login to get a JWT token."
    ),
)
def register(
    payload: UserRegister,
    db: Session = Depends(get_db),
):
    """
    POST /api/auth/register

    Request body:
    ```json
    {
        "full_name": "Rahul Sharma",
        "email": "rahul@example.com",
        "password": "SecurePass@123",
        "username": "rahul_sharma"
    }
    ```

    Response (201 Created):
    ```json
    {
        "id": 1,
        "username": "rahul_sharma",
        "email": "rahul@example.com",
        "full_name": "Rahul Sharma",
        "is_active": true,
        ...
    }
    ```
    """
    user = register_user(db=db, payload=payload)
    # model_validate → SQLAlchemy User object ko UserResponse schema mein convert karo
    return UserResponse.model_validate(user)


# ─────────────────────────────────────────────────────────────
# POST /api/auth/login
# ─────────────────────────────────────────────────────────────
@router.post(
    "/login",
    response_model=TokenResponse,
    status_code=status.HTTP_200_OK,
    summary="Login and get JWT token",
    description=(
        "Authenticate with email and password. "
        "Returns a JWT access token to use in protected endpoints. "
        "Add to headers: Authorization: Bearer <token>"
    ),
)
def login(
    payload: UserLogin,
    db: Session = Depends(get_db),
):
    """
    POST /api/auth/login

    Request body:
    ```json
    {
        "email": "rahul@example.com",
        "password": "SecurePass@123"
    }
    ```

    Response (200 OK):
    ```json
    {
        "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
        "token_type": "bearer",
        "expires_in": 3600,
        "user": { ...profile... }
    }
    ```
    """
    return login_user(db=db, payload=payload)


# ─────────────────────────────────────────────────────────────
# GET /api/auth/me – PROTECTED
# ─────────────────────────────────────────────────────────────
@router.get(
    "/me",
    response_model=UserResponse,
    status_code=status.HTTP_200_OK,
    summary="Get current user profile",
    description=(
        "Returns the profile of the currently authenticated user. "
        "Requires: Authorization: Bearer <token> header."
    ),
)
def get_me(current_user: CurrentUser):
    """
    GET /api/auth/me

    Headers required:
      Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...

    Response (200 OK):
    ```json
    {
        "id": 1,
        "username": "rahul_sharma",
        "email": "rahul@example.com",
        "full_name": "Rahul Sharma",
        "is_active": true,
        "is_verified": false,
        "created_at": "2024-01-15T10:30:00",
        ...
    }
    ```

    Error (401 Unauthorized) if no/invalid token:
    ```json
    {"detail": "Could not validate credentials. Please log in again."}
    ```
    """
    return UserResponse.model_validate(current_user)


# ─────────────────────────────────────────────────────────────
# PUT /api/auth/me – PROTECTED (profile update)
# ─────────────────────────────────────────────────────────────
@router.put(
    "/me",
    response_model=UserResponse,
    status_code=status.HTTP_200_OK,
    summary="Update current user profile",
    description="Update your profile fields. All fields are optional.",
)
@router.patch(
    "/me",
    response_model=UserResponse,
    status_code=status.HTTP_200_OK,
    summary="Partially update current user profile",
    description="Update your display name, username, bio, or avatar URL.",
)
def update_me(
    payload: UserUpdate,
    current_user: CurrentUser,
    db: Session = Depends(get_db),
):
    """
    PUT / PATCH /api/auth/me

    Request body (all optional):
    ```json
    {
        "full_name": "Rahul Kumar Sharma",
        "bio": "Competitive programmer from Delhi",
        "username": "rahul_cp"
    }
    ```
    """
    updated_user = update_user_profile(db=db, user=current_user, payload=payload)
    return UserResponse.model_validate(updated_user)


# ─────────────────────────────────────────────────────────────
# POST /api/auth/change-password – PROTECTED
# ─────────────────────────────────────────────────────────────
@router.post(
    "/change-password",
    response_model=MessageResponse,
    status_code=status.HTTP_200_OK,
    summary="Change current user password",
    description="Verifies current_password and updates to a new strong password.",
)
def change_password(
    payload: ChangePasswordRequest,
    current_user: CurrentUser,
    db: Session = Depends(get_db),
):
    """POST /api/auth/change-password"""
    return change_user_password(db=db, user=current_user, payload=payload)
