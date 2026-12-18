"""Project data model for a satellite (chain) store feasibility study."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field, fields, replace
from typing import Any, Dict, List, Tuple

KNOWN_BUSINESS_CIRCLE_TYPES: Tuple[str, ...] = (
    "commercial",
    "office",
    "campus",
    "transport_hub",
    "tourist",
    "residential",
    "community",
)

TEXT_FIELDS: Tuple[str, ...] = ("name", "city", "area", "business_circle_type")
COORDINATE_FIELDS: Tuple[str, ...] = ("longitude", "latitude")
RATIO_FIELDS: Tuple[str, ...] = (
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
)
COST_AMOUNT_FIELDS: Tuple[str, ...] = (
    "monthly_rent",
    "monthly_labor_cost",
    "monthly_marketing_cost",
    "initial_investment",
)
NUMERIC_FIELDS: Tuple[str, ...] = (
    COORDINATE_FIELDS
    + ("avg_item_price", "daily_customers")
    + RATIO_FIELDS
    + COST_AMOUNT_FIELDS
)


@dataclass
class Project:
    """A satellite store project.

    ``categories`` maps a category name to its proportion of the menu
    (fractions that should add up to 1.0).
    Ratio fields are fractions (0.30 means 30%).
    """

    name: str
    city: str = ""
    area: str = ""
    business_circle_type: str = ""
    longitude: float = 0.0
    latitude: float = 0.0
    categories: Dict[str, float] = field(default_factory=dict)
    avg_item_price: float = 0.0
    daily_customers: float = 0.0
    conversion_rate: float = 0.0
    ingredient_cost_ratio: float = 0.0
    packaging_cost_ratio: float = 0.0
    monthly_rent: float = 0.0
    monthly_labor_cost: float = 0.0
    monthly_marketing_cost: float = 0.0
    commission_rate: float = 0.0
    platform_fee_rate: float = 0.0
    initial_investment: float = 0.0

    # ------------------------------------------------------------------ #
    # Serialization helpers
    # ------------------------------------------------------------------ #
    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable dictionary of the project."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Project":
        """Build a project from a dictionary (e.g. parsed JSON)."""
        known = {f.name for f in fields(cls)}
        kwargs: Dict[str, Any] = {}
        for key, value in data.items():
            if key not in known:
                continue
            if key in TEXT_FIELDS:
                kwargs[key] = "" if value is None else str(value)
            elif key == "categories":
                raw = value or {}
                kwargs[key] = {str(k): float(v) for k, v in raw.items()}
            else:
                kwargs[key] = 0.0 if value in (None, "") else float(value)
        if "name" not in kwargs or not str(kwargs["name"]).strip():
            raise ValueError("Project data is missing a 'name'.")
        return cls(**kwargs)

    def copy_with(self, **changes: Any) -> "Project":
        """Return a copy of the project with some attributes replaced."""
        base: Dict[str, Any] = {"categories": dict(self.categories)}
        base.update(changes)
        if isinstance(base.get("categories"), dict):
            base["categories"] = dict(base["categories"])
        return replace(self, **base)

    # ------------------------------------------------------------------ #
    # Validation
    # ------------------------------------------------------------------ #
    def validate(self) -> Tuple[List[str], List[str]]:
        """Run range checks and logical consistency checks.

        Returns ``(errors, warnings)``. Projects with errors must not be analysed.
        """
        errors: List[str] = []
        warnings: List[str] = []

        if not str(self.name).strip():
            errors.append("Project name must not be empty.")

        if not -90.0 <= self.latitude <= 90.0:
            errors.append(f"Latitude {self.latitude} is outside the range [-90, 90].")
        if not -180.0 <= self.longitude <= 180.0:
            errors.append(f"Longitude {self.longitude} is outside the range [-180, 180].")

        circle = self.business_circle_type.strip().lower()
        if not circle:
            warnings.append("Business district type is not set; a neutral location factor (1.0) is used.")
        elif circle not in KNOWN_BUSINESS_CIRCLE_TYPES:
            warnings.append(
                f"Business district type '{self.business_circle_type}' is not a known type "
                f"({', '.join(KNOWN_BUSINESS_CIRCLE_TYPES)}); a neutral location factor is used."
            )

        if self.avg_item_price <= 0:
            errors.append("Average item price must be greater than 0.")
        if self.daily_customers < 0:
            errors.append("Daily customers must not be negative.")
        if not 0.0 < self.conversion_rate <= 1.0:
            errors.append("Conversion rate must be in (0, 1]; enter it as a fraction, e.g. 0.30.")

        for name in RATIO_FIELDS:
            value = float(getattr(self, name))
            if not 0.0 <= value <= 1.0:
                errors.append(f"{name} must be between 0 and 1 (enter 0.30 for 30%).")

        for name in COST_AMOUNT_FIELDS:
            if float(getattr(self, name)) < 0:
                errors.append(f"{name} must not be negative.")

        variable_share = (
            self.ingredient_cost_ratio
            + self.packaging_cost_ratio
            + self.commission_rate
            + self.platform_fee_rate
        )
        if variable_share >= 1.0:
            errors.append(
                "Ingredient, packaging, commission and platform fee ratios add up to 100% or more; "
                "there is no contribution margin."
            )
        elif variable_share > 0.7:
            warnings.append(
                f"Variable cost ratios add up to {variable_share:.0%}; the store has a very thin margin."
            )

        if self.ingredient_cost_ratio > 0.45:
            warnings.append(
                f"Ingredient cost ratio {self.ingredient_cost_ratio:.0%} is well above the typical 30-40% range."
            )
        if self.conversion_rate > 0.6:
            warnings.append(f"Conversion rate {self.conversion_rate:.0%} is unusually high.")
        if self.monthly_rent > 0 and self.daily_customers == 0:
            warnings.append("Rent is specified but daily customers is 0; the store will have no volume.")

        if not self.categories:
            warnings.append("No category proportions were given; category match defaults to a neutral score.")
        else:
            total = 0.0
            for cat_name, ratio in self.categories.items():
                ratio = float(ratio)
                if not 0.0 <= ratio <= 1.0:
                    errors.append(f"Category '{cat_name}' proportion {ratio} must be between 0 and 1.")
                total += ratio
            if abs(total - 1.0) > 0.01:
                warnings.append(
                    f"Category proportions sum to {total:.1%} instead of 100%; they are normalised in forecasts."
                )

        return errors, warnings
