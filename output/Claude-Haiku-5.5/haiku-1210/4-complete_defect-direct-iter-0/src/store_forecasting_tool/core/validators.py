"""Range checks, logical consistency checks and industry benchmark comparisons."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from .project_models import Project

# Allowed ranges for numeric inputs: (minimum, maximum)
RANGES: Dict[str, Tuple[float, float]] = {
    "longitude": (-180.0, 180.0),
    "latitude": (-90.0, 90.0),
    "avg_item_price": (1.0, 1000.0),
    "daily_customers": (1.0, 50000.0),
    "conversion_rate": (0.0, 1.0),
    "ingredient_cost_ratio": (0.05, 0.80),
    "packaging_cost_ratio": (0.0, 0.20),
    "monthly_rent": (0.0, 1000000.0),
    "monthly_labor_cost": (0.0, 2000000.0),
    "monthly_marketing_cost": (0.0, 1000000.0),
    "commission_rate": (0.0, 0.30),
    "platform_fee_rate": (0.0, 0.20),
    "initial_investment": (0.0, 50000000.0),
}

# Industry benchmark ranges for critical metrics: (low, high, description)
BENCHMARKS: Dict[str, Tuple[float, float, str]] = {
    "ingredient_cost_ratio": (0.28, 0.36, "food cost typically 28%-36% of revenue"),
    "packaging_cost_ratio": (0.02, 0.06, "packaging typically 2%-6% of revenue"),
    "commission_rate": (0.10, 0.20, "platform commission typically 10%-20%"),
    "platform_fee_rate": (0.00, 0.06, "platform service fee typically 0%-6%"),
    "conversion_rate": (0.30, 0.70, "order conversion typically 30%-70%"),
}


@dataclass
class ValidationResult:
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    benchmark_notes: List[str] = field(default_factory=list)

    @property
    def is_valid(self) -> bool:
        return not self.errors


def check_range(field_name: str, value) -> Optional[str]:
    """Return an error message if ``value`` is outside the allowed range, else None."""
    if field_name not in RANGES:
        return None
    low, high = RANGES[field_name]
    try:
        number = float(value)
    except (TypeError, ValueError):
        return f"{field_name} must be a number"
    if number != number:  # NaN check
        return f"{field_name} must be a number"
    if number < low or number > high:
        return f"{field_name}={number:g} is outside the allowed range [{low:g}, {high:g}]"
    return None


def validate_project(project: Project) -> ValidationResult:
    """Run range checks, consistency checks and benchmark comparisons."""
    result = ValidationResult()

    if not str(project.name).strip():
        result.errors.append("Project name must not be empty.")

    for name in RANGES:
        message = check_range(name, getattr(project, name))
        if message:
            result.errors.append(message)

    if not project.categories:
        result.errors.append("At least one category is required.")
    else:
        if any(ratio < 0 for ratio in project.categories.values()):
            result.errors.append("Category ratios must not be negative.")
        total = sum(project.categories.values())
        if abs(total - 1.0) > 0.01:
            result.warnings.append(
                f"Category ratios sum to {total:.2%}, not 100%; forecasts normalise them."
            )

    variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_ratio >= 0.9:
        result.errors.append(
            f"Variable cost ratios total {variable_ratio:.0%} of revenue, leaving almost no contribution."
        )
    elif variable_ratio >= 0.7:
        result.warnings.append(
            f"Variable cost ratios total {variable_ratio:.0%} of revenue; contribution margin is thin."
        )

    if not project.city.strip():
        result.warnings.append("City is not set.")
    if not project.area.strip():
        result.warnings.append("Region/area is not set.")
    if project.longitude == 0 and project.latitude == 0:
        result.warnings.append("Latitude/longitude are not set; location factor is penalised.")
    if project.initial_investment == 0:
        result.warnings.append("Initial investment is zero; payback period will be zero.")

    potential_revenue = (
        project.daily_customers * project.conversion_rate * project.avg_item_price * 30
    )
    fixed_costs = project.monthly_rent + project.monthly_labor_cost + project.monthly_marketing_cost
    if potential_revenue > 0 and fixed_costs > 0.5 * potential_revenue:
        result.warnings.append(
            "Fixed operating costs exceed 50% of potential monthly revenue; check consistency."
        )

    for key, (low, high, description) in BENCHMARKS.items():
        value = float(getattr(project, key))
        if value < low:
            status = "below benchmark"
        elif value > high:
            status = "above benchmark"
        else:
            status = "within benchmark"
        result.benchmark_notes.append(
            f"{key} = {value:.2%} ({status}; {description})"
        )

    return result
