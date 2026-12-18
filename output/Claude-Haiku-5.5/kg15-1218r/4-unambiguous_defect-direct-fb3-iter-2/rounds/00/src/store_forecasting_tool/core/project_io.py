"""JSON project persistence and CSV bulk import."""

from __future__ import annotations

import json
import re
import warnings
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set

import pandas as pd

from .project_models import Project
from .validators import normalize_categories

ROOT_DIR = Path(__file__).resolve().parents[3]
DATA_DIR = ROOT_DIR / "src" / "data"
PROJECTS_DIR = DATA_DIR / "projects"
TEMPLATE_PATH = DATA_DIR / "template.csv"

RATIO_FIELDS = {
    "ingredient_cost_ratio", "packaging_cost_ratio", "commission_rate",
    "platform_fee_rate", "conversion_rate", "subsidy_rate",
}
STRING_FIELDS = {"name", "city", "area", "business_circle_type"}

# Accepted CSV column names (after normalisation) for each project field.
FIELD_ALIASES: Dict[str, List[str]] = {
    "name": ["name", "store_name", "store", "shop_name", "project_name"],
    "city": ["city"],
    "area": ["area", "region", "district", "city_region"],
    "business_circle_type": ["business_circle_type", "business_district_type",
                             "business_circle", "circle_type", "district_type"],
    "longitude": ["longitude", "lng", "lon", "long"],
    "latitude": ["latitude", "lat"],
    "avg_item_price": ["avg_item_price", "average_item_price", "avg_price",
                       "unit_price", "customer_unit_price"],
    "daily_customers": ["daily_customers", "daily_traffic", "daily_passenger_flow",
                        "passenger_flow", "exposure"],
    "conversion_rate": ["conversion_rate", "in_store_conversion_rate", "conversion"],
    "ingredient_cost_ratio": ["ingredient_cost_ratio", "ingredient_ratio", "food_cost_ratio"],
    "packaging_cost_ratio": ["packaging_cost_ratio", "packaging_ratio"],
    "monthly_rent": ["monthly_rent", "rent"],
    "monthly_labor_cost": ["monthly_labor_cost", "labor_cost", "monthly_labor", "salary"],
    "monthly_marketing_cost": ["monthly_marketing_cost", "marketing_cost", "promotion_cost"],
    "commission_rate": ["commission_rate", "commission"],
    "platform_fee_rate": ["platform_fee_rate", "platform_fee", "platform_rate"],
    "initial_investment": ["initial_investment", "investment", "capex"],
    "subsidy_rate": ["subsidy_rate", "platform_subsidy_rate"],
    "price_elasticity": ["price_elasticity", "elasticity"],
    "category_influence": ["category_influence", "category_influence_factor"],
}


def _safe_filename(name: str) -> str:
    cleaned = re.sub(r"[^\w\-]+", "_", name.strip())
    return cleaned or "project"


def project_path(name: str) -> Path:
    """Return the JSON file path used for a project name."""
    return PROJECTS_DIR / f"{_safe_filename(name)}.json"


def save_project(project: Project, path: Optional[str] = None) -> Path:
    """Save a project as JSON. Relative paths are placed under PROJECTS_DIR."""
    if path:
        target = Path(path)
        if not target.is_absolute():
            target = PROJECTS_DIR / target
    else:
        target = project_path(project.name)
    target.parent.mkdir(parents=True, exist_ok=True)
    with open(target, "w", encoding="utf-8") as handle:
        json.dump(project.to_dict(), handle, ensure_ascii=False, indent=2)
    return target


def load_project(path_or_name: str) -> Project:
    """Load a project from a JSON file path or from a saved project name."""
    candidate = Path(path_or_name)
    if not candidate.suffix:
        candidate = project_path(str(path_or_name))
    elif not candidate.is_absolute() and not candidate.exists():
        candidate = PROJECTS_DIR / candidate
    if not candidate.exists():
        raise FileNotFoundError(f"project file not found: {candidate}")
    with open(candidate, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError("project file must contain a JSON object")
    return Project.from_dict(data)


def list_projects() -> List[str]:
    """Return the names (file stems) of all saved projects."""
    PROJECTS_DIR.mkdir(parents=True, exist_ok=True)
    return sorted(p.stem for p in PROJECTS_DIR.glob("*.json"))


def _normalize_header(header: Any) -> str:
    return re.sub(r"[\s\-]+", "_", str(header).strip().lower())


def _parse_number(raw: Any) -> Optional[float]:
    """Parse a numeric cell; supports thousands separators and percent signs."""
    if raw is None:
        return None
    text = str(raw).strip()
    if text == "" or text.lower() in {"nan", "none", "null"}:
        return None
    is_percent = "%" in text
    cleaned = text.replace(",", "").replace("%", "").strip()
    value = float(cleaned)
    return value / 100.0 if is_percent else value


def _row_to_project(row: pd.Series, index: int, column_map: Dict[str, str],
                    category_cols: Sequence[str], categories_col: Optional[str]) -> Project:
    data: Dict[str, Any] = {}
    for field_name in FIELD_ALIASES:
        column = column_map.get(field_name)
        if column is None:
            continue
        raw = row[column]
        if field_name in STRING_FIELDS:
            text = str(raw).strip() if raw is not None else ""
            if text:
                data[field_name] = text
            continue
        value = _parse_number(raw)
        if value is None:
            continue
        if field_name in RATIO_FIELDS and value > 1.0:
            value /= 100.0
        data[field_name] = value

    data.setdefault("name", f"store_{index + 1}")

    categories: Dict[str, float] = {}
    if categories_col is not None and str(row[categories_col]).strip():
        parsed = json.loads(str(row[categories_col]))
        categories = {str(k): float(v) for k, v in dict(parsed).items()}
    for column in category_cols:
        value = _parse_number(row[column])
        if value is None:
            continue
        cat_name = re.sub(r"^(category|cat)_", "", column)
        categories[cat_name] = value
    data["categories"] = normalize_categories(categories)

    return Project.from_dict(data)


def import_projects_from_csv(csv_path: Optional[str] = None) -> List[Project]:
    """Bulk import projects from CSV (defaults to src/data/template.csv).

    Column names are matched case-insensitively against field aliases.
    Category ratios are read from columns named ``category_<name>`` (or
    ``cat_<name>``), or from a JSON ``categories`` column. Rows that cannot be
    converted into a valid project are skipped with a warning.
    """
    path = Path(csv_path) if csv_path else TEMPLATE_PATH
    if not path.exists():
        raise FileNotFoundError(f"CSV file not found: {path}")

    frame = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    frame.columns = [_normalize_header(c) for c in frame.columns]

    column_map: Dict[str, str] = {}
    for field_name, aliases in FIELD_ALIASES.items():
        for alias in aliases:
            if alias in frame.columns:
                column_map[field_name] = alias
                break

    alias_columns: Set[str] = {a for aliases in FIELD_ALIASES.values() for a in aliases}
    category_cols = [c for c in frame.columns
                     if re.match(r"^(category|cat)_", c) and c not in alias_columns]
    categories_col = "categories" if "categories" in frame.columns else None

    projects: List[Project] = []
    for index, (_, row) in enumerate(frame.iterrows()):
        if all(str(v).strip() == "" for v in row.values):
            continue
        try:
            projects.append(_row_to_project(row, index, column_map, category_cols, categories_col))
        except (ValueError, TypeError, json.JSONDecodeError) as exc:
            warnings.warn(f"CSV row {index + 2} skipped: {exc}")
    return projects
