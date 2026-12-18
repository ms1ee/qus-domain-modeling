"""Domain models, validation rules, industry benchmarks and project persistence."""

from __future__ import annotations

import copy
import json
import re
import uuid
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

PACKAGE_DIR = Path(__file__).resolve().parents[1]
SRC_DIR = PACKAGE_DIR.parent
DATA_DIR = SRC_DIR / "data"
PROJECTS_DIR = DATA_DIR / "projects"
TEMPLATE_CSV_PATH = DATA_DIR / "template.csv"

DEFAULT_PLATFORM_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE_FACTOR = 1.0

BUSINESS_CIRCLE_TYPES = (
    "commercial",
    "residential",
    "office",
    "university",
    "transport hub",
    "tourist",
)

PROJECT_FIELDS = (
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


@dataclass(frozen=True)
class ValidationRule:
    """Range check for a single numeric metric."""

    metric: str
    min_value: float
    max_value: float
    message: str

    def check(self, value: float) -> str | None:
        if value < self.min_value or value > self.max_value:
            return (
                f"{self.metric}={value:g} is outside [{self.min_value:g}, {self.max_value:g}]: "
                f"{self.message}"
            )
        return None


@dataclass(frozen=True)
class BenchmarkValue:
    """Industry benchmark value for a critical metric."""

    metric_name: str
    value: float
    source: str


@dataclass(frozen=True)
class TieredCostRule:
    """Cost tier applied when a volume or revenue threshold is reached."""

    threshold: float
    discount_rate: float
    description: str
    cost_item: str = "ingredient"
    basis: str = "monthly_orders"  # or "monthly_revenue"


VALIDATION_RULES: tuple[ValidationRule, ...] = (
    ValidationRule("avg_item_price", 5, 500, "average item price in CNY"),
    ValidationRule("daily_customers", 0, 100000, "daily passing customers"),
    ValidationRule("conversion_rate", 0, 1, "in-store conversion rate as a fraction"),
    ValidationRule("ingredient_cost_ratio", 0.05, 0.8, "ingredient cost share of price"),
    ValidationRule("packaging_cost_ratio", 0, 0.3, "packaging cost share of price"),
    ValidationRule("commission_rate", 0, 0.4, "platform commission share of price"),
    ValidationRule("platform_fee_rate", 0, 0.4, "platform service fee share of price"),
    ValidationRule("monthly_rent", 0, 1000000, "monthly rent in CNY"),
    ValidationRule("monthly_labor_cost", 0, 2000000, "monthly core personnel cost in CNY"),
    ValidationRule("monthly_marketing_cost", 0, 1000000, "monthly promotion cost in CNY"),
    ValidationRule("initial_investment", 0, 50000000, "initial investment in CNY"),
    ValidationRule("latitude", -90, 90, "latitude in degrees"),
    ValidationRule("longitude", -180, 180, "longitude in degrees"),
    ValidationRule("platform_subsidy_rate", 0, 0.5, "platform subsidy rate"),
    ValidationRule("price_elasticity", 0, 5, "price elasticity coefficient"),
    ValidationRule("category_influence_factor", 0.1, 3.0, "category influence factor"),
)

BENCHMARKS: tuple[BenchmarkValue, ...] = (
    BenchmarkValue("conversion_rate", 0.35, "Chain restaurant industry average (30%-40%)"),
    BenchmarkValue("ingredient_cost_ratio", 0.35, "Industry typical range 30%-40% of price"),
    BenchmarkValue("packaging_cost_ratio", 0.04, "Takeaway packaging typical 2%-6% of price"),
    BenchmarkValue("labor_cost_ratio", 0.25, "Labor share of revenue typically 20%-30%"),
    BenchmarkValue("rent_cost_ratio", 0.12, "Rent share of revenue typically 8%-15%"),
    BenchmarkValue("marketing_cost_ratio", 0.05, "Promotion share of revenue typically 3%-7%"),
    BenchmarkValue("platform_commission_ratio", 0.20, "Commission plus service fee typically 15%-20%"),
    BenchmarkValue("payback_period_months", 24, "Typical restaurant investment payback 18-30 months"),
)


def get_benchmark(metric_name: str) -> float:
    """Return the benchmark value for a metric."""
    for benchmark in BENCHMARKS:
        if benchmark.metric_name == metric_name:
            return benchmark.value
    raise KeyError(f"no benchmark defined for '{metric_name}'")


def parse_ratio(text: str | float, is_rate: bool = True) -> float:
    """Parse a ratio written as a fraction (0.3), a percentage (30%) or a plain percent (30)."""
    raw = str(text).strip()
    if raw == "":
        raise ValueError("empty value")
    is_percent = raw.endswith("%")
    value = float(raw.rstrip("%").strip())
    if is_percent:
        return value / 100.0
    if is_rate and value > 1:
        return value / 100.0
    return value


def parse_category_text(text: str) -> dict[str, float]:
    """Parse 'main meals:0.5, drinks:0.3' into a category ratio dictionary."""
    result: dict[str, float] = {}
    for part in text.replace(";", ",").split(","):
        if not part.strip():
            continue
        name, sep, ratio = part.partition(":")
        if not sep or not name.strip():
            raise ValueError(f"invalid category entry '{part.strip()}', expected name:ratio")
        result[name.strip()] = parse_ratio(ratio, is_rate=True)
    if not result:
        raise ValueError("at least one category is required")
    return result


class Project:
    """A store project: location, category mix, cost parameters and forecast settings."""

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
    ) -> None:
        self.id: str = uuid.uuid4().hex
        self.name: str = str(name)
        self.city: str = str(city)
        self.area: str = str(area)
        self.business_circle_type: str = str(business_circle_type)
        self.longitude: float = float(longitude)
        self.latitude: float = float(latitude)
        self.categories: dict[str, float] = {
            str(key).strip(): float(value) for key, value in dict(categories).items()
        }
        self.avg_item_price: float = float(avg_item_price)
        self.daily_customers: float = float(daily_customers)
        self.conversion_rate: float = float(conversion_rate)
        self.ingredient_cost_ratio: float = float(ingredient_cost_ratio)
        self.packaging_cost_ratio: float = float(packaging_cost_ratio)
        self.monthly_rent: float = float(monthly_rent)
        self.monthly_labor_cost: float = float(monthly_labor_cost)
        self.monthly_marketing_cost: float = float(monthly_marketing_cost)
        self.commission_rate: float = float(commission_rate)
        self.platform_fee_rate: float = float(platform_fee_rate)
        self.initial_investment: float = float(initial_investment)

        # Forecast settings (adjustable from the CLI).
        self.platform_subsidy_rate: float = DEFAULT_PLATFORM_SUBSIDY_RATE
        self.price_elasticity: float = DEFAULT_PRICE_ELASTICITY
        self.category_influence_factor: float = DEFAULT_CATEGORY_INFLUENCE_FACTOR

        self.file_path: str | None = None
        now = datetime.now().isoformat(timespec="seconds")
        self.created_at: str = now
        self.updated_at: str = now

    def touch(self) -> None:
        self.updated_at = datetime.now().isoformat(timespec="seconds")

    def normalized_categories(self) -> dict[str, float]:
        """Category proportions rescaled so that they sum to one."""
        total = sum(max(0.0, value) for value in self.categories.values())
        if total <= 0:
            return {}
        return {key: max(0.0, value) / total for key, value in self.categories.items()}

    def copy(self) -> "Project":
        return copy.deepcopy(self)

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {field: getattr(self, field) for field in PROJECT_FIELDS}
        data.update(
            {
                "id": self.id,
                "platform_subsidy_rate": self.platform_subsidy_rate,
                "price_elasticity": self.price_elasticity,
                "category_influence_factor": self.category_influence_factor,
                "file_path": self.file_path,
                "created_at": self.created_at,
                "updated_at": self.updated_at,
            }
        )
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Project":
        kwargs = {field: data[field] for field in PROJECT_FIELDS}
        project = cls(**kwargs)
        project.id = data.get("id", project.id)
        project.platform_subsidy_rate = float(
            data.get("platform_subsidy_rate", DEFAULT_PLATFORM_SUBSIDY_RATE)
        )
        project.price_elasticity = float(data.get("price_elasticity", DEFAULT_PRICE_ELASTICITY))
        project.category_influence_factor = float(
            data.get("category_influence_factor", DEFAULT_CATEGORY_INFLUENCE_FACTOR)
        )
        project.file_path = data.get("file_path")
        project.created_at = data.get("created_at", project.created_at)
        project.updated_at = data.get("updated_at", project.updated_at)
        return project


