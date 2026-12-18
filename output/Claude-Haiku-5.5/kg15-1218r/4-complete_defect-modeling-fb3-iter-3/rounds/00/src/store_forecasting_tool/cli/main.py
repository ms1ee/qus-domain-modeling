"""Interactive command-line interface for the store planning tool."""

from __future__ import annotations

from typing import Dict, Optional

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..config import PROJECTS_DIR, TEMPLATE_PATH
from ..core.csv_importer import import_projects_from_csv
from ..core.project_models import (
    DEFAULT_CATEGORY_INFLUENCE_FACTOR,
    DEFAULT_PRICE_ELASTICITY,
    DEFAULT_SUBSIDY_RATE,
    Project,
    parse_category_spec,
)
from ..core.project_storage import list_project_files, load_project, save_project
from ..core.validation import compare_with_benchmarks, validate_project
from .report_generator import generate_md_report

MENU = """
==== Satellite Store Business Planning & Forecasting ====
 1. Create new project
 2. Load project (JSON)
 3. Save current project (JSON)
 4. Import projects from CSV (template: src/data/template.csv)
 5. Adjust forecasting parameters
 6. Run forecast and cost analysis
 7. Export feasibility report (Markdown)
 8. Validation and benchmark check
 0. Exit
"""


class Session:
    def __init__(self) -> None:
        self.project: Optional[Project] = None
        self.results: Optional[dict] = None


def _ask(label: str, default: Optional[str] = None) -> str:
    hint = f" [{default}]" if default is not None else ""
    while True:
        raw = input(f"{label}{hint}: ").strip()
        if raw:
            return raw
        if default is not None:
            return default
        print("  Please enter a value.")


def _ask_float(label: str, default: Optional[float], low: Optional[float] = None,
               high: Optional[float] = None) -> float:
    while True:
        raw = _ask(label, None if default is None else str(default))
        try:
            value = float(raw.replace(",", ""))
        except ValueError:
            print("  Invalid number, please try again.")
            continue
        if low is not None and value < low:
            print(f"  Value must be at least {low}.")
            continue
        if high is not None and value > high:
            print(f"  Value must be at most {high}.")
            continue
        return value


def _ask_categories(default: str = "Rice meals:0.5, Snacks:0.3, Drinks:0.2") -> Dict[str, float]:
    while True:
        raw = _ask("Category composition (name:proportion, ...)", default)
        try:
            categories = parse_category_spec(raw)
        except ValueError as exc:
            print(f"  {exc}")
            continue
        total = sum(categories.values())
        if abs(total - 1.0) > 0.01:
            print(f"  Proportions sum to {total:.2f}; they will be normalised to 1.00.")
            categories = {k: v / total for k, v in categories.items()}
        return categories


def _input_new_project() -> Optional[Project]:
    print("\n--- New project ---")
    name = _ask("Store name")
    city = _ask("City")
    area = _ask("Region / area")
    circle = _ask("Business district type (commercial, office, residential, school, tourist, transit)",
                  "commercial")
    longitude = _ask_float("Longitude", 116.4, -180, 180)
    latitude = _ask_float("Latitude", 39.9, -90, 90)
    categories = _ask_categories()
    avg_price = _ask_float("Average item price", 35.0, 0.01)
    daily_customers = _ask_float("Daily customer traffic (passers-by)", 800.0, 0)
    conversion = _ask_float("In-store conversion rate (0-1, benchmark ~0.30)", 0.30, 0, 1)
    ingredient = _ask_float("Ingredient cost ratio (0-1, benchmark ~0.30)", 0.30, 0, 1)
    packaging = _ask_float("Packaging cost ratio (0-1, benchmark ~0.04)", 0.04, 0, 1)
    rent = _ask_float("Monthly rent", 15000.0, 0)
    labor = _ask_float("Monthly labor cost", 30000.0, 0)
    marketing = _ask_float("Monthly marketing cost", 3000.0, 0)
    commission = _ask_float("Delivery commission rate (0-1)", 0.18, 0, 1)
    platform_fee = _ask_float("Platform fee rate (0-1)", 0.02, 0, 1)
    investment = _ask_float("Initial investment", 500000.0, 0)
    subsidy = _ask_float("Platform subsidy rate (0-1)", DEFAULT_SUBSIDY_RATE, 0, 1)
    elasticity = _ask_float("Price elasticity coefficient", DEFAULT_PRICE_ELASTICITY, 0)
    influence = _ask_float("Category influence factor", DEFAULT_CATEGORY_INFLUENCE_FACTOR, 0.01)
    try:
        project = Project(
            name=name, city=city, area=area, business_circle_type=circle,
            longitude=longitude, latitude=latitude, categories=categories,
            avg_item_price=avg_price, daily_customers=daily_customers,
            conversion_rate=conversion, ingredient_cost_ratio=ingredient,
            packaging_cost_ratio=packaging, monthly_rent=rent, monthly_labor_cost=labor,
            monthly_marketing_cost=marketing, commission_rate=commission,
            platform_fee_rate=platform_fee, initial_investment=investment,
            subsidy_rate=subsidy, price_elasticity=elasticity,
            category_influence_factor=influence,
        )
    except ValueError as exc:
        print(f"Invalid project: {exc}")
        return None
    for message in validate_project(project):
        print(f"  {message}")
    print("Project created.")
    return project


