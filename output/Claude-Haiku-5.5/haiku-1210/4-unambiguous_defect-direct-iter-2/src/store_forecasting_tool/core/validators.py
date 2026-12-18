"""Range checks, logical consistency checks and industry benchmark prompts."""

from __future__ import annotations

from typing import Dict, List

from .project_models import Project

# Allowed ranges for numeric inputs (inclusive).
RANGES: Dict[str, tuple] = {
    "longitude": (-180.0, 180.0),
    "latitude": (-90.0, 90.0),
    "avg_item_price": (1.0, 500.0),
    "daily_customers": (0.0, 50000.0),
    "conversion_rate": (0.0, 1.0),
    "ingredient_cost_ratio": (0.0, 1.0),
    "packaging_cost_ratio": (0.0, 0.5),
    "commission_rate": (0.0, 0.5),
    "platform_fee_rate": (0.0, 0.5),
    "monthly_rent": (0.0, 1_000_000.0),
    "monthly_labor_cost": (0.0, 10_000_000.0),
    "monthly_marketing_cost": (0.0, 1_000_000.0),
    "initial_investment": (0.0, 100_000_000.0),
}

# Industry benchmark ranges: field -> (low, high, label).
BENCHMARKS: Dict[str, tuple] = {
    "ingredient_cost_ratio": (0.28, 0.35, "food (ingredient) cost ratio"),
    "packaging_cost_ratio": (0.03, 0.06, "packaging cost ratio"),
    "commission_rate": (0.10, 0.20, "delivery platform commission rate"),
    "conversion_rate": (0.20, 0.45, "in-store conversion rate"),
}


def check_ranges(project: Project) -> List[str]:
    """Return a list of range violations (errors)."""
    errors: List[str] = []
    if not str(project.name).strip():
        errors.append("Project name must not be empty.")
    for field_name, (low, high) in RANGES.items():
        value = float(getattr(project, field_name))
        if not low <= value <= high:
            errors.append(f"{field_name} = {value} is outside the allowed range [{low}, {high}].")
    for category, ratio in project.categories.items():
        if ratio < 0 or ratio > 1:
            errors.append(f"Category '{category}' ratio {ratio} must be within [0, 1].")
    return errors


def check_consistency(project: Project) -> List[str]:
    """Return logical consistency warnings."""
    warnings: List[str] = []
    if project.categories:
        total = sum(project.categories.values())
        if abs(total - 1.0) > 0.01:
            warnings.append(f"Category ratios sum to {total:.2f}; they should sum to 1.00.")
    variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_ratio >= 0.9:
        warnings.append(
            f"Variable cost ratios total {variable_ratio:.1%}, leaving less than 10% per-order margin."
        )
    if project.daily_customers > 0 and project.conversion_rate == 0:
        warnings.append("Conversion rate is 0; the forecast will predict no orders.")
    if project.initial_investment == 0:
        warnings.append("Initial investment is 0; payback period will be reported as 0 when profitable.")
    if project.avg_item_price > 0 and project.monthly_rent > project.avg_item_price * 10000:
        warnings.append("Monthly rent looks very high relative to the item price; please verify units.")
    return warnings


def benchmark_prompts(project: Project) -> List[str]:
    """Compare key ratios with industry benchmarks and return readable prompts."""
    prompts: List[str] = []
    for field_name, (low, high, label) in BENCHMARKS.items():
        value = float(getattr(project, field_name))
        if value < low:
            status = f"below the benchmark range {low:.0%}-{high:.0%}"
        elif value > high:
            status = f"above the benchmark range {low:.0%}-{high:.0%}"
        else:
            status = f"within the benchmark range {low:.0%}-{high:.0%}"
        prompts.append(f"{label} is {value:.1%}, {status}.")
    return prompts


def validate_project(project: Project) -> Dict[str, List[str]]:
    """Run all checks and return {'errors', 'warnings', 'benchmarks'}."""
    return {
        "errors": check_ranges(project),
        "warnings": check_consistency(project),
        "benchmarks": benchmark_prompts(project),
    }
