"""Interactive command-line interface for the store planning tool."""

from __future__ import annotations

import math
from typing import Any

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import (
    DEFAULT_CATEGORY_INFLUENCE,
    DEFAULT_PRICE_ELASTICITY,
    DEFAULT_SUBSIDY_RATE,
    predict_daily_orders,
    validate_forecast_parameters,
)
from ..core.csv_importer import import_projects_from_csv
from ..core.project_models import (
    TEMPLATE_PATH,
    PROJECTS_DIR,
    Project,
    list_project_files,
    load_project,
    parse_categories,
    save_project,
    validate_project,
)
from .report_generator import EVALUATION_DIR, generate_md_report


class Session:
    """Holds the current project and the latest scenario results."""

    def __init__(self) -> None:
        self.project: Project | None = None
        self.subsidy_rate = DEFAULT_SUBSIDY_RATE
        self.price_elasticity = DEFAULT_PRICE_ELASTICITY
        self.category_influence = DEFAULT_CATEGORY_INFLUENCE
        self.prediction: dict[str, Any] | None = None
        self.analysis: dict[str, Any] | None = None

    def set_project(self, project: Project) -> None:
        self.project = project
        self.prediction = None
        self.analysis = None


def _ask(prompt: str, default: str | None = None) -> str:
    suffix = f" [{default}]" if default not in (None, "") else ""
    raw = input(f"{prompt}{suffix}: ").strip()
    if raw:
        return raw
    return default or ""


def _ask_float(prompt: str, default: float | None = None,
               lo: float | None = None, hi: float | None = None) -> float:
    while True:
        raw = _ask(prompt, None if default is None else str(default))
        try:
            value = float(raw)
        except ValueError:
            print("  Please enter a number.")
            continue
        if not math.isfinite(value):
            print("  Value must be finite.")
            continue
        if lo is not None and value < lo:
            print(f"  Value must be >= {lo}.")
            continue
        if hi is not None and value > hi:
            print(f"  Value must be <= {hi}.")
            continue
        return value


def _print_messages(errors: list[str], warnings: list[str]) -> None:
    for msg in errors:
        print(f"  [ERROR] {msg}")
    for msg in warnings:
        print(f"  [WARNING] {msg}")
    if not errors and not warnings:
        print("  Validation passed with no warnings.")


def _ask_categories() -> dict[str, float]:
    while True:
        raw = _ask("Menu category ratios (e.g. Hotpot:0.5;Fast food:0.3;Drinks:0.2)")
        try:
            cats = parse_categories(raw)
        except ValueError as exc:
            print(f"  {exc}")
            continue
        if not cats:
            print("  At least one category is required.")
            continue
        total = sum(cats.values())
        if abs(total - 1.0) > 0.01:
            print(f"  Ratios sum to {total:.3f}; they must sum to 1.00. Try again.")
            continue
        return cats


def create_project(session: Session) -> None:
    print("\n--- Create new project ---")
    name = _ask("Project name")
    while not name:
        name = _ask("Project name (required)")
    city = _ask("City", "Shanghai")
    area = _ask("Region", "Pudong")
    circle = _ask("Business district type (e.g. CBD, Residential, Campus, Transit hub)", "Commercial street")
    longitude = _ask_float("Longitude", 121.5, -180, 180)
    latitude = _ask_float("Latitude", 31.2, -90, 90)
    categories = _ask_categories()
    price = _ask_float("Average item price", 38.0, 0.01)
    customers = _ask_float("Daily customer exposure (passers-by / visitors)", 1200.0, 0)
    conversion = _ask_float("In-store conversion rate (0-1)", 0.30, 0, 1)
    ingredient = _ask_float("Ingredient cost ratio (0-1, share of revenue)", 0.32, 0, 1)
    packaging = _ask_float("Packaging cost ratio (0-1, share of revenue)", 0.04, 0, 1)
    rent = _ask_float("Monthly rent", 45000.0, 0)
    labor = _ask_float("Monthly labor cost", 60000.0, 0)
    marketing = _ask_float("Monthly marketing cost", 8000.0, 0)
    commission = _ask_float("Commission rate (0-1)", 0.03, 0, 1)
    platform_fee = _ask_float("Platform fee rate (0-1)", 0.15, 0, 1)
    investment = _ask_float("Initial investment", 800000.0, 0)

    try:
        project = Project(
            name=name, city=city, area=area, business_circle_type=circle,
            longitude=longitude, latitude=latitude, categories=categories,
            avg_item_price=price, daily_customers=customers, conversion_rate=conversion,
            ingredient_cost_ratio=ingredient, packaging_cost_ratio=packaging,
            monthly_rent=rent, monthly_labor_cost=labor, monthly_marketing_cost=marketing,
            commission_rate=commission, platform_fee_rate=platform_fee,
            initial_investment=investment,
        )
    except ValueError as exc:
        print(f"  Invalid input: {exc}")
        return

    errors, warnings = validate_project(project)
    _print_messages(errors, warnings)
    if errors:
        print("  Project not created. Correct the errors and try again.")
        return
    session.set_project(project)
    print(f"  Project '{name}' is now the active project.")


