"""Data model for a satellite store planning project."""

from __future__ import annotations

import uuid
from dataclasses import asdict, dataclass, field, fields
from datetime import datetime
from typing import Any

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


def _now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


@dataclass
class Project:
    """A store planning project.

    ``categories`` maps category name to its share of the product mix (ratios summing to 1).
    Metadata fields (id, file_path, created_at, updated_at) are managed by the storage layer.
    """

    name: str
    city: str
    area: str
    business_circle_type: str
    longitude: float
    latitude: float
    categories: dict
    avg_item_price: float
    daily_customers: float
    conversion_rate: float
    ingredient_cost_ratio: float
    packaging_cost_ratio: float
    monthly_rent: float
    monthly_labor_cost: float
    monthly_marketing_cost: float
    commission_rate: float
    platform_fee_rate: float
    initial_investment: float
    id: str = field(init=False, default="")
    file_path: str = field(init=False, default="")
    created_at: str = field(init=False, default="")
    updated_at: str = field(init=False, default="")

    def __post_init__(self) -> None:
        for name in NUMERIC_FIELDS:
            setattr(self, name, float(getattr(self, name)))
        self.name = str(self.name).strip()
        self.city = str(self.city).strip()
        self.area = str(self.area).strip()
        self.business_circle_type = str(self.business_circle_type).strip()
        self.categories = {
            str(key).strip(): float(value) for key, value in dict(self.categories).items()
        }
        if not self.id:
            self.id = uuid.uuid4().hex
        now = _now_iso()
        if not self.created_at:
            self.created_at = now
        if not self.updated_at:
            self.updated_at = now

    def category_ratio_sum(self) -> float:
        """Return the sum of all category proportions."""
        return float(sum(self.categories.values()))

    def mark_updated(self) -> None:
        """Refresh the update timestamp."""
        self.updated_at = _now_iso()

    def to_dict(self) -> dict[str, Any]:
        """Serialize the project, including metadata, to a plain dictionary."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Project":
        """Create a project from a dictionary produced by :meth:`to_dict`."""
        init_names = [f.name for f in fields(cls) if f.init]
        missing = [name for name in init_names if name not in data]
        if missing:
            raise ValueError("Project data is missing fields: " + ", ".join(missing))
        project = cls(**{name: data[name] for name in init_names})
        project.id = str(data.get("id") or project.id)
        project.file_path = str(data.get("file_path") or "")
        project.created_at = str(data.get("created_at") or project.created_at)
        project.updated_at = str(data.get("updated_at") or project.updated_at)
        return project
