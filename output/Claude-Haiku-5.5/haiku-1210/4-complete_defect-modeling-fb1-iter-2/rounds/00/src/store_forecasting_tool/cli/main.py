"""Interactive command-line interface for the store forecasting tool."""

from __future__ import annotations

from typing import Dict, List, Optional

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import (
    PARAMETER_LIMITS,
    get_prediction_parameters,
    predict_daily_orders,
    reset_prediction_parameters,
    set_prediction_parameter,
)
from ..core.csv_importer import TEMPLATE_PATH, import_projects_from_csv
from ..core.project_models import Project
from ..core.project_storage import PROJECTS_DIR, list_projects, load_project, save_project
from ..core.validation import VALIDATION_RULES, validate_project, validate_value
from .report_generator import generate_md_report

EDITABLE_NUMERIC_FIELDS = (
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
    "longitude",
    "latitude",
)

MENU = """
==== Satellite Store Business Planning and Forecasting ====
 1. Create a new project
 2. Load a project (JSON)
 3. Save the current project (JSON)
 4. Import projects from CSV
 5. Edit a project parameter
 6. Run forecast and cost analysis
 7. Export feasibility report (Markdown)
 8. Adjust forecasting parameters
 9. Show project files and CSV template locations
 0. Exit
"""


def _ask(prompt: str, default: Optional[str] = None) -> str:
    suffix = f" [{default}]" if default is not None else ""
    value = input(f"{prompt}{suffix}: ").strip()
    if value == "" and default is not None:
        return default
    return value


def _ask_float(prompt: str, parameter: Optional[str] = None, default: Optional[float] = None) -> float:
    while True:
        raw = _ask(prompt, None if default is None else str(default))
        try:
            value = float(raw)
        except ValueError:
            print("  Please enter a number.")
            continue
        if parameter is not None:
            message = validate_value(parameter, value)
            if message:
                print(f"  {message}")
                continue
        return value


def _ask_categories() -> Dict[str, float]:
    print("Enter category proportions (blank name to finish; proportions as fractions, e.g. 0.6).")
    categories: Dict[str, float] = {}
    while True:
        name = _ask("  Category name")
        if not name:
            if categories:
                break
            print("  At least one category is required.")
            continue
        ratio = _ask_float(f"  Proportion of '{name}'", default=None)
        categories[name] = ratio
    return categories


