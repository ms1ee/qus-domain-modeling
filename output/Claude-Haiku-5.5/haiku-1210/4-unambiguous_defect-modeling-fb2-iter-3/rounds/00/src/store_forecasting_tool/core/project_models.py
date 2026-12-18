"""Domain model classes for the store business planning tool."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Dict, Optional

DEFAULT_PLATFORM_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE_FACTOR = 1.0

TEXT_FIELDS = ("name", "city", "area", "business_circle_type")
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
PROJECT_FIELDS = TEXT_FIELDS + NUMERIC_FIELDS + ("categories",)
OPTIONAL_FORECAST_FIELDS = (
    "platform_subsidy_rate",
    "price_elasticity_coefficient",
    "category_influence_factor",
)


class Project:
    """A store project: geography, category mix, and cost parameters."""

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
        now = datetime.now()
        self.project_id: str = uuid.uuid4().hex
        self.name: str = str(name).strip()
        self.city: str = str(city).strip()
        self.area: str = str(area).strip()
        self.business_circle_type: str = str(business_circle_type).strip()
        self.longitude: float = float(longitude)
        self.latitude: float = float(latitude)
        self.categories: Dict[str, float] = {
            str(key).strip(): float(value) for key, value in dict(categories).items()
        }
        self.avg_item_price: float = float(avg_item_price)
        self.daily_customers: float = float(daily_customers)
        self.conversion_rate: float = float(conversion_rate)
        self.ingredient_cost_ratio: float = float(ingredient_cost_ratio)
        self.packaging_cost_ratio: float = float(packaging_cost_ratio)
        self.monthly_rent: float = float(monthly_rent)
        self.monthly_labor_cost: float = float(monthly_labor_cost)
        self.monthly_marketing_cost: float = float(monthly_marketing_cost)
        self.commission_rate: float = float(commission_rate)
        self.platform_fee_rate: float = float(platform_fee_rate)
        self.initial_investment: float = float(initial_investment)
        # Forecast parameters adjustable after creation.
        self.platform_subsidy_rate: float = DEFAULT_PLATFORM_SUBSIDY_RATE
        self.price_elasticity_coefficient: float = DEFAULT_PRICE_ELASTICITY
        self.category_influence_factor: float = DEFAULT_CATEGORY_INFLUENCE_FACTOR
        self.file_path: Optional[str] = None
        self.created_at: datetime = now
        self.last_modified_at: datetime = now

    def touch(self) -> None:
        """Update the last-modified timestamp."""
        self.last_modified_at = datetime.now()

    def to_dict(self) -> Dict[str, Any]:
        """Serialize the project to a JSON-compatible dictionary."""
        data: Dict[str, Any] = {
            "project_id": self.project_id,
            "created_at": self.created_at.isoformat(timespec="seconds"),
            "last_modified_at": self.last_modified_at.isoformat(timespec="seconds"),
        }
        for field_name in TEXT_FIELDS:
            data[field_name] = getattr(self, field_name)
        for field_name in NUMERIC_FIELDS:
            data[field_name] = getattr(self, field_name)
        data["categories"] = dict(self.categories)
        for field_name in OPTIONAL_FORECAST_FIELDS:
            data[field_name] = getattr(self, field_name)
        return data

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Project":
        """Create a project from a dictionary produced by to_dict()."""
        missing = [field_name for field_name in PROJECT_FIELDS if field_name not in data]
        if missing:
            raise ValueError(f"project data is missing fields: {', '.join(missing)}")
        kwargs = {field_name: data[field_name] for field_name in PROJECT_FIELDS}
        project = cls(**kwargs)
        if data.get("project_id"):
            project.project_id = str(data["project_id"])
        if data.get("created_at"):
            project.created_at = datetime.fromisoformat(str(data["created_at"]))
        if data.get("last_modified_at"):
            project.last_modified_at = datetime.fromisoformat(str(data["last_modified_at"]))
        for field_name in OPTIONAL_FORECAST_FIELDS:
            if field_name in data:
                setattr(project, field_name, float(data[field_name]))
        return project

    def __repr__(self) -> str:
        return f"Project(name={self.name!r}, city={self.city!r}, area={self.area!r})"


@dataclass
class ValidationRule:
    """Allowed range and consistency hint for one parameter."""

    parameter_name: str
    min_value: float
    max_value: float
    consistency_message: str = ""


@dataclass
class BenchmarkValue:
    """Industry benchmark for a critical metric."""

    metric_name: str
    benchmark_value: float
    industry: str


@dataclass
class PerformanceIndicator:
    """A key performance indicator with an optional benchmark."""

    name: str
    value: float
    unit: str
    benchmark: Optional[BenchmarkValue] = None
