"""Project persistence (JSON) and bulk import (CSV)."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Union

import pandas as pd

from .project_models import Project, TEXT_FIELDS
from .validators import normalize_categories

SRC_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = SRC_DIR / "data"
PROJECTS_DIR = DATA_DIR / "projects"
TEMPLATE_CSV_PATH = DATA_DIR / "template.csv"

FIELD_ALIASES: Dict[str, List[str]] = {
    "name": ["name", "project_name", "store_name", "store"],
    "city": ["city"],
    "area": ["area", "region", "district"],
    "business_circle_type": [
        "business_circle_type", "business_circle", "business_district_type",
        "district_type", "circle_type",
    ],
    "longitude": ["longitude", "lng", "lon"],
    "latitude": ["latitude", "lat"],
    "avg_item_price": ["avg_item_price", "average_price", "unit_price", "avg_price"],
    "daily_customers": ["daily_customers", "daily_traffic", "exposure_base", "daily_passenger_flow"],
    "conversion_rate": ["conversion_rate", "in_store_conversion_rate", "instore_conversion_rate"],
    "ingredient_cost_ratio": ["ingredient_cost_ratio", "ingredient_ratio", "food_cost_ratio"],
    "packaging_cost_ratio": ["packaging_cost_ratio", "packaging_ratio"],
    "monthly_rent": ["monthly_rent", "rent"],
    "monthly_labor_cost": ["monthly_labor_cost", "labor_cost", "labor"],
    "monthly_marketing_cost": ["monthly_marketing_cost", "marketing_cost", "marketing"],
    "commission_rate": ["commission_rate", "commission"],
    "platform_fee_rate": ["platform_fee_rate", "platform_fee", "delivery_fee_rate"],
    "initial_investment": ["initial_investment", "investment", "capex"],
}
RATIO_FIELDS = (
    "conversion_rate", "ingredient_cost_ratio", "packaging_cost_ratio",
    "commission_rate", "platform_fee_rate",
)
NUMERIC_FIELDS = tuple(f for f in FIELD_ALIASES if f not in TEXT_FIELDS)
CATEGORY_PREFIXES = ("category_", "cat_")


def _safe_stem(name: str) -> str:
    return re.sub(r'[\\/:*?"<>|\s]+', "_", name.strip()) or "project"


def save_project(project: Project, directory: Optional[Union[str, Path]] = None) -> Path:
    """Save a project as JSON under src/data/projects/ (or the given directory)."""
    target_dir = Path(directory) if directory else PROJECTS_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    path = target_dir / f"{_safe_stem(project.name)}.json"
    with path.open("w", encoding="utf-8") as fh:
        json.dump(project.to_dict(), fh, ensure_ascii=False, indent=2)
    return path


def load_project(path_or_name: Union[str, Path]) -> Project:
    """Load a project from a JSON path, or from a name inside src/data/projects/."""
    candidate = Path(str(path_or_name)).expanduser()
    if not candidate.is_file():
        name = str(path_or_name)
        candidate = PROJECTS_DIR / (name if name.endswith(".json") else f"{name}.json")
    if not candidate.is_file():
        raise FileNotFoundError(f"Project file not found: {path_or_name}")
    with candidate.open("r", encoding="utf-8") as fh:
        data = json.load(fh)
    return Project.from_dict(data)


def list_project_files() -> List[Path]:
    """List saved project JSON files."""
    if not PROJECTS_DIR.exists():
        return []
    return sorted(PROJECTS_DIR.glob("*.json"))


def _normalize_header(column: Any) -> str:
    return re.sub(r"[\s\-]+", "_", str(column).strip().lower())


def _read_csv(path: Path) -> pd.DataFrame:
    for encoding in ("utf-8-sig", "gbk"):
        try:
            return pd.read_csv(path, dtype=str, keep_default_na=False, encoding=encoding)
        except UnicodeDecodeError:
            continue
    raise ValueError(f"Unable to decode CSV file: {path}")


def _pick(record: Mapping[str, str], field_name: str) -> Optional[str]:
    for alias in FIELD_ALIASES[field_name]:
        value = record.get(alias)
        if value is not None and str(value).strip() != "":
            return str(value).strip()
    return None


def _parse_number(raw: Optional[str], field_name: str, row_number: int) -> float:
    if raw is None:
        return 0.0
    text = raw.strip()
    percent = text.endswith("%")
    if percent:
        text = text[:-1].strip()
    try:
        value = float(text)
    except ValueError:
        raise ValueError(
            f"Row {row_number}: field '{field_name}' must be numeric, got {raw!r}"
        ) from None
    if percent or (field_name in RATIO_FIELDS and value > 1.0):
        value /= 100.0
    return value


def _parse_categories(record: Mapping[str, str], row_number: int) -> Dict[str, float]:
    categories: Dict[str, float] = {}
    for column, raw in record.items():
        for prefix in CATEGORY_PREFIXES:
            if column.startswith(prefix) and str(raw).strip():
                key = column[len(prefix):]
                if key:
                    text = str(raw).strip().rstrip("%")
                    try:
                        categories[key] = float(text)
                    except ValueError:
                        raise ValueError(
                            f"Row {row_number}: category column '{column}' must be numeric"
                        ) from None
                break
    if not categories and str(record.get("categories", "")).strip():
        try:
            parsed = json.loads(str(record["categories"]))
            categories = {str(k): float(v) for k, v in parsed.items()}
        except (ValueError, TypeError, AttributeError):
            raise ValueError(f"Row {row_number}: 'categories' must be a JSON object") from None
    if not categories:
        categories = {"default": 1.0}
    return normalize_categories(categories)


def _row_to_project(record: Mapping[str, str], row_number: int) -> Project:
    values: Dict[str, Any] = {}
    for field_name in TEXT_FIELDS:
        values[field_name] = _pick(record, field_name) or ""
    if not values["name"]:
        values["name"] = f"store_row_{row_number}"
    for field_name in NUMERIC_FIELDS:
        raw = _pick(record, field_name)
        values[field_name] = _parse_number(raw, field_name, row_number)
    values["categories"] = _parse_categories(record, row_number)
    return Project(**values)


def import_projects_from_csv(csv_path: Optional[Union[str, Path]] = None) -> List[Project]:
    """Import projects from a CSV file (defaults to src/data/template.csv).

    Column headers are matched case-insensitively against known field
    aliases; category columns use the ``category_<name>`` prefix.
    """
    path = Path(csv_path) if csv_path else TEMPLATE_CSV_PATH
    if not path.is_file():
        raise FileNotFoundError(f"CSV file not found: {path}")
    frame = _read_csv(path)
    frame.columns = [_normalize_header(c) for c in frame.columns]
    projects: List[Project] = []
    for index, record in enumerate(frame.to_dict(orient="records")):
        if not any(str(v).strip() for v in record.values()):
            continue
        projects.append(_row_to_project(record, row_number=index + 2))
    return projects