def _create_project() -> Project:
    print("Create a new project. Ratios are fractions (0.25 = 25%).")
    name = _ask("Project name")
    city = _ask("City")
    area = _ask("Region / area")
    circle = _ask("Business district type (e.g. commercial district, office district, residential district)")
    longitude = _ask_float("Longitude", "longitude", 0.0)
    latitude = _ask_float("Latitude", "latitude", 0.0)
    categories = _ask_categories()
    values = {
        field: _ask_float(field.replace("_", " ").capitalize(), field)
        for field in (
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
    }
    project = Project(
        name=name,
        city=city,
        area=area,
        business_circle_type=circle,
        longitude=longitude,
        latitude=latitude,
        categories=categories,
        **values,
    )
    _show_validation(project)
    return project


def _show_validation(project: Project) -> None:
    errors, warnings = validate_project(project)
    for message in errors:
        print(f"  [ERROR] {message}")
    for message in warnings:
        print(f"  [WARNING] {message}")
    if not errors and not warnings:
        print("  Validation passed with no warnings.")


def _edit_project(project: Project) -> None:
    print("Editable parameters:")
    for index, field in enumerate(EDITABLE_NUMERIC_FIELDS, start=1):
        print(f"  {index:2d}. {field} = {getattr(project, field)}")
    print("  c. categories")
    choice = _ask("Select parameter number or 'c'")
    if choice.lower() == "c":
        project.categories = _ask_categories()
        return
    try:
        field = EDITABLE_NUMERIC_FIELDS[int(choice) - 1]
    except (ValueError, IndexError):
        print("Invalid selection.")
        return
    new_value = _ask_float(f"New value for {field}", field, float(getattr(project, field)))
    setattr(project, field, new_value)
    _show_validation(project)


def _run_analysis(project: Project) -> dict:
    prediction = predict_daily_orders(project)
    results = analyze_costs_and_profits(project, prediction)
    results.update(perform_sensitivity_analysis(project, results))
    print("\n--- Key performance indicators ---")
    print(f"Average daily orders      : {results['predicted_daily_orders']:.1f}")
    print(f"Average customer unit price: {results['avg_item_price']:.2f}")
    print(f"Gross profit margin       : {results['gross_profit_margin']:.1f}%")
    print(f"Monthly net profit        : {results['net_profit']:,.2f}")
    payback = results["payback_period_months"]
    payback_text = "never (no payback)" if payback >= 999.0 else f"{payback:.1f} months"
    print(f"Payback period            : {payback_text}")
    print(f"Break-even orders/day     : {results['break_even_orders_per_day']:.1f}")
    print("Period volumes (orders/day):", ", ".join(
        f"{k}={v:.1f}" for k, v in prediction["period_volumes"].items()))
    print("Sensitivity ranking (monthly net profit swing):")
    for rank, (factor, impact) in enumerate(results["sensitivity_analysis"], start=1):
        print(f"  {rank:2d}. {factor}: {impact:,.2f}")
    print("Suggestions:")
    for suggestion in results["suggestions"]:
        print(f"  - {suggestion}")
    return results


def _adjust_prediction_parameters() -> None:
    print("Current forecasting parameters:")
    for key, value in get_prediction_parameters().items():
        low, high = PARAMETER_LIMITS[key]
        print(f"  {key} = {value} (allowed {low}..{high})")
    print("Enter a parameter name to change it, 'reset' to restore defaults, blank to return.")
    choice = _ask("Parameter")
    if not choice:
        return
    if choice == "reset":
        reset_prediction_parameters()
        print("Parameters restored to defaults.")
        return
    if choice not in PARAMETER_LIMITS:
        print("Unknown parameter.")
        return
    value = _ask_float(f"New value for {choice}")
    try:
        set_prediction_parameter(choice, value)
        print("Updated.")
    except ValueError as exc:
        print(f"  {exc}")


def _import_csv() -> List[Project]:
    print(f"Template: {TEMPLATE_PATH}")
    path = _ask("CSV file path", str(TEMPLATE_PATH))
    projects, errors = import_projects_from_csv(path)
    print(f"Imported {len(projects)} project(s); {len(errors)} row(s) skipped.")
    for message in errors:
        print(f"  {message}")
    for index, project in enumerate(projects, start=1):
        print(f"  {index}. {project.name} ({project.city})")
    return projects


def main() -> None:
    project: Optional[Project] = None
    results: Optional[dict] = None
    while True:
        print(MENU)
        try:
            choice = input("Select an option: ").strip()
            if choice == "1":
                project = _create_project()
                results = None
            elif choice == "2":
                name = _ask("Project name or JSON file path")
                project = load_project(name)
                results = None
                print(f"Loaded {project.name}.")
                _show_validation(project)
            elif choice == "3":
                if project is None:
                    print("No project loaded.")
                else:
                    path = save_project(project)
                    print(f"Saved to {path}")
            elif choice == "4":
                projects = _import_csv()
                if projects:
                    index = _ask_float("Project number to work on", default=1.0)
                    if 1 <= int(index) <= len(projects):
                        project = projects[int(index) - 1]
                        results = None
                        print(f"Working on {project.name}.")
            elif choice == "5":
                if project is None:
                    print("No project loaded.")
                else:
                    _edit_project(project)
                    results = None
            elif choice == "6":
                if project is None:
                    print("No project loaded.")
                else:
                    results = _run_analysis(project)
            elif choice == "7":
                if project is None:
                    print("No project loaded.")
                else:
                    if results is None:
                        results = analyze_costs_and_profits(project, predict_daily_orders(project))
                    path = generate_md_report(project, results)
                    print(f"Report written to {path}")
            elif choice == "8":
                _adjust_prediction_parameters()
            elif choice == "9":
                print(f"Project files directory: {PROJECTS_DIR}")
                print(f"Saved projects: {', '.join(list_projects()) or 'none'}")
                print(f"CSV template: {TEMPLATE_PATH}")
                print(f"Validation rules: {', '.join(VALIDATION_RULES)}")
            elif choice == "0":
                print("Goodbye.")
                break
            else:
                print("Unknown option.")
        except (ValueError, OSError, KeyError) as exc:
            print(f"Error: {exc}")
        except (EOFError, KeyboardInterrupt):
            print("\nExiting.")
            break
