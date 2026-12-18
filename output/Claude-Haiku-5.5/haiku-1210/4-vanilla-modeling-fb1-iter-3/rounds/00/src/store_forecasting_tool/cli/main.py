"""Interactive command-line interface for the store forecasting tool."""
from __future__ import annotations

import math
from typing import Dict, List, Optional

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.csv_importer import import_projects_from_csv
from ..core.project_models import (
    PROJECTS_DIR,
    TEMPLATE_PATH,
    Project,
    list_project_files,
    parse_category_string,
)
from ..core.validation import compare_with_benchmarks, validate_project
from .report_generator import generate_md_report

MENU = """
==== Satellite Store Business Planning & Forecasting ====
 1. Create a new project
 2. Load a project (JSON)
 3. Save current project
 4. Import projects from CSV template
 5. Adjust forecast parameters
 6. Run analysis and show KPIs
 7. Show break-even sensitivity and suggestions
 8. Export feasibility report (Markdown)
 0. Exit
"""

NUMERIC_PROMPTS = (
    ("avg_item_price", "Average item price", 0.01, 10000.0, None),
    ("daily_customers", "Daily passenger flow (exposure base)", 1.0, 1000000.0, None),
    ("conversion_rate", "In-store conversion rate (0-1)", 0.0, 1.0, 0.3),
    ("ingredient_cost_ratio", "Ingredient cost ratio (0-1)", 0.0, 1.0, 0.3),
    ("packaging_cost_ratio", "Packaging cost ratio (0-0.5)", 0.0, 0.5, 0.04),
    ("monthly_rent", "Monthly rent", 0.0, 10000000.0, 0.0),
    ("monthly_labor_cost", "Monthly labor cost", 0.0, 100000000.0, 0.0),
    ("monthly_marketing_cost", "Monthly marketing cost", 0.0, 10000000.0, 0.0),
    ("commission_rate", "Platform commission rate (0-0.5)", 0.0, 0.5, 0.18),
    ("platform_fee_rate", "Platform fee rate (0-0.5)", 0.0, 0.5, 0.06),
    ("initial_investment", "Initial investment", 0.0, 100000000.0, 0.0),
    ("longitude", "Longitude", -180.0, 180.0, 0.0),
    ("latitude", "Latitude", -90.0, 90.0, 0.0),
)


class Session:
    def __init__(self) -> None:
        self.project: Optional[Project] = None
        self.results: Optional[Dict[str, object]] = None


def _input(prompt: str) -> str:
    try:
        return input(prompt).strip()
    except EOFError as exc:
        raise EOFError from exc


def _ask_text(prompt: str, required: bool = False, default: str = "") -> str:
    while True:
        suffix = f" [{default}]" if default else ""
        raw = _input(f"{prompt}{suffix}: ")
        if raw == "":
            raw = default
        if raw or not required:
            return raw
        print("This field is required.")


def _ask_float(prompt: str, minimum: float, maximum: float, default: Optional[float] = None) -> float:
    while True:
        suffix = f" [{default}]" if default is not None else ""
        raw = _input(f"{prompt}{suffix}: ")
        if raw == "" and default is not None:
            return float(default)
        try:
            value = float(raw)
        except ValueError:
            print("Please enter a number.")
            continue
        if not minimum <= value <= maximum:
            print(f"Value must be between {minimum} and {maximum}.")
            continue
        return value


def _print_messages(errors: List[str], warnings: List[str]) -> None:
    for message in errors:
        print(f"  [ERROR] {message}")
    for message in warnings:
        print(f"  [WARN]  {message}")


def create_project_interactive() -> Optional[Project]:
    print("\n-- New project --")
    name = _ask_text("Store / project name", required=True)
    city = _ask_text("City", required=True)
    area = _ask_text("Region / area")
    business_type = _ask_text("Business district type (e.g. mall, street, office, school, residential)")

    while True:
        raw = _ask_text("Categories as name:ratio (e.g. Staple:0.5,Drink:0.3,Snack:0.2)", required=True)
        try:
            categories = parse_category_string(raw)
            break
        except ValueError as exc:
            print(exc)
    total = sum(categories.values())
    if total > 0 and abs(total - 1.0) > 1e-9:
        print(f"Category proportions sum to {total:.3f}; normalizing to 1.0.")
        categories = {k: v / total for k, v in categories.items()}

    values: Dict[str, float] = {}
    for field, prompt, low, high, default in NUMERIC_PROMPTS:
        values[field] = _ask_float(prompt, low, high, default)

    project = Project(
        name=name,
        city=city,
        area=area,
        business_circle_type=business_type,
        categories=categories,
        **values,
    )
    errors, warnings = validate_project(project)
    _print_messages(errors, warnings)
    if errors:
        print("Project has errors and was not created. Please re-enter the data.")
        return None
    for message in compare_with_benchmarks(project):
        print(f"  [BENCH] {message}")
    return project


