"""Project data model: validation with range checks, benchmarks and JSON persistence."""

from __future__ import annotations

import json
import math
import re
from dataclasses import MISSING, asdict, dataclass, fields
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

# src/ directory (parents[0]=core, parents[1]=store_forecasting_tool, parents[2]=src)
SRC_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = SRC_DIR / "data"
PROJECTS_DIR = DATA_DIR / "projects"
TEMPLATE_CSV_PATH = DATA_DIR / "template.csv"

DEFAULT_PLATFORM_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE_FACTOR = 1.0
DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36

# Industry-standard benchmark ranges: (low, high, description)
BENCHMARKS: Dict[str, tuple] = {
    "avg_item_price": (15.0, 120.0, "typical chain-restaurant unit price"),
    "conversion_rate": (0.10, 0.35, "exposed-customer to in-store conversion"),
    "ingredient_cost_ratio": (0.28, 0.38, "food cost ratio of chain restaurants"),
    "packaging_cost_ratio": (0.03, 0.08, "packaging share of unit price"),
    "commission_rate": (0.00, 0.20, "third-party delivery commission"),
    "platform_fee_rate": (0.00, 0.08, "platform service fee"),
}

FLOAT_FIELDS = (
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
    "platform_subsidy_rate",
    "price_elasticity",
    "category_influence_factor",
)
STR_FIELDS = ("name", "city", "area", "business_circle_type")


def _safe_float(value: Any, default: float = 0.0) -> float:
    try:
        result = float(value)
    except (TypeError, ValueError):
        return default
    if math.isnan(result):
        return default
    return result


def safe_filename(name: str) -> str:
    """Convert a project name into a filesystem-safe file stem."""
    cleaned = re.sub(r"[^\w.\-]+", "_", str(name).strip())
    return cleaned.strip("_") or "project"


def project_file_path(name: str) -> Path:
    """Return the JSON file path used to store a project with the given name."""
    return PROJECTS_DIR / f"{safe_filename(name)}.json"


def list_project_files() -> List[Path]:
    """List all stored project JSON files."""
    if not PROJECTS_DIR.exists():
        return []
    return sorted(PROJECTS_DIR.glob("*.json"))


def load_project_by_name(name: str) -> "Project":
    """Load a project previously saved under the given name."""
    path = project_file_path(name)
    if not path.exists():
        raise FileNotFoundError(f"No saved project named '{name}' ({path})")
    return Project.load(path)


