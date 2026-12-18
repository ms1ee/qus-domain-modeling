"""Interactive command-line interface for the store planning tool."""

from __future__ import annotations

import sys
from typing import Optional

from ..analysis.cost_analyzer import perform_sensitivity_analysis, analyze_costs_and_profits, break_even_daily_orders
from ..analysis.prediction_engine import predict_daily_orders
from ..core import project_io
from ..core.csv_importer import TEMPLATE_PATH, extract_key_metrics, import_projects_from_csv
from ..core.project_models import Project
from ..core.validation import validate_project
from .report_generator import generate_md_report

MENU = """
========== Store Planning Menu ==========
 1. Create new project
 2. Load project (JSON)
 3. Save current project (JSON)
 4. Import projects from CSV (template)
 5. Adjust operating parameters
 6. Run analysis and show KPIs
 7. Export Markdown feasibility report
 8. List saved projects
 0. Exit
=========================================="""

DEFAULT_CATEGORIES = {"Main meals": 0.6, "Drinks": 0.2, "Snacks": 0.2}


def _ask(label: str, default: Optional[str] = None) -> str:
    suffix = f" [{default}]" if default not in (None, "") else ""
    while True:
        raw = input(f"{label}{suffix}: ").strip()
        if raw:
            return raw
        if default is not None:
            return str(default)
        print("A value is required.")


def _ask_float(label: str, default: Optional[float] = None,
               low: Optional[float] = None, high: Optional[float] = None) -> float:
    default_text = None if default is None else f"{default:g}"
    while True:
        raw = _ask(label, default_text)
        try:
            value = float(raw)
        except ValueError:
            print("Please enter a number.")
            continue
        if low is not None and value < low:
            print(f"Value must be at least {low:g}.")
            continue
        if high is not None and value > high:
            print(f"Value must be at most {high:g}.")
            continue
        return value


def _ask_yes_no(label: str) -> bool:
    return input(f"{label} (y/n): ").strip().lower() in ("y", "yes")


def _ask_categories() -> dict:
    print("Enter category proportions (leave the name blank to finish). Example: Main meals 0.6")
    categories = {}
    while True:
        name = input("Category name (blank to finish): ").strip()
        if not name:
            break
        categories[name] = _ask_float(f"Share of '{name}' (0-1)", None, 0.0, 1.0)
    if not categories:
        print(f"No categories entered; using defaults {DEFAULT_CATEGORIES}.")
        categories = dict(DEFAULT_CATEGORIES)
    return categories


def _print_validation(project: Project) -> None:
    result = validate_project(project)
    for error in result.errors:
        print(f"  [ERROR] {error}")
    for warning in result.warnings:
        print(f"  [WARNING] {warning}")
    if result.is_valid and not result.warnings:
        print("  Validation passed with no issues.")


def create_project_interactive() -> Project:
    print("\n--- New project ---")
    name = _ask("Project name")
    city = _ask("City")
    area = _ask("Region / area")
    business_circle_type = _ask(
        "Business district type (office_district, residential, campus, shopping_mall, "
        "transport_hub, tourist, mixed)", "mixed")
    longitude = _ask_float("Longitude", 116.4, -180, 180)
    latitude = _ask_float("Latitude", 39.9, -90, 90)
    categories = _ask_categories()
    avg_item_price = _ask_float("Average item price (currency)", 30.0, 0.01)
    daily_customers = _ask_float("Daily exposure (passing customers)", 500.0, 0)
    conversion_rate = _ask_float("In-store conversion rate (0-1)", 0.2, 0, 1)
    ingredient_cost_ratio = _ask_float("Ingredient cost ratio (0-1)", 0.32, 0, 1)
    packaging_cost_ratio = _ask_float("Packaging cost ratio (0-1)", 0.04, 0, 1)
    monthly_rent = _ask_float("Monthly rent", 15000.0, 0)
    monthly_labor_cost = _ask_float("Monthly core labor cost", 30000.0, 0)
    monthly_marketing_cost = _ask_float("Monthly marketing cost", 3000.0, 0)
    commission_rate = _ask_float("Commission rate (0-1)", 0.10, 0, 1)
    platform_fee_rate = _ask_float("Platform fee rate (0-1)", 0.05, 0, 1)
    initial_investment = _ask_float("Initial investment", 300000.0, 0)

    project = Project(
        name=name,
        city=city,
        area=area,
        business_circle_type=business_circle_type,
        longitude=longitude,
        latitude=latitude,
        categories=categories,
        avg_item_price=avg_item_price,
        daily_customers=daily_customers,
        conversion_rate=conversion_rate,
        ingredient_cost_ratio=ingredient_cost_ratio,
        packaging_cost_ratio=packaging_cost_ratio,
        monthly_rent=monthly_rent,
        monthly_labor_cost=monthly_labor_cost,
        monthly_marketing_cost=monthly_marketing_cost,
        commission_rate=commission_rate,
        platform_fee_rate=platform_fee_rate,
        initial_investment=initial_investment,
    )
    print("Consistency check:")
    _print_validation(project)
    return project


