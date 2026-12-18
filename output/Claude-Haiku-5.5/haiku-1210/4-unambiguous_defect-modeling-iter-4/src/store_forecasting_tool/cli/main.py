"""Interactive command-line interface for the store forecasting tool."""

import re
from typing import Any, Callable, Dict, List, Optional

from ..analysis.cost_analyzer import (
    analyze_costs_and_profits,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import (
    DEFAULT_CATEGORY_INFLUENCE_FACTOR,
    DEFAULT_PRICE_ELASTICITY,
    DEFAULT_SUBSIDY_RATE,
    predict_daily_orders,
)
from ..core.csv_importer import TEMPLATE_PATH, import_projects_from_csv, parse_category_text
from ..core.project_models import Project, list_saved_projects
from ..core.validation import BENCHMARKS, RULE_INDEX, check_range
from .report_generator import EVALUATION_DIR, generate_md_report

RATIO_METRICS = {"ingredient_cost_ratio", "packaging_cost_ratio", "conversion_rate",
                 "commission_rate", "platform_fee_rate"}

MENU_TEXT = """
==== Satellite Store Business Planning & Forecasting ====
1. Create new project
2. Load project
3. Save current project
4. Import projects from CSV
5. Adjust forecast settings
6. Run forecast and cost analysis
7. Export feasibility report (Markdown)
8. Show validation and benchmark notes
0. Exit
"""


def _prompt(text: str) -> str:
    return input(text).strip()


def _ask_text(label: str, default: Optional[str] = None) -> str:
    while True:
        hint = f" [{default}]" if default else ""
        value = _prompt(f"{label}{hint}: ")
        if value:
            return value
        if default:
            return default
        print("  A value is required.")


def _ask_number(label: str, metric: Optional[str] = None, default: Optional[float] = None) -> float:
    while True:
        hint = f" [{default:g}]" if default is not None else ""
        bench = BENCHMARKS.get(metric or "")
        bench_hint = f" (benchmark {bench.value:.0%})" if bench and metric in RATIO_METRICS else ""
        raw = _prompt(f"{label}{bench_hint}{hint}: ")
        if not raw:
            if default is not None:
                return float(default)
            print("  A value is required.")
            continue
        is_percent = raw.endswith("%")
        try:
            value = float(raw.rstrip("%").replace(",", ""))
        except ValueError:
            print("  Please enter a number.")
            continue
        if is_percent:
            value /= 100.0
        elif metric in RATIO_METRICS and 1.0 < value <= 100.0:
            value /= 100.0
            print(f"  Interpreted {raw} as {value:.4f}.")
        message = check_range(metric, value) if metric in RULE_INDEX else None
        if message:
            print(f"  {message}")
            continue
        return value


def _ask_bounded(label: str, low: float, high: float, default: float) -> float:
    while True:
        value = _ask_number(f"{label} ({low:g} to {high:g})", default=default)
        if low <= value <= high:
            return value
        print(f"  Value must be between {low:g} and {high:g}.")


def _ask_categories() -> Dict[str, float]:
    print("Category composition, e.g. 'Rice meals:0.5;Snacks:0.2;Drinks:0.3'. Blank to skip.")
    while True:
        raw = _prompt("Categories: ")
        if not raw:
            return {}
        try:
            categories = parse_category_text(raw)
        except ValueError as exc:
            print(f"  {exc}")
            continue
        total = sum(categories.values())
        if abs(total - 1.0) > 0.01:
            print(f"  Proportions sum to {total:.1%}; expected 100%. Re-enter or accept by pressing Enter.")
            again = _prompt("Re-enter categories? (y/N): ").lower()
            if again == "y":
                continue
        return categories


def _require_project(state: Dict[str, Any]) -> Project:
    if state["project"] is None:
        raise ValueError("no project is loaded; create, load or import a project first")
    return state["project"]


def create_project(state: Dict[str, Any]) -> None:
    print("\n-- Create a new project --")
    name = _ask_text("Project / store name")
    city = _ask_text("City")
    area = _ask_text("Region / area")
    business_type = _ask_text(
        "Business district type (e.g. commercial, office, residential, university, transport)")
    longitude = _ask_number("Longitude", "longitude")
    latitude = _ask_number("Latitude", "latitude")
    categories = _ask_categories()
    avg_price = _ask_number("Average item price (CNY)", "avg_item_price")
    daily_customers = _ask_number("Daily passers-by exposure (people/day)", "daily_customers")
    conversion = _ask_number("Order conversion rate (0-1 or %)", "conversion_rate")
    ingredient = _ask_number("Ingredient cost ratio (share of price)", "ingredient_cost_ratio")
    packaging = _ask_number("Packaging cost ratio (share of price)", "packaging_cost_ratio")
    rent = _ask_number("Monthly rent (CNY)", "monthly_rent")
    labor = _ask_number("Monthly core labor cost (CNY)", "monthly_labor_cost")
    marketing = _ask_number("Monthly marketing cost (CNY)", "monthly_marketing_cost")
    commission = _ask_number("Commission rate (share of revenue)", "commission_rate")
    platform_fee = _ask_number("Delivery platform fee rate (share of revenue)", "platform_fee_rate")
    investment = _ask_number("Initial investment (CNY)", "initial_investment")

    project = Project(
        name=name, city=city, area=area, business_circle_type=business_type,
        longitude=longitude, latitude=latitude, categories=categories,
        avg_item_price=avg_price, daily_customers=daily_customers,
        conversion_rate=conversion, ingredient_cost_ratio=ingredient,
        packaging_cost_ratio=packaging, monthly_rent=rent, monthly_labor_cost=labor,
        monthly_marketing_cost=marketing, commission_rate=commission,
        platform_fee_rate=platform_fee, initial_investment=investment,
    )
    state["project"] = project
    state["analysis"] = None
    _print_validation(project)
    if _prompt("Save the project now? (Y/n): ").lower() != "n":
        print(f"Project saved to {project.save()}")


def _print_validation(project: Project) -> None:
    report = project.validate()
    for message in report["errors"]:
        print(f"  ERROR: {message}")
    for message in report["warnings"]:
        print(f"  WARNING: {message}")
    for message in report["benchmark_notes"]:
        print(f"  BENCHMARK: {message}")
    if not any(report.values()):
        print("  Validation passed with no notes.")


def load_project(state: Dict[str, Any]) -> None:
    files = list_saved_projects()
    if files:
        print("Saved projects:")
        for index, path in enumerate(files, start=1):
            print(f"  {index}. {path.stem}")
    else:
        print(f"No saved projects found in {EVALUATION_DIR.parent / 'src' / 'data' / 'projects'}.")
    raw = _prompt("Enter a number from the list or a project file path (blank to cancel): ")
    if not raw:
        return
    if raw.isdigit() and files and 1 <= int(raw) <= len(files):
        path = str(files[int(raw) - 1])
    else:
        path = raw
    state["project"] = Project.load(path)
    state["analysis"] = None
    print(f"Loaded project '{state['project'].name}'.")


def save_project(state: Dict[str, Any]) -> None:
    project = _require_project(state)
    print(f"Project saved to {project.save()}")


def import_csv(state: Dict[str, Any]) -> None:
    path = _ask_text("CSV file path", default=str(TEMPLATE_PATH))
    projects, job = import_projects_from_csv(path, TEMPLATE_PATH)
    print(f"Imported {job.record_count} record(s) from {job.source_file_path}.")
    if not projects:
        return
    for project in projects:
        print(f"  - {project.name} ({project.city}, {project.area})")
    if _prompt("Save imported projects to the projects folder? (Y/n): ").lower() != "n":
        for project in projects:
            print(f"  saved {project.save()}")
    state["project"] = projects[0]
    state["analysis"] = None
    print(f"First imported project '{projects[0].name}' is now the current project.")


def adjust_settings(state: Dict[str, Any]) -> None:
    settings = state["settings"]
    print("\n-- Forecast settings --")
    print(f"Current: subsidy {settings['subsidy_rate']:.1%}, elasticity "
          f"{settings['price_elasticity']:.2f}, category factor "
          f"{settings['category_influence_factor']:.2f}")
    subsidy_percent = _ask_bounded("Platform subsidy rate in %", 0.0, 90.0,
                                   settings["subsidy_rate"] * 100.0)
    settings["subsidy_rate"] = subsidy_percent / 100.0
    settings["price_elasticity"] = _ask_bounded("Price elasticity coefficient", 0.0, 5.0,
                                                settings["price_elasticity"])
    settings["category_influence_factor"] = _ask_bounded(
        "Category influence factor", 0.0, 3.0, settings["category_influence_factor"])
    state["analysis"] = None
    print("Settings updated.")


def _print_results(project: Project, prediction: Dict[str, Any], result: Dict[str, Any]) -> None:
    print("\n-- Key performance indicators --")
    payback = result["payback_period_months"]
    payback_text = "not recovered" if payback >= 999.0 else f"{payback:.1f} months"
    print(f"  Average daily orders : {result['predicted_daily_orders']:.1f} orders/day")
    print(f"  Customer unit price  : {result['avg_item_price']:.2f} CNY")
    print(f"  Gross profit margin  : {result['gross_profit_margin']:.1%}")
    print(f"  Net profit           : {result['net_profit']:,.2f} CNY/month")
    print(f"  Payback period       : {payback_text}")
    print("\n-- Order volume fluctuation (daily orders) --")
    for period, curve in prediction["fluctuation_curves"].items():
        peak = max(range(24), key=lambda h: curve[h])
        print(f"  {period:<8}: total {sum(curve):.1f}, peak {peak:02d}:00 ({curve[peak]:.2f}/h)")
    print("\n-- Sensitivity ranking (monthly net profit swing, CNY) --")
    for rank, (name, value) in enumerate(result["sensitivity_analysis"], start=1):
        print(f"  {rank:>2}. {name:<26} {value:>12,.2f}")
    print("\n-- Suggestions --")
    for index, text in enumerate(result["suggestions"], start=1):
        print(f"  {index}. {text}")


def run_analysis(state: Dict[str, Any]) -> Dict[str, Any]:
    project = _require_project(state)
    settings = dict(state["settings"])
    prediction = predict_daily_orders(
        project,
        subsidy_rate=settings["subsidy_rate"],
        price_elasticity=settings["price_elasticity"],
        category_influence_factor=settings["category_influence_factor"],
    )
    analysis = analyze_costs_and_profits(project, prediction)
    sensitivity = perform_sensitivity_analysis(project, analysis)
    result = {**analysis, **sensitivity, "prediction_settings": settings}
    state["analysis"] = result
    _print_results(project, prediction, result)
    return result


def export_report(state: Dict[str, Any]) -> None:
    project = _require_project(state)
    analysis = state["analysis"] or run_analysis(state)
    path = generate_md_report(project, analysis)
    print(f"Feasibility report written to {path}")
    print(f"Charts are stored in {EVALUATION_DIR}")


def show_validation(state: Dict[str, Any]) -> None:
    project = _require_project(state)
    _print_validation(project)


def main(argv: Optional[List[str]] = None) -> int:
    state: Dict[str, Any] = {
        "project": None,
        "analysis": None,
        "settings": {
            "subsidy_rate": DEFAULT_SUBSIDY_RATE,
            "price_elasticity": DEFAULT_PRICE_ELASTICITY,
            "category_influence_factor": DEFAULT_CATEGORY_INFLUENCE_FACTOR,
        },
    }
    handlers: Dict[str, Callable[[Dict[str, Any]], Any]] = {
        "1": create_project,
        "2": load_project,
        "3": save_project,
        "4": import_csv,
        "5": adjust_settings,
        "6": run_analysis,
        "7": export_report,
        "8": show_validation,
    }
    print("Satellite Store Business Planning and Forecasting System")
    while True:
        try:
            choice = _prompt(MENU_TEXT + "Select an option: ")
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        if choice == "0":
            print("Goodbye.")
            return 0
        handler = handlers.get(choice)
        if handler is None:
            print("Unknown option, please try again.")
            continue
        try:
            handler(state)
        except (ValueError, FileNotFoundError, OSError, KeyError) as exc:
            print(f"Error: {exc}")