@dataclass
class Project:
    """Store project inputs. Monetary values share one currency unit; rates are fractions (0.3 = 30%)."""

    name: str
    city: str
    area: str
    business_circle_type: str
    longitude: float
    latitude: float
    categories: Dict[str, float]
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
    platform_subsidy_rate: float = DEFAULT_PLATFORM_SUBSIDY_RATE
    price_elasticity: float = DEFAULT_PRICE_ELASTICITY
    category_influence_factor: float = DEFAULT_CATEGORY_INFLUENCE_FACTOR

    # ------------------------------------------------------------------ helpers
    def normalized_categories(self) -> Dict[str, float]:
        """Return category shares that are non-negative and sum to 1."""
        cleaned: Dict[str, float] = {}
        for key, value in (self.categories or {}).items():
            label = str(key).strip()
            if not label:
                continue
            cleaned[label] = max(0.0, _safe_float(value))
        total = sum(cleaned.values())
        if total <= 0:
            return {"general": 1.0}
        return {k: v / total for k, v in cleaned.items()}

    # --------------------------------------------------------------- validation
    def validate(self) -> List[str]:
        """Run range checks, benchmark comparisons and consistency checks.

        Returns a list of messages; messages starting with 'ERROR' are invalid
        inputs, messages starting with 'WARNING' are logical or benchmark prompts.
        """
        issues: List[str] = []
        if not str(self.name).strip():
            issues.append("ERROR: project name must not be empty")

        self._check_range(issues, "longitude", -180.0, 180.0)
        self._check_range(issues, "latitude", -90.0, 90.0)
        self._check_range(issues, "avg_item_price", 0.01, 10000.0)
        self._check_range(issues, "daily_customers", 0.0, 1_000_000.0)
        self._check_range(issues, "conversion_rate", 0.0, 1.0)
        self._check_range(issues, "ingredient_cost_ratio", 0.0, 0.99)
        self._check_range(issues, "packaging_cost_ratio", 0.0, 0.99)
        self._check_range(issues, "commission_rate", 0.0, 0.99)
        self._check_range(issues, "platform_fee_rate", 0.0, 0.99)
        for attr in ("monthly_rent", "monthly_labor_cost", "monthly_marketing_cost", "initial_investment"):
            self._check_range(issues, attr, 0.0, 1e12)
        self._check_range(issues, "platform_subsidy_rate", 0.0, 0.5)
        self._check_range(issues, "price_elasticity", 0.0, 10.0)
        self._check_range(issues, "category_influence_factor", 0.0, 5.0)

        if not self.categories:
            issues.append("ERROR: at least one category is required")
        else:
            total = 0.0
            for key, value in self.categories.items():
                num = _safe_float(value, default=float("nan"))
                if math.isnan(num):
                    issues.append(f"ERROR: category '{key}' ratio must be numeric")
                elif num < 0:
                    issues.append(f"ERROR: category '{key}' ratio must not be negative")
                else:
                    total += num
            if abs(total - 1.0) > 0.01:
                issues.append(
                    f"WARNING: category ratios sum to {total:.2f}, not 1.00; they will be normalised"
                )

        has_error = any(item.startswith("ERROR") for item in issues)
        if not has_error:
            for attr, (low, high, desc) in BENCHMARKS.items():
                value = _safe_float(getattr(self, attr))
                if value < low:
                    issues.append(
                        f"WARNING: {attr}={value:g} is below the benchmark {low:g}-{high:g} ({desc})"
                    )
                elif value > high:
                    issues.append(
                        f"WARNING: {attr}={value:g} is above the benchmark {low:g}-{high:g} ({desc})"
                    )

            variable_ratio = (
                self.ingredient_cost_ratio
                + self.packaging_cost_ratio
                + self.commission_rate
                + self.platform_fee_rate
            )
            if variable_ratio >= 0.8:
                issues.append(
                    f"WARNING: variable cost ratios total {variable_ratio:.0%} of price, "
                    "leaving a very thin margin"
                )
            if self.platform_subsidy_rate > 0.2:
                issues.append("WARNING: platform subsidy rate above 20% is unusually high")
            if self.daily_customers > 0 and self.conversion_rate == 0:
                issues.append("WARNING: conversion rate is 0, so no orders will be predicted")

            est_orders = self.daily_customers * self.conversion_rate
            est_revenue = est_orders * DAYS_PER_MONTH * self.avg_item_price
            est_fixed = (
                self.monthly_rent
                + self.monthly_labor_cost
                + self.monthly_marketing_cost
                + self.initial_investment / DEPRECIATION_MONTHS
            )
            if est_revenue > 0 and est_revenue * (1 - variable_ratio) < est_fixed:
                issues.append(
                    "WARNING: rough estimate suggests fixed costs exceed contribution; "
                    "please check the inputs"
                )
        return issues

    @staticmethod
    def _check_range(issues: List[str], attr: str, low: float, high: float) -> None:
        try:
            value = float(getattr_safe(attr))
        except (TypeError, ValueError):
            issues.append(f"ERROR: {attr} must be numeric")
            return
        if math.isnan(value) or value < low or value > high:
            issues.append(f"ERROR: {attr}={value:g} is outside the allowed range [{low:g}, {high:g}]")

    # ------------------------------------------------------------- persistence
    def to_dict(self) -> Dict[str, Any]:
        data = asdict(self)
        data["categories"] = dict(self.categories)
        return data

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Project":
        known = {f.name: f for f in fields(cls)}
        missing = [
            name
            for name, f in known.items()
            if f.default is MISSING and name not in data
        ]
        if missing:
            raise ValueError(f"Project data is missing required fields: {', '.join(missing)}")
        kwargs: Dict[str, Any] = {}
        for name in known:
            if name not in data:
                continue
            value = data[name]
            if name in STR_FIELDS:
                kwargs[name] = str(value)
            elif name == "categories":
                kwargs[name] = {str(k): float(v) for k, v in dict(value).items()}
            elif name in FLOAT_FIELDS:
                kwargs[name] = float(value)
        return cls(**kwargs)

    def save(self, path: Optional[Union[str, Path]] = None) -> Path:
        """Save the project as JSON. Defaults to src/data/projects/<name>.json."""
        target = Path(path) if path else project_file_path(self.name)
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("w", encoding="utf-8") as handle:
            json.dump(self.to_dict(), handle, ensure_ascii=False, indent=2)
        return target

    @classmethod
    def load(cls, path: Union[str, Path]) -> "Project":
        with Path(path).open("r", encoding="utf-8") as handle:
            data = json.load(handle)
        return cls.from_dict(data)

    def getattr_safe_proxy(self):  # pragma: no cover - helper kept for clarity
        return self


def getattr_safe(attr: str) -> Any:  # pragma: no cover - replaced at runtime by method
    raise NotImplementedError
