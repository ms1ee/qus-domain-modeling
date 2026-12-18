"""Interactive command-line interface."""

from __future__ import annotations

import math
from typing import Optional

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import SIMULATION_PARAMS, predict_daily_orders
from ..core.csv_importer import TEMPLATE_PATH, import_projects_from_csv
from ..core.project_models import (
    PROJECTS_DIR,
    Project,
    list_projects,
    load_project,
    save_project,
)
from ..core.validation import validate_project, validate_value
from .report_generator import EVALUATION_DIR, generate_md_report

MENU = """
========== Satellite Store Planning & Forecasting ==========
 1. Create new project
 2. Load project
 3. Save current project
 4. Import projects from CSV (template: src/data/template.csv)
 5. Validate current project
 6. Adjust simulation parameters (subsidy / elasticity / category factor)
 7. Edit category composition
 8. Run forecast and analysis
 9. Show key performance indicators
10. Export feasibility report (Markdown)
 0. Exit
"""


class Session:
    """Holds the current project and the latest analysis outputs."""

    def __init__(self) -> None:
        self.project: Optional[Project] = None
        self.prediction: Optional[dict] = None
        self.results: Optional[dict] = None


def _ask_text(label: str, default: Optional[str] = None) -> str:
    while True:
        suffix = f" [{default}]" if default else ""
        raw = input(f"{label}{suffix}: ").strip()
        if not raw and default is not None:
            return default
        if raw:
            return raw
        print("A value is required.")


def _ask_metric(label: str, metric: str, default: Optional[float] = None) -> float:
    while True:
        suffix = f" [{default:g}]" if default is not None else ""
        raw = input(f"{label}{suffix}: ").strip()
        if not raw and default is not None:
            return float(default)
        try:
            value = float(raw)
        except ValueError:
            print("Please enter a number.")
            continue
        message = validate_value(metric, value)
        if message:
            print(f"Invalid: {message}")
            continue
        return value


def _ask_number(label: str, default: float, low: float, high: float) -> float:
    while True:
        raw = input(f"{label} [{default:g}] (range {low:g}-{high:g}): ").strip()
        if not raw:
            return default
        try:
            value = float(raw)
        except ValueError:
            print("Please enter a number.")
            continue
        if low <= value <= high:
            return value
        print(f"Value must be between {low:g} and {high:g}.")


def _ask_categories(default: Optional[dict] = None) -> dict[str, float]:
    print("Enter category proportions as name:ratio pairs separated by commas,")
    print("e.g. main:0.5,drink:0.3,dessert:0.2 (ratios must sum to 1).")
    default_text = ",".join(f"{k}:{v:g}" for k, v in default.items()) if default else ""
    while True:
        raw = input(f"Categories [{default_text}]: ").strip() or default_text
        try:
            categories: dict[str, float] = {}
            for part in raw.split(","):
                key, value = part.split(":", 1)
                categories[key.strip()] = float(value)
            if not categories:
                raise ValueError("no categories")
            total = sum(categories.values())
            if abs(total - 1.0) > 0.01:
                print(f"Proportions must sum to 1 (current sum {total:.3f}).")
                continue
            return categories
        except ValueError:
            print("Invalid format. Use name:ratio,name:ratio.")


def create_project_interactive() -> Project:
    print("\n-- New project --")
    name = _ask_text("Project / store name")
    city = _ask_text("City")
    area = _ask_text("Region (area)")
    circle = _ask_text("Business district type (e.g. core, mall, office, residential)")
    longitude = _ask_metric("Longitude", "longitude")
    latitude = _ask_metric("Latitude", "latitude")
    categories = _ask_categories()
    avg_price = _ask_metric("Average item price", "avg_item_price", 25.0)
    daily_customers = _ask_metric("Passing customers per day", "daily_customers", 800.0)
    conversion = _ask_metric("Order conversion rate (0-1)", "conversion_rate", 0.25)
    ingredient = _ask_metric("Ingredient cost ratio (0-1)", "ingredient_cost_ratio", 0.32)
    packaging = _ask_metric("Packaging cost ratio (0-1)", "packaging_cost_ratio", 0.04)
    rent = _ask_metric("Monthly rent", "monthly_rent", 30000.0)
    labor = _ask_metric("Monthly labor cost", "monthly_labor_cost", 60000.0)
    marketing = _ask_metric("Monthly marketing cost", "monthly_marketing_cost", 5000.0)
    commission = _ask_metric("Commission rate (0-1)", "commission_rate", 0.03)
    platform_fee = _ask_metric("Platform fee rate (0-1)", "platform_fee_rate", 0.06)
    investment = _ask_metric("Initial investment", "initial_investment", 800000.0)
    return Project(
        name=name, city=city, area=area, business_circle_type=circle,
        longitude=longitude, latitude=latitude, categories=categories,
        avg_item_price=avg_price, daily_customers=daily_customers,
        conversion_rate=conversion, ingredient_cost_ratio=ingredient,
        packaging_cost_ratio=packaging, monthly_rent=rent,
        monthly_labor_cost=labor, monthly_marketing_cost=marketing,
        commission_rate=commission, platform_fee_rate=platform_fee,
        initial_investment=investment,
    )


def _print_validation(project: Project) -> bool:
    report = validate_project(project)
    for message in report["errors"]:
        print(f"[ERROR] {message}")
    for message in report["warnings"]:
        print(f"[WARN]  {message}")
    for message in report["benchmark_notes"]:
        print(f"[BENCH] {message}")
    if not report["errors"] and not report["warnings"] and not report["benchmark_notes"]:
        print("Validation passed with no issues.")
    return not report["errors"]


