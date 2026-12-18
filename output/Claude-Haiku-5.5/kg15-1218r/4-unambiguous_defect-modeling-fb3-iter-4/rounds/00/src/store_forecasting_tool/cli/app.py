"""Interactive command-line interface for the store planning system."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Optional

from ..analysis.cost_analyzer import (
    BREAK_EVEN_UNREACHABLE,
    NEVER_PAYS_BACK_MONTHS,
    analyze_costs_and_profits,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import predict_daily_orders
from ..core.benchmarks import BENCHMARKS
from ..core.csv_importer import TEMPLATE_PATH, import_projects_from_csv, read_template_columns
from ..core.project_models import Project
from ..core.project_store import (
    PROJECTS_DIR,
    list_project_files,
    load_project,
    resolve_project_path,
    save_project,
)
from .report_generator import generate_md_report

MENU = """
========== Store Business Planning Menu ==========
 1) Create new project
 2) Load project (JSON)
 3) Save current project (JSON)
 4) Import projects from CSV
 5) Adjust forecast parameters
 6) Validate current project
 7) Run analysis and show KPIs
 8) Export feasibility report (Markdown)
 0) Exit
"""


class _ExitRequested(Exception):
    """Raised when input stream ends or the user chooses to quit."""


@dataclass
class _Session:
    project: Optional[Project] = None
    results: Optional[Dict[str, Any]] = None


def _input(prompt: str) -> str:
    try:
        return input(prompt).strip()
    except EOFError as exc:
        raise _ExitRequested() from exc


def _parse_number(text: str) -> float:
    value_text = text.strip()
    if value_text.endswith("%"):
        return float(value_text[:-1]) / 100.0
    return float(value_text)


def _ask_float(prompt: str, default: Optional[float] = None, low: Optional[float] = None,
               high: Optional[float] = None, ratio: bool = False) -> float:
    """Prompt for a number with optional default and range check.

    For ratio prompts, values such as 35 (meaning 35%) are accepted and converted to 0.35.
    """
    suffix = f" [{default}]" if default is not None else ""
    while True:
        raw = _input(f"{prompt}{suffix}: ")
        if raw == "" and default is not None:
            return float(default)
        try:
            value = _parse_number(raw)
        except ValueError:
            print("Please enter a valid number.")
            continue
        if ratio and 1.0 < value <= 100.0 and not raw.endswith("%"):
            value = value / 100.0
            print(f"  interpreted as {value:.4f}")
        if low is not None and value < low:
            print(f"Value must be at least {low}.")
            continue
        if high is not None and value > high:
            print(f"Value must be at most {high}.")
            continue
        return value


def _ask_text(prompt: str, default: str = "", required: bool = False) -> str:
    while True:
        suffix = f" [{default}]" if default else ""
        raw = _input(f"{prompt}{suffix}: ")
        if raw == "":
            raw = default
        if required and not raw:
            print("This field is required.")
            continue
        return raw


def _ask_categories() -> Dict[str, float]:
    print("Enter product categories and their proportions (leave name blank to finish).")
    categories: Dict[str, float] = {}
    while True:
        name = _input("Category name: ")
        if not name:
            break
        if name in categories:
            print("Category already entered.")
            continue
        categories[name] = _ask_float("  Proportion (0-1 or %)", low=0.0, high=1.0, ratio=True)
    if not categories:
        print("No categories entered; using default structure.")
        categories = {"Main dishes": 0.5, "Sides": 0.2, "Drinks": 0.2, "Desserts": 0.1}
    total = sum(categories.values())
    if abs(total - 1.0) > 0.01:
        print(f"Warning: proportions sum to {total:.2f}; validation will flag this.")
    return categories


def create_project_interactive() -> Project:
    """Collect all input parameters from the user and build a Project."""
    print("\n-- New project --")
    name = _ask_text("Store name", required=True)
    city = _ask_text("City", "Shanghai")
    area = _ask_text("Region / area", "Central")
    circle = _ask_text("Business district type (core commercial / transit hub / mall / office / school / community)",
                       "core commercial")
    longitude = _ask_float("Longitude", 121.47, -180.0, 180.0)
    latitude = _ask_float("Latitude", 31.23, -90.0, 90.0)
    categories = _ask_categories()
    avg_price = _ask_float("Average item price (CNY)", 28.0, 0.01, 1000.0)
    daily_customers = _ask_float("Daily customer exposure (people)", 400.0, 0.0)
    conversion = _ask_float("In-store conversion rate (0-1 or %)", 0.55, 0.0, 1.0, ratio=True)
    ingredient = _ask_float("Ingredient cost ratio (0-1 or %)", 0.30, 0.0, 1.0, ratio=True)
    packaging = _ask_float("Packaging cost ratio (0-1 or %)", 0.02, 0.0, 0.5, ratio=True)
    rent = _ask_float("Monthly rent (CNY)", 30000.0, 0.0)
    labor = _ask_float("Monthly core labour cost (CNY)", 60000.0, 0.0)
    marketing = _ask_float("Monthly marketing cost (CNY)", 8000.0, 0.0)
    commission = _ask_float("Commission rate (0-1 or %)", 0.03, 0.0, 0.5, ratio=True)
    platform_fee = _ask_float("Platform fee rate (0-1 or %)", 0.06, 0.0, 0.5, ratio=True)
    investment = _ask_float("Initial investment (CNY)", 800000.0, 0.0)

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
    print(f"Project '{name}' created.")
    _print_validation(project)
    return project


def _print_validation(project: Project) -> None:
    messages = project.validate()
    if not messages:
        print("Validation passed: all inputs are within range and consistent.")
        return
    print("Validation messages:")
    for message in messages:
        print(f"  - {message}")


def _action_load(session: _Session) -> None:
    files = list_project_files()
    if files:
        print(f"Project files in {PROJECTS_DIR}:")
        for path in files:
            print(f"  {path.name}")
    else:
        print("No project files found yet.")
    text = _ask_text("Project file name or path", required=True)
    try:
        project = load_project(resolve_project_path(text))
    except (FileNotFoundError, ValueError, KeyError) as exc:
        print(f"Could not load project: {exc}")
        return
    session.project = project
    session.results = None
    print(f"Loaded project '{project.name}'.")


def _action_save(session: _Session) -> None:
    path = save_project(session.project)
    print(f"Project saved to {path}")


def _action_import(session: _Session) -> None:
    text = _ask_text("CSV file path", str(TEMPLATE_PATH))
    try:
        columns = read_template_columns(TEMPLATE_PATH)
        print(f"Template columns: {', '.join(columns)}")
    except (FileNotFoundError, OSError):
        pass
    try:
        projects = import_projects_from_csv(text)
    except (FileNotFoundError, ValueError) as exc:
        print(f"Import failed: {exc}")
        return
    for project in projects:
        path = save_project(project)
        print(f"  imported '{project.name}' -> {path.name}")
    print(f"Imported {len(projects)} record(s).")
    if projects and session.project is None:
        session.project = projects[0]
        session.results = None
        print(f"Current project set to '{projects[0].name}'.")


def _action_adjust(session: _Session) -> None:
    project = session.project
    print("Current forecast parameters:")
    print(f"  platform subsidy rate   = {project.platform_subsidy_rate}")
    print(f"  price elasticity        = {project.price_elasticity}")
    print(f"  category influence      = {project.category_influence_factor}")
    print(f"  holiday multiplier      = {project.holiday_multiplier}")
    project.platform_subsidy_rate = _ask_float("Platform subsidy rate (0-0.5 or %)",
                                               project.platform_subsidy_rate, 0.0, 0.5, ratio=True)
    project.price_elasticity = _ask_float("Price elasticity coefficient", project.price_elasticity, 0.0, 5.0)
    project.category_influence_factor = _ask_float("Category influence factor", project.category_influence_factor,
                                                   0.1, 3.0)
    project.holiday_multiplier = _ask_float("Holiday volume multiplier", project.holiday_multiplier, 1.0, 3.0)
    session.results = None
    print("Parameters updated.")


def _run_full_analysis(project: Project) -> Dict[str, Any]:
    prediction = predict_daily_orders(project)
    results = analyze_costs_and_profits(project, prediction)
    results.update(perform_sensitivity_analysis(project, results))
    return results


def _print_results(project: Project, results: Dict[str, Any]) -> None:
    payback = results["payback_period_months"]
    payback_text = "not reached" if payback >= NEVER_PAYS_BACK_MONTHS else f"{payback:.2f} months"
    break_even = results["break_even_daily_orders"]
    break_even_text = "unreachable" if break_even >= BREAK_EVEN_UNREACHABLE else f"{break_even:.2f} orders/day"
    print(f"\n-- KPIs for '{project.name}' --")
    print(f"  Average daily order volume : {results['predicted_daily_orders']:.2f} orders/day")
    print(f"  Customer unit price        : {results['avg_item_price']:.2f} CNY")
    print(f"  Gross profit margin        : {results['gross_profit_margin']:.2f}% "
          f"(benchmark >= {BENCHMARKS['gross_profit_margin'].value:.0f}%)")
    print(f"  Net profit                 : {results['net_profit']:,.2f} CNY / month")
    print(f"  Payback period             : {payback_text} "
          f"(benchmark <= {BENCHMARKS['payback_period_months'].value:.0f} months)")
    print(f"  Break-even volume          : {break_even_text}")
    print("\nSensitivity ranking:")
    for rank, (name, score) in enumerate(results["sensitivity_analysis"], start=1):
        print(f"  {rank:2d}. {name:<28} {score:.4f}")
    print("\nImprovement suggestions:")
    for index, suggestion in enumerate(results["suggestions"], start=1):
        print(f"  {index}. {suggestion}")


def _action_analysis(session: _Session) -> None:
    session.results = _run_full_analysis(session.project)
    _print_results(session.project, session.results)


def _action_export(session: _Session) -> None:
    if session.results is None:
        session.results = _run_full_analysis(session.project)
    path = generate_md_report(session.project, session.results)
    print(f"Feasibility report written to {path}")


def main(argv=None) -> int:
    """Run the interactive command-line loop. Returns a process exit code."""
    session = _Session()
    print("Satellite Store Business Planning and Forecasting System")
    try:
        while True:
            print(MENU)
            choice = _input("Select an option: ")
            if choice == "0":
                break
            if choice == "1":
                session.project = create_project_interactive()
                session.results = None
            elif choice == "2":
                _action_load(session)
            elif choice == "4":
                _action_import(session)
            elif choice in ("3", "5", "6", "7", "8"):
                if session.project is None:
                    print("Create, load or import a project first.")
                    continue
                if choice == "3":
                    _action_save(session)
                elif choice == "5":
                    _action_adjust(session)
                elif choice == "6":
                    _print_validation(session.project)
                elif choice == "7":
                    _action_analysis(session)
                elif choice == "8":
                    _action_export(session)
            else:
                print("Unknown option.")
    except _ExitRequested:
        pass
    except KeyboardInterrupt:
        print()
    print("Goodbye.")
    return 0
