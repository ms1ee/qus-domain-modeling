"""Range checks, logical consistency checks and industry benchmarks."""

from __future__ import annotations

from typing import Dict, List, Mapping, Optional, Tuple

from .project_models import Project

DAYS_PER_MONTH = 30

# Allowed ranges (inclusive) for numeric input fields.
FIELD_RANGES: Dict[str, Tuple[float, float]] = {
    "longitude": (-180.0, 180.0),
    "latitude": (-90.0, 90.0),
    "avg_item_price": (1.0, 1000.0),
    "daily_customers": (0.0, 50000.0),
    "conversion_rate": (0.01, 0.95),
    "ingredient_cost_ratio": (0.05, 0.70),
    "packaging_cost_ratio": (0.0, 0.25),
    "monthly_rent": (0.0, 1_000_000.0),
    "monthly_labor_cost": (0.0, 2_000_000.0),
    "monthly_marketing_cost": (0.0, 1_000_000.0),
    "commission_rate": (0.0, 0.40),
    "platform_fee_rate": (0.0, 0.30),
    "initial_investment": (0.0, 50_000_000.0),
    "subsidy_rate": (0.0, 0.50),
    "price_elasticity": (0.0, 5.0),
    "category_influence": (0.1, 3.0),
}

# Industry benchmark ranges (low, high). Ratios are fractions of revenue.
BENCHMARKS: Dict[str, Tuple[float, float]] = {
    "ingredient_cost_ratio": (0.28, 0.38),
    "packaging_cost_ratio": (0.03, 0.08),
    "labor_cost_ratio": (0.18, 0.30),
    "rent_cost_ratio": (0.06, 0.12),
    "marketing_cost_ratio": (0.02, 0.06),
    "channel_cost_ratio": (0.15, 0.25),
    "conversion_rate": (0.25, 0.45),
    "gross_margin": (0.60, 0.72),
    "payback_months": (0.0, 24.0),
}


def check_field_range(name: str, value: object) -> Optional[str]:
    """Return an error message if ``value`` is outside the allowed range."""
    if name not in FIELD_RANGES:
        return None
    low, high = FIELD_RANGES[name]
    try:
        number = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return f"{name} must be numeric"
    if number < low or number > high:
        return f"{name}={number:g} is outside the allowed range [{low:g}, {high:g}]"
    return None


def normalize_categories(categories: Mapping[str, float]) -> Dict[str, float]:
    """Strip names, drop empty ones and scale ratios so they sum to 1."""
    cleaned: Dict[str, float] = {}
    for key, value in categories.items():
        name = str(key).strip()
        if name:
            cleaned[name] = float(value)
    total = sum(cleaned.values())
    if total > 0 and abs(total - 1.0) > 1e-9:
        cleaned = {k: v / total for k, v in cleaned.items()}
    return cleaned


def estimated_monthly_revenue(project: Project) -> float:
    """Rough monthly revenue used only for benchmark screening of inputs."""
    return (project.daily_customers * project.conversion_rate
            * project.avg_item_price * DAYS_PER_MONTH)


def _in_benchmark(value: float, key: str) -> Tuple[bool, float, float]:
    low, high = BENCHMARKS[key]
    return low <= value <= high, low, high


def benchmark_warnings(project: Project) -> List[str]:
    """Compare key input metrics against industry benchmark values."""
    warnings: List[str] = []

    def _check(label: str, value: float, key: str) -> None:
        ok, low, high = _in_benchmark(value, key)
        if not ok:
            warnings.append(
                f"{label} {value * 100:.1f}% is outside the industry benchmark "
                f"{low * 100:.0f}%-{high * 100:.0f}%"
            )

    _check("Ingredient cost ratio", project.ingredient_cost_ratio, "ingredient_cost_ratio")
    _check("Packaging cost ratio", project.packaging_cost_ratio, "packaging_cost_ratio")
    _check("Conversion rate", project.conversion_rate, "conversion_rate")

    revenue = estimated_monthly_revenue(project)
    if revenue > 0:
        _check("Labor cost ratio (estimated)", project.monthly_labor_cost / revenue,
               "labor_cost_ratio")
        _check("Rent cost ratio (estimated)", project.monthly_rent / revenue, "rent_cost_ratio")
        _check("Marketing cost ratio (estimated)",
               project.monthly_marketing_cost / revenue, "marketing_cost_ratio")
        channel = project.commission_rate + project.platform_fee_rate
        _check("Channel (commission + platform) cost ratio", channel, "channel_cost_ratio")
    return warnings


def validate_project(project: Project) -> Tuple[List[str], List[str]]:
    """Run range checks, consistency checks and benchmark checks.

    Returns (errors, warnings).
    """
    errors: List[str] = []
    warnings: List[str] = []

    if not project.name.strip():
        errors.append("Project name must not be empty.")

    for field_name in FIELD_RANGES:
        msg = check_field_range(field_name, getattr(project, field_name))
        if msg:
            errors.append(msg)

    if not project.categories:
        errors.append("At least one category is required.")
    else:
        values = list(project.categories.values())
        if any(v < 0 for v in values):
            errors.append("Category ratios must be non-negative.")
        elif abs(sum(values) - 1.0) > 0.01:
            warnings.append(f"Category ratios sum to {sum(values):.2f}, expected 1.00.")

    variable_sum = (project.ingredient_cost_ratio + project.packaging_cost_ratio
                    + project.commission_rate + project.platform_fee_rate)
    if variable_sum >= 0.95:
        errors.append("Variable cost ratios consume at least 95% of revenue; no margin remains.")
    elif variable_sum > 0.80:
        warnings.append("Variable cost ratios exceed 80% of revenue; margin is very thin.")

    if project.daily_customers * project.conversion_rate < 1:
        warnings.append("Expected daily orders are below 1; the store is unlikely to be viable.")
    if project.initial_investment <= 0:
        warnings.append("Initial investment is zero; payback period cannot be meaningfully assessed.")
    if project.subsidy_rate > 0.2 and project.price_elasticity < 0.5:
        warnings.append("High subsidy with low price elasticity: subsidy may not lift order volume.")

    warnings.extend(benchmark_warnings(project))
    return errors, warnings
