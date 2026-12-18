"""Bulk import of projects from CSV files using ``src/data/template.csv``."""

from __future__ import annotations

import csv
import io
import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from .project_models import (
    DEFAULT_CATEGORY_INFLUENCE_FACTOR,
    DEFAULT_PLATFORM_SUBSIDY_RATE,
    DEFAULT_PRICE_ELASTICITY,
    Project,
)

DATA_DIR = Path(__file__).resolve().parents[2] / "data"
TEMPLATE_PATH = DATA_DIR / "template.csv"

TEXT_FIELDS = ("name", "city", "area", "business_circle_type")

NUMERIC_FIELDS = (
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

RATE_FIELDS = {
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
    "platform_subsidy_rate",
}

DEFAULTS = {
    "platform_subsidy_rate": DEFAULT_PLATFORM_SUBSIDY_RATE,
    "price_elasticity": DEFAULT_PRICE_ELASTICITY,
    "category_influence_factor": DEFAULT_CATEGORY_INFLUENCE_FACTOR,
}

KNOWN_FIELDS = set(TEXT_FIELDS) | set(NUMERIC_FIELDS)

HEADER_ALIASES = {
    "store_name": "name",
    "project_name": "name",
    "store": "name",
    "district": "area",
    "region": "area",
    "business_district_type": "business_circle_type",
    "business_circle": "business_circle_type",
    "lon": "longitude",
    "lng": "longitude",
    "lat": "latitude",
    "price": "avg_item_price",
    "average_price": "avg_item_price",
    "avg_price": "avg_item_price",
    "customers": "daily_customers",
    "daily_traffic": "daily_customers",
    "conversion": "conversion_rate",
    "ingredient_ratio": "ingredient_cost_ratio",
    "ingredient_cost": "ingredient_cost_ratio",
    "packaging_ratio": "packaging_cost_ratio",
    "packaging_cost": "packaging_cost_ratio",
    "rent": "monthly_rent",
    "labor_cost": "monthly_labor_cost",
    "labor": "monthly_labor_cost",
    "marketing_cost": "monthly_marketing_cost",
    "marketing": "monthly_marketing_cost",
    "commission": "commission_rate",
    "platform_fee": "platform_fee_rate",
    "investment": "initial_investment",
    "subsidy_rate": "platform_subsidy_rate",
    "elasticity": "price_elasticity",
    "influence_factor": "category_influence_factor",
}


def normalize_header(header: str) -> str:
    """Normalise a CSV header into a canonical snake_case key."""
    text = re.sub(r"[^a-z0-9]+", "_", str(header).strip().lower()).strip("_")
    return HEADER_ALIASES.get(text, text)


def _parse_number(
    text: str, is_rate: bool, field_name: str, row_number: int
) -> Optional[float]:
    raw = str(text).strip()
    if raw == "":
        return None
    is_percent = raw.endswith("%")
    cleaned = raw.replace(",", "").replace("%", "").strip()
    try:
        value = float(cleaned)
    except ValueError as exc:
        raise ValueError(
            f"Row {row_number}: invalid value for '{field_name}': {raw!r}"
        ) from exc
    if is_rate and (is_percent or value > 1.0):
        value = value / 100.0
    return value


def parse_category_text(text: str) -> Dict[str, float]:
    """Parse ``"drink:0.3;snack:0.2"`` style category compositions."""
    result: Dict[str, float] = {}
    for part in re.split(r"[;,|]", text or ""):
        part = part.strip()
        if not part:
            continue
        if ":" in part:
            key, value = part.split(":", 1)
        elif "=" in part:
            key, value = part.split("=", 1)
        else:
            continue
        key = key.strip()
        value = value.strip()
        if not key or not value:
            continue
        number = float(value.replace("%", ""))
        if value.endswith("%") or number > 1.0:
            number /= 100.0
        result[key] = number
    return result


def _read_text(path: Path) -> str:
    last_error: Optional[Exception] = None
    for encoding in ("utf-8-sig", "gbk"):
        try:
            with path.open("r", encoding=encoding, newline="") as handle:
                return handle.read()
        except UnicodeDecodeError as exc:
            last_error = exc
    raise ValueError(f"Cannot decode CSV file {path}: {last_error}")


def _row_to_project(row: Dict[str, str], row_number: int) -> Optional[Project]:
    values: Dict[str, str] = {}
    categories: Dict[str, float] = {}

    for raw_key, raw_value in row.items():
        if raw_key is None:
            continue
        key = normalize_header(raw_key)
        text = "" if raw_value is None else str(raw_value).strip()
        if key in KNOWN_FIELDS:
            values[key] = text
        elif key == "categories":
            categories.update(parse_category_text(text))
        elif key.startswith("category_") or key.startswith("cat_"):
            if text:
                category_name = key.split("_", 1)[1]
                parsed = _parse_number(text, True, key, row_number)
                if parsed is not None:
                    categories[category_name] = parsed

    has_content = any(values.get(field_name) for field_name in KNOWN_FIELDS)
    if not has_content and not categories:
        return None

    kwargs: Dict[str, object] = {}
    for field_name in TEXT_FIELDS:
        kwargs[field_name] = values.get(field_name, "")
    if not kwargs["name"]:
        kwargs["name"] = f"Store_{row_number}"

    for field_name in NUMERIC_FIELDS:
        parsed = _parse_number(
            values.get(field_name, ""), field_name in RATE_FIELDS, field_name, row_number
        )
        kwargs[field_name] = parsed if parsed is not None else DEFAULTS.get(field_name, 0.0)

    return Project(categories=categories, **kwargs)  # type: ignore[arg-type]


def import_projects_from_csv(path: Path | str = TEMPLATE_PATH) -> List[Project]:
    """Read a CSV file and return one Project per non-empty row.

    Column headers are normalised (case, spaces, punctuation) and common
    aliases are accepted. Category columns can be given as ``category_<name>``
    or as a single ``categories`` column. Rate values given as percentages
    (e.g. ``30%`` or ``30``) are converted to ratios.
    """
    csv_path = Path(path)
    if not csv_path.exists():
        raise FileNotFoundError(f"CSV file not found: {csv_path}")

    text = _read_text(csv_path)
    reader = csv.DictReader(io.StringIO(text))
    projects: List[Project] = []
    for row_number, row in enumerate(reader, start=1):
        project = _row_to_project(row, row_number)
        if project is not None:
            projects.append(project)
    return projects


def extract_key_metrics(project: Project) -> Dict[str, float]:
    """Return the key metrics extracted from an imported project."""
    return {
        "avg_item_price": project.avg_item_price,
        "daily_customers": project.daily_customers,
        "conversion_rate": project.conversion_rate,
        "ingredient_cost_ratio": project.ingredient_cost_ratio,
        "packaging_cost_ratio": project.packaging_cost_ratio,
        "monthly_rent": project.monthly_rent,
        "monthly_labor_cost": project.monthly_labor_cost,
        "monthly_marketing_cost": project.monthly_marketing_cost,
        "initial_investment": project.initial_investment,
    }
