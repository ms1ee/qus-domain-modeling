"""Command-line entry point.

Run from the task root with:  python -m src.store_forecasting_tool.cli.main
"""
from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Optional

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import (
    DEFAULT_CATEGORY_INFLUENCE,
    DEFAULT_PLATFORM_SUBSIDY_RATE,
    DEFAULT_PRICE_ELASTICITY,
    predict_daily_orders,
)
from ..core.csv_importer import TEMPLATE_PATH, import_projects_from_csv
from ..core.project_models import Project, parse_category_text, to_ratio
from ..core.project_storage import PROJECTS_DIR, list_project_files, load_project, save_project
from ..core.validation import validate_project
from .report_generator import EVALUATION_DIR, generate_md_report

MENU = """
==== Satellite Store Business Planning and Forecasting ====
 1. Create a new project (manual input)
 2. Import projects from CSV (template: src/data/template.csv)
 3. Load a project from JSON
 4. Save the current project to JSON
 5. Adjust operational parameters (subsidy, elasticity, category influence)
 6. Show project details and validation
 7. Run forecast and cost analysis (show KPIs)
 8. Export Markdown feasibility report
 0. Exit
"""


def _input(prompt: str) -> str:
    return input(prompt).strip()


def _ask_text(label: str, default: str = "", required: bool = False) -> str:
    while True:
        suffix = f" [{default}]" if default else ""
        value = _input(f"{label}{suffix}: ") or default
        if value or not required:
            return value
        print("This value is required.")


def _ask_number(label: str, default: Optional[float] = None, low: Optional[float] = None,
                high: Optional[float] = None, ratio: bool = False) -> float:
    while True:
        suffix = f" [{default:g}]" if default is not None else ""
        raw = _input(f"{label}{suffix}: ")
        if raw == "" and default is not None:
            value = float(default)
        else:
            try:
                value = to_ratio(raw) if ratio else float(raw.replace(",", ""))
            except ValueError:
                print("Please enter a valid number.")
                continue
        if low is not None and value < low:
            print(f"Value must be at least {low:g}.")
            continue
        if high is not None and value > high:
            print(f"Value must be at most {high:g}.")
            continue
        return value


def _ask_categories() -> Dict[str, float]:
    print("Enter category shares as name:share pairs, e.g. staple:0.4,drink:0.2,snack:0.4")
    while True:
        raw = _input("Categories: ")
        try:
            categories = parse_category_text(raw)
        except ValueError as exc:
            print(f"Invalid input: {exc}")
            continue
        if categories:
            return categories
        print("At least one category is required.")


def _print_messages(title: str, messages: List[str]) -> None:
    if not messages:
        return
    print(title)
    for message in messages:
        print(f"  - {message}")


def _create_project_interactive() -> Project:
    while True:
        print("\n-- Basic information --")
        name = _ask_text("Project name", required=True)
        city = _ask_text("City", required=True)
        area = _ask_text("Area / region")
        business_circle_type = _ask_text("Business district type (e.g. office, residential, core commercial)")
        longitude = _ask_number("Longitude", default=0.0, low=-180.0, high=180.0)
        latitude = _ask_number("Latitude", default=0.0, low=-90.0, high=90.0)
        categories = _ask_categories()

        print("\n-- Demand and pricing --")
        avg_item_price = _ask_number("Average item price", default=30.0, low=0.01)
        daily_customers = _ask_number("Daily customer exposure (passing traffic)", default=800.0, low=0.0)
        conversion_rate = _ask_number("Order conversion rate (e.g. 30 or 0.3)", default=0.30, low=0.0, high=1.0, ratio=True)

        print("\n-- Cost parameters --")
        ingredient = _ask_number("Ingredient cost ratio (e.g. 30 or 0.3)", default=0.30, low=0.0, high=1.0, ratio=True)
        packaging = _ask_number("Packaging cost ratio", default=0.05, low=0.0, high=1.0, ratio=True)
        rent = _ask_number("Monthly rent", default=8000.0, low=0.0)
        labor = _ask_number("Monthly core labor cost", default=15000.0, low=0.0)
        marketing = _ask_number("Monthly marketing cost", default=1500.0, low=0.0)
        commission = _ask_number("Delivery commission rate", default=0.10, low=0.0, high=1.0, ratio=True)
        platform_fee = _ask_number("Platform service fee rate", default=0.03, low=0.0, high=1.0, ratio=True)
        investment = _ask_number("Initial investment", default=300000.0, low=0.0)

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
            ingredient_cost_ratio=ingredient,
            packaging_cost_ratio=packaging,
            monthly_rent=rent,
            monthly_labor_cost=labor,
            monthly_marketing_cost=marketing,
            commission_rate=commission,
            platform_fee_rate=platform_fee,
            initial_investment=investment,
        )
        errors, warnings = validate_project(project)
        _print_messages("Errors:", errors)
        _print_messages("Warnings:", warnings)
        if errors:
            print("The project has errors and must be re-entered.")
            continue
        if _input("Keep this project? (y/n) [y]: ").lower() in ("", "y", "yes"):
            return project


