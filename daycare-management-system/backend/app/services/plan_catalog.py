# Net Care plan prices (#99)
# ============================================
# The backend copy of frontend/src/config/pricing.ts, which the public
# pricing page reads. Change both together: tests/api/v1/endpoints/
# test_provider_plan.py fails if the two disagree.
#
# Stripe prices are found by lookup key, and the key carries the amount, so
# a price change creates a new Stripe price for new subscribers while
# existing subscribers keep the price they signed up at.

from decimal import Decimal
from typing import Dict, List, Optional

TRIAL_DAYS = 30
YEARLY_MONTHS_CHARGED = 10

PLANS: Dict[str, Dict] = {
    "home": {"name": "Home", "monthly": Decimal("29"), "included_children": 16, "per_extra_child": None},
    "center": {"name": "Center", "monthly": Decimal("79"), "included_children": 40, "per_extra_child": Decimal("1.5")},
}

FOUNDING_OFFER = {"enabled": True, "spots": 25, "monthly": Decimal("19"), "plan": "home"}

INTERVALS = ("month", "year")


def _cents(amount: Decimal) -> int:
    return int((amount * 100).to_integral_value())


def plan_limits(plan: str) -> Dict:
    """Children included and the per-extra-child rate for a plan id (founding = its base plan)."""
    base = FOUNDING_OFFER["plan"] if plan == "founding" else plan
    return PLANS[base]


def plan_name(plan: Optional[str]) -> str:
    if plan == "founding":
        return f"Founding member ({PLANS[FOUNDING_OFFER['plan']]['name']})"
    return PLANS[plan]["name"] if plan in PLANS else ""


def is_offered(plan: str, interval: str) -> bool:
    if interval not in INTERVALS:
        return False
    if plan == "founding":
        return bool(FOUNDING_OFFER["enabled"]) and interval == "month"
    return plan in PLANS


def base_price(plan: str, interval: str) -> Decimal:
    """What the plan costs per interval before any extra children."""
    monthly = FOUNDING_OFFER["monthly"] if plan == "founding" else PLANS[plan]["monthly"]
    return monthly * YEARLY_MONTHS_CHARGED if interval == "year" else monthly


def extra_child_price(plan: str, interval: str) -> Optional[Decimal]:
    rate = plan_limits(plan)["per_extra_child"]
    if rate is None:
        return None
    return rate * YEARLY_MONTHS_CHARGED if interval == "year" else rate


def estimate(plan: str, interval: str, children: int) -> Decimal:
    """Price for one interval with `children` enrolled."""
    total = base_price(plan, interval)
    extra = extra_child_price(plan, interval)
    included = plan_limits(plan)["included_children"]
    if extra is not None and children > included:
        total += extra * (children - included)
    return total


def lookup_key(plan: str, interval: str) -> str:
    key = f"netcare_{plan}_{interval}_{_cents(base_price(plan, interval))}"
    extra = extra_child_price(plan, interval)
    if extra is not None:
        key += f"_{plan_limits(plan)['included_children']}_{_cents(extra)}"
    return key


def stripe_price_params(plan: str, interval: str) -> Dict:
    """Arguments for stripe.Price.create. Per-child plans use graduated tiers:
    the first N children are in the flat price, each one after costs extra."""
    params: Dict = {
        "currency": "usd",
        "recurring": {"interval": interval},
        "lookup_key": lookup_key(plan, interval),
        "nickname": f"Net Care {plan_name(plan)} ({interval}ly)",
        "product_data": {"name": f"Net Care {plan_name(plan)}"},
        "metadata": {"netcare_plan": plan, "netcare_interval": interval},
    }
    extra = extra_child_price(plan, interval)
    if extra is None:
        params["unit_amount"] = _cents(base_price(plan, interval))
    else:
        params["billing_scheme"] = "tiered"
        params["tiers_mode"] = "graduated"
        params["tiers"] = [
            {"up_to": plan_limits(plan)["included_children"], "flat_amount": _cents(base_price(plan, interval)), "unit_amount": 0},
            {"up_to": "inf", "unit_amount": _cents(extra)},
        ]
    return params


def options() -> List[Dict]:
    """Every plan a provider can pick in Settings, cheapest first."""
    out = []
    if FOUNDING_OFFER["enabled"]:
        out.append(("founding", "month"))
    for plan in PLANS:
        for interval in INTERVALS:
            out.append((plan, interval))
    return [
        {
            "plan": plan,
            "interval": interval,
            "name": plan_name(plan),
            "price": float(base_price(plan, interval)),
            "included_children": plan_limits(plan)["included_children"],
            "extra_child_price": float(extra_child_price(plan, interval)) if extra_child_price(plan, interval) is not None else None,
        }
        for plan, interval in out
    ]
