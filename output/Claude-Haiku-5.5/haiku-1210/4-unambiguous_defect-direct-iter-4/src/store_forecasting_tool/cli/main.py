"""Interactive command-line entry point for the store planning and forecasting tool."""

from __future__ import annotations

import sys
from dataclasses import replace
from pathlib import Path

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.csv_importer import import_projects_from_csv
from ..core.paths import TEMPLATE_CSV
from ..core.project_models import Project, list_project_files
from .report_generator import generate_md_report

MENU = """
==== Satellite Store Business Planning and Forecasting ====
1. Create new project
2. Load project from JSON
3. Save current project
4. Import projects from CSV
5. Adjust simulation parameters
6. Run forecast and cost analysis
7. Export Markdown feasibility report
0. Exit
"""


class Session:
    def __init__(self) -> None:
        self.project: Project | None = None
        self.prediction: dict | None = None
        self.analysis: dict | None = None
        self.sensitivity: dict | None = None

    def reset_results(self) -> None:
        self.prediction = None
        self.analysis = None
        self.sensitivity = None


def _input(prompt: str) -> str:
    return input(prompt).strip()


def _ask_str(prompt: str, default: str = "") -> str:
    suffix = f" [{default}]" if default else ""
    raw = _input(f"{prompt}{suffix}: ")
    return raw or default


def _ask_float(prompt: str, default: float, low: float | None = None,
               high: float | None = None) -> float:
    while True:
        raw = _input(f"{prompt} [{default}]: ")
        if not raw:
            return float(default)
        try:
            value = float(raw.replace(",", ""))
        except ValueError:
            print("  Please enter a number.")
            continue
        if low is not None and value < low:
            print(f"  Value must be >= {low}.")
            continue
        if high is not None and value > high:
            print(f"  Value must be <= {high}.")
            continue
        return value


def _ask_categories(default: dict[str, float] | None = None) -> dict[str, float]:
    default_text = ",".join(f"{k}:{v}" for k, v in (default or {}).items())
    print("  Enter categories as name:ratio pairs, e.g. main:0.5,drink:0.2,snack:0.3")
    while True:
        raw = _input(f"  Categories [{default_text}]: ") or default_text
        try:
            result: dict[str, float] = {}
            for part in raw.split(","):
                if not part.strip():
                    continue
                name, ratio = part.split(":", 1)
                result[name.strip()] = float(ratio)
            if result:
                return result
            print("  At least one category is required.")
        except ValueError:
            print("  Invalid format, please try again.")


def _print_warnings(warnings: list[str]) -> None:
    for message in warnings:
        print(f"  [warning] {message}")


def _fmt_money(value: float) -> str:
    return f"{value:,.2f}"


def _fmt_months(value: float) -> str:
    return "never pays back" if value == float("inf") else f"{value:.1f} months"


def _fmt_orders(value: float) -> str:
    return "not reachable" if value == float("inf") else f"{value:,.1f}"


