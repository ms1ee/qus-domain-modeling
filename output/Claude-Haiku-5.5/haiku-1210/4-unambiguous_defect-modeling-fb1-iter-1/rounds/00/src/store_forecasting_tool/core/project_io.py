"""JSON project persistence and CSV bulk import."""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Union

import pandas as pd

from .project_models import NUMERIC_FIELDS, TEXT_FIELDS, Project
from .validation import VALIDATION_RULES

DATA_DIR = Path(__file__).resolve().parents[2] / "data"
PROJECTS_DIR = DATA_DIR / "projects"
TEMPLATE_PATH = DATA_DIR / "template.csv"

FIELD_ALIASES: Dict[str, tuple] = {
    "name": ("store_name", "store", "project_name", "门店名称", "门店"),
    "city": ("城市",),
    "area": ("region", "district", "区域"),
    "business_circle_type": ("business_district_type", "business_district", "商圈类型", "商圈"),
    "longitude": ("lng", "lon", "经度"),
    "latitude": ("lat", "纬度"),
    "avg_item_price": ("average_price", "unit_price", "客单价"),
    "daily_customers": ("daily_traffic", "exposure", "日客流"),
    "conversion_rate": ("in_store_conversion_rate", "conversion", "转化率"),
    "ingredient_cost_ratio": ("ingredient_ratio", "食材成本率"),
    "packaging_cost_ratio": ("packaging_ratio", "包材成本率"),
    "monthly_rent": ("rent", "月租金"),
    "monthly_labor_cost": ("labor_cost", "labor", "月人工成本"),
    "monthly_marketing_cost": ("marketing_cost", "marketing", "月营销费用"),
    "commission_rate": ("commission", "佣金率"),
    "platform_fee_rate": ("platform_fee", "平台服务费率"),
    "initial_investment": ("investment", "初始投资"),
}


def _normalise_column(column: Any) -> str:
    return re.sub(r"\s+", "_", str(column).strip().lower())


def _lookup(row: Mapping[str, str], field: str) -> Optional[str]:
    for key in (field, *FIELD_ALIASES.get(field, ())):
        normalised = _normalise_column(key)
        value = row.get(normalised)
        if value is not None and str(value).strip() != "":
            return str(value).strip()
    return None


def _parse_number(raw: Optional[str], field: str, row_index: int) -> float:
    """Parse a numeric cell; percentages such as ``5%`` are converted to fractions."""
    if raw is None:
        rule = VALIDATION_RULES.get(field)
        return float(rule.benchmark_value) if rule else 0.0
    text = raw.replace(",", "").strip()
    percent = text.endswith("%")
    if percent:
        text = text[:-1].strip()
    try:
        value = float(text)
    except ValueError as exc:
        raise ValueError(f"Row {row_index}: invalid number for '{field}': {raw!r}") from exc
    return value / 100.0 if percent else value


def _parse_ratio(raw: str, row_index: int, key: str) -> float:
    return _parse_number(raw, key, row_index)


def _parse_categories(row: Mapping[str, str], row_index: int) -> Dict[str, float]:
    categories: Dict[str, float] = {}
    raw = _lookup(row, "categories")
    if raw:
        for part in re.split(r"[,;，；|]", raw):
            if not part.strip():
                continue
            pieces = re.split(r"[:：=]", part, maxsplit=1)
            if len(pieces) != 2:
                raise ValueError(f"Row {row_index}: category entry must be 'name:ratio': {part!r}")
            categories[pieces[0].strip()] = _parse_ratio(pieces[1].strip(), row_index, "categories")
    else:
        for column, value in row.items():
            if column.startswith("category_") and str(value).strip():
                name = column[len("category_"):]
                categories[name] = _parse_ratio(str(value).strip(), row_index, column)
    total = sum(categories.values())
    if total > 1.5:  # values given as percentages, e.g. 50 / 30 / 20
        categories = {k: v / 100.0 for k, v in categories.items()}
    return categories


def _read_csv(path: Path) -> pd.DataFrame:
    for encoding in ("utf-8-sig", "gbk"):
        try:
            return pd.read_csv(path, dtype=str, keep_default_na=False, encoding=encoding)
        except UnicodeDecodeError:
            continue
    raise ValueError(f"Cannot decode CSV file: {path}")


def _project_from_row(row: Mapping[str, str], row_index: int) -> Project:
    kwargs: Dict[str, Any] = {}
    for field in TEXT_FIELDS:
        value = _lookup(row, field)
        if value is None:
            value = f"Store_{row_index}" if field == "name" else ""
        kwargs[field] = value
    for field in NUMERIC_FIELDS:
        kwargs[field] = _parse_number(_lookup(row, field), field, row_index)
    categories = _parse_categories(row, row_index)
    return Project(categories=categories, **kwargs)


def import_projects_from_csv(csv_path: Union[str, Path, None] = None) -> List[Project]:
    """Bulk-import projects from a CSV file (defaults to ``src/data/template.csv``).

    Column names are matched case-insensitively against the Project field names
    (and a few aliases). Categories may be given as a ``categories`` column
    (``Rice:0.5;Drinks:0.3;Dessert:0.2``) or as ``category_<name>`` columns.
    Missing numeric values fall back to industry benchmark values.
    """
    path = Path(csv_path) if csv_path else TEMPLATE_PATH
    if not path.exists():
        raise FileNotFoundError(f"CSV file not found: {path}")
    frame = _read_csv(path)
    projects: List[Project] = []
    for index, record in enumerate(frame.to_dict(orient="records"), start=1):
        row = {
            _normalise_column(k): ("" if v is None else str(v)) for k, v in record.items()
        }
        if not any(value.strip() for value in row.values()):
            continue
        projects.append(_project_from_row(row, index))
    return projects


def project_file_path(name: str) -> Path:
    """Return the JSON file path used for a project name."""
    safe = re.sub(r"[\\/:*?\"<>|\s]+", "_", name.strip()) or "project"
    return PROJECTS_DIR / f"{safe}.json"


def save_project(project: Project, file_path: Union[str, Path, None] = None) -> Path:
    """Save a project as JSON under ``src/data/projects/`` (or the given path)."""
    if file_path is not None:
        path = Path(file_path)
    elif project.file_path:
        path = Path(project.file_path)
    else:
        path = project_file_path(project.name)
    path.parent.mkdir(parents=True, exist_ok=True)
    project.last_saved_at = datetime.now()
    project.file_path = str(path)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(project.to_dict(), handle, ensure_ascii=False, indent=2)
    return path


def load_project(path_or_name: Union[str, Path]) -> Project:
    """Load a project from a JSON file path or from a project name."""
    path = Path(path_or_name)
    if not path.exists():
        candidate = project_file_path(str(path_or_name))
        if candidate.exists():
            path = candidate
        else:
            raise FileNotFoundError(f"Project file not found: {path_or_name}")
    with path.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    project = Project.from_dict(data)
    project.file_path = str(path)
    return project


def list_project_files() -> List[Path]:
    """List JSON project files stored under ``src/data/projects/``."""
    if not PROJECTS_DIR.exists():
        return []
    return sorted(PROJECTS_DIR.glob("*.json"))
