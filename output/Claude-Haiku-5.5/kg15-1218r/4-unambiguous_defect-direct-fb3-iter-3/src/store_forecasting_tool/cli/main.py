"""Interactive command-line interface for the store forecasting tool."""

from __future__ import annotations

import sys
from dataclasses import replace
from pathlib import Path
from typing import List, Optional, Tuple

from ..analysis.cost_analyzer import (
    BREAK_EVEN_UNREACHABLE,
    MAX_PAYBACK_MONTHS,
    analyze_costs_and_profits,
    perform_sensitivity_analysis,
)
from ..analysis.model_config import ModelSettings
from ..analysis.prediction_engine import predict_daily_orders
from ..core.csv_importer import import_projects_from_csv
from ..core.project_models import (
    PROJECTS_DIR,
    TEMPLATE_CSV_PATH,
    Project,
    list_projects,
    load_project,
    save_project,
)
from ..core.validators import collect_prompts, parse_category_text, validate_project, validate_value
from . import report_generator

FIELD_PROMPTS: List[Tuple[str, str, str]] = [
    ("city", "City", "text"),
    ("area", "Region / area", "text"),
    ("business_circle_type", "Business district type (e.g. commercial_core, residential, university)", "text"),
    ("longitude", "Longitude", "float"),
    ("latitude", "Latitude", "float"),
    ("categories", "Category proportions (e.g. Main:0.5,Drink:0.3,Dessert:0.2)", "categories"),
    ("avg_item_price", "Average list item price", "float"),
    ("daily_customers", "Daily passing customers (exposure base)", "float"),
    ("conversion_rate", "Baseline order conversion rate (0-1)", "float"),
    ("ingredient_cost_ratio", "Ingredient cost ratio of price (0-1)", "float"),
    ("packaging_cost_ratio", "Packaging cost ratio of price (0-1)", "float"),
    ("monthly_rent", "Monthly rent", "float"),
    ("monthly_labor_cost", "Monthly labor cost", "float"),
    ("monthly_marketing_cost", "Monthly marketing cost", "float"),
    ("commission_rate", "Delivery commission rate (0-1)", "float"),
    ("platform_fee_rate", "Platform fee rate (0-1)", "float"),
    ("initial_investment", "Initial investment", "float"),
]
FIELD_LABELS = {attr: label for attr, label, _ in FIELD_PROMPTS}
FIELD_LABELS["name"] = "Project name"


class _Session:
    def __init__(self) -> None:
        self.project: Optional[Project] = None
        self.settings = ModelSettings()
        self.results: Optional[dict] = None


def _read(prompt: str) -> str:
    try:
        return input(prompt)
    except EOFError:
        print()
        raise SystemExit(0)


def _display(value) -> str:
    if isinstance(value, dict):
        return ", ".join(f"{k}:{v}" for k, v in value.items())
    return str(value)


def _ask_value(attribute: str, label: str, kind: str, current=None):
    """Prompt until a valid value is entered. Blank input keeps the current value."""
    while True:
        suffix = f" [{_display(current)}]" if current is not None else ""
        raw = _read(f"{label}{suffix}: ").strip()
        if not raw and current is not None:
            return current
        if not raw:
            print("  Input required.")
            continue
        try:
            if kind == "float":
                value = float(raw)
            elif kind == "categories":
                value = parse_category_text(raw)
            else:
                value = raw
        except ValueError as exc:
            print(f"  Invalid input: {exc}")
            continue
        error = validate_value(attribute, value)
        if error:
            print(f"  {error}")
            continue
        return value


def _ask_number(label: str, current: float, low: float, high: float) -> float:
    while True:
        raw = _read(f"{label} [{current}]: ").strip()
        if not raw:
            return current
        try:
            value = float(raw)
        except ValueError:
            print("  Please enter a number.")
            continue
        if not (low <= value <= high):
            print(f"  Value must be between {low} and {high}.")
            continue
        return value


def _show_prompts(project: Project) -> None:
    for message in collect_prompts(project):
        print(f"  ! {message}")


def create_project_interactively(existing: Optional[Project] = None) -> Project:
    """Prompt for every project field, using existing values as defaults."""
    def current(attr):
        return getattr(existing, attr) if existing else None

    name = _ask_value("name", "Project name", "text", current("name"))
    values = {}
    for attribute, label, kind in FIELD_PROMPTS:
        values[attribute] = _ask_value(attribute, label, kind, current(attribute))
    project = Project(name=name, **values)
    errors = validate_project(project)
    for error in errors:
        print(f"  Error: {error}")
    _show_prompts(project)
    return project


