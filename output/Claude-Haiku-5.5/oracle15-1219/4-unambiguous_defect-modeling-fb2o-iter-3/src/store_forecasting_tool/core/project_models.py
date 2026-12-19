"""Project data model with JSON persistence."""

from __future__ import annotations

import json
import re
import uuid
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from ..config import (DEFAULT_CATEGORY_INFLUENCE, DEFAULT_PRICE_ELASTICITY,
                      DEFAULT_SUBSIDY_RATE, PROJECTS_DIR)


class Project:
    """A store business project: inputs for forecasting and cost analysis."""

    INIT_FIELDS = (
        "name", "city", "area", "business_circle_type", "longitude", "latitude",
        "categories", "avg_item_price", "daily_customers", "conversion_rate",
        "ingredient_cost_ratio", "packaging_cost_ratio", "monthly_rent",
        "monthly_labor_cost", "monthly_marketing_cost", "commission_rate",
        "platform_fee_rate", "initial_investment", "subsidy_rate",
        "price_elasticity", "category_influence",
    )
    NUMERIC_FIELDS = (
        "longitude", "latitude", "avg_item_price", "daily_customers", "conversion_rate",
        "ingredient_cost_ratio", "packaging_cost_ratio", "monthly_rent",
        "monthly_labor_cost", "monthly_marketing_cost", "commission_rate",
        "platform_fee_rate", "initial_investment", "subsidy_rate",
        "price_elasticity", "category_influence",
    )

    def __init__(self, name, city, area, business_circle_type, longitude, latitude,
                 categories, avg_item_price, daily_customers, conversion_rate,
                 ingredient_cost_ratio, packaging_cost_ratio, monthly_rent,
                 monthly_labor_cost, monthly_marketing_cost, commission_rate,
                 platform_fee_rate, initial_investment,
                 subsidy_rate=DEFAULT_SUBSIDY_RATE,
                 price_elasticity=DEFAULT_PRICE_ELASTICITY,
                 category_influence=DEFAULT_CATEGORY_INFLUENCE,
                 id=None, file_path=None, created_at=None, updated_at=None):
        self.id = str(id) if id else uuid.uuid4().hex
        self.name = str(name).strip()
        self.city = str(city).strip()
        self.area = str(area).strip()
        self.business_circle_type = str(business_circle_type).strip()
        self.categories: Dict[str, float] = {
            str(key).strip(): float(value) for key, value in dict(categories).items()
        }
        raw = {
            "longitude": longitude, "latitude": latitude, "avg_item_price": avg_item_price,
            "daily_customers": daily_customers, "conversion_rate": conversion_rate,
            "ingredient_cost_ratio": ingredient_cost_ratio,
            "packaging_cost_ratio": packaging_cost_ratio, "monthly_rent": monthly_rent,
            "monthly_labor_cost": monthly_labor_cost,
            "monthly_marketing_cost": monthly_marketing_cost,
            "commission_rate": commission_rate, "platform_fee_rate": platform_fee_rate,
            "initial_investment": initial_investment, "subsidy_rate": subsidy_rate,
            "price_elasticity": price_elasticity, "category_influence": category_influence,
        }
        for key in self.NUMERIC_FIELDS:
            setattr(self, key, float(raw[key]))
        self.file_path = str(file_path) if file_path else None
        now = datetime.now()
        self.created_at = created_at or now
        self.updated_at = updated_at or now

    # ----- validation -------------------------------------------------
    def validate(self) -> Tuple[List[str], List[str]]:
        """Return (errors, warnings) for this project."""
        from .validation import validate_project
        return validate_project(self)

    # ----- serialisation ----------------------------------------------
    def to_dict(self) -> dict:
        data = {key: getattr(self, key) for key in self.INIT_FIELDS}
        data["categories"] = dict(self.categories)
        data["id"] = self.id
        data["created_at"] = self.created_at.isoformat(timespec="seconds")
        data["updated_at"] = self.updated_at.isoformat(timespec="seconds")
        return data

    @classmethod
    def from_dict(cls, data: dict) -> "Project":
        kwargs = {key: data[key] for key in cls.INIT_FIELDS if key in data}
        created = data.get("created_at")
        updated = data.get("updated_at")
        return cls(
            **kwargs,
            id=data.get("id"),
            created_at=datetime.fromisoformat(created) if created else None,
            updated_at=datetime.fromisoformat(updated) if updated else None,
        )

    @staticmethod
    def _slug(name: str) -> str:
        return re.sub(r"[^\w\-]+", "_", name).strip("_") or "project"

    def default_path(self) -> Path:
        return PROJECTS_DIR / f"{self._slug(self.name)}.json"

    def save(self, path=None) -> Path:
        """Save the project as JSON. Defaults to src/data/projects/<name>.json."""
        if path is not None:
            target = Path(path)
        elif self.file_path:
            target = Path(self.file_path)
        else:
            target = self.default_path()
        target.parent.mkdir(parents=True, exist_ok=True)
        self.updated_at = datetime.now()
        with open(target, "w", encoding="utf-8") as handle:
            json.dump(self.to_dict(), handle, ensure_ascii=False, indent=2)
        self.file_path = str(target)
        return target

    @classmethod
    def load(cls, path) -> "Project":
        """Load a project from a JSON file."""
        target = Path(path)
        try:
            with open(target, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            project = cls.from_dict(data)
        except (TypeError, KeyError, json.JSONDecodeError) as exc:
            raise ValueError(f"Invalid project file {target}: {exc}") from exc
        project.file_path = str(target)
        return project

    @staticmethod
    def list_saved_projects() -> List[Path]:
        if not PROJECTS_DIR.exists():
            return []
        return sorted(PROJECTS_DIR.glob("*.json"))

    def __repr__(self) -> str:
        return f"Project(name={self.name!r}, city={self.city!r}, area={self.area!r})"
