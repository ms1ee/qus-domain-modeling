"""Range checks, logical consistency prompts and industry benchmarks."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional

from .project_models import Project


@dataclass(frozen=True)
class ValidationRule:
    """Allowed range and consistency prompt for one metric."""

    metric_name: str
    min_value: Optional[float]
    max_value: Optional[float]
    consistency_prompt: str = ""


@dataclass(frozen=True)
class Benchmark:
    """Industry reference value for one metric."""

    metric_name: str
    industry_value: float
    description: str = ""


VALIDATION_RULES: Dict[str, ValidationRule] = {
    "longitude": ValidationRule(
        "longitude", -180.0, 180.0, "Longitude must lie within [-180, 180]."
    ),
    "latitude": ValidationRule(
        "latitude", -90.0, 90.0, "Latitude must lie within [-90, 90]."
    ),
    "avg_item_price": ValidationRule(
        "avg_item_price",
        1.0,
        500.0,
        "Average item price is outside the usual 1-500 CNY range; confirm the price list.",
    ),
    "daily_customers": ValidationRule(
        "daily_customers",
        0.0,
        20000.0,
        "Daily exposure traffic is unusually high for a satellite store.",
    ),
    "conversion_rate": ValidationRule(
        "conversion_rate",
        0.0,
        1.0,
        "Conversion rate must be between 0% and 100%.",
    ),
    "ingredient_cost_ratio": ValidationRule(
        "ingredient_cost_ratio",
        0.0,
        0.9,
        "Ingredient cost above 90% of revenue is implausible.",
    ),
    "packaging_cost_ratio": ValidationRule(
        "packaging_cost_ratio",
        0.0,
        0.3,
        "Packaging cost above 30% of revenue is implausible.",
    ),
    "commission_rate": ValidationRule(
        "commission_rate",
        0.0,
        0.5,
        "Platform commission above 50% is unusual; check the contract terms.",
    ),
    "platform_fee_rate": ValidationRule(
        "platform_fee_rate",
        0.0,
        0.2,
        "Platform fee above 20% is unusual; check the contract terms.",
    ),
    "monthly_rent": ValidationRule(
        "monthly_rent", 0.0, 1_000_000.0, "Monthly rent must be non-negative and realistic."
    ),
    "monthly_labor_cost": ValidationRule(
        "monthly_labor_cost",
        0.0,
        1_000_000.0,
        "Monthly labor cost must be non-negative and realistic.",
    ),
    "monthly_marketing_cost": ValidationRule(
        "monthly_marketing_cost",
        0.0,
        500_000.0,
        "Monthly marketing cost must be non-negative and realistic.",
    ),
    "initial_investment": ValidationRule(
        "initial_investment",
        0.0,
        10_000_000.0,
        "Initial investment must be non-negative and realistic.",
    ),
    "subsidy_rate": ValidationRule(
        "subsidy_rate", 0.0, 0.5, "Platform subsidy rate should be between 0% and 50%."
    ),
    "price_elasticity": ValidationRule(
        "price_elasticity", 0.0, 10.0, "Price elasticity should be between 0 and 10."
    ),
}

BENCHMARKS: Dict[str, Benchmark] = {
    "conversion_rate": Benchmark(
        "conversion_rate", 0.35, "Typical order conversion of satellite stores"
    ),
    "ingredient_cost_ratio": Benchmark(
        "ingredient_cost_ratio", 0.30, "Typical ingredient cost share of revenue"
    ),
    "packaging_cost_ratio": Benchmark(
        "packaging_cost_ratio", 0.04, "Typical packaging cost share of revenue"
    ),
    "commission_rate": Benchmark(
        "commission_rate", 0.18, "Typical delivery platform commission"
    ),
    "platform_fee_rate": Benchmark(
        "platform_fee_rate", 0.02, "Typical payment and platform service fee"
    ),
    "labor_cost_ratio": Benchmark(
        "labor_cost_ratio", 0.25, "Typical labor cost share of monthly revenue (derived)"
    ),
    "rent_cost_ratio": Benchmark(
        "rent_cost_ratio", 0.10, "Typical rent share of monthly revenue (derived)"
    ),
}


def check_ranges(project: Project) -> List[str]:
    """Return error messages for values outside their allowed ranges."""
    errors: List[str] = []
    for attribute, rule in VALIDATION_RULES.items():
        value = getattr(project, attribute, None)
        if value is None:
            continue
        if rule.min_value is not None and value < rule.min_value:
            errors.append(
                f"{attribute} = {value} is below the minimum {rule.min_value}. "
                f"{rule.consistency_prompt}"
            )
        if rule.max_value is not None and value > rule.max_value:
            errors.append(
                f"{attribute} = {value} is above the maximum {rule.max_value}. "
                f"{rule.consistency_prompt}"
            )
    if not project.name.strip():
        errors.append("Store name must not be empty.")
    return errors


def check_consistency(project: Project) -> List[str]:
    """Return logical consistency warnings for the project inputs."""
    warnings: List[str] = []
    if not project.categories:
        warnings.append(
            "No category composition entered; the category match factor defaults to 1.0."
        )
    else:
        total = sum(project.categories.values())
        if abs(total - 1.0) > 0.01:
            warnings.append(
                f"Category proportions total {total * 100:.1f}%, expected 100%. "
                "Adjust the proportions or normalise them."
            )
        for name, share in project.categories.items():
            if share < 0 or share > 1:
                warnings.append(f"Category '{name}' has an invalid proportion {share}.")

    variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if 0.8 <= variable_ratio < 1.0:
        warnings.append(
            f"Variable cost ratios total {variable_ratio * 100:.1f}% of revenue, "
            "leaving very little contribution margin. Please confirm these inputs."
        )
    if project.conversion_rate > 0.8:
        warnings.append(
            "Conversion rate above 80% is unusually high; confirm the data source."
        )
    if project.longitude == 0 and project.latitude == 0:
        warnings.append("Coordinates are (0, 0); please check the location input.")
    if project.initial_investment == 0:
        warnings.append("Initial investment is zero; payback period will read as 0 months.")
    return warnings


def compare_with_benchmarks(project: Project) -> List[str]:
    """Compare critical metrics with industry benchmark values."""
    lines: List[str] = []
    for metric, benchmark in BENCHMARKS.items():
        if not hasattr(project, metric):
            continue
        value = float(getattr(project, metric))
        if metric == "conversion_rate":
            direction = "below" if value < benchmark.industry_value else "at or above"
        else:
            direction = "above" if value > benchmark.industry_value else "at or below"
        lines.append(
            f"{metric} = {value * 100:.1f}% is {direction} the industry benchmark "
            f"of {benchmark.industry_value * 100:.1f}% ({benchmark.description})."
        )
    return lines


def validate_project(project: Project) -> Dict[str, List[str]]:
    """Run all validation checks and return errors, warnings and benchmarks."""
    errors = check_ranges(project)
    warnings = check_consistency(project)

    variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_ratio >= 1.0:
        errors.append(
            f"Variable cost ratios total {variable_ratio * 100:.1f}% of revenue, "
            "which leaves no contribution margin."
        )
    return {
        "errors": errors,
        "warnings": warnings,
        "benchmarks": compare_with_benchmarks(project),
    }
