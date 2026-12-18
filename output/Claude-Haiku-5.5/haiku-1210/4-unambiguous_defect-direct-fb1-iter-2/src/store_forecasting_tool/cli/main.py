"""Interactive command-line entry point.

Run from the task root with:
    python -m src.store_forecasting_tool.cli.main
"""
from __future__ import annotations

import math
import sys
from typing import Dict, List, Optional, Tuple

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import (
    DEFAULT_CATEGORY_FACTOR,
    DEFAULT_PRICE_ELASTICITY,
    DEFAULT_SUBSIDY_RATE,
    simulate_daily_orders,
)
from ..core.csv_importer import import_projects_from_csv
from ..core.project_models import TEMPLATE_CSV_PATH, Project
from ..core.project_storage import list_project_files, load_project, save_project
from ..core.validators import validate_field, validate_project
from .report_generator import EVALUATION_DIR, generate_md_report

DAY_NAMES = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")

MENU = """
==== Satellite Store Business Planning & Forecasting ====
1. Create new project (interactive input)
2. Load project from JSON
3. Save current project
4. Import projects from CSV (template: src/data/template.csv)
5. Edit category composition
6. Adjust forecasting parameters
7. Run forecast & cost analysis
8. Export feasibility report (Markdown)
0. Exit
"""


class Session:
    """Holds the current project and the adjustable forecasting parameters."""

    def __init__(self) -> None:
        self.project: Optional[Project] = None
        self.subsidy_rate: float = DEFAULT_SUBSIDY_RATE
        self.price_elasticity: float = DEFAULT_PRICE_ELASTICITY
        self.category_factor: float = DEFAULT_CATEGORY_FACTOR


# ----------------------------------------------------------------- input helpers
def _ask(label: str, default: Optional[str] = None) -> str:
    suffix = f" [{default}]" if default is not None else ""
    raw = input(f"{label}{suffix}: ").strip()
    if not raw and default is not None:
        return default
    return raw


def _ask_text(label: str, default: Optional[str] = None, required: bool = True) -> str:
    while True:
        value = _ask(label, default)
        if value or not required:
            return value
        print("This field is required.")


def _ask_number(
    label: str,
    default: Optional[float] = None,
    minimum: Optional[float] = None,
    maximum: Optional[float] = None,
    hint: str = "",
) -> float:
    default_text = f"{default:g}" if default is not None else None
    while True:
        extra = f" ({hint})" if hint else ""
        raw = _ask(f"{label}{extra}", default_text)
        try:
            value = float(raw.replace(",", ""))
        except ValueError:
            print("Please enter a number.")
            continue
        if minimum is not None and value < minimum:
            print(f"Value must be >= {minimum:g}.")
            continue
        if maximum is not None and value > maximum:
            print(f"Value must be <= {maximum:g}.")
            continue
        return value


def _ask_yes_no(label: str, default: bool = False) -> bool:
    default_text = "y" if default else "n"
    while True:
        raw = _ask(f"{label} (y/n)", default_text).lower()
        if raw in ("y", "yes"):
            return True
        if raw in ("n", "no"):
            return False
        print("Please answer y or n.")


def _prompt_categories(existing: Optional[Dict[str, float]] = None) -> Dict[str, float]:
    categories: Dict[str, float] = {}
    if existing:
        print("Current categories:", ", ".join(f"{k}={v:.1%}" for k, v in existing.items()))
        if not _ask_yes_no("Re-enter the category composition?", default=False):
            return dict(existing)
    print("Enter category names and their share of sales in percent. Leave the name blank to finish.")
    while True:
        cname = _ask("Category name (blank to finish)")
        if not cname:
            break
        share = _ask_number(f"Share of '{cname}' (%)", minimum=0, maximum=100) / 100.0
        categories[cname] = share
    return categories


def _print_validation(project: Project) -> bool:
    errors, warnings = validate_project(project)
    for message in errors:
        print(f"[ERROR] {message}")
    for message in warnings:
        print(f"[WARN ] {message}")
    if not errors and not warnings:
        print("Validation passed with no warnings.")
    return not errors


