"""Project data model for a satellite (chain) store."""
from __future__ import annotations

import math
import re
from datetime import datetime
from typing import Any, Dict, Mapping, Optional

DEFAULT_PLATFORM_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE = 1.0

REQUIRED_FIELDS = (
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

OPTIONAL_FIELDS = (
    "platform_subsidy_rate",
    "price_elasticity_coefficient",
    "category_influence_factor",
)


def now_iso() -> str:
    """Return the current local time as an ISO-8601 string (seconds precision)."""
    return datetime.now().isoformat(timespec="seconds")


def parse_number(raw: Any, label: str = "value") -> float:
    """Parse a number from text or a numeric value. Accepts thousands separators and a trailing '%'.

    A percentage such as '30%' is converted to 0.30.
    """
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        value = float(raw)
    else:
        text = str(raw).strip().replace(",", "")
        if text == "":
            raise ValueError(f"{label} is empty")
        is_percent = text.endswith("%")
        if is_percent:
            text = text[:-1].strip()
        try:
            value = float(text)
        except ValueError as exc:
            raise ValueError(f"{label} must be a number, got '{raw}'") from exc
        if is_percent:
            value /= 100.0
    if not math.isfinite(value):
        raise ValueError(f"{label} must be a finite number")
    return value


def parse_categories(text: Any) -> Dict[str, float]:
    """Parse category composition text such as 'Main:0.6;Drink:0.25;Dessert:0.15'."""
    result: Dict[str, float] = {}
    for part in re.split(r"[;|]", str(text)):
        part = part.strip()
        if not part:
            continue
        pieces = re.split(r"[:=]", part, maxsplit=1)
        if len(pieces) != 2:
            raise ValueError(f"Invalid category entry '{part}'; use the form name:ratio")
        name = pieces[0].strip()
        if not name:
            raise ValueError(f"Category name is empty in '{part}'")
        result[name] = parse_number(pieces[1], f"ratio of category '{name}'")
    if not result:
        raise ValueError("No categories were provided")
    return result


class Project:
    """A satellite store planning project.

    ``categories`` maps category name to its proportion of the menu (ratios should sum to 1).
    Optional forecasting parameters (platform subsidy, price elasticity, category influence)
    are attributes with defaults that can be adjusted after construction.
    """

    def __init__(
        self,
        name: str,
        city: str,
        area: str,
        business_circle_type: str,
        longitude: float,
        latitude: float,
        categories: Dict[str, float],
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
        self.categories = {str(k): float(v) for k, v in dict(categories).items()}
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

        # Forecasting parameters (adjustable by the user)
        self.platform_subsidy_rate: float = DEFAULT_PLATFORM_SUBSIDY_RATE
        self.price_elasticity_coefficient: float = DEFAULT_PRICE_ELASTICITY
        self.category_influence_factor: float = DEFAULT_CATEGORY_INFLUENCE

        # Bookkeeping
        self.file_path: Optional[str] = None
        self.created_at: str = now_iso()
        self.last_modified_at: str = self.created_at

    def touch(self) -> None:
        """Update the last-modified timestamp."""
        self.last_modified_at = now_iso()

    def to_dict(self) -> Dict[str, Any]:
        """Serialise the project to a JSON-compatible dictionary."""
        data: Dict[str, Any] = {field: getattr(self, field) for field in REQUIRED_FIELDS}
        data["categories"] = dict(self.categories)
        for field in OPTIONAL_FIELDS:
            data[field] = float(getattr(self, field))
        data["created_at"] = self.created_at
        data["last_modified_at"] = self.last_modified_at
        return data

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Project":
        """Create a project from a dictionary produced by :meth:`to_dict`."""
        missing = [field for field in REQUIRED_FIELDS if field not in data]
        if missing:
            raise ValueError(f"Project data is missing fields: {', '.join(missing)}")
        kwargs = {field: data[field] for field in REQUIRED_FIELDS}
        project = cls(**kwargs)
        for field in OPTIONAL_FIELDS:
            if field in data and data[field] is not None:
                setattr(project, field, float(data[field]))
        project.created_at = str(data.get("created_at", project.created_at))
        project.last_modified_at = str(data.get("last_modified_at", project.created_at))
        return project

    def __repr__(self) -> str:
        return f"Project(name={self.name!r}, city={self.city!r}, area={self.area!r})"
