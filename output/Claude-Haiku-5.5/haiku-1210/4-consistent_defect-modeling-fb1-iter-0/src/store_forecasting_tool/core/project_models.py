"""Project data model with JSON persistence."""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from ..config import (
    DEFAULT_CATEGORY_INFLUENCE_FACTOR,
    DEFAULT_PLATFORM_SUBSIDY_RATE,
    DEFAULT_PRICE_ELASTICITY,
    PROJECTS_DIR,
)
from .validation import validate_consistency, validate_ranges

CONSTRUCTOR_FIELDS = (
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

# Forecasting parameters that can be adjusted after creation (defaults in config).
EXTRA_FIELDS = (
    "platform_subsidy_rate",
    "price_elasticity_coefficient",
    "category_influence_factor",
)


@dataclass(frozen=True)
class TieredCostRule:
    """A cost tier: once the threshold (daily orders) is reached, the discount applies."""

    threshold: float
    discount_rate: float


class Project:
    """A store feasibility project: geographic data, category mix, and cost parameters."""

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
        self.id = uuid.uuid4().hex
        self.name = str(name).strip()
        self.city = str(city).strip()
        self.area = str(area).strip()
        self.business_circle_type = str(business_circle_type).strip()
        self.longitude = float(longitude)
        self.latitude = float(latitude)
        self.categories = {str(k).strip(): float(v) for k, v in dict(categories).items()}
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

        # Adjustable forecasting parameters (not constructor arguments).
        self.platform_subsidy_rate = DEFAULT_PLATFORM_SUBSIDY_RATE
        self.price_elasticity_coefficient = DEFAULT_PRICE_ELASTICITY
        self.category_influence_factor = DEFAULT_CATEGORY_INFLUENCE_FACTOR

        self.file_path: Path | None = None
        self.created_at = datetime.now()
        self.last_saved_at: datetime | None = None

        errors = validate_ranges(self)
        if errors:
            raise ValueError(" ".join(errors))
        self.warnings: list[str] = validate_consistency(self)

    # ------------------------------------------------------------------ persistence
    def to_dict(self) -> dict:
        data: dict = {
            "id": self.id,
            "created_at": self.created_at.isoformat(),
            "last_saved_at": self.last_saved_at.isoformat() if self.last_saved_at else None,
        }
        for field in CONSTRUCTOR_FIELDS:
            data[field] = getattr(self, field)
        for field in EXTRA_FIELDS:
            data[field] = getattr(self, field)
        return data

    @classmethod
    def from_dict(cls, data: dict) -> "Project":
        try:
            kwargs = {field: data[field] for field in CONSTRUCTOR_FIELDS}
        except KeyError as exc:
            raise ValueError(f"Project file is missing field: {exc.args[0]}") from exc

        project = cls(**kwargs)
        for field in EXTRA_FIELDS:
            if field in data:
                setattr(project, field, float(data[field]))
        errors = validate_ranges(project)
        if errors:
            raise ValueError(" ".join(errors))
        project.warnings = validate_consistency(project)

        if "id" in data:
            project.id = str(data["id"])
        try:
            if data.get("created_at"):
                project.created_at = datetime.fromisoformat(data["created_at"])
            if data.get("last_saved_at"):
                project.last_saved_at = datetime.fromisoformat(data["last_saved_at"])
        except (TypeError, ValueError):
            pass
        return project

    def save(self, directory: Path | str | None = None) -> Path:
        """Save the project as JSON as <directory>/<name>.json (default: src/data/projects)."""
        directory = Path(directory) if directory else PROJECTS_DIR
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / f"{self.name}.json"
        self.last_saved_at = datetime.now()
        self.file_path = path
        with path.open("w", encoding="utf-8") as handle:
            json.dump(self.to_dict(), handle, ensure_ascii=False, indent=2)
        return path

    @classmethod
    def load(cls, path: Path | str) -> "Project":
        path = Path(path)
        with path.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
        project = cls.from_dict(data)
        project.file_path = path
        return project


def list_project_files(directory: Path | str | None = None) -> list[Path]:
    """List saved project JSON files."""
    directory = Path(directory) if directory else PROJECTS_DIR
    if not directory.exists():
        return []
    return sorted(directory.glob("*.json"))
