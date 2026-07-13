"""Auth router — signup, login, logout with bcrypt + JWT cookies."""

import bcrypt
from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Request, Form
from fastapi.responses import RedirectResponse
from jose import jwt

from app.database import get_db
from app.config import SECRET_KEY
from app.templates import render

router = APIRouter()


def create_token(user_id: int) -> str:
    expire = datetime.now(timezone.utc) + timedelta(days=30)
    return jwt.encode(
        {"sub": str(user_id), "exp": expire}, SECRET_KEY, algorithm="HS256"
    )


def get_current_user(request: Request) -> dict | None:
    token = request.cookies.get("session")
    if not token:
        return None
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=["HS256"])
        user_id = int(payload["sub"])
        with get_db() as db:
            row = db.execute(
                "SELECT id, email, plan FROM users WHERE id = ?", (user_id,)
            ).fetchone()
        return dict(row) if row else None
    except Exception:
        return None


def get_stripe_connection(user_id: int) -> dict | None:
    """Get a user's connected Stripe account."""
    with get_db() as db:
        row = db.execute(
            "SELECT * FROM stripe_connections WHERE user_id = ?", (user_id,)
        ).fetchone()
    return dict(row) if row else None


@router.get("/signup")
async def signup_page(request: Request):
    return render(request, "signup.html")


@router.post("/signup")
async def signup(
    request: Request,
    email: str = Form(...),
    password: str = Form(...),
):
    if len(password) < 6:
        return render(request, "signup.html", error="Password must be at least 6 characters")

    hashed = bcrypt.hashpw(password.encode(), bcrypt.gensalt())

    try:
        with get_db() as db:
            cur = db.execute(
                "INSERT INTO users (email, password_hash) VALUES (?, ?)",
                (email.strip().lower(), hashed.decode()),
            )
            user_id = cur.lastrowid

        token = create_token(user_id)
        response = RedirectResponse("/dashboard", status_code=303)
        response.set_cookie("session", token, max_age=30 * 86400, httponly=True)
        return response
    except Exception:
        return render(request, "signup.html", error="Email already registered")


@router.get("/login")
async def login_page(request: Request):
    return render(request, "login.html")


@router.post("/login")
async def login(
    request: Request,
    email: str = Form(...),
    password: str = Form(...),
):
    with get_db() as db:
        row = db.execute(
            "SELECT id, email, password_hash FROM users WHERE email = ?",
            (email.strip().lower(),),
        ).fetchone()

    if not row:
        return render(request, "login.html", error="Invalid email or password")

    user = dict(row)
    if not bcrypt.checkpw(password.encode(), user["password_hash"].encode()):
        return render(request, "login.html", error="Invalid email or password")

    token = create_token(user["id"])
    response = RedirectResponse("/dashboard", status_code=303)
    response.set_cookie("session", token, max_age=30 * 86400, httponly=True)
    return response


@router.get("/logout")
async def logout():
    response = RedirectResponse("/", status_code=303)
    response.delete_cookie("session")
    return response
