"""Project data model: input validation, consistency checks and JSON persistence."""
from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass, field, fields
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

SRC_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = SRC_DIR / "data"
PROJECTS_DIR = DATA_DIR / "projects"

DEFAULT_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE = 1.0

KNOWN_BUSINESS_CIRCLE_TYPES = (
    "commercial",
    "business",
    "office",
    "mixed",
    "campus",
    "residential",
    "tourist",
    "transit",
)

# attribute -> (min, max, human readable label)
RANGE_RULES: Dict[str, tuple] = {
    "longitude": (-180.0, 180.0, "Longitude"),
    "latitude": (-90.0, 90.0, "Latitude"),
    "avg_item_price": (0.01, 10000.0, "Average item price"),
    "daily_customers": (0.0, 10_000_000.0, "Daily passing customers"),
    "conversion_rate": (0.0, 1.0, "In-store conversion rate"),
    "ingredient_cost_ratio": (0.0, 1.0, "Ingredient cost ratio"),
    "packaging_cost_ratio": (0.0, 0.5, "Packaging cost ratio"),
    "monthly_rent": (0.0, 100_000_000.0, "Monthly rent"),
    "monthly_labor_cost": (0.0, 100_000_000.0, "Monthly labor cost"),
    "monthly_marketing_cost": (0.0, 100_000_000.0, "Monthly marketing cost"),
    "commission_rate": (0.0, 0.5, "Commission rate"),
    "platform_fee_rate": (0.0, 0.5, "Platform fee rate"),
    "initial_investment": (0.0, 1_000_000_000.0, "Initial investment"),
    "subsidy_rate": (0.0, 0.5, "Platform subsidy rate"),
    "price_elasticity": (0.0, 5.0, "Price elasticity coefficient"),
    "category_influence_factor": (0.5, 2.0, "Category influence factor"),
}

TEXT_FIELDS = ("name", "city", "area", "business_circle_type")
CATEGORY_SUM_TOLERANCE = 0.01


@dataclass
class TieredCostRule:
    """Volume-based cost tier. threshold_volume is measured in monthly orders."""

    threshold_volume: int
    discount_rate: float
    description: str
    cost_item: str = "ingredient"

    def __post_init__(self) -> None:
        self.threshold_volume = int(self.threshold_volume)
        self.discount_rate = float(self.discount_rate)
        if self.threshold_volume < 0:
            raise ValueError("Tier threshold volume must be non-negative")
        if not 0.0 <= self.discount_rate <= 1.0:
            raise ValueError("Tier discount rate must be between 0 and 1")
        if self.cost_item not in ("ingredient", "platform_fee"):
            raise ValueError("Tier cost_item must be 'ingredient' or 'platform_fee'")


def default_tiered_rules() -> List[TieredCostRule]:
    """Default tiered cost structure: bulk ingredient discounts and delivery subsidy."""
    return [
        TieredCostRule(6000, 0.03, "Bulk ingredient purchasing tier 1 (>= 6000 orders/month)", "ingredient"),
        TieredCostRule(9000, 0.05, "Bulk ingredient purchasing tier 2 (>= 9000 orders/month)", "ingredient"),
        TieredCostRule(7500, 0.10, "Delivery subsidy: platform fee discount (>= 7500 orders/month)", "platform_fee"),
    ]


def parse_category_string(text: str) -> Dict[str, float]:
    """Parse 'name:ratio' pairs separated by commas (or semicolons) into a dict."""
    categories: Dict[str, float] = {}
    for part in str(text).replace(";", ",").split(","):
        part = part.strip()
        if not part:
            continue
        if ":" not in part:
            raise ValueError(f"Invalid category entry '{part}', expected name:ratio")
        name, ratio_text = part.rsplit(":", 1)
        try:
            ratio = float(ratio_text)
        except ValueError:
            raise ValueError(f"Category ratio '{ratio_text.strip()}' is not a number")
        if not name.strip():
            raise ValueError("Category name must not be empty")
        categories[name.strip()] = ratio
    if not categories:
        raise ValueError("At least one category is required")
    return categories


def _checked_number(attr: str, value: Any) -> float:
    lo, hi, label = RANGE_RULES[attr]
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{label} must be a number (got {value!r})")
    if math.isnan(number) or math.isinf(number):
        raise ValueError(f"{label} must be a finite number")
    if not lo <= number <= hi:
        raise ValueError(f"{label} must be between {lo:g} and {hi:g} (got {number:g})")
    return number


def _checked_categories(categories: Any) -> Dict[str, float]:
    if not isinstance(categories, dict) or not categories:
        raise ValueError("Categories must be a non-empty mapping of category name to proportion")
    checked: Dict[str, float] = {}
    for name, ratio in categories.items():
        if not str(name).strip():
            raise ValueError("Category name must not be empty")
        try:
            value = float(ratio)
        except (TypeError, ValueError):
            raise ValueError(f"Category '{name}' proportion must be a number")
        if not 0.0 <= value <= 1.0:
            raise ValueError(f"Category '{name}' proportion must be between 0 and 1")
        checked[str(name).strip()] = value
    total = sum(checked.values())
    if abs(total - 1.0) > CATEGORY_SUM_TOLERANCE:
        raise ValueError(f"Category proportions must sum to 1 (current sum {total:.3f})")
    return checked


