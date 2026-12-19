"""Industry benchmark ranges used for validation warnings and suggestions."""

from __future__ import annotations

# (lower bound, upper bound) of typical healthy values for chain restaurants.
BENCHMARKS: dict[str, tuple[float, float]] = {
    "ingredient_cost_ratio": (0.25, 0.35),
    "packaging_cost_ratio": (0.02, 0.06),
    "commission_rate": (0.05, 0.20),
    "platform_fee_rate": (0.00, 0.06),
    "rent_cost_ratio": (0.05, 0.12),
    "labor_cost_ratio": (0.20, 0.30),
    "marketing_cost_ratio": (0.02, 0.06),
    "gross_profit_margin": (0.60, 0.75),
    "net_profit_margin": (0.10, 0.20),
    "payback_period_months": (0.0, 24.0),
    "margin_of_safety": (0.20, 1.00),
}

# Metrics where a value above the range is favourable (the rest are "lower is better").
HIGHER_IS_BETTER = frozenset({"gross_profit_margin", "net_profit_margin", "margin_of_safety"})

# Metrics that are expressed as percentages/ratios.
PERCENT_METRICS = frozenset(BENCHMARKS) - {"payback_period_months"}

METRIC_LABELS: dict[str, str] = {
    "ingredient_cost_ratio": "Ingredient cost ratio",
    "packaging_cost_ratio": "Packaging cost ratio",
    "commission_rate": "Platform commission rate",
    "platform_fee_rate": "Platform service fee rate",
    "rent_cost_ratio": "Rent / revenue",
    "labor_cost_ratio": "Labor / revenue",
    "marketing_cost_ratio": "Marketing / revenue",
    "gross_profit_margin": "Gross profit margin",
    "net_profit_margin": "Net profit margin",
    "payback_period_months": "Payback period (months)",
    "margin_of_safety": "Margin of safety",
}


def format_metric(metric: str, value: float) -> str:
    """Format a benchmarked metric value for display."""
    if metric in PERCENT_METRICS:
        return f"{value:.1%}"
    return f"{value:.1f}"


def evaluate_benchmarks(metrics: dict) -> list[dict]:
    """Compare metric values with their benchmark ranges.

    Returns a list of dicts with keys: metric, label, value, low, high,
    status ("below" / "within" / "above"), adverse (bool) and deviation (float).
    """
    results: list[dict] = []
    for metric, (low, high) in BENCHMARKS.items():
        if metric not in metrics:
            continue
        value = float(metrics[metric])
        if value < low:
            status, bound = "below", low
        elif value > high:
            status, bound = "above", high
        else:
            status, bound = "within", value
        higher = metric in HIGHER_IS_BETTER
        adverse = (status == "below" and higher) or (status == "above" and not higher)
        deviation = abs(value - bound) / max(abs(bound), 1e-9)
        results.append(
            {
                "metric": metric,
                "label": METRIC_LABELS.get(metric, metric),
                "value": value,
                "low": low,
                "high": high,
                "status": status,
                "adverse": adverse,
                "deviation": deviation,
            }
        )
    return results
