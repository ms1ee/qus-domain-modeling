"""CSV bulk import of store records; src/data/template.csv defines the expected columns."""

import logging
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

from .project_models import Project
from .validation import validate_values

TEMPLATE_PATH = Path(__file__).resolve().parents[2] / "data" / "template.csv"

TEXT_FIELDS = ("name", "city", "area", "business_circle_type")
ALL_FIELDS = (
    "name", "city", "area", "business_circle_type", "longitude", "latitude",
    "avg_item_price", "daily_customers", "conversion_rate", "ingredient_cost_ratio",
    "packaging_cost_ratio", "monthly_rent", "monthly_labor_cost", "monthly_marketing_cost",
    "commission_rate", "platform_fee_rate", "initial_investment",
)
RATIO_FIELDS = (
    "conversion_rate", "ingredient_cost_ratio", "packaging_cost_ratio",
    "commission_rate", "platform_fee_rate",
)
FIELD_ALIASES: Dict[str, Tuple[str, ...]] = {
    "name": ("project_name", "store_name", "store"),
    "area": ("region", "district"),
    "business_circle_type": ("business_district_type", "business_district", "circle_type"),
    "avg_item_price": ("average_price", "unit_price", "avg_price"),
    "daily_customers": ("daily_exposure", "daily_passenger_flow", "daily_traffic"),
    "conversion_rate": ("order_conversion_rate", "order_conversion"),
    "ingredient_cost_ratio": ("ingredient_ratio", "food_cost_ratio"),
    "packaging_cost_ratio": ("packaging_ratio",),
    "monthly_rent": ("rent",),
    "monthly_labor_cost": ("labor_cost", "labor"),
    "monthly_marketing_cost": ("marketing_cost", "marketing"),
    "commission_rate": ("commission",),
    "platform_fee_rate": ("platform_fee",),
    "initial_investment": ("investment",),
}
CATEGORY_PREFIXES = ("category_", "cat_")
CATEGORIES_COLUMN = "categories"

logger = logging.getLogger(__name__)


@dataclass
class CSVImportJob:
    template_path: str
    source_file_path: str
    imported_at: datetime
    record_count: int


def normalize_header(header: Any) -> str:
    return re.sub(r"[\s\-]+", "_", str(header).strip().lower())


def _alias_lookup() -> Dict[str, str]:
    lookup = {name: name for name in ALL_FIELDS}
    for field_name, aliases in FIELD_ALIASES.items():
        for alias in aliases:
            lookup[normalize_header(alias)] = field_name
    return lookup


def _parse_number(text: Any, label: str) -> float:
    cleaned = str(text).strip().replace(",", "")
    if not cleaned:
        raise ValueError(f"empty value for '{label}'")
    if cleaned.endswith("%"):
        return float(cleaned[:-1].strip()) / 100.0
    return float(cleaned)


def _to_ratio(text: Any, label: str) -> float:
    value = _parse_number(text, label)
    if 1.0 < value <= 100.0:  # written as a percentage without the % sign
        value /= 100.0
    return value


def _to_metric(field_name: str, text: Any) -> float:
    if field_name in RATIO_FIELDS:
        return _to_ratio(text, field_name)
    return _parse_number(text, field_name)


def parse_category_text(text: Any) -> Dict[str, float]:
    """Parse 'Rice meals:0.5;Snacks:0.2;Drinks:0.3' into a category dict."""
    result: Dict[str, float] = {}
    for item in re.split(r"[;|]", str(text)):
        item = item.strip()
        if not item:
            continue
        parts = re.split(r"[:=]", item, maxsplit=1)
        if len(parts) != 2:
            raise ValueError(f"invalid category entry '{item}', expected name:ratio")
        name = parts[0].strip()
        if not name:
            raise ValueError(f"category name missing in '{item}'")
        result[name] = _to_ratio(parts[1].strip(), name)
    return result


