"""Interactive command-line interface for the store forecasting tool."""
from __future__ import annotations

import dataclasses
from typing import Any

from ..analysis.cost_analyzer import (
    PAYBACK_CAP_MONTHS,
    analyze_costs_and_profits,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import (
    FORECAST_PARAMETER_RANGES,
    get_forecast_parameters,
    predict_daily_orders,
    reset_forecast_parameters,
    set_forecast_parameter,
)
from ..core.constants import BUSINESS_CIRCLE_TYPES
from ..core.csv_importer import import_projects_from_csv, summarize_projects
from ..core.project_models import (
    TEMPLATE_PATH,
    Project,
    list_projects,
    load_project,
    normalize_categories,
    parse_category_text,
    save_project,
)
from ..core.validators import PARAMETER_RANGES, validate_project
from .report_generator import EVALUATION_DIR, generate_md_report

FIELD_PROMPTS: list[tuple[str, str, Any]] = [
    ("city", "City", ""),
    ("area", "Region (area)", ""),
    ("business_circle_type", f"Business district type ({', '.join(BUSINESS_CIRCLE_TYPES)})", "commercial"),
    ("longitude", "Longitude", 113.0),
    ("latitude", "Latitude", 23.0),
    ("avg_item_price", "Average item price", 30.0),
    ("daily_customers", "Daily customers (exposure)", 300.0),
    ("conversion_rate", "In-store conversion rate (0-1)", 0.3),
    ("ingredient_cost_ratio", "Ingredient cost ratio (0-1)", 0.30),
    ("packaging_cost_ratio", "Packaging cost ratio (0-1)", 0.04),
    ("monthly_rent", "Monthly rent", 30000.0),
    ("monthly_labor_cost", "Monthly labor cost", 45000.0),
    ("monthly_marketing_cost", "Monthly marketing cost", 5000.0),
    ("commission_rate", "Commission rate (0-1)", 0.05),
    ("platform_fee_rate", "Platform fee rate (0-1)", 0.10),
    ("initial_investment", "Initial investment", 400000.0),
]

TEXT_FIELDS = ("city", "area", "business_circle_type")
DEFAULT_CATEGORIES = "meat:0.4,vegetable:0.3,drink:0.3"

MENU = """
==== Satellite Store Business Planning & Forecasting ====
 1. Create new project
 2. Load project
 3. Save current project
 4. Import projects from CSV
 5. Edit project parameters
 6. Adjust forecast parameters
 7. Run forecast & cost analysis (show KPIs)
 8. Export feasibility report (Markdown + chart)
 9. Validate current project
 0. Exit
"""


class Session:
    """Holds the current project and the latest analysis results."""

    def __init__(self) -> None:
        self.project: Project | None = None
        self.prediction: dict | None = None
        self.analysis: dict | None = None
        self.sensitivity: dict | None = None

    def set_project(self, project: Project) -> None:
        self.project = project
        self.invalidate()

    def invalidate(self) -> None:
        self.prediction = None
        self.analysis = None
        self.sensitivity = None


def _ask(label: str, default: Any = None, required: bool = False) -> str:
    suffix = f" [{default}]" if default not in (None, "") else ""
    while True:
        raw = input(f"{label}{suffix}: ").strip()
        if not raw and default not in (None, ""):
            return str(default)
        if not raw and required:
            print("This field is required.")
            continue
        return raw


def _ask_float(label: str, default: float, lo: float | None = None, hi: float | None = None) -> float:
    while True:
        raw = _ask(label, default)
        try:
            value = float(raw)
        except ValueError:
            print("Please enter a number.")
            continue
        if (lo is not None and value < lo) or (hi is not None and value > hi):
            print(f"Value must be between {lo} and {hi}.")
            continue
        return value


def _ask_categories(default: str = DEFAULT_CATEGORIES) -> dict[str, float]:
    while True:
        raw = _ask("Category ratios (name:ratio, comma separated)", default)
        try:
            categories = parse_category_text(raw)
        except ValueError as exc:
            print(exc)
            continue
        if not categories:
            print("At least one category is required.")
            continue
        total = sum(categories.values())
        if abs(total - 1.0) > 1e-6 and total > 0:
            print(f"Ratios sum to {total:.2f}; normalizing to 1.00.")
        return normalize_categories(categories)


def _review_project(project: Project) -> Project | None:
    result = validate_project(project)
    for message in result["errors"]:
        print(f"[ERROR] {message}")
    for message in result["warnings"]:
        print(f"[WARNING] {message}")
    if result["errors"]:
        print("Project rejected; please correct the errors.")
        return None
    return project


def _collect_project() -> Project | None:
    values: dict[str, Any] = {"name": _ask("Project name", required=True)}
    for field, label, default in FIELD_PROMPTS:
        if field in TEXT_FIELDS:
            values[field] = _ask(label, default)
        else:
            lo, hi = PARAMETER_RANGES.get(field, (None, None))
            values[field] = _ask_float(label, float(default), lo, hi)
    values["business_circle_type"] = values["business_circle_type"].lower()
    values["categories"] = _ask_categories()
    return _review_project(Project(**values))


def _create_project(session: Session) -> None:
    project = _collect_project()
    if project is not None:
        session.set_project(project)
        print(f"Project '{project.name}' created.")


def _load_project(session: Session) -> None:
    names = list_projects()
    if names:
        print("Stored projects: " + ", ".join(names))
    else:
        print("No stored projects found.")
    target = _ask("Project name or JSON path", required=True)
    try:
        session.set_project(load_project(target))
        print(f"Project '{session.project.name}' loaded.")
    except (FileNotFoundError, ValueError) as exc:
        print(f"Could not load project: {exc}")


def _save_project(session: Session) -> None:
    if session.project is None:
        print("No project to save.")
        return
    path = save_project(session.project)
    print(f"Project saved to: {path}")


def _import_csv(session: Session) -> None:
    path = _ask("CSV file path", str(TEMPLATE_PATH))
    try:
        projects = import_projects_from_csv(path)
    except (FileNotFoundError, ValueError) as exc:
        print(f"Import failed: {exc}")
        return
    if not projects:
        print("No project rows found in the CSV file.")
        return
    summary = summarize_projects(projects)
    print(f"Imported {int(summary['count'])} project(s).")
    print(f"  Average item price      : {summary['avg_item_price']:.2f}")
    print(f"  Average daily customers : {summary['avg_daily_customers']:.1f}")
    print(f"  Average conversion rate : {summary['avg_conversion_rate']:.2%}")
    print(f"  Average initial invest. : {summary['avg_initial_investment']:,.2f}")
    for index, project in enumerate(projects, start=1):
        print(f"  {index}. {project.name} ({project.business_circle_type})")
    choice = _ask_float("Select project number to work on", 1, 1, len(projects))
    session.set_project(projects[int(choice) - 1])
    print(f"Current project: {session.project.name}")
    if _ask("Save all imported projects to src/data/projects? (y/n)", "n").lower().startswith("y"):
        for project in projects:
            save_project(project)
        print("All imported projects saved.")


EDITABLE_FIELDS: list[tuple[str, str, Any]] = [("name", "Project name", "")] + FIELD_PROMPTS


def _edit_project(session: Session) -> None:
    if session.project is None:
        print("No project loaded.")
        return
    project = session.project
    print("Editable fields:")
    for index, (field, label, _) in enumerate(EDITABLE_FIELDS, start=1):
        print(f"  {index:2d}. {label} ({field}) = {getattr(project, field)}")
    print(f"  {len(EDITABLE_FIELDS) + 1:2d}. Categories = {project.categories}")
    choice = int(_ask_float("Field number", 0, 1, len(EDITABLE_FIELDS) + 1))
    if choice == len(EDITABLE_FIELDS) + 1:
        new_value: Any = _ask_categories(
            ",".join(f"{k}:{v:g}" for k, v in project.categories.items()) or DEFAULT_CATEGORIES
        )
        field = "categories"
    else:
        field, label, _ = EDITABLE_FIELDS[choice - 1]
        if field == "name":
            new_value = _ask("New project name", project.name, required=True)
        elif field in TEXT_FIELDS:
            new_value = _ask(label, getattr(project, field))
            if field == "business_circle_type":
                new_value = new_value.lower()
        else:
            lo, hi = PARAMETER_RANGES.get(field, (None, None))
            new_value = _ask_float(label, float(getattr(project, field)), lo, hi)
    updated = dataclasses.replace(project, **{field: new_value})
    accepted = _review_project(updated)
    if accepted is not None:
        session.set_project(accepted)
        print("Parameter updated; previous analysis results were cleared.")


def _adjust_forecast_parameters() -> None:
    print("Current forecast parameters:")
    current = get_forecast_parameters()
    names = list(FORECAST_PARAMETER_RANGES)
    for index, name in enumerate(names, start=1):
        lo, hi = FORECAST_PARAMETER_RANGES[name]
        print(f"  {index}. {name} = {current[name]} (range {lo}-{hi})")
    print("  r. Reset to defaults")
    choice = _ask("Select parameter number (or r)", "")
    if choice.lower() == "r":
        reset_forecast_parameters()
        print("Forecast parameters reset to defaults.")
        return
    try:
        name = names[int(choice) - 1]
    except (ValueError, IndexError):
        print("Invalid selection.")
        return
    lo, hi = FORECAST_PARAMETER_RANGES[name]
    value = _ask_float(name, current[name], lo, hi)
    try:
        set_forecast_parameter(name, value)
        print(f"{name} set to {value}.")
    except (KeyError, ValueError) as exc:
        print(f"Invalid value: {exc}")


def _run_analysis(session: Session) -> bool:
    if session.project is None:
        print("No project loaded.")
        return False
    session.prediction = predict_daily_orders(session.project)
    session.analysis = analyze_costs_and_profits(session.project, session.prediction)
    session.sensitivity = perform_sensitivity_analysis(session.project, session.analysis)
    return True


def _print_results(session: Session) -> None:
    if not _run_analysis(session):
        return
    a = session.analysis
    p = session.prediction
    payback = float(a["payback_period_months"])
    payback_text = (f"{payback:.1f} months" if payback < PAYBACK_CAP_MONTHS
                    else f"not paid back (cap {PAYBACK_CAP_MONTHS:.0f} months)")
    print("\n--- Key performance indicators ---")
    print(f"Average daily orders : {a['predicted_daily_orders']:.1f}")
    print(f"Customer unit price  : {a['avg_item_price']:.2f}")
    print(f"Gross profit margin  : {a['gross_profit_margin']:.2f}%")
    print(f"Net profit (monthly) : {a['net_profit']:,.2f}")
    print(f"Payback period       : {payback_text}")
    print(f"Break-even orders/day: {a['break_even_daily_orders']:.1f}")

    print("\n--- Order volume fluctuation (STL-based) ---")
    for day, value in p["fluctuation_curves"]["daily_profile"].items():
        print(f"  {day}: {value:.1f}")
    for period, value in p["fluctuation_curves"]["period_orders"].items():
        print(f"  {period}: {value:.1f}")

    print("\n--- Sensitivity ranking (+10% change, % net profit impact) ---")
    for rank, (name, value) in enumerate(session.sensitivity["sensitivity_analysis"], start=1):
        print(f"  {rank:2d}. {name:<24} {value:+.2f}%")

    print("\n--- Suggestions ---")
    for suggestion in session.sensitivity["suggestions"]:
        print(f"  - {suggestion}")


def _export_report(session: Session) -> None:
    if session.project is None:
        print("No project loaded.")
        return
    if session.analysis is None and not _run_analysis(session):
        return
    merged = {**session.analysis, **session.sensitivity}
    report_path = generate_md_report(session.project, merged)
    chart_path = EVALUATION_DIR / f"{session.project.name}_break_even_chart.png"
    print(f"Feasibility report written to: {report_path}")
    print(f"Break-even chart written to : {chart_path}")


def _validate_current(session: Session) -> None:
    if session.project is None:
        print("No project loaded.")
        return
    result = validate_project(session.project)
    if not result["errors"] and not result["warnings"]:
        print("Project is valid with no warnings.")
    for message in result["errors"]:
        print(f"[ERROR] {message}")
    for message in result["warnings"]:
        print(f"[WARNING] {message}")


def main(argv: list[str] | None = None) -> int:
    session = Session()
    print(MENU)
    while True:
        try:
            choice = input("Select an option: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        try:
            if choice == "1":
                _create_project(session)
            elif choice == "2":
                _load_project(session)
            elif choice == "3":
                _save_project(session)
            elif choice == "4":
                _import_csv(session)
            elif choice == "5":
                _edit_project(session)
            elif choice == "6":
                _adjust_forecast_parameters()
            elif choice == "7":
                _print_results(session)
            elif choice == "8":
                _export_report(session)
            elif choice == "9":
                _validate_current(session)
            elif choice == "0":
                print("Goodbye.")
                return 0
            elif choice == "":
                continue
            else:
                print("Unknown option.")
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        except (KeyError, ValueError, FileNotFoundError) as exc:
            print(f"Error: {exc}")


if __name__ == "__main__":
    raise SystemExit(main())
