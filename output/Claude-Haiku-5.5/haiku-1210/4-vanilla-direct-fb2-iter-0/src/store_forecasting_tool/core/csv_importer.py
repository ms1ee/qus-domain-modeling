"""Bulk import of projects from CSV files (template: src/data/template.csv)."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd

from .project_models import NUMERIC_FIELDS, Project, parse_categories_text

_ALIASES: Dict[str, List[str]] = {
    "name": ["name", "project_name", "store_name", "store"],
    "city": ["city", "city_name"],
    "area": ["area", "region", "district"],
    "business_circle_type": [
        "business_circle_type", "business_district_type", "business_circle", "circle_type",
        "district_type",
    ],
    "longitude": ["longitude", "lon", "lng"],
    "latitude": ["latitude", "lat"],
    "avg_item_price": ["avg_item_price", "average_item_price", "unit_price", "avg_price"],
    "daily_customers": ["daily_customers", "daily_exposure", "exposure", "daily_traffic"],
    "conversion_rate": ["conversion_rate", "order_conversion_rate"],
    "ingredient_cost_ratio": ["ingredient_cost_ratio", "ingredient_ratio"],
    "packaging_cost_ratio": ["packaging_cost_ratio", "packaging_ratio"],
    "monthly_rent": ["monthly_rent", "rent"],
    "monthly_labor_cost": ["monthly_labor_cost", "labor_cost", "monthly_labor"],
    "monthly_marketing_cost": ["monthly_marketing_cost", "marketing_cost", "monthly_marketing"],
    "commission_rate": ["commission_rate", "commission"],
    "platform_fee_rate": ["platform_fee_rate", "platform_fee"],
    "initial_investment": ["initial_investment", "investment"],
    "platform_subsidy_rate": ["platform_subsidy_rate", "subsidy_rate"],
    "price_elasticity": ["price_elasticity", "elasticity"],
    "category_influence_factor": ["category_influence_factor", "category_factor"],
}

_DEFAULTS: Dict[str, float] = {
    "platform_subsidy_rate": 0.05,
    "price_elasticity": 1.5,
    "category_influence_factor": 1.0,
}

_RATIO_LIKE = {
    "conversion_rate", "ingredient_cost_ratio", "packaging_cost_ratio",
    "commission_rate", "platform_fee_rate", "platform_subsidy_rate",
}


def _normalize_header(header: Any) -> str:
    return re.sub(r"[\s\-]+", "_", str(header).strip().lower())


def _clean(value: Any) -> Optional[Any]:
    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    if isinstance(value, str):
        value = value.strip()
        return value if value != "" else None
    return value


def _to_float(value: Any, field_name: str, row_no: int, default: float) -> float:
    value = _clean(value)
    if value is None:
        return default
    text = str(value)
    is_percent = text.endswith("%")
    try:
        number = float(text.rstrip("%").strip())
    except ValueError as exc:
        raise ValueError("Row %d: '%s' is not a number for %s." % (row_no, text, field_name)) from exc
    if is_percent or (field_name in _RATIO_LIKE and 1.0 < number <= 100.0):
        number /= 100.0
    return number


def import_projects_from_csv(path: Optional[Path] = None) -> List[Project]:
    """Read a CSV file and return the projects it describes.

    Column headers are matched case-insensitively with common aliases. Categories are read
    from a 'categories' column (e.g. 'meal:0.5|drink:0.3|snack:0.2') or from columns named
    'category_<name>' / 'cat_<name>' holding ratios. Key metrics are extracted automatically;
    missing optional metrics fall back to defaults.
    """
    from .project_models import TEMPLATE_CSV

    csv_path = Path(path) if path is not None else TEMPLATE_CSV
    frame = pd.read_csv(csv_path, dtype=str, keep_default_na=True)
    headers = {_normalize_header(col): col for col in frame.columns}

    column_map: Dict[str, Optional[str]] = {}
    for field_name, aliases in _ALIASES.items():
        column_map[field_name] = next((headers[a] for a in aliases if a in headers), None)

    category_columns = [
        original for norm, original in headers.items()
        if norm.startswith("category_") or norm.startswith("cat_")
    ]
    categories_column = headers.get("categories")

    projects: List[Project] = []
    for index, row in frame.iterrows():
        row_no = int(index) + 2  # header is line 1
        row_dict = row.to_dict()

        name_col = column_map["name"]
        name = _clean(row_dict.get(name_col)) if name_col else None
        if name is None:
            raise ValueError("Row %d: project name is missing." % row_no)

        values: Dict[str, Any] = {"name": str(name)}
        for text_field in ("city", "area", "business_circle_type"):
            col = column_map[text_field]
            cell = _clean(row_dict.get(col)) if col else None
            values[text_field] = str(cell) if cell is not None else ""

        for num_field in NUMERIC_FIELDS:
            col = column_map.get(num_field)
            default = _DEFAULTS.get(num_field, 0.0)
            cell = row_dict.get(col) if col else None
            values[num_field] = _to_float(cell, num_field, row_no, default)

        categories: Dict[str, float] = {}
        if categories_column is not None:
            cell = _clean(row_dict.get(categories_column))
            if cell is not None:
                categories = parse_categories_text(str(cell))
        else:
            for col in category_columns:
                cell = _clean(row_dict.get(col))
                if cell is None:
                    continue
                cat_name = re.sub(r"^(category_|cat_)", "", _normalize_header(col))
                categories[cat_name] = _to_float(cell, "category_" + cat_name, row_no, 0.0)

        values["categories"] = categories
        projects.append(Project(**values))
    return projects
