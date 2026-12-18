"""Interactive command-line interface for the store forecasting tool."""

from __future__ import annotations

from dataclasses import dataclass
from dataclasses import replace
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import LOCATION_EXPOSURE_FACTORS, predict_daily_orders
from ..core.csv_importer import import_projects_from_csv
from ..core.project_models import (
    PROJECTS_DIR,
    TEMPLATE_CSV_PATH,
    Project,
    list_project_files,
    load_project,
    save_project,
)
from ..core.validation import check_project
from .report_generator import generate_md_report

MENU_TEXT = """
==================== Store Forecasting Tool ====================
 1. Create a new project
 2. Load a project (JSON)
 3. Save current project (JSON)
 4. Import projects from CSV
 5. Adjust subsidy / elasticity / category factor
 6. Run analysis and show KPIs
 7. Export feasibility report (Markdown)
 8. Show validation checks
 0. Exit
================================================================"""


@dataclass
class Session:
    project: Optional[Project] = None
    analysis: Optional[Dict[str, Any]] = None
    imported: Optional[List[Project]] = None


def _ask_text(label: str, default: Optional[str] = None) -> str:
    while True:
        suffix = f" [{default}]" if default else ""
        raw = input(f"{label}{suffix}: ").strip()
        if raw:
            return raw
        if default is not None:
            return default
        print("  A value is required.")


def _ask_float(label: str, low: float, high: float, default: Optional[float] = None) -> float:
    while True:
        suffix = f" [default {default}]" if default is not None else ""
        raw = input(f"{label} (range {low} to {high}){suffix}: ").strip()
        if not raw and default is not None:
            return float(default)
        try:
            value = float(raw)
        except ValueError:
            print("  Please enter a number.")
            continue
        if low <= value <= high:
            return value
        print(f"  Value must be between {low} and {high}.")


def _ask_yes_no(label: str) -> bool:
    return input(f"{label} [y/N]: ").strip().lower() in ("y", "yes")


def _ask_business_circle() -> str:
    options = list(LOCATION_EXPOSURE_FACTORS.keys())
    print("Business district types:")
    for index, option in enumerate(options, start=1):
        print(f"  {index}. {option}")
    while True:
        raw = input("Select type (number or name): ").strip().lower()
        if raw.isdigit() and 1 <= int(raw) <= len(options):
            return options[int(raw) - 1]
        if raw in options:
            return raw
        if raw:
            return raw  # accepted; unknown types use the default location factor
        print("  Please enter a type.")


def _ask_categories() -> Dict[str, float]:
    print("Enter product category composition (share in %). Leave the name blank to finish.")
    while True:
        categories: Dict[str, float] = {}
        while True:
            name = input("  Category name: ").strip()
            if not name:
                break
            if name in categories:
                print("  Category already entered.")
                continue
            categories[name] = _ask_float("  Share (%)", 0.0, 100.0) / 100.0
        total = sum(categories.values())
        if not categories or total <= 0:
            print("  At least one category with a positive share is required.")
            continue
        if abs(total - 1.0) > 1e-6:
            print(f"  Shares sum to {total:.1%}; normalizing to 100%.")
            categories = {k: v / total for k, v in categories.items()}
        return categories


def _print_checks(project: Project) -> None:
    errors, warnings = check_project(project)
    if not errors and not warnings:
        print("Validation passed with no warnings.")
    for message in errors:
        print(f"  [ERROR] {message}")
    for message in warnings:
        print(f"  [WARNING] {message}")


