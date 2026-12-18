"""Interactive command-line interface."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, List, Optional

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.csv_import import TEMPLATE_PATH, extract_key_metrics, import_projects_from_csv
from ..core.project_io import PROJECTS_DIR, list_projects, load_project, save_project
from ..core.project_models import (
    DEFAULT_CATEGORY_INFLUENCE_FACTOR,
    DEFAULT_PLATFORM_SUBSIDY_RATE,
    DEFAULT_PRICE_ELASTICITY,
    Project,
)
from ..core.validation import validate_project
from .report_generator import EVALUATION_DIR, generate_md_report

MENU_TEXT = """
========== Satellite Store Business Planning & Forecasting ==========
Current project: {current}
 1. Create a new project (interactive input)
 2. Load a project from JSON
 3. Save current project to JSON
 4. Bulk import projects from CSV
 5. Adjust operating variables (subsidy, elasticity, category influence)
 6. Show forecast and KPIs
 7. Run sensitivity analysis
 8. Export feasibility report (Markdown)
 9. List saved projects
 0. Exit
"""


@dataclass
class Session:
    project: Optional[Project] = None


# ----------------------------------------------------------------- input helpers
def _ask(prompt: str, default: Optional[object] = None) -> str:
    suffix = f" [{default}]" if default not in (None, "") else ""
    raw = input(f"{prompt}{suffix}: ").strip()
    if raw == "" and default is not None:
        return str(default)
    return raw


def _ask_nonempty(prompt: str) -> str:
    while True:
        raw = _ask(prompt)
        if raw:
            return raw
        print("This value is required.")


def _ask_float(prompt: str, low: float, high: float, default: Optional[float] = None) -> float:
    while True:
        raw = _ask(prompt, default)
        try:
            value = float(raw)
        except ValueError:
            print("Please enter a number.")
            continue
        if math.isnan(value) or value < low or value > high:
            print(f"Value must be between {low} and {high}.")
            continue
        return value


def _ask_yes_no(prompt: str, default: bool = False) -> bool:
    default_text = "y" if default else "n"
    while True:
        raw = _ask(f"{prompt} (y/n)", default_text).lower()
        if raw in ("y", "yes"):
            return True
        if raw in ("n", "no"):
            return False
        print("Please answer y or n.")


def _parse_categories(text: str) -> Dict[str, float]:
    result: Dict[str, float] = {}
    for part in text.replace("，", ",").split(","):
        part = part.strip()
        if not part:
            continue
        if ":" not in part:
            raise ValueError(f"Invalid category entry '{part}', use name:ratio")
        name, value = part.split(":", 1)
        ratio = float(value.strip().replace("%", ""))
        if value.strip().endswith("%") or ratio > 1:
            ratio /= 100.0
        result[name.strip()] = ratio
    if not result:
        raise ValueError("At least one category is required.")
    return result


def _ask_categories() -> Dict[str, float]:
    print("Enter category composition as name:ratio pairs, e.g. main:0.6,drink:0.3,snack:0.1")
    while True:
        try:
            return _parse_categories(_ask_nonempty("Categories"))
        except ValueError as exc:
            print(f"Invalid input: {exc}")


def _print_validation(errors: List[str], warnings: List[str]) -> None:
    for item in errors:
        print(f"[ERROR] {item}")
    for item in warnings:
        print(f"[WARNING] {item}")
    if not errors and not warnings:
        print("Validation passed with no warnings.")


def input_project_interactive() -> Optional[Project]:
    """Collect all project parameters from the user and validate them."""
    print("\n--- Enter project data ---")
    name = _ask_nonempty("Project name")
    city = _ask_nonempty("City")
    area = _ask("Region / district", "")
    circle = _ask(
        "Business district type (commercial/office/residential/school/transport/tourist/community)",
        "commercial",
    )
    longitude = _ask_float("Longitude", -180.0, 180.0)
    latitude = _ask_float("Latitude", -90.0, 90.0)
    categories = _ask_categories()
    avg_price = _ask_float("Average item price", 1.0, 500.0, 30.0)
    daily_customers = _ask_float("Base daily customers in trade area", 0.0, 100000.0, 500.0)
    conversion = _ask_float("In-store conversion rate (0-1)", 0.0, 1.0, 0.30)
    ingredient = _ask_float("Ingredient cost ratio (0-1)", 0.0, 1.0, 0.32)
    packaging = _ask_float("Packaging cost ratio (0-0.5)", 0.0, 0.5, 0.03)
    rent = _ask_float("Monthly rent", 0.0, 10_000_000.0, 15000.0)
    labor = _ask_float("Monthly core labour cost", 0.0, 10_000_000.0, 30000.0)
    marketing = _ask_float("Monthly marketing cost", 0.0, 10_000_000.0, 3000.0)
    commission = _ask_float("Commission rate (0-0.5)", 0.0, 0.5, 0.10)
    platform_fee = _ask_float("Platform fee rate (0-0.5)", 0.0, 0.5, 0.03)
    investment = _ask_float("Initial investment", 0.0, 100_000_000.0, 300000.0)
    subsidy = _ask_float(
        "Platform subsidy rate (0-0.5)", 0.0, 0.5, DEFAULT_PLATFORM_SUBSIDY_RATE
    )
    elasticity = _ask_float(
        "Price elasticity coefficient (0-5)", 0.0, 5.0, DEFAULT_PRICE_ELASTICITY
    )
    influence = _ask_float(
        "Category influence factor (0.1-3)", 0.1, 3.0, DEFAULT_CATEGORY_INFLUENCE_FACTOR
    )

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
        platform_subsidy_rate=subsidy,
        price_elasticity=elasticity,
        category_influence_factor=influence,
    )

    errors, warnings = validate_project(project)
    _print_validation(errors, warnings)
    if errors and not _ask_yes_no("Keep this project despite the errors?", False):
        return None
    return project


def _require_project(session: Session) -> Optional[Project]:
    if session.project is None:
        print("No current project. Create, load or import a project first.")
        return None
    return session.project


def _print_kpis(project: Project) -> Dict[str, object]:
    prediction = predict_daily_orders(project)
    analysis = analyze_costs_and_profits(project, prediction)
    print(f"\n--- Forecast and KPIs: {project.name} ---")
    print(f"Average daily orders      : {analysis['predicted_daily_orders']:,.1f}")
    print(f"Customer unit price       : {analysis['avg_item_price']:,.2f}")
    print(f"Gross profit margin       : {analysis['gross_profit_margin']:.2%}")
    print(f"Contribution margin       : {analysis['contribution_margin']:.2%}")
    print(f"Monthly net profit        : {analysis['net_profit']:,.2f}")
    payback = analysis["payback_period_months"]
    payback_text = "never" if not math.isfinite(payback) else f"{payback:.1f} months"
    print(f"Payback period            : {payback_text}")
    be = analysis["break_even_daily_orders"]
    be_text = "not reachable" if not math.isfinite(be) else f"{be:,.0f} orders/day"
    print(f"Break-even volume         : {be_text}")
    print("\nFluctuation by period (average daily orders):")
    for key, value in prediction["period_orders"].items():
        print(f"  {key:<8}: {value:,.1f}")
    print("Weekly fluctuation curve:")
    for item in prediction["fluctuation_curve"]:
        print(f"  {item['day']} ({item['period']}): {item['orders']:,.2f}")
    return analysis


# ----------------------------------------------------------------- actions
def action_create(session: Session) -> None:
    project = input_project_interactive()
    if project is None:
        print("Project creation cancelled.")
        return
    session.project = project
    print(f"Project '{project.name}' is now the current project.")
    if _ask_yes_no("Save this project to JSON now?", True):
        print(f"Saved to {save_project(project)}")


def action_load(session: Session) -> None:
    names = list_projects()
    if names:
        print("Saved projects: " + ", ".join(names))
    else:
        print(f"No saved projects in {PROJECTS_DIR}")
    name = _ask_nonempty("Project name or JSON file path")
    session.project = load_project(name)
    print(f"Loaded project '{session.project.name}'.")


def action_save(session: Session) -> None:
    project = _require_project(session)
    if project is None:
        return
    print(f"Saved to {save_project(project)}")


def action_import(session: Session) -> None:
    path = _ask("CSV file path", str(TEMPLATE_PATH))
    projects = import_projects_from_csv(path)
    if not projects:
        print("No project rows found in the CSV file.")
        return
    print(f"Imported {len(projects)} project(s):")
    for index, project in enumerate(projects, start=1):
        metrics = extract_key_metrics(project)
        print(
            f"  {index}. {project.name} | {project.city} {project.area} | "
            f"price {metrics['avg_item_price']:.2f} | customers {metrics['daily_customers']:.0f} | "
            f"conversion {metrics['conversion_rate']:.1%}"
        )
    if _ask_yes_no("Save all imported projects to JSON?", True):
        for project in projects:
            save_project(project)
        print(f"Saved {len(projects)} project file(s) to {PROJECTS_DIR}")
    choice = _ask("Select a project number to make current (blank to skip)", "")
    if choice:
        index = int(choice)
        if 1 <= index <= len(projects):
            session.project = projects[index - 1]
            print(f"Current project set to '{session.project.name}'.")
        else:
            print("Invalid project number.")


def action_adjust(session: Session) -> None:
    project = _require_project(session)
    if project is None:
        return
    subsidy = _ask_float(
        "Platform subsidy rate (0-0.5)", 0.0, 0.5, project.platform_subsidy_rate
    )
    elasticity = _ask_float(
        "Price elasticity coefficient (0-5)", 0.0, 5.0, project.price_elasticity
    )
    influence = _ask_float(
        "Category influence factor (0.1-3)", 0.1, 3.0, project.category_influence_factor
    )
    session.project = project.with_changes(
        platform_subsidy_rate=subsidy,
        price_elasticity=elasticity,
        category_influence_factor=influence,
    )
    print("Operating variables updated.")
    _print_kpis(session.project)


def action_kpis(session: Session) -> None:
    project = _require_project(session)
    if project is None:
        return
    _print_kpis(project)


def action_sensitivity(session: Session) -> None:
    project = _require_project(session)
    if project is None:
        return
    analysis = analyze_costs_and_profits(project, predict_daily_orders(project))
    result = perform_sensitivity_analysis(project, analysis)
    print(f"\n--- Sensitivity ranking (+10% change, monthly net profit impact) ---")
    for rank, (name, impact) in enumerate(result["sensitivity_analysis"], start=1):
        print(f"  {rank:>2}. {name:<26} {impact:+,.2f}")
    print("\nSuggestions:")
    for item in result["suggestions"]:
        print(f"  - {item}")


def action_export(session: Session) -> None:
    project = _require_project(session)
    if project is None:
        return
    analysis = analyze_costs_and_profits(project, predict_daily_orders(project))
    path = generate_md_report(project, analysis)
    print(f"Feasibility report written to {path}")
    print(f"Break-even chart written to {EVALUATION_DIR}")


def action_list(session: Session) -> None:
    names = list_projects()
    if not names:
        print(f"No saved projects in {PROJECTS_DIR}")
        return
    for name in names:
        print(f"  - {name}")


ACTIONS = {
    "1": action_create,
    "2": action_load,
    "3": action_save,
    "4": action_import,
    "5": action_adjust,
    "6": action_kpis,
    "7": action_sensitivity,
    "8": action_export,
    "9": action_list,
}


def main() -> int:
    """Run the interactive menu loop. Returns the process exit code."""
    session = Session()
    try:
        while True:
            current = session.project.name if session.project else "(none)"
            print(MENU_TEXT.format(current=current))
            choice = _ask("Select an option", "0")
            if choice == "0":
                print("Goodbye.")
                return 0
            handler = ACTIONS.get(choice)
            if handler is None:
                print("Unknown option, please try again.")
                continue
            try:
                handler(session)
            except (ValueError, OSError) as exc:
                print(f"Error: {exc}")
    except (EOFError, KeyboardInterrupt):
        print("\nExiting.")
        return 0
