"""Project data model with validation and JSON persistence."""

from __future__ import annotations

import json
import re
from dataclasses import MISSING, asdict, dataclass, fields
from pathlib import Path
from typing import Any

from .benchmarks import LOCATION_FACTORS, check_benchmark
from .paths import PROJECTS_DIR

_STRING_FIELDS = {"name", "city", "area", "business_circle_type"}


@dataclass
class Project:
    """A store project. categories maps category name -> ratio (share of sales mix)."""

    name: str
    city: str
    area: str
    business_circle_type: str
    longitude: float
    latitude: float
    categories: dict[str, float]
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
    platform_subsidy_rate: float = 0.05
    price_elasticity: float = 1.5
    category_influence_factor: float = 1.0

    # ------------------------------------------------------------------ #
    # Serialization
    # ------------------------------------------------------------------ #
    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Project":
        known = {f.name: f for f in fields(cls)}
        kwargs = {k: v for k, v in data.items() if k in known}

        missing = [
            name for name, f in known.items()
            if f.default is MISSING and f.default_factory is MISSING and name not in kwargs
        ]
        if missing:
            raise ValueError(f"Missing required project fields: {', '.join(missing)}")

        try:
            for name in known:
                if name in kwargs and name not in _STRING_FIELDS and name != "categories":
                    kwargs[name] = float(kwargs[name])
            kwargs["categories"] = {str(k): float(v) for k, v in dict(kwargs["categories"]).items()}
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Invalid numeric value in project data: {exc}") from exc

        for name in _STRING_FIELDS:
            if name in kwargs:
                kwargs[name] = str(kwargs[name])
        return cls(**kwargs)

    @classmethod
    def load(cls, path: str | Path) -> "Project":
        path = Path(path)
        with path.open("r", encoding="utf-8") as fh:
            return cls.from_dict(json.load(fh))

    def save(self, path: str | Path | None = None) -> Path:
        target = Path(path) if path else project_file_path(self.name)
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("w", encoding="utf-8") as fh:
            json.dump(self.to_dict(), fh, ensure_ascii=False, indent=2)
        return target

    # ------------------------------------------------------------------ #
    # Validation
    # ------------------------------------------------------------------ #
    def validate(self) -> list[str]:
        """Raise ValueError for invalid inputs; return a list of consistency/benchmark warnings."""
        errors: list[str] = []
        warnings: list[str] = []

        if not str(self.name).strip():
            errors.append("name must not be empty")
        if not -180 <= self.longitude <= 180:
            errors.append("longitude must be within [-180, 180]")
        if not -90 <= self.latitude <= 90:
            errors.append("latitude must be within [-90, 90]")
        if self.avg_item_price <= 0:
            errors.append("avg_item_price must be greater than 0")
        if self.daily_customers < 0:
            errors.append("daily_customers must not be negative")
        if not 0 < self.conversion_rate <= 1:
            errors.append("conversion_rate must be within (0, 1]")

        for fname in ("ingredient_cost_ratio", "packaging_cost_ratio",
                      "commission_rate", "platform_fee_rate"):
            value = getattr(self, fname)
            if not 0 <= value < 1:
                errors.append(f"{fname} must be within [0, 1)")

        variable_total = (self.ingredient_cost_ratio + self.packaging_cost_ratio
                          + self.commission_rate + self.platform_fee_rate)
        if variable_total >= 1:
            errors.append("variable cost ratios (ingredient + packaging + commission + "
                          "platform fee) must total less than 100% of price")

        for fname in ("monthly_rent", "monthly_labor_cost",
                      "monthly_marketing_cost", "initial_investment"):
            if getattr(self, fname) < 0:
                errors.append(f"{fname} must not be negative")

        if not 0 <= self.platform_subsidy_rate <= 0.5:
            errors.append("platform_subsidy_rate must be within [0, 0.5]")
        elif self.platform_subsidy_rate > 0.2:
            warnings.append("platform_subsidy_rate above 20% is unusually high")
        if self.price_elasticity < 0:
            errors.append("price_elasticity must not be negative")
        if self.category_influence_factor <= 0:
            errors.append("category_influence_factor must be greater than 0")

        if not self.categories:
            errors.append("at least one category is required")
        else:
            if any(v < 0 for v in self.categories.values()):
                errors.append("category ratios must not be negative")
            total = sum(v for v in self.categories.values() if v > 0)
            if total <= 0:
                errors.append("category ratios must sum to a positive value")
            else:
                if abs(sum(self.categories.values()) - 1.0) > 0.01:
                    warnings.append(
                        f"category ratios sum to {sum(self.categories.values()):.3f}; "
                        "they will be normalized to 100%")
                top_share = max(self.categories.values()) / total
                if top_share > 0.7:
                    warnings.append(
                        f"one category accounts for {top_share:.0%} of the sales mix; "
                        "category concentration risk")

        circle = str(self.business_circle_type).lower()
        if not any(keyword in circle for keyword in LOCATION_FACTORS):
            warnings.append("business circle type is not recognized; location factor 1.0 is used")

        if self.conversion_rate > 0.3:
            warnings.append("conversion_rate is above 30%, which is rarely sustainable")
        if self.ingredient_cost_ratio + self.packaging_cost_ratio > 0.6:
            warnings.append("ingredient plus packaging cost exceeds 60% of price")

        for key, value in (
            ("conversion_rate", self.conversion_rate),
            ("ingredient_cost_ratio", self.ingredient_cost_ratio),
            ("packaging_cost_ratio", self.packaging_cost_ratio),
            ("commission_rate", self.commission_rate),
            ("platform_fee_rate", self.platform_fee_rate),
        ):
            message = check_benchmark(key, value)
            if message:
                warnings.append(message)

        if errors:
            raise ValueError("Invalid project: " + "; ".join(errors))
        return warnings


def safe_filename(name: str) -> str:
    cleaned = re.sub(r"[^\w\-]+", "_", str(name), flags=re.UNICODE).strip("_")
    return cleaned or "project"


def project_file_path(name: str) -> Path:
    """Path of the JSON project file for a project name under src/data/projects/."""
    return PROJECTS_DIR / f"{safe_filename(name)}.json"


def list_project_files() -> list[Path]:
    if not PROJECTS_DIR.exists():
        return []
    return sorted(PROJECTS_DIR.glob("*.json"))
