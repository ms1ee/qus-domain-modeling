"""Interactive command-line interface for the store planning tool."""
from __future__ import annotations

import sys
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import (
    DEFAULT_CATEGORY_INFLUENCE,
    DEFAULT_PRICE_ELASTICITY,
    DEFAULT_SUBSIDY_RATE,
    predict_with_parameters,
)
from ..core.csv_importer import TEMPLATE_PATH, import_csv, parse_number
from ..core.project_models import Project
from ..core.project_store import PROJECTS_DIR, list_projects, load_project, save_project
from ..core.validation import (
    KNOWN_BUSINESS_CIRCLE_TYPES,
    check_project,
    compare_with_benchmarks,
    validate_categories,
    validate_field,
)
from .report_generator import EVALUATION_DIR, generate_md_report

MENU = """
==== Satellite Store Business Planning and Forecasting ====
 1. Create new project
 2. Load project (JSON)
 3. Save current project
 4. List saved projects
 5. Import projects from CSV
 6. Adjust forecast parameters (subsidy, elasticity, category influence)
 7. Run forecast and cost analysis
 8. Export feasibility report (Markdown)
 9. Show validation and benchmark check
 0. Exit
"""


@dataclass
class Session:
    project: Optional[Project] = None
    subsidy_rate: float = DEFAULT_SUBSIDY_RATE
    price_elasticity: float = DEFAULT_PRICE_ELASTICITY
    category_influence: float = DEFAULT_CATEGORY_INFLUENCE
    analysis: Optional[Dict[str, object]] = None


# ---------- input helpers ----------

def _ask_text(label: str, default: Optional[str] = None) -> str:
    suffix = f" [{default}]" if default not in (None, "") else ""
    answer = input(f"{label}{suffix}: ").strip()
    if answer == "" and default is not None:
        return default
    return answer


def _ask_number(field: str, label: str, default: Optional[float] = None) -> float:
    while True:
        default_text = None if default is None else f"{default}"
        raw = _ask_text(label, default_text)
        try:
            value = parse_number(raw, field)
        except ValueError as exc:
            print(f"  Invalid: {exc}")
            continue
        message = validate_field(field, value)
        if message:
            print(f"  Invalid: {message}")
            continue
        return value


def _parse_categories(text: str) -> Dict[str, float]:
    result: Dict[str, float] = {}
    for part in text.split(","):
        part = part.strip()
        if not part:
            continue
        if ":" not in part:
            raise ValueError(f"'{part}' must look like name:ratio")
        name, value = part.rsplit(":", 1)
        result[name.strip()] = parse_number(value, f"category {name.strip()}")
    return result


def _ask_categories() -> Dict[str, float]:
    while True:
        text = _ask_text("Category proportions (name:ratio, comma separated, e.g. Rice:0.5,Noodles:0.3,Drinks:0.2)")
        try:
            categories = _parse_categories(text)
        except ValueError as exc:
            print(f"  Invalid: {exc}")
            continue
        errors = validate_categories(categories)
        if errors:
            for message in errors:
                print(f"  Invalid: {message}")
            continue
        return categories


def _print_check(project: Project) -> None:
    errors, warnings = check_project(project)
    for message in errors:
        print(f"  ERROR: {message}")
    for message in warnings:
        print(f"  WARNING: {message}")
    if not errors and not warnings:
        print("  Validation passed with no warnings.")


def _fmt(value: float, digits: int = 2) -> str:
    if value == float("inf"):
        return "not reachable"
    return f"{value:,.{digits}f}"


# ---------- actions ----------

