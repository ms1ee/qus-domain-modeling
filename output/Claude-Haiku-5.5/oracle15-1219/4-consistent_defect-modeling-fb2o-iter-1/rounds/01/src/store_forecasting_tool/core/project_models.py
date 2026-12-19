"""Project data model for a chain restaurant store."""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Dict, Optional, Tuple

# Constructor (entry) order of all project parameters. The CLI asks for them in
# this order, and the report lists key factors in this order.
CONSTRUCTOR_FIELDS: Tuple[str, ...] = (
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

TEXT_FIELDS: Tuple[str, ...] = ("name", "city", "area", "business_circle_type")

NUMERIC_PARAMETER_ORDER: Tuple[str, ...] = tuple(
    f for f in CONSTRUCTOR_FIELDS if f not in TEXT_FIELDS and f != "categories"
)

# Economic parameters used for sensitivity analysis (location coordinates excluded).
SENSITIVITY_PARAMETERS: Tuple[str, ...] = tuple(
    f for f in NUMERIC_PARAMETER_ORDER if f not in ("longitude", "latitude")
)


class Project:
    """A store project: location, category composition and cost parameters.

    Ratios are stored as fractions (0.30 means 30%).
    Monetary values are in CNY.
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
        self.project_id: str = uuid.uuid4().hex
        self.name: str = str(name).strip()
        self.city: str = str(city).strip()
        self.area: str = str(area).strip()
        self.business_circle_type: str = str(business_circle_type).strip()
        self.longitude: float = float(longitude)
        self.latitude: float = float(latitude)
        self.categories: Dict[str, float] = {
            str(k).strip(): float(v) for k, v in dict(categories).items()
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
        self.created_at: datetime = datetime.now()
        self.last_saved_at: Optional[datetime] = None
        self.file_path: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        """Serialize the project to a JSON-compatible dictionary."""
        data: Dict[str, Any] = {f: getattr(self, f) for f in CONSTRUCTOR_FIELDS}
        data["categories"] = dict(self.categories)
        data["project_id"] = self.project_id
        data["created_at"] = self.created_at.isoformat()
        data["last_saved_at"] = self.last_saved_at.isoformat() if self.last_saved_at else None
        return data

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Project":
        """Build a project from a dictionary produced by :meth:`to_dict`."""
        missing = [f for f in CONSTRUCTOR_FIELDS if f not in data]
        if missing:
            raise ValueError(f"project data is missing fields: {', '.join(missing)}")
        project = cls(**{f: data[f] for f in CONSTRUCTOR_FIELDS})
        if data.get("project_id"):
            project.project_id = str(data["project_id"])
        if data.get("created_at"):
            project.created_at = datetime.fromisoformat(str(data["created_at"]))
        if data.get("last_saved_at"):
            project.last_saved_at = datetime.fromisoformat(str(data["last_saved_at"]))
        return project

    def copy_with(self, **changes: Any) -> "Project":
        """Return a new project identical to this one except for the given fields."""
        unknown = [k for k in changes if k not in CONSTRUCTOR_FIELDS]
        if unknown:
            raise ValueError(f"unknown project fields: {', '.join(unknown)}")
        data = self.to_dict()
        data.update(changes)
        return Project.from_dict(data)

    def __repr__(self) -> str:
        return f"Project(name={self.name!r}, city={self.city!r}, area={self.area!r})"