def _select_project_file() -> Optional[str]:
    files = list_project_files()
    if not files:
        print(f"No project files found in {PROJECTS_DIR}.")
        return None
    for idx, path in enumerate(files, start=1):
        print(f"  {idx}. {path.name}")
    choice = _ask_float("Select project number", 1, len(files))
    return str(files[int(choice) - 1])


def run_analysis(project: Project) -> Dict[str, object]:
    prediction = predict_daily_orders(project)
    analysis = analyze_costs_and_profits(project, prediction)
    merged: Dict[str, object] = {**prediction, **analysis}
    merged.update(perform_sensitivity_analysis(project, merged))
    return merged


def _fmt(value: float, unit: str = "") -> str:
    if isinstance(value, float) and not math.isfinite(value):
        return "Not reachable"
    return f"{value:,.2f}{unit}"


def print_kpis(results: Dict[str, object]) -> None:
    payback = float(results["payback_period_months"])
    payback_text = f"{payback:.1f} months" if math.isfinite(payback) else "Never (net profit <= 0)"
    print("\n-- Key performance indicators --")
    print(f"  Average daily orders     : {float(results['predicted_daily_orders']):.1f} orders/day")
    print(f"  Customer unit price      : {float(results['customer_unit_price']):,.2f}")
    print(f"  Average item price       : {float(results['avg_item_price']):,.2f}")
    print(f"  Gross profit margin      : {float(results['gross_profit_margin']):.2f}%")
    print(f"  Net profit (monthly)     : {float(results['net_profit']):,.2f}")
    print(f"  Payback period           : {payback_text}")
    print(f"  Break-even daily orders  : {_fmt(float(results['break_even_daily_orders']), ' orders/day')}")


def print_sensitivity(results: Dict[str, object]) -> None:
    print("\n-- Sensitivity ranking (net profit swing for +/-10%) --")
    for rank, (name, value) in enumerate(results.get("sensitivity_analysis", []), start=1):
        print(f"  {rank:>2}. {name:<24} {float(value):,.2f}")
    print("\n-- Improvement suggestions --")
    for idx, text in enumerate(results.get("suggestions", []), start=1):
        print(f"  {idx}. {text}")


def _adjust_parameters(project: Project) -> None:
    print("\n-- Forecast parameters --")
    project.subsidy_rate = _ask_float("Platform subsidy rate (0-0.5)", 0.0, 0.5, project.subsidy_rate)
    project.price_elasticity = _ask_float("Price elasticity coefficient (0-10)", 0.0, 10.0,
                                          project.price_elasticity)
    for category in list(project.categories):
        current = project.category_influence.get(category, 1.0)
        project.category_influence[category] = _ask_float(
            f"Influence factor for '{category}' (0.5-2.0)", 0.5, 2.0, current)
    print("Parameters updated.")


def main(argv: Optional[List[str]] = None) -> int:
    session = Session()
    try:
        while True:
            print(MENU)
            choice = _input("Select an option: ")
            if choice == "0":
                print("Goodbye.")
                return 0
            elif choice == "1":
                project = create_project_interactive()
                if project is not None:
                    session.project = project
                    session.results = None
                    print(f"Project '{project.name}' created.")
            elif choice == "2":
                path = _select_project_file()
                if path:
                    session.project = Project.load(path)
                    session.results = None
                    print(f"Loaded '{session.project.name}' from {path}.")
            elif choice == "3":
                if session.project is None:
                    print("No project loaded.")
                else:
                    print(f"Saved to {session.project.save()}.")
            elif choice == "4":
                raw = _ask_text("CSV path", default=str(TEMPLATE_PATH))
                try:
                    projects = import_projects_from_csv(raw)
                except (FileNotFoundError, ValueError) as exc:
                    print(f"Import failed: {exc}")
                    continue
                for project in projects:
                    project.save()
                if projects:
                    session.project = projects[0]
                    session.results = None
                print(f"Imported {len(projects)} project(s); each saved under {PROJECTS_DIR}.")
            elif choice == "5":
                if session.project is None:
                    print("No project loaded.")
                else:
                    _adjust_parameters(session.project)
                    session.results = None
            elif choice == "6":
                if session.project is None:
                    print("No project loaded.")
                else:
                    session.results = run_analysis(session.project)
                    print_kpis(session.results)
            elif choice == "7":
                if session.project is None:
                    print("No project loaded.")
                else:
                    if session.results is None:
                        session.results = run_analysis(session.project)
                    print_sensitivity(session.results)
            elif choice == "8":
                if session.project is None:
                    print("No project loaded.")
                else:
                    if session.results is None:
                        session.results = run_analysis(session.project)
                    path = generate_md_report(session.project, session.results)
                    print(f"Feasibility report written to {path}")
            else:
                print("Unknown option.")
    except EOFError:
        print("\nInput closed. Exiting.")
        return 0
    except KeyboardInterrupt:
        print("\nInterrupted. Exiting.")
        return 130
