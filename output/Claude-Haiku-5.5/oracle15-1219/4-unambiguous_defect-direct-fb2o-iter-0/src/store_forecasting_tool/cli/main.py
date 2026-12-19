"""Interactive command-line interface.

Run from the task root with:
    python -m src.store_forecasting_tool.cli.main
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.benchmarks import (
    CATEGORY_DEFAULT_MIX,
    LOCATION_FACTORS,
    MAX_PAYBACK_MONTHS,
    NO_BREAK_EVEN_ORDERS,
    RANGE_LIMITS,
)
from ..core.csv_importer import extract_key_metrics, import_projects_from_csv
from ..core.project_io import PROJECTS_DIR, list_projects, load_project, save_project
from ..core.project_models import Project
from ..core.validators import format_validation_report, validate_project
from .report_generator import EVALUATION_DIR, generate_md_report

# cli/main.py -> parents[0]=cli, [1]=store_forecasting_tool, [2]=src
CSV_TEMPLATE = Path(__file__).resolve().parents[2] / "data" / "template.csv"

MENU = """
==== Satellite Store Business Planning and Forecasting System ====
 1. Create new project
 2. Load project (JSON)
 3. Save current project (JSON)
 4. Import projects from CSV
 5. Adjust forecasting parameters
 6. Validate current project
 7. Run analysis and show KPIs
 8. Export Markdown feasibility report
 9. List saved projects
 0. Exit
