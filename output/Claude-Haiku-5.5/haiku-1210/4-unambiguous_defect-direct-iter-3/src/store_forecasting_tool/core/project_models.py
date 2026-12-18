"""Core data models: store projects and global simulation settings."""

from __future__ import annotations

from dataclasses import asdict, dataclass, fields
from typing import Any


@dataclass
class Project:
    """A chain-restaurant store project.

    ``categories`` maps a category name to its composition ratio. Ratios do not
    have to sum to exactly 1; they are normalised whenever they are used.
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

    def normalized_categories(self) -> dict[str, float]:
        """Return category ratios scaled so that they sum to 1.0."""
        weights = {str(k): max(0.0, float(v)) for k, v in (self.categories or {}).items()}
        total = sum(weights.values())
        if total <= 0:
            return {}
        return {k: v / total for k, v in weights.items()}

    def to_dict(self) -> dict[str, Any]:
        """Serialise the project to a plain dictionary (JSON friendly)."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Project":
        """Create a project from a dictionary produced by :meth:`to_dict`."""
        names = [f.name for f in fields(cls)]
        missing = [n for n in names if n not in data]
        if missing:
            raise ValueError(f"Project data is missing fields: {', '.join(missing)}")
        return cls(**{n: data[n] for n in names})


@dataclass
class SimulationSettings:
    """Session-level simulation parameters used by the forecasting engine."""

    platform_subsidy_rate: float = 0.05
    price_elasticity: float = 1.5
    category_influence_factor: float = 1.0

    def reset(self) -> None:
        """Restore the default simulation parameters."""
        self.platform_subsidy_rate = 0.05
        self.price_elasticity = 1.5
        self.category_influence_factor = 1.0


# Shared, session-wide simulation settings (adjustable from the CLI).
simulation_settings = SimulationSettings()