def print_project(project: Project) -> None:
    print(f"\nProject: {project.name}")
    print(f"  City: {project.city} | Region: {project.area} | Type: {project.business_circle_type}")
    print(f"  Coordinates: lon={project.longitude}, lat={project.latitude}")
    print(f"  Categories: {_display(project.categories)}")
    print(f"  Price={project.avg_item_price}, daily customers={project.daily_customers}, "
          f"conversion={project.conversion_rate}")
    print(f"  Ingredient={project.ingredient_cost_ratio}, packaging={project.packaging_cost_ratio}, "
          f"commission={project.commission_rate}, platform fee={project.platform_fee_rate}")
    print(f"  Rent={project.monthly_rent}, labor={project.monthly_labor_cost}, "
          f"marketing={project.monthly_marketing_cost}, investment={project.initial_investment}")


def print_settings(settings: ModelSettings) -> None:
    print("\nForecast settings:")
    print(f"  Platform subsidy rate: {settings.subsidy_rate:.2%}")
    print(f"  Price elasticity coefficient: {settings.price_elasticity}")
    print(f"  Category influence factor: {settings.category_influence}")
    print(f"  Holiday multiplier: {settings.holiday_multiplier}")


def run_analysis(session: _Session) -> Optional[dict]:
    project = session.project
    if project is None:
        print("No project is loaded.")
        return None
    errors = validate_project(project)
    if errors:
        print("Cannot analyse, project has errors:")
        for error in errors:
            print(f"  - {error}")
        return None

    settings = session.settings
    prediction = predict_daily_orders(project, settings)
    costs = analyze_costs_and_profits(project, prediction, settings)
    sensitivity = perform_sensitivity_analysis(project, costs, settings)
    results = {**costs, **sensitivity}
    session.results = results

    payback = results["payback_period_months"]
    payback_text = "not recovered within horizon" if payback >= MAX_PAYBACK_MONTHS else f"{payback:.1f} months"
    break_even = results["break_even_daily_orders"]
    break_even_text = "unreachable" if break_even >= BREAK_EVEN_UNREACHABLE else f"{break_even:.1f} orders/day"

    print("\n=== Key Performance Indicators ===")
    print(f"  Average daily orders:      {results['predicted_daily_orders']:.1f}")
    print(f"    Weekday / weekend / holiday: {prediction['weekday_orders']:.1f} / "
          f"{prediction['weekend_orders']:.1f} / {prediction['holiday_orders']:.1f}")
    print(f"  Customer unit price:       {results['avg_item_price']:.2f} "
          f"(list {results['list_item_price']:.2f}, subsidy {settings.subsidy_rate:.1%})")
    print(f"  Gross profit margin:       {results['gross_profit_margin']:.2%}")
    print(f"  Monthly revenue:           {results['monthly_revenue']:,.2f}")
    print(f"  Monthly net profit:        {results['net_profit']:,.2f}")
    print(f"  Payback period:            {payback_text}")
    print(f"  Break-even:                {break_even_text}")
    print(f"  Safety margin:             {results['safety_margin_ratio']:.2%}")

    print("\n=== Sensitivity ranking (profit elasticity) ===")
    for rank, (name, value) in enumerate(results["sensitivity_analysis"], start=1):
        print(f"  {rank}. {name}: {value:+.4f}")

    print("\n=== Suggestions ===")
    for index, text in enumerate(results["suggestions"], start=1):
        print(f"  {index}. {text}")
    return results


def import_flow(session: _Session) -> None:
    raw = _read(f"CSV path [{TEMPLATE_CSV_PATH}]: ").strip()
    path = Path(raw) if raw else TEMPLATE_CSV_PATH
    try:
        projects, messages = import_projects_from_csv(path)
    except (OSError, ValueError) as exc:
        print(f"Import failed: {exc}")
        return
    for message in messages:
        print(f"  {message}")
    if not projects:
        return

    for project in projects:
        save_project(project)
    print(f"Saved {len(projects)} imported project(s) to {PROJECTS_DIR}")
    for index, project in enumerate(projects, start=1):
        print(f"  {index}. {project.name} ({project.city}, {project.area})")

    choice = _read("Select a project number to activate (blank to skip): ").strip()
    if not choice:
        return
    try:
        index = int(choice) - 1
        if not (0 <= index < len(projects)):
            raise ValueError
    except ValueError:
        print("Invalid selection.")
        return
    session.project = projects[index]
    session.results = None
    print(f"Activated project '{session.project.name}'.")


