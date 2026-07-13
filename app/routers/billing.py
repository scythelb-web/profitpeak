"""Billing — ProfitPeak's own Stripe subscription management."""

import stripe
import logging
from fastapi import APIRouter, Request, Form
from fastapi.responses import RedirectResponse

from app.config import STRIPE_SECRET_KEY, BASE_URL, PLANS, PLAN_PRICE_IDS
from app.routers.auth import get_current_user
from app.database import get_db
from app.templates import render

router = APIRouter()
logger = logging.getLogger(__name__)


@router.get("/pricing")
async def pricing_page(request: Request):
    user = get_current_user(request)
    return render(request, "pricing.html", user=user, plans=PLANS)


@router.get("/subscribe")
async def subscribe_page(request: Request):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    return render(request, "pricing.html", user=user, plans=PLANS)


@router.post("/create-checkout")
async def create_checkout(request: Request, plan: str = Form(...)):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)

    if plan not in PLAN_PRICE_IDS:
        return RedirectResponse("/pricing", status_code=303)

    price_id = PLAN_PRICE_IDS[plan]
    if not price_id:
        return render(request, "pricing.html", user=user, plans=PLANS,
                      error="This plan is not yet available. Check back soon!")

    stripe.api_key = STRIPE_SECRET_KEY

    # Get or create Stripe customer
    with get_db() as db:
        row = db.execute(
            "SELECT stripe_customer_id FROM users WHERE id = ?", (user["id"],)
        ).fetchone()

    if row and row["stripe_customer_id"]:
        customer_id = row["stripe_customer_id"]
    else:
        customer = stripe.Customer.create(email=user["email"])
        customer_id = customer.id
        with get_db() as db:
            db.execute(
                "UPDATE users SET stripe_customer_id = ? WHERE id = ?",
                (customer_id, user["id"]),
            )

    session = stripe.checkout.Session.create(
        customer=customer_id,
        mode="subscription",
        line_items=[{"price": price_id, "quantity": 1}],
        success_url=f"{BASE_URL}/dashboard?session_id={{CHECKOUT_SESSION_ID}}",
        cancel_url=f"{BASE_URL}/pricing",
        metadata={"user_id": str(user["id"]), "plan": plan},
    )

    return RedirectResponse(session.url, status_code=303)


@router.get("/billing")
async def billing_page(request: Request):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)

    with get_db() as db:
        row = db.execute(
            "SELECT stripe_customer_id, plan FROM users WHERE id = ?", (user["id"],)
        ).fetchone()

    if not row or not row["stripe_customer_id"]:
        return render(request, "billing.html", user=user)

    stripe.api_key = STRIPE_SECRET_KEY
    portal = stripe.billing_portal.Session.create(
        customer=row["stripe_customer_id"],
        return_url=f"{BASE_URL}/dashboard",
    )

    return render(
        request, "billing.html",
        user=user,
        current_plan=row["plan"],
        portal_url=portal.url,
        plans=PLANS,
    )


@router.post("/stripe/webhook")
async def stripe_webhook(request: Request):
    """Handle Stripe webhooks for subscription lifecycle."""
    import json
    payload = await request.body()
    sig = request.headers.get("stripe-signature", "")

    from app.config import STRIPE_WEBHOOK_SECRET
    stripe.api_key = STRIPE_SECRET_KEY

    try:
        event = stripe.Webhook.construct_event(payload, sig, STRIPE_WEBHOOK_SECRET)
    except Exception:
        return {"status": "invalid signature"}

    event_type = event["type"]
    data = event["data"]["object"]

    if event_type == "checkout.session.completed":
        user_id = data.get("metadata", {}).get("user_id")
        plan = data.get("metadata", {}).get("plan", "starter")
        stripe_customer_id = data.get("customer")
        if user_id and stripe_customer_id:
            with get_db() as db:
                db.execute(
                    "UPDATE users SET plan = ?, stripe_customer_id = ? WHERE id = ?",
                    (plan, stripe_customer_id, int(user_id)),
                )
            logger.info(f"User {user_id} upgraded to {plan}")

    elif event_type == "customer.subscription.deleted":
        customer_id = data.get("customer")
        with get_db() as db:
            db.execute(
                "UPDATE users SET plan = 'free' WHERE stripe_customer_id = ?",
                (customer_id,),
            )
        logger.info(f"Customer {customer_id} subscription deleted")

    return {"status": "ok"}
