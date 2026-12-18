"""Project data model for the store forecasting tool."""

from __future__ import annotations

import math
from datetime import datetime
from typing import Any, Dict, List, Mapping

DEFAULT_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE = 1.0
CATEGORY_SUM_TOLERANCE = 0.01

BUSINESS_CIRCLE_TYPES = (
    "commercial",
    "office",
    "residential",
    "university",
    "tourist",
    "transit",
    "mixed",
)

# Fields expressed as fractions (0.30 == 30%).
RATIO_FIELDS = (
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
    "subsidy_rate",
)

# Range checks: field -> (minimum, maximum), inclusive.
FIELD_RULES: Dict[str, tuple] = {
    "longitude": (-180.0, 180.0),
    "latitude": (-90.0, 90.0),
    "avg_item_price": (0.01, 10000.0),
    "daily_customers": (1.0, 1000000.0),
    "conversion_rate": (0.0, 1.0),
    "ingredient_cost_ratio": (0.0, 1.0),
    "packaging_cost_ratio": (0.0, 0.5),
    "monthly_rent": (0.0, 1e8),
    "monthly_labor_cost": (0.0, 1e8),
    "monthly_marketing_cost": (0.0, 1e8),
    "commission_rate": (0.0, 0.5),
    "platform_fee_rate": (0.0, 0.5),
    "initial_investment": (0.0, 1e10),
    "subsidy_rate": (0.0, 0.5),
    "price_elasticity": (0.0, 5.0),
    "category_influence": (0.5, 1.5),
}

FIELD_LABELS: Dict[str, str] = {
    "name": "Project name",
    "city": "City",
    "area": "Region (area)",
    "business_circle_type": "Business district type",
    "longitude": "Longitude",
    "latitude": "Latitude",
    "categories": "Category proportions",
    "avg_item_price": "Average item price (CNY)",
    "daily_customers": "Daily customers (passing traffic)",
    "conversion_rate": "In-store conversion rate",
    "ingredient_cost_ratio": "Ingredient cost ratio",
    "packaging_cost_ratio": "Packaging cost ratio",
    "monthly_rent": "Monthly rent (CNY)",
    "monthly_labor_cost": "Monthly core labor cost (CNY)",
    "monthly_marketing_cost": "Monthly marketing cost (CNY)",
    "commission_rate": "Platform commission rate",
    "platform_fee_rate": "Platform fee rate",
    "initial_investment": "Initial investment (CNY)",
    "subsidy_rate": "Platform subsidy rate",
    "price_elasticity": "Price elasticity coefficient",
    "category_influence": "Category influence factor",
}

# Numeric inputs in the order they are entered.
NUMERIC_INPUT_FIELDS = (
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
)

FORECAST_SETTING_FIELDS = ("subsidy_rate", "price_elasticity", "category_influence")

