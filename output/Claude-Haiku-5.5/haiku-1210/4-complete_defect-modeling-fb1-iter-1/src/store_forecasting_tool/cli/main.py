"""Interactive command-line interface for the store planning tool."""

from __future__ import annotations

from dataclasses import replace
from typing import Any, Callable, Dict, Optional, Sequence

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.csv_import import TEMPLATE_PATH, import_csv
from ..core.project_io import list_projects, load_project, save_project
from ..core.project_models import (
    DEFAULT_PRICE_ELASTICITY,
    DEFAULT_SUBSIDY_RATE,
    Project,
    parse_category_text,
)
from ..core.validation import BUSINESS_CIRCLE_TYPES, check_range, consistency_warnings
from .report_generator import EVALUATION_DIR, generate_md_report

MENU = """
==== Satellite Store Business Planning & Forecasting ====
1. Create new project
2. Load project (JSON)
3. Save current project (JSON)
4. Import projects from CSV (template: src/data/template.csv)
5. Adjust operating variables (subsidy, elasticity, category influence)
6. Run forecast and cost analysis
7. Export feasibility report (Markdown)
8. List saved projects
0. Exit
"""


class Session:
    """Holds the currently active project and its last analysis results."""

    def __init__(self) -> None:
        self.project: Optional[Project] = None
        self.results: Optional[Dict[str, Any]] = None

    def require_project(self) -> Project:
        if self.project is None:
            raise ValueError("no project loaded; create or load one first")
        return self.project


def _ask(prompt: str, default: Optional[str] = None) -> str:
    hint = f" [{default}]" if default not in (None, "") else ""
    raw = input(f"{prompt}{hint}: ").strip()
    if not raw and default is not None:
        return str(default)
    return raw


def _ask_text(prompt: str, default: Optional[str] = None) -> str:
    while True:
        value = _ask(prompt, default)
        if value:
            return value
        print("This field is required.")


def _ask_number(prompt: str, default: Optional[float] = None, parameter: Optional[str] = None) -> float:
    while True:
        raw = _ask(prompt, None if default is None else str(default))
        try:
            value = float(raw)
        except ValueError:
            print("Please enter a numeric value.")
            continue
        problem = check_range(parameter, value) if parameter else None
        if problem:
            print(problem)
            continue
        return value


def _ask_categories() -> Dict[str, float]:
    while True:
        raw = _ask("Category proportions (e.g. Rice=0.5,Noodles=0.3,Drinks=0.2)")
        try:
            parsed = parse_category_text(raw)
        except ValueError as exc:
            print(f"Invalid input: {exc}")
            continue
        if not parsed:
            print("At least one category is required.")
            continue
        total = sum(parsed.values())
        if abs(total - 1.0) > 0.01:
            print(f"Note: proportions sum to {total:.2f}; forecasts will normalize them.")
        return parsed


def create_project(session: Session) -> None:
    print("\n-- Create project --")
    name = _ask_text("Store / project name")
    city = _ask_text("City")
    area = _ask_text("Region (area)")
    print("Known business district types:", ", ".join(BUSINESS_CIRCLE_TYPES))
    circle = _ask_text("Business district type", "residential")
    longitude = _ask_number("Longitude", parameter="longitude")
    latitude = _ask_number("Latitude", parameter="latitude")
    categories = _ask_categories()
    avg_price = _ask_number("Average item price (CNY)", parameter="avg_item_price")
    daily_customers = _ask_number("Daily customer exposure (people/day)", parameter="daily_customers")
    conversion = _ask_number("In-store conversion rate (0-1)", parameter="conversion_rate")
    ingredient = _ask_number("Ingredient cost ratio (0-1)", parameter="ingredient_cost_ratio")
    packaging = _ask_number("Packaging cost ratio (0-1)", parameter="packaging_cost_ratio")
    rent = _ask_number("Monthly rent (CNY)", parameter="monthly_rent")
    labor = _ask_number("Monthly labor cost (CNY)", parameter="monthly_labor_cost")
    marketing = _ask_number("Monthly marketing cost (CNY)", parameter="monthly_marketing_cost")
    commission = _ask_number("Platform commission rate (0-1)", parameter="commission_rate")
    platform_fee = _ask_number("Platform fee rate (0-1)", parameter="platform_fee_rate")
    investment = _ask_number("Initial investment (CNY)", parameter="initial_investment")
    subsidy = _ask_number("Platform subsidy rate (0-1)", DEFAULT_SUBSIDY_RATE, "subsidy_rate")
    elasticity = _ask_number("Price elasticity coefficient", DEFAULT_PRICE_ELASTICITY, "price_elasticity")

    try:
        project = Project(
            name=name,
            city=city,
            area=area,
            business_circle_type=circle,
            longitude=longitude,
            latitude=latitude,
            categories=categories,
            avg_item_price=avg_price,
            daily_customers=daily_customers,
            conversion_rate=conversion,
            ingredient_cost_ratio=ingredient,
            packaging_cost_ratio=packaging,
            monthly_rent=rent,
            monthly_labor_cost=labor,
            monthly_marketing_cost=marketing,
            commission_rate=commission,
            platform_fee_rate=platform_fee,
            initial_investment=investment,
            subsidy_rate=subsidy,
            price_elasticity=elasticity,
        )
    except ValueError as exc:
        print(f"Invalid project: {exc}")
        return

    session.project = project
    session.results = None
    for warning in consistency_warnings(project):
        print(f"  ! {warning}")
    print("Project created. Use option 3 to save it.")


