"""Project file persistence (JSON) and bulk CSV import."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Dict, List, Optional, Union

import pandas as pd

from .project_models import (
    DEFAULT_CATEGORY_INFLUENCE,
    DEFAULT_PRICE_ELASTICITY,
    DEFAULT_SUBSIDY_RATE,
    Project,
)

# src/store_forecasting_tool/core/project_io.py -> src/
SRC_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = SRC_DIR / "data"
PROJECTS_DIR = DATA_DIR / "projects"
TEMPLATE_CSV = DATA_DIR / "template.csv"

DEFAULT_CATEGORIES = {"staple": 0.5, "snack": 0.3, "beverage": 0.2}

FIELD_ALIASES: Dict[str, tuple] = {
    "name": ("name", "project_name", "store_name", "store", "project"),
    "city": ("city",),
    "area": ("area", "region", "district", "county"),
    "business_circle_type": (
        "business_circle_type", "business_circle", "business_district_type",
        "district_type", "business_type", "circle_type",
    ),
    "longitude": ("longitude", "lon", "lng", "long"),
    "latitude": ("latitude", "lat"),
    "avg_item_price": ("avg_item_price", "average_item_price", "avg_price", "unit_price",
                       "average_price", "customer_unit_price"),
    "daily_customers": ("daily_customers", "daily_customer_flow", "daily_traffic", "exposure",
                        "daily_passenger_flow", "customer_flow"),
    "conversion_rate": ("conversion_rate", "in_store_conversion_rate", "conversion"),
    "ingredient_cost_ratio": ("ingredient_cost_ratio", "ingredient_ratio", "food_cost_ratio",
                              "ingredient_cost"),
    "packaging_cost_ratio": ("packaging_cost_ratio", "packaging_ratio", "packaging_cost"),
    "monthly_rent": ("monthly_rent", "rent"),
    "monthly_labor_cost": ("monthly_labor_cost", "labor_cost", "monthly_labor",
                           "personnel_cost", "salary"),
    "monthly_marketing_cost": ("monthly_marketing_cost", "marketing_cost", "promotion_cost",
                               "monthly_marketing", "promotional_expense"),
    "commission_rate": ("commission_rate", "commission"),
    "platform_fee_rate": ("platform_fee_rate", "platform_fee", "delivery_platform_fee"),
    "initial_investment": ("initial_investment", "investment", "capex", "total_investment"),
    "subsidy_rate": ("subsidy_rate", "platform_subsidy_rate"),
    "price_elasticity": ("price_elasticity", "elasticity"),
    "category_influence": ("category_influence", "category_influence_factor"),
    "categories": ("categories",),
}

RATE_FIELDS = {
    "ingredient_cost_ratio", "packaging_cost_ratio", "commission_rate",
    "platform_fee_rate", "conversion_rate", "subsidy_rate",
}

NUMERIC_IMPORT_DEFAULTS: Dict[str, float] = {
    "longitude": 0.0,
    "latitude": 0.0,
    "avg_item_price": 30.0,
    "daily_customers": 300.0,
    "conversion_rate": 0.3,
    "ingredient_cost_ratio": 0.30,
    "packaging_cost_ratio": 0.05,
    "monthly_rent": 0.0,
    "monthly_labor_cost": 0.0,
    "monthly_marketing_cost": 0.0,
    "commission_rate": 0.0,
    "platform_fee_rate": 0.0,
    "initial_investment": 0.0,
    "subsidy_rate": DEFAULT_SUBSIDY_RATE,
    "price_elasticity": DEFAULT_PRICE_ELASTICITY,
    "category_influence": DEFAULT_CATEGORY_INFLUENCE,
}

_RESERVED_COLUMNS = {alias for aliases in FIELD_ALIASES.values() for alias in aliases}

_CAT_WORDS = {"category", "categories", "cat"}
_NAME_WORDS = {"name", "names", "label"}
_RATIO_WORDS = {
    "ratio", "ratios", "proportion", "proportions", "share", "shares",
    "percent", "pct", "rate",
}


def _safe_filename(name: str) -> str:
    cleaned = re.sub(r"[^\w\-\.]+", "_", str(name).strip())
    return cleaned or "project"


def save_project(project: Project, directory: Optional[Union[str, Path]] = None) -> Path:
    """Save a project as JSON. Default directory is src/data/projects/."""
    target_dir = Path(directory) if directory else PROJECTS_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    path = target_dir / f"{_safe_filename(project.name)}.json"
    path.write_text(json.dumps(project.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def load_project(path_or_name: Union[str, Path], directory: Optional[Union[str, Path]] = None) -> Project:
    """Load a project from a JSON file path or from a project name in the projects directory."""
    candidate = Path(path_or_name)
    if not candidate.exists():
        base = Path(directory) if directory else PROJECTS_DIR
        candidate = base / f"{_safe_filename(str(path_or_name))}.json"
    if not candidate.exists():
        raise FileNotFoundError(f"Project file not found: {path_or_name}")
    data = json.loads(candidate.read_text(encoding="utf-8"))
    return Project.from_dict(data)


def list_projects(directory: Optional[Union[str, Path]] = None) -> List[str]:
    """Return the names of saved project files."""
    base = Path(directory) if directory else PROJECTS_DIR
    if not base.exists():
        return []
    return sorted(p.stem for p in base.glob("*.json"))


def parse_category_text(text: str) -> Dict[str, float]:
    """Parse text such as ``staple:0.5,snack:0.3;beverage:0.2`` into a dict."""
    categories: Dict[str, float] = {}
    for part in re.split(r"[;,]", str(text)):
        if ":" in part:
            key, value = part.split(":", 1)
        elif "=" in part:
            key, value = part.split("=", 1)
        else:
            continue
        key = key.strip()
        try:
            number = float(value.strip().replace("%", ""))
        except ValueError:
            continue
        if "%" in str(value):
            number /= 100.0
        if key:
            categories[key] = number
    return categories


def _normalize_column(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(name).strip().lower()).strip("_")


def _parse_number(text, default: float) -> float:
    raw = str(text).strip()
    if raw == "" or raw.lower() == "nan":
        return float(default)
    is_percent = raw.endswith("%")
    cleaned = raw.replace("%", "").replace(",", "").replace("$", "").replace("\u00a5", "").strip()
    try:
        value = float(cleaned)
    except ValueError:
        return float(default)
    return value / 100.0 if is_percent else value


def _is_number(text: str) -> bool:
    cleaned = str(text).strip().replace("%", "").replace(",", "")
    if cleaned == "":
        return False
    try:
        float(cleaned)
        return True
    except ValueError:
        return False


def _as_ratio(value: float) -> float:
    return value / 100.0 if value > 1.0 else value


def _find_column(field: str, norm_map: Dict[str, str]) -> Optional[str]:
    for alias in FIELD_ALIASES.get(field, (field,)):
        if alias in norm_map:
            return norm_map[alias]
    return None


def _extract_categories(row, norm_map: Dict[str, str]) -> Dict[str, float]:
    """Extract category proportions from a CSV row.

    Supported layouts:
      * ``category_<name>`` / ``cat_<name>`` numeric columns
      * name/ratio column pairs sharing a stem, e.g. ``category_1_name`` +
        ``category_1_ratio``, ``level1_category`` + ``level1_ratio``
      * a single ``categories`` column such as ``staple:0.5;snack:0.3``
    """
    entries: Dict[str, dict] = {}
    for norm, column in norm_map.items():
        if norm in _RESERVED_COLUMNS:
            continue
        tokens = [t for t in norm.split("_") if t]
        has_cat = any(t in _CAT_WORDS or t.startswith("cat") for t in tokens)
        has_ratio = any(t in _RATIO_WORDS for t in tokens)
        if not has_cat and not has_ratio:
            continue
        stem_tokens = [t for t in tokens if t not in _CAT_WORDS | _NAME_WORDS | _RATIO_WORDS]
        stem = "_".join(stem_tokens)
        entry = entries.setdefault(stem, {"name": None, "ratio": None, "ratio_has_cat": False})
        text = str(row[column]).strip()
        if has_ratio or (has_cat and _is_number(text)):
            if entry["ratio"] is None:
                entry["ratio"] = column
                entry["ratio_has_cat"] = has_cat
        elif has_cat and text:
            entry["name"] = column

    categories: Dict[str, float] = {}
    for stem, entry in entries.items():
        ratio_column = entry["ratio"]
        if ratio_column is None:
            continue
        if entry["name"] is not None:
            name = str(row[entry["name"]]).strip()
        elif entry["ratio_has_cat"]:
            name = stem
        else:
            continue
        if not name:
            continue
        value = _parse_number(row[ratio_column], -1.0)
        if value < 0:
            continue
        categories[name] = _as_ratio(value)

    if not categories and "categories" in norm_map:
        categories = {
            k: _as_ratio(v) for k, v in parse_category_text(row[norm_map["categories"]]).items()
        }
    if not categories:
        categories = dict(DEFAULT_CATEGORIES)
    total = sum(categories.values())
    if total > 0:
        categories = {k: v / total for k, v in categories.items()}
    return categories


def _row_to_project(row, norm_map: Dict[str, str], index: int) -> Project:
    def raw_text(field: str) -> str:
        column = _find_column(field, norm_map)
        return str(row[column]) if column is not None else ""

    data: Dict[str, object] = {
        "name": raw_text("name").strip() or f"project_{index + 1}",
        "city": raw_text("city").strip(),
        "area": raw_text("area").strip(),
        "business_circle_type": raw_text("business_circle_type").strip(),
    }
    for field, default in NUMERIC_IMPORT_DEFAULTS.items():
        value = _parse_number(raw_text(field), default)
        if field in RATE_FIELDS:
            value = _as_ratio(value)
        data[field] = value
    data["categories"] = _extract_categories(row, norm_map)
    return Project(**data)


def import_projects_from_csv(path: Union[str, Path]) -> List[Project]:
    """Bulk import projects from a CSV file (see src/data/template.csv).

    Column names are matched case-insensitively and with common aliases.
    Category proportions are detected from category columns, name/ratio
    column pairs, or a ``categories`` column. Missing values fall back to
    documented defaults.
    """
    csv_path = Path(path)
    if not csv_path.exists():
        raise FileNotFoundError(f"CSV file not found: {csv_path}")
    frame = pd.read_csv(csv_path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    norm_map = {_normalize_column(col): col for col in frame.columns}
    projects: List[Project] = []
    for index, row in frame.iterrows():
        if all(str(value).strip() == "" for value in row.values):
            continue
        projects.append(_row_to_project(row, norm_map, index))
    return projects
