"""Industry-standard benchmark values for critical chain-restaurant metrics."""
from __future__ import annotations

from typing import Any, Dict

BENCHMARKS: Dict[str, Dict[str, Any]] = {
    "gross_profit_margin": {
        "label": "Gross profit margin",
        "min": 0.60,
        "format": "pct",
        "advice": "renegotiate supplier prices, tighten portion control and review menu pricing",
    },
    "net_profit_margin": {
        "label": "Net profit margin",
        "min": 0.10,
        "format": "pct",
        "advice": "reduce fixed overheads or raise order volume and average ticket size",
    },
    "payback_period_months": {
        "label": "Payback period",
        "max": 36.0,
        "format": "months",
        "advice": "reduce initial investment or raise monthly cash flow",
    },
    "ingredient_cost_ratio": {
        "label": "Ingredient cost ratio",
        "max": 0.35,
        "format": "pct",
        "advice": "use bulk purchasing and reduce ingredient waste",
    },
    "labor_cost_ratio": {
        "label": "Labor cost ratio",
        "max": 0.25,
        "format": "pct",
        "advice": "optimise shift scheduling and cross-train staff",
    },
    "rent_cost_ratio": {
        "label": "Rent cost ratio",
        "max": 0.10,
        "format": "pct",
        "advice": "renegotiate lease terms or consider a lower-rent trade area",
    },
    "marketing_cost_ratio": {
        "label": "Marketing cost ratio",
        "max": 0.06,
        "format": "pct",
        "advice": "concentrate promotions on high-return channels",
    },
    "channel_fee_ratio": {
        "label": "Commission and platform fee ratio",
        "max": 0.20,
        "format": "pct",
        "advice": "negotiate platform commissions and promote direct ordering",
    },
    "conversion_rate": {
        "label": "In-store conversion rate",
        "min": 0.20,
        "format": "pct",
        "advice": "improve menu presentation, service speed and category match",
    },
}
