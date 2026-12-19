"""Store project domain model."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Mapping

from ..config import (
    DEFAULT_CATEGORY_INFLUENCE_FACTOR,
    DEFAULT_PLATFORM_SUBSIDY_RATE,
    DEFAULT_PRICE_ELASTICITY,
)
from .validation import (
    check_categories,
    check_name,
    check_ranges,
    collect_input_warnings,
    to_float,
)

TEXT_FIELDS = ("city", "area", "business_circle_type")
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
FORECAST_FIELDS = ("platform_subsidy_rate", "price_elasticity", "category_influence_factor")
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


def parse_category_text(text: str) -> dict[str, float]:
    """Parse 'name:ratio,name:ratio' text into a dict. Raises ValueError on bad input."""
    result: dict[str, float] = {}
    for part in str(text).replace(";", ",").split(","):
        part = part.strip()
        if not part:
            continue
        if ":" not in part:
            raise ValueError(f"invalid category entry '{part}', expected name:ratio")
        name, ratio = part.split(":", 1)
        name = name.strip()
        if not name:
            raise ValueError(f"category name missing in '{part}'")
        try:
            result[name] = float(ratio.strip().rstrip("%"))
        except ValueError as exc:
            raise ValueError(f"category ratio is not numeric in '{part}'") from exc
    if not result:
        raise ValueError("at least one category is required")
    return result


def _normalize_categories(categories: Any) -> dict[str, float]:
    if not isinstance(categories, Mapping):
        raise ValueError("categories must be a mapping of category name to proportion")
    result = {str(k).strip(): to_float(f"categories[{k}]", v) for k, v in categories.items()}
    check_categories(result)
    return result


class Project:
    """A chain store project: location, categories, cost parameters and forecast settings."""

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
        check_name(name)
        self.name = str(name).strip()
        self.city = str(city).strip()
        self.area = str(area).strip()
        self.business_circle_type = str(business_circle_type).strip()
        self.categories = _normalize_categories(categories)

        numeric_values = {
            "longitude": longitude,
            "latitude": latitude,
            "avg_item_price": avg_item_price,
            "daily_customers": daily_customers,
            "conversion_rate": conversion_rate,
            "ingredient_cost_ratio": ingredient_cost_ratio,
            "packaging_cost_ratio": packaging_cost_ratio,
            "monthly_rent": monthly_rent,
            "monthly_labor_cost": monthly_labor_cost,
            "monthly_marketing_cost": monthly_marketing_cost,
            "commission_rate": commission_rate,
            "platform_fee_rate": platform_fee_rate,
            "initial_investment": initial_investment,
        }
        for field in NUMERIC_FIELDS:
            setattr(self, field, to_float(field, numeric_values[field]))
        check_ranges({field: getattr(self, field) for field in NUMERIC_FIELDS})

        # Forecast parameters (adjustable after creation)
        self.platform_subsidy_rate = DEFAULT_PLATFORM_SUBSIDY_RATE
        self.price_elasticity = DEFAULT_PRICE_ELASTICITY
        self.category_influence_factor = DEFAULT_CATEGORY_INFLUENCE_FACTOR

        # Metadata
        self.id = uuid.uuid4().hex
        self.file_path = ""
        now = datetime.now()
        self.created_at = now
        self.updated_at = now

    # ----- mutation helpers -------------------------------------------------
    def touch(self) -> None:
        self.updated_at = datetime.now()

    def set_categories(self, categories: Any) -> None:
        self.categories = _normalize_categories(categories)
        self.touch()

    def update_field(self, field: str, value: Any) -> None:
        """Validate and assign a single editable field."""
        if field in TEXT_FIELDS:
            setattr(self, field, str(value).strip())
        elif field in NUMERIC_FIELDS or field in FORECAST_FIELDS:
            number = to_float(field, value)
            check_ranges({field: number})
            setattr(self, field, number)
        elif field == "categories":
            self.categories = _normalize_categories(value)
        else:
            raise KeyError(f"unknown or non-editable field '{field}'")
        self.touch()

    def input_warnings(self) -> list[str]:
        """Logical consistency prompts and benchmark comparisons for the current inputs."""
        return collect_input_warnings(self)

    # ----- serialization ------------------------------------------------------
    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {field: getattr(self, field) for field in CONSTRUCTOR_FIELDS}
        data["categories"] = dict(self.categories)
        for field in FORECAST_FIELDS:
            data[field] = getattr(self, field)
        data["id"] = self.id
        data["file_path"] = self.file_path
        data["created_at"] = self.created_at.isoformat(timespec="seconds")
        data["updated_at"] = self.updated_at.isoformat(timespec="seconds")
        return data

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Project":
        missing = [field for field in CONSTRUCTOR_FIELDS if field not in data]
        if missing:
            raise ValueError(f"project data is missing fields: {', '.join(missing)}")
        project = cls(**{field: data[field] for field in CONSTRUCTOR_FIELDS})
        for field in FORECAST_FIELDS:
            if field in data:
                project.update_field(field, data[field])
        project.id = str(data.get("id", project.id))
        project.file_path = str(data.get("file_path", ""))
        if data.get("created_at"):
            project.created_at = datetime.fromisoformat(data["created_at"])
        if data.get("updated_at"):
            project.updated_at = datetime.fromisoformat(data["updated_at"])
        return project
