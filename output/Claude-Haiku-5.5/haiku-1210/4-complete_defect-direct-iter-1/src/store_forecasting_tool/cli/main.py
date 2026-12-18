"""Interactive command-line interface for the forecasting tool."""
from __future__ import annotations

import sys
from typing import Callable, Dict, Optional, Tuple

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..config import MAX_PAYBACK_MONTHS, TEMPLATE_CSV
from ..core.csv_importer import load_projects_from_csv
from ..core.project_models import Project
from ..core.project_store import list_projects, load_project, save_project
from ..core.validation import validate_project
from .report_generator import generate_md_report

MENU_TEXT = """
==== Satellite Store Business Planning and Forecasting System ====
 1. Create a new project
 2. Load a project (name or JSON path)
 3. Save current project (JSON)
 4. Import projects from CSV
 5. Validate current project
 6. Run forecast and cost analysis
 7. Adjust operational variables
 8. Export feasibility report (Markdown)
 9. List saved projects
 0. Exit
"""


def ask(prompt: str, default: Optional[str] = None) -> str:
    suffix = f" [{default}]" if default is not None else ""
    try:
        raw = input(f"{prompt}{suffix}: ").strip()
    except EOFError:
        print()
        sys.exit(0)
    if raw == "" and default is not None:
        return str(default)
    return raw


def ask_float(prompt: str, default: Optional[float] = None,
              low: Optional[float] = None, high: Optional[float] = None) -> float:
    while True:
        raw = ask(prompt, None if default is None else f"{default:g}")
        try:
            value = float(raw)
        except ValueError:
            print("  Please enter a number.")
            continue
        if low is not None and value < low:
            print(f"  Value must be at least {low:g}.")
            continue
        if high is not None and value > high:
            print(f"  Value must be at most {high:g}.")
            continue
        return value


def ask_yes_no(prompt: str, default: str = "n") -> bool:
    return ask(f"{prompt} (y/n)", default).lower().startswith("y")


def ask_categories() -> Dict[str, float]:
    categories: Dict[str, float] = {}
    print("Enter category names and their proportions (0-1). Leave the name blank to finish.")
    while True:
        name = ask("Category name")
        if not name:
            if categories:
                break
            print("  At least one category is required.")
            continue
        if name in categories:
            print("  That category already exists.")
            continue
        categories[name] = ask_float(f"  Proportion of '{name}'", low=0.0, high=1.0)
        print(f"  Total proportion so far: {sum(categories.values()):.2f}")
    return categories


def create_project_interactive() -> Project:
    print("\n-- Create project --")
    name = ask("Project name")
    city = ask("City")
    area = ask("Region / area")
    business_circle_type = ask("Business district type (e.g. commercial, office, residential, tourist)")
    longitude = ask_float("Longitude", 0.0, -180, 180)
    latitude = ask_float("Latitude", 0.0, -90, 90)
    categories = ask_categories()
    avg_item_price = ask_float("Average item price (RMB)", 35.0, low=0.01)
    daily_customers = ask_float("Daily customer exposure (people/day)", 500.0, low=0)
    conversion_rate = ask_float("In-store conversion rate (0-1)", 0.35, 0, 1)
    ingredient_cost_ratio = ask_float("Ingredient cost ratio (0-1)", 0.33, 0, 1)
    packaging_cost_ratio = ask_float("Packaging cost ratio (0-1)", 0.04, 0, 1)
    monthly_rent = ask_float("Monthly rent (RMB)", 20000.0, low=0)
    monthly_labor_cost = ask_float("Monthly labor cost (RMB)", 40000.0, low=0)
    monthly_marketing_cost = ask_float("Monthly marketing cost (RMB)", 5000.0, low=0)
    commission_rate = ask_float("Commission rate (0-1)", 0.02, 0, 1)
    platform_fee_rate = ask_float("Platform fee rate (0-1)", 0.18, 0, 1)
    initial_investment = ask_float("Initial investment (RMB)", 300000.0, low=0)
    platform_subsidy_rate = ask_float("Platform subsidy rate (0-1)", 0.05, 0, 1)
    price_elasticity = ask_float("Price elasticity coefficient", 1.5, low=0)
    category_influence = ask_float("Category influence factor", 1.0, low=0.01)

    return Project(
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
        platform_subsidy_rate=platform_subsidy_rate,
        price_elasticity=price_elasticity,
        category_influence=category_influence,
    )


def run_analysis(project: Project) -> dict:
    """Run prediction, cost analysis and sensitivity analysis."""
    prediction = predict_daily_orders(project)
    result = analyze_costs_and_profits(project, prediction)
    result.update(perform_sensitivity_analysis(project, result))
    return result


def print_validation(project: Project) -> None:
    errors, warnings = validate_project(project)
    if not errors and not warnings:
        print("Validation passed with no issues.")
    for message in errors:
        print(f"  [ERROR] {message}")
    for message in warnings:
        print(f"  [WARNING] {message}")


def print_kpis(result: dict) -> None:
    payback = float(result["payback_period_months"])
    payback_text = "never (beyond horizon)" if payback >= MAX_PAYBACK_MONTHS else f"{payback:.1f} months"
    print("\n-- Key performance indicators --")
    print(f"  Average daily orders : {result['predicted_daily_orders']:.2f}")
    print(f"  Customer unit price  : RMB {result['avg_item_price']:.2f}")
    print(f"  Gross profit margin  : {result['gross_profit_margin'] * 100:.2f}%")
    print(f"  Net profit (monthly) : RMB {result['net_profit']:,.2f}")
    print(f"  Payback period       : {payback_text}")
    print(f"  Break-even orders    : {result['break_even_daily_orders']:.2f} per day")


