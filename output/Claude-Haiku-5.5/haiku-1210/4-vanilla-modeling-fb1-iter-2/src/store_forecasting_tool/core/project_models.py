"""Core data models for store planning projects."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Dict, Mapping, Optional

PROJECT_FIELDS = (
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

STRING_PROJECT_FIELDS = ("name", "city", "area", "business_circle_type")


class ForecastModel:
    """Forecast parameters: platform subsidy, price elasticity and category influence."""

    def __init__(
        self,
        platform_subsidy_rate: float = 0.05,
        price_elasticity_coefficient: float = 1.5,
        category_influence_factor: float = 1.0,
    ) -> None:
        self.platform_subsidy_rate = float(platform_subsidy_rate)
        self.price_elasticity_coefficient = float(price_elasticity_coefficient)
        self.category_influence_factor = float(category_influence_factor)

    def to_dict(self) -> Dict[str, float]:
        return {
            "platform_subsidy_rate": self.platform_subsidy_rate,
            "price_elasticity_coefficient": self.price_elasticity_coefficient,
            "category_influence_factor": self.category_influence_factor,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ForecastModel":
        return cls(
            platform_subsidy_rate=data.get("platform_subsidy_rate", 0.05),
            price_elasticity_coefficient=data.get("price_elasticity_coefficient", 1.5),
            category_influence_factor=data.get("category_influence_factor", 1.0),
        )


class Project:
    """A store planning project: geography, categories, costs and forecast settings."""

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
    ) -> None:
        self.name = str(name).strip()
        self.city = str(city).strip()
        self.area = str(area).strip()
        self.business_circle_type = str(business_circle_type).strip()
        self.longitude = float(longitude)
        self.latitude = float(latitude)
        self.categories: Dict[str, float] = {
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

        self.project_id: str = str(uuid.uuid4())
        self.file_path: Optional[str] = None
        self.created_at: datetime = datetime.now()
        self.last_saved_at: Optional[datetime] = None
        self.forecast_model: ForecastModel = ForecastModel()

    def field_values(self) -> Dict[str, Any]:
        values: Dict[str, Any] = {field: getattr(self, field) for field in PROJECT_FIELDS}
        values["categories"] = dict(self.categories)
        return values

    def copy_with(self, **changes: Any) -> "Project":
        """Return a new Project with the given fields replaced; other state is preserved."""
        unknown = [key for key in changes if key not in PROJECT_FIELDS]
        if unknown:
            raise KeyError(f"Unknown project field(s): {', '.join(unknown)}")
        values = self.field_values()
        values.update(changes)
        clone = Project(**values)
        clone.project_id = self.project_id
        clone.created_at = self.created_at
        clone.file_path = self.file_path
        clone.last_saved_at = self.last_saved_at
        clone.forecast_model = ForecastModel.from_dict(self.forecast_model.to_dict())
        return clone

    def to_dict(self) -> Dict[str, Any]:
        data: Dict[str, Any] = self.field_values()
        data["project_id"] = self.project_id
        data["file_path"] = self.file_path
        data["created_at"] = self.created_at.isoformat()
        data["last_saved_at"] = self.last_saved_at.isoformat() if self.last_saved_at else None
        data["forecast_model"] = self.forecast_model.to_dict()
        return data

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Project":
        missing = [field for field in PROJECT_FIELDS if field not in data]
        if missing:
            raise ValueError(f"Project data is missing field(s): {', '.join(missing)}")
        project = cls(**{field: data[field] for field in PROJECT_FIELDS})
        if data.get("project_id"):
            project.project_id = str(data["project_id"])
        project.file_path = data.get("file_path")
        if data.get("created_at"):
            project.created_at = datetime.fromisoformat(str(data["created_at"]))
        if data.get("last_saved_at"):
            project.last_saved_at = datetime.fromisoformat(str(data["last_saved_at"]))
        if isinstance(data.get("forecast_model"), Mapping):
            project.forecast_model = ForecastModel.from_dict(data["forecast_model"])
        return project

    def __repr__(self) -> str:
        return f"Project(name={self.name!r}, city={self.city!r}, area={self.area!r})"
