"""Dashboard — live Stripe analytics pulled from connected accounts."""

import stripe
import logging
from datetime import datetime, timedelta, timezone
from collections import defaultdict
from fastapi import APIRouter, Request
from fastapi.responses import RedirectResponse

from app.routers.auth import get_current_user, get_stripe_connection
from app.database import get_db
from app.templates import render
from app.config import STRIPE_SECRET_KEY

router = APIRouter()
logger = logging.getLogger(__name__)


def _get_connected_stripe(user_id: int):
    """Get a Stripe client scoped to the connected account."""
    conn = get_stripe_connection(user_id)
    if not conn:
        return None, None
    return conn, conn["access_token"]


def _fetch_mrr(stripe_key: str) -> dict:
    """Calculate MRR and related metrics from live Stripe subscriptions."""
    stripe.api_key = stripe_key

    now = datetime.now(timezone.utc)
    month_ago = now - timedelta(days=30)

    # Fetch all active + recently canceled subscriptions
    subs = []
    has_more = True
    starting_after = None
    while has_more:
        params = {"limit": 100, "status": "all"}
        if starting_after:
            params["starting_after"] = starting_after
        batch = stripe.Subscription.list(**params)
        subs.extend(batch.data)
        has_more = batch.has_more
        if has_more:
            starting_after = batch.data[-1].id

    # Calculate MRR
    mrr = 0
    active_customers = set()
    active_subs_count = 0
    canceled_this_month = 0

    for sub in subs:
        if sub.status in ("active", "trialing", "past_due"):
            active_customers.add(sub.customer)
            active_subs_count += 1
            # Sum up subscription items
            for item in sub.items.data:
                unit_amount = item.price.unit_amount or 0
                interval = item.price.recurring.interval if item.price.recurring else "month"
                quantity = item.quantity or 1
                if interval == "year":
                    mrr += (unit_amount * quantity) / 12
                elif interval == "week":
                    mrr += (unit_amount * quantity) * 4.33
                else:  # month
                    mrr += unit_amount * quantity

        # Count cancellations this month
        if sub.canceled_at:
            canceled_dt = datetime.fromtimestamp(sub.canceled_at, tz=timezone.utc)
            if canceled_dt >= month_ago:
                canceled_this_month += 1

    # Churn rate: canceled this month / (active + canceled)
    total_at_start = active_subs_count + canceled_this_month
    churn_rate = (canceled_this_month / total_at_start * 100) if total_at_start > 0 else 0

    # ARPU
    arpu = mrr / len(active_customers) if active_customers else 0

    return {
        "mrr": round(mrr, 2),
        "active_customers": len(active_customers),
        "active_subscriptions": active_subs_count,
        "arpu": round(arpu, 2),
        "churn_rate": round(churn_rate, 1),
        "canceled_this_month": canceled_this_month,
    }


def _fetch_revenue_history(stripe_key: str) -> list:
    """Fetch monthly revenue for the last 12 months from invoices."""
    stripe.api_key = stripe_key

    now = datetime.now(timezone.utc)
    monthly = defaultdict(float)

    has_more = True
    starting_after = None
    cutoff = now - timedelta(days=365)

    while has_more:
        params = {"limit": 100, "status": "paid", "created": {"gte": int(cutoff.timestamp())}}
        if starting_after:
            params["starting_after"] = starting_after
        invoices = stripe.Invoice.list(**params)
        for inv in invoices.data:
            month_key = datetime.fromtimestamp(inv.created, tz=timezone.utc).strftime("%Y-%m")
            monthly[month_key] += inv.amount_paid / 100
        has_more = invoices.has_more
        if has_more:
            starting_after = invoices.data[-1].id

    # Build chart data — last 12 months
    chart_data = []
    for i in range(11, -1, -1):
        month = (now.replace(day=1) - timedelta(days=i * 31)).strftime("%Y-%m")
        chart_data.append({
            "month": month,
            "revenue": round(monthly.get(month, 0), 2),
        })

    return chart_data


def _fetch_recent_customers(stripe_key: str, limit: int = 20) -> list:
    """Fetch recent customers with their LTV."""
    stripe.api_key = stripe_key

    customers = []
    has_more = True
    starting_after = None

    while has_more and len(customers) < limit:
        params = {"limit": min(100, limit - len(customers))}
        if starting_after:
            params["starting_after"] = starting_after
        batch = stripe.Customer.list(**params)
        for c in batch.data:
            # Get total paid for this customer
            total_paid = 0
            charges = stripe.Charge.list(customer=c.id, limit=100)
            for ch in charges.data:
                if ch.status == "succeeded":
                    total_paid += ch.amount / 100

            # Get subscription status
            sub_status = "none"
            subs = stripe.Subscription.list(customer=c.id, limit=1)
            if subs.data:
                sub_status = subs.data[0].status

            customers.append({
                "id": c.id,
                "email": c.email or c.id[:12],
                "name": c.name or "",
                "created": datetime.fromtimestamp(c.created, tz=timezone.utc).strftime("%b %d, %Y"),
                "ltv": round(total_paid, 2),
                "status": sub_status,
            })
        has_more = batch.has_more
        if has_more:
            starting_after = batch.data[-1].id

    return customers[:limit]


@router.get("/dashboard")
async def dashboard(request: Request):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)

    conn, stripe_key = _get_connected_stripe(user["id"])
    if not conn:
        return RedirectResponse("/connect", status_code=303)

    try:
        metrics = _fetch_mrr(stripe_key)
        chart_data = _fetch_revenue_history(stripe_key)
        customers = _fetch_recent_customers(stripe_key)
    except Exception as e:
        logger.error(f"Dashboard error: {e}")
        return render(request, "dashboard.html", user=user,
                      error=f"Could not load Stripe data: {str(e)}",
                      connected_account=conn["stripe_account_id"])

    return render(
        request, "dashboard.html",
        user=user,
        connected_account=conn["stripe_account_id"],
        **metrics,
        chart_data=chart_data,
        customers=customers,
    )