def load_project_menu(session: Session) -> None:
    files = list_project_files()
    if not files:
        print(f"No saved projects found in {PROJECTS_DIR}.")
        return
    print("\nSaved projects:")
    for idx, path in enumerate(files, start=1):
        print(f"  {idx}. {path.name}")
    choice = _ask("Select project number", "1")
    try:
        path = files[int(choice) - 1]
    except (ValueError, IndexError):
        print("  Invalid selection.")
        return
    project = load_project(path)
    errors, warnings = validate_project(project)
    _print_messages(errors, warnings)
    session.set_project(project)
    print(f"  Loaded project '{project.name}'.")


def save_project_menu(session: Session) -> None:
    if session.project is None:
        print("No active project to save.")
        return
    path = save_project(session.project)
    print(f"  Saved to {path}")


def import_csv_menu(session: Session) -> None:
    path = _ask("CSV file path", str(TEMPLATE_PATH))
    try:
        projects, errors = import_projects_from_csv(path)
    except (OSError, ValueError) as exc:
        print(f"  Import failed: {exc}")
        return
    print(f"  Imported {len(projects)} record(s); {len(errors)} row error(s).")
    for msg in errors:
        print(f"  [ERROR] {msg}")
    if not projects:
        return
    for idx, project in enumerate(projects, start=1):
        print(f"  {idx}. {project.name} ({project.city}, {project.business_circle_type})")
    choice = _ask("Select record number to activate (0 to skip)", "1")
    try:
        number = int(choice)
    except ValueError:
        print("  Skipped.")
        return
    if number == 0:
        return
    if not 1 <= number <= len(projects):
        print("  Invalid selection.")
        return
    project = projects[number - 1]
    errors_v, warnings_v = validate_project(project)
    _print_messages(errors_v, warnings_v)
    if errors_v:
        print("  Record has validation errors and was not activated.")
        return
    session.set_project(project)
    print(f"  Activated '{project.name}'.")


def adjust_parameters(session: Session) -> None:
    print("\n--- Forecast scenario parameters ---")
    print(f"Current: subsidy={session.subsidy_rate:.2%}, elasticity={session.price_elasticity}, "
          f"category influence={session.category_influence}")
    subsidy = _ask_float("Platform subsidy rate (0-0.49)", session.subsidy_rate, 0.0, 0.49)
    elasticity = _ask_float("Price elasticity coefficient (0-5)", session.price_elasticity, 0.0, 5.0)
    influence = _ask_float("Category influence factor (>0, max 3)", session.category_influence, 0.01, 3.0)
    try:
        validate_forecast_parameters(subsidy, elasticity, influence)
    except ValueError as exc:
        print(f"  {exc}")
        return
    session.subsidy_rate = subsidy
    session.price_elasticity = elasticity
    session.category_influence = influence
    session.prediction = None
    session.analysis = None
    print("  Parameters updated; results will be recalculated on next analysis.")


def run_analysis(session: Session) -> bool:
    if session.project is None:
        print("No active project. Create, load or import one first.")
        return False
    session.prediction = predict_daily_orders(
        session.project,
        subsidy_rate=session.subsidy_rate,
        price_elasticity=session.price_elasticity,
        category_influence=session.category_influence,
    )
    analysis = analyze_costs_and_profits(session.project, session.prediction)
    analysis.update(perform_sensitivity_analysis(session.project, analysis))
    session.analysis = analysis
    return True


