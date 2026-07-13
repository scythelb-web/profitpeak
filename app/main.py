"""ProfitPeak — Stripe subscription analytics. Know your numbers."""

import logging
from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from pathlib import Path

from app.database import init_db
from app.routers import auth, connect, dashboard, billing
from app.templates import render

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(title="ProfitPeak", version="0.1.0")

static_dir = Path(__file__).parent / "static"
static_dir.mkdir(exist_ok=True)
app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

app.include_router(auth.router)
app.include_router(connect.router)
app.include_router(dashboard.router)
app.include_router(billing.router)

_init_done = False


@app.on_event("startup")
async def startup():
    global _init_done
    if not _init_done:
        init_db()
        _init_done = True
    logger.info("ProfitPeak started")


@app.get("/")
async def landing(request: Request):
    # Pass user so navbar shows login/signup vs dashboard
    from app.routers.auth import get_current_user
    user = get_current_user(request)
    return render(request, "landing.html", user=user)


@app.get("/health")
async def health():
    return {"status": "ok", "service": "ProfitPeak"}
