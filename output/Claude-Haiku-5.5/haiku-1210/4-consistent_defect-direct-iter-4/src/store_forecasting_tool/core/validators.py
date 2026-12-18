"""Range checks, logical consistency prompts and industry benchmark comparisons."""

from __future__ import annotations

from typing import Any

from .project_models import Project

BUSINESS_CIRCLE_TYPES = (
    "commercial",
    "office",
    "university",
    "residential",
    "tourist",
    "mixed",
    "transport_hub",
)

# attribute: (low, high, label, is_percent)
BENCHMARKS: dict[str, tuple[float, float, str, bool]] = {
    "conversion_rate": (0.20, 0.45, "In-store conversion rate", True),
    "ingredient_cost_ratio": (0.25, 0.35, "Ingredient cost ratio", True),
    "packaging_cost_ratio": (0.02, 0.06, "Packaging cost ratio", True),
    "commission_rate": (0.10, 0.20, "Platform commission rate", True),
    "platform_fee_rate": (0.00, 0.06, "Platform service fee rate", True),
    "platform_subsidy_rate": (0.00, 0.10, "Platform subsidy rate", True),
    "price_elasticity": (1.0, 2.0, "Price elasticity coefficient", False),
}


def _fmt(value: float, is_percent: bool) -> str:
    return f"{value * 100:.2f}%" if is_percent else f"{value:.2f}"


def check_ranges(project: Project) -> list[str]:
    """Hard range checks. Returns a list of error messages (empty if valid)."""
    errors: list[str] = []

    def need(condition: bool, message: str) -> None:
        if not condition:
            errors.append(message)

    need(bool(str(project.name).strip()), "Project name must not be empty.")
    need(-180 <= project.longitude <= 180, "Longitude must be between -180 and 180.")
    need(-90 <= project.latitude <= 90, "Latitude must be between -90 and 90.")
    need(0 < project.avg_item_price <= 1000, "Average item price must be >0 and <=1000.")
    need(0 <= project.daily_customers <= 1_000_000, "Daily customers must be between 0 and 1,000,000.")
    need(0 < project.conversion_rate <= 1, "Conversion rate must be >0 and <=100%.")
    need(0 <= project.ingredient_cost_ratio < 1, "Ingredient cost ratio must be in [0, 100%).")
    need(0 <= project.packaging_cost_ratio < 0.5, "Packaging cost ratio must be in [0, 50%).")
    need(project.monthly_rent >= 0, "Monthly rent must be >= 0.")
    need(project.monthly_labor_cost >= 0, "Monthly labor cost must be >= 0.")
    need(project.monthly_marketing_cost >= 0, "Monthly marketing cost must be >= 0.")
    need(0 <= project.commission_rate <= 0.5, "Commission rate must be in [0, 50%].")
    need(0 <= project.platform_fee_rate <= 0.5, "Platform fee rate must be in [0, 50%].")
    need(project.initial_investment >= 0, "Initial investment must be >= 0.")
    need(0 <= project.platform_subsidy_rate <= 0.5, "Platform subsidy rate must be in [0, 50%].")
    need(0 <= project.price_elasticity <= 5, "Price elasticity must be in [0, 5].")
    need(0 < project.category_influence_factor <= 3, "Category influence factor must be in (0, 3].")
    for category, ratio in project.categories.items():
        need(0 <= ratio <= 1, f"Category '{category}' ratio must be in [0, 1].")
    return errors


def check_consistency(project: Project) -> list[str]:
    """Logical consistency prompts (warnings, not hard failures)."""
    warnings: list[str] = []
    if not project.categories:
        warnings.append("No category composition provided; a neutral category match will be used.")
    else:
        total = sum(project.categories.values())
        if abs(total - 1.0) > 0.01:
            warnings.append(
                f"Category proportions sum to {total * 100:.1f}%, expected 100%."
            )
    if project.business_circle_type.strip().lower() not in BUSINESS_CIRCLE_TYPES:
        warnings.append(
            "Business circle type is not a standard type ("
            + ", ".join(BUSINESS_CIRCLE_TYPES)
            + ")."
        )
    variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_ratio >= 0.9:
        warnings.append(
            f"Variable cost ratios consume {variable_ratio * 100:.1f}% of revenue; "
            "the contribution margin is extremely thin."
        )
    if project.monthly_rent == 0:
        warnings.append("Monthly rent is zero; please verify this input.")
    if project.initial_investment == 0:
        warnings.append("Initial investment is zero; payback period will be 0 months.")
    if project.platform_subsidy_rate > 0 and project.price_elasticity == 0:
        warnings.append("Platform subsidy is set but price elasticity is 0; subsidy has no demand effect.")
    if project.conversion_rate > 0.8:
        warnings.append("Conversion rate above 80% is unusually high.")
    return warnings


def benchmark_comparison(project: Project) -> list[str]:
    """Compare critical metrics with industry benchmark ranges."""
    lines: list[str] = []
    for attr, (low, high, label, is_percent) in BENCHMARKS.items():
        value = float(getattr(project, attr))
        range_text = f"{_fmt(low, is_percent)}-{_fmt(high, is_percent)}"
        if value < low:
            status = "below"
        elif value > high:
            status = "above"
        else:
            status = "within"
        lines.append(
            f"{label} {_fmt(value, is_percent)} is {status} the industry benchmark "
            f"range ({range_text})."
        )
    return lines


def validate_project(project: Project) -> dict[str, Any]:
    """Run all checks and return {'errors': [...], 'warnings': [...], 'benchmarks': [...]}."""
    return {
        "errors": check_ranges(project),
        "warnings": check_consistency(project),
        "benchmarks": benchmark_comparison(project),
    }
