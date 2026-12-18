"""Interactive command-line entry point.

Run from the task root with:
    python -m src.store_forecasting_tool.cli.main
"""

from __future__ import annotations

from typing import Any, Dict, Optional, Tuple

from ..analysis.cost_analyzer import (
    NEVER_PAYBACK_MONTHS,
    analyze_costs_and_profits,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import predict_daily_orders
from ..core.csv_importer import TEMPLATE_PATH, extract_key_metrics, import_projects_from_csv
from ..core.project_models import Project
from ..core.project_storage import list_projects, load_project, save_project
from ..core.validation import validate_project
from .report_generator import generate_md_report

MENU = """
==== Satellite Store Business Planning and Forecasting ====
1. Create new project
2. Load project
3. Save current project
4. Import projects from CSV
5. Adjust forecasting parameters
6. Run analysis (KPIs, break-even, sensitivity)
7. Export Markdown feasibility report
0. Exit
"""


def _ask(prompt: str, default: Optional[str] = None) -> str:
    suffix = f" [{default}]" if default not in (None, "") else ""
    raw = input(f"{prompt}{suffix}: ").strip()
    if raw == "" and default is not None:
        return str(default)
    return raw


def _ask_float(prompt: str, default: Optional[float] = None) -> float:
    while True:
        raw = _ask(prompt, None if default is None else repr(default))
        try:
            return float(raw.replace(",", ""))
        except ValueError:
            print("Please enter a valid number.")


def _ask_categories(default: str) -> Dict[str, float]:
    print("Enter category ratios as name:ratio pairs separated by commas, e.g. main:0.6,drink:0.3,dessert:0.1")
    while True:
        raw = _ask("Categories", default)
        try:
            categories: Dict[str, float] = {}
            for item in raw.split(","):
                name, value = item.split(":")
                categories[name.strip()] = float(value)
            if categories:
                return categories
        except ValueError:
            pass
        print("Invalid category format.")


def _validate_and_report(project: Project) -> bool:
    try:
        warnings = validate_project(project)
    except ValueError as exc:
        print(f"Invalid parameters: {exc}")
        return False
    for warning in warnings:
        print(f"WARNING: {warning}")
    return True


def create_project() -> Optional[Project]:
    name = _ask("Project name")
    if not name:
        print("Project name is required.")
        return None
    city = _ask("City")
    area = _ask("Region (area)")
    business_type = _ask("Business circle type", "residential")
    longitude = _ask_float("Longitude", 0.0)
    latitude = _ask_float("Latitude", 0.0)
    categories = _ask_categories("main:0.6,drink:0.3,dessert:0.1")
    avg_price = _ask_float("Average item price", 30.0)
    daily_customers = _ask_float("Daily customers (exposure)", 300.0)
    conversion = _ask_float("In-store conversion rate (0-1)", 0.4)
    ingredient = _ask_float("Ingredient cost ratio (0-1)", 0.3)
    packaging = _ask_float("Packaging cost ratio (0-1)", 0.04)
    rent = _ask_float("Monthly rent", 15000.0)
    labor = _ask_float("Monthly labor cost", 30000.0)
    marketing = _ask_float("Monthly marketing cost", 3000.0)
    commission = _ask_float("Commission rate (0-1)", 0.18)
    platform_fee = _ask_float("Platform fee rate (0-1)", 0.03)
    investment = _ask_float("Initial investment", 300000.0)

    project = Project(
        name=name,
        city=city,
        area=area,
        business_circle_type=business_type,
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
    return project if _validate_and_report(project) else None


def run_analysis(project: Project) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    prediction = predict_daily_orders(project)
    results = analyze_costs_and_profits(project, prediction)
    results.update(perform_sensitivity_analysis(project, results))
    return prediction, results


def print_kpis(project: Project, prediction: Dict[str, Any], results: Dict[str, Any]) -> None:
    payback = results["payback_period_months"]
    payback_text = "Never" if payback >= NEVER_PAYBACK_MONTHS else f"{payback:.1f} months"
    print(f"\n--- KPIs for {project.name} ---")
    print(f"Average daily orders : {results['predicted_daily_orders']:.1f}")
    print(f"Customer unit price  : {results['avg_item_price']:.2f}")
    print(f"Gross profit margin  : {results['gross_profit_margin']:.1%}")
    print(f"Monthly net profit   : {results['net_profit']:,.2f}")
    print(f"Payback period       : {payback_text}")
    print("\nOrder volume by period (daily):")
    print(f"  Weekday: {prediction['weekday_orders']:.1f}  Weekend: {prediction['weekend_orders']:.1f}  "
          f"Holiday: {prediction['holiday_orders']:.1f}")
    print("\nWeekly curve:")
    for day, value in prediction["weekly_curve"].items():
        print(f"  {day}: {value:.1f}")
    print("\nBreak-even:")
    be = results["break_even_daily_orders"]
    print(f"  Break-even volume: {'Not reachable' if be == float('inf') else f'{be:.1f} orders/day'}")
    print("\nSensitivity ranking (net profit change per +10%):")
    for factor, value in results["sensitivity_analysis"]:
        print(f"  {factor:<24} {value:+.2%}")
    print("\nSuggestions:")
    for suggestion in results["suggestions"]:
        print(f"  - {suggestion}")


def _adjust_parameters(project: Project) -> None:
    project.subsidy_rate = _ask_float("Platform subsidy rate (0-0.5)", project.subsidy_rate)
    project.price_elasticity = _ask_float("Price elasticity coefficient", project.price_elasticity)
    project.category_influence_factor = _ask_float(
        "Category influence factor (0.5-1.5)", project.category_influence_factor
    )
    _validate_and_report(project)


def _import_flow() -> Optional[Project]:
    path = _ask("CSV file path", str(TEMPLATE_PATH))
    projects = import_projects_from_csv(path)
    if not projects:
        print("No project rows found in the CSV file.")
        return None

    valid: list = []
    for index, project in enumerate(projects, start=1):
        metrics = extract_key_metrics(project)
        print(
            f"[{index}] {metrics['name']} | {metrics['city']} {metrics['business_circle_type']} | "
            f"price={metrics['avg_item_price']:.2f} customers={metrics['daily_customers']:.0f} "
            f"conv={metrics['conversion_rate']:.2f} main={metrics['main_category']}"
        )
        try:
            warnings = validate_project(project)
            for warning in warnings:
                print(f"    WARNING: {warning}")
            valid.append(project)
        except ValueError as exc:
            print(f"    Skipped (invalid): {exc}")

    if not valid:
        return None
    if _ask("Save all valid imported projects? (y/n)", "n").lower().startswith("y"):
        for project in valid:
            print(f"Saved to {save_project(project)}")

    choice = _ask("Enter index to load as current project (blank to skip)", "")
    if choice.isdigit() and 1 <= int(choice) <= len(projects):
        selected = projects[int(choice) - 1]
        if selected in valid:
            return selected
        print("Selected project is invalid.")
    return None


def main() -> int:
    current: Optional[Project] = None
    while True:
        print(MENU)
        if current is not None:
            print(f"Current project: {current.name}")
        try:
            choice = input("Select an option: ").strip()
            if choice == "0":
                print("Goodbye.")
                return 0

            if choice == "1":
                new_project = create_project()
                if new_project is not None:
                    current = new_project
                    print(f"Project saved to {save_project(current)}")

            elif choice == "2":
                names = list_projects()
                if names:
                    print("Saved projects: " + ", ".join(names))
                name = _ask("Project name or file path")
                if name:
                    current = load_project(name)
                    print(f"Loaded project '{current.name}'.")

            elif choice == "3":
                if current is None:
                    print("No project loaded.")
                else:
                    print(f"Saved to {save_project(current)}")

            elif choice == "4":
                imported = _import_flow()
                if imported is not None:
                    current = imported
                    print(f"Current project set to '{current.name}'.")

            elif choice == "5":
                if current is None:
                    print("No project loaded.")
                else:
                    _adjust_parameters(current)

            elif choice == "6":
                if current is None:
                    print("No project loaded.")
                else:
                    prediction, results = run_analysis(current)
                    print_kpis(current, prediction, results)

            elif choice == "7":
                if current is None:
                    print("No project loaded.")
                else:
                    _, results = run_analysis(current)
                    report_path = generate_md_report(current, results)
                    print(f"Report written to {report_path}")

            else:
                print("Unknown option.")
        except (EOFError, KeyboardInterrupt):
            print("\nExiting.")
            return 0
        except (FileNotFoundError, ValueError, OSError, KeyError) as exc:
            print(f"Error: {exc}")


if __name__ == "__main__":
    raise SystemExit(main())