def _map_columns(columns: List[Any]) -> Tuple[Dict[Any, str], Dict[Any, str], Optional[Any]]:
    lookup = _alias_lookup()
    column_map: Dict[Any, str] = {}
    category_columns: Dict[Any, str] = {}
    categories_column = None
    for column in columns:
        norm = normalize_header(column)
        if norm in lookup and lookup[norm] not in column_map.values():
            column_map[column] = lookup[norm]
        elif norm.startswith(CATEGORY_PREFIXES):
            prefix = next(p for p in CATEGORY_PREFIXES if norm.startswith(p))
            category_columns[column] = norm[len(prefix):]
        elif norm == CATEGORIES_COLUMN:
            categories_column = column
    return column_map, category_columns, categories_column


def _check_template(template_path: Path) -> None:
    if not template_path.exists():
        logger.info("Template %s not found; skipping template check.", template_path)
        return
    template = pd.read_csv(template_path, dtype=str, keep_default_na=False,
                           encoding="utf-8-sig", nrows=5)
    lookup = _alias_lookup()
    unused = []
    for column in template.columns:
        norm = normalize_header(column)
        if norm in lookup or norm == CATEGORIES_COLUMN or norm.startswith(CATEGORY_PREFIXES):
            continue
        unused.append(str(column))
    if unused:
        logger.info("Template columns not used by the importer: %s", ", ".join(unused))


def _row_to_project(row: pd.Series, field_to_column: Dict[str, Any],
                    category_columns: Dict[Any, str], categories_column: Optional[Any],
                    row_number: int) -> Project:
    kwargs: Dict[str, Any] = {}
    for field_name in ALL_FIELDS:
        text = str(row[field_to_column[field_name]]).strip()
        if field_name in TEXT_FIELDS:
            kwargs[field_name] = text
        else:
            kwargs[field_name] = _to_metric(field_name, text)
    if not kwargs["name"]:
        kwargs["name"] = f"store_row_{row_number}"

    categories: Dict[str, float] = {}
    for column, category_name in category_columns.items():
        text = str(row[column]).strip()
        if text:
            categories[category_name] = _to_ratio(text, category_name)
    if categories_column is not None:
        text = str(row[categories_column]).strip()
        if text:
            categories.update(parse_category_text(text))
    kwargs["categories"] = categories
    kwargs["file_path"] = ""
    return Project(**kwargs)


def import_projects_from_csv(source_path: Any, template_path: Any = TEMPLATE_PATH
                             ) -> Tuple[List[Project], CSVImportJob]:
    """Import store records from a CSV file.

    Columns are matched to project fields by normalized header name (aliases are
    accepted). Category proportions may be given as category_<name> columns or as
    a single 'categories' column such as 'Rice meals:0.5;Snacks:0.5'.
    Rows that cannot be parsed or that fail range checks are skipped with a warning.
    """
    source = Path(source_path)
    if not source.exists():
        raise FileNotFoundError(f"CSV file not found: {source}")
    frame = pd.read_csv(source, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    column_map, category_columns, categories_column = _map_columns(list(frame.columns))
    field_to_column = {field_name: column for column, field_name in column_map.items()}
    missing = [name for name in ALL_FIELDS if name not in field_to_column]
    if missing:
        raise ValueError("CSV is missing required columns: " + ", ".join(missing))

    _check_template(Path(template_path))

    projects: List[Project] = []
    for position, (_, row) in enumerate(frame.iterrows()):
        row_number = position + 2  # header is line 1
        values = [str(row[column]).strip() for column in frame.columns]
        if not any(values):
            continue
        try:
            project = _row_to_project(row, field_to_column, category_columns,
                                      categories_column, row_number)
        except ValueError as exc:
            logger.warning("Row %d skipped: %s", row_number, exc)
            continue
        report = validate_values(project.metric_values())
        if report["errors"]:
            logger.warning("Row %d skipped: %s", row_number, "; ".join(report["errors"]))
            continue
        for message in report["warnings"]:
            logger.info("Row %d (%s): %s", row_number, project.name, message)
        projects.append(project)

    job = CSVImportJob(
        template_path=str(template_path),
        source_file_path=str(source),
        imported_at=datetime.now(),
        record_count=len(projects),
    )
    return projects, job
