"""JSON project files and CSV bulk import."""
from __future__ import annotations

import csv
import json
from pathlib import Path

from .project_models import Project

_SRC_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = _SRC_ROOT / "data"
PROJECTS_DIR = DATA_DIR / "projects"
TEMPLATE_PATH = DATA_DIR / "template.csv"

_OPTIONAL_DEFAULTS = {"subsidy_rate": 0.05, "price_elasticity": 1.5, "category_influence": 1.0}
_NUMERIC_COLUMNS = (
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


def parse_category_text(text: str) -> dict[str, float]:
    """Parse ``"Rice:0.5,Drinks:0.3"`` style text (or ``;``/``|`` separated) into a dict."""
    result: dict[str, float] = {}
    normalized = text.replace(";", ",").replace("|", ",")
    for part in normalized.split(","):
        part = part.strip()
        if not part:
            continue
        if ":" not in part:
            raise ValueError(f"category entry '{part}' must be written as name:ratio")
        name, ratio = part.rsplit(":", 1)
        try:
            result[name.strip()] = float(ratio)
        except ValueError as exc:
            raise ValueError(f"category ratio '{ratio}' for '{name.strip()}' is not a number") from exc
    return result


def save_project(project: Project, path: str | Path | None = None) -> Path:
    """Save a project as JSON. Defaults to ``src/data/projects/<name>.json``."""
    target = Path(path) if path else PROJECTS_DIR / f"{project.name}.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8") as fh:
        json.dump(project.to_dict(), fh, ensure_ascii=False, indent=2)
    return target


def load_project(source: str | Path) -> Project:
    """Load a project from a JSON file path or from a project name under the projects directory."""
    candidates = [Path(source), PROJECTS_DIR / f"{source}.json", PROJECTS_DIR / str(source)]
    for candidate in candidates:
        if candidate.is_file():
            with candidate.open("r", encoding="utf-8") as fh:
                data = json.load(fh)
            return Project.from_dict(data)
    raise FileNotFoundError(f"project '{source}' not found")


def list_projects() -> list[str]:
    """Return the names of projects saved in the projects directory."""
    if not PROJECTS_DIR.exists():
        return []
    return sorted(p.stem for p in PROJECTS_DIR.glob("*.json"))


def _normalize_header(name: str) -> str:
    return name.strip().lower().replace(" ", "_")


def _cell(row: dict[str, str], key: str) -> str:
    return (row.get(key) or "").strip()


def _number(row: dict[str, str], key: str, row_no: int, default: float | None) -> float:
    raw = _cell(row, key)
    if raw == "":
        if default is None:
            raise ValueError(f"row {row_no}: missing value for '{key}'")
        return float(default)
    try:
        return float(raw)
    except ValueError as exc:
        raise ValueError(f"row {row_no}: '{key}' value '{raw}' is not a number") from exc


def _categories_from_row(row: dict[str, str], row_no: int) -> dict[str, float]:
    combined = _cell(row, "categories")
    if combined:
        if combined.startswith("{"):
            return {str(k): float(v) for k, v in json.loads(combined).items()}
        return parse_category_text(combined)
    categories: dict[str, float] = {}
    for key, value in row.items():
        if not key:
            continue
        for prefix in ("category_", "category:"):
            if key.startswith(prefix) and value and value.strip():
                try:
                    categories[key[len(prefix):]] = float(value)
                except ValueError as exc:
                    raise ValueError(f"row {row_no}: category value '{value}' is not a number") from exc
    return categories


def import_projects_from_csv(csv_path: str | Path) -> list[Project]:
    """Bulk import stores from a CSV file.

    The header uses the Project field names (case-insensitive, spaces replaced by underscores).
    Category composition is given either as a ``categories`` column (``Rice:0.5;Drinks:0.5``)
    or as ``category_<name>`` columns. Optional simulation columns (subsidy_rate,
    price_elasticity, category_influence) fall back to their defaults when absent.
    Use ``src/data/template.csv`` as the reference template.
    """
    path = Path(csv_path)
    if not path.is_file():
        raise FileNotFoundError(f"CSV file '{path}' not found")

    projects: list[Project] = []
    with path.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        if reader.fieldnames is None:
            raise ValueError("CSV file has no header row")
        reader.fieldnames = [_normalize_header(name) for name in reader.fieldnames]

        for row_no, raw_row in enumerate(reader, start=2):
            row = {k: v for k, v in raw_row.items() if k is not None}
            if not any((v or "").strip() for v in row.values()):
                continue
            name = _cell(row, "name") or _cell(row, "store_name") or f"store_{row_no}"
            kwargs: dict[str, object] = {
                "name": name,
                "city": _cell(row, "city"),
                "area": _cell(row, "area") or _cell(row, "region"),
                "business_circle_type": _cell(row, "business_circle_type"),
                "categories": _categories_from_row(row, row_no),
            }
            for column in _NUMERIC_COLUMNS:
                kwargs[column] = _number(row, column, row_no, None)
            for column, default in _OPTIONAL_DEFAULTS.items():
                kwargs[column] = _number(row, column, row_no, default)
            projects.append(Project(**kwargs))  # type: ignore[arg-type]
    return projects
