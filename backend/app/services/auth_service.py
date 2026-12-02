"""
services/auth_service.py – Authentication Business Logic
=========================================================
"Service layer" kya hota hai?
  - Route handler sirf HTTP request/response se deal karta hai.
  - Actual logic (DB query, hashing, token creation) service mein hoti hai.
  - Benefit: Same logic multiple places se use ho sakta hai.
  - Benefit: Testing easier hota hai (service test karo, HTTP test mat karo).

Is file mein:
  - register_user()     → Naya user banao
  - login_user()        → Credentials verify karo, token banao
  - get_user_by_id()    → ID se user dhundho
  - get_user_by_email() → Email se user dhundho
  - update_user()       → Profile update karo
"""

import logging
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from app.models.user import User
from app.schemas.user import (
    UserRegister,
    UserLogin,
    UserUpdate,
    ChangePasswordRequest,
    TokenResponse,
    UserResponse,
)
from app.utils.security import (
    hash_password,
    verify_password,
    create_access_token,
    get_token_expiry_seconds,
)

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────
# REGISTER USER
# ─────────────────────────────────────────────────────────────
def register_user(db: Session, payload: UserRegister) -> User:
    """
    Naya user register karo.

    Steps:
      1. Check if email already exists → 409 Conflict
      2. Check if username already exists → 409 Conflict
      3. Password hash karo (bcrypt)
      4. User DB mein save karo
      5. User object return karo (WITHOUT password_hash)

    Kyun email already exists check karte hain?
      - Database pe bhi UNIQUE constraint hai.
      - Lekin IntegrityError se zyada helpful error message dena chahte hain.
    """
    # Step 1: Email duplicate check
    existing_email = db.query(User).filter(User.email == payload.email).first()
    if existing_email:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists. Please log in.",
        )

    # Step 2: Username duplicate check
    existing_username = db.query(User).filter(
        User.username == payload.username
    ).first()
    if existing_username:
        # Auto-generate a unique username by appending a number
        base = payload.username
        counter = 1
        while db.query(User).filter(User.username == f"{base}{counter}").first():
            counter += 1
        payload.username = f"{base}{counter}"

    # Step 3: Hash the password
    # IMPORTANT: payload.password is plain text from the request.
    # We NEVER store this. We hash it immediately.
    hashed = hash_password(payload.password)

    # Step 4: Create User ORM object
    new_user = User(
        username=payload.username,
        email=payload.email,
        full_name=payload.full_name,
        password_hash=hashed,  # Store only the hash
        is_active=True,
        is_verified=False,  # Email verification can be added later
    )

    try:
        db.add(new_user)
        db.commit()
        db.refresh(new_user)  # Reload from DB to get auto-set fields (id, created_at)
        logger.info(f"New user registered: id={new_user.id} email={new_user.email}")
        return new_user

    except IntegrityError as e:
        db.rollback()
        logger.error(f"Registration IntegrityError: {e}")
        # This catches any DB-level duplicate constraint violations
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Registration failed. Email or username already in use.",
        )


# ─────────────────────────────────────────────────────────────
# LOGIN USER
# ─────────────────────────────────────────────────────────────
def login_user(db: Session, payload: UserLogin) -> TokenResponse:
    """
    User ko authenticate karo aur JWT token return karo.

    Steps:
      1. Email se user dhundho
      2. Password verify karo (bcrypt comparison)
      3. Active account check karo
      4. JWT token banao
      5. TokenResponse return karo

    Security Note:
      - "Invalid email or password" → intentionally vague error.
      - Specific errors like "email not found" help attackers enumerate users.
      - Always give the SAME error for wrong email AND wrong password.
    """
    # Generic error message (intentionally vague for security)
    auth_error = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid email or password.",
        headers={"WWW-Authenticate": "Bearer"},
    )

    # Step 1: Find user by email
    user = db.query(User).filter(User.email == payload.email).first()
    if not user:
        # Timing attack prevention: even if user not found, we still run verify_password
        # This prevents attackers from using response time to detect valid emails.
        verify_password("dummy_password", "$2b$12$dummy_hash_for_timing_safety_xxxx")
        raise auth_error

    # Step 2: Verify password
    if not verify_password(payload.password, user.password_hash):
        logger.warning(f"Failed login attempt for email={payload.email}")
        raise auth_error

    # Step 3: Check if account is active
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your account has been deactivated. Contact support.",
        )

    # Step 4: Create JWT token
    # Token payload (claims):
    #   user_id → so we can look up user on each request
    #   email   → for display / debugging
    # NOTE: Never put sensitive data (password, credit card) in JWT payload.
    # JWT is BASE64 encoded, not encrypted. Anyone can decode the payload.
    # Only the SIGNATURE is secure (verifies it wasn't tampered).
    token = create_access_token(
        data={"user_id": user.id, "email": user.email}
    )

    logger.info(f"User logged in: id={user.id} email={user.email}")

    # Step 5: Build and return response
    return TokenResponse(
        access_token=token,
        token_type="bearer",
        expires_in=get_token_expiry_seconds(),
        user=UserResponse.model_validate(user),
    )


# ─────────────────────────────────────────────────────────────
# GET USER BY ID
# ─────────────────────────────────────────────────────────────
def get_user_by_id(db: Session, user_id: int) -> Optional[User]:
    """Database se user ID ke through fetch karo."""
    return db.query(User).filter(User.id == user_id).first()


# ─────────────────────────────────────────────────────────────
# GET USER BY EMAIL
# ─────────────────────────────────────────────────────────────
def get_user_by_email(db: Session, email: str) -> Optional[User]:
    """Database se email ke through user fetch karo."""
    return db.query(User).filter(User.email == email).first()


# ─────────────────────────────────────────────────────────────
# UPDATE USER PROFILE
# ─────────────────────────────────────────────────────────────
def update_user_profile(
    db: Session,
    user: User,
    payload: UserUpdate,
) -> User:
    """
    User profile update karo.
    Only provided fields update honge (partial update).

    Example:
      payload = UserUpdate(full_name="New Name")
      Only full_name update hoga, baki fields same rahenge.
    """
    update_data = payload.model_dump(exclude_unset=True)

    # Username change pe duplicate check
    if "username" in update_data:
        existing = db.query(User).filter(
            User.username == update_data["username"],
            User.id != user.id,
        ).first()
        if existing:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This username is already taken.",
            )

    # Apply updates
    for field, value in update_data.items():
        setattr(user, field, value)

    db.commit()
    db.refresh(user)
    logger.info(f"Profile updated: user_id={user.id}")
    return user


# ─────────────────────────────────────────────────────────────
# CHANGE PASSWORD
# ─────────────────────────────────────────────────────────────
def change_user_password(
    db: Session,
    user: User,
    payload: ChangePasswordRequest,
) -> dict:
    """
    Verify current password and update to a new hashed password.
    """
    if not verify_password(payload.current_password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is incorrect.",
        )

    if payload.current_password == payload.new_password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="New password must be different from your current password.",
        )

    user.password_hash = hash_password(payload.new_password)
    db.commit()
    db.refresh(user)
    logger.info(f"Password changed: user_id={user.id}")
    return {"message": "Password updated successfully."}
