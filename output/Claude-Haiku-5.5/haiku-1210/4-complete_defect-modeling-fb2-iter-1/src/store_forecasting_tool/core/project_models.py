"""Domain model for a satellite (chain) store forecasting project."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, Optional

DEFAULT_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE = 1.0

# Fields accepted by the Project constructor (order matches the public interface).
INIT_FIELDS = (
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


def _parse_datetime(text: Any, default: datetime) -> datetime:
    if not text:
        return default
    try:
        return datetime.fromisoformat(str(text))
    except ValueError:
        return default


class Project:
    """A store project: geography, category mix, cost parameters and forecast settings.

    ``categories`` maps a category name to its proportion of sales (ratios sum to ~1).
    ``category_influence`` maps a category name to an influence factor (default 1.0).
    ``subsidy_rate`` and ``price_elasticity`` drive the platform subsidy simulation.
    """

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
        self.name = str(name).strip()
        self.city = str(city).strip()
        self.area = str(area).strip()
        self.business_circle_type = str(business_circle_type).strip()
        self.longitude = float(longitude)
        self.latitude = float(latitude)
        self.categories: Dict[str, float] = {str(k): float(v) for k, v in dict(categories).items()}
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

        # Adjustable forecasting settings (not constructor arguments).
        self.category_influence: Dict[str, float] = {
            cat: DEFAULT_CATEGORY_INFLUENCE for cat in self.categories
        }
        self.subsidy_rate: float = DEFAULT_SUBSIDY_RATE
        self.price_elasticity: float = DEFAULT_PRICE_ELASTICITY

        # Project bookkeeping (domain attributes filePath, createdAt, lastModifiedAt).
        now = datetime.now()
        self.file_path: Optional[str] = None
        self.created_at: datetime = now
        self.last_modified_at: datetime = now

    @property
    def region(self) -> str:
        """Alias of ``area`` (the region of the store)."""
        return self.area

    def touch(self) -> None:
        """Mark the project as modified now."""
        self.last_modified_at = datetime.now()

    def set_category_influence(self, category: str, factor: float) -> None:
        """Set the influence factor of an existing category."""
        if category not in self.categories:
            raise KeyError(f"unknown category: {category}")
        self.category_influence[category] = float(factor)
        self.touch()

    def to_dict(self) -> Dict[str, Any]:
        """Serialise the project to a JSON-compatible dictionary."""
        data: Dict[str, Any] = {field: getattr(self, field) for field in INIT_FIELDS}
        data["categories"] = dict(self.categories)
        data.update(
            {
                "category_influence": dict(self.category_influence),
                "subsidy_rate": self.subsidy_rate,
                "price_elasticity": self.price_elasticity,
                "file_path": self.file_path,
                "created_at": self.created_at.isoformat(timespec="seconds"),
                "last_modified_at": self.last_modified_at.isoformat(timespec="seconds"),
            }
        )
        return data

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Project":
        """Rebuild a project from a dictionary produced by ``to_dict``."""
        missing = [field for field in INIT_FIELDS if field not in data]
        if missing:
            raise ValueError(f"project data is missing fields: {', '.join(missing)}")
        project = cls(**{field: data[field] for field in INIT_FIELDS})
        for category, factor in dict(data.get("category_influence", {})).items():
            if category in project.categories:
                project.category_influence[category] = float(factor)
        project.subsidy_rate = float(data.get("subsidy_rate", DEFAULT_SUBSIDY_RATE))
        project.price_elasticity = float(data.get("price_elasticity", DEFAULT_PRICE_ELASTICITY))
        project.file_path = data.get("file_path")
        project.created_at = _parse_datetime(data.get("created_at"), project.created_at)
        project.last_modified_at = _parse_datetime(
            data.get("last_modified_at"), project.last_modified_at
        )
        return project

    def __repr__(self) -> str:
        return f"Project(name={self.name!r}, city={self.city!r}, area={self.area!r})"
