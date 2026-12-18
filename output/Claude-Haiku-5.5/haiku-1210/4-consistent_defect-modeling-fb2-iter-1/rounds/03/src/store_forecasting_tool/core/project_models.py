"""Store project data model with range validation and consistency checks."""

from __future__ import annotations

import copy as _copy
import math
from dataclasses import dataclass, field, fields
from typing import Any, Dict, List

from .benchmarks import compare_with_benchmark

DEFAULT_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE = 1.0

RATIO_FIELDS = (
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
)
NON_NEGATIVE_FIELDS = (
    "daily_customers",
    "monthly_rent",
    "monthly_labor_cost",
    "monthly_marketing_cost",
    "initial_investment",
)
NUMERIC_FIELDS = ("longitude", "latitude", "avg_item_price") + RATIO_FIELDS + NON_NEGATIVE_FIELDS

# Numeric parameters in the fixed order in which they are entered.
ENTRY_ORDER = (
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
)
MODEL_PARAMETERS = ("subsidy_rate", "price_elasticity", "category_influence")
SENSITIVITY_FACTORS = ENTRY_ORDER + MODEL_PARAMETERS


def _to_float(value: Any, label: str) -> float:
    try:
        return float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} must be a number, got {value!r}") from exc


@dataclass
class Project:
    """A chain-store project: geography, categories, prices, and cost parameters."""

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
    # Model parameters (not constructor arguments); adjustable after creation.
    subsidy_rate: float = field(default=DEFAULT_SUBSIDY_RATE, init=False)
    price_elasticity: float = field(default=DEFAULT_PRICE_ELASTICITY, init=False)
    category_influence: float = field(default=DEFAULT_CATEGORY_INFLUENCE, init=False)

    def __post_init__(self) -> None:
        self.name = str(self.name).strip()
        self.city = str(self.city).strip()
        self.area = str(self.area).strip()
        self.business_circle_type = str(self.business_circle_type).strip()
        for name in NUMERIC_FIELDS:
            setattr(self, name, _to_float(getattr(self, name), name))
        self.categories = {
            str(key).strip(): _to_float(value, f"category '{key}' proportion")
            for key, value in dict(self.categories).items()
        }
        errors = validate_project_ranges(self)
        if errors:
            raise ValueError("; ".join(errors))

    def set_model_parameter(self, name: str, value: Any) -> None:
        """Set subsidy_rate, price_elasticity or category_influence with validation."""
        if name not in MODEL_PARAMETERS:
            raise ValueError(f"unknown model parameter '{name}'")
        previous = getattr(self, name)
        setattr(self, name, _to_float(value, name))
        errors = validate_project_ranges(self)
        if errors:
            setattr(self, name, previous)
            raise ValueError("; ".join(errors))

    def copy(self) -> "Project":
        return _copy.deepcopy(self)

    def to_dict(self) -> Dict[str, Any]:
        data: Dict[str, Any] = {}
        for item in fields(self):
            value = getattr(self, item.name)
            data[item.name] = dict(value) if item.name == "categories" else value
        return data

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Project":
        init_names = [item.name for item in fields(cls) if item.init]
        missing = [name for name in init_names if name not in data]
        if missing:
            raise ValueError(f"project data is missing fields: {', '.join(missing)}")
        project = cls(**{name: data[name] for name in init_names})
        for name in MODEL_PARAMETERS:
            if name in data:
                project.set_model_parameter(name, data[name])
        return project


def validate_project_ranges(project: Project) -> List[str]:
    """Return a list of range/validity errors (empty when the project is valid)."""
    errors: List[str] = []
    if not project.name:
        errors.append("store name must not be empty")
    for name in NUMERIC_FIELDS:
        if not math.isfinite(getattr(project, name)):
            errors.append(f"{name} must be a finite number")
    if not -90.0 <= project.latitude <= 90.0:
        errors.append("latitude must be within [-90, 90]")
    if not -180.0 <= project.longitude <= 180.0:
        errors.append("longitude must be within [-180, 180]")
    if not project.avg_item_price > 0:
        errors.append("average item price must be greater than 0")
    for name in RATIO_FIELDS:
        if not 0.0 <= getattr(project, name) <= 1.0:
            errors.append(f"{name} must be within [0, 1]")
    for name in NON_NEGATIVE_FIELDS:
        if not getattr(project, name) >= 0.0:
            errors.append(f"{name} must be >= 0")
    for category, ratio in project.categories.items():
        if not 0.0 <= ratio <= 1.0:
            errors.append(f"category '{category}' proportion must be within [0, 1]")
    if not 0.0 <= project.subsidy_rate <= 0.5:
        errors.append("platform subsidy rate must be within [0, 0.5]")
    if not 0.0 < project.price_elasticity <= 5.0:
        errors.append("price elasticity coefficient must be within (0, 5]")
    if not 0.0 < project.category_influence <= 3.0:
        errors.append("category influence factor must be within (0, 3]")
    return errors


def consistency_warnings(project: Project) -> List[str]:
    """Logical consistency prompts and benchmark deviations for the input parameters."""
    warnings: List[str] = []
    if project.categories:
        total = sum(project.categories.values())
        if abs(total - 1.0) > 0.01:
            warnings.append(f"category proportions sum to {total:.2f}, expected 1.00")
    else:
        warnings.append("no categories defined; category match uses a neutral score")
    variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_ratio >= 1.0:
        warnings.append(
            f"variable cost and fee ratios total {variable_ratio:.1%} of price; every order loses money"
        )
    if project.conversion_rate > 0.5:
        warnings.append(f"in-store conversion rate {project.conversion_rate:.1%} is unusually high")
    if project.daily_customers == 0:
        warnings.append("daily exposed customers is zero; no orders can be forecast")
    if project.initial_investment == 0:
        warnings.append("initial investment is zero; payback period will be reported as 0 months")
    for metric in (
        "ingredient_cost_ratio",
        "packaging_cost_ratio",
        "commission_rate",
        "platform_fee_rate",
        "conversion_rate",
    ):
        result = compare_with_benchmark(metric, getattr(project, metric))
        if not result["meets"]:
            relation = "above" if result["direction"] == "max" else "below"
            warnings.append(
                f"{result['label']} is {result['value']:.1%}, {relation} the "
                f"{result['benchmark']:.1%} benchmark"
            )
    return warnings
