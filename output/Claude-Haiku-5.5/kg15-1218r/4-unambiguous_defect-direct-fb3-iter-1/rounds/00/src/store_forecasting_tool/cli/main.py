"""Interactive command-line interface for the store forecasting system."""

from __future__ import annotations

import argparse
from dataclasses import replace
from typing import Any, Callable, Dict, Optional, Tuple

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.csv_importer import import_projects_from_csv, parse_category_text
from ..core.project_io import TEMPLATE_PATH, list_projects, load_project, save_project
from ..core.project_models import Project
from ..core.validators import validate_project
from .report_generator import generate_md_report

FIELD_PROMPTS = [
    ("name", "Project name", "Store_A", str),
    ("city", "City", "Shanghai", str),
    ("area", "Region / area", "Pudong", str),
    ("business_circle_type", "Business district type (commercial/office/residential/tourist/university)",
     "commercial", str),
    ("longitude", "Longitude", 121.5, float),
    ("latitude", "Latitude", 31.2, float),
    ("avg_item_price", "Average item price (CNY)", 35.0, float),
    ("daily_customers", "Daily passenger flow", 800, float),
    ("conversion_rate", "In-store conversion rate (0-1)", 0.3, float),
    ("ingredient_cost_ratio", "Ingredient cost ratio (0-1)", 0.3, float),
    ("packaging_cost_ratio", "Packaging cost ratio (0-1)", 0.05, float),
    ("monthly_rent", "Monthly rent (CNY)", 30000, float),
    ("monthly_labor_cost", "Monthly labor cost (CNY)", 60000, float),
    ("monthly_marketing_cost", "Monthly marketing cost (CNY)", 8000, float),
    ("commission_rate", "Commission rate (0-1)", 0.05, float),
    ("platform_fee_rate", "Platform fee rate (0-1)", 0.06, float),
    ("initial_investment", "Initial investment (CNY)", 500000, float),
    ("platform_subsidy_rate", "Platform subsidy rate (default 0.05)", 0.05, float),
    ("price_elasticity", "Price elasticity coefficient (default 1.5)", 1.5, float),
    ("category_influence_factor", "Category influence factor (default 1.0)", 1.0, float),
]

ADJUSTABLE: Dict[str, Tuple[str, Callable[[str], Any]]] = {
    "1": ("platform_subsidy_rate", float),
    "2": ("price_elasticity", float),
    "3": ("category_influence_factor", float),
    "4": ("avg_item_price", float),
    "5": ("conversion_rate", float),
    "6": ("daily_customers", float),
    "7": ("ingredient_cost_ratio", float),
    "8": ("monthly_rent", float),
}

MENU_TEXT = """
==== Satellite Store Business Planning and Forecasting ====
1. Create new project
2. Load project
3. Save current project
4. Bulk import projects from CSV
5. Adjust operating parameters
6. Run forecast and cost analysis
7. Export feasibility report (Markdown)
8. List saved projects
0. Exit
"""


def _ask(label: str, default: Any, cast: Callable[[str], Any]) -> Any:
    while True:
        raw = input(f"{label} [{default}]: ").strip()
        if raw == "":
            raw = str(default)
        try:
            return cast(raw)
        except ValueError:
            print(f"Invalid value '{raw}', please try again.")


def _ask_categories() -> Dict[str, float]:
    default_text = "Rice:0.4;Noodles:0.3;Drinks:0.3"
    while True:
        raw = input(f"Category composition, Name:ratio pairs separated by ';' [{default_text}]: ").strip()
        if raw == "":
            raw = default_text
        try:
            return parse_category_text(raw)
        except (ValueError, TypeError) as exc:
            print(f"Cannot parse categories: {exc}")


def _print_messages(errors: list, warnings: list) -> None:
    for message in errors:
        print(f"ERROR: {message}")
    for message in warnings:
        print(f"WARNING: {message}")


