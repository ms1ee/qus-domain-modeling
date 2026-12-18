"""Project data model, validation, benchmark rules and JSON persistence."""

from __future__ import annotations

import json
import re
import uuid
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

SRC_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = SRC_DIR / "data"
PROJECTS_DIR = DATA_DIR / "projects"
TEMPLATE_CSV_PATH = DATA_DIR / "template.csv"

DEFAULT_PLATFORM_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE_FACTOR = 1.0

_INVALID_NAME_CHARS = re.compile(r'[\\/:*?"<>|]')

RATIO_FIELDS = (
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
)

MONEY_FIELDS = (
    "monthly_rent",
    "monthly_labor_cost",
    "monthly_marketing_cost",
    "initial_investment",
)


@dataclass
class CostTier:
    """A tier of a tiered cost structure, selected by monthly revenue.

    threshold:      minimum monthly revenue (CNY) required to reach the tier
    discount_rate:  discount applied to the ingredient cost ratio (bulk purchasing)
    subsidy_amount: monthly delivery/operations subsidy income (CNY)
    """

    threshold: float
    discount_rate: float = 0.0
    subsidy_amount: float = 0.0

    def to_dict(self) -> dict[str, float]:
        return {
            "threshold": self.threshold,
            "discount_rate": self.discount_rate,
            "subsidy_amount": self.subsidy_amount,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "CostTier":
        return cls(
            threshold=float(data["threshold"]),
            discount_rate=float(data.get("discount_rate", 0.0)),
            subsidy_amount=float(data.get("subsidy_amount", 0.0)),
        )


DEFAULT_COST_TIERS: tuple[CostTier, ...] = (
    CostTier(threshold=80000.0, discount_rate=0.02, subsidy_amount=0.0),
    CostTier(threshold=150000.0, discount_rate=0.04, subsidy_amount=3000.0),
)


@dataclass(frozen=True)
class BenchmarkRule:
    """Industry benchmark range for a critical metric."""

    metric_name: str
    min_value: float
    max_value: float
    benchmark_value: float


BENCHMARK_RULES: tuple[BenchmarkRule, ...] = (
    BenchmarkRule("ingredient_cost_ratio", 0.25, 0.40, 0.32),
    BenchmarkRule("packaging_cost_ratio", 0.01, 0.08, 0.04),
    BenchmarkRule("conversion_rate", 0.10, 0.60, 0.35),
    BenchmarkRule("commission_rate", 0.00, 0.25, 0.15),
    BenchmarkRule("platform_fee_rate", 0.00, 0.10, 0.06),
    BenchmarkRule("platform_subsidy_rate", 0.00, 0.30, 0.05),
    BenchmarkRule("price_elasticity_coefficient", 0.50, 3.00, 1.50),
    BenchmarkRule("category_influence_factor", 0.50, 1.50, 1.00),
)


def get_benchmark(metric_name: str) -> Optional[BenchmarkRule]:
    """Return the benchmark rule for a metric name, or None."""
    for rule in BENCHMARK_RULES:
        if rule.metric_name == metric_name:
            return rule
    return None


def parse_category_text(text: str) -> dict[str, float]:
    """Parse category proportions such as ``coffee:0.3, tea:0.2`` or ``coffee=30%``.

    Entries may be separated by commas or semicolons. Percent signs are converted.
    Raises ValueError on malformed input.
    """
    result: dict[str, float] = {}
    normalized = text.replace(";", ",").strip()
    if not normalized:
        raise ValueError("category proportions are empty")
    for part in normalized.split(","):
        part = part.strip()
        if not part:
            continue
        if ":" in part:
            name, value = part.split(":", 1)
        elif "=" in part:
            name, value = part.split("=", 1)
        else:
            raise ValueError(f"cannot parse category entry '{part}', use name:ratio")
        name = name.strip()
        value = value.strip()
        if not name:
            raise ValueError(f"category name missing in '{part}'")
        result[name] = parse_number_text(value, f"category '{name}'")
    if not result:
        raise ValueError("no category proportions found")
    return result


def parse_number_text(text: str, label: str = "value") -> float:
    """Parse a number, accepting a trailing percent sign (5% -> 0.05)."""
    raw = str(text).strip().replace(",", "")
    is_percent = raw.endswith("%")
    if is_percent:
        raw = raw[:-1].strip()
    try:
        number = float(raw)
    except ValueError as exc:
        raise ValueError(f"{label} must be numeric, got '{text}'") from exc
    return number / 100.0 if is_percent else number


def _check_range(errors: list[str], label: str, value: float, low: float, high: float) -> None:
    if not (low <= value <= high):
        errors.append(f"{label}={value} is out of the allowed range [{low}, {high}]")


def resolve_project_path(path_or_name: str | Path) -> Path:
    """Resolve a project file path or bare project name to a JSON file path."""
    candidate = Path(path_or_name)
    if candidate.exists():
        return candidate
    file_name = candidate.name if candidate.suffix == ".json" else f"{candidate.name}.json"
    return PROJECTS_DIR / file_name


class Project:
    """A chain-restaurant satellite store project with all business inputs."""

    def __init__(
        self,
        name: str,
        city: str,
        area: str,
        business_circle_type: str,
        longitude: float,
        latitude: float,
        categories: dict[str, float],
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
        platform_subsidy_rate: float = DEFAULT_PLATFORM_SUBSIDY_RATE,
        price_elasticity_coefficient: float = DEFAULT_PRICE_ELASTICITY,
        category_influence_factor: float = DEFAULT_CATEGORY_INFLUENCE_FACTOR,
        cost_tiers: Optional[list[CostTier]] = None,
        project_id: Optional[str] = None,
        created_at: Optional[datetime] = None,
        updated_at: Optional[datetime] = None,
        file_path: Optional[str] = None,
    ) -> None:
        self.project_id = project_id or uuid.uuid4().hex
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
        self.platform_subsidy_rate = float(platform_subsidy_rate)
        self.price_elasticity_coefficient = float(price_elasticity_coefficient)
        self.category_influence_factor = float(category_influence_factor)
        if cost_tiers is None:
            self.cost_tiers = [CostTier(t.threshold, t.discount_rate, t.subsidy_amount) for t in DEFAULT_COST_TIERS]
        else:
            self.cost_tiers = [CostTier(float(t.threshold), float(t.discount_rate), float(t.subsidy_amount)) for t in cost_tiers]
        now = datetime.now()
        self.created_at = created_at or now
        self.updated_at = updated_at or now
        self.file_path = file_path

    def __repr__(self) -> str:
        return f"Project(name={self.name!r}, city={self.city!r}, area={self.area!r})"

    # ------------------------------------------------------------------ validation
    def variable_cost_ratio(self) -> float:
        """Sum of variable cost ratios before any tier discount."""
        return (
            self.ingredient_cost_ratio
            + self.packaging_cost_ratio
            + self.commission_rate
            + self.platform_fee_rate
        )

    def validate(self) -> list[str]:
        """Validate ranges and logical consistency.

        Raises ValueError listing all hard errors. Returns a list of soft warnings
        (logical consistency prompts and industry benchmark deviations).
        """
        errors: list[str] = []
        warnings: list[str] = []

        if not self.name:
            errors.append("name must not be empty")
        elif _INVALID_NAME_CHARS.search(self.name):
            errors.append('name must not contain any of \\ / : * ? " < > |')
        for label, value in (
            ("city", self.city),
            ("area", self.area),
            ("business_circle_type", self.business_circle_type),
        ):
            if not value:
                errors.append(f"{label} must not be empty")

        _check_range(errors, "longitude", self.longitude, -180.0, 180.0)
        _check_range(errors, "latitude", self.latitude, -90.0, 90.0)
        _check_range(errors, "avg_item_price", self.avg_item_price, 0.01, 1000.0)
        _check_range(errors, "daily_customers", self.daily_customers, 0.0, 100000.0)
        _check_range(errors, "conversion_rate", self.conversion_rate, 0.0, 1.0)
        for field_name in RATIO_FIELDS:
            _check_range(errors, field_name, getattr(self, field_name), 0.0, 1.0)
        for field_name in MONEY_FIELDS:
            _check_range(errors, field_name, getattr(self, field_name), 0.0, 1e9)
        _check_range(errors, "platform_subsidy_rate", self.platform_subsidy_rate, 0.0, 0.5)
        _check_range(errors, "price_elasticity_coefficient", self.price_elasticity_coefficient, 0.0, 5.0)
        _check_range(errors, "category_influence_factor", self.category_influence_factor, 0.1, 5.0)

        if not self.categories:
            errors.append("at least one category proportion is required")
        else:
            for cat_name, ratio in self.categories.items():
                _check_range(errors, f"category '{cat_name}' proportion", ratio, 0.0, 1.0)
            total = sum(self.categories.values())
            if abs(total - 1.0) > 0.01:
                errors.append(f"category proportions must sum to 1, current sum is {total:.3f}")

        for tier in self.cost_tiers:
            _check_range(errors, "cost tier threshold", tier.threshold, 0.0, 1e9)
            _check_range(errors, "cost tier discount_rate", tier.discount_rate, 0.0, 1.0)
            _check_range(errors, "cost tier subsidy_amount", tier.subsidy_amount, 0.0, 1e9)

        variable_ratio = self.variable_cost_ratio()
        if variable_ratio >= 1.0:
            errors.append(
                f"variable cost ratios total {variable_ratio:.2f}, which leaves no contribution margin"
            )

        if errors:
            raise ValueError("; ".join(errors))

        if variable_ratio > 0.7:
            warnings.append(
                f"variable cost ratios total {variable_ratio:.0%}; please double check ingredient, packaging, commission and platform fee inputs"
            )
        if self.commission_rate + self.platform_fee_rate > 0.25:
            warnings.append("commission plus platform fee exceeds 25%, which is unusually high for delivery-heavy stores")
        if self.platform_subsidy_rate > 0.15:
            warnings.append("platform subsidy rate above 15% may not be sustainable over the long term")
        if self.conversion_rate > 0.0 and self.daily_customers == 0:
            warnings.append("conversion rate is set but daily customer exposure is zero")
        if self.initial_investment == 0:
            warnings.append("initial investment is zero, payback period will be reported as 0 months")

        warnings.extend(self.check_benchmarks())
        return warnings

    def check_benchmarks(self) -> list[str]:
        """Compare critical metrics with industry benchmark ranges."""
        warnings: list[str] = []
        for rule in BENCHMARK_RULES:
            value = getattr(self, rule.metric_name, None)
            if value is None:
                continue
            if not (rule.min_value <= value <= rule.max_value):
                warnings.append(
                    f"{rule.metric_name} = {value:g} is outside the industry range "
                    f"[{rule.min_value:g}, {rule.max_value:g}] (benchmark {rule.benchmark_value:g})"
                )
        return warnings

    # ------------------------------------------------------------ serialization
    def touch(self) -> None:
        self.updated_at = datetime.now()

    def to_dict(self) -> dict[str, Any]:
        return {
            "project_id": self.project_id,
            "name": self.name,
            "city": self.city,
            "area": self.area,
            "business_circle_type": self.business_circle_type,
            "longitude": self.longitude,
            "latitude": self.latitude,
            "categories": dict(self.categories),
            "avg_item_price": self.avg_item_price,
            "daily_customers": self.daily_customers,
            "conversion_rate": self.conversion_rate,
            "ingredient_cost_ratio": self.ingredient_cost_ratio,
            "packaging_cost_ratio": self.packaging_cost_ratio,
            "monthly_rent": self.monthly_rent,
            "monthly_labor_cost": self.monthly_labor_cost,
            "monthly_marketing_cost": self.monthly_marketing_cost,
            "commission_rate": self.commission_rate,
            "platform_fee_rate": self.platform_fee_rate,
            "initial_investment": self.initial_investment,
            "platform_subsidy_rate": self.platform_subsidy_rate,
            "price_elasticity_coefficient": self.price_elasticity_coefficient,
            "category_influence_factor": self.category_influence_factor,
            "cost_tiers": [t.to_dict() for t in self.cost_tiers],
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Project":
        return cls(
            name=data["name"],
            city=data["city"],
            area=data["area"],
            business_circle_type=data["business_circle_type"],
            longitude=data["longitude"],
            latitude=data["latitude"],
            categories=data["categories"],
            avg_item_price=data["avg_item_price"],
            daily_customers=data["daily_customers"],
            conversion_rate=data["conversion_rate"],
            ingredient_cost_ratio=data["ingredient_cost_ratio"],
            packaging_cost_ratio=data["packaging_cost_ratio"],
            monthly_rent=data["monthly_rent"],
            monthly_labor_cost=data["monthly_labor_cost"],
            monthly_marketing_cost=data["monthly_marketing_cost"],
            commission_rate=data["commission_rate"],
            platform_fee_rate=data["platform_fee_rate"],
            initial_investment=data["initial_investment"],
            platform_subsidy_rate=data.get("platform_subsidy_rate", DEFAULT_PLATFORM_SUBSIDY_RATE),
            price_elasticity_coefficient=data.get("price_elasticity_coefficient", DEFAULT_PRICE_ELASTICITY),
            category_influence_factor=data.get("category_influence_factor", DEFAULT_CATEGORY_INFLUENCE_FACTOR),
            cost_tiers=[CostTier.from_dict(t) for t in data.get("cost_tiers", [])] or None,
            project_id=data.get("project_id"),
            created_at=datetime.fromisoformat(data["created_at"]) if data.get("created_at") else None,
            updated_at=datetime.fromisoformat(data["updated_at"]) if data.get("updated_at") else None,
        )

    def save(self, path: Optional[str | Path] = None) -> Path:
        """Save the project as JSON. Defaults to src/data/projects/<name>.json."""
        self.touch()
        if path is None:
            target = PROJECTS_DIR / f"{self.name}.json"
        else:
            candidate = Path(path)
            if candidate.parent == Path("."):
                file_name = candidate.name if candidate.suffix == ".json" else f"{candidate.name}.json"
                target = PROJECTS_DIR / file_name
            else:
                target = candidate
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("w", encoding="utf-8") as handle:
            json.dump(self.to_dict(), handle, ensure_ascii=False, indent=2)
        self.file_path = str(target)
        return target

    @classmethod
    def load(cls, path_or_name: str | Path) -> "Project":
        """Load a project from a JSON file path or a project name under src/data/projects/."""
        target = resolve_project_path(path_or_name)
        if not target.exists():
            raise FileNotFoundError(f"project file not found: {target}")
        with target.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
        project = cls.from_dict(data)
        project.file_path = str(target)
        return project

    @staticmethod
    def list_saved_projects() -> list[Path]:
        """List JSON project files stored under src/data/projects/."""
        if not PROJECTS_DIR.exists():
            return []
        return sorted(PROJECTS_DIR.glob("*.json"))