def create_project_interactive() -> Project:
    print("\n-- New project (parameters are entered in the standard order) --")
    name = _ask_text("Store / project name")
    city = _ask_text("City")
    area = _ask_text("Region (area)")
    print(f"  Standard business district types: {', '.join(KNOWN_BUSINESS_CIRCLE_TYPES)}")
    business_type = _ask_text("Business district type", "commercial")
    longitude = _ask_number("longitude", "Longitude (degrees)", 0.0)
    latitude = _ask_number("latitude", "Latitude (degrees)", 0.0)
    categories = _ask_categories()
    avg_item_price = _ask_number("avg_item_price", "Average customer unit price (CNY)", 30.0)
    daily_customers = _ask_number("daily_customers", "Daily customer flow (people/day)", 800.0)
    conversion_rate = _ask_number("conversion_rate", "Order conversion rate (0-1, e.g. 0.3)", 0.3)
    ingredient_cost_ratio = _ask_number("ingredient_cost_ratio", "Ingredient cost ratio (e.g. 0.3)", 0.3)
    packaging_cost_ratio = _ask_number("packaging_cost_ratio", "Packaging cost ratio (e.g. 0.04)", 0.04)
    monthly_rent = _ask_number("monthly_rent", "Monthly rent (CNY)", 20000.0)
    monthly_labor_cost = _ask_number("monthly_labor_cost", "Monthly core personnel labor cost (CNY)", 25000.0)
    monthly_marketing_cost = _ask_number("monthly_marketing_cost", "Monthly marketing cost (CNY)", 3000.0)
    commission_rate = _ask_number("commission_rate", "Delivery commission rate (e.g. 0.1)", 0.1)
    platform_fee_rate = _ask_number("platform_fee_rate", "Platform fee rate (e.g. 0.06)", 0.06)
    initial_investment = _ask_number("initial_investment", "Initial investment (CNY)", 300000.0)
    project = Project(
        name=name,
        city=city,
        area=area,
        business_circle_type=business_type,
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
    print("\nConsistency and benchmark prompts:")
    _print_check(project)
    return project


def _set_project(session: Session, project: Project) -> None:
    session.project = project
    session.analysis = None


def action_create(session: Session) -> None:
    _set_project(session, create_project_interactive())
    print(f"Project '{session.project.name}' created. Save it with option 3.")


def action_load(session: Session) -> None:
    files = list_projects()
    if files:
        print("Saved projects:")
        for path in files:
            print(f"  - {path.stem}")
    target = _ask_text("Project name or JSON file path")
    if not target:
        print("Nothing loaded.")
        return
    project = load_project(target)
    _set_project(session, project)
    print(f"Loaded '{project.name}' from {project.file_path}")


def action_save(session: Session) -> None:
    if session.project is None:
        print("No project loaded.")
        return
    path = save_project(session.project)
    print(f"Saved to {path}")


def action_list(_: Session) -> None:
    files = list_projects()
    if not files:
        print(f"No saved projects in {PROJECTS_DIR}")
        return
    for path in files:
        print(f"  - {path}")


def action_import(session: Session) -> None:
    source = _ask_text("CSV file path", str(TEMPLATE_PATH))
    result = import_csv(source)
    print(f"Import status: {result.status} ({len(result.projects)} project(s) imported)")
    for message in result.errors:
        print(f"  ERROR: {message}")
    for message in result.warnings:
        print(f"  WARNING: {message}")
    if not result.projects:
        return
    for index, (project, metrics) in enumerate(zip(result.projects, result.key_metrics), start=1):
        print(f"  [{index}] {project.name}: " + ", ".join(
            f"{k}={v}" for k, v in metrics.items() if k != "store"))
        save_project(project)
    print(f"Saved {len(result.projects)} project file(s) to {PROJECTS_DIR}")
    choice = _ask_text("Select the store to work with (number, blank to skip)", "")
    if choice:
        index = int(choice) - 1
        if 0 <= index < len(result.projects):
            _set_project(session, result.projects[index])
            print(f"Working with '{session.project.name}'.")
        else:
            print("Invalid selection.")


def action_adjust(session: Session) -> None:
    session.subsidy_rate = _ask_number_range("Platform subsidy rate (0-0.5)", session.subsidy_rate, 0.0, 0.5)
    session.price_elasticity = _ask_number_range("Price elasticity coefficient (0-5)", session.price_elasticity, 0.0, 5.0)
    session.category_influence = _ask_number_range("Category influence factor (0.5-1.5)", session.category_influence, 0.5, 1.5)
    session.analysis = None
    print("Forecast parameters updated.")


def _ask_number_range(label: str, default: float, low: float, high: float) -> float:
    while True:
        raw = _ask_text(label, f"{default}")
        try:
            value = parse_number(raw, label)
        except ValueError as exc:
            print(f"  Invalid: {exc}")
            continue
        if low <= value <= high:
            return value
        print(f"  Invalid: value must be between {low:g} and {high:g}")


def run_analysis(session: Session) -> Dict[str, object]:
    if session.project is None:
        raise ValueError("no project loaded")
    prediction = predict_with_parameters(
        session.project,
        subsidy_rate=session.subsidy_rate,
        price_elasticity=session.price_elasticity,
        category_influence=session.category_influence,
    )
    analysis = analyze_costs_and_profits(session.project, prediction)
    analysis.update(perform_sensitivity_analysis(session.project, analysis))
    session.analysis = analysis
    return analysis


def print_results(analysis: Dict[str, object]) -> None:
    print("\n-- Key performance indicators --")
    print(f"  Average daily orders : {_fmt(float(analysis['predicted_daily_orders']), 1)} orders/day")
    print(f"  Customer unit price  : {_fmt(float(analysis['avg_item_price']))} CNY")
    print(f"  Gross profit margin  : {float(analysis['gross_profit_margin']):.2%}")
    print(f"  Net profit           : {_fmt(float(analysis['net_profit']))} CNY/month")
    payback = float(analysis["payback_period_months"])
    payback_text = "never (no positive net profit)" if payback == float("inf") else f"{payback:,.1f} months"
    print(f"  Payback period       : {payback_text}")
    print(f"  Break-even volume    : {_fmt(float(analysis['break_even_order_volume']), 1)} orders/day")
    print(f"  Break-even revenue   : {_fmt(float(analysis['break_even_revenue']))} CNY/month")

    print("\n-- Break-even scenarios (monthly) --")
    for s in analysis["break_even_scenarios"]:
        print(f"  {float(s['volume_ratio']):>5.0%}  orders {_fmt(float(s['order_volume']), 1):>10}  "
              f"revenue {_fmt(float(s['total_revenue'])):>14}  cost {_fmt(float(s['total_cost'])):>14}  "
              f"profit {_fmt(float(s['profit'])):>14}")

    print("\n-- Sensitivity ranking (net profit swing, +/-10%) --")
    for rank, (name, swing) in enumerate(analysis.get("sensitivity_analysis", []), start=1):
        print(f"  {rank:>2}. {name:<24} {_fmt(float(swing))} CNY/month")

    print("\n-- Improvement suggestions --")
    for i, text in enumerate(analysis.get("suggestions", []), start=1):
        print(f"  {i}. {text}")


def action_run(session: Session) -> None:
    if session.project is None:
        print("No project loaded.")
        return
    analysis = run_analysis(session)
    print_results(analysis)


def action_export(session: Session) -> None:
    if session.project is None:
        print("No project loaded.")
        return
    analysis = session.analysis or run_analysis(session)
    path = generate_md_report(session.project, analysis)
    print(f"Feasibility report written to {path}")
    print(f"Break-even chart written to {EVALUATION_DIR / (session.project.name + '_break_even_chart.png')}")


def action_validate(session: Session) -> None:
    if session.project is None:
        print("No project loaded.")
        return
    _print_check(session.project)
    print("\nBenchmark comparison:")
    for row in compare_with_benchmarks(session.project):
        print(f"  {row['metric']:<24} value {float(row['value']):.2%}  "
              f"benchmark {float(row['low']):.0%}-{float(row['high']):.0%}  -> {row['status']}")


ACTIONS = {
    "1": action_create,
    "2": action_load,
    "3": action_save,
    "4": action_list,
    "5": action_import,
    "6": action_adjust,
    "7": action_run,
    "8": action_export,
    "9": action_validate,
}


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Run the interactive menu loop. Returns the process exit code."""
    session = Session()
    print("Satellite Store Business Planning and Forecasting System")
    while True:
        print(MENU)
        try:
            choice = _ask_text("Select an option", "0")
            if choice == "0":
                print("Goodbye.")
                return 0
            action = ACTIONS.get(choice)
            if action is None:
                print("Unknown option.")
                continue
            action(session)
        except (EOFError, KeyboardInterrupt):
            print("\nGoodbye.")
            return 0
        except Exception as exc:  # keep the menu alive on user errors
            print(f"Error: {exc}")


if __name__ == "__main__":
    sys.exit(main())
