"""Project data model shared by the whole tool."""

from __future__ import annotations

import copy
import json
import re
import uuid
from datetime import datetime
from typing import Any, Dict, Mapping

DEFAULT_PLATFORM_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE = 1.0

TEXT_FIELDS = ("name", "city", "area", "business_circle_type")
CORE_FIELDS = (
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
NUMERIC_FIELDS = tuple(
    f for f in CORE_FIELDS if f not in ("name", "city", "area", "business_circle_type", "categories")
)


def parse_categories_text(text: Any) -> Dict[str, float]:
    """Parse category proportions.

    Accepts ``"Rice bowls:0.5;Drinks:0.2;Snacks:0.3"`` (separators ``; | ,``,
    name/ratio separators ``: =``), percentages (``"50%"`` or ``50``), a JSON
    object string, or a mapping.
    """
    if isinstance(text, Mapping):
        parsed = {str(k).strip(): float(v) for k, v in text.items()}
    else:
        raw = str(text).strip()
        if not raw:
            return {}
        if raw.startswith("{"):
            parsed = {str(k).strip(): float(v) for k, v in json.loads(raw).items()}
        else:
            parsed = {}
            for chunk in re.split(r"[;|,，；]", raw):
                chunk = chunk.strip()
                if not chunk:
                    continue
                parts = re.split(r"[:=：]", chunk, maxsplit=1)
                if len(parts) != 2 or not parts[0].strip():
                    raise ValueError(f"Invalid category entry '{chunk}', expected 'name:ratio'.")
                name = parts[0].strip()
                value_text = parts[1].strip()
                ratio = float(value_text.rstrip("%"))
                if value_text.endswith("%") or ratio > 1.0:
                    ratio /= 100.0
                parsed[name] = ratio
    if any(ratio < 0 for ratio in parsed.values()):
        raise ValueError("Category proportions cannot be negative.")
    return parsed


class Project:
    """A store project: location, category mix, cost parameters and forecast settings."""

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
        self.id = uuid.uuid4().hex
        self.name = str(name)
        self.city = str(city)
        self.area = str(area)
        self.business_circle_type = str(business_circle_type)
        self.longitude = float(longitude)
        self.latitude = float(latitude)
        if isinstance(categories, str):
            categories = parse_categories_text(categories)
        self.categories: Dict[str, float] = {str(k): float(v) for k, v in dict(categories).items()}
        self.category_influence_factors: Dict[str, float] = {
            name_: DEFAULT_CATEGORY_INFLUENCE for name_ in self.categories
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
        # Forecast settings (adjustable after creation)
        self.platform_subsidy_rate = DEFAULT_PLATFORM_SUBSIDY_RATE
        self.price_elasticity = DEFAULT_PRICE_ELASTICITY
        # Bookkeeping
        self.created_at: datetime = datetime.now()
        self.last_saved_at: datetime | None = None
        self.file_path: str | None = None

    def get_influence_factor(self, category_name: str) -> float:
        return float(self.category_influence_factors.get(category_name, DEFAULT_CATEGORY_INFLUENCE))

    def copy(self) -> "Project":
        """Return an independent deep copy (used for sensitivity scenarios)."""
        return copy.deepcopy(self)

    def to_dict(self) -> Dict[str, Any]:
        data: Dict[str, Any] = {
            "id": self.id,
            "created_at": self.created_at.isoformat(timespec="seconds"),
            "last_saved_at": self.last_saved_at.isoformat(timespec="seconds") if self.last_saved_at else None,
        }
        for field_name in CORE_FIELDS:
            value = getattr(self, field_name)
            data[field_name] = dict(value) if isinstance(value, dict) else value
        data["forecast_settings"] = {
            "platform_subsidy_rate": self.platform_subsidy_rate,
            "price_elasticity": self.price_elasticity,
        }
        data["category_influence_factors"] = dict(self.category_influence_factors)
        return data

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Project":
        missing = [f for f in CORE_FIELDS if f not in data]
        if missing:
            raise ValueError(f"Project data is missing fields: {', '.join(missing)}")
        kwargs = {f: data[f] for f in CORE_FIELDS}
        project = cls(**kwargs)
        if data.get("id"):
            project.id = str(data["id"])
        if data.get("created_at"):
            project.created_at = datetime.fromisoformat(str(data["created_at"]))
        if data.get("last_saved_at"):
            project.last_saved_at = datetime.fromisoformat(str(data["last_saved_at"]))
        settings = data.get("forecast_settings") or {}
        project.platform_subsidy_rate = float(
            settings.get("platform_subsidy_rate", DEFAULT_PLATFORM_SUBSIDY_RATE)
        )
        project.price_elasticity = float(settings.get("price_elasticity", DEFAULT_PRICE_ELASTICITY))
        factors = data.get("category_influence_factors") or {}
        project.category_influence_factors = {
            name: float(factors.get(name, DEFAULT_CATEGORY_INFLUENCE)) for name in project.categories
        }
        return project

    def __repr__(self) -> str:
        return f"Project(name={self.name!r}, city={self.city!r}, area={self.area!r})"
