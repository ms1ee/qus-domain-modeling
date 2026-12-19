"""Core project data model for a satellite (chain) store."""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field, fields, replace
from datetime import datetime
from typing import Any, Dict, List, Tuple

# Valid ranges for numeric input parameters (inclusive).
FIELD_RANGES: Dict[str, Tuple[float, float]] = {
    "longitude": (-180.0, 180.0),
    "latitude": (-90.0, 90.0),
    "avg_item_price": (1.0, 1000.0),
    "daily_customers": (0.0, 100000.0),
    "conversion_rate": (0.0, 1.0),
    "ingredient_cost_ratio": (0.0, 1.0),
    "packaging_cost_ratio": (0.0, 1.0),
    "monthly_rent": (0.0, 10000000.0),
    "monthly_labor_cost": (0.0, 10000000.0),
    "monthly_marketing_cost": (0.0, 10000000.0),
    "commission_rate": (0.0, 0.5),
    "platform_fee_rate": (0.0, 0.5),
    "initial_investment": (0.0, 100000000.0),
    "platform_subsidy_rate": (0.0, 0.5),
    "price_elasticity_coefficient": (0.0, 10.0),
    "category_influence_factor": (0.1, 5.0),
}

# Default values for parameters that have a sensible default.
DEFAULT_OPTIONAL_VALUES: Dict[str, float] = {
    "monthly_marketing_cost": 0.0,
    "commission_rate": 0.0,
    "platform_fee_rate": 0.0,
    "platform_subsidy_rate": 0.05,
    "price_elasticity_coefficient": 1.5,
    "category_influence_factor": 1.0,
}


def _now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


@dataclass
class Project:
    """A store feasibility project with all business inputs."""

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
    platform_subsidy_rate: float = 0.05
    price_elasticity_coefficient: float = 1.5
    category_influence_factor: float = 1.0
    created_at: str = field(default_factory=_now_iso)
    last_saved_at: str = ""

    def validate(self) -> List[str]:
        """Run range checks (errors) and logical consistency checks (warnings).

        Returns a list of warning messages. Raises ValueError if any hard error exists.
        """
        errors: List[str] = []
        warnings: List[str] = []

        if not str(self.name).strip():
            errors.append("Project name must not be empty.")
        for text_field in ("city", "area", "business_circle_type"):
            if not str(getattr(self, text_field)).strip():
                errors.append(f"{text_field} must not be empty.")

        for name, (low, high) in FIELD_RANGES.items():
            raw = getattr(self, name)
            try:
                value = float(raw)
            except (TypeError, ValueError):
                errors.append(f"{name} must be a number (got {raw!r}).")
                continue
            if not math.isfinite(value):
                errors.append(f"{name} must be a finite number.")
            elif not (low <= value <= high):
                errors.append(f"{name} must be between {low} and {high} (got {value}).")

        if not self.categories:
            errors.append("At least one product category is required.")
        else:
            total = 0.0
            for cat_name, ratio in self.categories.items():
                try:
                    ratio_value = float(ratio)
                except (TypeError, ValueError):
                    errors.append(f"Category '{cat_name}' proportion must be a number.")
                    continue
                if not (0.0 <= ratio_value <= 1.0):
                    errors.append(f"Category '{cat_name}' proportion must be between 0 and 1.")
                total += ratio_value
            if abs(total - 1.0) > 0.01:
                warnings.append(
                    f"Category proportions sum to {total:.3f}, expected 1.000; "
                    "they will be normalized in calculations."
                )

        # Logical consistency prompts.
        cost_ratio = (
            float(self.ingredient_cost_ratio)
            + float(self.packaging_cost_ratio)
            + float(self.commission_rate)
            + float(self.platform_fee_rate)
        )
        if cost_ratio >= 0.8:
            warnings.append(
                f"Variable cost ratios total {cost_ratio:.0%} of revenue; "
                "the store is unlikely to be profitable."
            )
        if float(self.conversion_rate) > 0.6:
            warnings.append("In-store conversion rate above 60% is unusually high.")
        if float(self.platform_subsidy_rate) > 0.2:
            warnings.append("Platform subsidy rate above 20% will severely erode unit price.")
        if float(self.initial_investment) == 0 and float(self.monthly_rent) > 0:
            warnings.append("Initial investment is zero although rent is charged; please verify.")

        if errors:
            raise ValueError("; ".join(errors))
        return warnings

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Project":
        known = {f.name for f in fields(cls)}
        kwargs = {k: v for k, v in data.items() if k in known}
        if "categories" in kwargs and kwargs["categories"] is not None:
            kwargs["categories"] = {str(k): float(v) for k, v in dict(kwargs["categories"]).items()}
        return cls(**kwargs)

    def copy_with(self, **changes: Any) -> "Project":
        """Return a copy of this project with the given fields replaced."""
        return replace(self, **changes)
