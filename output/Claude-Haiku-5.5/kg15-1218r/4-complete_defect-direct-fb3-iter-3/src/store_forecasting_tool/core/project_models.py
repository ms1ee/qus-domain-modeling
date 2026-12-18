"""Project data model: input parameters, range checks, consistency checks and industry benchmarks."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, fields
from typing import Any

DAYS_PER_MONTH = 30

KNOWN_BUSINESS_CIRCLE_TYPES = (
    "commercial",
    "residential",
    "office",
    "university",
    "tourist",
    "transport hub",
    "mixed",
)

# Industry-standard benchmark ranges (min, max) for critical metrics.
INDUSTRY_BENCHMARKS = {
    "avg_item_price": (20.0, 60.0),
    "conversion_rate": (0.30, 0.50),
    "ingredient_cost_ratio": (0.28, 0.35),
    "packaging_cost_ratio": (0.02, 0.05),
    "commission_rate": (0.05, 0.18),
    "platform_fee_rate": (0.00, 0.06),
    "rent_cost_ratio": (0.06, 0.12),
    "labor_cost_ratio": (0.20, 0.30),
}

# Inclusive hard range checks for numeric inputs.
NUMERIC_RANGES = {
    "longitude": (-180.0, 180.0),
    "latitude": (-90.0, 90.0),
    "avg_item_price": (0.01, 1000.0),
    "daily_customers": (0.0, 1_000_000.0),
    "conversion_rate": (0.0, 1.0),
    "ingredient_cost_ratio": (0.0, 1.0),
    "packaging_cost_ratio": (0.0, 1.0),
    "monthly_rent": (0.0, 100_000_000.0),
    "monthly_labor_cost": (0.0, 100_000_000.0),
    "monthly_marketing_cost": (0.0, 100_000_000.0),
    "commission_rate": (0.0, 1.0),
    "platform_fee_rate": (0.0, 1.0),
    "initial_investment": (0.0, 1_000_000_000.0),
}
NUMERIC_FIELDS = tuple(NUMERIC_RANGES)
TEXT_FIELDS = ("name", "city", "area", "business_circle_type")


def normalize_categories(raw: Any) -> dict[str, float]:
    """Convert a category mapping into {name: float ratio}."""
    if raw is None:
        return {}
    if not isinstance(raw, Mapping):
        raise ValueError("categories must be a mapping of category name to ratio")
    result: dict[str, float] = {}
    for key, value in raw.items():
        name = str(key).strip()
        if not name:
            raise ValueError("category names must not be empty")
        try:
            result[name] = float(value)
        except (TypeError, ValueError):
            raise ValueError(f"category '{name}' ratio must be a number, got {value!r}") from None
    return result


@dataclass
class Project:
    """A chain-store project with location, category mix, cost and investment parameters."""

    name: str
    city: str
    area: str
    business_circle_type: str
    longitude: float
    latitude: float
    categories: dict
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

    def __post_init__(self) -> None:
        for field_name in TEXT_FIELDS:
            value = getattr(self, field_name)
            setattr(self, field_name, "" if value is None else str(value).strip())
        for field_name in NUMERIC_FIELDS:
            value = getattr(self, field_name)
            try:
                setattr(self, field_name, float(value))
            except (TypeError, ValueError):
                raise ValueError(f"{field_name} must be a number, got {value!r}") from None
        self.categories = normalize_categories(self.categories)
        errors = self.validate()
        if errors:
            raise ValueError("; ".join(errors))

    def validate(self) -> list[str]:
        """Return hard range-check errors (empty list when valid)."""
        errors: list[str] = []
        if not self.name:
            errors.append("name must not be empty")
        for field_name, (low, high) in NUMERIC_RANGES.items():
            value = getattr(self, field_name)
            if not (low <= value <= high):
                errors.append(f"{field_name} must be between {low} and {high} (got {value})")
        for key, ratio in self.categories.items():
            if not (0.0 <= ratio <= 1.0):
                errors.append(f"category '{key}' ratio must be between 0 and 1 (got {ratio})")
        return errors

    def monthly_revenue_estimate(self) -> float:
        """Rough monthly revenue based on exposure, conversion and price (used for consistency checks)."""
        return self.daily_customers * self.conversion_rate * self.avg_item_price * DAYS_PER_MONTH

    def consistency_warnings(self) -> list[str]:
        """Return logical-consistency prompts and industry benchmark deviations."""
        warnings: list[str] = []
        if self.business_circle_type.lower() not in KNOWN_BUSINESS_CIRCLE_TYPES:
            warnings.append(
                f"business district type '{self.business_circle_type}' is not one of "
                f"{', '.join(KNOWN_BUSINESS_CIRCLE_TYPES)}"
            )
        if self.categories:
            total = sum(self.categories.values())
            if abs(total - 1.0) > 0.01:
                warnings.append(f"category ratios sum to {total:.2f}; they should sum to 1.00")
        else:
            warnings.append("no category composition provided")

        cost_ratio_sum = (
            self.ingredient_cost_ratio
            + self.packaging_cost_ratio
            + self.commission_rate
            + self.platform_fee_rate
        )
        if cost_ratio_sum >= 0.9:
            warnings.append(
                f"variable cost ratios total {cost_ratio_sum:.0%}, leaving almost no contribution margin"
            )
        if self.conversion_rate > 0 and self.daily_customers == 0:
            warnings.append("conversion rate is set but daily customer exposure is zero")

        revenue = self.monthly_revenue_estimate()
        if revenue <= 0:
            warnings.append("estimated monthly revenue is zero; check exposure, conversion and price")
        else:
            rent_ratio = self.monthly_rent / revenue
            low, high = INDUSTRY_BENCHMARKS["rent_cost_ratio"]
            if rent_ratio > high:
                warnings.append(
                    f"rent is {rent_ratio:.1%} of estimated revenue, above the benchmark of {high:.0%}"
                )
            labor_ratio = self.monthly_labor_cost / revenue
            low, high = INDUSTRY_BENCHMARKS["labor_cost_ratio"]
            if labor_ratio > high:
                warnings.append(
                    f"labor cost is {labor_ratio:.1%} of estimated revenue, above the benchmark of {high:.0%}"
                )

        for key, value in (
            ("avg_item_price", self.avg_item_price),
            ("conversion_rate", self.conversion_rate),
            ("ingredient_cost_ratio", self.ingredient_cost_ratio),
            ("packaging_cost_ratio", self.packaging_cost_ratio),
            ("commission_rate", self.commission_rate),
            ("platform_fee_rate", self.platform_fee_rate),
        ):
            low, high = INDUSTRY_BENCHMARKS[key]
            if not (low <= value <= high):
                warnings.append(
                    f"{key} = {value:g} is outside the industry benchmark range {low:g}-{high:g}"
                )
        return warnings

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a plain dictionary (JSON friendly)."""
        data: dict[str, Any] = {}
        for item in fields(self):
            value = getattr(self, item.name)
            data[item.name] = dict(value) if item.name == "categories" else value
        return data

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Project":
        """Build a project from a dictionary, validating all fields."""
        names = [item.name for item in fields(cls)]
        missing = [name for name in names if name not in data]
        if missing:
            raise ValueError(f"missing project fields: {', '.join(missing)}")
        return cls(**{name: data[name] for name in names})