def _current_project(state: dict) -> Optional[Project]:
    if state["project"] is None:
        print("No project loaded. Use option 1, 2 or 3 first.")
    return state["project"]


def _choose_from_list(items: List[Project]) -> Optional[Project]:
    if not items:
        print("No projects found.")
        return None
    for index, item in enumerate(items, start=1):
        print(f"  {index}. {item.name} ({item.city})")
    raw = _input("Select project number (blank to cancel): ")
    if not raw:
        return None
    try:
        return items[int(raw) - 1]
    except (ValueError, IndexError):
        print("Invalid selection.")
        return None


def _flow_import_csv(state: dict) -> None:
    raw = _input(f"CSV path [{TEMPLATE_PATH}]: ")
    path = Path(raw) if raw else TEMPLATE_PATH
    projects, messages = import_projects_from_csv(path)
    _print_messages("Import messages:", messages)
    print(f"Imported {len(projects)} valid project(s).")
    project = _choose_from_list(projects)
    if project is not None:
        state["project"] = project
        state["results"] = None
        print(f"Active project: {project.name}")


def _flow_load(state: dict) -> None:
    files = list_project_files()
    if not files:
        print(f"No project files found in {PROJECTS_DIR}.")
        raw = _input("Enter a JSON file path instead (blank to cancel): ")
        if not raw:
            return
        path = Path(raw)
    else:
        for index, file in enumerate(files, start=1):
            print(f"  {index}. {file.name}")
        raw = _input("Select file number or enter a path (blank to cancel): ")
        if not raw:
            return
        path = files[int(raw) - 1] if raw.isdigit() and 1 <= int(raw) <= len(files) else Path(raw)
    state["project"] = load_project(path)
    state["results"] = None
    print(f"Loaded project: {state['project'].name}")


def _flow_save(state: dict) -> None:
    project = _current_project(state)
    if project is None:
        return
    path = save_project(project)
    print(f"Saved to {path}")


def _flow_adjust(state: dict) -> None:
    settings = state["settings"]
    print("Press Enter to keep the current value.")
    settings["subsidy_rate"] = _ask_number(
        "Platform subsidy rate (e.g. 5 or 0.05)", default=settings["subsidy_rate"], low=0.0, high=1.0, ratio=True
    )
    settings["price_elasticity"] = _ask_number(
        "Price elasticity coefficient", default=settings["price_elasticity"], low=0.0
    )
    settings["category_influence"] = _ask_number(
        "Category influence factor", default=settings["category_influence"], low=0.0
    )
    state["results"] = None
    print("Settings updated. Re-run the analysis to apply them.")


def _flow_show(state: dict) -> None:
    project = _current_project(state)
    if project is None:
        return
    print(f"\nProject: {project.name}")
    for key, value in project.to_dict().items():
        print(f"  {key}: {value}")
    errors, warnings = validate_project(project)
    _print_messages("Errors:", errors)
    _print_messages("Warnings:", warnings)
    if not errors and not warnings:
        print("Validation passed with no warnings.")


