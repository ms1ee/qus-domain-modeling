"""Interactive command-line interface for the forecasting system."""
from __future__ import annotations

from dataclasses import fields
from pathlib import Path
from typing import Any, Dict, Optional

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.csv_importer import import_projects_from_csv
from ..core.project_io import (
    TEMPLATE_PATH,
    list_project_files,
    load_project,
    save_project,
)
from ..core.project_models import NUMERIC_FIELDS, Project
from ..core.validation import validate_project
from .report_generator import EVALUATION_DIR, generate_md_report

MENU = """
========== Satellite Store Forecasting ==========
 1. Create new project
 2. Load project (JSON)
 3. Save current project (JSON)
 4. Bulk import projects (CSV)
 5. Edit parameter of current project
 6. Validate current project
 7. Run forecast and cost analysis
 8. Export feasibility report (Markdown)
 0. Exit
=================================================
"""

TEXT_FIELDS = ("name", "city", "area", "business_circle_type")


def _ask(prompt: str, default: Optional[str] = None) -> str:
    suffix = f" [{default}]" if default not in (None, "") else ""
    value = input(f"{prompt}{suffix}: ").strip()
    if not value and default is not None:
        return str(default)
    return value


def _ask_float(prompt: str, default: float, low: Optional[float] = None, high: Optional[float] = None) -> float:
    while True:
        raw = _ask(prompt, str(default))
        try:
            value = float(raw)
        except ValueError:
            print("Please enter a number.")
            continue
        if low is not None and value < low:
            print(f"Value must be >= {low}.")
            continue
        if high is not None and value > high:
            print(f"Value must be <= {high}.")
            continue
        return value


def _ask_categories() -> Dict[str, float]:
    print("Enter menu category composition (empty name to finish). Ratios should sum to 1.")
    categories: Dict[str, float] = {}
    while True:
        name = _ask("Category name")
        if not name:
            break
        categories[name] = _ask_float(f"Share of '{name}'", 0.0, 0.0, 1.0)
    if not categories:
        print("No categories entered; using a single 'general' category.")
        categories = {"general": 1.0}
    return categories


def _print_validation(project: Project) -> bool:
    errors, warnings = validate_project(project)
    for message in errors:
        print(f"[ERROR] {message}")
    for message in warnings:
        print(f"[WARN]  {message}")
    if not errors and not warnings:
        print("Validation passed with no warnings.")
    return not errors


def create_project_interactive() -> Project:
    print("\n--- Create new project ---")
    name = ""
    while not name:
        name = _ask("Project name")
    city = _ask("City", "Shanghai")
    area = _ask("Region (area)", "Downtown")
    circle = _ask("Business district type (commercial/office/residential/campus/tourist/transport/mixed/industrial)", "commercial")
    longitude = _ask_float("Longitude", 121.47, -180, 180)
    latitude = _ask_float("Latitude", 31.23, -90, 90)
    categories = _ask_categories()
    price = _ask_float("Average item price", 35.0, 0.01)
    daily = _ask_float("Daily exposure (passing customers)", 800.0, 0.0)
    conversion = _ask_float("In-store conversion rate (0-1)", 0.35, 0.0, 1.0)
    ingredient = _ask_float("Ingredient cost ratio (0-1)", 0.30, 0.0, 1.0)
    packaging = _ask_float("Packaging cost ratio (0-0.5)", 0.04, 0.0, 0.5)
    rent = _ask_float("Monthly rent", 30000.0, 0.0)
    labor = _ask_float("Monthly labor cost", 60000.0, 0.0)
    marketing = _ask_float("Monthly marketing cost", 5000.0, 0.0)
    commission = _ask_float("Platform commission rate (0-0.5)", 0.15, 0.0, 0.5)
    platform_fee = _ask_float("Platform fee rate (0-0.5)", 0.04, 0.0, 0.5)
    investment = _ask_float("Initial investment", 300000.0, 0.0)

    project = Project(
        name=name,
        city=city,
        area=area,
        business_circle_type=circle,
        longitude=longitude,
        latitude=latitude,
        categories=categories,
        avg_item_price=price,
        daily_customers=daily,
        conversion_rate=conversion,
        ingredient_cost_ratio=ingredient,
        packaging_cost_ratio=packaging,
        monthly_rent=rent,
        monthly_labor_cost=labor,
        monthly_marketing_cost=marketing,
        commission_rate=commission,
        platform_fee_rate=platform_fee,
        initial_investment=investment,
    )
    _print_validation(project)
    return project


def _print_project_summary(project: Project) -> None:
    print(f"\nProject: {project.name} | {project.city} / {project.area} / {project.business_circle_type}")
    print(f"  Location: lon {project.longitude}, lat {project.latitude}")
    print(f"  Avg item price: {project.avg_item_price} | Daily exposure: {project.daily_customers}")
    print(f"  Conversion rate: {project.conversion_rate:.1%} | Investment: {project.initial_investment:,.2f}")


def handle_create(project: Optional[Project]) -> Project:
    return create_project_interactive()


def handle_load() -> Project:
    files = list_project_files()
    if files:
        print("Saved projects:")
        for index, path in enumerate(files, start=1):
            print(f"  {index}. {path.name}")
    raw = _ask("Enter project index, name or JSON path")
    if raw.isdigit() and files and 1 <= int(raw) <= len(files):
        raw = str(files[int(raw) - 1])
    project = load_project(raw)
    print(f"Loaded project '{project.name}'.")
    _print_validation(project)
    return project


def handle_save(project: Optional[Project]) -> None:
    if project is None:
        print("No current project to save.")
        return
    path = save_project(project)
    print(f"Saved to {path}")


