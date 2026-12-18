"""Store project data model, parameter validation and industry benchmarks."""

from __future__ import annotations

import dataclasses
import math
from dataclasses import dataclass
from typing import Any, Dict, List, Tuple

CATEGORY_SUM_TOLERANCE = 0.01

# Industry-standard benchmark ranges (low, high) for critical metrics.
BENCHMARKS: Dict[str, Tuple[float, float]] = {
    "conversion_rate": (0.05, 0.20),
    "ingredient_cost_ratio": (0.25, 0.35),
    "packaging_cost_ratio": (0.03, 0.08),
    "commission_rate": (0.05, 0.18),
    "platform_fee_rate": (0.03, 0.08),
    "subsidy_rate": (0.00, 0.10),
}

# Hard range checks (low, high) for numeric parameters.
RANGE_RULES: Dict[str, Tuple[float, float]] = {
    "longitude": (-180.0, 180.0),
    "latitude": (-90.0, 90.0),
    "avg_item_price": (0.01, 10000.0),
    "daily_customers": (0.0, 100000.0),
    "conversion_rate": (0.0, 1.0),
    "ingredient_cost_ratio": (0.0, 1.0),
    "packaging_cost_ratio": (0.0, 1.0),
    "monthly_rent": (0.0, 1e9),
    "monthly_labor_cost": (0.0, 1e9),
    "monthly_marketing_cost": (0.0, 1e9),
    "commission_rate": (0.0, 1.0),
    "platform_fee_rate": (0.0, 1.0),
    "initial_investment": (0.0, 1e10),
    "subsidy_rate": (0.0, 1.0),
    "price_elasticity": (0.0, 10.0),
    "category_influence": (0.0, 5.0),
}

NUMERIC_FIELDS: Tuple[str, ...] = (
    "longitude",
    "latitude",
    "avg_item_price",
    "daily_customers",
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "monthly_rent",
    "monthly_labor_cost",
    "monthly_marketing_cost",
    "commission_rate",
    "platform_fee_rate",
    "initial_investment",
    "subsidy_rate",
    "price_elasticity",
    "category_influence",
)

TEXT_FIELDS: Tuple[str, ...] = ("name", "city", "area", "business_circle_type")


@dataclass
class Project:
    """A single store project with all input parameters.

    The last three fields (subsidy_rate, price_elasticity, category_influence)
    are optional forecasting knobs with defaults from the PRD.
    """

    name: str
    city: str
    area: str
    business_circle_type: str
    longitude: float
    latitude: float
    categories: Dict[str, float]
    avg_item_price: float
    daily_customers: float
    conversion_rate: float
    ingredient_cost_ratio: float
    packaging_cost_ratio: float
    monthly_rent: float
    monthly_labor_cost: float
    monthly_marketing_cost: float
    commission_rate: float
    platform_fee_rate: float
    initial_investment: float
    subsidy_rate: float = 0.05
    price_elasticity: float = 1.5
    category_influence: float = 1.0

    def to_dict(self) -> Dict[str, Any]:
        """Return a plain dictionary representation (JSON-serializable)."""
        return dataclasses.asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Project":
        """Build a Project from a dictionary, ignoring unknown keys."""
        known = {f.name for f in dataclasses.fields(cls)}
        kwargs = {k: v for k, v in data.items() if k in known}
        for key in NUMERIC_FIELDS:
            if key in kwargs:
                kwargs[key] = float(kwargs[key])
        for key in TEXT_FIELDS:
            if key in kwargs:
                kwargs[key] = str(kwargs[key])
        if "categories" in kwargs:
            kwargs["categories"] = {
                str(k): float(v) for k, v in dict(kwargs["categories"]).items()
            }
        return cls(**kwargs)

    def copy_with(self, **changes: Any) -> "Project":
        """Return a new Project with the given fields replaced."""
        data = self.to_dict()
        data.update(changes)
        return Project.from_dict(data)


def validate_project(project: Project) -> Tuple[List[str], List[str]]:
    """Validate a project.

    Returns (errors, warnings). Errors are range violations that must be fixed;
    warnings are logical-consistency prompts and benchmark deviations.
    """
    errors: List[str] = []
    warnings: List[str] = []

    if not str(project.name).strip():
        errors.append("Project name must not be empty.")

    for field_name, (low, high) in RANGE_RULES.items():
        value = float(getattr(project, field_name))
        if not math.isfinite(value) or not (low <= value <= high):
            errors.append(f"{field_name} = {value} is outside the allowed range [{low}, {high}].")

    if not project.categories:
        errors.append("At least one category is required.")
    else:
        for cat, ratio in project.categories.items():
            if not (0.0 <= ratio <= 1.0):
                errors.append(f"Category '{cat}' ratio {ratio} is outside [0, 1].")
        total = sum(project.categories.values())
        if abs(total - 1.0) > CATEGORY_SUM_TOLERANCE:
            warnings.append(f"Category ratios sum to {total:.2f}, expected 1.00.")

    variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_ratio >= 1.0:
        warnings.append(
            f"Variable cost ratios total {variable_ratio:.0%} of item price; "
            "the store cannot generate contribution margin."
        )

    if project.subsidy_rate > 0 and project.platform_fee_rate == 0:
        warnings.append("Platform subsidy is set but platform fee rate is 0; check the consistency of inputs.")

    if project.monthly_rent == 0 and project.initial_investment > 0:
        warnings.append("Initial investment is positive but monthly rent is 0; confirm the premises cost.")

    for key, (low, high) in BENCHMARKS.items():
        value = float(getattr(project, key))
        if value < low or value > high:
            warnings.append(
                f"{key} = {value:.2%} is outside the industry benchmark [{low:.0%}, {high:.0%}]."
            )

    return errors, warnings
