"""
routes/profiles.py – Platform Profile Route Handlers
======================================================
Phase 4 endpoints:

  POST   /api/profiles/connect          → Connect a platform profile
  GET    /api/profiles                  → List all connected profiles
  GET    /api/profiles/{id}             → Get single profile
  DELETE /api/profiles/{id}             → Disconnect a profile
  POST   /api/profiles/{id}/sync        → Re-sync profile data from platform
  POST   /api/profiles/csv-import       → CSV import for CodeChef

Saare endpoints JWT authentication require karte hain.
(CurrentUser dependency se automatically enforce hota hai)

Flow:
  HTTP Request
      ↓ Pydantic validates input
  Route Handler (thin)
      ↓ calls service function
  Service Layer (business logic)
      ↓ calls integration client
  Platform API / Manual Data
      ↓ normalized data
  SQLAlchemy ORM → MySQL
      ↓
  Pydantic Response Schema
      ↓
  HTTP Response
"""

import logging
from typing import List

from fastapi import APIRouter, Depends, HTTPException, Request, UploadFile, File, status
from fastapi.responses import PlainTextResponse
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas.profile import (
    ProfileConnect,
    ProfileResponse,
    SyncResponse,
    CSVImportResponse,
    SubmissionCSVImportResponse,
)
from app.services.profile_service import (
    connect_profile,
    get_user_profiles,
    delete_profile,
    sync_profile,
    import_submissions_csv,
    SUBMISSION_CSV_TEMPLATE,
)
from app.integrations.codechef import cc_client
from app.models.coding_profile import CodingProfile
from app.models.platform import Platform
from app.utils.dependencies import CurrentUser

logger = logging.getLogger(__name__)

router = APIRouter()

# Maximum CSV file size: 1 MB
MAX_CSV_SIZE_BYTES = 1 * 1024 * 1024


# ─────────────────────────────────────────────────────────────
# POST /api/profiles/connect
# ─────────────────────────────────────────────────────────────
@router.post(
    "/connect",
    response_model=ProfileResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Connect a coding platform profile",
    description=(
        "Link your Codeforces, LeetCode, or CodeChef profile. "
        "Codeforces username is verified via official API. "
        "LeetCode attempts auto-fetch (unofficial GraphQL); falls back to manual. "
        "CodeChef requires manual entry (no public API)."
    ),
)
def connect(
    payload: ProfileConnect,
    current_user: CurrentUser,
    db: Session = Depends(get_db),
):
    """
    POST /api/profiles/connect

    Codeforces example:
    ```json
    {
        "platform": "codeforces",
        "username": "tourist"
    }
    ```

    LeetCode manual example:
    ```json
    {
        "platform": "leetcode",
        "username": "lee215",
        "manual_data": {
            "problems_solved": 2500,
            "current_rating": 3200,
            "contests_participated": 150
        }
    }
    ```

    CodeChef manual example:
    ```json
    {
        "platform": "codechef",
        "username": "gennady",
        "manual_data": {
            "current_rating": 2794,
            "max_rating": 2794,
            "problems_solved": 500,
            "contests_participated": 100
        }
    }
    ```
    """
    profile = connect_profile(db=db, user=current_user, payload=payload)
    return ProfileResponse.model_validate(profile)


# ─────────────────────────────────────────────────────────────
# GET /api/profiles
# ─────────────────────────────────────────────────────────────
@router.get(
    "",
    response_model=List[ProfileResponse],
    status_code=status.HTTP_200_OK,
    summary="List all connected profiles",
    description="Returns all platform profiles connected by the current user.",
)
def list_profiles(
    current_user: CurrentUser,
    db: Session = Depends(get_db),
):
    """
    GET /api/profiles

    Returns list of all connected profiles:
    ```json
    [
        {
            "id": 1,
            "platform_username": "tourist",
            "current_rating": 3850,
            "platform": {"name": "Codeforces", "slug": "codeforces"},
            ...
        }
    ]
    ```
    """
    profiles = get_user_profiles(db=db, user=current_user)
    return [ProfileResponse.model_validate(p) for p in profiles]


# ─────────────────────────────────────────────────────────────
# GET /api/profiles/import-csv/template
# ─────────────────────────────────────────────────────────────
@router.get(
    "/import-csv/template",
    response_class=PlainTextResponse,
    status_code=status.HTTP_200_OK,
    summary="Download sample submission CSV template",
    description=(
        "Returns a sample CSV file with header "
        "'platform,title,tags,difficulty,verdict,date' for bulk submission import."
    ),
)
def download_submission_csv_template():
    """GET /api/profiles/import-csv/template – downloadable sample CSV."""
    return PlainTextResponse(
        content=SUBMISSION_CSV_TEMPLATE,
        media_type="text/csv",
        headers={
            "Content-Disposition": 'attachment; filename="clist_submissions_template.csv"'
        },
    )