def load_project_interactive(session: Session) -> None:
    path = _ask_text("Project JSON file (name or path; default folder src/data/projects)")
    session.project = load_project(path)
    session.results = None
    print(f"Loaded project '{session.project.name}' from {session.project.file_path}")


def save_current(session: Session) -> None:
    project = session.require_project()
    path = save_project(project)
    print(f"Project saved to {path}")


def import_interactive(session: Session) -> None:
    path = _ask("CSV file path", str(TEMPLATE_PATH))
    result = import_csv(path)
    print(f"Import status: {result.status} ({result.imported_at:%Y-%m-%d %H:%M:%S})")
    for error in result.errors:
        print(f"  ! {error}")
    for metrics in result.key_metrics:
        print(f"  Key metrics for {metrics['name']}: fixed costs {metrics['monthly_fixed_costs']:,.2f} CNY, "
              f"variable cost ratio {metrics['variable_cost_ratio']:.2%}, "
              f"categories {metrics['category_count']} (total {metrics['category_total']:.2f})")
    for project in result.projects:
        saved = save_project(project)
        print(f"  Saved {project.name} -> {saved}")
    if result.projects and session.project is None:
        session.project = result.projects[0]
        session.results = None


def adjust_variables(session: Session) -> None:
    project = session.require_project()
    print(f"Current subsidy rate: {project.subsidy_rate:.2%}, elasticity: {project.price_elasticity:.2f}")
    print(f"Current category influence: {project.category_influence or 'all 1.0'}")
    subsidy = _ask_number("Platform subsidy rate (0-1)", project.subsidy_rate, "subsidy_rate")
    elasticity = _ask_number("Price elasticity coefficient", project.price_elasticity, "price_elasticity")
    raw = _ask("Category influence factors (e.g. Rice=1.1,Noodles=0.9; 'reset' clears; blank keeps)", "")
    influence = dict(project.category_influence)
    if raw.lower() == "reset":
        influence = {}
    elif raw:
        try:
            influence = parse_category_text(raw)
        except ValueError as exc:
            print(f"Invalid input: {exc}")
            return
    try:
        session.project = replace(project, subsidy_rate=subsidy, price_elasticity=elasticity,
                                  category_influence=influence)
    except ValueError as exc:
        print(f"Invalid values: {exc}")
        return
    session.results = None
    print("Variables updated.")


def run_analysis(session: Session) -> None:
    project = session.require_project()
    prediction = predict_daily_orders(project)
    results = analyze_costs_and_profits(project, prediction)
    results.update(perform_sensitivity_analysis(project, results))
    session.results = results

    print("\n-- Key performance indicators --")
    print(f"Average daily orders : {results['predicted_daily_orders']:.2f}")
    print(f"Customer unit price  : {results['avg_item_price']:.2f} CNY")
    print(f"Gross profit margin  : {results['gross_profit_margin']:.2%}")
    print(f"Net profit (monthly) : {results['net_profit']:,.2f} CNY")
    payback = float(results["payback_period_months"])
    print("Payback period       : "
          + (f"{payback:.1f} months" if payback >= 0 else "not recoverable under current assumptions"))
    print("\n-- Daily order fluctuation curves --")
    for period, values in prediction["fluctuation_curves"].items():
        print(f"{period:>8}: {values}")
    print("\n-- Top sensitivity factors (10% change -> net profit impact) --")
    for name, impact in results["sensitivity_analysis"][:5]:
        print(f"  {name:<28} {impact:+,.2f} CNY")
    print("\n-- Suggestions --")
    for suggestion in results["suggestions"]:
        print(f"  - {suggestion}")


def export_report(session: Session) -> None:
    project = session.require_project()
    if session.results is None:
        run_analysis(session)
    path = generate_md_report(project, session.results or {})
    print(f"Feasibility report written to {path}")
    print(f"Break-even chart written to {EVALUATION_DIR}")


def list_saved(session: Session) -> None:
    files = list_projects()
    if not files:
        print("No saved projects.")
    for path in files:
        print(f"  {path.name}")


HANDLERS: Dict[str, Callable[[Session], None]] = {
    "1": create_project,
    "2": load_project_interactive,
    "3": save_current,
    "4": import_interactive,
    "5": adjust_variables,
    "6": run_analysis,
    "7": export_report,
    "8": list_saved,
}


def main(argv: Optional[Sequence[str]] = None) -> int:
    session = Session()
    while True:
        print(MENU)
        try:
            choice = input("Select an option: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        if choice in ("0", "q", "exit", "quit"):
            print("Goodbye.")
            return 0
        handler = HANDLERS.get(choice)
        if handler is None:
            print("Unknown option.")
            continue
        try:
            handler(session)
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        except (ValueError, OSError, KeyError, TypeError) as exc:
            print(f"Error: {exc}")


if __name__ == "__main__":
    raise SystemExit(main())
