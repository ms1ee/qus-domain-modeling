"""Bulk project import from CSV (template: src/data/template.csv)."""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Optional, Tuple, Union

from .project_models import Project, TEMPLATE_CSV_PATH
from .validators import parse_category_text, validate_project

RATIO_COLUMNS = (
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
)
NUMERIC_COLUMNS = (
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
TEXT_COLUMNS = ("name", "city", "area", "business_circle_type")
CATEGORY_PREFIXES = ("category_", "category:")


def _parse_number(text: str) -> float:
    cleaned = str(text).strip().replace(",", "")
    if cleaned.endswith("%"):
        return float(cleaned[:-1]) / 100.0
    return float(cleaned)


def _parse_ratio(text: str) -> float:
    value = _parse_number(text)
    # Values written as percentages (e.g. "32") are converted to fractions.
    if 1.0 < value <= 100.0:
        value = value / 100.0
    return value


def extract_key_metrics(project: Project) -> Dict[str, float]:
    """Key metrics extracted from an imported project for summaries."""
    variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    return {
        "avg_item_price": project.avg_item_price,
        "daily_customers": project.daily_customers,
        "conversion_rate": project.conversion_rate,
        "variable_cost_ratio": variable_ratio,
        "monthly_fixed_cost": project.monthly_rent + project.monthly_labor_cost + project.monthly_marketing_cost,
        "initial_investment": project.initial_investment,
    }


def _extract_categories(row: Dict[str, str], line: int, messages: List[str]) -> Dict[str, float]:
    categories: Dict[str, float] = {}
    for column, value in row.items():
        for prefix in CATEGORY_PREFIXES:
            if column.startswith(prefix) and str(value).strip():
                label = column[len(prefix):].strip().replace("_", " ").title()
                try:
                    categories[label] = _parse_ratio(value)
                except ValueError:
                    messages.append(f"line {line}: invalid ratio '{value}' for category '{label}'")
    if not categories and str(row.get("categories", "")).strip():
        try:
            categories = parse_category_text(row["categories"])
        except ValueError as exc:
            messages.append(f"line {line}: invalid categories column ({exc})")
    return categories


def import_projects_from_csv(csv_path: Optional[Union[str, Path]] = None) -> Tuple[List[Project], List[str]]:
    """Import projects from a CSV file.

    Column names are matched case-insensitively against Project field names.
    Category proportions are read from columns named ``category_<name>``
    (or a ``categories`` column such as ``Main:0.5|Drink:0.3``).
    Returns ``(projects, messages)``; rows failing validation are skipped and
    reported in the messages.
    """
    import pandas as pd

    path = Path(csv_path) if csv_path else TEMPLATE_CSV_PATH
    if not path.exists():
        raise FileNotFoundError(f"CSV file not found: {path}")

    frame = pd.read_csv(path, dtype=str, keep_default_na=False)
    frame.columns = [str(c).strip().lower() for c in frame.columns]

    projects: List[Project] = []
    messages: List[str] = []

    for index, record in enumerate(frame.to_dict("records")):
        line = index + 2  # header is line 1
        row = {str(k): ("" if v is None else str(v)).strip() for k, v in record.items()}
        if not any(row.values()):
            continue

        values: dict = {}
        for column in TEXT_COLUMNS:
            values[column] = row.get(column, "")
        if not values["name"]:
            values["name"] = f"project_line_{line}"
            messages.append(f"line {line}: name missing, using '{values['name']}'")

        for column in NUMERIC_COLUMNS:
            raw = row.get(column, "")
            if raw == "":
                messages.append(f"line {line}: '{column}' missing, default 0 used")
                values[column] = 0.0
                continue
            try:
                if column in RATIO_COLUMNS:
                    values[column] = _parse_ratio(raw)
                else:
                    values[column] = _parse_number(raw)
            except ValueError:
                messages.append(f"line {line}: invalid '{column}' value '{raw}', default 0 used")
                values[column] = 0.0

        values["categories"] = _extract_categories(row, line, messages)
        if not values["categories"]:
            messages.append(f"line {line}: no category proportions found")

        try:
            project = Project(**values)
        except TypeError as exc:
            messages.append(f"line {line}: could not build project ({exc})")
            continue

        errors = validate_project(project)
        if errors:
            messages.append(f"line {line}: skipped '{project.name}' - " + "; ".join(errors))
            continue

        metrics = extract_key_metrics(project)
        messages.append(
            f"line {line}: '{project.name}' key metrics - "
            f"price={metrics['avg_item_price']:.2f}, customers={metrics['daily_customers']:.0f}, "
            f"conversion={metrics['conversion_rate']:.2%}, "
            f"variable cost ratio={metrics['variable_cost_ratio']:.2%}"
        )
        projects.append(project)

    messages.append(f"Imported {len(projects)} project(s) from {path.name}.")
    return projects, messages