# ─────────────────────────────────────────────────────────────
# POST /api/profiles/import-csv
# ─────────────────────────────────────────────────────────────
@router.post(
    "/import-csv",
    response_model=SubmissionCSVImportResponse,
    status_code=status.HTTP_200_OK,
    summary="Bulk import coding submissions from CSV",
    description=(
        "Accepts either a multipart CSV file upload ('file'), a form field ('csv_text'), "
        "or JSON body {'csv_text': '...'} in format: platform,title,tags,difficulty,verdict,date."
    ),
)
async def import_csv_submissions(
    request: Request,
    current_user: CurrentUser,
    db: Session = Depends(get_db),
):
    """
    POST /api/profiles/import-csv

    Accepts:
      - multipart/form-data with 'file' (UploadFile) or 'csv_text'
      - application/json with {"csv_text": "..."}
      - text/csv or text/plain raw body

    Returns:
      {"imported": int, "message": str}
    """
    content_type = (request.headers.get("content-type") or "").lower()
    csv_text = ""

    if "multipart/form-data" in content_type or "application/x-www-form-urlencoded" in content_type:
        form = await request.form()
        upload = form.get("file")
        if upload is not None and hasattr(upload, "read"):
            content_bytes = await upload.read(MAX_CSV_SIZE_BYTES + 1)
            if len(content_bytes) > MAX_CSV_SIZE_BYTES:
                raise HTTPException(
                    status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                    detail=f"File too large. Maximum size: {MAX_CSV_SIZE_BYTES // 1024} KB.",
                )
            try:
                csv_text = content_bytes.decode("utf-8")
            except UnicodeDecodeError:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="CSV file must be UTF-8 encoded.",
                )
        elif isinstance(form.get("csv_text"), str):
            csv_text = form.get("csv_text")
    elif "application/json" in content_type:
        try:
            body = await request.json()
        except Exception:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid JSON payload.",
            )
        if isinstance(body, dict):
            csv_text = body.get("csv_text", "")
    else:
        raw_bytes = await request.body()
        if len(raw_bytes) > MAX_CSV_SIZE_BYTES:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"Payload too large. Maximum size: {MAX_CSV_SIZE_BYTES // 1024} KB.",
            )
        try:
            csv_text = raw_bytes.decode("utf-8")
        except UnicodeDecodeError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="CSV payload must be UTF-8 encoded.",
            )

    if not csv_text or not csv_text.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please provide a non-empty CSV file or csv_text.",
        )

    result = import_submissions_csv(db=db, user=current_user, csv_text=csv_text)
    return SubmissionCSVImportResponse(**result)


# ─────────────────────────────────────────────────────────────
# GET /api/profiles/{profile_id}
# ─────────────────────────────────────────────────────────────
@router.get(
    "/{profile_id}",
    response_model=ProfileResponse,
    status_code=status.HTTP_200_OK,
    summary="Get a single connected profile",
)
def get_profile(
    profile_id: int,
    current_user: CurrentUser,
    db: Session = Depends(get_db),
):
    profile = db.query(CodingProfile).filter(
        CodingProfile.id == profile_id,
        CodingProfile.user_id == current_user.id,
    ).first()

    if not profile:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Profile {profile_id} not found.",
        )
    return ProfileResponse.model_validate(profile)


# ─────────────────────────────────────────────────────────────
# DELETE /api/profiles/{profile_id}
# ─────────────────────────────────────────────────────────────
@router.delete(
    "/{profile_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Disconnect a platform profile",
    description=(
        "Removes the linked platform profile and all associated "
        "submissions, rating history and sync logs."
    ),
)
def disconnect_profile(
    profile_id: int,
    current_user: CurrentUser,
    db: Session = Depends(get_db),
):
    """
    DELETE /api/profiles/{profile_id}

    Returns 204 No Content on success.
    Returns 404 if profile not found or not owned by current user.

    WARNING: This deletes all submissions and rating history for this profile.
    """
    delete_profile(db=db, user=current_user, profile_id=profile_id)
    # 204 → no response body needed


