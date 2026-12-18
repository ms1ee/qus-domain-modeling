"""Bulk import of projects from CSV files (template: src/data/template.csv)."""

from __future__ import annotations

import dataclasses
import re
from pathlib import Path
from typing import Dict, List, Tuple

import pandas as pd

from .project_models import Project, TEXT_FIELDS
from .validation import parse_number

TEMPLATE_PATH = Path(__file__).resolve().parents[2] / "data" / "template.csv"

DEFAULTS: Dict[str, float] = {
    "platform_subsidy_rate": 0.05,
    "price_elasticity": 1.5,
    "category_influence_factor": 1.0,
}

ALIASES: Dict[str, str] = {
    "region": "area",
    "district": "area",
    "businessdistrict": "business_circle_type",
    "businessdistricttype": "business_circle_type",
    "lat": "latitude",
    "lon": "longitude",
    "lng": "longitude",
    "long": "longitude",
    "price": "avg_item_price",
    "averageitemprice": "avg_item_price",
    "averageprice": "avg_item_price",
    "customerunitprice": "avg_item_price",
    "customers": "daily_customers",
    "orderconversion": "conversion_rate",
    "orderconversionrate": "conversion_rate",
    "ingredientcost": "ingredient_cost_ratio",
    "ingredientratio": "ingredient_cost_ratio",
    "packagingcost": "packaging_cost_ratio",
    "packagingratio": "packaging_cost_ratio",
    "rent": "monthly_rent",
    "laborcost": "monthly_labor_cost",
    "labor": "monthly_labor_cost",
    "salary": "monthly_labor_cost",
    "marketingcost": "monthly_marketing_cost",
    "promotioncost": "monthly_marketing_cost",
    "commission": "commission_rate",
    "platformfee": "platform_fee_rate",
    "investment": "initial_investment",
    "subsidyrate": "platform_subsidy_rate",
    "platformsubsidy": "platform_subsidy_rate",
    "elasticity": "price_elasticity",
    "categoryinfluence": "category_influence_factor",
}

FIELD_NAMES: Tuple[str, ...] = tuple(f.name for f in dataclasses.fields(Project))
REQUIRED_NUMERIC = tuple(
    f.name
    for f in dataclasses.fields(Project)
    if f.default is dataclasses.MISSING
    and f.default_factory is dataclasses.MISSING  # type: ignore[misc]
    and f.name not in TEXT_FIELDS
    and f.name != "categories"
)


def _normalize(header: str) -> str:
    return re.sub(r"[^a-z0-9]", "", str(header).strip().lower())


_FIELD_LOOKUP: Dict[str, str] = {_normalize(name): name for name in FIELD_NAMES}
_FIELD_LOOKUP.update({_normalize(k): v for k, v in ALIASES.items()})


def _parse_categories(text: str) -> Dict[str, float]:
    """Parse 'Name:0.6;Other:0.4' style category strings."""
    result: Dict[str, float] = {}
    for part in re.split(r"[;|]", text):
        part = part.strip()
        if not part:
            continue
        pieces = re.split(r"[:=]", part, maxsplit=1)
        if len(pieces) != 2:
            raise ValueError(f"Cannot parse category entry '{part}'")
        result[pieces[0].strip()] = parse_number(pieces[1])
    return result


def import_projects_from_csv(path: Path = TEMPLATE_PATH) -> List[Project]:
    """Import one project per CSV row.

    Column headers are matched to Project fields (case, spaces, underscores ignored)
    and common aliases. Category shares can be given as columns named
    'category_<name>' or as a single 'categories' column ('Name:0.6;Other:0.4').
    Key metrics are later derived by the analysis engine.
    """
    frame = pd.read_csv(Path(path), dtype=str, keep_default_na=False, encoding="utf-8-sig")

    field_columns: Dict[str, str] = {}
    category_columns: Dict[str, str] = {}
    categories_column = None
    for column in frame.columns:
        key = _normalize(column)
        if key in _FIELD_LOOKUP:
            field_columns[column] = _FIELD_LOOKUP[key]
        elif key == "categories":
            categories_column = column
        elif str(column).strip().lower().startswith("category"):
            cname = re.sub(r"^\s*category[\s_\-:]*", "", str(column), flags=re.IGNORECASE).strip()
            if cname:
                category_columns[column] = cname

    projects: List[Project] = []
    for index, row in frame.iterrows():
        line_no = int(index) + 2  # header is line 1
        try:
            kwargs: Dict[str, object] = {}
            for column, field_name in field_columns.items():
                text = str(row[column]).strip()
                if field_name in TEXT_FIELDS:
                    if text:
                        kwargs[field_name] = text
                elif text:
                    kwargs[field_name] = parse_number(text)

            categories: Dict[str, float] = {}
            if categories_column is not None:
                text = str(row[categories_column]).strip()
                if text:
                    categories.update(_parse_categories(text))
            for column, cname in category_columns.items():
                text = str(row[column]).strip()
                if text:
                    categories[cname] = parse_number(text)

            if not any(str(v).strip() for v in row.values):
                continue  # blank line

            if not kwargs.get("name"):
                kwargs["name"] = f"imported_project_{line_no}"
            for text_field in TEXT_FIELDS:
                kwargs.setdefault(text_field, "")
            for name, value in DEFAULTS.items():
                kwargs.setdefault(name, value)
            missing = [name for name in REQUIRED_NUMERIC if name not in kwargs]
            if missing:
                raise ValueError(f"missing value for: {', '.join(missing)}")
            kwargs["categories"] = categories
            projects.append(Project(**kwargs))  # type: ignore[arg-type]
        except ValueError as exc:
            raise ValueError(f"Row {line_no}: {exc}") from exc
    return projects
