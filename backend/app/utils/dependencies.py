"""
utils/dependencies.py – FastAPI Reusable Dependencies
======================================================
FastAPI mein "Dependency Injection" kya hota hai?
  - Ek function jo automatically run hota hai BEFORE route handler.
  - Route handler ko automatically data/objects inject karta hai.
  - Code reuse ke liye perfect hai.

Yahan hum 2 key dependencies banate hain:

1. get_current_user()
   → JWT token header se nikalata hai
   → Token verify karta hai
   → Database se user fetch karta hai
   → Route handler ko User object deta hai

2. get_current_active_user()
   → get_current_user() ke upar built
   → Additional check: is user.is_active True hai?
   → Suspended accounts ko block karta hai

Usage in routes:
  @router.get("/protected")
  def protected_route(current_user: User = Depends(get_current_active_user)):
      return {"user": current_user.username}
"""

import logging
from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.user import User
from app.utils.security import decode_access_token

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────────────────────
# HTTP BEARER SCHEME
# ─────────────────────────────────────────────────────────────
# HTTPBearer automatically extracts token from:
# Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...
#
# auto_error=False → We handle missing token ourselves
# (gives better error messages than default)
bearer_scheme = HTTPBearer(auto_error=False)

# ─────────────────────────────────────────────────────────────
# CREDENTIALS EXCEPTION (reusable)
# ─────────────────────────────────────────────────────────────
# 401 Unauthorized – token missing / invalid / expired
# WWW-Authenticate header tells browser/client "send Bearer token"
credentials_exception = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="Could not validate credentials. Please log in again.",
    headers={"WWW-Authenticate": "Bearer"},
)


# ─────────────────────────────────────────────────────────────
# DEPENDENCY 1 – Get Current User from JWT
# ─────────────────────────────────────────────────────────────
def get_current_user(
    credentials: Annotated[
        HTTPAuthorizationCredentials | None,
        Depends(bearer_scheme),
    ],
    db: Session = Depends(get_db),
) -> User:
    """
    JWT token se current user dhundho.

    Flow:
      1. Authorization header se token lo
      2. Token decode karo (jose library)
      3. Payload se user_id nikalao
      4. DB se user fetch karo
      5. User object return karo

    If anything fails → 401 Unauthorized
    """
    # Step 1: Check token is present
    if credentials is None:
        logger.warning("Request received without Authorization header")
        raise credentials_exception

    token = credentials.credentials

    # Step 2: Decode and verify JWT
    payload = decode_access_token(token)
    if payload is None:
        logger.warning("Invalid or expired JWT token received")
        raise credentials_exception

    # Step 3: Extract user_id from payload
    user_id: int | None = payload.get("user_id")
    if user_id is None:
        logger.warning("JWT payload missing 'user_id' claim")
        raise credentials_exception

    # Step 4: Fetch user from database
    user = db.query(User).filter(User.id == user_id).first()
    if user is None:
        logger.warning(f"User id={user_id} from JWT not found in database")
        raise credentials_exception

    return user


# ─────────────────────────────────────────────────────────────
# DEPENDENCY 2 – Get Current Active User
# ─────────────────────────────────────────────────────────────
def get_current_active_user(
    current_user: Annotated[User, Depends(get_current_user)],
) -> User:
    """
    get_current_user() ke upar ek extra check:
    Is the account active (not suspended)?

    If user.is_active is False → 403 Forbidden
    (Account deactivated by admin or self)
    """
    if not current_user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your account has been deactivated. Contact support.",
        )
    return current_user


# ─────────────────────────────────────────────────────────────
# TYPE ALIASES (for cleaner route signatures)
# ─────────────────────────────────────────────────────────────
# Instead of:
#   def my_route(user: User = Depends(get_current_active_user)):
# Write:
#   def my_route(user: CurrentUser):
CurrentUser = Annotated[User, Depends(get_current_active_user)]
