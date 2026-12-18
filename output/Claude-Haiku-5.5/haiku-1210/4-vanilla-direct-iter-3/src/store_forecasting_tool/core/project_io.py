"""Project persistence (JSON) and bulk import from CSV."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Dict, List, Optional, Union

import pandas as pd

from .project_models import Project

ROOT_DIR = Path(__file__).resolve().parents[3]
DATA_DIR = ROOT_DIR / "src" / "data"
PROJECTS_DIR = DATA_DIR / "projects"
TEMPLATE_CSV = DATA_DIR / "template.csv"

FLOAT_FIELDS = {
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
}
TEXT_FIELDS = {"name", "city", "area", "business_circle_type"}
PERCENT_FIELDS = {
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
    "platform_subsidy_rate",
}
FIELD_ALIASES: Dict[str, str] = {
    "business_district_type": "business_circle_type",
    "business_circle": "business_circle_type",
    "district_type": "business_circle_type",
    "region": "area",
    "district": "area",
    "lon": "longitude",
    "lng": "longitude",
    "long": "longitude",
    "lat": "latitude",
    "price": "avg_item_price",
    "average_price": "avg_item_price",
    "unit_price": "avg_item_price",
    "customers": "daily_customers",
    "daily_traffic": "daily_customers",
    "order_conversion_rate": "conversion_rate",
    "ingredient_ratio": "ingredient_cost_ratio",
    "packaging_ratio": "packaging_cost_ratio",
    "rent": "monthly_rent",
    "labor_cost": "monthly_labor_cost",
    "marketing_cost": "monthly_marketing_cost",
    "investment": "initial_investment",
}


def _safe_filename(name: str) -> str:
    cleaned = re.sub(r'[\\/:*?"<>|\s]+', "_", str(name).strip())
    return cleaned or "project"


def save_project(project: Project, path: Optional[Union[str, Path]] = None) -> Path:
    """Save a project as JSON. Relative paths are placed under PROJECTS_DIR."""
    PROJECTS_DIR.mkdir(parents=True, exist_ok=True)
    if path is None:
        target = PROJECTS_DIR / f"{_safe_filename(project.name)}.json"
    else:
        target = Path(path)
        if not target.is_absolute():
            target = PROJECTS_DIR / target
        target.parent.mkdir(parents=True, exist_ok=True)
    with open(target, "w", encoding="utf-8") as handle:
        json.dump(project.to_dict(), handle, ensure_ascii=False, indent=2)
    return target


def load_project(name_or_path: Union[str, Path]) -> Project:
    """Load a project from a JSON file path or from a project name under PROJECTS_DIR."""
    candidate = Path(name_or_path)
    if candidate.is_file():
        target = candidate
    else:
        text = str(name_or_path)
        filename = text if text.endswith(".json") else f"{_safe_filename(text)}.json"
        target = PROJECTS_DIR / filename
        if not target.exists():
            raise FileNotFoundError(f"Project file not found: {target}")
    with open(target, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    return Project.from_dict(data)


def list_projects() -> List[str]:
    """Names of projects saved in PROJECTS_DIR."""
    if not PROJECTS_DIR.exists():
        return []
    return sorted(path.stem for path in PROJECTS_DIR.glob("*.json"))


def _normalize_header(header: object) -> str:
    return re.sub(r"[\s\-]+", "_", str(header).strip().lower())


def _parse_number(text: str, percent: bool = False) -> float:
    cleaned = str(text).strip().replace(",", "")
    if cleaned.endswith("%"):
        return float(cleaned[:-1].strip()) / 100.0
    value = float(cleaned)
    if percent and value > 1.0:
        value /= 100.0
    return value


def parse_categories_text(text: str) -> Dict[str, float]:
    """Parse category composition from JSON or 'name:share;name:share' text."""
    stripped = str(text).strip()
    if not stripped:
        return {}
    if stripped.startswith("{"):
        return {str(k): float(v) for k, v in json.loads(stripped).items()}
    result: Dict[str, float] = {}
    for part in re.split(r"[;|]", stripped):
        if ":" not in part:
            continue
        key, value = part.split(":", 1)
        result[key.strip()] = _parse_number(value)
    return result


def import_projects_from_csv(csv_path: Union[str, Path]) -> List[Project]:
    """Import projects from a CSV file (one project per row).

    Column names follow the Project field names (case-insensitive, spaces or
    hyphens become underscores). Common aliases are accepted. Category shares
    may be given as ``category_<name>`` columns or a ``categories`` column.
    Percent-formatted values (e.g. ``32%``) are converted to fractions.
    Missing columns fall back to model defaults.
    """
    df = pd.read_csv(csv_path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    df.columns = [_normalize_header(column) for column in df.columns]
    projects: List[Project] = []
    for index, row in df.iterrows():
        data: dict = {}
        categories: Dict[str, float] = {}
        try:
            for column, cell in row.items():
                text = str(cell).strip()
                if text == "":
                    continue
                if column.startswith("category_"):
                    categories[column[len("category_"):]] = _parse_number(text)
                    continue
                key = FIELD_ALIASES.get(column, column)
                if key == "categories":
                    categories.update(parse_categories_text(text))
                elif key in FLOAT_FIELDS:
                    data[key] = _parse_number(text, percent=key in PERCENT_FIELDS)
                elif key in TEXT_FIELDS:
                    data[key] = text
            if not data and not categories:
                continue
            if categories:
                data["categories"] = categories
            data.setdefault("name", f"project_{index + 1}")
            projects.append(Project.from_dict(data))
        except ValueError as exc:
            raise ValueError(f"CSV row {index + 2}: {exc}") from exc
    return projects
