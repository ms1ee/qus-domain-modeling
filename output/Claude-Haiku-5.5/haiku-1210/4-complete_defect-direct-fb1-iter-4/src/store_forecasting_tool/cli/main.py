"""Interactive command-line interface for the store forecasting tool."""

from __future__ import annotations

import dataclasses
from pathlib import Path
from typing import Any

from ..analysis.cost_analyzer import analyze_costs_and_profits
from ..analysis.prediction_engine import predict_daily_orders
from ..core.csv_importer import extract_key_metrics, import_projects_from_csv
from ..core.project_io import (
    PROJECTS_DIR,
    TEMPLATE_PATH,
    list_project_files,
    load_project,
    save_project,
)
from ..core.project_models import (
    BUSINESS_CIRCLE_FACTORS,
    FIELD_RANGES,
    Project,
    parse_category_text,
    validate_project,
)
from .report_generator import EVALUATION_DIR, generate_md_report

MENU = """
========== Satellite Store Business Planning & Forecasting ==========
 1. Create new project
 2. Load project (JSON)
 3. Save current project (JSON)
 4. Import projects from CSV
 5. Adjust parameters
 6. Run analysis and show KPIs
 7. Export feasibility report (Markdown)
 8. Exit
"""

# (field name, prompt, default, low, high)
NUMERIC_PROMPTS: list[tuple[str, str, float]] = [
    ("longitude", "Longitude", 121.47),
    ("latitude", "Latitude", 31.23),
    ("avg_item_price", "Average item price", 35.0),
    ("daily_customers", "Daily customers (exposure base)", 800.0),
    ("conversion_rate", "In-store conversion rate (0-1)", 0.40),
    ("ingredient_cost_ratio", "Ingredient cost ratio (0-1)", 0.32),
    ("packaging_cost_ratio", "Packaging cost ratio (0-1)", 0.04),
    ("monthly_rent", "Monthly rent", 30000.0),
    ("monthly_labor_cost", "Monthly labor cost", 45000.0),
    ("monthly_marketing_cost", "Monthly marketing cost", 5000.0),
    ("commission_rate", "Delivery commission rate (0-1)", 0.10),
    ("platform_fee_rate", "Platform service fee rate (0-1)", 0.03),
    ("initial_investment", "Initial investment", 800000.0),
    ("platform_subsidy_rate", "Platform subsidy rate (0-0.5)", 0.05),
    ("price_elasticity", "Price elasticity coefficient", 1.5),
    ("category_influence", "Category influence factor (0.5-1.5)", 1.0),
]

ADJUSTABLE_FIELDS = [name for name in FIELD_RANGES]


def _ask(text: str, default: Any = "") -> str:
    suffix = f" [{default}]" if default != "" else ""
    value = input(f"{text}{suffix}: ").strip()
    return value if value else str(default)


def _ask_float(text: str, default: float, low: float, high: float) -> float:
    while True:
        raw = _ask(text, default)
        try:
            value = float(raw)
        except ValueError:
            print("Please enter a number.")
            continue
        if low <= value <= high:
            return value
        print(f"Value must be between {low} and {high}.")


def _show_validation(project: Project) -> bool:
    errors, warnings = validate_project(project)
    for message in errors:
        print(f"  [ERROR] {message}")
    for message in warnings:
        print(f"  [WARNING] {message}")
    if not errors and not warnings:
        print("  Validation passed with no warnings.")
    return not errors


def create_project_interactive() -> Project:
    """Prompt the user for every project input and return the new project."""
    print("\n-- New project --")
    name = _ask("Project name")
    if not name:
        raise ValueError("Project name is required.")
    city = _ask("City", "Shanghai")
    area = _ask("Region (district)", "Pudong")
    print("Business district types: " + ", ".join(BUSINESS_CIRCLE_FACTORS))
    circle = _ask("Business district type", "commercial")
    print("Category ratios, e.g. staple:0.5,snack:0.2,beverage:0.3")
    categories = parse_category_text(_ask("Category composition", "staple:0.5,snack:0.2,beverage:0.3"))

    values: dict[str, float] = {}
    for field_name, prompt, default in NUMERIC_PROMPTS:
        low, high = FIELD_RANGES[field_name]
        values[field_name] = _ask_float(prompt, default, low, high)

    return Project(
        name=name,
        city=city,
        area=area,
        business_circle_type=circle,
        categories=categories,
        **values,
    )


