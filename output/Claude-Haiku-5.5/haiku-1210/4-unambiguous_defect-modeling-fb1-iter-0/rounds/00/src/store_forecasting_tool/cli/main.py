"""Interactive command-line interface for the store forecasting tool."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import (
    DEFAULT_CATEGORY_INFLUENCE,
    DEFAULT_PRICE_ELASTICITY,
    DEFAULT_SUBSIDY_RATE,
    predict_daily_orders_with,
)
from ..core.csv_importer import import_projects_from_csv, parse_categories
from ..core.project_models import PROJECTS_DIR, TEMPLATE_CSV_PATH, Project, list_saved_projects
from ..core.validation import has_errors, validate_project
from .report_generator import generate_md_report

MENU = """
==== Satellite Store Business Planning and Forecasting ====
 1. Create new project
 2. Load project
 3. Save current project
 4. List saved projects
 5. Import projects from CSV
 6. Show validation and benchmark check
 7. Adjust forecast parameters
 8. Run forecast and feasibility analysis
 9. Export Markdown feasibility report
 0. Exit
"""


@dataclass
class Session:
    current: Optional[Project] = None
    subsidy_rate: float = DEFAULT_SUBSIDY_RATE
    price_elasticity: float = DEFAULT_PRICE_ELASTICITY
    category_influence: float = DEFAULT_CATEGORY_INFLUENCE
    last_analysis: Optional[Dict[str, Any]] = None


def _ask(prompt: str, default: Any = None) -> str:
    suffix = f" [{default}]" if default is not None and default != "" else ""
    value = input(f"{prompt}{suffix}: ").strip()
    if value == "" and default is not None:
        return str(default)
    return value


def _ask_float(prompt: str, default: float, low: Optional[float] = None,
               high: Optional[float] = None) -> float:
    while True:
        raw = _ask(prompt, default)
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


def _ask_yes_no(prompt: str, default: bool = False) -> bool:
    default_text = "y" if default else "n"
    answer = _ask(f"{prompt} (y/n)", default_text).lower()
    return answer in ("y", "yes")


def _require_project(session: Session) -> Optional[Project]:
    if session.current is None:
        print("No project is loaded. Create, load or import a project first.")
        return None
    return session.current


def _print_messages(messages: List[str]) -> None:
    if not messages:
        print("No validation findings.")
        return
    for msg in messages:
        print(f"  - {msg}")


def create_project(session: Session) -> None:
    print("\n-- Create new project --")
    name = _ask("Store name")
    if not name:
        print("Store name is required.")
        return
    city = _ask("City", "")
    area = _ask("Region", "")
    circle = _ask("Business district type (e.g. commercial, office, residential, university)", "commercial")
    longitude = _ask_float("Longitude", 0.0, -180, 180)
    latitude = _ask_float("Latitude", 0.0, -90, 90)
    print("Category composition, e.g. Main:0.5,Drink:0.3,Dessert:0.2")
    categories = parse_categories(_ask("Categories", "Main:0.6,Drink:0.25,Dessert:0.15").replace(",", ";"))
    price = _ask_float("Average item price", 45.0, 0)
    customers = _ask_float("Daily passing customer flow", 1500.0, 0)
    conversion = _ask_float("Order conversion rate (0-1)", 0.6, 0, 1)
    ingredient = _ask_float("Ingredient cost ratio (0-1)", 0.35, 0, 1)
    packaging = _ask_float("Packaging cost ratio (0-1)", 0.03, 0, 1)
    rent = _ask_float("Monthly rent", 30000.0, 0)
    labor = _ask_float("Monthly labor cost", 60000.0, 0)
    marketing = _ask_float("Monthly marketing cost", 8000.0, 0)
    commission = _ask_float("Delivery commission rate (0-1)", 0.05, 0, 1)
    platform_fee = _ask_float("Platform fee rate (0-1)", 0.006, 0, 1)
    investment = _ask_float("Initial investment", 500000.0, 0)

    project = Project(
        name=name,
        city=city,
        area=area,
        business_circle_type=circle,
        longitude=longitude,
        latitude=latitude,
        categories=categories,
        avg_item_price=price,
        daily_customers=customers,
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
    messages = validate_project(project)
    _print_messages(messages)
    if has_errors(messages):
        print("The project contains errors. Please re-create it with corrected values.")
        return
    session.current = project
    session.last_analysis = None
    print(f"Project '{name}' created.")
    if _ask_yes_no("Save the project now?", True):
        path = project.save()
        print(f"Saved to {path}")


def load_project(session: Session) -> None:
    print("\n-- Load project --")
    files = list_saved_projects()
    if not files:
        print(f"No saved projects found in {PROJECTS_DIR}")
        return
    for idx, path in enumerate(files, start=1):
        print(f"  {idx}. {path.stem}")
    choice = _ask("Enter project number or file name")
    if choice.isdigit() and 1 <= int(choice) <= len(files):
        path = files[int(choice) - 1]
    else:
        path = PROJECTS_DIR / (choice if choice.endswith(".json") else f"{choice}.json")
    session.current = Project.load(path)
    session.last_analysis = None
    print(f"Loaded project '{session.current.name}' from {path}")


def save_project(session: Session) -> None:
    project = _require_project(session)
    if project is None:
        return
    path = project.save()
    print(f"Project saved to {path}")


def list_projects(session: Session) -> None:
    files = list_saved_projects()
    if not files:
        print(f"No saved projects in {PROJECTS_DIR}")
        return
    print("Saved projects:")
    for path in files:
        print(f"  - {path.stem}")


def import_csv(session: Session) -> None:
    print("\n-- Import projects from CSV --")
    path = _ask("CSV file path", str(TEMPLATE_CSV_PATH))
    projects, messages = import_projects_from_csv(path)
    _print_messages(messages)
    if not projects:
        print("No projects were imported.")
        return
    for idx, project in enumerate(projects, start=1):
        print(f"  {idx}. {project.name} ({project.city}, {project.business_circle_type})")
    if _ask_yes_no("Save all imported projects to the projects folder?", True):
        for project in projects:
            saved = project.save()
            print(f"  saved {saved.name}")
    choice = _ask("Enter number to set as current project (blank to skip)", "")
    if choice.isdigit() and 1 <= int(choice) <= len(projects):
        session.current = projects[int(choice) - 1]
        session.last_analysis = None
        print(f"Current project: {session.current.name}")


def show_validation(session: Session) -> None:
    project = _require_project(session)
    if project is None:
        return
    _print_messages(validate_project(project))


def adjust_parameters(session: Session) -> None:
    print("\n-- Forecast parameters --")
    session.subsidy_rate = _ask_float("Platform subsidy rate (0-0.5)", session.subsidy_rate, 0.0, 0.5)
    session.price_elasticity = _ask_float("Price elasticity coefficient", session.price_elasticity, 0.0, 10.0)
    session.category_influence = _ask_float("Category influence factor", session.category_influence, 0.0, 5.0)
    session.last_analysis = None
    print("Parameters updated.")


def _run_analysis(session: Session) -> Optional[Dict[str, Any]]:
    project = _require_project(session)
    if project is None:
        return None
    prediction = predict_daily_orders_with(
        project,
        subsidy_rate=session.subsidy_rate,
        price_elasticity=session.price_elasticity,
        category_influence=session.category_influence,
    )
    analysis = analyze_costs_and_profits(project, prediction)
    analysis.update(perform_sensitivity_analysis(project, analysis))
    session.last_analysis = analysis
    return analysis


def run_analysis(session: Session) -> None:
    project = _require_project(session)
    if project is None:
        return
    analysis = _run_analysis(session)
    if analysis is None:
        return
    print(f"\n==== Results for {project.name} ====")
    print(f"Average daily order volume : {analysis['predicted_daily_orders']:.1f}")
    print(f"Customer unit price        : {analysis['avg_item_price']:.2f}")
    print(f"Gross profit margin        : {analysis['gross_profit_margin']:.1%}")
    print(f"Monthly net profit         : {analysis['net_profit']:.2f}")
    payback = analysis["payback_period_months"]
    payback_text = "Never" if payback == float("inf") else f"{payback:.1f} months"
    print(f"Payback period             : {payback_text}")
    print(f"Break-even daily orders    : "
          f"{'Not reached' if analysis['break_even_daily_orders'] == float('inf') else f'{analysis['break_even_daily_orders']:.1f}'}")

    print("\nDaily fluctuation (STL-style decomposition):")
    for item in analysis.get("fluctuation_data", []):
        print(f"  {item['day']}: {item['average_orders']:.1f} orders (index {item['index']:.2f})")
    curves = analysis.get("volume_curves", {})
    print(f"  Weekday avg: {curves.get('weekday', 0.0):.1f} | Weekend avg: "
          f"{curves.get('weekend', 0.0):.1f} | Holiday avg: {curves.get('holiday', 0.0):.1f}")

    print("\nSensitivity ranking:")
    for rank, (factor, score) in enumerate(analysis["sensitivity_analysis"], start=1):
        print(f"  {rank}. {factor}: {score:.4f}")

    print("\nImprovement suggestions:")
    for idx, text in enumerate(analysis["suggestions"], start=1):
        print(f"  {idx}. {text}")


def export_report(session: Session) -> None:
    project = _require_project(session)
    if project is None:
        return
    analysis = session.last_analysis or _run_analysis(session)
    if analysis is None:
        return
    path = generate_md_report(project, analysis)
    print(f"Feasibility report written to {path}")


def _handlers() -> Dict[str, Callable[[Session], None]]:
    return {
        "1": create_project,
        "2": load_project,
        "3": save_project,
        "4": list_projects,
        "5": import_csv,
        "6": show_validation,
        "7": adjust_parameters,
        "8": run_analysis,
        "9": export_report,
    }


def main(argv: Optional[List[str]] = None) -> int:
    """Run the interactive command-line loop. Returns the process exit code."""
    session = Session()
    handlers = _handlers()
    while True:
        print(MENU)
        try:
            choice = input("Select an option: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        if choice == "0":
            print("Goodbye.")
            return 0
        handler = handlers.get(choice)
        if handler is None:
            print("Invalid option, please try again.")
            continue
        try:
            handler(session)
        except (ValueError, OSError, KeyError) as exc:
            print(f"Error: {exc}")
        except (EOFError, KeyboardInterrupt):
            print()
            return 0


if __name__ == "__main__":
    raise SystemExit(main())