def _evaluate(project: Project) -> Tuple[dict, dict]:
    prediction = predict_daily_orders(project)
    analysis = analyze_costs_and_profits(project, prediction)
    sensitivity = perform_sensitivity_analysis(project, analysis)
    return prediction, {**analysis, **sensitivity}


def _print_kpis(prediction: dict, results: dict) -> None:
    from math import isinf

    payback = results["payback_period_months"]
    payback_text = "Never pays back" if isinf(payback) else f"{payback:.1f} months"
    be = results["break_even_daily_orders"]
    be_text = "Not reachable" if isinf(be) else f"{be:.1f}"
    print("\n---- Key performance indicators ----")
    print(f"Average daily orders        : {results['predicted_daily_orders']:.1f}")
    print(f"Customer unit price (sub.)  : {results['avg_item_price']:.2f}")
    print(f"Monthly revenue             : {results['monthly_revenue']:,.2f}")
    print(f"Gross profit margin         : {results['gross_profit_margin']:.2%}")
    print(f"Monthly net profit          : {results['net_profit']:,.2f}")
    print(f"Payback period              : {payback_text}")
    print(f"Break-even daily orders     : {be_text}")
    print("---- Order fluctuation (STL) ----")
    print(f"Weekday orders              : {prediction['weekday_orders']:.1f}")
    print(f"Weekend orders              : {prediction['weekend_orders']:.1f}")
    print(f"Holiday orders              : {prediction['holiday_orders']:.1f}")
    if results.get("suggestions"):
        print("---- Suggestions ----")
        for index, text in enumerate(results["suggestions"], start=1):
            print(f"{index}. {text}")


class _State:
    def __init__(self) -> None:
        self.project: Optional[Project] = None
        self.prediction: Optional[dict] = None
        self.results: Optional[dict] = None

    def set_project(self, project: Project) -> None:
        self.project = project
        self.prediction = None
        self.results = None


def _check_and_store(project: Project, state: _State) -> bool:
    errors, warnings = validate_project(project)
    _print_messages(errors, warnings)
    if errors:
        print("Project not stored; please correct the errors.")
        return False
    state.set_project(project)
    print(f"Project '{project.name}' is now the active project.")
    return True


def _require_project(state: _State) -> bool:
    if state.project is None:
        print("No active project. Create, load or import a project first.")
        return False
    return True


def _create_project(state: _State) -> None:
    data: Dict[str, Any] = {}
    for field_name, label, default, cast in FIELD_PROMPTS:
        data[field_name] = _ask(label, default, cast)
    data["categories"] = _ask_categories()
    project = Project(**data)
    _check_and_store(project, state)


def _load_project(state: _State) -> None:
    names = list_projects()
    print("Saved projects: " + (", ".join(names) if names else "(none)"))
    raw = input("Project name or JSON path: ").strip()
    if not raw:
        print("Cancelled.")
        return
    state.set_project(load_project(raw))
    print(f"Loaded project '{state.project.name}'.")


def _save_project(state: _State) -> None:
    if not _require_project(state):
        return
    errors, warnings = validate_project(state.project)
    _print_messages(errors, warnings)
    if errors:
        print("Project not saved; please correct the errors.")
        return
    path = save_project(state.project)
    print(f"Saved to {path}")


def _import_csv(path: str, state: _State) -> None:
    projects = import_projects_from_csv(path)
    if not projects:
        print("No project rows found in the CSV file.")
        return
    print(f"{'Project':<20}{'Orders/day':>12}{'Gross %':>10}{'Net profit':>16}{'Payback':>18}")
    first_valid: Optional[Project] = None
    for project in projects:
        errors, warnings = validate_project(project)
        if errors:
            print(f"Skipped '{project.name}':")
            _print_messages(errors, [])
            continue
        _print_messages([], warnings)
        save_project(project)
        prediction, results = _evaluate(project)
        payback = results["payback_period_months"]
        payback_text = "never" if payback == float("inf") else f"{payback:.1f} mo"
        print(f"{project.name:<20}{results['predicted_daily_orders']:>12.1f}"
              f"{results['gross_profit_margin']:>10.1%}{results['net_profit']:>16,.2f}{payback_text:>18}")
        if first_valid is None:
            first_valid = project
    if first_valid is not None:
        state.set_project(first_valid)
        print(f"Active project set to '{first_valid.name}'. Imported projects were saved.")