# ─────────────────────────────────────────────────────────────
# POST /api/profiles/{profile_id}/sync
# ─────────────────────────────────────────────────────────────
@router.post(
    "/{profile_id}/sync",
    response_model=SyncResponse,
    status_code=status.HTTP_200_OK,
    summary="Re-sync profile data from platform",
    description=(
        "Fetches fresh data from the platform API and updates the profile. "
        "Only works for platforms with API access (Codeforces). "
        "For manual platforms, use the connect endpoint with updated manual_data."
    ),
)
def trigger_sync(
    profile_id: int,
    current_user: CurrentUser,
    db: Session = Depends(get_db),
):
    """
    POST /api/profiles/{profile_id}/sync

    Re-fetches data from platform API.
    Returns sync summary:
    ```json
    {
        "profile_id": 1,
        "platform": "codeforces",
        "status": "success",
        "submissions_fetched": 42,
        "ratings_fetched": 5,
        "message": "Sync completed.",
        "synced_at": "2024-01-15T10:30:00"
    }
    ```
    """
    return sync_profile(db=db, user=current_user, profile_id=profile_id)


# ─────────────────────────────────────────────────────────────
# POST /api/profiles/csv-import
# ─────────────────────────────────────────────────────────────
@router.post(
    "/csv-import",
    response_model=CSVImportResponse,
    status_code=status.HTTP_200_OK,
    summary="Import CodeChef profile from CSV",
    description=(
        "Upload a CSV file with CodeChef stats. "
        "Required columns: username. "
        "Optional: rating, max_rating, problems_solved, "
        "contests_participated, global_rank, country_rank, rating_title, country. "
        "Max file size: 1 MB."
    ),
)
async def csv_import(
    current_user: CurrentUser,
    db: Session = Depends(get_db),
    file: UploadFile = File(
        ...,
        description="CSV file (max 1MB). Must have 'username' column.",
    ),
):
    """
    POST /api/profiles/csv-import

    Multipart form upload:
      file: <csv_file>

    CSV format (first row = headers):
    ```
    username,rating,max_rating,problems_solved,contests_participated
    gennady,2794,2794,500,100
    tourist,3850,3850,2000,200
    ```

    Returns:
    ```json
    {
        "platform": "codechef",
        "profiles_imported": 1,
        "errors": ["Row 3: rating 'abc' is not a number."],
        "message": "Import completed."
    }
    ```
    """
    # Validate file type (Windows browsers often report CSV as application/vnd.ms-excel)
    is_csv_ext = (file.filename or "").lower().endswith(".csv")
    allowed_types = (
        "text/csv",
        "text/plain",
        "application/csv",
        "application/vnd.ms-excel",
        "application/octet-stream",
    )
    if file.content_type not in allowed_types and not is_csv_ext:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Only CSV files are accepted (text/csv).",
        )

    # Read file content (with size limit)
    content_bytes = await file.read(MAX_CSV_SIZE_BYTES + 1)
    if len(content_bytes) > MAX_CSV_SIZE_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File too large. Maximum size: {MAX_CSV_SIZE_BYTES // 1024} KB.",
        )

    try:
        csv_content = content_bytes.decode("utf-8")
    except UnicodeDecodeError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="CSV file must be UTF-8 encoded.",
        )

    # Parse CSV
    parse_result = cc_client.parse_csv(csv_content)
    if not parse_result.success:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=parse_result.error,
        )

    profiles_data = parse_result.data["profiles"]
    csv_errors = parse_result.data["errors"]

    # Get or auto-create CodeChef platform record
    from app.services.profile_service import _ensure_platform
    platform = _ensure_platform(db, "codechef")
    if not platform:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="CodeChef platform not configured in database.",
        )

    imported = 0
    import_errors = list(csv_errors)  # carry over row-level parse errors

    for pdata in profiles_data:
        username = pdata["platform_username"]

        # Skip if profile already exists for this user+platform
        existing = db.query(CodingProfile).filter(
            CodingProfile.user_id == current_user.id,
            CodingProfile.platform_id == platform.id,
        ).first()

        if existing:
            import_errors.append(
                f"Skipped '{username}': CodeChef profile already connected "
                f"(existing: {existing.platform_username})."
            )
            continue

        # Build profile ORM object
        from app.services.profile_service import _build_profile
        profile = _build_profile(
            user_id=current_user.id,
            platform_id=platform.id,
            username=username,
            platform_data=pdata,
            is_verified=False,
            sync_error=None,
        )
        profile.sync_status = "manual"
        db.add(profile)
        imported += 1

    db.commit()

    logger.info(
        f"CSV import: user={current_user.id} imported={imported} "
        f"errors={len(import_errors)}"
    )

    return CSVImportResponse(
        platform="codechef",
        profiles_imported=imported,
        errors=import_errors,
        message=(
            f"Import completed. {imported} profile(s) imported."
            if imported > 0
            else "No profiles were imported."
        ),
    )
