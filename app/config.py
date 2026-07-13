"""ProfitPeak config — environment variables and constants."""

import os

SECRET_KEY = os.getenv("SECRET_KEY", "dev-secret-change-in-production")
BASE_URL = os.getenv("BASE_URL", "http://localhost:8000")
STRIPE_SECRET_KEY = os.getenv("STRIPE_SECRET_KEY", "")
STRIPE_WEBHOOK_SECRET = os.getenv("STRIPE_WEBHOOK_SECRET", "")
ADMIN_EMAIL = os.getenv("ADMIN_EMAIL", "scythelb@gmail.com")

# Stripe Connect client ID (register at https://dashboard.stripe.com/connect/settings)
STRIPE_CONNECT_CLIENT_ID = os.getenv("STRIPE_CONNECT_CLIENT_ID", "")

# SaaS pricing — ProfitPeak plans
PLANS = {
    "starter": {"name": "Starter", "price": 49, "mrr_limit": 10000, "desc": "Up to $10K MRR tracked"},
    "pro": {"name": "Pro", "price": 99, "mrr_limit": 50000, "desc": "Up to $50K MRR tracked"},
    "enterprise": {"name": "Enterprise", "price": 299, "mrr_limit": None, "desc": "Unlimited MRR tracking"},
}

# Stripe price IDs (set after creating products in Stripe dashboard)
PLAN_PRICE_IDS = {
    "starter": os.getenv("PLAN_STARTER_PRICE_ID", ""),
    "pro": os.getenv("PLAN_PRO_PRICE_ID", ""),
    "enterprise": os.getenv("PLAN_ENTERPRISE_PRICE_ID", ""),
}