def _import_csv_interactive(state: _State) -> None:
    path = _ask("CSV file path", str(TEMPLATE_PATH), str)
    _import_csv(path, state)


def _adjust_parameters(state: _State) -> None:
    if not _require_project(state):
        return
    print("Adjustable parameters:")
    for key, (field_name, _) in ADJUSTABLE.items():
        print(f"  {key}. {field_name} (current: {getattr(state.project, field_name)})")
    choice = input("Select parameter number: ").strip()
    if choice not in ADJUSTABLE:
        print("Unknown parameter.")
        return
    field_name, cast = ADJUSTABLE[choice]
    current = getattr(state.project, field_name)
    value = _ask(f"New value for {field_name}", current, cast)
    candidate = replace(state.project, **{field_name: value})
    errors, warnings = validate_project(candidate)
    _print_messages(errors, warnings)
    if errors:
        print("Change rejected.")
        return
    state.set_project(candidate)
    print(f"{field_name} updated to {value}.")


def _run_analysis(state: _State) -> None:
    if not _require_project(state):
        return
    errors, warnings = validate_project(state.project)
    _print_messages(errors, warnings)
    if errors:
        return
    state.prediction, state.results = _evaluate(state.project)
    _print_kpis(state.prediction, state.results)


def _export_report(state: _State) -> None:
    if not _require_project(state):
        return
    errors, warnings = validate_project(state.project)
    _print_messages(errors, warnings)
    if errors:
        return
    if state.results is None:
        state.prediction, state.results = _evaluate(state.project)
    path = generate_md_report(state.project, state.results)
    print(f"Feasibility report written to: {path}")


def _list_projects(state: _State) -> None:
    names = list_projects()
    if not names:
        print("No saved projects.")
        return
    for name in names:
        print(f" - {name}")


ACTIONS: Dict[str, Callable[[_State], None]] = {
    "1": _create_project,
    "2": _load_project,
    "3": _save_project,
    "4": _import_csv_interactive,
    "5": _adjust_parameters,
    "6": _run_analysis,
    "7": _export_report,
    "8": _list_projects,
}


def main(argv: Optional[list] = None) -> int:
    """Run the interactive command-line tool. Returns a process exit code."""
    parser = argparse.ArgumentParser(description="Satellite store business planning and forecasting tool.")
    parser.add_argument("--load", metavar="NAME_OR_PATH", help="load a saved project at startup")
    parser.add_argument("--import-csv", metavar="PATH", dest="import_csv",
                        help="bulk import projects from a CSV file at startup")
    args = parser.parse_args(argv)

    state = _State()
    try:
        if args.load:
            state.set_project(load_project(args.load))
            print(f"Loaded project '{state.project.name}'.")
        if args.import_csv:
            _import_csv(args.import_csv, state)
    except (OSError, ValueError) as exc:
        print(f"Error: {exc}")

    try:
        while True:
            print(MENU_TEXT)
            if state.project is not None:
                print(f"Active project: {state.project.name}")
            choice = input("Select an option: ").strip().lower()
            if choice in ("0", "q", "quit", "exit"):
                print("Goodbye.")
                return 0
            action = ACTIONS.get(choice)
            if action is None:
                print("Unknown option.")
                continue
            try:
                action(state)
            except (OSError, ValueError, KeyError, TypeError) as exc:
                print(f"Error: {exc}")
    except EOFError:
        print()
        return 0
    except KeyboardInterrupt:
        print()
        return 130
