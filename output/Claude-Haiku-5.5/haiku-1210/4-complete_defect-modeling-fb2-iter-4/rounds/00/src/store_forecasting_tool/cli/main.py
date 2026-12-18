"""Interactive command-line interface of the forecasting tool."""
from __future__ import annotations

import math
from dataclasses import fields
from pathlib import Path
from typing import Any, Dict, List, Optional

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import (
    DEFAULT_CATEGORY_INFLUENCE,
    DEFAULT_PRICE_ELASTICITY,
    DEFAULT_SUBSIDY_RATE,
    predict_with_parameters,
)
from ..core.csv_importer import TEMPLATE_PATH, import_projects_from_csv
from ..core.project_io import PROJECTS_DIR, list_project_files, load_project, save_project
from ..core.project_models import NUMERIC_FIELDS, TEXT_FIELDS, Project
from ..core.validation import BENCHMARKS, field_label, validate_field, validate_project
from .report_generator import EVALUATION_DIR, generate_md_report

MENU = """
========== Satellite Store Business Planning and Forecasting ==========
 1. Create new project
 2. Load project
 3. Save current project
 4. Import projects from CSV (template: src/data/template.csv)
 5. Adjust forecast parameters (subsidy, elasticity, category factor)
 6. Edit a project field
 7. Run forecast and cost analysis
 8. Export feasibility report (Markdown)
 9. Show current project
 0. Exit
"""

PARAMETER_KEYS = ("subsidy_rate", "price_elasticity", "category_influence_factor")


class Session:
    """State of the interactive session."""

    def __init__(self) -> None:
        self.project: Optional[Project] = None
        self.params: Dict[str, float] = {
            "subsidy_rate": DEFAULT_SUBSIDY_RATE,
            "price_elasticity": DEFAULT_PRICE_ELASTICITY,
            "category_influence_factor": DEFAULT_CATEGORY_INFLUENCE,
        }
        self.analysis: Optional[Dict[str, Any]] = None

    def set_project(self, project: Optional[Project]) -> None:
        self.project = project
        self.analysis = None


# ---------- input helpers ----------

def _ask(prompt: str) -> str:
    return input(prompt).strip()


def _ask_text(label: str, current: Optional[str] = None) -> str:
    hint = f" [{current}]" if current else ""
    while True:
        raw = _ask(f"{label}{hint}: ")
        if raw:
            return raw
        if current is not None:
            return current
        print("This value is required.")


def _ask_number(label: str, current: Optional[float] = None, field: Optional[str] = None) -> float:
    while True:
        hint = f" [{current}]" if current is not None else ""
        raw = _ask(f"{label}{hint}: ")
        if raw == "" and current is not None:
            return float(current)
        try:
            value = float(raw.replace(",", ""))
        except ValueError:
            print("Please enter a valid number.")
            continue
        if field is not None:
            error = validate_field(field, value)
            if error:
                print(f"  {error}")
                continue
        return value


def _ask_categories(current: Optional[Dict[str, float]] = None) -> Dict[str, float]:
    print("Enter the category composition (leave the name empty to finish).")
    if current:
        print("Current categories: " + ", ".join(f"{k}={v}" for k, v in current.items()))
    categories: Dict[str, float] = {}
    while True:
        name = _ask("Category name: ")
        if not name:
            break
        categories[name] = _ask_number(f"Proportion of '{name}' (0-1)", field="category_ratio")
    if not categories:
        if current:
            print("No categories entered; keeping the current ones.")
            return dict(current)
        print("At least one category is required.")
        return _ask_categories(current)
    return categories


def _print_validation(project: Project) -> None:
    result = validate_project(project)
    for message in result["errors"]:
        print(f"  [ERROR] {message}")
    for message in result["warnings"]:
        print(f"  [WARNING] {message}")
    if not result["errors"] and not result["warnings"]:
        print("  Validation passed.")


def _require_project(session: Session) -> bool:
    if session.project is None:
        print("No project loaded. Create, load or import a project first.")
        return False
    return True


def _format_money(value: float) -> str:
    return f"{value:,.2f}" if math.isfinite(value) else "N/A"


def _format_months(value: float) -> str:
    return f"{value:.1f} months" if math.isfinite(value) else "never pays back"


# ---------- menu actions ----------

