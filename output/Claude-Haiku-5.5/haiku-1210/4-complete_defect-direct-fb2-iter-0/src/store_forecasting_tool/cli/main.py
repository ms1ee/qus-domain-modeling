"""Interactive command-line interface for the store forecasting tool."""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, Optional

from ..analysis.cost_analyzer import (
    analyze_costs_and_profits,
    build_break_even_curve,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import (
    DEFAULT_CATEGORY_INFLUENCE_FACTOR,
    DEFAULT_PRICE_ELASTICITY,
    DEFAULT_SUBSIDY_RATE,
    MAX_SUBSIDY_RATE,
    predict_daily_orders,
)
from ..core.project_io import (
    import_projects_from_csv,
    list_projects,
    load_project,
    save_project,
)
from ..core.project_models import PROJECTS_DIR, TEMPLATE_CSV_PATH, Project
from ..core.validation import format_validation, validate_project
from .report_generator import EVALUATION_DIR, generate_md_report

MENU = """
==== Satellite Store Business Planning & Forecasting ====
 1. Create a new project (interactive)
 2. Load a project from JSON
 3. Save current project to JSON
 4. List saved projects
 5. Import projects from CSV (template: src/data/template.csv)
 6. Validate current project
 7. Edit category proportions
 8. Run order forecast & cost analysis
 9. Adjust model parameters (subsidy / elasticity / category factor)
10. Break-even & sensitivity analysis
11. Export Markdown feasibility report
 0. Exit
"""


@dataclass
class Session:
    project: Optional[Project] = None
    subsidy_rate: float = DEFAULT_SUBSIDY_RATE
    price_elasticity: float = DEFAULT_PRICE_ELASTICITY
    category_influence_factor: float = DEFAULT_CATEGORY_INFLUENCE_FACTOR
    analysis: Optional[Dict] = None

    def params(self) -> Dict[str, float]:
        return {
            "subsidy_rate": self.subsidy_rate,
            "price_elasticity": self.price_elasticity,
            "category_influence_factor": self.category_influence_factor,
        }


# ------------------------------------------------------------------ input helpers

def _input(prompt: str) -> str:
    return input(prompt).strip()


def _ask_text(prompt: str, default: str = "") -> str:
    suffix = f" [{default}]" if default else ""
    raw = _input(f"{prompt}{suffix}: ")
    return raw or default


def _ask_float(prompt: str, default: Optional[float] = None,
               low: Optional[float] = None, high: Optional[float] = None) -> float:
    suffix = f" [{default}]" if default is not None else ""
    while True:
        raw = _input(f"{prompt}{suffix}: ")
        if not raw and default is not None:
            return float(default)
        try:
            value = float(raw)
        except ValueError:
            print("  Please enter a number.")
            continue
        if not math.isfinite(value) or (low is not None and value < low) or (high is not None and value > high):
            print(f"  Value must be within [{low}, {high}].")
            continue
        return value


def _prompt_categories(current: Optional[Dict[str, float]] = None) -> Dict[str, float]:
    while True:
        hint = " [Enter to keep current]" if current else ""
        raw = _input(f"Category proportions, e.g. Main:0.5,Drink:0.3,Snack:0.2{hint}: ")
        if not raw and current:
            return dict(current)
        try:
            cats: Dict[str, float] = {}
            for part in raw.split(","):
                name, _, value = part.partition(":")
                name = name.strip()
                ratio = float(value)
                if not name or not 0.0 <= ratio <= 1.0:
                    raise ValueError
                cats[name] = ratio
            if not cats:
                raise ValueError
        except ValueError:
            print("  Invalid format. Use name:ratio pairs with ratios between 0 and 1.")
            continue
        total = sum(cats.values())
        if abs(total - 1.0) > 0.01:
            print(f"  Warning: proportions sum to {total:.2f} (should be 1.00).")
        return cats


def _prompt_project() -> Project:
    print("\n-- New project --")
    name = _ask_text("Store name", "New Store")
    city = _ask_text("City", "")
    area = _ask_text("Region / district", "")
    circle = _ask_text("Business district type (commercial/office/residential/university/tourist/transport hub/mixed)",
                       "commercial")
    longitude = _ask_float("Longitude", 0.0, -180.0, 180.0)
    latitude = _ask_float("Latitude", 0.0, -90.0, 90.0)
    categories = _prompt_categories()
    avg_price = _ask_float("Average item price (CNY)", 30.0, 1.0, 1000.0)
    daily_customers = _ask_float("Daily customer flow (exposure)", 500.0, 1.0, 100000.0)
    conversion = _ask_float("Order conversion rate (0-1)", 0.30, 0.0, 1.0)
    ingredient = _ask_float("Ingredient cost ratio (0-1)", 0.32, 0.0, 1.0)
    packaging = _ask_float("Packaging cost ratio (0-0.5)", 0.04, 0.0, 0.5)
    rent = _ask_float("Monthly rent (CNY)", 15000.0, 0.0)
    labor = _ask_float("Monthly labour cost (CNY)", 20000.0, 0.0)
    marketing = _ask_float("Monthly marketing cost (CNY)", 3000.0, 0.0)
    commission = _ask_float("Platform commission rate (0-0.5)", 0.10, 0.0, 0.5)
    platform_fee = _ask_float("Platform / payment fee rate (0-0.5)", 0.006, 0.0, 0.5)
    investment = _ask_float("Initial investment (CNY)", 300000.0, 0.0)

    return Project(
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


# ------------------------------------------------------------------ output helpers

def _print_validation(project: Project) -> None:
    print(format_validation(validate_project(project)))


def _print_kpis(analysis: Dict) -> None:
    payback = analysis["payback_period_months"]
    payback_text = "never (no payback at current volume)" if math.isinf(payback) else f"{payback:.1f} months"
    be = analysis["break_even_daily_orders"]
    be_text = "not reachable" if math.isinf(be) else f"{be:.1f} orders/day"
    print("\n==== Key performance indicators ====")
    print(f"  Average daily orders      : {analysis['predicted_daily_orders']:.1f}")
    print(f"  Customer unit price (CNY) : {analysis['avg_item_price']:.2f}  (subsidy {analysis['subsidy_rate']:.1%})")
    print(f"  Gross profit margin       : {analysis['gross_profit_margin']:.1%}")
    print(f"  Monthly revenue (CNY)     : {analysis['monthly_revenue']:,.2f}")
    print(f"  Monthly net profit (CNY)  : {analysis['net_profit']:,.2f}")
    print(f"  Payback period            : {payback_text}")
    print(f"  Break-even                : {be_text}")
    fluct = analysis.get("daily_orders_fluctuation")
    if fluct:
        print(f"  Weekday / weekend / holiday orders: "
              f"{fluct['weekday']:.1f} / {fluct['weekend']:.1f} / {fluct['holiday']:.1f}")


def _run_analysis(session: Session) -> bool:
    if session.project is None:
        print("No project loaded. Create, load or import a project first.")
        return False
    prediction = predict_daily_orders(session.project, **session.params())
    session.analysis = analyze_costs_and_profits(session.project, prediction)
    _print_kpis(session.analysis)
    return True


# ------------------------------------------------------------------ actions

def _action_create(session: Session) -> None:
    project = _prompt_project()
    _print_validation(project)
    session.project = project
    session.analysis = None
    print(f"Project '{project.name}' created.")


def _action_load(session: Session) -> None:
    names = list_projects()
    if names:
        print("Saved projects: " + ", ".join(names))
    name = _ask_text("Project name or JSON path", "")
    if not name:
        return
    try:
        session.project = load_project(name)
        session.analysis = None
        print(f"Loaded project '{session.project.name}'.")
    except (FileNotFoundError, ValueError) as exc:
        print(f"Could not load project: {exc}")


def _action_save(session: Session) -> None:
    if session.project is None:
        print("No project loaded.")
        return
    path = save_project(session.project)
    print(f"Saved to {path}")


def _action_list() -> None:
    names = list_projects()
    if not names:
        print(f"No saved projects in {PROJECTS_DIR}")
    for name in names:
        print(f"  - {name}")


def _action_import(session: Session) -> None:
    if not TEMPLATE_CSV_PATH.exists():
        print(f"Template file not found: {TEMPLATE_CSV_PATH}")
        return
    projects = import_projects_from_csv(TEMPLATE_CSV_PATH)
    if not projects:
        print("No valid project rows were imported.")
        return
    print(f"Imported {len(projects)} project(s):")
    for idx, project in enumerate(projects, start=1):
        print(f"  {idx}. {project.name} | {project.city} {project.area} | "
              f"price {project.avg_item_price:.2f} | customers {project.daily_customers:.0f}")
    choice = int(_ask_float("Select project number to work on", 1, 1, len(projects)))
    session.project = projects[choice - 1]
    session.analysis = None
    print(f"Working project: {session.project.name}")
    if _input("Save all imported projects to JSON? [y/N]: ").lower() == "y":
        for project in projects:
            print(f"  saved {save_project(project)}")


def _action_validate(session: Session) -> None:
    if session.project is None:
        print("No project loaded.")
        return
    _print_validation(session.project)


def _action_categories(session: Session) -> None:
    if session.project is None:
        print("No project loaded.")
        return
    session.project = Project(**{**session.project.__dict__,
                                 "categories": _prompt_categories(session.project.categories)})
    session.analysis = None
    print("Category proportions updated.")


def _action_forecast(session: Session) -> None:
    _run_analysis(session)


def _action_adjust(session: Session) -> None:
    session.subsidy_rate = _ask_float("Platform subsidy rate (0-0.5)", session.subsidy_rate, 0.0, MAX_SUBSIDY_RATE)
    session.price_elasticity = _ask_float("Price elasticity coefficient (0-5)", session.price_elasticity, 0.0, 5.0)
    session.category_influence_factor = _ask_float("Category influence factor (0.5-1.5)",
                                                   session.category_influence_factor, 0.5, 1.5)
    print("Parameters updated.")
    if session.project is not None:
        _run_analysis(session)


def _action_break_even(session: Session) -> None:
    if session.project is None:
        print("No project loaded.")
        return
    if session.analysis is None and not _run_analysis(session):
        return
    assert session.analysis is not None
    curve = build_break_even_curve(session.project, session.analysis)
    print("\n==== Break-even points ====")
    print(f"  Base break-even: {session.analysis['break_even_daily_orders']:.1f} orders/day"
          if math.isfinite(session.analysis["break_even_daily_orders"]) else "  Base break-even: not reachable")
    for label, point in curve["break_even_points"].items():
        text = "not reached in plotted range" if point is None else f"{point[0]:.1f} orders/day"
        print(f"  {label:<12}: {text}")
    sensitivity = perform_sensitivity_analysis(session.project, session.analysis)
    session.analysis.update(sensitivity)
    print("\n==== Sensitivity ranking (net profit change when factor +10%) ====")
    for rank, (name, delta) in enumerate(sensitivity["sensitivity_analysis"], start=1):
        print(f"  {rank:>2}. {name:<24} {delta:+,.2f} CNY/month")
    print("\n==== Suggestions ====")
    for suggestion in sensitivity["suggestions"]:
        print(f"  - {suggestion}")


def _action_export(session: Session) -> None:
    if session.project is None:
        print("No project loaded.")
        return
    if session.analysis is None and not _run_analysis(session):
        return
    assert session.analysis is not None
    path = generate_md_report(session.project, session.analysis)
    print(f"Report written to {path}")
    print(f"Chart saved in {EVALUATION_DIR}")


# ------------------------------------------------------------------ main loop

def main() -> int:
    session = Session()
    actions = {
        "1": lambda: _action_create(session),
        "2": lambda: _action_load(session),
        "3": lambda: _action_save(session),
        "4": _action_list,
        "5": lambda: _action_import(session),
        "6": lambda: _action_validate(session),
        "7": lambda: _action_categories(session),
        "8": lambda: _action_forecast(session),
        "9": lambda: _action_adjust(session),
        "10": lambda: _action_break_even(session),
        "11": lambda: _action_export(session),
    }
    try:
        while True:
            print(MENU)
            choice = _input("Select an option: ")
            if choice in ("0", "q", "exit"):
                print("Goodbye.")
                return 0
            action = actions.get(choice)
            if action is None:
                print("Unknown option.")
                continue
            try:
                action()
            except (ValueError, OSError) as exc:
                print(f"Operation failed: {exc}")
    except (EOFError, KeyboardInterrupt):
        print("\nExiting.")
        return 0
