"""
schemas/profile.py – Pydantic Schemas for Platform Profiles
=============================================================
Phase 4 schemas:

ProfileConnect      → POST /api/profiles/connect (input)
ProfileResponse     → GET  /api/profiles (output)
LeetCodeManual      → POST /api/profiles/connect (manual LC entry)
CodeChefManual      → POST /api/profiles/connect (manual CC entry)
CSVImportResponse   → POST /api/profiles/csv-import (output)
SyncResponse        → POST /api/profiles/{id}/sync (output)
"""

from datetime import datetime
from typing import Optional, List, Literal

from pydantic import BaseModel, Field, field_validator


# ─────────────────────────────────────────────────────────────
# PROFILE CONNECT – Input Schema
# ─────────────────────────────────────────────────────────────
class ProfileConnect(BaseModel):
    """
    POST /api/profiles/connect – connect a new platform profile.
    
    For Codeforces: username is verified via official API.
    For LeetCode:   optional auto-fetch or manual entry.
    For CodeChef:   manual entry (no API available).
    
    Example (Codeforces):
    {
        "platform": "codeforces",
        "username": "tourist"
    }
    
    Example (LeetCode manual):
    {
        "platform": "leetcode",
        "username": "lee215",
        "manual_data": {
            "problems_solved": 2500,
            "current_rating": 3200,
            "contests_participated": 150
        }
    }
    """
    platform: Literal["codeforces", "leetcode", "codechef"] = Field(
        ...,
        description="Platform slug: 'codeforces', 'leetcode', or 'codechef'",
    )
    username: str = Field(
        ...,
        min_length=2,
        max_length=100,
        description="Your username on that platform",
    )
    # Optional manual data for platforms without API
    manual_data: Optional["ManualProfileData"] = Field(
        default=None,
        description="Manual stats override (required for CodeChef, optional for LeetCode)",
    )

    @field_validator("username")
    @classmethod
    def clean_username(cls, v: str) -> str:
        return v.strip()

    @field_validator("platform")
    @classmethod
    def lowercase_platform(cls, v: str) -> str:
        return v.lower()


class ManualProfileData(BaseModel):
    """
    Manual profile data for platforms without API access.
    All fields optional – only provided fields are stored.
    Fields not provided → stored as NULL (not fabricated).
    """
    problems_solved: Optional[int] = Field(default=None, ge=0)
    current_rating: Optional[int] = Field(default=None, ge=0, le=5000)
    max_rating: Optional[int] = Field(default=None, ge=0, le=5000)
    rating_title: Optional[str] = Field(default=None, max_length=50)
    contests_participated: Optional[int] = Field(default=None, ge=0)
    global_rank: Optional[int] = Field(default=None, ge=1)
    country_rank: Optional[int] = Field(default=None, ge=1)
    country: Optional[str] = Field(default=None, max_length=100)


ProfileConnect.model_rebuild()  # Rebuild after forward ref


# ─────────────────────────────────────────────────────────────
# PROFILE RESPONSE – Output Schema (safe)
# ─────────────────────────────────────────────────────────────
class PlatformInfo(BaseModel):
    """Embedded platform info in profile response."""
    id: int
    name: str
    slug: str
    base_url: str
    supports_api: bool
    model_config = {"from_attributes": True}


class ProfileResponse(BaseModel):
    """
    Safe profile response returned to frontend.
    Includes nested platform info and sync status.
    """
    id: int
    platform_username: str
    profile_url: Optional[str]
    current_rating: Optional[int]
    max_rating: Optional[int]
    rating_title: Optional[str]
    global_rank: Optional[int]
    country_rank: Optional[int]
    problems_solved: int
    total_submissions: int
    acceptance_rate: Optional[str]
    contests_participated: int
    is_verified: bool
    sync_status: str
    sync_error: Optional[str]
    last_synced_at: Optional[datetime]
    created_at: datetime
    updated_at: datetime
    platform: PlatformInfo

    model_config = {"from_attributes": True}


# ─────────────────────────────────────────────────────────────
# SYNC RESPONSE – returned after a sync operation
# ─────────────────────────────────────────────────────────────
class SyncResponse(BaseModel):
    """Response from POST /api/profiles/{id}/sync"""
    profile_id: int
    platform: str
    status: str           # "success" | "failed" | "partial"
    submissions_fetched: int = 0
    ratings_fetched: int = 0
    message: str
    synced_at: datetime


# ─────────────────────────────────────────────────────────────
# CSV IMPORT RESPONSE
# ─────────────────────────────────────────────────────────────
class CSVImportResponse(BaseModel):
    """Response from POST /api/profiles/csv-import"""
    platform: str
    profiles_imported: int
    errors: List[str] = []
    message: str


class SubmissionCSVImportResponse(BaseModel):
    """Response from POST /api/profiles/import-csv (bulk submission import)"""
    imported: int
    message: str
