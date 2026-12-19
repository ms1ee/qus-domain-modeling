"""Project data model."""

from __future__ import annotations

from dataclasses import dataclass, field, fields
from typing import Any

# Simulation parameters adjustable by the user. They are stored per project
# in ``Project.simulation`` and fall back to these defaults when absent.
DEFAULT_SIMULATION: dict[str, float] = {
    "subsidy_rate": 0.05,        # platform subsidy rate applied to customer price
    "price_elasticity": 1.5,     # demand response to price change
    "category_factor": 1.0,      # category structure influence factor
    "holiday_uplift": 1.3,       # order multiplier on holiday periods
}


@dataclass
class Project:
    """A single store project with all business inputs."""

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
    simulation: dict = field(default_factory=dict, init=False, repr=False, compare=False)

    def get_setting(self, key: str) -> float:
        """Return a simulation parameter, falling back to its default."""
        if key not in DEFAULT_SIMULATION:
            raise KeyError(f"Unknown simulation setting: {key}")
        if key in self.simulation:
            return float(self.simulation[key])
        return float(DEFAULT_SIMULATION[key])

    def set_setting(self, key: str, value: float) -> None:
        """Set a simulation parameter."""
        if key not in DEFAULT_SIMULATION:
            raise KeyError(f"Unknown simulation setting: {key}")
        self.simulation[key] = float(value)

    def to_dict(self) -> dict[str, Any]:
        """Serialize the project to a JSON-compatible dictionary."""
        data: dict[str, Any] = {f.name: getattr(self, f.name) for f in fields(self) if f.init}
        data["simulation"] = dict(self.simulation)
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Project":
        """Create a project from a dictionary produced by :meth:`to_dict`."""
        init_names = [f.name for f in fields(cls) if f.init]
        missing = [name for name in init_names if name not in data]
        if missing:
            raise ValueError(f"Project data is missing fields: {', '.join(missing)}")
        kwargs = {name: data[name] for name in init_names}
        kwargs["categories"] = {str(k): float(v) for k, v in dict(data["categories"]).items()}
        project = cls(**kwargs)
        project.simulation = {
            str(k): float(v)
            for k, v in dict(data.get("simulation", {})).items()
            if k in DEFAULT_SIMULATION
        }
        return project
