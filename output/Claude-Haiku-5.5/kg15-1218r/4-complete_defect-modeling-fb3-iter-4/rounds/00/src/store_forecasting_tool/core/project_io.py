"""Project JSON persistence and CSV bulk import."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pandas as pd

from .project_models import Project

_DATA_DIR = Path(__file__).resolve().parents[2] / "data"
PROJECTS_DIR = _DATA_DIR / "projects"
TEMPLATE_PATH = _DATA_DIR / "template.csv"

TEXT_FIELDS = ("name", "city", "area", "business_circle_type")
RATIO_FIELDS = (
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
    "platform_subsidy_rate",
)
REQUIRED_COLUMNS = tuple(f for f in Project.INIT_FIELDS if f != "categories")
OPTIONAL_COLUMNS = Project.OPTIONAL_FIELDS

# Alternative column names accepted in CSV headers (normalized form -> canonical field).
FIELD_ALIASES = {
    "store_name": "name",
    "store": "name",
    "project_name": "name",
    "region": "area",
    "district": "area",
    "business_district_type": "business_circle_type",
    "business_district": "business_circle_type",
    "circle_type": "business_circle_type",
    "lat": "latitude",
    "lon": "longitude",
    "lng": "longitude",
    "long": "longitude",
    "avg_price": "avg_item_price",
    "average_item_price": "avg_item_price",
    "unit_price": "avg_item_price",
    "daily_customer_flow": "daily_customers",
    "customer_flow": "daily_customers",
    "order_conversion_rate": "conversion_rate",
    "ingredient_ratio": "ingredient_cost_ratio",
    "packaging_ratio": "packaging_cost_ratio",
    "rent": "monthly_rent",
    "labor_cost": "monthly_labor_cost",
    "labor": "monthly_labor_cost",
    "marketing_cost": "monthly_marketing_cost",
    "platform_fee": "platform_fee_rate",
    "investment": "initial_investment",
    "subsidy_rate": "platform_subsidy_rate",
    "elasticity": "price_elasticity_coefficient",
    "category_influence": "category_influence_factor",
}


def _safe_filename(name: str) -> str:
    cleaned = re.sub(r'[\\/:*?"<>|\s]+', "_", name.strip())
    return cleaned or "project"


def save_project(project: Project, directory: str | Path | None = None) -> Path:
    """Save a project as JSON and return the written file path."""
    target_dir = Path(directory) if directory else PROJECTS_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    path = target_dir / f"{_safe_filename(project.name)}.json"
    project.touch()
    project.file_path = str(path)
    path.write_text(
        json.dumps(project.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return path


def load_project(path: str | Path) -> Project:
    """Load a project from a JSON file."""
    file_path = Path(path)
    if not file_path.exists():
        raise FileNotFoundError(f"Project file not found: {file_path}")
    data: dict[str, Any] = json.loads(file_path.read_text(encoding="utf-8"))
    project = Project.from_dict(data)
    project.file_path = str(file_path)
    return project


def list_project_files(directory: str | Path | None = None) -> list[Path]:
    """List JSON project files in the projects directory."""
    target_dir = Path(directory) if directory else PROJECTS_DIR
    if not target_dir.exists():
        return []
    return sorted(target_dir.glob("*.json"))


def _normalize_header(header: str) -> str:
    return re.sub(r"[\s\-:]+", "_", header.strip().lower())


def _parse_number(text: str, field: str, ratio: bool = False) -> float:
    """Parse a numeric cell. Supports thousands separators and percentage suffixes."""
    cleaned = str(text).strip().replace(",", "")
    is_percent = cleaned.endswith("%")
    if is_percent:
        cleaned = cleaned[:-1].strip()
    try:
        value = float(cleaned)
    except ValueError as exc:
        raise ValueError(f"'{text}' is not a valid number for '{field}'") from exc
    if is_percent:
        return value / 100.0
    if ratio and value > 1.0:
        return value / 100.0
    return value


def _parse_category_map(text: str) -> dict[str, float]:
    """Parse a composite categories cell (JSON object or 'name:ratio;name:ratio')."""
    text = text.strip()
    if not text:
        return {}
    if text.startswith("{"):
        raw = json.loads(text)
        return {str(k): _parse_number(str(v), f"category '{k}'", ratio=True) for k, v in raw.items()}
    result: dict[str, float] = {}
    for chunk in re.split(r"[;|]", text):
        if not chunk.strip():
            continue
        parts = re.split(r"[:=]", chunk, maxsplit=1)
        if len(parts) != 2:
            raise ValueError(f"Cannot parse category entry '{chunk}'")
        result[parts[0].strip()] = _parse_number(parts[1], f"category '{parts[0].strip()}'", ratio=True)
    return result


def _build_project(values: dict[str, str], categories: dict[str, float]) -> Project:
    kwargs: dict[str, Any] = {}
    for field in REQUIRED_COLUMNS:
        raw = values.get(field, "")
        if not raw:
            raise ValueError(f"missing value for '{field}'")
        if field in TEXT_FIELDS:
            kwargs[field] = raw
        else:
            kwargs[field] = _parse_number(raw, field, ratio=field in RATIO_FIELDS)
    if not categories:
        raise ValueError("no category composition provided")
    project = Project(categories=categories, **kwargs)
    for field in OPTIONAL_COLUMNS:
        raw = values.get(field, "")
        if raw:
            setattr(project, field, _parse_number(raw, field, ratio=field in RATIO_FIELDS))
    return project


def import_projects_from_csv(csv_path: str | Path | None = None) -> list[Project]:
    """Bulk-import projects from a CSV file.

    Column names are matched against project field names (and common aliases).
    Category composition is read from a 'categories' column (JSON or
    'name:ratio;name:ratio'), or from columns named 'category_<name>'.
    Each data row produces one Project. Raises ValueError with row numbers on
    malformed input.
    """
    path = Path(csv_path) if csv_path else TEMPLATE_PATH
    if not path.exists():
        raise FileNotFoundError(f"CSV file not found: {path}")

    df = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")

    mapping: dict[str, tuple[str, str | None]] = {}
    for column in df.columns:
        raw = str(column).strip()
        norm = _normalize_header(raw)
        canonical = FIELD_ALIASES.get(norm, norm)
        if canonical == "categories":
            mapping[raw] = ("categories", None)
        elif canonical in REQUIRED_COLUMNS or canonical in OPTIONAL_COLUMNS:
            mapping[raw] = ("field", canonical)
        elif re.match(r"^category[\s_:\-]", raw.lower()):
            name = re.split(r"[:_\-\s]", raw, maxsplit=1)[1].strip()
            mapping[raw] = ("category", name)

    present_fields = {key for kind, key in mapping.values() if kind == "field"}
    missing = [f for f in REQUIRED_COLUMNS if f not in present_fields]
    has_categories = any(kind in ("categories", "category") for kind, _ in mapping.values())
    if missing:
        raise ValueError(f"CSV is missing required columns: {', '.join(missing)}")
    if not has_categories:
        raise ValueError("CSV has no category composition column ('categories' or 'category_<name>')")

    projects: list[Project] = []
    for position, (_, row) in enumerate(df.iterrows()):
        row_no = position + 2  # header is line 1
        values: dict[str, str] = {}
        categories: dict[str, float] = {}
        for column, (kind, key) in mapping.items():
            raw = str(row[column]).strip()
            if not raw:
                continue
            try:
                if kind == "field":
                    values[key] = raw
                elif kind == "categories":
                    categories.update(_parse_category_map(raw))
                else:
                    categories[key] = _parse_number(raw, f"category '{key}'", ratio=True)
            except ValueError as exc:
                raise ValueError(f"Row {row_no}: {exc}") from exc
        if not values and not categories:
            continue
        try:
            projects.append(_build_project(values, categories))
        except ValueError as exc:
            raise ValueError(f"Row {row_no}: {exc}") from exc
    return projects
