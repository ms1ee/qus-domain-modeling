"""Project data model shared by the analysis, storage and CLI layers."""

from __future__ import annotations

import copy
import uuid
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
    "platform_subsidy_rate",
    "price_elasticity",
    "category_influence_factor",
)


class Project:
    """A store business-planning project.

    ``categories`` maps a category name to its proportion of the store's sales mix.
    Ratio parameters (conversion, cost ratios, commission, fees, subsidy) are fractions.
    Monetary parameters are in the local currency.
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
        platform_subsidy_rate: float = DEFAULT_PLATFORM_SUBSIDY_RATE,
        price_elasticity: float = DEFAULT_PRICE_ELASTICITY,
        category_influence_factor: float = DEFAULT_CATEGORY_INFLUENCE_FACTOR,
        project_id: Optional[str] = None,
        file_path: Optional[str] = None,
        created_at: Optional[datetime] = None,
        updated_at: Optional[datetime] = None,
    ) -> None:
        self.id: str = project_id or uuid.uuid4().hex
        self.name: str = str(name).strip()
        self.city: str = str(city).strip()
        self.area: str = str(area).strip()
        self.business_circle_type: str = str(business_circle_type).strip()
        self.categories: Dict[str, float] = {
            str(key).strip(): float(value) for key, value in (categories or {}).items()
        }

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
            "platform_subsidy_rate": platform_subsidy_rate,
            "price_elasticity": price_elasticity,
            "category_influence_factor": category_influence_factor,
        }
        for field_name, value in numeric_values.items():
            setattr(self, field_name, float(value))

        self.file_path: Optional[str] = file_path
        self.created_at: datetime = created_at or datetime.now()
        self.updated_at: datetime = updated_at or self.created_at

    def copy(self) -> "Project":
        """Return an independent deep copy of this project."""
        return copy.deepcopy(self)

    def to_dict(self) -> Dict[str, Any]:
        """Serialize the project to a JSON-compatible dictionary."""
        data: Dict[str, Any] = {
            "id": self.id,
            "name": self.name,
            "city": self.city,
            "area": self.area,
            "business_circle_type": self.business_circle_type,
            "categories": dict(self.categories),
        }
        for field_name in NUMERIC_FIELDS:
            data[field_name] = getattr(self, field_name)
        data["file_path"] = self.file_path
        data["created_at"] = self.created_at.isoformat()
        data["updated_at"] = self.updated_at.isoformat()
        return data

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Project":
        """Create a project from a dictionary produced by :meth:`to_dict`."""

        def parse_datetime(value: Any) -> Optional[datetime]:
            if not value:
                return None
            return datetime.fromisoformat(str(value))

        values = {field_name: data.get(field_name, 0.0) for field_name in NUMERIC_FIELDS}
        values["platform_subsidy_rate"] = data.get(
            "platform_subsidy_rate", DEFAULT_PLATFORM_SUBSIDY_RATE
        )
        values["price_elasticity"] = data.get("price_elasticity", DEFAULT_PRICE_ELASTICITY)
        values["category_influence_factor"] = data.get(
            "category_influence_factor", DEFAULT_CATEGORY_INFLUENCE_FACTOR
        )
        return cls(
            name=str(data.get("name", "")),
            city=str(data.get("city", "")),
            area=str(data.get("area", "")),
            business_circle_type=str(data.get("business_circle_type", "")),
            categories=dict(data.get("categories", {})),
            project_id=data.get("id"),
            file_path=data.get("file_path"),
            created_at=parse_datetime(data.get("created_at")),
            updated_at=parse_datetime(data.get("updated_at")),
            **values,
        )

    def __repr__(self) -> str:
        return (
            f"Project(name={self.name!r}, city={self.city!r}, area={self.area!r}, "
            f"avg_item_price={self.avg_item_price}, daily_customers={self.daily_customers})"
        )
