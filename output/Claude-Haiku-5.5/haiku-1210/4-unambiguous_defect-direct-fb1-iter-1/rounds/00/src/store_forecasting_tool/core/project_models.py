"""Project data model with JSON persistence, input parsing and validation."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

PACKAGE_DIR = Path(__file__).resolve().parents[1]      # src/store_forecasting_tool
SRC_DIR = PACKAGE_DIR.parent                           # src
DATA_DIR = SRC_DIR / "data"
PROJECTS_DIR = DATA_DIR / "projects"
TEMPLATE_CSV_PATH = DATA_DIR / "template.csv"

PROJECT_FIELDS: tuple[str, ...] = (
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

TEXT_FIELDS: tuple[str, ...] = ("name", "city", "area", "business_circle_type")
NUMERIC_FIELDS: tuple[str, ...] = tuple(f for f in PROJECT_FIELDS if f not in TEXT_FIELDS + ("categories",))
RATIO_FIELDS: tuple[str, ...] = (
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
)
NON_NEGATIVE_FIELDS: tuple[str, ...] = (
    "monthly_rent",
    "monthly_labor_cost",
    "monthly_marketing_cost",
    "initial_investment",
)

# Industry-standard benchmark ranges used for consistency prompts.
BENCHMARKS: dict[str, tuple[float, float]] = {
    "ingredient_cost_ratio": (0.25, 0.40),
    "packaging_cost_ratio": (0.02, 0.08),
    "commission_rate": (0.00, 0.20),
    "platform_fee_rate": (0.00, 0.06),
    "conversion_rate": (0.02, 0.30),
}


def normalize_categories(categories: dict[str, float]) -> dict[str, float]:
    """Return category ratios normalised so that they sum to 1."""
    values = {str(k).strip(): max(float(v), 0.0) for k, v in categories.items()}
    if not values:
        return {}
    total = sum(values.values())
    if total <= 0:
        share = 1.0 / len(values)
        return {k: share for k in values}
    return {k: v / total for k, v in values.items()}


def parse_categories(text: str) -> dict[str, float]:
    """Parse a category string such as 'staple:40%, main:30%, drink=30' into a dict."""
    result: dict[str, float] = {}
    if not text or not str(text).strip():
        return result
    for chunk in re.split(r"[;,]", str(text)):
        chunk = chunk.strip()
        if not chunk:
            continue
        match = re.match(r"^(.+?)\s*[:=]\s*([-+]?\d*\.?\d+)\s*(%?)$", chunk)
        if not match:
            raise ValueError(f"Malformed category entry: '{chunk}' (expected name:ratio)")
        value = float(match.group(2))
        if match.group(3) == "%":
            value /= 100.0
        result[match.group(1).strip()] = value
    return result


class Project:
    """A chain-store project: geography, categories, costs and investment inputs."""

    def __init__(
        self,
        *,
        name: str,
        city: str,
        area: str,
        business_circle_type: str,
        longitude: float,
        latitude: float,
        categories: dict,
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
    ) -> None:
        try:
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
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Invalid project field value: {exc}") from exc

    def to_dict(self) -> dict[str, Any]:
        """Serialise the project into a JSON-friendly dictionary."""
        return {field: getattr(self, field) for field in PROJECT_FIELDS}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Project":
        """Create a project from a dictionary produced by to_dict or a JSON file."""
        missing = [f for f in PROJECT_FIELDS if f not in data]
        if missing:
            raise ValueError(f"Project data is missing fields: {', '.join(missing)}")
        kwargs = {f: data[f] for f in PROJECT_FIELDS}
        return cls(**kwargs)

    def __repr__(self) -> str:
        return f"Project(name={self.name!r}, city={self.city!r}, area={self.area!r})"


def validate_project(project: Project) -> list[str]:
    """Validate ranges and logical consistency.

    Returns a list of warning strings (benchmark and consistency prompts).
    Raises ValueError listing all hard range errors.
    """
    errors: list[str] = []
    warnings: list[str] = []

    if not project.name:
        errors.append("Project name must not be empty.")
    if not -180.0 <= project.longitude <= 180.0:
        errors.append("Longitude must be within [-180, 180].")
    if not -90.0 <= project.latitude <= 90.0:
        errors.append("Latitude must be within [-90, 90].")
    if project.avg_item_price <= 0:
        errors.append("Average item price must be greater than 0.")
    if project.daily_customers < 0:
        errors.append("Daily customer exposure must not be negative.")
    if not 0.0 < project.conversion_rate <= 1.0:
        errors.append("Conversion rate must be within (0, 1].")
    for field in RATIO_FIELDS:
        if field == "conversion_rate":
            continue
        value = getattr(project, field)
        if not 0.0 <= value <= 1.0:
            errors.append(f"{field} must be within [0, 1].")
    for field in NON_NEGATIVE_FIELDS:
        if getattr(project, field) < 0:
            errors.append(f"{field} must not be negative.")

    if not project.categories:
        errors.append("At least one category ratio is required.")
    elif any(v < 0 for v in project.categories.values()):
        errors.append("Category ratios must not be negative.")
    else:
        total = sum(project.categories.values())
        if abs(total - 1.0) > 0.01:
            warnings.append(
                f"Category ratios sum to {total:.2f} (expected 1.00); they will be normalised."
            )

    for field, (low, high) in BENCHMARKS.items():
        value = getattr(project, field)
        if value < low or value > high:
            warnings.append(
                f"{field} = {value:.3f} is outside the industry benchmark range [{low}, {high}]."
            )

    variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_ratio >= 1.0:
        warnings.append(
            "Variable cost ratios add up to 100% or more; no contribution margin is left."
        )
    if project.daily_customers == 0:
        warnings.append("Daily customer exposure is 0; no orders can be forecast.")
    if project.initial_investment == 0:
        warnings.append("Initial investment is 0; payback period will be reported as 0 months.")
    if project.business_circle_type == "":
        warnings.append("Business district type is empty; a neutral location factor is used.")

    if errors:
        raise ValueError("; ".join(errors))
    return warnings


def list_project_files(directory: Path | str | None = None) -> list[Path]:
    """List JSON project files stored in the projects directory."""
    folder = Path(directory) if directory is not None else PROJECTS_DIR
    if not folder.exists():
        return []
    return sorted(folder.glob("*.json"))


def _safe_file_stem(name: str) -> str:
    stem = re.sub(r"[^\w\-]+", "_", name.strip())
    return stem or "project"


def save_project(project: Project, directory: Path | str | None = None) -> Path:
    """Save the project as JSON under src/data/projects/ (or the given directory)."""
    folder = Path(directory) if directory is not None else PROJECTS_DIR
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{_safe_file_stem(project.name)}.json"
    with path.open("w", encoding="utf-8") as fh:
        json.dump(project.to_dict(), fh, ensure_ascii=False, indent=2)
    return path


def load_project(path: Path | str) -> Project:
    """Load a project from a JSON file."""
    file_path = Path(path)
    if not file_path.exists():
        raise FileNotFoundError(f"Project file not found: {file_path}")
    with file_path.open("r", encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict):
        raise ValueError("Project file must contain a JSON object.")
    return Project.from_dict(data)
