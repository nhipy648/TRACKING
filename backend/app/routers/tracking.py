
import hashlib
import secrets
from datetime import datetime, timezone
from urllib.parse import urlsplit

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response, RedirectResponse
from pydantic import BaseModel, HttpUrl

from app.database import supabase, BASE_URL


# =====================================================
# ROUTER CONFIGURATION
# =====================================================

router = APIRouter(
    prefix="/api",
    tags=["Email Tracking"]
)


# =====================================================
# CONSTANTS
# =====================================================

PIXEL_GIF = (
    b"\x47\x49\x46\x38\x39\x61"
    b"\x01\x00\x01\x00"
    b"\x80\x00\x00"
    b"\x00\x00\x00\xff\xff\xff"
    b"\x21\xf9\x04\x01\x00\x00\x00\x00"
    b"\x2c\x00\x00\x00\x00\x01\x00\x01\x00"
    b"\x00\x02\x02\x44\x01\x00\x3b"
)


# =====================================================
# REQUEST MODELS
# =====================================================

class CreateTrackingRequest(BaseModel):
    recipient: str
    sender: str
    subject: str | None = None


class CreateClickRequest(BaseModel):
    email_id: str
    destination_url: HttpUrl


# =====================================================
# HELPER FUNCTIONS
# =====================================================

def hash_token(token: str) -> str:
    """Hash token before saving it to the database."""
    return hashlib.sha256(
        token.encode("utf-8")
    ).hexdigest()


def get_user_agent(request: Request) -> str | None:
    """Get browser or email-client user agent."""
    return request.headers.get("user-agent")


# =====================================================
# 1. OPEN TRACKING PIXEL
# =====================================================

@router.get("/pixel/{token}")
async def track_open(token: str, request: Request):

    token_hash = hash_token(token)

    # Find token in database
    result = (
        supabase
        .table("tracking_tokens")
        .select("id, email_id, expires_at")
        .eq("token_hash", token_hash)
        .limit(1)
        .execute()
    )

    if not result.data:
        raise HTTPException(
            status_code=404,
            detail="Invalid tracking token"
        )

    token_data = result.data[0]

    # Check expiration if configured
    expires_at = token_data.get("expires_at")

    if expires_at:
        expiry = datetime.fromisoformat(
            expires_at.replace("Z", "+00:00")
        )

        if expiry <= datetime.now(timezone.utc):
            raise HTTPException(
                status_code=410,
                detail="Tracking token expired"
            )

    # Save open event
    supabase.table("tracking_events").insert({
        "email_id": token_data["email_id"],
        "event_type": "open",
        "user_agent": get_user_agent(request),
        "metadata": {
            "tracking_method": "pixel"
        }
    }).execute()

    # Return transparent 1x1 pixel
    return Response(
        content=PIXEL_GIF,
        media_type="image/gif",
        headers={
            "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
            "Pragma": "no-cache",
            "Expires": "0"
        }
    )


# =====================================================
# 2. CREATE EMAIL + OPEN TRACKING
# =====================================================

@router.post("/create-tracking")
async def create_tracking(data: CreateTrackingRequest):

    try:
        # Create email record
        email_result = (
            supabase
            .table("emails")
            .insert({
                "recipient": data.recipient,
                "sender": data.sender,
                "subject": data.subject,
                "status": "draft"
            })
            .execute()
        )

        if not email_result.data:
            raise HTTPException(
                status_code=500,
                detail="Could not create email record"
            )

        email_id = email_result.data[0]["id"]

        # Generate a secure random token
        raw_token = secrets.token_urlsafe(32)
        token_hash = hash_token(raw_token)

        # Save only the hashed token
        supabase.table("tracking_tokens").insert({
            "email_id": email_id,
            "token_hash": token_hash
        }).execute()

        pixel_url = f"{BASE_URL}/api/pixel/{raw_token}"

        return {
            "success": True,
            "email_id": email_id,
            "tracking_token": raw_token,
            "pixel_url": pixel_url
        }

    except HTTPException:
        raise

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"Create tracking failed: {str(error)}"
        )


# =====================================================
# 3. CREATE CLICK TRACKING LINK
# =====================================================

@router.post("/create-click")
async def create_click(data: CreateClickRequest):

    try:
        # Validate destination URL
        destination_url = str(data.destination_url)
        parsed_url = urlsplit(destination_url)

        if parsed_url.scheme not in ("http", "https"):
            raise HTTPException(
                status_code=400,
                detail="Only HTTP and HTTPS URLs are allowed"
            )

        if not parsed_url.netloc:
            raise HTTPException(
                status_code=400,
                detail="Invalid destination URL"
            )

        # Check whether email exists
        email_result = (
            supabase
            .table("emails")
            .select("id")
            .eq("id", data.email_id)
            .limit(1)
            .execute()
        )

        if not email_result.data:
            raise HTTPException(
                status_code=404,
                detail="Email not found"
            )

        # Generate secure click token
        raw_token = secrets.token_urlsafe(32)
        token_hash = hash_token(raw_token)

        # Save click token
        supabase.table("click_tokens").insert({
            "email_id": data.email_id,
            "token_hash": token_hash,
            "destination_url": destination_url,
            "click_count": 0
        }).execute()

        click_url = f"{BASE_URL}/api/click/{raw_token}"

        return {
            "success": True,
            "email_id": data.email_id,
            "click_url": click_url,
            "destination_url": destination_url
        }

    except HTTPException:
        raise

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"Create click tracking failed: {str(error)}"
        )


# =====================================================
# 4. TRACK CLICK + REDIRECT
# =====================================================

@router.get("/click/{token}")
async def track_click(token: str, request: Request):

    token_hash = hash_token(token)

    # Find click token
    result = (
        supabase
        .table("click_tokens")
        .select(
            "id, email_id, destination_url, click_count"
        )
        .eq("token_hash", token_hash)
        .limit(1)
        .execute()
    )

    if not result.data:
        raise HTTPException(
            status_code=404,
            detail="Invalid click tracking token"
        )

    click_data = result.data[0]

    # Record click event
    supabase.table("tracking_events").insert({
        "email_id": click_data["email_id"],
        "event_type": "click",
        "user_agent": get_user_agent(request),
        "metadata": {
            "destination_url": click_data["destination_url"]
        }
    }).execute()

    # Increase click count
    supabase.table("click_tokens").update({
        "click_count": (click_data.get("click_count") or 0) + 1
    }).eq(
        "id", click_data["id"]
    ).execute()

    # Redirect user to original destination
    return RedirectResponse(
        url=click_data["destination_url"],
        status_code=302
    )
