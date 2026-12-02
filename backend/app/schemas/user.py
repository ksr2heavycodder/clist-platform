"""
schemas/user.py – Pydantic Schemas for User & Authentication
=============================================================
Pydantic Schema kya hota hai?
  - Yeh data ka "blueprint" hai.
  - Jab frontend request bhejta hai, Pydantic check karta hai:
    * Kya saare required fields hain?
    * Kya email valid format mein hai?
    * Kya password minimum length ka hai?
  - Galat data aaye toh automatic 422 error return hota hai.

IMPORTANT Security Rule:
  - UserResponse mein kabhi bhi 'password_hash' field nahi hogi.
  - SQLAlchemy model ke saare fields automatically expose nahi hote.
  - Sirf woh fields return honge jo schema mein define hain.

Schemas breakdown:
  UserRegister  → POST /api/auth/register (input)
  UserLogin     → POST /api/auth/login (input)
  UserResponse  → Kisi bhi endpoint ka user output (safe, no password)
  TokenResponse → POST /api/auth/login (output: JWT token)
  TokenData     → JWT payload (internal use only)
"""

import re
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator


# ─────────────────────────────────────────────────────────────
# HELPER – Username generator from email
# ─────────────────────────────────────────────────────────────
def _email_to_username(email: str) -> str:
    """
    'john.doe@gmail.com' → 'john_doe'
    Used as a default username when user doesn't provide one.
    """
    local = email.split("@")[0]
    # Replace special chars with underscore
    username = re.sub(r"[^a-zA-Z0-9_]", "_", local)
    return username[:50].lower()


# ─────────────────────────────────────────────────────────────
# REGISTRATION SCHEMA
# ─────────────────────────────────────────────────────────────
class UserRegister(BaseModel):
    """
    POST /api/auth/register – request body schema.

    Example JSON:
    {
        "full_name": "Rahul Sharma",
        "email": "rahul@example.com",
        "password": "SecurePass@123",
        "username": "rahul_sharma"   ← optional
    }
    """
    full_name: str = Field(
        ...,
        min_length=2,
        max_length=100,
        examples=["Rahul Sharma"],
        description="Your full display name",
    )
    email: EmailStr = Field(
        ...,
        examples=["rahul@example.com"],
        description="Valid email address (used for login)",
    )
    password: str = Field(
        ...,
        min_length=8,
        max_length=128,
        examples=["SecurePass@123"],
        description="Password: min 8 chars, must have uppercase, lowercase, digit",
    )
    username: Optional[str] = Field(
        default=None,
        min_length=3,
        max_length=50,
        pattern=r"^[a-zA-Z0-9_]+$",
        examples=["rahul_sharma"],
        description="Optional. Auto-generated from email if not provided.",
    )

    @field_validator("password")
    @classmethod
    def validate_password_strength(cls, v: str) -> str:
        """
        Password strength check.
        
        Rules:
          ✅ At least 8 characters
          ✅ At least one uppercase letter (A-Z)
          ✅ At least one lowercase letter (a-z)
          ✅ At least one digit (0-9)
        
        Why these rules?
          - Weak passwords like "password" are in every hacker's dictionary.
          - These rules drastically increase guessing difficulty.
        """
        if not re.search(r"[A-Z]", v):
            raise ValueError("Password must contain at least one uppercase letter")
        if not re.search(r"[a-z]", v):
            raise ValueError("Password must contain at least one lowercase letter")
        if not re.search(r"\d", v):
            raise ValueError("Password must contain at least one digit")
        return v

    @field_validator("username")
    @classmethod
    def validate_username(cls, v: Optional[str]) -> Optional[str]:
        """Lowercase username, strip whitespace."""
        if v is not None:
            return v.strip().lower()
        return v

    @model_validator(mode="after")
    def set_username_from_email(self) -> "UserRegister":
        """If username not provided, auto-generate from email."""
        if not self.username:
            self.username = _email_to_username(self.email)
        return self


