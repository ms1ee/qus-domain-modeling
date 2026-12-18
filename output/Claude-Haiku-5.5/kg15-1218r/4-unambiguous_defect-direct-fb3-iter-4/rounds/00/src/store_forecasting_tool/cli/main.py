"""Interactive command-line interface."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Dict, Optional

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import ForecastSettings, forecast_orders
from ..core.project_io import (
    TEMPLATE_CSV_PATH,
    import_projects_from_csv,
    list_project_files,
    load_project,
    save_project,
)
from ..core.project_models import Project
from ..core.validators import normalize_categories, validate_project
from .report_generator import generate_md_report

MENU_TEXT = """
==== Satellite Store Business Planning & Forecasting ====
1. Create a new project (interactive)
2. Load a project from JSON
3. Save current project to JSON
4. Import projects from CSV (template: src/data/template.csv)
5. Adjust forecast parameters (subsidy / elasticity / category factor)
6. Run order forecast and cost analysis
7. Show current project
8. Export Markdown feasibility report
0. Exit
"""


@dataclass
class Session:
    project: Optional[Project] = None
    settings: ForecastSettings = field(default_factory=ForecastSettings)
    prediction: Optional[Dict[str, Any]] = None
    analysis: Optional[Dict[str, Any]] = None

    def set_project(self, project: Project) -> None:
        self.project = project
        self.prediction = None
        self.analysis = None


# ---------------------------------------------------------------- input helpers
def _ask(prompt: str, default: Any = None) -> str:
    if default is None:
        shown = ""
    elif isinstance(default, float):
        shown = f" [{default:g}]"
    else:
        shown = f" [{default}]"
    raw = input(f"{prompt}{shown}: ").strip()
    if raw:
        return raw
    return "" if default is None else str(default if not isinstance(default, float) else f"{default:g}")


def _ask_required(prompt: str) -> str:
    while True:
        value = _ask(prompt)
        if value:
            return value
        print("  This field is required.")


def _ask_number(prompt: str, default: Optional[float] = None, percent: bool = False) -> float:
    display = default * 100 if (percent and default is not None) else default
    while True:
        raw = _ask(prompt, display)
        try:
            value = float(raw.replace("%", "").strip())
        except ValueError:
            print("  Please enter a number.")
            continue
        return value / 100.0 if percent else value


def _ask_int(prompt: str, default: int, minimum: int, maximum: int) -> int:
    while True:
        raw = _ask(prompt, default)
        try:
            value = int(raw)
        except ValueError:
            print("  Please enter an integer.")
            continue
        if minimum <= value <= maximum:
            return value
        print(f"  Enter a value between {minimum} and {maximum}.")


def _ask_yes_no(prompt: str, default: bool = True) -> bool:
    suffix = "Y/n" if default else "y/N"
    raw = input(f"{prompt} [{suffix}]: ").strip().lower()
    if not raw:
        return default
    return raw in ("y", "yes")


def _ask_categories() -> Dict[str, float]:
    print("  Enter categories as name:share, comma separated.")
    print("  Example: rice_noodle:40,drink:20,snack:15,set_meal:25")
    while True:
        raw = _ask_required("  Categories")
        categories: Dict[str, float] = {}
        try:
            for part in raw.split(","):
                if not part.strip():
                    continue
                name, share = part.rsplit(":", 1)
                categories[name.strip()] = float(share.strip().rstrip("%"))
        except ValueError:
            print("  Invalid format; use name:share pairs.")
            continue
        if not categories:
            print("  At least one category is required.")
            continue
        return normalize_categories(categories)


def _print_messages(errors, warnings) -> None:
    for message in errors:
        print(f"  [ERROR]   {message}")
    for message in warnings:
        print(f"  [WARNING] {message}")
    if not errors and not warnings:
        print("  Validation passed with no issues.")


# ---------------------------------------------------------------- project creation
def create_project_interactively() -> Optional[Project]:
    print("--- Geographic details ---")
    name = _ask_required("Project name")
    city = _ask_required("City")
    area = _ask_required("Region / area")
    print("  Business district types: commercial, transport_hub, office, campus, mixed_use, tourist, residential")
    circle = _ask_required("Business district type")
    longitude = _ask_number("Longitude", 113.0)
    latitude = _ask_number("Latitude", 23.0)

    print("--- Category composition ---")
    categories = _ask_categories()

    print("--- Operating parameters ---")
    avg_price = _ask_number("Average item price (CNY)", 35.0)
    daily_customers = _ask_number("Daily exposed customers (base traffic)", 300.0)
    conversion = _ask_number("In-store conversion rate % (benchmark 15%-45%)", 0.30, percent=True)

    print("--- Cost parameters ---")
    ingredient = _ask_number("Ingredient cost ratio % (benchmark 28%-35%)", 0.32, percent=True)
    packaging = _ask_number("Packaging cost ratio % (benchmark 3%-6%)", 0.05, percent=True)
    rent = _ask_number("Monthly rent (CNY)", 30000.0)
    labor = _ask_number("Monthly labor cost (CNY)", 60000.0)
    marketing = _ask_number("Monthly marketing cost (CNY)", 8000.0)
    commission = _ask_number("Platform commission rate % (benchmark 5%-20%)", 0.18, percent=True)
    platform_fee = _ask_number("Platform/delivery fee rate % (benchmark 0%-6%)", 0.03, percent=True)
    investment = _ask_number("Initial investment (CNY)", 800000.0)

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
    )
    errors, warnings = validate_project(project)
    _print_messages(errors, warnings)
    if errors:
        print("  Input rejected. Please re-enter the project.")
        return None
    return project


# ---------------------------------------------------------------- analysis
def _run_analysis(session: Session) -> bool:
    project = session.project
    if project is None:
        print("No project loaded.")
        return False
    errors, warnings = validate_project(project)
    _print_messages(errors, warnings)
    if errors:
        print("Fix the errors before running the analysis.")
        return False
    prediction = forecast_orders(project, session.settings)
    analysis = analyze_costs_and_profits(project, prediction)
    sensitivity = perform_sensitivity_analysis(project, analysis)
    session.prediction = prediction
    session.analysis = {**analysis, **sensitivity}
    return True


def _print_summary(session: Session) -> None:
    project = session.project
    analysis = session.analysis
    prediction = session.prediction or {}
    if project is None or analysis is None:
        return
    print(f"\n=== Results for '{project.name}' ===")
    print(f"Average daily orders      : {analysis['predicted_daily_orders']:.1f}")
    print(f"Customer unit price (CNY) : {analysis['avg_item_price']:.2f}")
    print(f"Gross profit margin       : {analysis['gross_profit_margin'] * 100:.1f}%")
    print(f"Monthly net profit (CNY)  : {analysis['net_profit']:,.2f}")
    payback = analysis["payback_period_months"]
    payback_text = "not recovered within model horizon" if payback >= 999.0 else f"{payback:.1f} months"
    print(f"Payback period            : {payback_text}")
    be = analysis["break_even_daily_orders"]
    be_text = "unreachable" if be >= 999999.0 else f"{be:.1f} orders/day"
    print(f"Break-even                : {be_text}")

    curves = prediction.get("fluctuation_curves", {})
    if curves:
        print("\nOrder fluctuation (daily orders):")
        for key in ("weekday", "weekend", "holiday"):
            if key in curves:
                print(f"  {key:<8}: {curves[key]['daily_orders']:.1f}")

    print("\nSensitivity ranking (net profit impact of +10% change):")
    for factor, value in analysis["sensitivity_analysis"][:5]:
        print(f"  {factor:<40} {value:+.2f}%")

    print("\nOptimisation suggestions:")
    for index, text in enumerate(analysis["suggestions"], start=1):
        print(f"  {index}. {text}")


# ---------------------------------------------------------------- actions
def _action_create(session: Session) -> None:
    project = create_project_interactively()
    if project is None:
        return
    session.set_project(project)
    print("Project created and set as current.")
    if _ask_yes_no("Save this project to src/data/projects/ now?", True):
        print(f"Saved to {save_project(project)}")


def _action_load(session: Session) -> None:
    files = list_project_files()
    if files:
        print("Saved projects:")
        for index, path in enumerate(files, start=1):
            print(f"  {index}. {path.stem}")
    choice = _ask_required("Enter a project index, name, or JSON path")
    if choice.isdigit() and files and 1 <= int(choice) <= len(files):
        target: Any = files[int(choice) - 1]
    else:
        target = choice
    project = load_project(target)
    errors, warnings = validate_project(project)
    _print_messages(errors, warnings)
    session.set_project(project)
    print(f"Loaded project '{project.name}'.")


def _action_save(session: Session) -> None:
    if session.project is None:
        print("No project loaded.")
        return
    print(f"Saved to {save_project(session.project)}")


def _action_import(session: Session) -> None:
    path = _ask("CSV file path", str(TEMPLATE_CSV_PATH))
    projects = import_projects_from_csv(path)
    if not projects:
        print("No project rows found in the CSV file.")
        return
    print("Imported projects:")
    for index, project in enumerate(projects, start=1):
        print(f"  {index}. {project.name} | {project.city} {project.area} | "
              f"price {project.avg_item_price:.2f} | daily traffic {project.daily_customers:.0f}")
    selected = _ask_int("Select project to use", 1, 1, len(projects))
    project = projects[selected - 1]
    errors, warnings = validate_project(project)
    _print_messages(errors, warnings)
    session.set_project(project)
    print(f"Project '{project.name}' is now current.")
    if _ask_yes_no("Save this project to src/data/projects/?", True):
        print(f"Saved to {save_project(project)}")


def _action_settings(session: Session) -> None:
    print("--- Forecast parameters ---")
    subsidy = _ask_number("Platform subsidy rate %", session.settings.subsidy_rate, percent=True)
    elasticity = _ask_number("Price elasticity coefficient", session.settings.price_elasticity)
    influence = _ask_number("Category influence factor", session.settings.category_influence_factor)
    settings = ForecastSettings(
        subsidy_rate=subsidy,
        price_elasticity=elasticity,
        category_influence_factor=influence,
    )
    settings.validate()
    session.settings = settings
    session.prediction = None
    session.analysis = None
    print("Parameters updated.")


def _action_analyze(session: Session) -> None:
    if _run_analysis(session):
        _print_summary(session)


def _action_show(session: Session) -> None:
    if session.project is None:
        print("No project loaded.")
        return
    print(json.dumps(session.project.to_dict(), ensure_ascii=False, indent=2))


def _action_export(session: Session) -> None:
    if session.project is None:
        print("No project loaded.")
        return
    if session.analysis is None and not _run_analysis(session):
        return
    path = generate_md_report(session.project, session.analysis)
    print(f"Feasibility report written to {path}")


ACTIONS = {
    "1": _action_create,
    "2": _action_load,
    "3": _action_save,
    "4": _action_import,
    "5": _action_settings,
    "6": _action_analyze,
    "7": _action_show,
    "8": _action_export,
}


def main() -> None:
    session = Session()
    print("Welcome to the Satellite Store Business Planning and Forecasting System.")
    while True:
        print(MENU_TEXT)
        try:
            choice = input("Select an option: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if choice == "0":
            break
        action = ACTIONS.get(choice)
        if action is None:
            print("Unknown option, please try again.")
            continue
        try:
            action(session)
        except (ValueError, KeyError, FileNotFoundError, OSError) as exc:
            print(f"Error: {exc}")
        except (EOFError, KeyboardInterrupt):
            print()
            break
    print("Goodbye.")


if __name__ == "__main__":
    main()