def create_project_interactive(session: Session) -> None:
    print("\n-- Create a new project --")
    name = _ask_str("Project name", "New Store")
    city = _ask_str("City", "Unknown")
    area = _ask_str("Area (region)", "Unknown")
    circle = _ask_str("Business circle type (commercial/residential/office/campus/...)", "commercial")
    longitude = _ask_float("Longitude", 0.0, -180, 180)
    latitude = _ask_float("Latitude", 0.0, -90, 90)
    categories = _ask_categories({"main dish": 0.5, "drink": 0.2, "snack": 0.3})
    avg_price = _ask_float("Average item price (CNY)", 35.0, 0.01)
    daily_customers = _ask_float("Daily customer traffic (exposure base)", 500.0, 0)
    conversion = _ask_float("In-store conversion rate (0-1)", 0.15, 0.0001, 1.0)
    ingredient = _ask_float("Ingredient cost ratio (0-1)", 0.32, 0, 0.99)
    packaging = _ask_float("Packaging cost ratio (0-1)", 0.03, 0, 0.99)
    rent = _ask_float("Monthly rent", 30000.0, 0)
    labor = _ask_float("Monthly labor cost", 60000.0, 0)
    marketing = _ask_float("Monthly marketing cost", 10000.0, 0)
    commission = _ask_float("Commission rate (0-1)", 0.0, 0, 0.99)
    platform_fee = _ask_float("Platform fee rate (0-1)", 0.0, 0, 0.99)
    investment = _ask_float("Initial investment", 800000.0, 0)
    subsidy = _ask_float("Platform subsidy rate (0-0.5)", 0.05, 0, 0.5)
    elasticity = _ask_float("Price elasticity coefficient", 1.5, 0)
    influence = _ask_float("Category influence factor", 1.0, 0.0001)

    project = Project(
        name=name, city=city, area=area, business_circle_type=circle,
        longitude=longitude, latitude=latitude, categories=categories,
        avg_item_price=avg_price, daily_customers=daily_customers,
        conversion_rate=conversion, ingredient_cost_ratio=ingredient,
        packaging_cost_ratio=packaging, monthly_rent=rent,
        monthly_labor_cost=labor, monthly_marketing_cost=marketing,
        commission_rate=commission, platform_fee_rate=platform_fee,
        initial_investment=investment, platform_subsidy_rate=subsidy,
        price_elasticity=elasticity, category_influence_factor=influence,
    )
    try:
        warnings = project.validate()
    except ValueError as exc:
        print(f"  Project rejected: {exc}")
        return
    _print_warnings(warnings)
    session.project = project
    session.reset_results()
    print(f"  Project '{name}' created.")


def load_project_interactive(session: Session) -> None:
    files = list_project_files()
    if files:
        print("\nAvailable project files:")
        for i, path in enumerate(files, start=1):
            print(f"  {i}. {path.name}")
    raw = _ask_str("Enter file number or full path")
    if not raw:
        return
    path = files[int(raw) - 1] if raw.isdigit() and 1 <= int(raw) <= len(files) else Path(raw)
    try:
        project = Project.load(path)
        _print_warnings(project.validate())
    except (OSError, ValueError) as exc:
        print(f"  Could not load project: {exc}")
        return
    session.project = project
    session.reset_results()
    print(f"  Loaded project '{project.name}'.")


def save_project_interactive(session: Session) -> None:
    if session.project is None:
        print("  No project in memory.")
        return
    try:
        session.project.validate()
    except ValueError as exc:
        print(f"  Cannot save invalid project: {exc}")
        return
    path = session.project.save()
    print(f"  Saved to {path}")


def import_csv_interactive(session: Session) -> None:
    raw = _ask_str("CSV path", str(TEMPLATE_CSV))
    try:
        projects = import_projects_from_csv(raw)
    except (OSError, ValueError) as exc:
        print(f"  Import failed: {exc}")
        return
    if not projects:
        print("  No records found.")
        return
    print(f"  Imported {len(projects)} record(s):")
    for i, project in enumerate(projects, start=1):
        print(f"  {i}. {project.name} ({project.city}, {project.business_circle_type})")
    choice = _ask_str("Select a record to work on (number, blank to skip)")
    if choice.isdigit() and 1 <= int(choice) <= len(projects):
        session.project = projects[int(choice) - 1]
        session.reset_results()
        print(f"  Active project: {session.project.name}")
        save = _ask_str("Save this record as a JSON project? (y/n)", "y").lower()
        if save.startswith("y"):
            print(f"  Saved to {session.project.save()}")