# ─────────────────────────────────────────────────────────────
# LOGIN SCHEMA
# ─────────────────────────────────────────────────────────────
class UserLogin(BaseModel):
    """
    POST /api/auth/login – request body schema.

    Example JSON:
    {
        "email": "rahul@example.com",
        "password": "SecurePass@123"
    }
    """
    email: EmailStr = Field(..., examples=["rahul@example.com"])
    password: str = Field(..., min_length=1, examples=["SecurePass@123"])


# ─────────────────────────────────────────────────────────────
# USER RESPONSE SCHEMA (safe – no password)
# ─────────────────────────────────────────────────────────────
class UserResponse(BaseModel):
    """
    Safe user object returned to the frontend.
    
    NOTICE: password_hash is NOT here. It will NEVER be returned.
    
    model_config = ConfigDict(from_attributes=True) → allows converting
    SQLAlchemy User ORM object directly to this schema.
    
    Without this: UserResponse(id=user.id, email=user.email, ...)
    With this:    UserResponse.model_validate(user)   ← much cleaner!
    """
    id: int
    username: str
    email: str
    full_name: Optional[str] = None
    avatar_url: Optional[str] = None
    bio: Optional[str] = None
    is_active: bool
    is_verified: bool
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


# ─────────────────────────────────────────────────────────────
# TOKEN RESPONSE SCHEMA
# ─────────────────────────────────────────────────────────────
class TokenResponse(BaseModel):
    """
    POST /api/auth/login – response body schema.

    Example response:
    {
        "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
        "token_type": "bearer",
        "user": { ...UserResponse... }
    }
    
    Frontend is localStorage mein access_token store karega.
    Phir har protected request ke saath Header mein dega:
      Authorization: Bearer eyJhbGciOiJIUzI1N...
    """
    access_token: str
    token_type: str = "bearer"
    expires_in: int  # seconds
    user: UserResponse


# ─────────────────────────────────────────────────────────────
# TOKEN DATA (internal – JWT payload structure)
# ─────────────────────────────────────────────────────────────
class TokenData(BaseModel):
    """
    JWT token ke andar stored data (payload/claims).
    
    JWT structure:
      Header.Payload.Signature
      
    Payload mein hum user_id store karte hain.
    Server token decode karke user_id nikalata hai,
    phir database se user dhundhta hai.
    """
    user_id: Optional[int] = None
    email: Optional[str] = None


# ─────────────────────────────────────────────────────────────
# USER UPDATE SCHEMA
# ─────────────────────────────────────────────────────────────
class UserUpdate(BaseModel):
    """
    PUT /api/auth/me – update profile (Phase 3 bonus endpoint).
    All fields optional → user sirf jo chahiye woh update kare.
    """
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=100)
    bio: Optional[str] = Field(default=None, max_length=500)
    avatar_url: Optional[str] = Field(default=None, max_length=1000)
    username: Optional[str] = Field(
        default=None,
        min_length=3,
        max_length=50,
        pattern=r"^[a-zA-Z0-9_]+$",
    )


# ─────────────────────────────────────────────────────────────
# CHANGE PASSWORD SCHEMA
# ─────────────────────────────────────────────────────────────
class ChangePasswordRequest(BaseModel):
    """POST /api/auth/change-password request body."""
    current_password: str = Field(..., min_length=1, description="Current password")
    new_password: str = Field(
        ...,
        min_length=8,
        max_length=128,
        description="New password: min 8 chars, must have uppercase, lowercase, digit",
    )

    @field_validator("new_password")
    @classmethod
    def validate_new_password_strength(cls, v: str) -> str:
        if not re.search(r"[A-Z]", v):
            raise ValueError("New password must contain at least one uppercase letter")
        if not re.search(r"[a-z]", v):
            raise ValueError("New password must contain at least one lowercase letter")
        if not re.search(r"\d", v):
            raise ValueError("New password must contain at least one digit")
        return v


class MessageResponse(BaseModel):
    """Generic message response schema."""
    message: str