def create_project(session: Session) -> None:
    print("\n-- Create a new project --")
    values: Dict[str, Any] = {}
    values["name"] = _ask_text(field_label("name"))
    values["city"] = _ask_text(field_label("city"))
    values["area"] = _ask_text(field_label("area"))
    values["business_circle_type"] = _ask_text(field_label("business_circle_type"))
    values["longitude"] = _ask_number(field_label("longitude"), field="longitude")
    values["latitude"] = _ask_number(field_label("latitude"), field="latitude")
    values["categories"] = _ask_categories()
    for name in NUMERIC_FIELDS:
        if name in ("longitude", "latitude"):
            continue
        values[name] = _ask_number(field_label(name), field=name)

    project = Project(**values)
    session.set_project(project)
    print("Validation results:")
    _print_validation(project)
    print(f"Project '{project.name}' created.")


def load_project_menu(session: Session) -> None:
    files = list_project_files()
    if not files:
        print(f"No project files found in {PROJECTS_DIR}.")
        return
    print("\nAvailable projects:")
    for index, path in enumerate(files, start=1):
        print(f"  {index}. {path.name}")
    choice = _ask("Select a project number: ")
    try:
        selected = files[int(choice) - 1]
    except (ValueError, IndexError):
        print("Invalid selection.")
        return
    try:
        session.set_project(load_project(selected))
        print(f"Loaded project '{session.project.name}' from {selected}.")
    except (ValueError, KeyError, OSError) as exc:
        print(f"Failed to load project: {exc}")


def save_project_menu(session: Session) -> None:
    if not _require_project(session):
        return
    path = save_project(session.project)
    print(f"Project saved to {path}.")


def import_csv_menu(session: Session) -> None:
    raw_path = _ask(f"CSV file path [{TEMPLATE_PATH}]: ")
    csv_path = Path(raw_path) if raw_path else TEMPLATE_PATH
    if not csv_path.exists():
        print(f"File not found: {csv_path}")
        return
    warnings: List[str] = []
    try:
        projects = import_projects_from_csv(csv_path, warnings=warnings)
    except Exception as exc:  # pandas raises several error types
        print(f"Import failed: {exc}")
        return
    for message in warnings:
        print(f"  [WARNING] {message}")
    if not projects:
        print("No project rows found in the file.")
        return
    for project in projects:
        path = save_project(project)
        print(f"  Imported '{project.name}' -> {path.name}")
    session.set_project(projects[0])
    print(f"{len(projects)} project(s) imported; '{projects[0].name}' is now active.")


def adjust_parameters_menu(session: Session) -> None:
    print("\n-- Forecast parameters --")
    session.params["subsidy_rate"] = _ask_number(
        "Platform subsidy rate (0-0.5)", session.params["subsidy_rate"], field="subsidy_rate")
    session.params["price_elasticity"] = _ask_number(
        "Price elasticity coefficient", session.params["price_elasticity"], field="price_elasticity")
    session.params["category_influence_factor"] = _ask_number(
        "Category influence factor", session.params["category_influence_factor"],
        field="category_influence_factor")
    session.analysis = None
    print("Forecast parameters updated.")


def edit_field_menu(session: Session) -> None:
    if not _require_project(session):
        return
    editable = list(TEXT_FIELDS) + list(NUMERIC_FIELDS) + ["categories"]
    for index, name in enumerate(editable, start=1):
        print(f"  {index:2d}. {name} = {getattr(session.project, name)}")
    choice = _ask("Select a field number or name: ")
    if choice.isdigit() and 1 <= int(choice) <= len(editable):
        field_name = editable[int(choice) - 1]
    elif choice in editable:
        field_name = choice
    else:
        print("Unknown field.")
        return

    if field_name == "categories":
        new_value: Any = _ask_categories(session.project.categories)
    elif field_name in TEXT_FIELDS:
        new_value = _ask_text(field_label(field_name), getattr(session.project, field_name))
    else:
        new_value = _ask_number(field_label(field_name), getattr(session.project, field_name),
                                field=field_name)

    session.set_project(session.project.copy_with(**{field_name: new_value}))
    print("Validation results:")
    _print_validation(session.project)
    print(f"Field '{field_name}' updated.")


