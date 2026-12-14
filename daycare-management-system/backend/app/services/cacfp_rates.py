"""
CACFP Reimbursement Rates
=========================
Per-meal reimbursement rates for child care centers in the contiguous
United States, school year July 1, 2026 to June 30, 2027.

Sources:
  - USDA national average payment rates, Federal Register 2026-15071
    (July 27, 2026)
  - ISBE FY27 day care reimbursement rates (cash-in-lieu of USDA Foods)

Update these values every July when USDA publishes the new rates.
"""

RATE_PERIOD = "2026-07-01 to 2027-06-30"

# Dollars per meal, by meal type and eligibility tier.
RATES: dict = {
    "breakfast": {"free": 2.54, "reduced": 2.24, "paid": 0.42},
    "lunch":     {"free": 4.76, "reduced": 4.36, "paid": 0.45},
    "supper":    {"free": 4.76, "reduced": 4.36, "paid": 0.45},
    "snack":     {"free": 1.30, "reduced": 0.65, "paid": 0.12},
}

# Cash-in-lieu of USDA Foods, added to every lunch and supper served.
CASH_IN_LIEU: float = 0.32