def _ensure_analysis(session: Session) -> bool:
    if session.analysis is None:
        return run_analysis(session)
    return True


def show_kpis(session: Session) -> None:
    if not _ensure_analysis(session):
        return
    res = session.analysis
    pred = session.prediction or {}
    print("\n--- Key performance indicators ---")
    print(f"  Average daily order volume : {res['predicted_daily_orders']:.1f}")
    print(f"  Customer unit price        : {res.get('customer_unit_price', 0.0):.2f}")
    print(f"  Gross profit margin        : {res['gross_profit_margin']:.2%}")
    print(f"  Monthly net profit         : {res['net_profit']:,.2f}")
    payback = res["payback_period_months"]
    payback_text = "Never pays back" if math.isinf(payback) else f"{payback:.1f} months"
    print(f"  Payback period             : {payback_text}")
    fluct = pred.get("fluctuation_curves", {}).get("period_orders", {})
    if fluct:
        print("\n  Order fluctuation (orders/day):")
        for period, value in fluct.items():
            print(f"    {period:<8}: {value:.1f}")


def show_break_even(session: Session) -> None:
    if not _ensure_analysis(session):
        return
    res = session.analysis
    print("\n--- Break-even analysis ---")
    print(f"  Monthly fixed costs          : {res['monthly_fixed_costs']:,.2f}")
    print(f"  Contribution margin / order  : {res['contribution_margin_per_order']:.2f}")
    bep = res["break_even_daily_orders"]
    bep_text = "N/A" if math.isinf(bep) else f"{bep:.1f} orders/day"
    print(f"  Break-even volume            : {bep_text}")
    print(f"  Margin of safety             : {res['margin_of_safety']:.2%}")
    print("\n  Sensitivity ranking (impact on monthly net profit, +/-10%):")
    for rank, (factor, impact) in enumerate(res["sensitivity_analysis"], start=1):
        print(f"    {rank:>2}. {factor:<24} {impact:,.2f}")
    print("\n  Optimization suggestions:")
    for idx, text in enumerate(res["suggestions"], start=1):
        print(f"    {idx}. {text}")


def export_report(session: Session) -> None:
    if session.project is None:
        print("No active project to export.")
        return
    if not _ensure_analysis(session):
        return
    path = generate_md_report(session.project, session.analysis)
    print(f"  Report written to {path}")
    print(f"  Charts are stored in {EVALUATION_DIR}")


MENU = """
==== Satellite Store Business Planning & Forecasting ====
 1. Create new project
 2. Load project (JSON)
 3. Save active project (JSON)
 4. Import projects from CSV
 5. Adjust scenario parameters (subsidy / elasticity / category influence)
 6. Run forecast and show KPIs
 7. Break-even & sensitivity analysis
 8. Export Markdown feasibility report
 0. Exit
"""


def main(argv: list[str] | None = None) -> int:
    session = Session()
    actions = {
        "1": lambda: create_project(session),
        "2": lambda: load_project_menu(session),
        "3": lambda: save_project_menu(session),
        "4": lambda: import_csv_menu(session),
        "5": lambda: adjust_parameters(session),
        "6": lambda: show_kpis(session),
        "7": lambda: show_break_even(session),
        "8": lambda: export_report(session),
    }
    print("Satellite Store Business Planning and Forecasting System")
    try:
        while True:
            print(MENU)
            if session.project is not None:
                print(f"Active project: {session.project.name}")
            choice = input("Select an option: ").strip()
            if choice == "0":
                print("Goodbye.")
                return 0
            action = actions.get(choice)
            if action is None:
                print("Unknown option.")
                continue
            try:
                if choice in ("6", "7", "8") and session.project is not None and session.analysis is None:
                    run_analysis(session)
                action()
            except (ValueError, KeyError, OSError) as exc:
                print(f"  Error: {exc}")
    except (EOFError, KeyboardInterrupt):
        print("\nExiting.")
        return 0
