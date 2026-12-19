"""Project domain model with validation and serialization."""

from __future__ import annotations

import json
import re
import uuid
from datetime import datetime
from typing import Any

from ..config import (
    DEFAULT_CATEGORY_INFLUENCE,
    DEFAULT_PRICE_ELASTICITY,
    DEFAULT_SUBSIDY_RATE,
)
from .benchmarks import check_benchmarks
from .validation import (
    INVALID_NAME_CHARS,
    category_prompts,
    check_value_ranges,
    consistency_prompts,
)

NUMERIC_FIELDS = (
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
TEXT_FIELDS = ("city", "area", "business_circle_type")
SETTABLE_FIELDS = NUMERIC_FIELDS + ("subsidy_rate", "price_elasticity")


def parse_category_text(text: str) -> dict[str, float]:
    """Parse 'name:ratio, name:ratio' (or a JSON object) into a category dict."""
    text = (text or "").strip()
    if not text:
        return {}
    if text.startswith("{"):
        data = json.loads(text)
        return {str(k).strip(): float(v) for k, v in data.items()}
    result: dict[str, float] = {}
    for part in re.split(r"[;,]", text):
        part = part.strip()
        if not part:
            continue
        pieces = re.split(r"[:=]", part, maxsplit=1)
        if len(pieces) != 2:
            raise ValueError(f"invalid category entry '{part}', expected name:ratio")
        name = pieces[0].strip()
        value_text = pieces[1].strip()
        if value_text.endswith("%"):
            ratio = float(value_text[:-1].strip()) / 100.0
        else:
            ratio = float(value_text)
        result[name] = ratio
    return result


class Project:
    """A satellite store planning project."""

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
        now = datetime.now().isoformat(timespec="seconds")
        self.project_id = uuid.uuid4().hex
        self.created_at = now
        self.last_modified_at = now
        self.file_path = ""

        self.name = str(name).strip()
        self.city = str(city).strip()
        self.area = str(area).strip()
        self.business_circle_type = str(business_circle_type).strip()
        self.longitude = float(longitude)
        self.latitude = float(latitude)
        self.categories: dict[str, float] = {
            str(k).strip(): float(v) for k, v in dict(categories or {}).items()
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

        self.subsidy_rate = DEFAULT_SUBSIDY_RATE
        self.price_elasticity = DEFAULT_PRICE_ELASTICITY
        self.category_influence: dict[str, float] = {
            k: DEFAULT_CATEGORY_INFLUENCE for k in self.categories
        }

        errors = self.validation_errors()
        if errors:
            raise ValueError("; ".join(errors))

    # ------------------------------------------------------------------ helpers
    def _numeric_values(self) -> dict[str, float]:
        values = {name: float(getattr(self, name)) for name in NUMERIC_FIELDS}
        values["subsidy_rate"] = float(self.subsidy_rate)
        values["price_elasticity"] = float(self.price_elasticity)
        return values

    def touch(self) -> None:
        self.last_modified_at = datetime.now().isoformat(timespec="seconds")

    def validation_errors(self) -> list[str]:
        """Hard validation errors (range checks and mandatory fields)."""
        errors: list[str] = []
        if not self.name:
            errors.append("project name must not be empty")
        elif any(ch in INVALID_NAME_CHARS for ch in self.name):
            errors.append("project name must not contain any of \\ / : * ? \" < > |")
        errors.extend(check_value_ranges(self._numeric_values()))
        for cat, ratio in self.categories.items():
            if ratio != ratio or ratio < 0.0 or ratio > 1.0:
                errors.append(f"category '{cat}' ratio must be between 0 and 1")
        for cat, factor in self.category_influence.items():
            if factor != factor or factor < 0.0 or factor > 5.0:
                errors.append(f"category influence for '{cat}' must be between 0 and 5")
        return errors

    def get_warnings(self) -> list[str]:
        """Logical consistency prompts and industry benchmark comparisons."""
        values = self._numeric_values()
        return consistency_prompts(values) + category_prompts(self.categories) + check_benchmarks(values)

    # ---------------------------------------------------------------- mutators
    def set_parameter(self, name: str, value: Any) -> None:
        if name not in SETTABLE_FIELDS:
            raise KeyError(f"unknown parameter '{name}'")
        number = float(value)
        errors = check_value_ranges({name: number})
        if errors:
            raise ValueError("; ".join(errors))
        setattr(self, name, number)
        self.touch()

    def set_categories(self, categories: dict[str, float]) -> None:
        new_categories = {str(k).strip(): float(v) for k, v in dict(categories).items()}
        for cat, ratio in new_categories.items():
            if ratio != ratio or ratio < 0.0 or ratio > 1.0:
                raise ValueError(f"category '{cat}' ratio must be between 0 and 1")
        old_influence = self.category_influence
        self.categories = new_categories
        self.category_influence = {
            k: float(old_influence.get(k, DEFAULT_CATEGORY_INFLUENCE)) for k in new_categories
        }
        self.touch()

    def set_category_influence(self, category: str, factor: float) -> None:
        if category not in self.categories:
            raise KeyError(f"unknown category '{category}'")
        factor = float(factor)
        if factor != factor or factor < 0.0 or factor > 5.0:
            raise ValueError("category influence factor must be between 0 and 5")
        self.category_influence[category] = factor
        self.touch()

    # ---------------------------------------------------------- serialization
    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {
            "project_id": self.project_id,
            "name": self.name,
            "city": self.city,
            "area": self.area,
            "business_circle_type": self.business_circle_type,
        }
        for field_name in NUMERIC_FIELDS:
            data[field_name] = getattr(self, field_name)
        data.update(
            {
                "categories": dict(self.categories),
                "subsidy_rate": self.subsidy_rate,
                "price_elasticity": self.price_elasticity,
                "category_influence": dict(self.category_influence),
                "created_at": self.created_at,
                "last_modified_at": self.last_modified_at,
            }
        )
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Project":
        categories = data.get("categories") or {}
        project = cls(
            name=data.get("name", ""),
            city=data.get("city", ""),
            area=data.get("area", ""),
            business_circle_type=data.get("business_circle_type", ""),
            longitude=data.get("longitude", 0.0),
            latitude=data.get("latitude", 0.0),
            categories=categories,
            avg_item_price=data.get("avg_item_price", 0.0),
            daily_customers=data.get("daily_customers", 0.0),
            conversion_rate=data.get("conversion_rate", 0.0),
            ingredient_cost_ratio=data.get("ingredient_cost_ratio", 0.0),
            packaging_cost_ratio=data.get("packaging_cost_ratio", 0.0),
            monthly_rent=data.get("monthly_rent", 0.0),
            monthly_labor_cost=data.get("monthly_labor_cost", 0.0),
            monthly_marketing_cost=data.get("monthly_marketing_cost", 0.0),
            commission_rate=data.get("commission_rate", 0.0),
            platform_fee_rate=data.get("platform_fee_rate", 0.0),
            initial_investment=data.get("initial_investment", 0.0),
        )
        project.project_id = data.get("project_id", project.project_id)
        project.created_at = data.get("created_at", project.created_at)
        project.last_modified_at = data.get("last_modified_at", project.last_modified_at)
        project.subsidy_rate = float(data.get("subsidy_rate", DEFAULT_SUBSIDY_RATE))
        project.price_elasticity = float(data.get("price_elasticity", DEFAULT_PRICE_ELASTICITY))
        influence = data.get("category_influence") or {}
        project.category_influence = {
            k: float(influence.get(k, DEFAULT_CATEGORY_INFLUENCE)) for k in project.categories
        }
        return project

    def __repr__(self) -> str:
        return f"Project(name={self.name!r}, city={self.city!r})"