def print_sensitivity(result: dict) -> None:
    print("\n-- Net profit sensitivity ranking (+10% change in factor) --")
    for rank, (name, value) in enumerate(result.get("sensitivity_analysis", []), start=1):
        print(f"  {rank}. {name:<24} {value:+.2f}%")
    print("\n-- Recommendations --")
    for suggestion in result.get("suggestions", []):
        print(f"  - {suggestion}")


class Session:
    """Holds the current project and its latest analysis."""

    def __init__(self) -> None:
        self.project: Optional[Project] = None
        self.analysis: Optional[dict] = None

    def set_project(self, project: Project) -> None:
        self.project = project
        self.analysis = None

    def require_project(self) -> Project:
        if self.project is None:
            raise ValueError("No project loaded. Create, load or import a project first.")
        return self.project


def handle_create(session: Session) -> None:
    project = create_project_interactive()
    session.set_project(project)
    print(f"Project '{project.name}' created.")
    print_validation(project)


def handle_load(session: Session) -> None:
    path = ask("Project name or JSON file path")
    project = load_project(path)
    session.set_project(project)
    print(f"Project '{project.name}' loaded.")
    print_validation(project)


def handle_save(session: Session) -> None:
    project = session.require_project()
    path = save_project(project)
    print(f"Project saved to {path}")


def describe_project(project: Project) -> str:
    result = run_analysis(project)
    return (
        f"{project.name}: orders={result['predicted_daily_orders']:.1f}/day, "
        f"unit price=RMB {result['avg_item_price']:.2f}, "
        f"gross margin={result['gross_profit_margin'] * 100:.1f}%, "
        f"net profit=RMB {result['net_profit']:,.0f}/month"
    )


def handle_import(session: Session) -> None:
    path = ask("CSV file path", str(TEMPLATE_CSV))
    projects = load_projects_from_csv(path)
    if not projects:
        print("No projects found in the CSV file.")
        return
    print(f"Imported {len(projects)} project(s):")
    for index, project in enumerate(projects):
        print(f"  [{index}] {describe_project(project)}")

    choice = ask("Enter an index to make that project current (blank to skip)", "")
    if choice:
        try:
            position = int(choice)
            chosen = projects[position]
        except (ValueError, IndexError) as exc:
            raise ValueError("Invalid project index.") from exc
        session.set_project(chosen)
        print(f"Project '{chosen.name}' is now current.")
        print_validation(chosen)

    if ask_yes_no("Save all imported projects to the project store?"):
        for project in projects:
            save_project(project)
        print("Imported projects saved.")


def handle_validate(session: Session) -> None:
    project = session.require_project()
    print_validation(project)


def handle_analysis(session: Session) -> None:
    project = session.require_project()
    result = run_analysis(project)
    session.analysis = result
    print_kpis(result)
    print_sensitivity(result)


def handle_adjust(session: Session) -> None:
    project = session.require_project()
    print("\n-- Adjust operational variables --")
    subsidy = ask_float("Platform subsidy rate (0-1)", project.platform_subsidy_rate, 0.0, 1.0)
    elasticity = ask_float("Price elasticity coefficient", project.price_elasticity, 0.0, 10.0)
    influence = ask_float("Category influence factor", project.category_influence, 0.01, 5.0)
    changes = {
        "platform_subsidy_rate": subsidy,
        "price_elasticity": elasticity,
        "category_influence": influence,
    }
    if ask_yes_no("Edit category proportions as well?"):
        changes["categories"] = ask_categories()
    project = project.copy_with(**changes)
    session.set_project(project)
    print_validation(project)
    result = run_analysis(project)
    session.analysis = result
    print_kpis(result)


def handle_export(session: Session) -> None:
    project = session.require_project()
    result = session.analysis if session.analysis is not None else run_analysis(project)
    path = generate_md_report(project, result)
    print(f"Feasibility report written to {path}")


def handle_list(_: Session) -> None:
    names = list_projects()
    if not names:
        print("No saved projects.")
    for name in names:
        print(f"  - {name}")


HANDLERS: Dict[str, Callable[[Session], None]] = {
    "1": handle_create,
    "2": handle_load,
    "3": handle_save,
    "4": handle_import,
    "5": handle_validate,
    "6": handle_analysis,
    "7": handle_adjust,
    "8": handle_export,
    "9": handle_list,
}


def main(argv: Optional[list] = None) -> int:
    session = Session()
    print("Satellite Store Business Planning and Forecasting System")
    while True:
        print(MENU_TEXT)
        choice = ask("Select an option", "0")
        if choice == "0":
            print("Goodbye.")
            return 0
        handler = HANDLERS.get(choice)
        if handler is None:
            print("Unknown option, please try again.")
            continue
        try:
            handler(session)
        except (ValueError, FileNotFoundError, KeyError, TypeError) as exc:
            print(f"Error: {exc}")


__all__ = ["main", "Session", "run_analysis", "create_project_interactive", "Tuple"]