def handle_import() -> Optional[Project]:
    csv_path = _ask("CSV path", str(TEMPLATE_PATH))
    projects = import_projects_from_csv(csv_path)
    if not projects:
        print("No project rows found in the CSV.")
        return None
    print(f"Imported {len(projects)} project(s):")
    for index, project in enumerate(projects, start=1):
        print(
            f"  {index}. {project.name} | {project.city}/{project.area} | price {project.avg_item_price} "
            f"| daily exposure {project.daily_customers} | conversion {project.conversion_rate:.1%} "
            f"| investment {project.initial_investment:,.2f}"
        )
    if _ask("Save all imported projects as JSON? (y/n)", "n").lower().startswith("y"):
        for project in projects:
            save_project(project)
        print(f"Saved {len(projects)} project file(s).")
    choice = _ask("Select an index to make current (empty to skip)", "")
    if choice.isdigit() and 1 <= int(choice) <= len(projects):
        selected = projects[int(choice) - 1]
        _print_validation(selected)
        return selected
    return None


def handle_edit(project: Optional[Project]) -> Optional[Project]:
    if project is None:
        print("No current project. Create or load one first.")
        return project
    editable = list(TEXT_FIELDS) + list(NUMERIC_FIELDS) + ["categories"]
    print("Editable parameters:")
    for index, field_name in enumerate(editable, start=1):
        print(f"  {index}. {field_name} = {getattr(project, field_name) if field_name != 'categories' else project.categories}")
    choice = _ask("Select parameter number or name")
    if choice.isdigit() and 1 <= int(choice) <= len(editable):
        field_name = editable[int(choice) - 1]
    elif choice in editable:
        field_name = choice
    else:
        print("Unknown parameter.")
        return project

    previous = getattr(project, field_name)
    if field_name == "categories":
        new_value: Any = _ask_categories()
    elif field_name in TEXT_FIELDS:
        new_value = _ask("New value", str(previous))
    else:
        new_value = _ask_float("New value", float(previous))

    setattr(project, field_name, new_value)
    if field_name in NUMERIC_FIELDS or field_name == "categories":
        project = Project.from_dict(project.to_dict())
    errors, _ = validate_project(project)
    if errors:
        print("Change rejected:")
        for message in errors:
            print(f"[ERROR] {message}")
        setattr(project, field_name, previous)
        return project
    print(f"Updated {field_name}.")
    _print_validation(project)
    return project


def print_kpis(project: Project, prediction: Dict[str, Any], results: Dict[str, Any], sensitivity: Dict[str, Any]) -> None:
    payback = results["payback_period_months"]
    payback_text = f"{payback:.1f} months" if results["payback_achievable"] else "not achieved"
    print("\n----- Key performance indicators -----")
    print(f"Average daily orders      : {results['predicted_daily_orders']:.1f}")
    print(f"Customer unit price       : {results['avg_item_price']:.2f}")
    print(f"Gross profit margin       : {results['gross_profit_margin']:.1%}")
    print(f"Monthly net profit        : {results['net_profit']:,.2f}")
    print(f"Payback period            : {payback_text}")
    print(f"Break-even daily orders   : {results['break_even_daily_orders']:.1f}")
    print("\nWeekly fluctuation (orders/day):")
    for day, value in prediction["weekly_fluctuation_curve"].items():
        print(f"  {day}: {value:.1f}")
    print("\nSensitivity ranking (net profit swing per month, +10% vs -10%):")
    for rank, (factor, swing) in enumerate(sensitivity["sensitivity_analysis"], start=1):
        print(f"  {rank:>2}. {factor:<28} {swing:,.2f}")
    print("\nSuggestions:")
    for suggestion in sensitivity["suggestions"]:
        print(f"  - {suggestion}")


def handle_analyze(project: Optional[Project]) -> Optional[Dict[str, Any]]:
    if project is None:
        print("No current project. Create or load one first.")
        return None
    if not _print_validation(project):
        print("Fix validation errors before running the analysis.")
        return None
    prediction = predict_daily_orders(project)
    results = analyze_costs_and_profits(project, prediction)
    sensitivity = perform_sensitivity_analysis(project, results)
    results.update(sensitivity)
    print_kpis(project, prediction, results, sensitivity)
    return results


def handle_export(project: Optional[Project], results: Optional[Dict[str, Any]]) -> None:
    if project is None:
        print("No current project.")
        return
    if results is None:
        results = handle_analyze(project)
        if results is None:
            return
    md_path = generate_md_report(project, results)
    print(f"Report written to {md_path}")
    print(f"Chart written to {EVALUATION_DIR / (project.name + '_break_even_chart.png')}")


def main(argv: Optional[list] = None) -> int:
    project: Optional[Project] = None
    results: Optional[Dict[str, Any]] = None
    print("Satellite Store Business Planning and Forecasting System")
    while True:
        print(MENU)
        try:
            choice = input("Select an option: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nGoodbye.")
            return 0
        try:
            if choice == "1":
                project = handle_create(project)
                results = None
            elif choice == "2":
                project = handle_load()
                results = None
            elif choice == "3":
                handle_save(project)
            elif choice == "4":
                imported = handle_import()
                if imported is not None:
                    project = imported
                    results = None
            elif choice == "5":
                project = handle_edit(project)
                results = None
            elif choice == "6":
                if project is None:
                    print("No current project.")
                else:
                    _print_validation(project)
            elif choice == "7":
                results = handle_analyze(project)
            elif choice == "8":
                handle_export(project, results)
            elif choice == "0":
                print("Goodbye.")
                return 0
            else:
                print("Unknown option.")
        except (ValueError, OSError, KeyError, TypeError) as exc:
            print(f"Error: {exc}")