def _run_analysis(state: dict) -> Optional[dict]:
    project = _current_project(state)
    if project is None:
        return None
    settings = state["settings"]
    prediction = predict_daily_orders(
        project,
        subsidy_rate=settings["subsidy_rate"],
        price_elasticity=settings["price_elasticity"],
        category_influence=settings["category_influence"],
    )
    results = analyze_costs_and_profits(project, prediction)
    results.update(perform_sensitivity_analysis(project, results))
    state["results"] = results
    state["prediction"] = prediction
    return results


def _flow_analyze(state: dict) -> None:
    results = _run_analysis(state)
    if results is None:
        return
    prediction = state["prediction"]
    print("\n==== Key Performance Indicators ====")
    print(f"  Average daily orders      : {results['predicted_daily_orders']:,.1f}")
    print(f"  Customer unit price       : {results['avg_item_price']:,.2f}")
    print(f"  Gross profit margin       : {results['gross_profit_margin']:.1%}")
    print(f"  Net profit (monthly)      : {results['net_profit']:,.2f}")
    print(f"  Payback period (months)   : {results['payback_period_months']:.1f}")
    print("\n==== Order fluctuation (STL-based) ====")
    for label, value in prediction["period_daily_orders"].items():
        print(f"  {label:<10}: {value:,.1f} orders/day")
    print("\n==== Break-even ====")
    break_even = results["break_even_monthly_orders"]
    if break_even >= 999999.0:
        print("  Break-even not reachable with current unit economics.")
    else:
        print(f"  Break-even monthly orders : {break_even:,.1f}")
        print(f"  Break-even daily orders   : {results['break_even_daily_orders']:,.1f}")
    print("\n==== Sensitivity ranking (impact on monthly net profit) ====")
    for rank, (name, value) in enumerate(results["sensitivity_analysis"], start=1):
        print(f"  {rank:>2}. {name:<24} {value:,.2f}")
    print("\n==== Optimization suggestions ====")
    for index, suggestion in enumerate(results["suggestions"], start=1):
        print(f"  {index}. {suggestion}")


def _flow_export(state: dict) -> None:
    project = _current_project(state)
    if project is None:
        return
    results = state["results"] or _run_analysis(state)
    if results is None:
        return
    path = generate_md_report(project, results)
    print(f"Report written to {path}")
    print(f"Evaluation folder: {EVALUATION_DIR}")


def main() -> int:
    state = {
        "project": None,
        "results": None,
        "prediction": None,
        "settings": {
            "subsidy_rate": DEFAULT_PLATFORM_SUBSIDY_RATE,
            "price_elasticity": DEFAULT_PRICE_ELASTICITY,
            "category_influence": DEFAULT_CATEGORY_INFLUENCE,
        },
    }
    actions = {
        "1": lambda: _set_project(state, _create_project_interactive()),
        "2": lambda: _flow_import_csv(state),
        "3": lambda: _flow_load(state),
        "4": lambda: _flow_save(state),
        "5": lambda: _flow_adjust(state),
        "6": lambda: _flow_show(state),
        "7": lambda: _flow_analyze(state),
        "8": lambda: _flow_export(state),
    }
    while True:
        print(MENU)
        try:
            choice = _input("Select an option: ")
            if choice == "0":
                print("Goodbye.")
                return 0
            action = actions.get(choice)
            if action is None:
                print("Unknown option.")
                continue
            action()
        except (EOFError, KeyboardInterrupt):
            print("\nExiting.")
            return 0
        except (ValueError, OSError, KeyError, IndexError) as exc:
            print(f"Error: {exc}")


def _set_project(state: dict, project: Project) -> None:
    state["project"] = project
    state["results"] = None
    print(f"Active project: {project.name}")


if __name__ == "__main__":
    raise SystemExit(main())
