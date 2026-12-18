"""Project model: parameters, range/consistency validation, benchmark checks and JSON persistence."""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

SRC_DIR = Path(__file__).resolve().parents[2]  # <task root>/src
DATA_DIR = SRC_DIR / "data"
PROJECTS_DIR = DATA_DIR / "projects"
TEMPLATE_CSV = DATA_DIR / "template.csv"

KNOWN_BUSINESS_CIRCLE_TYPES = (
    "core",
    "transport hub",
    "commercial",
    "tourist",
    "campus",
    "office",
    "residential",
)

# Industry-standard benchmark ranges for critical ratio metrics.
INDUSTRY_BENCHMARKS: Dict[str, tuple] = {
    "ingredient_cost_ratio": (0.28, 0.35),
    "packaging_cost_ratio": (0.02, 0.05),
    "commission_rate": (0.08, 0.18),
    "platform_fee_rate": (0.03, 0.06),
    "conversion_rate": (0.20, 0.50),
}

# Benchmark midpoints (BenchmarkValue style lookup).
BENCHMARK_VALUES: Dict[str, float] = {
    name: round((lo + hi) / 2, 4) for name, (lo, hi) in INDUSTRY_BENCHMARKS.items()
}

RATIO_FIELDS = ("ingredient_cost_ratio", "packaging_cost_ratio", "commission_rate", "platform_fee_rate")
MONEY_FIELDS = ("monthly_rent", "monthly_labor_cost", "monthly_marketing_cost", "initial_investment")

PERSIST_FIELDS = (
    "name",
    "city",
    "area",
    "business_circle_type",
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
    "subsidy_rate",
    "price_elasticity",
    "category_influence",
)


class Project:
    """A store planning project holding all input parameters."""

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
        subsidy_rate: float = 0.05,
        price_elasticity: float = 1.5,
        category_influence: float = 1.0,
        file_path: Optional[str] = None,
        created_at: Optional[datetime] = None,
    ) -> None:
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
        self.subsidy_rate = float(subsidy_rate)
        self.price_elasticity = float(price_elasticity)
        self.category_influence = float(category_influence)
        self.file_path = file_path
        self.created_at = created_at or datetime.now()

    def __repr__(self) -> str:
        return f"Project(name={self.name!r}, city={self.city!r}, area={self.area!r})"

    # ------------------------------------------------------------------ validation
    def range_errors(self) -> List[str]:
        """Hard range checks. Returns a list of error messages (empty when valid)."""
        errors: List[str] = []
        if not self.name:
            errors.append("store name must not be empty")
        if not -90 <= self.latitude <= 90:
            errors.append("latitude must be within [-90, 90]")
        if not -180 <= self.longitude <= 180:
            errors.append("longitude must be within [-180, 180]")
        if self.avg_item_price <= 0:
            errors.append("average item price must be greater than 0")
        if self.daily_customers < 0:
            errors.append("daily passing customers must not be negative")
        if not 0 < self.conversion_rate <= 1:
            errors.append("order conversion rate must be within (0, 1]")
        for field_name in RATIO_FIELDS:
            value = getattr(self, field_name)
            if not 0 <= value <= 1:
                errors.append(f"{field_name} must be within [0, 1]")
        for field_name in MONEY_FIELDS:
            value = getattr(self, field_name)
            if value < 0:
                errors.append(f"{field_name} must not be negative")
        if not 0 <= self.subsidy_rate < 1:
            errors.append("platform subsidy rate must be within [0, 1)")
        if self.price_elasticity <= 0:
            errors.append("price elasticity coefficient must be greater than 0")
        if self.category_influence <= 0:
            errors.append("category influence factor must be greater than 0")
        if not self.categories:
            errors.append("at least one category proportion is required")
        for cat_name, proportion in self.categories.items():
            if not 0 <= proportion <= 1:
                errors.append(f"category '{cat_name}' proportion must be within [0, 1]")
        return errors

    def consistency_warnings(self) -> List[str]:
        """Logical consistency prompts and benchmark comparison messages."""
        warnings: List[str] = []
        if self.categories:
            total = sum(self.categories.values())
            if abs(total - 1.0) > 0.01:
                warnings.append(f"Category proportions sum to {total:.2f}, expected 1.00.")
        if self.business_circle_type.lower() not in KNOWN_BUSINESS_CIRCLE_TYPES:
            warnings.append(
                f"Unknown business circle type '{self.business_circle_type}'; "
                f"a default exposure factor will be used."
            )
        variable_ratio = (
            self.ingredient_cost_ratio
            + self.packaging_cost_ratio
            + self.commission_rate
            + self.platform_fee_rate
        )
        if variable_ratio >= 1:
            warnings.append("Variable cost ratios reach 100% or more of revenue; the store cannot be profitable.")
        if self.subsidy_rate > 0.10:
            warnings.append(f"Platform subsidy rate {self.subsidy_rate:.1%} is unusually high.")
        if self.initial_investment == 0:
            warnings.append("Initial investment is zero; payback period will be 0 months when profitable.")
        for metric, (low, high) in INDUSTRY_BENCHMARKS.items():
            value = getattr(self, metric)
            if value < low or value > high:
                warnings.append(
                    f"{metric} = {value:.2%} is outside the industry benchmark {low:.0%}-{high:.0%}."
                )
        return warnings

    def validate(self) -> List[str]:
        """Raise ValueError on range errors; otherwise return consistency warnings."""
        errors = self.range_errors()
        if errors:
            raise ValueError("Invalid project parameters: " + "; ".join(errors))
        return self.consistency_warnings()

    # ------------------------------------------------------------------ persistence
    @staticmethod
    def safe_filename(name: str) -> str:
        cleaned = re.sub(r"[^\w\-]+", "_", name, flags=re.UNICODE).strip("_")
        return cleaned or "project"

    def to_dict(self) -> Dict[str, Any]:
        data: Dict[str, Any] = {field: getattr(self, field) for field in PERSIST_FIELDS}
        data["categories"] = dict(self.categories)
        data["created_at"] = self.created_at.isoformat(timespec="seconds")
        return data

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Project":
        kwargs = {field: data[field] for field in PERSIST_FIELDS if field in data}
        created = data.get("created_at")
        created_at = datetime.fromisoformat(created) if created else None
        try:
            return cls(categories=data["categories"], created_at=created_at, **kwargs)
        except KeyError as exc:
            raise ValueError(f"project data is missing field {exc}") from None

    def save(self, directory: Optional[Union[str, Path]] = None) -> Path:
        """Save the project as JSON under src/data/projects/ (or the given directory)."""
        target_dir = Path(directory) if directory else PROJECTS_DIR
        target_dir.mkdir(parents=True, exist_ok=True)
        path = target_dir / f"{self.safe_filename(self.name)}.json"
        with path.open("w", encoding="utf-8") as handle:
            json.dump(self.to_dict(), handle, ensure_ascii=False, indent=2)
        self.file_path = str(path)
        return path

    @classmethod
    def load(cls, path: Union[str, Path]) -> "Project":
        path = Path(path)
        with path.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
        project = cls.from_dict(data)
        project.file_path = str(path)
        return project


def list_project_files(directory: Optional[Union[str, Path]] = None) -> List[Path]:
    """List JSON project files in the projects directory."""
    target_dir = Path(directory) if directory else PROJECTS_DIR
    if not target_dir.exists():
        return []
    return sorted(target_dir.glob("*.json"))
