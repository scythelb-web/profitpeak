"""Stripe Connect onboarding — OAuth flow for connecting merchant accounts."""

import stripe
import logging
from fastapi import APIRouter, Request
from fastapi.responses import RedirectResponse

from app.config import STRIPE_SECRET_KEY, BASE_URL, STRIPE_CONNECT_CLIENT_ID
from app.routers.auth import get_current_user
from app.database import get_db
from app.templates import render

router = APIRouter()
logger = logging.getLogger(__name__)


@router.get("/connect")
async def connect_page(request: Request):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)

    # Check if already connected
    with get_db() as db:
        row = db.execute(
            "SELECT stripe_account_id FROM stripe_connections WHERE user_id = ?",
            (user["id"],),
        ).fetchone()

    already_connected = row is not None
    return render(request, "connect.html", user=user, connected=already_connected,
                  client_id=STRIPE_CONNECT_CLIENT_ID)


@router.get("/connect/start")
async def connect_start(request: Request):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)

    if not STRIPE_CONNECT_CLIENT_ID:
        return render(request, "connect.html", user=user,
                      error="Stripe Connect not configured. Set STRIPE_CONNECT_CLIENT_ID.")

    redirect_uri = f"{BASE_URL}/connect/callback"
    url = (
        f"https://connect.stripe.com/oauth/authorize"
        f"?response_type=code"
        f"&client_id={STRIPE_CONNECT_CLIENT_ID}"
        f"&scope=read_write"
        f"&redirect_uri={redirect_uri}"
        f"&state={user['id']}"
    )
    return RedirectResponse(url, status_code=303)


@router.get("/connect/callback")
async def connect_callback(request: Request, code: str = "", state: str = "", error: str = ""):
    user_id = int(state) if state else None
    if not user_id or error:
        return render(request, "connect.html", error=f"Connection failed: {error or 'Invalid state'}")

    # Exchange code for access token
    stripe.api_key = STRIPE_SECRET_KEY
    try:
        response = stripe.OAuth.token(
            grant_type="authorization_code",
            code=code,
        )
        account_id = response["stripe_user_id"]
        access_token = response["access_token"]
        refresh_token = response["refresh_token"] if "refresh_token" in response else ""

        with get_db() as db:
            db.execute(
                """INSERT OR REPLACE INTO stripe_connections
                   (user_id, stripe_account_id, access_token, refresh_token)
                   VALUES (?, ?, ?, ?)""",
                (user_id, account_id, access_token, refresh_token),
            )

        return RedirectResponse("/dashboard", status_code=303)
    except Exception as e:
        logger.error(f"OAuth callback error: {e}", exc_info=True)
        return render(request, "connect.html", error=f"Stripe error: {str(e)}")
