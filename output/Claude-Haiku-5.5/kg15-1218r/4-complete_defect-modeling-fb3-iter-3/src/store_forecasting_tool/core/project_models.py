"""Domain model for a satellite (chain) store project."""

from __future__ import annotations

import math
import re
import uuid
from datetime import datetime
from typing import Any, Dict, Mapping, Optional, Union

DEFAULT_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE_FACTOR = 1.0

REQUIRED_FIELDS = (
    "name", "city", "area", "business_circle_type", "longitude", "latitude", "categories",
    "avg_item_price", "daily_customers", "conversion_rate", "ingredient_cost_ratio",
    "packaging_cost_ratio", "monthly_rent", "monthly_labor_cost", "monthly_marketing_cost",
    "commission_rate", "platform_fee_rate", "initial_investment",
)
OPTIONAL_FIELDS = ("subsidy_rate", "price_elasticity", "category_influence_factor")
NUMERIC_FIELDS = (
    "longitude", "latitude", "avg_item_price", "daily_customers", "conversion_rate",
    "ingredient_cost_ratio", "packaging_cost_ratio", "monthly_rent", "monthly_labor_cost",
    "monthly_marketing_cost", "commission_rate", "platform_fee_rate", "initial_investment",
    "subsidy_rate", "price_elasticity", "category_influence_factor",
)
RATIO_FIELDS = (
    "conversion_rate", "ingredient_cost_ratio", "packaging_cost_ratio",
    "commission_rate", "platform_fee_rate", "subsidy_rate",
)
NON_NEGATIVE_FIELDS = (
    "daily_customers", "monthly_rent", "monthly_labor_cost",
    "monthly_marketing_cost", "initial_investment", "price_elasticity",
)

_CATEGORY_SPLIT = re.compile(r"[,;|]")


def parse_category_spec(text: str) -> Dict[str, float]:
    """Parse a category composition such as ``"Rice meals:0.5, Snacks:0.3"``.

    Proportions may be fractions (0.5) or percentages (50 or 50%).
    """
    result: Dict[str, float] = {}
    for token in _CATEGORY_SPLIT.split(str(text)):
        token = token.strip()
        if not token:
            continue
        if ":" in token:
            name, _, value_text = token.rpartition(":")
        elif "=" in token:
            name, _, value_text = token.rpartition("=")
        else:
            raise ValueError(f"invalid category entry '{token}', use name:proportion")
        name = name.strip()
        value_text = value_text.strip()
        if not name:
            raise ValueError(f"category name missing in '{token}'")
        is_percent = value_text.endswith("%")
        if is_percent:
            value_text = value_text[:-1].strip()
        try:
            value = float(value_text)
        except ValueError:
            raise ValueError(f"invalid proportion for '{name}': '{value_text}'") from None
        if is_percent or value > 1.0:
            value /= 100.0
        if value <= 0:
            raise ValueError(f"proportion for '{name}' must be positive")
        result[name] = result.get(name, 0.0) + value
    if not result:
        raise ValueError("no category entries provided")
    return result


def _parse_datetime(value: Any) -> Optional[datetime]:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value
    return datetime.fromisoformat(str(value))


class Project:
    """A store project holding all inputs needed for forecasting and analysis."""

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
        subsidy_rate: float = DEFAULT_SUBSIDY_RATE,
        price_elasticity: float = DEFAULT_PRICE_ELASTICITY,
        category_influence_factor: float = DEFAULT_CATEGORY_INFLUENCE_FACTOR,
        project_id: Optional[str] = None,
        file_path: Optional[str] = None,
        created_at: Union[None, str, datetime] = None,
        updated_at: Union[None, str, datetime] = None,
    ) -> None:
        self.project_id = str(project_id) if project_id else uuid.uuid4().hex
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
        self.subsidy_rate = float(subsidy_rate)
        self.price_elasticity = float(price_elasticity)
        self.category_influence_factor = float(category_influence_factor)
        self.file_path = file_path
        self.created_at = _parse_datetime(created_at) or datetime.now()
        self.updated_at = _parse_datetime(updated_at) or self.created_at
        self.validate()

    def validate(self) -> None:
        """Raise ValueError when hard range constraints are violated."""
        errors = []
        if not self.name:
            errors.append("name must not be empty")
        for field in NUMERIC_FIELDS:
            if not math.isfinite(getattr(self, field)):
                errors.append(f"{field} must be a finite number")
        if not -180.0 <= self.longitude <= 180.0:
            errors.append("longitude must be within [-180, 180]")
        if not -90.0 <= self.latitude <= 90.0:
            errors.append("latitude must be within [-90, 90]")
        if self.avg_item_price <= 0:
            errors.append("avg_item_price must be greater than 0")
        for field in NON_NEGATIVE_FIELDS:
            if getattr(self, field) < 0:
                errors.append(f"{field} must not be negative")
        for field in RATIO_FIELDS:
            value = getattr(self, field)
            if not 0.0 <= value <= 1.0:
                errors.append(f"{field} must be within [0, 1]")
        if self.category_influence_factor <= 0:
            errors.append("category_influence_factor must be greater than 0")
        for cat_name, ratio in self.categories.items():
            if not 0.0 <= ratio <= 1.0:
                errors.append(f"category '{cat_name}' proportion must be within [0, 1]")
        if errors:
            raise ValueError("; ".join(errors))

    def touch(self) -> None:
        self.updated_at = datetime.now()

    def to_dict(self) -> Dict[str, Any]:
        data: Dict[str, Any] = {"project_id": self.project_id}
        for field in REQUIRED_FIELDS + OPTIONAL_FIELDS:
            value = getattr(self, field)
            data[field] = dict(value) if field == "categories" else value
        data["file_path"] = self.file_path
        data["created_at"] = self.created_at.isoformat()
        data["updated_at"] = self.updated_at.isoformat()
        return data

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Project":
        missing = [f for f in REQUIRED_FIELDS if f not in data]
        if missing:
            raise ValueError(f"missing project fields: {', '.join(missing)}")
        kwargs: Dict[str, Any] = {f: data[f] for f in REQUIRED_FIELDS}
        for field in OPTIONAL_FIELDS:
            if data.get(field) is not None:
                kwargs[field] = data[field]
        return cls(
            **kwargs,
            project_id=data.get("project_id"),
            file_path=data.get("file_path"),
            created_at=data.get("created_at"),
            updated_at=data.get("updated_at"),
        )

    def with_changes(self, **changes: Any) -> "Project":
        """Return a validated copy of this project with the given fields replaced."""
        data = self.to_dict()
        data.update(changes)
        return Project.from_dict(data)

    def __repr__(self) -> str:
        return f"Project(name={self.name!r}, city={self.city!r}, area={self.area!r})"
