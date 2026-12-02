"""
utils/security.py – Password Hashing & JWT Utilities
======================================================
Yahan 2 kaam hote hain:

1. PASSWORD HASHING (bcrypt)
   -  Plain text password → hashed string (one-way)
   -  Verification: plain text ko hash se compare karo
   -  bcrypt automatically salt add karta hai (rainbow table attack se protection)

2. JWT TOKEN (JSON Web Token)
   -  Login ke baad ek token generate karo
   -  Token mein user_id store hota hai (encrypted + signed)
   -  Har protected request pe token verify karo

JWT Structure (3 parts, dot se separate):
  eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9    ← Header (algorithm info)
  .eyJ1c2VyX2lkIjoxLCJleHAiOjE3MDB9       ← Payload (user data + expiry)
  .SflKxwRJSMeKKF2QT4fwpMeJf36POk6yJV_adQssw5c  ← Signature (tamper-proof)

IMPORTANT: passlib 1.7.4 has a deprecation warning with newer bcrypt versions.
We suppress it with a workaround. The hashing itself is completely secure.
"""

import logging
import warnings
from datetime import datetime, timedelta, timezone
from typing import Optional

from jose import JWTError, jwt

from app.config import settings

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────────────────────
# PASSLIB + BCRYPT SETUP
# ─────────────────────────────────────────────────────────────
# passlib 1.7.4 shows DeprecationWarning with bcrypt >= 4.x
# We suppress the warning and use the working functionality.
# This is a known upstream issue: passlib is in maintenance mode.
# In production, consider switching to: pip install bcrypt directly.
with warnings.catch_warnings():
    warnings.filterwarnings("ignore", category=DeprecationWarning)
    try:
        from passlib.context import CryptContext
        pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
        _PASSLIB_AVAILABLE = True
    except Exception as e:
        logger.warning(f"passlib setup issue: {e}. Falling back to bcrypt directly.")
        _PASSLIB_AVAILABLE = False

# Fallback: use bcrypt directly if passlib fails
if not _PASSLIB_AVAILABLE:
    import bcrypt as _bcrypt

    class _DirectBcrypt:
        @staticmethod
        def hash(password: str) -> str:
            salt = _bcrypt.gensalt()
            return _bcrypt.hashpw(password.encode(), salt).decode()

        @staticmethod
        def verify(plain: str, hashed: str) -> bool:
            return _bcrypt.checkpw(plain.encode(), hashed.encode())

    pwd_context = _DirectBcrypt()


# ─────────────────────────────────────────────────────────────
# PASSWORD FUNCTIONS
# ─────────────────────────────────────────────────────────────
def hash_password(plain_password: str) -> str:
    """
    Plain text password ko bcrypt hash mein convert karo.

    Example:
      hash_password("SecurePass@123")
      → "$2b$12$KIXoNDkjF7rZ8TL3n9Ev3u5A..."

    Yeh IRREVERSIBLE hai:
      - Hash se original password recover NAHI ho sakta.
      - Sirf comparison ho sakta hai: check_password(plain, hash)

    bcrypt kya karta hai?
      1. Random salt generate karta hai (har baar alag)
      2. Password + salt ko hash karta hai (12 rounds by default)
      3. Result: $2b$12$<22-char-salt><31-char-hash>
    """
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", category=DeprecationWarning)
        if _PASSLIB_AVAILABLE:
            return pwd_context.hash(plain_password)
        else:
            return pwd_context.hash(plain_password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """
    Plain text password ko stored hash se compare karo.

    Example:
      verify_password("SecurePass@123", "$2b$12$KIX...")  → True
      verify_password("WrongPass",      "$2b$12$KIX...")  → False

    Why not just hash again and compare?
      - bcrypt ka salt har baar alag hota hai.
      - Same password ka hash kabhi same nahi hoga.
      - bcrypt internally salt extract karke comparison karta hai.
    """
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", category=DeprecationWarning)
        try:
            if _PASSLIB_AVAILABLE:
                return pwd_context.verify(plain_password, hashed_password)
            else:
                return pwd_context.verify(plain_password, hashed_password)
        except Exception:
            return False


# ─────────────────────────────────────────────────────────────
# JWT TOKEN FUNCTIONS
# ─────────────────────────────────────────────────────────────
def create_access_token(
    data: dict,
    expires_delta: Optional[timedelta] = None,
) -> str:
    """
    JWT access token banao.

    Parameters:
      data: Token mein store karna wala data, e.g. {"user_id": 1, "email": "..."}
      expires_delta: Custom expiry time. Default: settings se lo.

    Returns: Signed JWT string

    How it works:
      1. data ko copy karo
      2. expiry time add karo ("exp" claim)
      3. SECRET_KEY se sign karo (HS256 algorithm)
      4. Base64-encoded string return karo

    Example output:
      "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJ1c2VyX2lkIjoxLCJleHAiOjE3MDB9.xxx"
    """
    to_encode = data.copy()

    if expires_delta:
        expire = datetime.now(timezone.utc) + expires_delta
    else:
        expire = datetime.now(timezone.utc) + timedelta(
            minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES
        )

    # "exp" = standard JWT claim for expiration
    to_encode.update({"exp": expire})

    # Encode (sign) the token
    encoded_jwt = jwt.encode(
        to_encode,
        settings.SECRET_KEY,
        algorithm=settings.ALGORITHM,
    )
    return encoded_jwt


def decode_access_token(token: str) -> Optional[dict]:
    """
    JWT token decode aur verify karo.

    Returns:
      dict (payload) → token valid hai
      None           → token invalid / expired / tampered

    What jose checks automatically:
      ✅ Signature valid hai (SECRET_KEY se)
      ✅ Token expired nahi hai ("exp" claim)
      ✅ Algorithm correct hai (HS256)
    """
    try:
        payload = jwt.decode(
            token,
            settings.SECRET_KEY,
            algorithms=[settings.ALGORITHM],
        )
        return payload
    except JWTError as e:
        logger.debug(f"JWT decode failed: {e}")
        return None


def get_token_expiry_seconds() -> int:
    """Returns token expiry in seconds (for response body)."""
    return settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60
