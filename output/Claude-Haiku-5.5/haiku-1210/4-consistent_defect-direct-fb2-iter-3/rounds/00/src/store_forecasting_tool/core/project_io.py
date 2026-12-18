"""Project persistence (JSON files) and bulk CSV import."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Dict, List, Optional, Union

import pandas as pd

from ..core.project_models import NUMERIC_FIELDS, RATIO_FIELDS, Project

SRC_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = SRC_DIR / "data"
PROJECTS_DIR = DATA_DIR / "projects"
TEMPLATE_PATH = DATA_DIR / "template.csv"

_FIELD_DEFAULTS: Dict[str, float] = {
    "subsidy_rate": 0.05,
    "price_elasticity": 1.5,
    "category_influence": 1.0,
}

# Common header aliases mapped to Project field names (keys are normalised headers).
_HEADER_ALIASES: Dict[str, str] = {
    "project_name": "name",
    "store_name": "name",
    "store": "name",
    "region": "area",
    "district": "area",
    "business_district_type": "business_circle_type",
    "business_district": "business_circle_type",
    "business_circle": "business_circle_type",
    "circle_type": "business_circle_type",
    "lon": "longitude",
    "lng": "longitude",
    "long": "longitude",
    "lat": "latitude",
    "price": "avg_item_price",
    "average_price": "avg_item_price",
    "avg_price": "avg_item_price",
    "customers": "daily_customers",
    "daily_customer_flow": "daily_customers",
    "conversion": "conversion_rate",
    "order_conversion_rate": "conversion_rate",
    "ingredient_ratio": "ingredient_cost_ratio",
    "packaging_ratio": "packaging_cost_ratio",
    "rent": "monthly_rent",
    "labor_cost": "monthly_labor_cost",
    "labor": "monthly_labor_cost",
    "marketing_cost": "monthly_marketing_cost",
    "marketing": "monthly_marketing_cost",
    "commission": "commission_rate",
    "platform_fee": "platform_fee_rate",
    "investment": "initial_investment",
    "elasticity": "price_elasticity",
    "subsidy": "subsidy_rate",
}


def _safe_file_stem(name: str) -> str:
    stem = re.sub(r"[^\w\-]+", "_", name.strip())
    return stem or "project"


def project_file_path(name: str) -> Path:
    """Return the JSON file path used for a project name under src/data/projects/."""
    return PROJECTS_DIR / f"{_safe_file_stem(name)}.json"


def save_project(project: Project, path: Optional[Union[str, Path]] = None) -> Path:
    """Save a project as JSON. Returns the written file path."""
    target = Path(path) if path else project_file_path(project.name)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps(project.to_dict(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return target


def load_project(name_or_path: Union[str, Path]) -> Project:
    """Load a project from a JSON file path or from a project name."""
    candidate = Path(str(name_or_path))
    target = candidate if candidate.is_file() else project_file_path(str(name_or_path))
    if not target.is_file():
        raise FileNotFoundError(f"Project file not found: {target}")
    data = json.loads(target.read_text(encoding="utf-8"))
    return Project.from_dict(data)


def list_projects() -> List[str]:
    """Return the names of projects stored under src/data/projects/."""
    if not PROJECTS_DIR.is_dir():
        return []
    return sorted(path.stem for path in PROJECTS_DIR.glob("*.json"))


def _normalise_header(header) -> str:
    return re.sub(r"[\s\-]+", "_", str(header).strip().lower())


def _to_float(text, field: str, default: float) -> float:
    raw = str(text).strip().replace(",", "")
    if raw == "":
        return default
    try:
        if raw.endswith("%"):
            return float(raw[:-1]) / 100.0
        return float(raw)
    except ValueError as exc:
        raise ValueError(f"Field '{field}' has a non-numeric value '{text}'.") from exc


def _parse_categories(raw: str, row: Dict[str, str]) -> Dict[str, float]:
    categories: Dict[str, float] = {}
    raw = raw.strip()
    if raw.startswith("{"):
        categories = {str(k): float(v) for k, v in json.loads(raw).items()}
    elif raw:
        for part in raw.split(";"):
            if ":" in part:
                name, value = part.rsplit(":", 1)
                categories[name.strip()] = _to_float(value, "categories", 0.0)
    else:
        for key, value in row.items():
            for prefix in ("category_", "cat_"):
                if key.startswith(prefix) and str(value).strip():
                    try:
                        categories[key[len(prefix):]] = float(str(value).strip().rstrip("%"))
                    except ValueError:
                        pass  # non-numeric columns are not ratios
                    break
    categories = {k: v for k, v in categories.items() if k and v > 0}
    if categories:
        total = sum(categories.values())
        if total > 1.5:  # percentages such as 40 / 35 / 25
            categories = {k: v / 100.0 for k, v in categories.items()}
    return categories or {"Default": 1.0}


def _row_to_project(row: Dict[str, str], index: int) -> Project:
    mapped: Dict[str, str] = {}
    for key, value in row.items():
        canonical = _HEADER_ALIASES.get(key, key)
        if canonical not in mapped or not mapped[canonical]:
            mapped[canonical] = value

    numbers: Dict[str, float] = {}
    for field in NUMERIC_FIELDS:
        value = _to_float(mapped.get(field, ""), field, _FIELD_DEFAULTS.get(field, 0.0))
        if field in RATIO_FIELDS and value > 1.0:
            value /= 100.0
        numbers[field] = value

    categories = _parse_categories(mapped.get("categories", ""), row)
    name = mapped.get("name", "").strip() or f"project_{index + 1}"

    return Project(
        name=name,
        city=mapped.get("city", "").strip(),
        area=mapped.get("area", "").strip(),
        business_circle_type=mapped.get("business_circle_type", "").strip(),
        categories=categories,
        **numbers,
    )


def import_projects_from_csv(csv_path: Optional[Union[str, Path]] = None) -> List[Project]:
    """Bulk import projects from a CSV file (defaults to src/data/template.csv).

    Headers are normalised and matched to Project fields (with common aliases);
    category ratios are read from a `categories` column or `category_<name>` columns.
    Blank rows are skipped.
    """
    path = Path(csv_path) if csv_path else TEMPLATE_PATH
    if not path.is_file():
        raise FileNotFoundError(f"CSV file not found: {path}")
    frame = pd.read_csv(
        path,
        dtype=str,
        keep_default_na=False,
        skipinitialspace=True,
        encoding="utf-8-sig",
    )
    frame.columns = [_normalise_header(column) for column in frame.columns]
    projects: List[Project] = []
    for index, record in enumerate(frame.to_dict(orient="records")):
        row = {k: ("" if v is None else str(v).strip()) for k, v in record.items()}
        if not any(row.values()):
            continue
        projects.append(_row_to_project(row, index))
    return projects