def adjust_parameters(session: Session) -> None:
    if session.project is None:
        print("  No project in memory.")
        return
    project = session.project
    print("\n-- Simulation parameters --")
    print(f"  1. Platform subsidy rate (current {project.platform_subsidy_rate:.2%})")
    print(f"  2. Price elasticity (current {project.price_elasticity:.2f})")
    print(f"  3. Category influence factor (current {project.category_influence_factor:.2f})")
    print(f"  4. Category composition (current {project.categories})")
    choice = _input("Choose parameter (blank to cancel): ")
    if choice == "1":
        value = _ask_float("New subsidy rate (0-0.5)", project.platform_subsidy_rate, 0, 0.5)
        session.project = replace(project, platform_subsidy_rate=value)
    elif choice == "2":
        value = _ask_float("New price elasticity", project.price_elasticity, 0)
        session.project = replace(project, price_elasticity=value)
    elif choice == "3":
        value = _ask_float("New category influence factor", project.category_influence_factor, 0.0001)
        session.project = replace(project, category_influence_factor=value)
    elif choice == "4":
        categories = _ask_categories(project.categories)
        session.project = replace(project, categories=categories)
    else:
        return
    try:
        _print_warnings(session.project.validate())
    except ValueError as exc:
        print(f"  Invalid value, reverting: {exc}")
        session.project = project
        return
    session.reset_results()
    print("  Parameters updated. Run the analysis again to refresh results.")


def run_analysis(session: Session) -> bool:
    if session.project is None:
        print("  No project in memory.")
        return False
    try:
        _print_warnings(session.project.validate())
    except ValueError as exc:
        print(f"  Invalid project: {exc}")
        return False

    prediction = predict_daily_orders(session.project)
    analysis = analyze_costs_and_profits(session.project, prediction)
    sensitivity = perform_sensitivity_analysis(session.project, analysis)
    session.prediction = prediction
    session.analysis = analysis
    session.sensitivity = sensitivity

    print(f"\n==== Results: {session.project.name} ====")
    print(f"  Average daily orders : {_fmt_orders(analysis['predicted_daily_orders'])}")
    print(f"    weekday / weekend / holiday: {prediction['weekday_orders']:.1f} / "
          f"{prediction['weekend_orders']:.1f} / {prediction['holiday_orders']:.1f}")
    print(f"  Customer unit price  : {_fmt_money(analysis['avg_item_price'])}")
    print(f"  Gross profit margin  : {analysis['gross_profit_margin']:.1%}")
    print(f"  Monthly revenue      : {_fmt_money(analysis['monthly_revenue'])}")
    print(f"  Monthly net profit   : {_fmt_money(analysis['net_profit'])}")
    print(f"  Payback period       : {_fmt_months(analysis['payback_period_months'])}")
    print(f"  Break-even orders/day: {_fmt_orders(analysis['break_even_daily_orders'])}")
    print("\n  Sensitivity ranking (profit elasticity):")
    for factor, value in sensitivity["sensitivity_analysis"][:8]:
        print(f"    {factor:<26} {value:+.3f}")
    print("\n  Suggestions:")
    for i, text in enumerate(sensitivity["suggestions"], start=1):
        print(f"    {i}. {text}")
    return True


def export_report(session: Session) -> None:
    if session.project is None:
        print("  No project in memory.")
        return
    if session.analysis is None:
        if not run_analysis(session):
            return
    merged = dict(session.analysis or {})
    merged.update(session.sensitivity or {})
    try:
        path = generate_md_report(session.project, merged)
    except (OSError, ValueError) as exc:
        print(f"  Report generation failed: {exc}")
        return
    print(f"  Report written to {path}")


def main(argv: list[str] | None = None) -> int:
    session = Session()
    actions = {
        "1": create_project_interactive,
        "2": load_project_interactive,
        "3": save_project_interactive,
        "4": import_csv_interactive,
        "5": adjust_parameters,
        "6": run_analysis,
        "7": export_report,
    }
    while True:
        print(MENU)
        choice = _input("Select an option: ")
        if choice in ("0", "q", "Q", "exit"):
            print("Goodbye.")
            return 0
        action = actions.get(choice)
        if action is None:
            print("  Unknown option.")
            continue
        try:
            action(session)
        except (EOFError, KeyboardInterrupt):
            print("\nGoodbye.")
            return 0
        except Exception as exc:  # keep the interactive session alive on unexpected errors
            print(f"  Unexpected error: {exc}")


if __name__ == "__main__":
    sys.exit(main())