def load_project_interactive() -> Project:
    files = project_io.list_project_files()
    if files:
        print("Saved projects:")
        for path in files:
            print(f"  - {path.stem}")
    target = _ask("Project name or JSON path")
    project = project_io.load_project(target)
    print(f"Loaded project '{project.name}'.")
    return project


def save_project_interactive(project: Project) -> None:
    path = project_io.save_project(project)
    print(f"Project saved to {path}")


def import_csv_interactive() -> Optional[Project]:
    path = _ask("CSV file path", str(TEMPLATE_PATH))
    projects = import_projects_from_csv(path)
    if not projects:
        print("No projects found in the CSV file.")
        return None
    for index, project in enumerate(projects, start=1):
        metrics = extract_key_metrics(project)
        print(f"\n[{index}] {project.name} ({project.city}, {project.area})")
        print(f"    Avg daily orders : {metrics['predicted_daily_orders']:.1f}")
        print(f"    Unit price       : {metrics['avg_item_price']:.2f}")
        print(f"    Gross margin     : {metrics['gross_profit_margin'] * 100:.1f}%")
        print(f"    Net profit/month : {metrics['net_profit']:.2f}")
        payback = metrics["payback_period_months"]
        print(f"    Payback          : {payback:.1f} months")
    if _ask_yes_no("Save all imported projects as JSON"):
        for project in projects:
            project_io.save_project(project)
        print("Imported projects saved.")
    choice = _ask_float("Select project number to work on", 1, 1, len(projects))
    return projects[int(choice) - 1]


def adjust_parameters(project: Project) -> None:
    project.platform_subsidy_rate = _ask_float(
        "Platform subsidy rate (0-0.5)", project.platform_subsidy_rate, 0.0, 0.5)
    project.price_elasticity = _ask_float(
        "Price elasticity coefficient (0-5)", project.price_elasticity, 0.0, 5.0)
    print("Category influence factors (default 1.0):")
    for name in project.categories:
        current = project.category_influence_factors.get(name, 1.0)
        project.category_influence_factors[name] = _ask_float(
            f"Influence factor for '{name}'", current, 0.0)
    print("Parameters updated.")


def print_analysis(project: Project) -> dict:
    prediction = predict_daily_orders(project)
    results = analyze_costs_and_profits(project, prediction)
    sensitivity = perform_sensitivity_analysis(project, results)
    payback = results["payback_period_months"]
    break_even = break_even_daily_orders(project, results["predicted_daily_orders"])

    print(f"\n----- KPIs for {project.name} -----")
    print(f"Average daily order volume : {results['predicted_daily_orders']:.1f}")
    print(f"Customer unit price        : {results['avg_item_price']:.2f}")
    print(f"Gross profit margin        : {results['gross_profit_margin'] * 100:.1f}%")
    print(f"Monthly net profit         : {results['net_profit']:.2f}")
    print(f"Payback period             : {payback:.1f} months")
    if break_even == float("inf"):
        print("Break-even daily orders    : not reachable")
    else:
        print(f"Break-even daily orders    : {break_even:.1f}")

    print("\nTop sensitivity factors (net profit change per 10% shift):")
    for rank, (name, impact) in enumerate(sensitivity["sensitivity_analysis"][:5], start=1):
        print(f"  {rank}. {name}: {impact:,.2f}")

    print("\nImprovement suggestions:")
    for index, text in enumerate(sensitivity["suggestions"], start=1):
        print(f"  {index}. {text}")

    return {**results, **sensitivity}


def main(argv=None) -> int:
    current: Optional[Project] = None
    print("Satellite Store Business Planning and Forecasting System")

    while True:
        print(MENU)
        try:
            choice = input("Select an option: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return 0

        try:
            if choice == "0":
                return 0
            elif choice == "1":
                current = create_project_interactive()
            elif choice == "2":
                current = load_project_interactive()
            elif choice == "3":
                if current is None:
                    print("No project is loaded.")
                else:
                    save_project_interactive(current)
            elif choice == "4":
                imported = import_csv_interactive()
                if imported is not None:
                    current = imported
            elif choice == "5":
                if current is None:
                    print("No project is loaded.")
                else:
                    adjust_parameters(current)
            elif choice == "6":
                if current is None:
                    print("No project is loaded.")
                else:
                    print_analysis(current)
            elif choice == "7":
                if current is None:
                    print("No project is loaded.")
                else:
                    prediction = predict_daily_orders(current)
                    results = analyze_costs_and_profits(current, prediction)
                    path = generate_md_report(current, results)
                    print(f"Feasibility report written to {path}")
            elif choice == "8":
                files = project_io.list_project_files()
                if not files:
                    print("No saved projects.")
                for path in files:
                    print(f"  - {path.stem}: {path}")
            else:
                print("Unknown option, please try again.")
        except (ValueError, KeyError, FileNotFoundError, OSError) as exc:
            print(f"Error: {exc}")
        except (EOFError, KeyboardInterrupt):
            print()
            return 0


if __name__ == "__main__":
    sys.exit(main())