def validate_project(project: Project) -> tuple[list[str], list[str]]:
    """Return (errors, warnings) for a project. Errors make the project unusable."""
    errors: list[str] = []
    warnings: list[str] = []

    if not project.name.strip():
        errors.append("project name must not be empty")
    elif re.search(r'[\\/:*?"<>|]', project.name):
        errors.append('project name must not contain any of \\ / : * ? " < > |')

    for rule in VALIDATION_RULES:
        message = rule.check(float(getattr(project, rule.metric)))
        if message:
            errors.append(message)

    if not project.categories:
        errors.append("at least one category is required")
    elif any(value < 0 for value in project.categories.values()):
        errors.append("category proportions must be non-negative")
    else:
        total = sum(project.categories.values())
        if total <= 0:
            errors.append("category proportions must sum to a positive value")
        elif abs(total - 1.0) > 0.01:
            warnings.append(
                f"category proportions sum to {total:.2f}; they will be normalised to 1.00"
            )

    cost_share = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if cost_share >= 1:
        errors.append(
            f"variable cost ratios add up to {cost_share:.0%}, which leaves no contribution margin"
        )
    elif cost_share > 0.6:
        warnings.append(f"variable cost ratios add up to {cost_share:.0%}; margins will be thin")

    if project.business_circle_type.strip().lower() not in BUSINESS_CIRCLE_TYPES:
        warnings.append(
            f"business district type '{project.business_circle_type}' is not a known type "
            f"({', '.join(BUSINESS_CIRCLE_TYPES)}); default exposure factor 1.0 will be used"
        )
    if project.daily_customers <= 0:
        warnings.append("daily passing customers is zero; no orders can be forecast")
    if 0 < project.conversion_rate < 0.1:
        warnings.append("in-store conversion rate is far below the industry benchmark")
    if project.ingredient_cost_ratio > get_benchmark("ingredient_cost_ratio") + 0.1:
        warnings.append(
            f"ingredient cost ratio {project.ingredient_cost_ratio:.0%} is above the "
            f"{get_benchmark('ingredient_cost_ratio'):.0%} benchmark"
        )
    if project.packaging_cost_ratio > 0.06:
        warnings.append("packaging cost ratio is above the 6% benchmark ceiling")
    if project.initial_investment == 0:
        warnings.append("initial investment is zero; payback period will be reported as 0")
    if project.platform_subsidy_rate > 0.15:
        warnings.append("platform subsidy rate above 15% is unusually high")
    return errors, warnings


def project_file_path(name: str) -> Path:
    return PROJECTS_DIR / f"{name}.json"


def save_project(project: Project, path: str | Path | None = None) -> Path:
    """Save a project as JSON. Defaults to src/data/projects/<name>.json."""
    target = Path(path) if path else project_file_path(project.name)
    target.parent.mkdir(parents=True, exist_ok=True)
    project.touch()
    project.file_path = str(target)
    target.write_text(
        json.dumps(project.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return target


def load_project(path: str | Path) -> Project:
    """Load a project from a JSON file."""
    source = Path(path)
    data = json.loads(source.read_text(encoding="utf-8"))
    project = Project.from_dict(data)
    project.file_path = str(source)
    return project


def list_project_files() -> list[Path]:
    """List JSON project files stored under src/data/projects/."""
    if not PROJECTS_DIR.exists():
        return []
    return sorted(PROJECTS_DIR.glob("*.json"))