def load_project_interactive() -> Project | None:
    files = list_project_files()
    if not files:
        print(f"No project files found in {PROJECTS_DIR}.")
        return None
    for index, path in enumerate(files, start=1):
        print(f"  {index}. {path.name}")
    choice = _ask("Select project number", "1")
    try:
        path = files[int(choice) - 1]
    except (ValueError, IndexError):
        print("Invalid selection.")
        return None
    project = load_project(path)
    print(f"Loaded project '{project.name}' from {path}.")
    _show_validation(project)
    return project


def import_csv_interactive() -> Project | None:
    path_text = _ask("CSV file path", str(TEMPLATE_PATH))
    projects = import_projects_from_csv(Path(path_text))
    if not projects:
        print("No data rows found in the CSV file.")
        return None
    metrics = extract_key_metrics(projects)
    print("Key metrics extracted from import:")
    for key, value in metrics.items():
        print(f"  {key}: {value:,.2f}")
    for index, project in enumerate(projects, start=1):
        print(f"  {index}. {project.name} ({project.city}, {project.business_circle_type})")
    choice = _ask("Select the project to work on", "1")
    try:
        project = projects[int(choice) - 1]
    except (ValueError, IndexError):
        print("Invalid selection.")
        return None
    _show_validation(project)
    return project


def adjust_parameters(project: Project) -> Project:
    """Interactively adjust one or more parameters of the current project."""
    print("\n-- Adjust parameters (blank to finish) --")
    print("Adjustable fields: " + ", ".join(ADJUSTABLE_FIELDS) + ", categories, business_circle_type")
    while True:
        field_name = _ask("Field to adjust")
        if not field_name:
            break
        if field_name == "categories":
            print(f"Current: {project.categories}")
            project = dataclasses.replace(
                project, categories=parse_category_text(_ask("New category composition"))
            )
        elif field_name == "business_circle_type":
            print("Options: " + ", ".join(BUSINESS_CIRCLE_FACTORS))
            project = dataclasses.replace(project, business_circle_type=_ask("New type", project.business_circle_type))
        elif field_name in FIELD_RANGES:
            low, high = FIELD_RANGES[field_name]
            current = getattr(project, field_name)
            value = _ask_float(f"New value for {field_name}", current, low, high)
            project = dataclasses.replace(project, **{field_name: value})
        else:
            print("Unknown field.")
            continue
        print(f"Updated {field_name}.")
    _show_validation(project)
    return project


def print_kpis(analysis: dict[str, Any]) -> None:
    print("\n-- Key performance indicators --")
    print(f"  Average daily orders : {analysis['predicted_daily_orders']:,.1f}")
    print(f"  Customer unit price  : {analysis['customer_unit_price']:,.2f}")
    print(f"  Gross profit margin  : {analysis['gross_profit_margin']:.1%}")
    print(f"  Monthly net profit   : {analysis['net_profit']:,.2f}")
    if analysis["never_pays_back"]:
        print("  Payback period       : never (under current assumptions)")
    else:
        print(f"  Payback period       : {analysis['payback_period_months']:.1f} months")
    print(f"  Break-even orders/day: {analysis['break_even_daily_orders']:,.1f}")


def run_analysis(project: Project) -> dict[str, Any]:
    prediction = predict_daily_orders(project)
    analysis = analyze_costs_and_profits(project, prediction)
    print_kpis(analysis)
    return analysis


def print_menu(project: Project | None) -> None:
    print(MENU)
    print(f"Current project: {project.name if project else '(none)'}")


def main() -> None:
    project: Project | None = None
    while True:
        print_menu(project)
        choice = _ask("Select an option")
        try:
            if choice == "1":
                project = create_project_interactive()
                _show_validation(project)
            elif choice == "2":
                loaded = load_project_interactive()
                project = loaded or project
            elif choice == "3":
                if project is None:
                    print("No project to save.")
                else:
                    print(f"Saved to {save_project(project)}")
            elif choice == "4":
                imported = import_csv_interactive()
                project = imported or project
            elif choice == "5":
                if project is None:
                    print("No project loaded.")
                else:
                    project = adjust_parameters(project)
            elif choice == "6":
                if project is None:
                    print("No project loaded.")
                else:
                    run_analysis(project)
            elif choice == "7":
                if project is None:
                    print("No project loaded.")
                else:
                    analysis = run_analysis(project)
                    path = generate_md_report(project, analysis)
                    print(f"Feasibility report written to {path}")
                    print(f"Break-even chart written to {EVALUATION_DIR / (project.name + '_break_even_chart.png')}")
            elif choice == "8":
                print("Goodbye.")
                break
            else:
                print("Unknown option, please try again.")
        except (ValueError, OSError, KeyError) as exc:
            print(f"Error: {exc}")


if __name__ == "__main__":
    main()
