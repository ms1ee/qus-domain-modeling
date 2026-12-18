"""CSV bulk import of store projects using src/data/template.csv as the template."""

from __future__ import annotations

import re
from pathlib import Path

import pandas as pd

from .project_models import NUMERIC_RANGES, TEMPLATE_PATH, Project, parse_categories

TEXT_FIELDS = ("name", "city", "area", "business_circle_type")
CATEGORY_PREFIXES = ("category_", "cat_")
PROJECT_COLUMNS = (
    "name",
    "city",
    "area",
    "business_circle_type",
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
)


def _normalise_column(name) -> str:
    """Normalise a CSV header: trimmed, lower case, spaces/hyphens replaced by underscores."""
    return re.sub(r"[\s\-]+", "_", str(name).strip().lower())


def _prepare_value(key: str, text: str) -> str:
    """Convert percent notation (e.g. '32%') to a fraction for ratio-like fields."""
    text = str(text).strip()
    if text.endswith("%") and (key.endswith(("_ratio", "_rate")) or key.startswith("category")):
        try:
            return str(float(text[:-1]) / 100.0)
        except ValueError:
            return text
    return text


def _extract_categories(values: dict, columns: dict) -> dict[str, float]:
    """Read the category mix from a 'categories' column or from 'category_<name>' columns."""
    if "categories" in columns and values[columns["categories"]].strip():
        return parse_categories(values[columns["categories"]])
    categories: dict[str, float] = {}
    for normalised, original in columns.items():
        for prefix in CATEGORY_PREFIXES:
            if normalised.startswith(prefix):
                category_name = normalised[len(prefix):]
                text = _prepare_value("category", values[original])
                if not text.strip():
                    continue
                try:
                    categories[category_name] = float(text)
                except ValueError:
                    raise ValueError(f"category ratio for '{category_name}' must be a number") from None
    if not categories:
        raise ValueError(
            "no category information found (use a 'categories' column or 'category_<name>' columns)"
        )
    return categories


def import_projects_from_csv(path=None) -> tuple[list[Project], list[str]]:
    """Import projects from a CSV file.

    Returns a tuple ``(projects, errors)``: the valid projects and one message per rejected row.
    Columns are matched by name (case-insensitive). Ratio columns accept percent notation.
    """
    csv_path = Path(path) if path is not None else TEMPLATE_PATH
    if not csv_path.exists():
        raise FileNotFoundError(f"CSV file not found: {csv_path}")

    frame = pd.read_csv(csv_path, dtype=str, encoding="utf-8-sig", keep_default_na=False)
    columns = {_normalise_column(column): column for column in frame.columns}

    missing = [column for column in PROJECT_COLUMNS if column not in columns and column != "name"]
    if missing:
        raise ValueError(f"CSV is missing required columns: {', '.join(missing)}")

    projects: list[Project] = []
    errors: list[str] = []
    for index, row in frame.iterrows():
        line_no = int(index) + 2
        values = {column: str(row[column]).strip() for column in frame.columns}
        if not any(values.values()):
            continue
        try:
            data: dict = {}
            for key in PROJECT_COLUMNS:
                if key not in columns:
                    data[key] = f"store_row_{line_no}"
                    continue
                data[key] = _prepare_value(key, values[columns[key]])
            if not data["name"]:
                data["name"] = f"store_row_{line_no}"
            for key in NUMERIC_RANGES:
                if data.get(key, "") == "":
                    raise ValueError(f"field '{key}' is empty")
            data["categories"] = _extract_categories(values, columns)
            project = Project.from_dict(data)
        except ValueError as exc:
            errors.append(f"row {line_no}: {exc}")
            continue
        blocking = [issue for issue in project.validate() if issue.startswith("ERROR")]
        if blocking:
            errors.append(f"row {line_no}: " + "; ".join(blocking))
            continue
        projects.append(project)
    return projects, errors