CONSTRUCTOR_FIELDS = (
    "name",
    "city",
    "area",
    "business_circle_type",
    "longitude",
    "latitude",
    "categories",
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


def _check_range(field: str, value: float) -> None:
    """Raise ValueError when a numeric input is non-finite or outside its allowed range."""
    low, high = FIELD_RULES[field]
    label = FIELD_LABELS.get(field, field)
    if not math.isfinite(value):
        raise ValueError(f"{label} must be a finite number, got {value}.")
    if value < low or value > high:
        raise ValueError(f"{label} must be within [{low}, {high}], got {value}.")


class Project:
    """A satellite store project: inputs, forecast settings and metadata."""

    def __init__(
        self,
        name,
        city,
        area,
        business_circle_type,
        longitude,
        latitude,
        categories,
        avg_item_price,
        daily_customers,
        conversion_rate,
        ingredient_cost_ratio,
        packaging_cost_ratio,
        monthly_rent,
        monthly_labor_cost,
        monthly_marketing_cost,
        commission_rate,
        platform_fee_rate,
        initial_investment,
    ):
        self.name = str(name).strip()
        self.city = str(city).strip()
        self.area = str(area).strip()
        self.business_circle_type = str(business_circle_type).strip()
        self.longitude = float(longitude)
        self.latitude = float(latitude)
        self.categories = {str(k).strip(): float(v) for k, v in dict(categories).items()}
        self.avg_item_price = float(avg_item_price)
        self.daily_customers = float(daily_customers)
        self.conversion_rate = float(conversion_rate)
        self.ingredient_cost_ratio = float(ingredient_cost_ratio)
        self.packaging_cost_ratio = float(packaging_cost_ratio)
        self.monthly_rent = float(monthly_rent)
        self.monthly_labor_cost = float(monthly_labor_cost)
        self.monthly_marketing_cost = float(monthly_marketing_cost)
        self.commission_rate = float(commission_rate)
        self.platform_fee_rate = float(platform_fee_rate)
        self.initial_investment = float(initial_investment)

        # Range checks on every numeric input.
        for field in NUMERIC_INPUT_FIELDS:
            _check_range(field, getattr(self, field))

        # Forecast settings (adjustable after creation).
        self.subsidy_rate = DEFAULT_SUBSIDY_RATE
        self.price_elasticity = DEFAULT_PRICE_ELASTICITY
        self.category_influence = DEFAULT_CATEGORY_INFLUENCE

        # Metadata.
        self.file_path = None
        self.created_at = datetime.now()
        self.last_saved_at = None

    # ------------------------------------------------------------------ #
    # Derived helpers
    # ------------------------------------------------------------------ #
    def normalized_categories(self) -> Dict[str, float]:
        """Return category proportions scaled to sum to 1."""
        positive = {k: max(v, 0.0) for k, v in self.categories.items()}
        total = sum(positive.values())
        if total <= 0:
            return {k: 0.0 for k in positive}
        return {k: v / total for k, v in positive.items()}

    def validate(self) -> List[str]:
        """Return a list of blocking validation errors (empty when valid)."""
        errors: List[str] = []
        if not self.name:
            errors.append("Project name must not be empty.")
        if not self.categories:
            errors.append("At least one category proportion is required.")
        for cat, ratio in self.categories.items():
            if not math.isfinite(ratio) or ratio < 0 or ratio > 1:
                errors.append(f"Category '{cat}' proportion must be between 0 and 1.")
        for field, (low, high) in FIELD_RULES.items():
            value = getattr(self, field)
            label = FIELD_LABELS.get(field, field)
            if value is None or not math.isfinite(value):
                errors.append(f"{label} must be a finite number.")
            elif value < low or value > high:
                errors.append(f"{label} must be within [{low}, {high}], got {value}.")
        return errors

    def consistency_warnings(self) -> List[str]:
        """Return logical consistency prompts (non-blocking)."""
        warnings: List[str] = []
        if self.categories:
            total = sum(self.categories.values())
            if abs(total - 1.0) > CATEGORY_SUM_TOLERANCE:
                warnings.append(
                    f"Category proportions sum to {total:.1%} instead of 100%; they will be normalized."
                )
        if self.business_circle_type.lower() not in BUSINESS_CIRCLE_TYPES:
            warnings.append(
                "Business district type is not a standard type: "
                + ", ".join(BUSINESS_CIRCLE_TYPES)
                + "."
            )
        variable_ratio = (
            self.ingredient_cost_ratio
            + self.packaging_cost_ratio
            + self.commission_rate
            + self.platform_fee_rate
        )
        if variable_ratio >= 0.9:
            warnings.append(
                f"Variable cost ratios total {variable_ratio:.0%} of price; the store is very unlikely to be profitable."
            )
        if self.conversion_rate > 0.6:
            warnings.append("In-store conversion rate above 60% is unusually high; please verify.")
        if self.daily_customers < 50:
            warnings.append("Daily customer traffic below 50 is unusually low for a satellite store.")
        if self.subsidy_rate > 0.2:
            warnings.append("A platform subsidy rate above 20% is unusually deep; please verify.")
        if self.monthly_labor_cost + self.monthly_rent > 0 and self.avg_item_price <= 0:
            warnings.append("Average item price must be positive for profit calculations.")
        return warnings

    # ------------------------------------------------------------------ #
    # Serialization
    # ------------------------------------------------------------------ #
    def to_dict(self) -> Dict[str, Any]:
        data: Dict[str, Any] = {field: getattr(self, field) for field in CONSTRUCTOR_FIELDS}
        data["categories"] = dict(self.categories)
        for field in FORECAST_SETTING_FIELDS:
            data[field] = getattr(self, field)
        data["created_at"] = self.created_at.isoformat(timespec="seconds")
        data["last_saved_at"] = (
            self.last_saved_at.isoformat(timespec="seconds") if self.last_saved_at else None
        )
        return data

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Project":
        kwargs = {field: data[field] for field in CONSTRUCTOR_FIELDS}
        project = cls(**kwargs)
        for field in FORECAST_SETTING_FIELDS:
            if field in data and data[field] is not None:
                setattr(project, field, float(data[field]))
        created = data.get("created_at")
        if created:
            project.created_at = datetime.fromisoformat(str(created))
        saved = data.get("last_saved_at")
        if saved:
            project.last_saved_at = datetime.fromisoformat(str(saved))
        return project

    def __repr__(self) -> str:
        return f"Project(name={self.name!r}, city={self.city!r}, area={self.area!r})"