# ----------------------------------------------------------------- project creation
def create_project_interactive() -> Optional[Project]:
    print("\n--- Create a new project ---")
    name = _ask_text("Project / store name")
    city = _ask_text("City")
    area = _ask_text("Region / district")
    circle = _ask_text(
        "Business district type",
        hint_default=None,
    ) if False else _ask_text(
        "Business district type (office/residential/university/tourist/commercial/mall/transport hub/community)"
    )
    longitude = _ask_number("Longitude", 0.0, -180, 180)
    latitude = _ask_number("Latitude", 0.0, -90, 90)
    categories = _prompt_categories()
    avg_price = _ask_number("Average item price (CNY)", 30.0, 5, 500)
    daily_customers = _ask_number("Daily passing customers (exposure base)", 500.0, 0, 50000)
    conversion = _ask_number("Order conversion rate (%)", 50.0, 0, 100, "benchmark 30-70") / 100.0
    ingredient = _ask_number("Ingredient cost ratio (%)", 33.0, 0, 100, "benchmark 28-38") / 100.0
    packaging = _ask_number("Packaging cost ratio (%)", 4.0, 0, 50, "benchmark 2-6") / 100.0
    rent = _ask_number("Monthly rent (CNY)", 20000.0, 0, 1_000_000)
    labor = _ask_number("Monthly labor cost (CNY)", 30000.0, 0, 2_000_000)
    marketing = _ask_number("Monthly marketing cost (CNY)", 5000.0, 0, 1_000_000)
    commission = _ask_number("Delivery commission rate (%)", 0.0, 0, 50, "benchmark 0-20") / 100.0
    platform = _ask_number("Platform service fee rate (%)", 0.0, 0, 50, "benchmark 0-10") / 100.0
    investment = _ask_number("Initial investment (CNY)", 500000.0, 0, 50_000_000)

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
        platform_fee_rate=platform,
        initial_investment=investment,
    )
    print("\nValidation results:")
    if not _print_validation(project):
        print("The project contains errors and was not accepted.")
        return None
    return project


# ----------------------------------------------------------------- analysis helpers
def _evaluate(project: Project, session: Session) -> Tuple[Dict, Dict]:
    prediction = simulate_daily_orders(
        project,
        subsidy_rate=session.subsidy_rate,
        price_elasticity=session.price_elasticity,
        category_factor=session.category_factor,
    )
    analysis = analyze_costs_and_profits(project, prediction)
    return prediction, analysis


def _fmt_payback(value: float) -> str:
    return f"{value:.1f}" if math.isfinite(value) else "never (no payback)"


def _fmt_num(value: float) -> str:
    return f"{value:.1f}" if math.isfinite(value) else "n/a"


def _print_results(project: Project, prediction: Dict, analysis: Dict, sensitivity: Dict) -> None:
    print(f"\n--- Key performance indicators: {project.name} ---")
    print(f"Average daily orders       : {analysis['predicted_daily_orders']:.1f}")
    print(f"Customer unit price (CNY)  : {analysis['avg_item_price']:.2f}")
    print(f"Gross profit margin        : {analysis['gross_profit_margin']:.2%}")
    print(f"Monthly net profit (CNY)   : {analysis['net_profit']:,.2f}")
    print(f"Payback period (months)    : {_fmt_payback(analysis['payback_period_months'])}")
    print(f"Break-even daily orders    : {_fmt_num(analysis['break_even_daily_orders'])}")
    print("Forecast by period (orders/day):")
    for period, value in prediction["period_orders"].items():
        print(f"  {period:<8}: {value:.1f}")
    print("Weekly order curve:")
    curve = prediction["weekly_order_curve"]
    print("  " + "  ".join(f"{d}:{v:.1f}" for d, v in zip(DAY_NAMES, curve)))
    print("Sensitivity ranking (net profit swing for +/-10%, CNY/month):")
    for rank, (name, swing) in enumerate(sensitivity["sensitivity_analysis"], start=1):
        print(f"  {rank:>2}. {name:<20} {swing:,.2f}")
    print("Suggestions:")
    for index, text in enumerate(sensitivity["suggestions"], start=1):
        print(f"  {index}. {text}")


# ----------------------------------------------------------------- actions
def action_create(session: Session) -> None:
    project = None
    while project is None:
        project = create_project_interactive()
        if project is None and not _ask_yes_no("Try entering the project again?", default=True):
            return
    session.project = project
    print(f"Project '{project.name}' is now the active project.")


def action_load(session: Session) -> None:
    files = list_project_files()
    if files:
        print("Saved projects:")
        for index, path in enumerate(files, start=1):
            print(f"  {index}. {path.name}")
    path_text = _ask_text("Project file path or name")
    try:
        session.project = load_project(path_text)
        print(f"Loaded project '{session.project.name}'.")
    except (OSError, ValueError) as exc:
        print(f"Failed to load project: {exc}")


