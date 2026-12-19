"""Industry benchmark values for critical store metrics."""

from __future__ import annotations

from typing import Dict

# Typical chain-restaurant reference values (ratios are fractions of revenue).
BENCHMARKS: Dict[str, float] = {
    "ingredient_cost_ratio": 0.32,
    "packaging_cost_ratio": 0.04,
    "labor_cost_ratio": 0.22,
    "rent_cost_ratio": 0.10,
    "marketing_cost_ratio": 0.03,
    "gross_profit_margin": 0.60,
    "net_profit_margin": 0.10,
    "payback_period_months": 18.0,
    "conversion_rate": 0.30,
    "safety_margin": 0.20,
}


def get_benchmark(metric_name: str) -> float:
    """Return the benchmark value for a metric name."""
    if metric_name not in BENCHMARKS:
        raise KeyError(f"No benchmark defined for '{metric_name}'.")
    return BENCHMARKS[metric_name]
