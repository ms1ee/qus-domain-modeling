"""Range checks, logical consistency checks and industry benchmark comparisons."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

from .project_models import Project

# field -> (min, max, human-readable label)
RANGE_RULES: Dict[str, Tuple[float, float, str]] = {
    "longitude": (-180.0, 180.0, "Longitude (degrees)"),
    "latitude": (-90.0, 90.0, "Latitude (degrees)"),
    "avg_item_price": (5.0, 500.0, "Average item price (CNY)"),
    "daily_customers": (1.0, 100000.0, "Daily passing customers (traffic exposure)"),
    "conversion_rate": (0.0, 1.0, "In-store conversion rate"),
    "ingredient_cost_ratio": (0.0, 1.0, "Ingredient cost ratio"),
    "packaging_cost_ratio": (0.0, 0.5, "Packaging cost ratio"),
    "monthly_rent": (0.0, 5_000_000.0, "Monthly rent (CNY)"),
    "monthly_labor_cost": (0.0, 5_000_000.0, "Monthly labor cost (CNY)"),
    "monthly_marketing_cost": (0.0, 5_000_000.0, "Monthly marketing cost (CNY)"),
    "commission_rate": (0.0, 0.5, "Delivery commission rate"),
    "platform_fee_rate": (0.0, 0.5, "Platform fee rate"),
    "initial_investment": (0.0, 50_000_000.0, "Initial investment (CNY)"),
    "platform_subsidy_rate": (0.0, 0.5, "Platform subsidy rate"),
    "price_elasticity": (0.0, 5.0, "Price elasticity coefficient"),
    "category_influence_factor": (0.1, 3.0, "Category influence factor"),
}

# Indicative industry benchmark ranges for critical raw metrics (ratio form).
BENCHMARKS: Dict[str, Tuple[float, float, str]] = {
    "ingredient_cost_ratio": (0.28, 0.38, "Ingredient cost ratio"),
    "packaging_cost_ratio": (0.02, 0.06, "Packaging cost ratio"),
    "conversion_rate": (0.10, 0.30, "In-store conversion rate"),
    "commission_rate": (0.05, 0.18, "Delivery commission rate"),
    "platform_fee_rate": (0.01, 0.06, "Platform fee rate"),
}

# Benchmarks that require the cost analysis (ratios over monthly revenue).
DERIVED_BENCHMARKS: Dict[str, Tuple[float, float, str]] = {
    "labor_cost_ratio": (0.20, 0.30, "Labor cost / revenue"),
    "rent_cost_ratio": (0.06, 0.12, "Rent / revenue"),
    "marketing_cost_ratio": (0.02, 0.08, "Marketing cost / revenue"),
    "gross_profit_margin": (0.55, 0.70, "Gross profit margin"),
}


def check_range(field_name: str, value: float) -> Optional[str]:
    """Return an error message if ``value`` is outside the allowed range, else None."""
    rule = RANGE_RULES.get(field_name)
    if rule is None:
        return None
    low, high, label = rule
    if value < low or value > high:
        return f"{label} must be between {low:g} and {high:g} (got {value:g})."
    return None


def validate_ranges(project: Project) -> List[str]:
    errors: List[str] = []
    for field_name in RANGE_RULES:
        message = check_range(field_name, float(getattr(project, field_name)))
        if message:
            errors.append(message)
    for category, share in project.categories.items():
        if share < 0:
            errors.append(f"Category '{category}' has a negative ratio.")
    return errors


def validate_consistency(project: Project) -> List[str]:
    warnings: List[str] = []
    if not project.categories:
        warnings.append("No category composition provided; a neutral category match score is used.")
    elif abs(sum(project.categories.values()) - 1.0) > 0.01:
        warnings.append("Category ratios do not sum to 100%; they are normalized automatically.")
    variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_ratio >= 0.9:
        warnings.append(
            f"Variable cost ratios total {variable_ratio:.1%}, leaving almost no contribution margin."
        )
    if project.initial_investment == 0:
        warnings.append("Initial investment is zero; payback period will be reported as 0 months.")
    if project.conversion_rate * project.daily_customers < 1:
        warnings.append("Expected in-store visitors are below 1 per day.")
    if project.platform_subsidy_rate > 0 and project.price_elasticity == 0:
        warnings.append("Price elasticity is zero: the platform subsidy will not change order volume.")
    if not project.city:
        warnings.append("City is not specified.")
    if not project.business_circle_type:
        warnings.append("Business district type is not specified.")
    return warnings


def check_benchmarks(project: Project, analysis_results: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
    """Compare critical metrics with industry benchmark ranges.

    Each row: {"key", "metric", "value", "low", "high", "status"}; value and bounds are ratios.
    """
    values: Dict[str, float] = {}
    for key in BENCHMARKS:
        values[key] = float(getattr(project, key))
    if analysis_results is not None:
        revenue = float(analysis_results.get("monthly_revenue", 0.0))
        if revenue > 0:
            values["labor_cost_ratio"] = project.monthly_labor_cost / revenue
            values["rent_cost_ratio"] = project.monthly_rent / revenue
            values["marketing_cost_ratio"] = project.monthly_marketing_cost / revenue
        if "gross_profit_margin" in analysis_results:
            values["gross_profit_margin"] = float(analysis_results["gross_profit_margin"]) / 100.0

    rules = {**BENCHMARKS, **DERIVED_BENCHMARKS}
    rows: List[Dict[str, Any]] = []
    for key, value in values.items():
        low, high, label = rules[key]
        if value < low:
            status = "below benchmark"
        elif value > high:
            status = "above benchmark"
        else:
            status = "within benchmark"
        rows.append({"key": key, "metric": label, "value": value, "low": low, "high": high, "status": status})
    return rows


def validate_project(project: Project) -> Tuple[List[str], List[str]]:
    """Return ``(errors, warnings)`` for a project."""
    errors = validate_ranges(project)
    warnings = validate_consistency(project)
    for row in check_benchmarks(project):
        if row["status"] != "within benchmark":
            warnings.append(
                f"{row['metric']} is {row['value'] * 100:.1f}% ({row['status']}; "
                f"benchmark {row['low'] * 100:.1f}%-{row['high'] * 100:.1f}%)."
            )
    return errors, warnings
