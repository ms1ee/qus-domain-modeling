"""Core data model for a satellite store project."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, Mapping, Optional

DEFAULT_FORECAST_SETTINGS: Dict[str, float] = {
    "platform_subsidy_rate": 0.05,
    "price_elasticity_coefficient": 1.5,
    "category_influence_factor": 1.0,
}

# Location exposure factors by business district type (Chinese and English keys).
BUSINESS_CIRCLE_LOCATION_FACTORS: Dict[str, float] = {
    "核心商圈": 1.20,
    "交通枢纽": 1.15,
    "景区": 1.10,
    "写字楼": 1.05,
    "高校": 1.00,
    "社区": 0.90,
    "住宅": 0.92,
    "core": 1.20,
    "transit": 1.15,
    "scenic": 1.10,
    "office": 1.05,
    "campus": 1.00,
    "community": 0.90,
    "residential": 0.92,
}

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


class Project:
    """A chain-restaurant store project with its business parameters."""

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
        self.categories: Dict[str, float] = {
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
        # Meta information (ProjectContainsStore / Project attributes in the domain model)
        self.file_path: Optional[str] = None
        self.created_at: datetime = datetime.now()
        self.last_saved_at: Optional[datetime] = None
        # ForecastModel parameters, adjustable from the CLI.
        self.forecast_settings: Dict[str, float] = dict(DEFAULT_FORECAST_SETTINGS)

    def to_dict(self) -> Dict[str, Any]:
        """Serialise the project into a JSON-compatible dictionary."""
        data: Dict[str, Any] = {}
        for field in TEXT_FIELDS + NUMERIC_FIELDS:
            data[field] = getattr(self, field)
        data["categories"] = dict(self.categories)
        data["forecast_settings"] = dict(self.forecast_settings)
        data["created_at"] = self.created_at.isoformat(timespec="seconds")
        data["last_saved_at"] = (
            self.last_saved_at.isoformat(timespec="seconds") if self.last_saved_at else None
        )
        return data

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Project":
        """Create a project from a dictionary produced by :meth:`to_dict`."""
        kwargs: Dict[str, Any] = {}
        for field in TEXT_FIELDS:
            kwargs[field] = str(data.get(field, ""))
        for field in NUMERIC_FIELDS:
            kwargs[field] = float(data.get(field, 0.0))
        project = cls(categories=data.get("categories", {}), **kwargs)
        settings = data.get("forecast_settings") or {}
        for key, default in DEFAULT_FORECAST_SETTINGS.items():
            project.forecast_settings[key] = float(settings.get(key, default))
        created = data.get("created_at")
        if created:
            try:
                project.created_at = datetime.fromisoformat(str(created))
            except ValueError:
                pass
        saved = data.get("last_saved_at")
        if saved:
            try:
                project.last_saved_at = datetime.fromisoformat(str(saved))
            except ValueError:
                project.last_saved_at = None
        return project

    def __repr__(self) -> str:
        return (
            f"Project(name={self.name!r}, city={self.city!r}, area={self.area!r}, "
            f"business_circle_type={self.business_circle_type!r})"
        )