def load_flow(session: _Session) -> None:
    files = list_projects()
    if files:
        print("Saved projects:")
        for index, path in enumerate(files, start=1):
            print(f"  {index}. {path.stem}")
    raw = _read("Project name or JSON path: ").strip()
    if raw.isdigit() and files and 1 <= int(raw) <= len(files):
        raw = str(files[int(raw) - 1])
    if not raw:
        return
    try:
        session.project = load_project(raw)
        session.results = None
        print(f"Loaded project '{session.project.name}'.")
    except (OSError, ValueError) as exc:
        print(f"Load failed: {exc}")


def save_flow(session: _Session) -> None:
    if session.project is None:
        print("No project to save.")
        return
    errors = validate_project(session.project)
    if errors:
        print("Cannot save, project has errors:")
        for error in errors:
            print(f"  - {error}")
        return
    path = save_project(session.project)
    print(f"Saved to {path}")


def edit_flow(session: _Session) -> None:
    if session.project is None:
        print("No project is loaded.")
        return
    project = session.project
    options = [("name", "Project name", "text")] + list(FIELD_PROMPTS)
    for index, (attribute, label, _) in enumerate(options, start=1):
        print(f"  {index:2d}. {label}")
    raw = _read("Select parameter number to edit: ").strip()
    try:
        attribute, label, kind = options[int(raw) - 1]
    except (ValueError, IndexError):
        print("Invalid selection.")
        return
    value = _ask_value(attribute, label, kind, getattr(project, attribute))
    setattr(project, attribute, value)
    session.results = None
    _show_prompts(project)
    print("Parameter updated.")


def settings_flow(session: _Session) -> None:
    current = session.settings
    subsidy = _ask_number("Platform subsidy rate (0-0.5)", current.subsidy_rate, 0.0, 0.5)
    elasticity = _ask_number("Price elasticity coefficient (0-5)", current.price_elasticity, 0.0, 5.0)
    influence = _ask_number("Category influence factor (0.1-5)", current.category_influence, 0.1, 5.0)
    holiday = _ask_number("Holiday multiplier (1-3)", current.holiday_multiplier, 1.0, 3.0)
    session.settings = replace(
        current,
        subsidy_rate=subsidy,
        price_elasticity=elasticity,
        category_influence=influence,
        holiday_multiplier=holiday,
    )
    session.results = None
    print_settings(session.settings)


def export_flow(session: _Session) -> None:
    if session.project is None:
        print("No project is loaded.")
        return
    results = session.results or run_analysis(session)
    if results is None:
        return
    md_path = report_generator.generate_md_report(session.project, results)
    print(f"Feasibility report written to: {md_path}")
    print(f"Charts written to: {report_generator.EVALUATION_DIR}")


MENU = """
==== Satellite Store Business Planning & Forecasting ====
 1. Create new project
 2. Load project
 3. Save current project
 4. Edit project parameters
 5. Forecast settings (subsidy, elasticity, category influence)
 6. Bulk import from CSV
 7. Run analysis
 8. Export Markdown feasibility report
 9. Show current project
 0. Exit
"""


def main(argv: Optional[List[str]] = None) -> int:
    session = _Session()
    print("Welcome to the store forecasting tool.")
    while True:
        print(MENU)
        choice = _read("Select an option: ").strip()
        try:
            if choice == "1":
                session.project = create_project_interactively()
                session.results = None
                if validate_project(session.project):
                    print("Project has errors and was not saved; fix them with option 4.")
                else:
                    print(f"Project '{session.project.name}' created.")
            elif choice == "2":
                load_flow(session)
            elif choice == "3":
                save_flow(session)
            elif choice == "4":
                edit_flow(session)
            elif choice == "5":
                settings_flow(session)
            elif choice == "6":
                import_flow(session)
            elif choice == "7":
                run_analysis(session)
            elif choice == "8":
                export_flow(session)
            elif choice == "9":
                if session.project is None:
                    print("No project is loaded.")
                else:
                    print_project(session.project)
                print_settings(session.settings)
            elif choice == "0":
                print("Goodbye.")
                return 0
            else:
                print("Unknown option.")
        except SystemExit:
            raise
        except Exception as exc:  # keep the CLI alive on unexpected errors
            print(f"Error: {exc}")


if __name__ == "__main__":
    sys.exit(main())
