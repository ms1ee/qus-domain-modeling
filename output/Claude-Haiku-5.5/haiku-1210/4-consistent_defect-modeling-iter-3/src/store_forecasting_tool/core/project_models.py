"""Domain model for a satellite store project and its input helpers."""
from __future__ import annotations

import copy
import uuid
from datetime import datetime
from typing import Any, Dict, List, Mapping, Tuple

DEFAULT_PLATFORM_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE_FACTOR = 1.0

# Numeric input parameters in the order they are entered. Used for
# sensitivity ranking and for listing key profitability factors.
PARAMETER_ORDER: List[str] = [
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
]

# Constructor fields of Project, in constructor order.
BASE_FIELDS: List[str] = [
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
]


def _split_chunks(text: str) -> List[str]:
    normalized = text.replace(";", ",").replace("|", ",")
    return [chunk.strip() for chunk in normalized.split(",") if chunk.strip()]


def normalize_categories(raw: Mapping[str, Any]) -> Dict[str, float]:
    """Merge duplicate names and normalise proportions so they sum to 1."""
    cleaned: Dict[str, float] = {}
    for name, value in raw.items():
        key = str(name).strip()
        if not key:
            continue
        number = float(value)
        if number < 0:
            raise ValueError(f"Category '{key}' has a negative proportion.")
        cleaned[key] = cleaned.get(key, 0.0) + number
    if not cleaned:
        return {}
    total = sum(cleaned.values())
    if total <= 0:
        raise ValueError("Category proportions must add up to a positive number.")
    return {key: value / total for key, value in cleaned.items()}


def parse_categories(text: str) -> Dict[str, float]:
    """Parse ``'Staple:50, Snacks:30, Drinks:20'`` into normalised proportions."""
    entries: Dict[str, float] = {}
    for chunk in _split_chunks(text):
        if ":" in chunk:
            name, value_text = chunk.rsplit(":", 1)
        elif "=" in chunk:
            name, value_text = chunk.rsplit("=", 1)
        else:
            raise ValueError(f"Invalid category entry '{chunk}', expected name:ratio.")
        name = name.strip()
        if not name:
            raise ValueError(f"Category name missing in '{chunk}'.")
        try:
            value = float(value_text.strip().rstrip("%"))
        except ValueError:
            raise ValueError(f"Invalid ratio for category '{name}'.") from None
        entries[name] = entries.get(name, 0.0) + value
    if not entries:
        raise ValueError("No category proportions were given.")
    return normalize_categories(entries)


def parse_cost_tiers(text: str) -> List[Tuple[float, float]]:
    """Parse ``'300:0.03, 600:0.06'`` (monthly orders : ingredient discount)."""
    tiers: List[Tuple[float, float]] = []
    for chunk in _split_chunks(text):
        if ":" not in chunk:
            raise ValueError(f"Invalid cost tier '{chunk}', expected orders:discount.")
        threshold_text, rate_text = chunk.split(":", 1)
        try:
            threshold = float(threshold_text.strip())
            rate = float(rate_text.strip().rstrip("%"))
        except ValueError:
            raise ValueError(f"Invalid numbers in cost tier '{chunk}'.") from None
        if rate > 1:
            rate /= 100.0
        if threshold < 0 or not 0 <= rate < 1:
            raise ValueError(f"Cost tier '{chunk}' is out of range.")
        tiers.append((threshold, rate))
    return sorted(tiers)


def _parse_datetime(value: Any, fallback: datetime) -> datetime:
    if not value:
        return fallback
    try:
        return datetime.fromisoformat(str(value))
    except ValueError:
        return fallback


class Project:
    """A store project: location, category mix, cost parameters and forecast inputs."""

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
        self.project_id: str = uuid.uuid4().hex[:12]
        self.name: str = str(name).strip()
        self.city: str = str(city).strip()
        self.area: str = str(area).strip()
        self.business_circle_type: str = str(business_circle_type).strip()
        self.longitude: float = float(longitude)
        self.latitude: float = float(latitude)
        self.categories: Dict[str, float] = {str(k): float(v) for k, v in dict(categories).items()}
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

        # Adjustable forecast variables with defaults from the PRD.
        self.platform_subsidy_rate: float = DEFAULT_PLATFORM_SUBSIDY_RATE
        self.price_elasticity: float = DEFAULT_PRICE_ELASTICITY
        self.category_influence_factor: float = DEFAULT_CATEGORY_INFLUENCE_FACTOR
        # Tiered ingredient discounts: (monthly order threshold, discount rate).
        self.cost_tiers: List[Tuple[float, float]] = []

        now = datetime.now()
        self.created_at: datetime = now
        self.last_modified_at: datetime = now
        self.file_path: str | None = None

    def touch(self) -> None:
        """Record a modification timestamp."""
        self.last_modified_at = datetime.now()

    def clone(self) -> "Project":
        """Return an independent deep copy of this project."""
        return copy.deepcopy(self)

    def to_dict(self) -> Dict[str, Any]:
        data: Dict[str, Any] = {field: getattr(self, field) for field in BASE_FIELDS}
        data.update(
            {
                "project_id": self.project_id,
                "platform_subsidy_rate": self.platform_subsidy_rate,
                "price_elasticity": self.price_elasticity,
                "category_influence_factor": self.category_influence_factor,
                "cost_tiers": [[threshold, rate] for threshold, rate in self.cost_tiers],
                "created_at": self.created_at.isoformat(),
                "last_modified_at": self.last_modified_at.isoformat(),
            }
        )
        return data

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Project":
        kwargs = {field: data[field] for field in BASE_FIELDS}
        project = cls(**kwargs)
        project.project_id = str(data.get("project_id", project.project_id))
        project.platform_subsidy_rate = float(
            data.get("platform_subsidy_rate", DEFAULT_PLATFORM_SUBSIDY_RATE)
        )
        project.price_elasticity = float(data.get("price_elasticity", DEFAULT_PRICE_ELASTICITY))
        project.category_influence_factor = float(
            data.get("category_influence_factor", DEFAULT_CATEGORY_INFLUENCE_FACTOR)
        )
        project.cost_tiers = [
            (float(threshold), float(rate)) for threshold, rate in data.get("cost_tiers", [])
        ]
        project.created_at = _parse_datetime(data.get("created_at"), project.created_at)
        project.last_modified_at = _parse_datetime(
            data.get("last_modified_at"), project.last_modified_at
        )
        return project

    def __repr__(self) -> str:
        return f"Project(name={self.name!r}, city={self.city!r}, area={self.area!r})"
