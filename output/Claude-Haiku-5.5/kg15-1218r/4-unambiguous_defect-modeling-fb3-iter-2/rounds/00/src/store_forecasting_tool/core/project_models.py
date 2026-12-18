"""Project data model: store geography, location, category mix and cost parameters."""
from __future__ import annotations

import uuid
from dataclasses import asdict, dataclass, field, fields
from datetime import datetime

DEFAULT_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE_FACTOR = 1.0


@dataclass
class Project:
    """A store planning project.

    ``categories`` maps a category name to its proportion of the menu (ratios).
    ``city`` is the city, ``area`` is the region, ``business_circle_type`` is the
    business district type (e.g. commercial, office, residential, campus).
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
    platform_subsidy_rate: float = DEFAULT_SUBSIDY_RATE
    price_elasticity: float = DEFAULT_PRICE_ELASTICITY
    category_influence_factor: float = DEFAULT_CATEGORY_INFLUENCE_FACTOR
    project_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    file_path: str = ""
    created_at: str = field(
        default_factory=lambda: datetime.now().isoformat(timespec="seconds")
    )

    def to_dict(self) -> dict:
        """Return a JSON-serialisable dictionary of the project."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "Project":
        """Build a project from a dictionary, ignoring unknown keys."""
        names = {f.name for f in fields(cls)}
        kwargs = {key: value for key, value in data.items() if key in names}
        kwargs["categories"] = {
            str(key): float(value)
            for key, value in dict(kwargs.get("categories", {})).items()
        }
        return cls(**kwargs)

    def category_proportions(self) -> dict[str, float]:
        """Return category proportions normalised so that they sum to 1."""
        total = sum(float(value) for value in self.categories.values())
        if total <= 0:
            return {key: 0.0 for key in self.categories}
        return {key: float(value) / total for key, value in self.categories.items()}


def parse_categories(text: str) -> dict[str, float]:
    """Parse ``"name:ratio, name2:ratio2"`` into a category dictionary."""
    result: dict[str, float] = {}
    for part in text.split(","):
        part = part.strip()
        if not part:
            continue
        if ":" not in part:
            raise ValueError(f"invalid category entry: {part!r} (expected name:ratio)")
        name, value = part.split(":", 1)
        result[name.strip()] = float(value.strip())
    if not result:
        raise ValueError("no categories provided")
    return result