def _print_benchmark_comparison(project: Project, analysis: Dict[str, Any]) -> None:
    print("\nBenchmark comparison:")
    margin = analysis["gross_profit_margin"]
    status = "OK" if margin >= BENCHMARKS["gross_profit_margin"] else "BELOW"
    print(f"  Gross profit margin {margin:.1%} vs benchmark "
          f"{BENCHMARKS['gross_profit_margin']:.0%} [{status}]")
    payback = analysis["payback_period_months"]
    status = "OK" if math.isfinite(payback) and payback <= BENCHMARKS["payback_months"] else "ABOVE"
    print(f"  Payback {_format_months(payback)} vs benchmark "
          f"{BENCHMARKS['payback_months']:.0f} months [{status}]")


def run_analysis_menu(session: Session) -> None:
    if not _require_project(session):
        return
    project = session.project
    prediction = predict_with_parameters(project, **session.params)
    analysis = analyze_costs_and_profits(project, prediction)
    session.analysis = analysis

    print("\n-- Key performance indicators --")
    print(f"  Average daily order volume : {analysis['predicted_daily_orders']:.2f} orders")
    print(f"  Customer unit price        : {_format_money(analysis['avg_item_price'])}")
    print(f"  Gross profit margin        : {analysis['gross_profit_margin']:.1%}")
    print(f"  Net profit (monthly)       : {_format_money(analysis['net_profit'])}")
    print(f"  Payback period             : {_format_months(analysis['payback_period_months'])}")
    _print_benchmark_comparison(project, analysis)

    print("\n-- Cost structure (monthly) --")
    print(f"  Revenue          : {_format_money(analysis['monthly_revenue'])}")
    print(f"  Fixed costs      : {_format_money(analysis['total_fixed_cost'])}")
    print(f"  Variable costs   : {_format_money(analysis['total_variable_cost'])}")
    print(f"  Unit contribution: {_format_money(analysis['unit_contribution'])} per order")

    print("\n-- Break-even analysis --")
    be_orders = analysis["break_even_orders_per_day"]
    if math.isfinite(be_orders):
        print(f"  Break-even volume: {be_orders:.2f} orders/day")
        print(f"  Break-even revenue (monthly): "
              f"{_format_money(analysis['break_even_revenue_monthly'])}")
    else:
        print("  Break-even cannot be reached (non-positive unit contribution).")

    print("\n-- Order volume fluctuation curves --")
    for period, curve in analysis["fluctuation_curves"].items():
        pairs = ", ".join(f"{label}: {value:.1f}"
                          for label, value in zip(curve["labels"], curve["values"]))
        print(f"  {period}: {pairs}")


def export_report_menu(session: Session) -> None:
    if not _require_project(session):
        return
    if session.analysis is None:
        run_analysis_menu(session)
    sensitivity = perform_sensitivity_analysis(session.project, session.analysis)
    full_results = dict(session.analysis)
    full_results["sensitivity_analysis"] = sensitivity["sensitivity_analysis"]
    full_results["suggestions"] = sensitivity["suggestions"]

    print("\n-- Sensitivity ranking --")
    for rank, (name, impact) in enumerate(sensitivity["sensitivity_analysis"], start=1):
        print(f"  {rank:2d}. {name}: {impact:,.2f}")

    report_path = generate_md_report(session.project, full_results)
    print(f"Feasibility report written to {report_path}")
    print(f"Break-even chart written to {EVALUATION_DIR}")


def show_project_menu(session: Session) -> None:
    if not _require_project(session):
        return
    print(f"\n-- Project: {session.project.name} --")
    for field in fields(Project):
        print(f"  {field.name}: {getattr(session.project, field.name)}")
    print("Forecast parameters:")
    for key in PARAMETER_KEYS:
        print(f"  {key}: {session.params[key]}")


def main(argv: Optional[List[str]] = None) -> int:
    """Run the interactive command-line loop. Returns the process exit code."""
    session = Session()
    actions = {
        "1": create_project,
        "2": load_project_menu,
        "3": save_project_menu,
        "4": import_csv_menu,
        "5": adjust_parameters_menu,
        "6": edit_field_menu,
        "7": run_analysis_menu,
        "8": export_report_menu,
        "9": show_project_menu,
    }
    try:
        while True:
            print(MENU)
            if session.project is not None:
                print(f"Active project: {session.project.name}")
            choice = _ask("Select an option: ")
            if choice == "0":
                print("Goodbye.")
                return 0
            action = actions.get(choice)
            if action is None:
                print("Unknown option, please try again.")
                continue
            try:
                action(session)
            except ValueError as exc:
                print(f"Error: {exc}")
    except (KeyboardInterrupt, EOFError):
        print("\nExiting.")
        return 0