def _input_new_project() -> Project:
    print("\n--- Basic information ---")
    name = _ask_text("Store (project) name")
    city = _ask_text("City")
    area = _ask_text("Region / area")
    business_circle_type = _ask_business_circle()
    longitude = _ask_float("Longitude", -180.0, 180.0)
    latitude = _ask_float("Latitude", -90.0, 90.0)

    print("\n--- Category composition ---")
    categories = _ask_categories()

    print("\n--- Revenue and traffic ---")
    avg_item_price = _ask_float("Average item price", 0.01, 1000.0)
    daily_customers = _ask_float("Daily exposure (passing customers)", 0.0, 100000.0)
    conversion_rate = _ask_float("In-store conversion rate, decimal (benchmark 0.10-0.35)", 0.0, 1.0)

    print("\n--- Cost parameters (rates as decimals, e.g. 0.30 = 30%) ---")
    ingredient_cost_ratio = _ask_float("Ingredient cost ratio (benchmark 0.25-0.35)", 0.0, 1.0)
    packaging_cost_ratio = _ask_float("Packaging cost ratio (benchmark 0.02-0.06)", 0.0, 1.0)
    monthly_rent = _ask_float("Monthly rent", 0.0, 1e8)
    monthly_labor_cost = _ask_float("Monthly core labor cost", 0.0, 1e8)
    monthly_marketing_cost = _ask_float("Monthly marketing cost", 0.0, 1e8)
    commission_rate = _ask_float("Platform commission rate (benchmark 0-0.20)", 0.0, 1.0)
    platform_fee_rate = _ask_float("Platform service fee rate (benchmark 0-0.08)", 0.0, 1.0)
    initial_investment = _ask_float("Initial investment", 0.0, 1e9)

    project = Project(
        name=name,
        city=city,
        area=area,
        business_circle_type=business_circle_type,
        longitude=longitude,
        latitude=latitude,
        categories=categories,
        avg_item_price=avg_item_price,
        daily_customers=daily_customers,
        conversion_rate=conversion_rate,
        ingredient_cost_ratio=ingredient_cost_ratio,
        packaging_cost_ratio=packaging_cost_ratio,
        monthly_rent=monthly_rent,
        monthly_labor_cost=monthly_labor_cost,
        monthly_marketing_cost=monthly_marketing_cost,
        commission_rate=commission_rate,
        platform_fee_rate=platform_fee_rate,
        initial_investment=initial_investment,
    )
    print("\nChecking inputs...")
    _print_checks(project)
    return project


def _adjust_parameters(project: Project) -> Project:
    print("\n--- Scenario parameters ---")
    subsidy = _ask_float(
        "Platform subsidy rate", 0.0, 0.5, default=project.platform_subsidy_rate
    )
    elasticity = _ask_float(
        "Price elasticity coefficient", 0.0, 5.0, default=project.price_elasticity
    )
    influence = _ask_float(
        "Category influence factor", 0.0, 3.0, default=project.category_influence_factor
    )
    return replace(
        project,
        platform_subsidy_rate=subsidy,
        price_elasticity=elasticity,
        category_influence_factor=influence,
    )


def _run_analysis(project: Project) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    prediction = predict_daily_orders(project)
    analysis = analyze_costs_and_profits(project, prediction)
    analysis.update(perform_sensitivity_analysis(project, analysis))
    return prediction, analysis


def _format_payback(value: float) -> str:
    if value == float("inf"):
        return "Never pays back"
    return f"{value:.1f} months"


