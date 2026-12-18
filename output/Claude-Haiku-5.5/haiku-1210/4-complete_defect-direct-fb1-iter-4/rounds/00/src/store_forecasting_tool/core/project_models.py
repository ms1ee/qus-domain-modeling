"""Data model and validation rules for a chain-restaurant store project."""

from __future__ import annotations

import re
from dataclasses import MISSING, asdict, dataclass, fields
from typing import Any

DEFAULT_PLATFORM_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE = 1.0
BASE_ORDER_CONVERSION = 0.85
DAYS_PER_MONTH = 30

# Exposure multipliers by business district type (location factor).
BUSINESS_CIRCLE_FACTORS: dict[str, float] = {
    "commercial": 1.20,
    "office": 1.15,
    "tourist": 1.25,
    "university": 1.10,
    "transit": 1.15,
    "residential": 1.00,
    "community": 0.90,
    "other": 1.00,
}

# Category name -> (price index relative to average, category match weight).
CATEGORY_PROFILES: dict[str, tuple[float, float]] = {
    "staple": (0.80, 1.00),
    "snack": (0.60, 0.95),
    "beverage": (0.50, 1.05),
    "dessert": (0.70, 1.02),
    "combo": (1.40, 1.10),
    "other": (1.00, 0.90),
}

# Industry benchmark ranges used for warnings only: name -> (low, high, description).
INDUSTRY_BENCHMARKS: dict[str, tuple[float, float, str]] = {
    "ingredient_cost_ratio": (0.28, 0.36, "ingredient cost is typically 28%-36% of item price"),
    "packaging_cost_ratio": (0.02, 0.06, "packaging is typically 2%-6% of item price"),
    "commission_rate": (0.00, 0.18, "delivery commission is typically 0%-18%"),
    "platform_fee_rate": (0.00, 0.06, "platform service fee is typically 0%-6%"),
    "conversion_rate": (0.30, 0.55, "in-store conversion is typically 30%-55%"),
    "avg_item_price": (20.0, 80.0, "average item price is typically 20-80 currency units"),
    "platform_subsidy_rate": (0.00, 0.10, "platform subsidies are typically 0%-10%"),
    "price_elasticity": (0.5, 2.5, "price elasticity is typically 0.5-2.5"),
}

# Hard validation ranges: name -> (low, high).
FIELD_RANGES: dict[str, tuple[float, float]] = {
    "longitude": (-180.0, 180.0),
    "latitude": (-90.0, 90.0),
    "avg_item_price": (0.01, 10000.0),
    "daily_customers": (0.0, 1_000_000.0),
    "conversion_rate": (0.0, 1.0),
    "ingredient_cost_ratio": (0.0, 1.0),
    "packaging_cost_ratio": (0.0, 1.0),
    "monthly_rent": (0.0, 100_000_000.0),
    "monthly_labor_cost": (0.0, 100_000_000.0),
    "monthly_marketing_cost": (0.0, 100_000_000.0),
    "commission_rate": (0.0, 1.0),
    "platform_fee_rate": (0.0, 1.0),
    "initial_investment": (0.0, 10_000_000_000.0),
    "platform_subsidy_rate": (0.0, 0.5),
    "price_elasticity": (0.0, 5.0),
    "category_influence": (0.5, 1.5),
}

NUMERIC_FIELDS: tuple[str, ...] = tuple(FIELD_RANGES)


def clamp(value: float, low: float, high: float) -> float:
    """Clamp a value into the closed interval [low, high]."""
    return max(low, min(high, value))


def get_category_profile(name: str) -> tuple[float, float]:
    """Return (price index, match weight) for a category name."""
    return CATEGORY_PROFILES.get(str(name).strip().lower(), (1.0, 1.0))


def normalize_categories(categories: dict[str, float]) -> dict[str, float]:
    """Normalize category ratios so that they sum to 1. Returns {} if nothing valid."""
    total = sum(max(0.0, float(v)) for v in categories.values())
    if total <= 0:
        return {}
    return {k: max(0.0, float(v)) / total for k, v in categories.items()}