@dataclass
class Project:
    """A satellite store planning project.

    categories maps category name -> proportion (sums to 1).
    daily_customers is the number of passing customers per day in the store's catchment.
    conversion_rate is the in-store conversion rate (0-1).
    All cost ratios are fractions of revenue; monthly costs are in currency units per month.
    """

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
    subsidy_rate: float = DEFAULT_SUBSIDY_RATE
    price_elasticity: float = DEFAULT_PRICE_ELASTICITY
    category_influence_factor: float = DEFAULT_CATEGORY_INFLUENCE
    tiered_rules: List[TieredCostRule] = field(default_factory=default_tiered_rules)
    file_path: str = ""
    created_at: datetime = field(default_factory=datetime.now)
    last_modified_at: datetime = field(default_factory=datetime.now)

    def __post_init__(self) -> None:
        self.name = str(self.name).strip()
        if not self.name:
            raise ValueError("Project name must not be empty")
        if any(ch in self.name for ch in '\\/:*?"<>|'):
            raise ValueError("Project name must not contain path characters: \\ / : * ? \" < > |")
        for attr in ("city", "area", "business_circle_type"):
            value = getattr(self, attr)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{attr} must be a non-empty string")
            setattr(self, attr, value.strip())
        for attr in RANGE_RULES:
            setattr(self, attr, _checked_number(attr, getattr(self, attr)))
        self.categories = _checked_categories(self.categories)
        self.tiered_rules = [
            r if isinstance(r, TieredCostRule) else TieredCostRule(**r) for r in self.tiered_rules
        ]

    def to_dict(self) -> Dict[str, Any]:
        data: Dict[str, Any] = {}
        for f in fields(self):
            value = getattr(self, f.name)
            if isinstance(value, datetime):
                value = value.isoformat()
            elif f.name == "tiered_rules":
                value = [asdict(r) for r in value]
            data[f.name] = value
        return data

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Project":
        names = {f.name for f in fields(cls)}
        kwargs = {k: v for k, v in data.items() if k in names}
        for key in ("created_at", "last_modified_at"):
            if isinstance(kwargs.get(key), str):
                kwargs[key] = datetime.fromisoformat(kwargs[key])
        raw_rules = kwargs.get("tiered_rules")
        if raw_rules is None:
            kwargs.pop("tiered_rules", None)
        else:
            kwargs["tiered_rules"] = [
                TieredCostRule(**r) if isinstance(r, dict) else r for r in raw_rules
            ]
        return cls(**kwargs)


def consistency_warnings(project: Project) -> List[str]:
    """Logical consistency prompts (non-fatal) for a project."""
    warnings: List[str] = []
    variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_ratio >= 0.8:
        warnings.append(
            f"Variable cost ratios total {variable_ratio:.0%} of revenue; the contribution margin is very thin."
        )
    if project.daily_customers == 0:
        warnings.append("Daily passing customers is 0; no orders can be forecast.")
    if project.conversion_rate > 0.5:
        warnings.append("In-store conversion rate above 50% is unusually high; please verify.")
    if project.initial_investment == 0:
        warnings.append("Initial investment is 0; payback period will be reported as 0.")
    if project.business_circle_type.strip().lower() not in KNOWN_BUSINESS_CIRCLE_TYPES:
        warnings.append(
            "Unrecognized business district type; a default location exposure factor will be used."
        )
    if project.subsidy_rate > 0 and project.price_elasticity == 0:
        warnings.append("Price elasticity is 0, so the platform subsidy will not increase order volume.")
    return warnings


def list_project_files(directory: Optional[Union[str, Path]] = None) -> List[Path]:
    target = Path(directory) if directory else PROJECTS_DIR
    if not target.exists():
        return []
    return sorted(target.glob("*.json"))


def save_project(project: Project, directory: Optional[Union[str, Path]] = None) -> Path:
    """Save a project as JSON under src/data/projects/ (or the given directory)."""
    target_dir = Path(directory) if directory else PROJECTS_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    project.last_modified_at = datetime.now()
    path = target_dir / f"{project.name}.json"
    project.file_path = str(path)
    with path.open("w", encoding="utf-8") as fh:
        json.dump(project.to_dict(), fh, ensure_ascii=False, indent=2)
    return path


def load_project(path: Union[str, Path]) -> Project:
    """Load a project from a JSON file."""
    file_path = Path(path)
    with file_path.open("r", encoding="utf-8") as fh:
        data = json.load(fh)
    project = Project.from_dict(data)
    project.file_path = str(file_path)
    return project