def _show_results(project: Project, prediction: Dict[str, Any], analysis: Dict[str, Any]) -> None:
    print(f"\n==================== Results: {project.name} ====================")
    print(f"Average daily orders      : {analysis['predicted_daily_orders']:.1f}")
    print(f"Average item price        : {analysis['avg_item_price']:.2f}")
    print(f"Customer unit price       : {analysis['customer_unit_price']:.2f}")
    print(f"Gross profit margin       : {analysis['gross_profit_margin']:.1f}%")
    print(f"Monthly net profit        : {analysis['net_profit']:,.2f}")
    print(f"Payback period            : {_format_payback(analysis['payback_period_months'])}")
    be = analysis["break_even_daily_orders"]
    be_text = f"{be:.1f} orders/day" if be != float("inf") else "Not reachable"
    print(f"Break-even daily orders   : {be_text}")

    curves = prediction["period_curves"]
    print("\nDemand fluctuation curves (average orders/day):")
    print(f"  Weekday : {curves['weekday_orders']:.1f}")
    print(f"  Weekend : {curves['weekend_orders']:.1f}")
    print(f"  Holiday : {curves['holiday_orders']:.1f}")

    print("\nSensitivity ranking (net profit swing for +/-10% change):")
    for rank, (factor, swing) in enumerate(analysis["sensitivity_analysis"], start=1):
        print(f"  {rank:>2}. {factor:<26} {swing:,.2f}")

    print("\nImprovement suggestions:")
    for index, text in enumerate(analysis["suggestions"], start=1):
        print(f"  {index}. {text}")
    print("=" * 66)


def _choose_from_list(items: List[str], label: str) -> Optional[str]:
    if not items:
        print("  No items available.")
        return None
    for index, item in enumerate(items, start=1):
        print(f"  {index}. {item}")
    raw = input(f"{label} (number or name, blank to cancel): ").strip()
    if not raw:
        return None
    if raw.isdigit() and 1 <= int(raw) <= len(items):
        return items[int(raw) - 1]
    return raw


def _handle_load(session: Session) -> None:
    files = list_project_files()
    print(f"Projects in {PROJECTS_DIR}:")
    choice = _choose_from_list(files, "Select project")
    if choice is None:
        return
    session.project = load_project(choice)
    session.analysis = None
    print(f"Loaded project '{session.project.name}'.")
    _print_checks(session.project)


def _handle_import(session: Session) -> None:
    path_text = _ask_text("CSV file path", default=str(TEMPLATE_CSV_PATH))
    projects = import_projects_from_csv(path_text)
    if not projects:
        print("No project rows found in the CSV file.")
        return
    session.imported = projects
    print(f"Imported {len(projects)} project(s):")
    choice = _choose_from_list([p.name for p in projects], "Select project to work on")
    if choice is None:
        return
    selected = next(p for p in projects if p.name == choice)
    session.project = selected
    session.analysis = None
    print(f"Current project set to '{selected.name}'.")
    _print_checks(selected)


def run_cli() -> None:
    session = Session()
    print("Satellite Store Business Planning and Forecasting System")
    while True:
        print(MENU_TEXT)
        choice = input("Select an option: ").strip()

        try:
            if choice == "1":
                session.project = _input_new_project()
                session.analysis = None
                print(f"Project '{session.project.name}' created.")
            elif choice == "2":
                _handle_load(session)
            elif choice == "3":
                if session.project is None:
                    print("No project to save.")
                else:
                    path = save_project(session.project)
                    print(f"Project saved to {path}")
            elif choice == "4":
                _handle_import(session)
            elif choice == "5":
                if session.project is None:
                    print("Create or load a project first.")
                else:
                    session.project = _adjust_parameters(session.project)
                    session.analysis = None
                    print("Scenario parameters updated.")
            elif choice == "6":
                if session.project is None:
                    print("Create or load a project first.")
                else:
                    prediction, analysis = _run_analysis(session.project)
                    session.analysis = analysis
                    _show_results(session.project, prediction, analysis)
            elif choice == "7":
                if session.project is None:
                    print("Create or load a project first.")
                else:
                    if session.analysis is None:
                        _, session.analysis = _run_analysis(session.project)
                    report_path = generate_md_report(session.project, session.analysis)
                    print(f"Feasibility report written to {report_path}")
            elif choice == "8":
                if session.project is None:
                    print("Create or load a project first.")
                else:
                    _print_checks(session.project)
            elif choice == "0":
                print("Goodbye.")
                return
            else:
                print("Unknown option.")
        except (ValueError, KeyError, OSError) as exc:
            print(f"Error: {exc}")


def main() -> int:
    try:
        run_cli()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