def load_project_interactive(session: Session) -> None:
    names = list_projects()
    if names:
        print("Saved projects: " + ", ".join(names))
    else:
        print(f"No saved projects in {PROJECTS_DIR}")
    target = _ask_text("Project name or file path")
    try:
        session.project = load_project(target)
        session.prediction = session.results = None
        print(f"Loaded project '{session.project.name}'.")
    except (OSError, ValueError) as exc:
        print(f"Failed to load project: {exc}")


def save_project_interactive(session: Session) -> None:
    if session.project is None:
        print("No project to save.")
        return
    path = save_project(session.project)
    print(f"Saved to {path}")


def import_csv_interactive(session: Session) -> None:
    path = _ask_text("CSV file path", str(TEMPLATE_PATH))
    try:
        projects, errors = import_projects_from_csv(path)
    except (OSError, ValueError) as exc:
        print(f"Import failed: {exc}")
        return
    for message in errors:
        print(f"[REJECTED] {message}")
    for project in projects:
        save_project(project)
    print(f"Imported {len(projects)} project(s); {len(errors)} row(s) rejected.")
    if projects and session.project is None:
        session.project = projects[0]
        session.prediction = session.results = None
        print(f"Current project set to '{projects[0].name}'.")


def adjust_parameters(session: Session) -> None:
    print("\n-- Simulation parameters --")
    SIMULATION_PARAMS["subsidy_rate"] = _ask_number(
        "Platform subsidy rate", SIMULATION_PARAMS["subsidy_rate"], 0.0, 0.5)
    SIMULATION_PARAMS["price_elasticity"] = _ask_number(
        "Price elasticity coefficient", SIMULATION_PARAMS["price_elasticity"], 0.0, 5.0)
    SIMULATION_PARAMS["category_influence_factor"] = _ask_number(
        "Category influence factor", SIMULATION_PARAMS["category_influence_factor"], 0.0, 3.0)
    print("Parameters updated.")
    if session.project is not None and session.results is not None:
        run_analysis(session)


def edit_categories(session: Session) -> None:
    if session.project is None:
        print("Load or create a project first.")
        return
    session.project.categories = _ask_categories(session.project.categories)
    session.prediction = session.results = None
    print("Category composition updated. Run the analysis again to refresh results.")


def run_analysis(session: Session) -> None:
    if session.project is None:
        print("Load or create a project first.")
        return
    if not _print_validation(session.project):
        print("Fix the errors above before running the analysis.")
        return
    session.prediction = predict_daily_orders(session.project)
    session.results = analyze_costs_and_profits(session.project, session.prediction)
    session.results.update(perform_sensitivity_analysis(session.project, session.results))
    print("Analysis complete.")
    show_kpis(session)


def show_kpis(session: Session) -> None:
    if session.results is None:
        print("No analysis results yet. Run the analysis first.")
        return
    r = session.results
    payback = r["payback_period_months"]
    payback_text = "never pays back" if math.isinf(payback) else f"{payback:.1f} months"
    print("\n-- Key performance indicators --")
    print(f"Average daily order volume : {r['predicted_daily_orders']:.2f}")
    print(f"Customer unit price        : {r['avg_item_price']:.2f} (list {r['list_price']:.2f})")
    print(f"Gross profit margin        : {r['gross_profit_margin']:.2%}")
    print(f"Monthly net profit         : {r['net_profit']:,.2f}")
    print(f"Payback period             : {payback_text}")
    be = r["break_even_orders_per_day"]
    print(f"Break-even order volume    : {'not reachable' if math.isinf(be) else f'{be:.1f}/day'}")
    curve = r.get("fluctuation_curve", {})
    if curve:
        print(f"Fluctuation (weekday/weekend/holiday): "
              f"{curve['weekday']:.2f} / {curve['weekend']:.2f} / {curve['holiday']:.2f}")
    print("Sensitivity ranking:")
    for rank, (factor, impact) in enumerate(r.get("sensitivity_analysis", []), start=1):
        print(f"  {rank}. {factor}: {impact:,.2f}")
    print("Suggestions:")
    for suggestion in r.get("suggestions", []):
        print(f"  - {suggestion}")


def export_report(session: Session) -> None:
    if session.project is None:
        print("Load or create a project first.")
        return
    if session.results is None:
        run_analysis(session)
        if session.results is None:
            return
    path = generate_md_report(session.project, session.results)
    print(f"Feasibility report written to {path}")
    print(f"Break-even chart written to {EVALUATION_DIR}")


def main(argv: Optional[list[str]] = None) -> int:
    session = Session()
    actions = {
        "1": lambda: _set_project(session, create_project_interactive()),
        "2": lambda: load_project_interactive(session),
        "3": lambda: save_project_interactive(session),
        "4": lambda: import_csv_interactive(session),
        "5": lambda: _print_validation(session.project) if session.project else print("No project loaded."),
        "6": lambda: adjust_parameters(session),
        "7": lambda: edit_categories(session),
        "8": lambda: run_analysis(session),
        "9": lambda: show_kpis(session),
        "10": lambda: export_report(session),
    }
    try:
        while True:
            print(MENU)
            choice = input("Select an option: ").strip()
            if choice in ("0", "q", "exit"):
                print("Goodbye.")
                return 0
            action = actions.get(choice)
            if action is None:
                print("Unknown option.")
                continue
            try:
                action()
            except (OSError, ValueError, KeyError) as exc:
                print(f"Error: {exc}")
    except (EOFError, KeyboardInterrupt):
        print("\nExiting.")
        return 0


def _set_project(session: Session, project: Project) -> None:
    session.project = project
    session.prediction = session.results = None
    print(f"Project '{project.name}' is now active.")
    if input("Save this project now? [y/N]: ").strip().lower() == "y":
        print(f"Saved to {save_project(project)}")