def _load_flow(session: Session) -> None:
    files = list_project_files()
    if not files:
        print(f"No project files found in {PROJECTS_DIR}")
        return
    for index, path in enumerate(files, start=1):
        print(f"  {index}. {path.name}")
    choice = _ask("Enter the number or file name to load")
    target = files[int(choice) - 1] if choice.isdigit() and 0 < int(choice) <= len(files) else choice
    try:
        session.project = load_project(target)
        session.results = None
        print(f"Loaded project '{session.project.name}'.")
    except (OSError, ValueError) as exc:
        print(f"Could not load project: {exc}")


def _import_flow(session: Session) -> None:
    path = _ask("CSV file path", str(TEMPLATE_PATH))
    result = import_projects_from_csv(path)
    print(f"Import status: {result.status}")
    for error in result.errors:
        print(f"  ! {error}")
    if not result.projects:
        return
    print(f"{'Store':<24}{'Price':>10}{'Traffic':>12}{'Conv.':>8}{'Investment':>14}")
    for metric in result.metrics:
        print(f"{metric['name']:<24}{metric['avg_item_price']:>10.2f}{metric['daily_customers']:>12.1f}"
              f"{metric['conversion_rate']:>8.2f}{metric['initial_investment']:>14.2f}")
    for project in result.projects:
        save_project(project)
    session.project = result.projects[0]
    session.results = None
    print(f"Saved {len(result.projects)} project(s) to {PROJECTS_DIR}; '{session.project.name}' is active.")


def _adjust_flow(session: Session) -> None:
    if session.project is None:
        print("No active project.")
        return
    project = session.project
    print("1. Platform subsidy rate\n2. Price elasticity coefficient\n"
          "3. Category influence factor\n4. Category composition")
    choice = _ask("Parameter to adjust")
    try:
        if choice == "1":
            value = _ask_float("Platform subsidy rate (0-1)", project.subsidy_rate, 0, 1)
            session.project = project.with_changes(subsidy_rate=value)
        elif choice == "2":
            value = _ask_float("Price elasticity coefficient", project.price_elasticity, 0)
            session.project = project.with_changes(price_elasticity=value)
        elif choice == "3":
            value = _ask_float("Category influence factor", project.category_influence_factor, 0.01)
            session.project = project.with_changes(category_influence_factor=value)
        elif choice == "4":
            categories = _ask_categories(", ".join(f"{k}:{v:.2f}" for k, v in project.categories.items()))
            session.project = project.with_changes(categories=categories)
        else:
            print("Unknown option.")
            return
        session.results = None
        print("Parameter updated.")
    except ValueError as exc:
        print(f"Invalid value: {exc}")


def _print_results(results: dict) -> None:
    print("\n--- Key performance indicators ---")
    print(f"Average daily order volume : {results['predicted_daily_orders']:,.2f} orders/day")
    print(f"Customer unit price        : {results['avg_item_price']:,.2f}")
    print(f"Gross profit margin        : {results['gross_profit_margin']:,.2f} %")
    print(f"Net profit (monthly)       : {results['net_profit']:,.2f}")
    print(f"Payback period             : {results['payback_period_months']:,.2f} months")
    print(f"Break-even daily orders    : {results['break_even_daily_orders']:,.2f}")
    print("\n--- Sensitivity ranking (net profit swing for +/-10% shock) ---")
    for rank, (name, impact) in enumerate(results.get("sensitivity_analysis", []), start=1):
        print(f"  {rank:>2}. {name:<30} {impact:,.2f}")
    print("\n--- Suggestions ---")
    for suggestion in results.get("suggestions", []):
        print(f"  - {suggestion}")


def _run_analysis(session: Session) -> None:
    if session.project is None:
        print("No active project.")
        return
    prediction = predict_daily_orders(session.project)
    results = analyze_costs_and_profits(session.project, prediction)
    results.update(perform_sensitivity_analysis(session.project, results))
    session.results = results
    _print_results(results)


def _export_flow(session: Session) -> None:
    if session.project is None:
        print("No active project.")
        return
    if session.results is None:
        _run_analysis(session)
    path = generate_md_report(session.project, session.results)
    print(f"Feasibility report written to: {path}")


def _validation_flow(session: Session) -> None:
    if session.project is None:
        print("No active project.")
        return
    messages = validate_project(session.project)
    print("--- Validation ---")
    for message in messages or ["All inputs passed range and consistency checks."]:
        print(f"  {message}")
    print("--- Benchmark comparison ---")
    results = session.results
    if results is None:
        prediction = predict_daily_orders(session.project)
        results = analyze_costs_and_profits(session.project, prediction)
    for line in compare_with_benchmarks(session.project, results):
        print(f"  {line}")


def main(argv=None) -> int:
    session = Session()
    print("Satellite Store Business Planning and Forecasting System")
    while True:
        print(MENU)
        try:
            choice = input("Select an option: ").strip()
            if choice == "1":
                project = _input_new_project()
                if project is not None:
                    session.project = project
                    session.results = None
            elif choice == "2":
                _load_flow(session)
            elif choice == "3":
                if session.project is None:
                    print("No active project.")
                else:
                    print(f"Saved to {save_project(session.project)}")
            elif choice == "4":
                _import_flow(session)
            elif choice == "5":
                _adjust_flow(session)
            elif choice == "6":
                _run_analysis(session)
            elif choice == "7":
                _export_flow(session)
            elif choice == "8":
                _validation_flow(session)
            elif choice == "0":
                print("Goodbye.")
                return 0
            else:
                print("Unknown option.")
        except (EOFError, KeyboardInterrupt):
            print("\nExiting.")
            return 0
        except (OSError, ValueError) as exc:
            print(f"Error: {exc}")
