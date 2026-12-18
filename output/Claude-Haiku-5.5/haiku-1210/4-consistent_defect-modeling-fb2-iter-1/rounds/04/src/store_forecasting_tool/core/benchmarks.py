"""Industry-standard benchmark values used to compare key metrics."""

from __future__ import annotations

from typing import Any, Dict

# direction "max": value should not exceed benchmark; "min": value should reach benchmark.
BENCHMARKS: Dict[str, Dict[str, Any]] = {
    "ingredient_cost_ratio": {"label": "Ingredient cost ratio", "value": 0.30, "direction": "max"},
    "packaging_cost_ratio": {"label": "Packaging cost ratio", "value": 0.05, "direction": "max"},
    "commission_rate": {"label": "Delivery commission rate", "value": 0.18, "direction": "max"},
    "platform_fee_rate": {"label": "Platform fee rate", "value": 0.06, "direction": "max"},
    "delivery_fee_total": {"label": "Commission + platform fee total", "value": 0.24, "direction": "max"},
    "conversion_rate": {"label": "In-store conversion rate", "value": 0.05, "direction": "min"},
    "rent_to_revenue": {"label": "Rent-to-revenue ratio", "value": 0.10, "direction": "max"},
    "labor_to_revenue": {"label": "Labor-to-revenue ratio", "value": 0.25, "direction": "max"},
    "gross_profit_margin": {"label": "Gross profit margin (%)", "value": 60.0, "direction": "min"},
    "payback_period_months": {"label": "Payback period (months)", "value": 24.0, "direction": "max"},
}


def compare_with_benchmark(metric: str, value: float) -> Dict[str, Any]:
    """Compare a metric value with its industry benchmark."""
    spec = BENCHMARKS[metric]
    benchmark = float(spec["value"])
    direction = spec["direction"]
    value = float(value)
    if direction == "max":
        meets = value <= benchmark
    else:
        meets = value >= benchmark
    return {
        "metric": metric,
        "label": spec["label"],
        "value": value,
        "benchmark": benchmark,
        "direction": direction,
        "meets": bool(meets),
    }
