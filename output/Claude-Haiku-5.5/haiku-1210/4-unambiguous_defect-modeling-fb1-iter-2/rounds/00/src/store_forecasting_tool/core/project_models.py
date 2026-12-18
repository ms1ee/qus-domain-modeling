"""Project data model: store profile, cost parameters and forecast settings."""
from __future__ import annotations

import copy
import re
from datetime import datetime
from typing import Any, Mapping, Optional

DEFAULT_PLATFORM_SUBSIDY_RATE: float = 0.05
DEFAULT_PRICE_ELASTICITY_COEFFICIENT: float = 1.5
DEFAULT_CATEGORY_INFLUENCE_FACTOR: float = 1.0

CORE_FIELDS: tuple[str, ...] = (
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

TUNING_FIELDS: tuple[str, ...] = (
    "platform_subsidy_rate",
    "price_elasticity_coefficient",
    "category_influence_factor",
)


class Project:
    """A store planning project.

    ``categories`` maps a category name to its proportion (ratio).  The ratios
    do not have to sum to exactly one; ``normalized_categories`` rescales them.
    Forecast tuning parameters default to the PRD values (5 % subsidy,
    elasticity 1.5, category influence factor 1.0) and can be changed later.
    """

    def __init__(
        self,
        name: str,
        city: str,
        area: str,
        business_circle_type: str,
        longitude: float,
        latitude: float,
        categories: Mapping[str, float],
        avg_item_price: float,
        daily_customers: float,
        conversion_rate: float,
        ingredient_cost_ratio: float,
        packaging_cost_ratio: float,
        monthly_rent: float,
        monthly_labor_cost: float,
        monthly_marketing_cost: float,
        commission_rate: float,
        platform_fee_rate: float,
        initial_investment: float,
    ) -> None:
        self.name = str(name).strip()
        self.city = str(city).strip()
        self.area = str(area).strip()
        self.business_circle_type = str(business_circle_type).strip()
        self.longitude = float(longitude)
        self.latitude = float(latitude)
        self.categories: dict[str, float] = {
            str(key).strip(): float(value) for key, value in dict(categories).items()
        }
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

        self.platform_subsidy_rate: float = DEFAULT_PLATFORM_SUBSIDY_RATE
        self.price_elasticity_coefficient: float = DEFAULT_PRICE_ELASTICITY_COEFFICIENT
        self.category_influence_factor: float = DEFAULT_CATEGORY_INFLUENCE_FACTOR

        now = datetime.now()
        self.created_at: datetime = now
        self.last_modified_at: datetime = now
        self.file_path: Optional[str] = None

    # ------------------------------------------------------------------ helpers
    def touch(self) -> None:
        """Update the last-modified timestamp."""
        self.last_modified_at = datetime.now()

    def normalized_categories(self) -> dict[str, float]:
        """Return category shares that sum to one (equal split if no valid ratio)."""
        if not self.categories:
            return {}
        positive_total = sum(value for value in self.categories.values() if value > 0)
        if positive_total <= 0:
            equal = 1.0 / len(self.categories)
            return {name: equal for name in self.categories}
        return {
            name: max(value, 0.0) / positive_total for name, value in self.categories.items()
        }

    def copy(self) -> "Project":
        """Return an independent deep copy of the project."""
        return copy.deepcopy(self)

    # -------------------------------------------------------------- persistence
    def to_dict(self) -> dict[str, Any]:
        """Serialize the project to a JSON-compatible dictionary."""
        data: dict[str, Any] = {field: getattr(self, field) for field in CORE_FIELDS}
        data["categories"] = dict(self.categories)
        for field in TUNING_FIELDS:
            data[field] = getattr(self, field)
        data["created_at"] = self.created_at.isoformat(timespec="seconds")
        data["last_modified_at"] = self.last_modified_at.isoformat(timespec="seconds")
        return data

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Project":
        """Create a project from a dictionary produced by ``to_dict``."""
        kwargs = {field: data[field] for field in CORE_FIELDS if field != "categories"}
        kwargs["categories"] = dict(data.get("categories", {}) or {})
        project = cls(**kwargs)
        project.platform_subsidy_rate = float(
            data.get("platform_subsidy_rate", DEFAULT_PLATFORM_SUBSIDY_RATE)
        )
        project.price_elasticity_coefficient = float(
            data.get("price_elasticity_coefficient", DEFAULT_PRICE_ELASTICITY_COEFFICIENT)
        )
        project.category_influence_factor = float(
            data.get("category_influence_factor", DEFAULT_CATEGORY_INFLUENCE_FACTOR)
        )
        created = _parse_datetime(data.get("created_at"))
        modified = _parse_datetime(data.get("last_modified_at"))
        if created is not None:
            project.created_at = created
        if modified is not None:
            project.last_modified_at = modified
        return project

    def __repr__(self) -> str:
        return (
            f"Project(name={self.name!r}, city={self.city!r}, area={self.area!r}, "
            f"business_circle_type={self.business_circle_type!r})"
        )


def _parse_datetime(value: Any) -> Optional[datetime]:
    if isinstance(value, datetime):
        return value
    if isinstance(value, str) and value:
        try:
            return datetime.fromisoformat(value)
        except ValueError:
            return None
    return None


def parse_categories_text(text: Any) -> dict[str, float]:
    """Parse ``"name:ratio;name:ratio"`` (or ``name=ratio``, ``%`` allowed) into a dict."""
    result: dict[str, float] = {}
    if text is None or not str(text).strip():
        return result
    for chunk in re.split(r"[;,]", str(text)):
        if not chunk.strip():
            continue
        if ":" in chunk:
            name, raw_value = chunk.split(":", 1)
        elif "=" in chunk:
            name, raw_value = chunk.split("=", 1)
        else:
            raise ValueError(f"invalid category entry {chunk.strip()!r}; use name:ratio")
        raw_value = raw_value.strip()
        is_percent = raw_value.endswith("%")
        number = float(raw_value.rstrip("%"))
        if is_percent:
            number /= 100.0
        result[name.strip()] = number
    return result