def action_save(session: Session) -> None:
    if session.project is None:
        print("No active project to save.")
        return
    path_text = _ask("Save path (blank for default location)", "")
    try:
        target = save_project(session.project, path_text or None)
        print(f"Saved to {target}")
    except OSError as exc:
        print(f"Failed to save project: {exc}")


def action_import(session: Session) -> None:
    path_text = _ask("CSV path", str(TEMPLATE_CSV_PATH))
    try:
        projects = import_projects_from_csv(path_text)
    except (OSError, ValueError) as exc:
        print(f"Import failed: {exc}")
        return
    if not projects:
        print("No data rows found in the CSV.")
        return

    print(f"\nImported {len(projects)} project(s). Key metrics (default parameters):")
    print(f"{'#':>3} {'Name':<20} {'Orders/day':>11} {'Unit price':>11} {'Net profit':>14} {'Payback':>10}")
    for index, project in enumerate(projects, start=1):
        session_defaults = Session()
        try:
            prediction, analysis = _evaluate(project, session_defaults)
            print(
                f"{index:>3} {project.name[:20]:<20} "
                f"{analysis['predicted_daily_orders']:>11.1f} "
                f"{analysis['avg_item_price']:>11.2f} "
                f"{analysis['net_profit']:>14,.0f} "
                f"{_fmt_payback(analysis['payback_period_months']):>10}"
            )
        except (KeyError, ValueError, ZeroDivisionError) as exc:
            print(f"{index:>3} {project.name[:20]:<20} analysis failed: {exc}")

    choice = _ask("Enter the # of the project to activate (blank to skip)", "")
    if choice.isdigit() and 1 <= int(choice) <= len(projects):
        session.project = projects[int(choice) - 1]
        print(f"Active project: {session.project.name}")


def action_edit_categories(session: Session) -> None:
    if session.project is None:
        print("No active project.")
        return
    session.project.categories = _prompt_categories(session.project.categories)
    _print_validation(session.project)


def action_adjust_params(session: Session) -> None:
    print("\n--- Forecasting parameters ---")
    print(f"Platform subsidy rate: {session.subsidy_rate:.1%} (default {DEFAULT_SUBSIDY_RATE:.0%})")
    print(f"Price elasticity    : {session.price_elasticity:g} (default {DEFAULT_PRICE_ELASTICITY:g})")
    print(f"Category factor     : {session.category_factor:g} (default {DEFAULT_CATEGORY_FACTOR:g})")
    session.subsidy_rate = _ask_number(
        "Platform subsidy rate (%)", session.subsidy_rate * 100, 0, 50
    ) / 100.0
    session.price_elasticity = _ask_number("Price elasticity coefficient", session.price_elasticity, 0, 5)
    session.category_factor = _ask_number("Category influence factor", session.category_factor, 0, 5)


def action_analyze(session: Session) -> None:
    if session.project is None:
        print("No active project.")
        return
    prediction, analysis = _evaluate(session.project, session)
    sensitivity = perform_sensitivity_analysis(session.project, analysis)
    _print_results(session.project, prediction, analysis, sensitivity)


def action_export(session: Session) -> None:
    if session.project is None:
        print("No active project.")
        return
    _, analysis = _evaluate(session.project, session)
    try:
        path = generate_md_report(session.project, analysis)
        print(f"Feasibility report written to: {path}")
        print(f"Break-even chart saved in: {EVALUATION_DIR}")
    except OSError as exc:
        print(f"Failed to write report: {exc}")


# ----------------------------------------------------------------- main loop
def main(argv: Optional[List[str]] = None) -> int:
    session = Session()
    actions = {
        "1": action_create,
        "2": action_load,
        "3": action_save,
        "4": action_import,
        "5": action_edit_categories,
        "6": action_adjust_params,
        "7": action_analyze,
        "8": action_export,
    }
    while True:
        print(MENU)
        if session.project is not None:
            print(f"Active project: {session.project.name}")
        choice = _ask("Select an option")
        if choice in ("0", "q", "quit", "exit"):
            print("Goodbye.")
            return 0
        action = actions.get(choice)
        if action is None:
            print("Unknown option, please try again.")
            continue
        try:
            action(session)
        except KeyboardInterrupt:
            print("\nInterrupted.")
            return 130
        except (ValueError, KeyError, ZeroDivisionError) as exc:
            print(f"Operation failed: {exc}")


if __name__ == "__main__":
    sys.exit(main())
