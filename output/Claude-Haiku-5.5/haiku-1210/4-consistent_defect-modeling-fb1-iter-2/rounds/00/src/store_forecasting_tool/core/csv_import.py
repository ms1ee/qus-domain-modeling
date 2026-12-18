"""Bulk import of projects from CSV files using src/data/template.csv as template."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Tuple, Union

import pandas as pd

from ..analysis.cost_analyzer import analyze_costs_and_profits
from ..analysis.prediction_engine import predict_daily_orders
from .project_models import Project

TEMPLATE_PATH = Path(__file__).resolve().parents[2] / "data" / "template.csv"

TEXT_FIELDS = ("name", "city", "area", "business_circle_type")
NUMERIC_REQUIRED = (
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
OPTIONAL_NUMERIC: Dict[str, float] = {
    "platform_subsidy_rate": 0.05,
    "price_elasticity_coefficient": 1.5,
    "category_influence_factor": 1.0,
}
REQUIRED_COLUMNS = TEXT_FIELDS + NUMERIC_REQUIRED
KNOWN_COLUMNS = set(REQUIRED_COLUMNS) | set(OPTIONAL_NUMERIC) | {"categories"}

COLUMN_ALIASES: Dict[str, str] = {
    "store_name": "name",
    "project_name": "name",
    "region": "area",
    "business_district_type": "business_circle_type",
    "business_district": "business_circle_type",
    "average_item_price": "avg_item_price",
    "unit_price": "avg_item_price",
    "daily_customer_count": "daily_customers",
    "customers_per_day": "daily_customers",
    "lon": "longitude",
    "lng": "longitude",
    "lat": "latitude",
    "rent": "monthly_rent",
    "labor_cost": "monthly_labor_cost",
    "marketing_cost": "monthly_marketing_cost",
    "investment": "initial_investment",
    "subsidy_rate": "platform_subsidy_rate",
    "price_elasticity": "price_elasticity_coefficient",
    "elasticity": "price_elasticity_coefficient",
    "category_influence": "category_influence_factor",
}


@dataclass
class CsvImportRecord:
    source_file_path: str
    template_path: str
    imported_at: str
    status: str
    imported_count: int


def _canonical_column(column: object) -> str:
    key = re.sub(r"[\s\-]+", "_", str(column).strip().lower())
    return COLUMN_ALIASES.get(key, key)


def _read_csv(path: Path) -> pd.DataFrame:
    for encoding in ("utf-8-sig", "gbk", "latin-1"):
        try:
            return pd.read_csv(path, dtype=str, encoding=encoding, keep_default_na=False)
        except UnicodeDecodeError:
            continue
    raise ValueError(f"Could not decode CSV file: {path}")


def _to_float(raw: object, label: str, line: int) -> float:
    text = str(raw).strip()
    percent = text.endswith("%")
    if percent:
        text = text[:-1].strip()
    try:
        value = float(text)
    except ValueError:
        raise ValueError(f"Line {line}: '{label}' must be numeric, got {raw!r}") from None
    return value / 100.0 if percent else value


def _parse_category_text(text: str, line: int) -> Dict[str, float]:
    stripped = text.strip()
    if not stripped:
        return {}
    if stripped.startswith("{"):
        try:
            data = json.loads(stripped)
        except json.JSONDecodeError:
            raise ValueError(f"Line {line}: invalid JSON in 'categories'") from None
        return {str(k): float(v) for k, v in data.items()}
    result: Dict[str, float] = {}
    for pair in re.split(r"[;|]", stripped):
        if not pair.strip():
            continue
        parts = re.split(r"[:=]", pair, maxsplit=1)
        if len(parts) != 2:
            raise ValueError(f"Line {line}: category entry must look like 'Name:0.5', got {pair!r}")
        result[parts[0].strip()] = _to_float(parts[1], f"categories ({parts[0].strip()})", line)
    return result


def _load_projects(csv_path: Union[str, Path]) -> List[Project]:
    path = Path(csv_path)
    if not path.exists():
        raise FileNotFoundError(f"CSV file not found: {path}")
    df = _read_csv(path)
    df.columns = [_canonical_column(c) for c in df.columns]
    df = df.loc[:, ~df.columns.duplicated()]

    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"CSV is missing required columns: {', '.join(missing)}")

    category_columns = [
        c for c in df.columns if c.startswith("category_") and c not in KNOWN_COLUMNS
    ]

    projects: List[Project] = []
    for index, row in df.iterrows():
        line = int(index) + 2
        name = str(row["name"]).strip()
        if not name:
            continue
        kwargs: Dict[str, object] = {"name": name}
        for field_name in TEXT_FIELDS[1:]:
            kwargs[field_name] = str(row[field_name]).strip()
        for field_name in NUMERIC_REQUIRED:
            kwargs[field_name] = _to_float(row[field_name], field_name, line)
        for field_name, default in OPTIONAL_NUMERIC.items():
            if field_name in df.columns and str(row[field_name]).strip() != "":
                kwargs[field_name] = _to_float(row[field_name], field_name, line)
            else:
                kwargs[field_name] = default

        categories: Dict[str, float] = {}
        if "categories" in df.columns:
            categories.update(_parse_category_text(str(row["categories"]), line))
        for column in category_columns:
            text = str(row[column]).strip()
            if text:
                value = _to_float(text, column, line)
                if value > 0:
                    categories[column[len("category_"):]] = value
        kwargs["categories"] = categories
        projects.append(Project(**kwargs))
    return projects


def import_projects_from_csv(csv_path: Union[str, Path]) -> List[Project]:
    """Parse a CSV file (template layout) into Project objects."""
    return _load_projects(csv_path)


def import_with_record(csv_path: Union[str, Path]) -> Tuple[List[Project], CsvImportRecord]:
    """Import projects and return them together with an import record."""
    projects = _load_projects(csv_path)
    record = CsvImportRecord(
        source_file_path=str(Path(csv_path)),
        template_path=str(TEMPLATE_PATH),
        imported_at=datetime.now().isoformat(timespec="seconds"),
        status="success",
        imported_count=len(projects),
    )
    return projects, record


def extract_key_metrics(project: Project) -> Dict[str, float]:
    """Compute the key metrics of an imported project."""
    prediction = predict_daily_orders(project)
    analysis = analyze_costs_and_profits(project, prediction)
    return {
        "average_daily_orders": analysis["predicted_daily_orders"],
        "customer_unit_price": analysis["customer_unit_price"],
        "gross_profit_margin": analysis["gross_profit_margin"],
        "net_profit": analysis["net_profit"],
        "payback_period_months": analysis["payback_period_months"],
    }