"""


def _ask(prompt: str, default: Optional[str] = None) -> str:
    suffix = f" [{default}]" if default not in (None, "") else ""
    raw = input(f"{prompt}{suffix}: ").strip()
    if not raw and default is not None:
        return str(default)
    return raw


def _ask_float(prompt: str, default: Optional[float] = None,
               low: Optional[float] = None, high: Optional[float] = None) -> float:
    default_text = None if default is None else f"{default:g}"
    while True:
        raw = _ask(prompt, default_text)
        try:
            value = float(raw)
        except ValueError:
            print("Please enter a number.")
            continue
        if (low is not None and value < low) or (high is not None and value > high):
            print(f"Value must be between {low} and {high}.")
            continue
        return value


def _ask_yes_no(prompt: str, default: bool = True) -> bool:
    hint = "Y/n" if default else "y/N"
    while True:
        raw = input(f"{prompt} [{hint}]: ").strip().lower()
        if not raw:
            return default
        if raw in ("y", "yes"):
            return True
        if raw in ("n", "no"):
            return False
        print("Please answer y or n.")


def _require(project: Optional[Project]) -> Project:
    if project is None:
        raise ValueError("No project loaded. Create, load or import a project first.")
    return project


def _collect_project_inputs() -> Project:
    print("\n-- Geographic details --")
    name = _ask("Project name")
    while not name:
        print("Project name is required.")
        name = _ask("Project name")
    city = _ask("City", "")
    area = _ask("Area / region", "")
    print("Business circle types: " + ", ".join(LOCATION_FACTORS))
    circle = _ask("Business circle type", "residential")
    longitude = _ask_float("Longitude", 116.40, -180.0, 180.0)
    latitude = _ask_float("Latitude", 39.90, -90.0, 90.0)

    print("\n-- Category composition (three levels, proportions 0-1) --")
    defaults = list(CATEGORY_DEFAULT_MIX.items())
    categories: Dict[str, float] = {}
    for i, (default_name, default_share) in enumerate(defaults, start=1):
        cat_name = _ask(f"Category {i} name", default_name)
        categories[cat_name] = _ask_float(f"Category {i} share", default_share, 0.0, 1.0)

    print("\n-- Operating and cost parameters --")
    avg_price = _ask_float("Average item price (CNY)", 25.0, 0.01, 5000.0)
    daily_customers = _ask_float("Daily customer flow (passers-by)", 300.0, 0.0, 1_000_000.0)
    conversion = _ask_float("In-store conversion rate (0-1)", 0.30, 0.0, 1.0)
    ingredient = _ask_float("Ingredient cost ratio (0-1)", 0.32, 0.0, 1.0)
    packaging = _ask_float("Packaging cost ratio (0-1)", 0.04, 0.0, 1.0)
    rent = _ask_float("Monthly rent (CNY)", 20000.0, 0.0)
    labor = _ask_float("Monthly labor cost (CNY)", 40000.0, 0.0)
    marketing = _ask_float("Monthly marketing cost (CNY)", 5000.0, 0.0)
    commission = _ask_float("Delivery commission rate (0-1)", 0.15, 0.0, 1.0)
    platform_fee = _ask_float("Platform fee rate (0-1)", 0.03, 0.0, 1.0)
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


def create_project_interactive() -> Project:
    """Collect project inputs, validate them and allow re-entry on errors."""
    while True:
        project = _collect_project_inputs()
        errors, warnings = validate_project(project)
        print(format_validation_report(errors, warnings))
        if not errors:
            return project
        if not _ask_yes_no("Re-enter parameters?", True):
            return project


def adjust_parameters(project: Project) -> None:
    """Adjust the key forecasting variables of the current project."""
    print("\n-- Adjust forecasting parameters (press Enter to keep current value) --")
    project.subsidy_rate = _ask_float(
        "Platform subsidy rate (0-0.5)", project.subsidy_rate, *RANGE_LIMITS["subsidy_rate"]
    )
    project.price_elasticity = _ask_float(
        "Price elasticity coefficient (0-5)", project.price_elasticity, *RANGE_LIMITS["price_elasticity"]
    )
    project.category_influence_factor = _ask_float(
        "Category influence factor (0.5-1.5)", project.category_influence_factor,
        *RANGE_LIMITS["category_influence_factor"],
    )
    project.conversion_rate = _ask_float(
        "In-store conversion rate (0-1)", project.conversion_rate, *RANGE_LIMITS["conversion_rate"]
    )
    project.daily_customers = _ask_float(
        "Daily customer flow", project.daily_customers, *RANGE_LIMITS["daily_customers"]
    )
    print("Parameters updated.")


def import_csv_flow() -> Optional[Project]:
    """Import projects from CSV, show extracted key metrics and optionally save them."""
    path = _ask("CSV file path", str(CSV_TEMPLATE))
    try:
        projects = import_projects_from_csv(path)
    except (OSError, ValueError) as exc:
        print(f"Import failed: {exc}")
        return None

    print(f"\nImported {len(projects)} project(s). Key metrics:")
    header = f"{'Name':<20}{'Price':>10}{'Flow':>10}{'Conv.':>8}{'Ingr.':>8}{'Rent':>12}{'Invest.':>14}"
    print(header)
    for m in extract_key_metrics(projects):
        print(
            f"{m['name'][:19]:<20}{m['avg_item_price']:>10.2f}{m['daily_customers']:>10.0f}"
            f"{m['conversion_rate']:>8.1%}{m['ingredient_cost_ratio']:>8.1%}"
            f"{m['monthly_rent']:>12.0f}{m['initial_investment']:>14.0f}"
        )

    invalid = 0
    for project in projects:
        errors, _ = validate_project(project)
        if errors:
            invalid += 1
    if invalid:
        print(f"{invalid} project(s) have validation errors; review them after loading.")

    if _ask_yes_no("Save all imported projects as JSON files?", True):
        for project in projects:
            saved = save_project(project)
            print(f"Saved: {saved}")
    return projects[0]


def run_analysis(project: Project) -> Dict[str, Any]:
    """Run forecasting, cost analysis and sensitivity analysis, then print KPIs."""
    prediction = predict_daily_orders(project)
    results = analyze_costs_and_profits(project, prediction)
    results.update(perform_sensitivity_analysis(project, results))

    payback = float(results["payback_period_months"])
    payback_text = (
        "not paid back within model horizon"
        if payback >= MAX_PAYBACK_MONTHS
        else f"{payback:.1f} months"
    )
    break_even = float(results["break_even_daily_orders"])
    break_even_text = (
        "n/a" if break_even >= NO_BREAK_EVEN_ORDERS else f"{break_even:.1f} orders/day"
    )

    print("\n==== Key Performance Indicators ====")
    print(f"Average daily orders      : {results['predicted_daily_orders']:.1f}")
    print(f"Customer unit price       : {results['avg_item_price']:.2f}")
    print(f"Gross profit margin       : {results['gross_profit_margin']:.1%}")
    print(f"Monthly net profit (CNY)  : {results['net_profit']:,.2f}")
    print(f"Payback period            : {payback_text}")
    print(f"Break-even daily orders   : {break_even_text}")

    print("\n-- Period order volumes (daily) --")
    for period, value in results["period_order_volumes"].items():
        print(f"  {period:<8}: {float(value):.1f}")

    print("\n-- Sensitivity ranking (impact on net profit) --")
    for rank, (factor, value) in enumerate(results["sensitivity_analysis"], start=1):
        print(f"  {rank:>2}. {factor:<28} {float(value):+.3f}")

    print("\n-- Suggestions --")
    for i, text in enumerate(results["suggestions"], start=1):
        print(f"  {i}. {text}")
    return results


MENU_ACTIONS_NEED_PROJECT = {"3", "5", "6", "7", "8"}


def main() -> int:
    """Run the interactive menu loop."""
    current: Optional[Project] = None
    last_results: Optional[Dict[str, Any]] = None
    print(f"Project files directory : {PROJECTS_DIR}")
    print(f"Evaluation output dir   : {EVALUATION_DIR}")

    while True:
        print(MENU)
        choice = _ask("Select an option").strip()
        try:
            if choice == "1":
                current = create_project_interactive()
                last_results = None
                print(f"Project '{current.name}' is ready.")
            elif choice == "2":
                name = _ask("Project name or JSON file path")
                current = load_project(name)
                last_results = None
                print(f"Loaded project '{current.name}'.")
            elif choice == "3":
                project = _require(current)
                path = save_project(project)
                print(f"Saved to {path}")
            elif choice == "4":
                imported = import_csv_flow()
                if imported is not None:
                    current = imported
                    last_results = None
                    print(f"Current project set to '{current.name}'.")
            elif choice == "5":
                project = _require(current)
                adjust_parameters(project)
                last_results = None
            elif choice == "6":
                project = _require(current)
                errors, warnings = validate_project(project)
                print(format_validation_report(errors, warnings))
            elif choice == "7":
                project = _require(current)
                last_results = run_analysis(project)
            elif choice == "8":
                project = _require(current)
                if last_results is None:
                    last_results = run_analysis(project)
                report_path = generate_md_report(project, last_results)
                print(f"Feasibility report written to: {report_path}")
            elif choice == "9":
                names = list_projects()
                print("Saved projects:" if names else "No saved projects.")
                for n in names:
                    print(f"  - {n}")
            elif choice == "0":
                print("Goodbye.")
                return 0
            else:
                print("Invalid option, please try again.")
        except (OSError, ValueError, TypeError, KeyError) as exc:
            print(f"Error: {exc}")


if __name__ == "__main__":
    raise SystemExit(main())
