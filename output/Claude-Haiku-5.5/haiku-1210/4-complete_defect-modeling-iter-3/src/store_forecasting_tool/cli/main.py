"""Interactive command-line interface for the store planning tool."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core import project_repository
from ..core.config import PROJECTS_DIR, TEMPLATE_PATH
from ..core.csv_importer import import_projects_from_csv, read_template_columns
from ..core.project_models import Project
from ..core.validation import VALIDATION_RULES, benchmark_checks, validate_field, validate_project
from .report_generator import EVALUATION_DIR, generate_md_report

PROMPTS: Tuple[Tuple[str, str, str], ...] = (
    ("name", "Store name", "text"),
    ("city", "City", "text"),
    ("area", "Region / area", "text"),
    ("business_circle_type",
     "Business district type (core/commercial/office/school/community/residential/transport/tourist)",
     "text"),
    ("longitude", "Longitude", "float"),
    ("latitude", "Latitude", "float"),
    ("categories", "Category proportions (e.g. Staple:0.5,Snack:0.3,Drink:0.2)", "categories"),
    ("avg_item_price", "Average item price (CNY)", "float"),
    ("daily_customers", "Daily customer flow (exposure)", "float"),
    ("conversion_rate", "Order conversion rate (0-1)", "float"),
    ("ingredient_cost_ratio", "Ingredient cost ratio (0-1)", "float"),
    ("packaging_cost_ratio", "Packaging cost ratio (0-1)", "float"),
    ("monthly_rent", "Monthly rent (CNY)", "float"),
    ("monthly_labor_cost", "Monthly core personnel cost (CNY)", "float"),
    ("monthly_marketing_cost", "Monthly marketing cost (CNY)", "float"),
    ("commission_rate", "Commission rate (0-1)", "float"),
    ("platform_fee_rate", "Platform fee rate (0-1)", "float"),
    ("initial_investment", "Initial investment (CNY)", "float"),
)

MENU = """
==== Satellite Store Business Planning & Forecasting ====
1. Create new project
2. Load project from JSON
3. Save current project
4. Bulk import projects from CSV
5. Adjust simulation parameters (subsidy / elasticity / category influence)
6. Run order forecast and cost analysis
7. Export feasibility report (Markdown)
8. Show CSV import template columns
0. Exit
"""


class _Session:
    def __init__(self) -> None:
        self.project: Optional[Project] = None
        self.results: Optional[dict] = None


def _parse_categories(raw: str) -> dict:
    categories = {}
    for chunk in raw.split(","):
        if not chunk.strip():
            continue
        if ":" not in chunk:
            raise ValueError("Use the format Name:ratio, e.g. Staple:0.5,Snack:0.3")
        name, ratio_text = chunk.split(":", 1)
        name = name.strip()
        if not name:
            raise ValueError("Category name must not be empty.")
        try:
            ratio = float(ratio_text)
        except ValueError:
            raise ValueError(f"Invalid ratio for category '{name}'.") from None
        if not 0.0 <= ratio <= 1.0:
            raise ValueError(f"Ratio for category '{name}' must be between 0 and 1.")
        categories[name] = ratio
    if not categories:
        raise ValueError("At least one category is required.")
    return categories


def _ask_text(label: str) -> str:
    while True:
        raw = input(f"{label}: ").strip()
        if raw:
            return raw
        print("  This value is required.")


def _ask_number(key: str, label: str) -> float:
    while True:
        raw = input(f"{label}: ").strip()
        try:
            value = float(raw)
        except ValueError:
            print("  Please enter a number.")
            continue
        errors = validate_field(key, value)
        if errors:
            print("  " + errors[0])
            continue
        return value


def _ask_categories(label: str) -> dict:
    while True:
        raw = input(f"{label}: ").strip()
        try:
            return _parse_categories(raw)
        except ValueError as exc:
            print("  " + str(exc))


def _print_validation(project: Project) -> List[str]:
    errors, warnings = validate_project(project)
    for message in errors:
        print("  ERROR: " + message)
    for message in warnings:
        print("  WARNING: " + message)
    return errors


def _create_project(session: _Session) -> None:
    values = {}
    for key, label, kind in PROMPTS:
        if kind == "text":
            values[key] = _ask_text(label)
        elif kind == "categories":
            values[key] = _ask_categories(label)
        else:
            values[key] = _ask_number(key, label)
    project = Project(**values)
    if _print_validation(project):
        print("Project created with validation errors; fix them before analysis.")
    session.project = project
    session.results = None
    print(f"Project '{project.name}' is now active.")


def _load_project(session: _Session) -> None:
    files = project_repository.list_project_files()
    if files:
        print("Available projects:")
        for index, file in enumerate(files, start=1):
            print(f"  {index}. {file.name}")
    else:
        print(f"No project files found in {PROJECTS_DIR}.")
    raw = input("Enter a number or a JSON file path: ").strip()
    if not raw:
        return
    if raw.isdigit() and files:
        number = int(raw)
        if not 1 <= number <= len(files):
            print("Invalid selection.")
            return
        path: Path = files[number - 1]
    else:
        path = Path(raw)
    session.project = project_repository.load_project(path)
    session.results = None
    print(f"Loaded project '{session.project.name}' from {session.project.file_path}")


def _save_project(session: _Session) -> None:
    if session.project is None:
        print("No active project to save.")
        return
    path = project_repository.save_project(session.project)
    print(f"Project saved to {path}")


def _import_csv(session: _Session) -> None:
    raw = input(f"CSV path [default {TEMPLATE_PATH}]: ").strip()
    projects = import_projects_from_csv(raw or TEMPLATE_PATH)
    if not projects:
        print("No project rows found in the CSV file.")
        return
    print("Imported projects and extracted key metrics:")
    for index, project in enumerate(projects, start=1):
        prediction = predict_daily_orders(project)
        print(
            f"  {index}. {project.name} | city={project.city} | area={project.area} | "
            f"avg price={project.avg_item_price:.2f} | "
            f"predicted daily orders={prediction['predicted_daily_orders']:.1f}"
        )
    choice = input(f"Select project to activate [1-{len(projects)}, default 1]: ").strip()
    number = int(choice) if choice.isdigit() else 1
    if not 1 <= number <= len(projects):
        print("Invalid selection; using project 1.")
        number = 1
    session.project = projects[number - 1]
    session.results = None
    print(f"Project '{session.project.name}' is now active.")


def _ask_optional_number(key: str, label: str, current: float) -> float:
    while True:
        raw = input(f"{label} [current {current}] (Enter to keep): ").strip()
        if not raw:
            return current
        try:
            value = float(raw)
        except ValueError:
            print("  Please enter a number.")
            continue
        errors = validate_field(key, value)
        if errors:
            print("  " + errors[0])
            continue
        return value


def _adjust_parameters(session: _Session) -> None:
    if session.project is None:
        print("No active project.")
        return
    project = session.project
    project.subsidy_rate = _ask_optional_number(
        "subsidy_rate", "Platform subsidy rate (0-0.5)", project.subsidy_rate)
    project.price_elasticity = _ask_optional_number(
        "price_elasticity", "Price elasticity coefficient", project.price_elasticity)
    project.category_influence_factor = _ask_optional_number(
        "category_influence_factor", "Category influence factor", project.category_influence_factor)
    session.results = None
    print("Simulation parameters updated.")


def _print_results(results: dict) -> None:
    payback = float(results["payback_period_months"])
    be = float(results["break_even_daily_orders"])
    print("\n---- Key performance indicators ----")
    print(f"Average daily orders : {results['predicted_daily_orders']:.1f}")
    print(f"Customer unit price  : {results['avg_item_price']:.2f}")
    print(f"Gross profit margin  : {results['gross_profit_margin'] * 100:.1f}%")
    print(f"Monthly net profit   : {results['net_profit']:,.2f}")
    print("Payback period       : " + (f"{payback:.1f} months" if math.isfinite(payback)
                                       else "never pays back"))
    print("Break-even orders/day: " + (f"{be:.1f}" if math.isfinite(be) else "not reachable"))
    print("\n---- Benchmark comparison ----")
    for check in benchmark_checks(results):
        status = "OK" if check["passed"] else "BELOW BENCHMARK"
        print(f"  {check['metric']}: {check['actual']:.3f} vs {check['benchmark']} -> {status}")
    print("\n---- Sensitivity ranking (+/-10%) ----")
    for rank, (factor, impact) in enumerate(results.get("sensitivity_analysis", []), start=1):
        print(f"  {rank}. {factor}: {impact:,.2f}")
    print("\n---- Suggestions ----")
    for suggestion in results.get("suggestions", []):
        print(f"  - {suggestion}")


def _run_analysis(session: _Session) -> Optional[dict]:
    if session.project is None:
        print("No active project.")
        return None
    project = session.project
    if _print_validation(project):
        print("Fix the errors above before running the analysis.")
        return None
    prediction = predict_daily_orders(project)
    results = analyze_costs_and_profits(project, prediction)
    results.update(perform_sensitivity_analysis(project, results))
    session.results = results
    _print_results(results)
    return results


def _export_report(session: _Session) -> None:
    if session.project is None:
        print("No active project.")
        return
    results = session.results or _run_analysis(session)
    if results is None:
        return
    md_path = generate_md_report(session.project, results)
    print(f"Feasibility report written to: {md_path}")
    print(f"Break-even chart written to: {EVALUATION_DIR / f'{session.project.name}_break_even_chart.png'}")


def _show_template(session: _Session) -> None:
    columns = read_template_columns()
    print(f"Template: {TEMPLATE_PATH}")
    for column in columns:
        print(f"  - {column}")


def main(argv: Optional[List[str]] = None) -> int:
    """Run the interactive menu loop. Returns the process exit code."""
    session = _Session()
    handlers: Dict[str, Callable[[_Session], None]] = {
        "1": _create_project,
        "2": _load_project,
        "3": _save_project,
        "4": _import_csv,
        "5": _adjust_parameters,
        "6": lambda s: _run_analysis(s),
        "7": _export_report,
        "8": _show_template,
    }
    print(MENU)
    while True:
        try:
            choice = input("Select an option: ").strip()
        except EOFError:
            print()
            return 0
        except KeyboardInterrupt:
            print()
            return 130
        if choice == "0":
            print("Goodbye.")
            return 0
        handler = handlers.get(choice)
        if handler is None:
            print("Unknown option. Please choose from the menu.")
            continue
        try:
            handler(session)
        except KeyboardInterrupt:
            print()
            return 130
        except (OSError, ValueError, KeyError) as exc:
            print(f"Error: {exc}")
