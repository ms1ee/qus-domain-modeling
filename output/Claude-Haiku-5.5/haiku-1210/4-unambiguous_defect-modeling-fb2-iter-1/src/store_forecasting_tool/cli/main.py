"""Interactive command-line interface for the store planning tool."""

from __future__ import annotations

from typing import Any, Dict, Optional, Tuple

from ..analysis.cost_analyzer import (
    analyze_costs_and_profits,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import predict_daily_orders
from ..core import csv_importer, project_storage
from ..core.project_models import ADJUSTABLE_FIELDS, Project
from ..core.validation import check_parameter, validate_project
from .report_generator import EVALUATION_DIR, generate_md_report

MENU = """
==== Satellite Store Business Planning & Forecasting ====
 1. Create new project
 2. Load project
 3. Save current project
 4. Import projects from CSV
 5. Adjust forecast parameters
 6. Run order forecast & cost analysis
 7. Show break-even & sensitivity
 8. Export feasibility report (Markdown)
 9. Validate current project
 0. Exit
"""

NUMERIC_PROMPTS: Tuple[Tuple[str, str, float], ...] = (
    ("longitude", "Longitude", 0.0),
    ("latitude", "Latitude", 0.0),
    ("avg_item_price", "Average item price", 30.0),
    ("daily_customers", "Daily customer exposure (passers-by per day)", 600.0),
    ("conversion_rate", "In-store conversion rate (0-1)", 0.35),
    ("ingredient_cost_ratio", "Ingredient cost ratio (0-1 of price)", 0.30),
    ("packaging_cost_ratio", "Packaging cost ratio (0-1 of price)", 0.05),
    ("monthly_rent", "Monthly rent", 25000.0),
    ("monthly_labor_cost", "Monthly core labor cost", 30000.0),
    ("monthly_marketing_cost", "Monthly marketing cost", 5000.0),
    ("commission_rate", "Commission rate (0-1 of sales)", 0.05),
    ("platform_fee_rate", "Platform fee rate (0-1 of sales)", 0.15),
    ("initial_investment", "Initial investment", 300000.0),
)

ADJUSTABLE_PROMPTS: Tuple[Tuple[str, str], ...] = (
    ("platform_subsidy_rate", "Platform subsidy rate (0-1, default 0.05)"),
    ("price_elasticity_coefficient", "Price elasticity coefficient (default 1.5)"),
    ("category_influence_factor", "Category influence factor (default 1.0)"),
)


class Session:
    """Holds the currently selected project."""

    def __init__(self) -> None:
        self.project: Optional[Project] = None


def _ask(prompt: str, default: Optional[str] = None) -> str:
    suffix = f" [{default}]" if default not in (None, "") else ""
    raw = input(f"{prompt}{suffix}: ").strip()
    if not raw and default is not None:
        return default
    return raw


def _ask_number(attribute: str, prompt: str, default: float) -> float:
    """Ask for a number until it is parseable and passes the range check."""
    while True:
        raw = _ask(prompt, f"{default:g}")
        try:
            value = float(raw)
        except ValueError:
            print("  Please enter a number.")
            continue
        message = check_parameter(attribute, value)
        if message:
            print(f"  {message}")
            continue
        return value


def _ask_categories() -> Dict[str, float]:
    while True:
        raw = _ask("Category composition (e.g. Rice:0.5,Drinks:0.3,Snacks:0.2)", "Main dishes:1.0")
        categories: Dict[str, float] = {}
        try:
            for chunk in raw.split(","):
                name, ratio = chunk.split(":", 1)
                categories[name.strip()] = float(ratio)
        except ValueError:
            print("  Use the format name:ratio,name:ratio")
            continue
        total = sum(categories.values())
        if abs(total - 1.0) > 0.01:
            print(f"  Proportions sum to {total:.2f}; they should sum to 1.0. Please re-enter.")
            continue
        return categories


def _print_messages(messages: list) -> None:
    if not messages:
        print("No validation issues found.")
    for message in messages:
        print(f"  ! {message}")


def _create_project() -> Project:
    name = _ask("Store name")
    while not name:
        print("  Store name is required.")
        name = _ask("Store name")
    city = _ask("City", "")
    area = _ask("Region / area", "")
    circle_type = _ask("Business district type (Commercial, Office, University, Residential, Tourist, Transport)", "Commercial")
    categories = _ask_categories()
    values = {attribute: _ask_number(attribute, prompt, default) for attribute, prompt, default in NUMERIC_PROMPTS}
    project = Project(
        name=name,
        city=city,
        area=area,
        business_circle_type=circle_type,
        categories=categories,
        **values,
    )
    _print_messages(validate_project(project))
    return project


def _run_analysis(project: Project) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    prediction = predict_daily_orders(project)
    results = analyze_costs_and_profits(project, prediction)
    return prediction, results


def _print_kpis(prediction: Dict[str, Any], results: Dict[str, Any]) -> None:
    payback = results["payback_period_months"]
    payback_text = "never (does not pay back)" if payback == float("inf") else f"{payback:.1f} months"
    print("\n--- Key performance indicators ---")
    print(f"Average daily orders : {results['predicted_daily_orders']:.1f}")
    print(f"Customer unit price  : {results['avg_item_price']:.2f}")
    print(f"Gross profit margin  : {results['gross_profit_margin']:.2%}")
    print(f"Monthly net profit   : {results['net_profit']:,.2f}")
    print(f"Payback period       : {payback_text}")
    print("--- Volume fluctuation curves ---")
    for curve in prediction["volume_fluctuation_curves"]:
        print(f"{curve['periodType']:<8}: {curve['averageDailyOrders']:.1f} orders/day")


def _require_project(session: Session) -> Optional[Project]:
    if session.project is None:
        print("No project selected. Create, load or import a project first.")
    return session.project


def _option_create(session: Session) -> None:
    session.project = _create_project()
    print(f"Project '{session.project.name}' created (not yet saved).")


def _option_load(session: Session) -> None:
    files = project_storage.list_projects()
    if not files:
        print(f"No project files found in {project_storage.PROJECTS_DIR}")
        return
    for index, path in enumerate(files, start=1):
        print(f"  {index}. {path.name}")
    choice = _ask("Enter number or file name")
    if choice.isdigit() and 1 <= int(choice) <= len(files):
        target = files[int(choice) - 1]
    else:
        target = choice
    session.project = project_storage.load_project(target)
    print(f"Loaded project '{session.project.name}' from {session.project.file_path}")


def _option_save(session: Session) -> None:
    project = _require_project(session)
    if project is None:
        return
    path = project_storage.save_project(project)
    print(f"Saved to {path}")


def _option_import(session: Session) -> None:
    path = _ask("CSV path", str(csv_importer.TEMPLATE_PATH))
    result = csv_importer.import_projects_from_csv(path)
    print(f"Import status: {result.status}; projects: {len(result.projects)}; errors: {len(result.errors)}")
    for error in result.errors:
        print(f"  ! {error}")
    if not result.projects:
        return
    for project in result.projects:
        project_storage.save_project(project)
    session.project = result.projects[0]
    print(f"Saved imported projects to {project_storage.PROJECTS_DIR}; current project: {session.project.name}")


def _option_adjust(session: Session) -> None:
    project = _require_project(session)
    if project is None:
        return
    for attribute, prompt in ADJUSTABLE_PROMPTS:
        current = float(getattr(project, attribute))
        value = _ask_number(attribute, prompt, current)
        setattr(project, attribute, value)
    _print_messages(validate_project(project))
    print("Forecast parameters updated.")


def _option_analyze(session: Session) -> Optional[Tuple[Dict[str, Any], Dict[str, Any]]]:
    project = _require_project(session)
    if project is None:
        return None
    prediction, results = _run_analysis(project)
    _print_kpis(prediction, results)
    return prediction, results


def _option_break_even(session: Session) -> None:
    project = _require_project(session)
    if project is None:
        return
    prediction, results = _run_analysis(project)
    sensitivity = perform_sensitivity_analysis(project, results)
    results.update(sensitivity)
    print("\n--- Break-even analysis ---")
    print(f"Break-even daily orders (base): {results['break_even_daily_orders']:.1f}"
          if results["break_even_daily_orders"] != float("inf")
          else "Break-even daily orders (base): N/A")
    for scenario in results["break_even_scenarios"]:
        value = scenario["break_even_daily_orders"]
        text = f"{value:.1f}" if value != float("inf") else "N/A"
        print(f"  {scenario['scenario_name']:<28} {text:>8} orders/day")
    print("\n--- Sensitivity ranking (monthly net profit swing for +/-10%) ---")
    for rank, (factor, impact) in enumerate(results["sensitivity_analysis"], start=1):
        print(f"  {rank:>2}. {factor:<28} {impact:,.2f}")
    print("\n--- Improvement suggestions ---")
    for index, suggestion in enumerate(results["suggestions"], start=1):
        print(f"  {index}. {suggestion}")


def _option_export(session: Session) -> None:
    project = _require_project(session)
    if project is None:
        return
    _, results = _run_analysis(project)
    path = generate_md_report(project, results)
    print(f"Feasibility report written to {path}")
    print(f"Charts directory: {EVALUATION_DIR}")


def _option_validate(session: Session) -> None:
    project = _require_project(session)
    if project is None:
        return
    _print_messages(validate_project(project))


def main(argv: Optional[list] = None) -> int:
    """Run the interactive menu loop. Returns the process exit code."""
    session = Session()
    handlers = {
        "1": _option_create,
        "2": _option_load,
        "3": _option_save,
        "4": _option_import,
        "5": _option_adjust,
        "6": _option_analyze,
        "7": _option_break_even,
        "8": _option_export,
        "9": _option_validate,
    }
    while True:
        print(MENU)
        try:
            choice = input("Select option: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        if choice == "0":
            print("Goodbye.")
            return 0
        handler = handlers.get(choice)
        if handler is None:
            print("Unknown option.")
            continue
        try:
            handler(session)
        except (ValueError, KeyError, OSError) as exc:
            print(f"Error: {exc}")
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
