"""Bulk import of projects from CSV files using src/data/template.csv as the template."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

import pandas as pd

from .project_models import RATIO_FIELDS, TEXT_FIELDS, Project

# src/store_forecasting_tool/core/csv_importer.py -> src/data/template.csv
TEMPLATE_PATH = Path(__file__).resolve().parents[2] / "data" / "template.csv"

# Accepted header aliases (normalised to lower_snake_case) for each project field.
FIELD_ALIASES: Dict[str, tuple] = {
    "name": ("name", "project_name", "store_name", "store"),
    "city": ("city",),
    "area": ("area", "region", "district"),
    "business_circle_type": (
        "business_circle_type",
        "business_district_type",
        "business_circle",
        "district_type",
    ),
    "longitude": ("longitude", "lng", "lon"),
    "latitude": ("latitude", "lat"),
    "avg_item_price": ("avg_item_price", "average_item_price", "avg_price", "unit_price"),
    "daily_customers": ("daily_customers", "daily_traffic", "passing_customers"),
    "conversion_rate": ("conversion_rate", "order_conversion_rate"),
    "ingredient_cost_ratio": ("ingredient_cost_ratio", "ingredient_ratio"),
    "packaging_cost_ratio": ("packaging_cost_ratio", "packaging_ratio"),
    "monthly_rent": ("monthly_rent", "rent"),
    "monthly_labor_cost": ("monthly_labor_cost", "labor_cost", "labor"),
    "monthly_marketing_cost": ("monthly_marketing_cost", "marketing_cost", "marketing"),
    "commission_rate": ("commission_rate", "commission"),
    "platform_fee_rate": ("platform_fee_rate", "platform_fee"),
    "initial_investment": ("initial_investment", "investment"),
}

REQUIRED_FIELDS = (
    "name",
    "city",
    "avg_item_price",
    "daily_customers",
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "monthly_rent",
    "monthly_labor_cost",
)

DEFAULT_VALUES: Dict[str, Any] = {
    "area": "",
    "business_circle_type": "",
    "longitude": 0.0,
    "latitude": 0.0,
    "monthly_marketing_cost": 0.0,
    "commission_rate": 0.0,
    "platform_fee_rate": 0.0,
    "initial_investment": 0.0,
}


def _normalize_header(header: Any) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(header).strip().lower()).strip("_")


def _to_number(text: Any, field: str) -> float:
    s = str(text).strip().replace(",", "")
    if s == "":
        raise ValueError(f"'{field}' is empty")
    is_percent = s.endswith("%")
    if is_percent:
        s = s[:-1]
    try:
        value = float(s)
    except ValueError as exc:
        raise ValueError(f"'{field}' value '{text}' is not a number") from exc
    if is_percent:
        return value / 100.0
    ratio_like = field in RATIO_FIELDS or field.startswith("category")
    if ratio_like and value > 1.0:
        # Values such as 35 for a ratio column are interpreted as percentages.
        return value / 100.0
    return value


def parse_category_text(text: str) -> Dict[str, float]:
    """Parse category composition text.

    Accepts ``"staple:0.5;side:0.3;drink:0.2"`` (separators ``;``, ``,``, ``|``;
    name/value separator ``:`` or ``=``) or a JSON object.
    """
    text = text.strip()
    if not text:
        return {}
    if text.startswith("{"):
        return {str(k): float(v) for k, v in json.loads(text).items()}
    categories: Dict[str, float] = {}
    for part in re.split(r"[;,|]", text):
        part = part.strip()
        if not part:
            continue
        sep = ":" if ":" in part else "="
        if sep not in part:
            raise ValueError(f"category entry '{part}' must look like name:ratio")
        name, value = part.split(sep, 1)
        categories[name.strip()] = _to_number(value, "category")
    return categories


def import_projects_from_csv(csv_path: Union[str, Path] = TEMPLATE_PATH) -> List[Project]:
    """Import projects from a CSV file.

    Columns are matched by normalised header name (see FIELD_ALIASES). Category
    composition may be given either in a ``categories`` column (``name:ratio;...``)
    or in one column per category named ``category_<name>``.
    Key metrics are extracted automatically; percentage strings are converted.

    Raises:
        FileNotFoundError: if the file does not exist.
        ValueError: if required columns are missing or a row is invalid.
    """
    path = Path(csv_path)
    if not path.exists():
        raise FileNotFoundError(f"CSV file not found: {path}")

    df = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    original_columns = list(df.columns)
    df.columns = [_normalize_header(c) for c in original_columns]

    col_map: Dict[str, str] = {}
    for field_name, aliases in FIELD_ALIASES.items():
        for alias in aliases:
            if alias in df.columns:
                col_map[field_name] = alias
                break

    missing = [f for f in REQUIRED_FIELDS if f not in col_map]
    if missing:
        raise ValueError(f"CSV is missing required column(s): {', '.join(missing)}")

    categories_col = "categories" if "categories" in df.columns else None
    category_prefix_cols = [c for c in df.columns if c.startswith("category_")]

    projects: List[Project] = []
    for idx, row in df.iterrows():
        line_no = idx + 2  # header is line 1
        try:
            values: Dict[str, Any] = {}
            for field_name in FIELD_ALIASES:
                col = col_map.get(field_name)
                raw = row[col] if col is not None else None
                if raw is None or str(raw).strip() == "":
                    if field_name in REQUIRED_FIELDS:
                        raise ValueError(f"missing value for '{field_name}'")
                    values[field_name] = DEFAULT_VALUES[field_name]
                elif field_name in TEXT_FIELDS:
                    values[field_name] = str(raw).strip()
                else:
                    values[field_name] = _to_number(raw, field_name)

            categories: Dict[str, float] = {}
            if categories_col is not None:
                categories.update(parse_category_text(str(row[categories_col])))
            for col in category_prefix_cols:
                raw = str(row[col]).strip()
                if raw:
                    categories[col[len("category_"):]] = _to_number(raw, "category")
            values["categories"] = categories

            projects.append(Project(**values))
        except ValueError as exc:
            raise ValueError(f"{path.name}: line {line_no}: {exc}") from exc
    return projects