def parse_category_text(text: str) -> dict[str, float]:
    """Parse text such as 'staple:0.5,snack:30%,beverage=0.2' into a category dict."""
    result: dict[str, float] = {}
    for part in re.split(r"[;,]", text or ""):
        part = part.strip()
        if not part:
            continue
        pieces = re.split(r"[:=]", part, maxsplit=1)
        if len(pieces) != 2 or not pieces[0].strip():
            raise ValueError(f"Invalid category entry '{part}'; use the form name:ratio.")
        name = pieces[0].strip()
        raw_ratio = pieces[1].strip()
        is_percent = raw_ratio.endswith("%")
        try:
            ratio = float(raw_ratio.rstrip("%"))
        except ValueError as exc:
            raise ValueError(f"Invalid ratio '{raw_ratio}' for category '{name}'.") from exc
        if is_percent:
            ratio /= 100.0
        result[name] = result.get(name, 0.0) + ratio
    return result


@dataclass
class Project:
    """All inputs describing one store project.

    categories maps category name -> ratio (ratios are normalized before use).
    The three trailing optional fields drive the simulation levers described in the PRD.
    """

    name: str
    city: str
    area: str
    business_circle_type: str
    longitude: float
    latitude: float
    categories: dict[str, float]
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
    platform_subsidy_rate: float = DEFAULT_PLATFORM_SUBSIDY_RATE
    price_elasticity: float = DEFAULT_PRICE_ELASTICITY
    category_influence: float = DEFAULT_CATEGORY_INFLUENCE

    def to_dict(self) -> dict[str, Any]:
        """Serialize the project to a JSON-compatible dictionary."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Project":
        """Build a project from a dictionary, coercing types and checking required fields."""
        known = {f.name: f for f in fields(cls)}
        missing = [n for n, f in known.items() if f.default is MISSING and n not in data]
        if missing:
            raise ValueError(f"Project data is missing required fields: {', '.join(missing)}")
        kwargs: dict[str, Any] = {}
        for name in known:
            if name not in data:
                continue
            value = data[name]
            if name in NUMERIC_FIELDS:
                value = float(value)
            elif name == "categories":
                value = {str(k): float(v) for k, v in dict(value).items()}
            else:
                value = str(value)
            kwargs[name] = value
        return cls(**kwargs)


def validate_project(project: Project) -> tuple[list[str], list[str]]:
    """Validate a project.

    Returns (errors, warnings). Errors are hard range/consistency violations;
    warnings are logical prompts and industry benchmark deviations.
    """
    errors: list[str] = []
    warnings: list[str] = []

    if not str(project.name).strip():
        errors.append("Project name must not be empty.")

    for name, (low, high) in FIELD_RANGES.items():
        value = float(getattr(project, name))
        if not (low <= value <= high):
            errors.append(f"{name}={value} is outside the valid range [{low}, {high}].")

    if not project.categories:
        errors.append("At least one category is required.")
    else:
        for cat, ratio in project.categories.items():
            if not 0.0 <= float(ratio) <= 1.0:
                errors.append(f"Category '{cat}' ratio {ratio} must be between 0 and 1.")
        total = sum(float(v) for v in project.categories.values())
        if abs(total - 1.0) > 0.01:
            warnings.append(
                f"Category ratios sum to {total:.2f}; they should sum to 1.00 "
                "(they will be normalised automatically)."
            )

    if str(project.business_circle_type).strip().lower() not in BUSINESS_CIRCLE_FACTORS:
        warnings.append(
            f"Business district type '{project.business_circle_type}' is not a known type "
            f"({', '.join(BUSINESS_CIRCLE_FACTORS)}); a neutral factor of 1.0 will be used."
        )

    for name, (low, high, description) in INDUSTRY_BENCHMARKS.items():
        value = float(getattr(project, name))
        if not (low <= value <= high):
            warnings.append(
                f"{name}={value} is outside the industry benchmark [{low}, {high}]: {description}."
            )

    variable_ratio_sum = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_ratio_sum >= 1.0:
        errors.append(
            "Variable cost ratios (ingredient + packaging + commission + platform fee) "
            "add up to 100% or more, so the contribution margin is not positive."
        )
    if project.daily_customers == 0:
        warnings.append("daily_customers is 0, so no orders can be forecast.")
    if project.initial_investment == 0:
        warnings.append("Initial investment is zero; the payback period will be reported as 0.")
    if project.monthly_rent + project.monthly_labor_cost > project.avg_item_price * project.daily_customers * 30:
        warnings.append(
            "Rent plus labor exceeds the theoretical monthly revenue at 100% conversion; "
            "please double-check the cost inputs."
        )
    if project.platform_subsidy_rate > 0.2:
        warnings.append("Platform subsidy above 20% is unusually high; the store may bear the cost.")

    return errors, warnings
