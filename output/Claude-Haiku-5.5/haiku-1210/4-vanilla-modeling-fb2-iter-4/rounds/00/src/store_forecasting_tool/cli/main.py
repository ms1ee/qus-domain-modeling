"""Interactive command-line interface for the store forecasting tool."""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from typing import Any, Callable, Dict, Optional

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.csv_importer import extract_key_metrics, import_projects_from_csv
from ..core.paths import PROJECTS_DIR, TEMPLATE_CSV_PATH
from ..core.project_io import list_project_files, load_project, save_project
from ..core.project_models import Project, parse_categories_text
from ..core.validation import (
    check_value_range,
    compare_with_benchmarks,
    has_errors,
    validate_project,
)
from .report_generator import generate_md_report

MENU = """
==== Satellite Store Business Planning and Forecasting ====
 1. Create new project
 2. Load project
 3. Save current project
 4. Import projects from CSV (template: src/data/template.csv)
 5. Validate current project
 6. Adjust forecast parameters
 7. Run analysis (KPIs, break-even, sensitivity, suggestions)
 8. Export feasibility report (Markdown)
 0. Exit
"""


@dataclass
class Session:
    project: Optional[Project] = None
    analysis: Optional[Dict[str, Any]] = None


# ---------------------------------------------------------------- input helpers
def _ask(prompt: str, default: Optional[str] = None) -> str:
    hint = f" [{default}]" if default not in (None, "") else ""
    raw = input(f"{prompt}{hint}: ").strip()
    if not raw and default is not None:
        return str(default)
    return raw


def _ask_text(prompt: str, default: Optional[str] = None) -> str:
    while True:
        raw = _ask(prompt, default)
        if raw:
            return raw
        print("  A value is required.")


def _ask_float(prompt: str, field_name: str, default: Optional[float] = None) -> float:
    while True:
        raw = _ask(prompt, None if default is None else f"{default:g}")
        try:
            value = float(raw)
        except ValueError:
            print("  Please enter a numeric value.")
            continue
        message = check_value_range(field_name, value)
        if message:
            print(f"  {message}")
            continue
        return value


def _ask_yes_no(prompt: str, default: bool = False) -> bool:
    suffix = "Y/n" if default else "y/N"
    raw = input(f"{prompt} [{suffix}]: ").strip().lower()
    if not raw:
        return default
    return raw in ("y", "yes")


def _print_messages(messages) -> None:
    if not messages:
        print("No validation issues found.")
        return
    for message in messages:
        print(f"  {message}")


def _require_project(session: Session) -> Optional[Project]:
    if session.project is None:
        print("No active project. Create, load or import a project first.")
    return session.project


# ---------------------------------------------------------------- actions
def create_project_interactive(session: Session) -> None:
    print("\n--- Create new project ---")
    name = _ask_text("Store name")
    city = _ask_text("City")
    area = _ask_text("Region (area)")
    business_circle_type = _ask_text(
        "Business district type (e.g. commercial, office, residential, university, transport)",
        "commercial",
    )
    longitude = _ask_float("Longitude", "longitude")
    latitude = _ask_float("Latitude", "latitude")
    categories = _ask_categories()
    avg_item_price = _ask_float("Average item price (CNY)", "avg_item_price", 35)
    daily_customers = _ask_float("Daily passenger flow near the store", "daily_customers", 800)
    conversion_rate = _ask_float("Order conversion rate (0-1)", "conversion_rate", 0.4)
    ingredient_cost_ratio = _ask_float("Ingredient cost ratio (0-1, e.g. 0.32)", "ingredient_cost_ratio", 0.32)
    packaging_cost_ratio = _ask_float("Packaging cost ratio (0-1)", "packaging_cost_ratio", 0.05)
    monthly_rent = _ask_float("Monthly rent (CNY)", "monthly_rent", 30000)
    monthly_labor_cost = _ask_float("Monthly labor cost (CNY)", "monthly_labor_cost", 45000)
    monthly_marketing_cost = _ask_float("Monthly marketing cost (CNY)", "monthly_marketing_cost", 8000)
    commission_rate = _ask_float("Commission rate (0-1)", "commission_rate", 0.18)
    platform_fee_rate = _ask_float("Platform fee rate (0-1)", "platform_fee_rate", 0.06)
    initial_investment = _ask_float("Initial investment (CNY)", "initial_investment", 600000)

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
    messages = validate_project(project)
    _print_messages(messages)
    if has_errors(messages) and not _ask_yes_no("Keep the project despite the errors?", False):
        print("Project discarded.")
        return
    session.project = project
    session.analysis = None
    print(f"Project '{project.name}' created. Save it with option 3.")


def _ask_categories() -> Dict[str, float]:
    while True:
        raw = _ask_text("Categories as name:ratio pairs separated by ';' (ratios sum to 1)")
        try:
            categories = parse_categories_text(raw)
        except ValueError as exc:
            print(f"  {exc}")
            continue
        if not categories:
            print("  At least one category is required.")
            continue
        total = sum(categories.values())
        if abs(total - 1.0) > 0.01:
            print(f"  Category ratios sum to {total:.2f}; they must sum to 1.00. Please re-enter.")
            continue
        return categories


def load_project_interactive(session: Session) -> None:
    files = list_project_files()
    if files:
        print("Saved projects:")
        for index, path in enumerate(files, start=1):
            print(f"  {index}. {path.stem}")
    else:
        print(f"No saved projects in {PROJECTS_DIR}.")
    target = _ask_text("Project name, file path or index")
    if target.isdigit() and files and 1 <= int(target) <= len(files):
        target = str(files[int(target) - 1])
    session.project = load_project(target)
    session.analysis = None
    print(f"Loaded project '{session.project.name}' from {session.project.file_path}.")


def save_project_interactive(session: Session) -> None:
    project = _require_project(session)
    if project is None:
        return
    path = save_project(project)
    print(f"Project saved to {path}")


def import_csv_interactive(session: Session) -> None:
    path = _ask_text("CSV file path", str(TEMPLATE_CSV_PATH))
    projects, record = import_projects_from_csv(path, TEMPLATE_CSV_PATH)
    print(f"Imported {record.record_count} project(s) at {record.imported_at:%Y-%m-%d %H:%M:%S}.")
    for error in record.errors:
        print(f"  {error}")
    for project in projects:
        saved = save_project(project)
        metrics = extract_key_metrics(project)
        print(
            f"  - {metrics['name']} ({metrics['city']}, {metrics['area']}): "
            f"price {metrics['avg_item_price']:.2f}, daily customers {metrics['daily_customers']:.0f}, "
            f"conversion {metrics['conversion_rate']:.2f}, saved to {saved}"
        )
    if projects:
        session.project = projects[0]
        session.analysis = None
        print(f"Active project set to '{projects[0].name}'.")


def validate_project_interactive(session: Session) -> None:
    project = _require_project(session)
    if project is None:
        return
    print("Validation results:")
    _print_messages(validate_project(project))
    print("Benchmark comparison:")
    lines = compare_with_benchmarks(project)
    for line in lines or ["No benchmarked parameters available."]:
        print(f"  {line}")


def adjust_parameters_interactive(session: Session) -> None:
    project = _require_project(session)
    if project is None:
        return
    print("Adjust forecast parameters (press Enter to keep the current value).")
    project.platform_subsidy_rate = _ask_float(
        "Platform subsidy rate (0-1)", "platform_subsidy_rate", project.platform_subsidy_rate
    )
    project.price_elasticity = _ask_float(
        "Price elasticity coefficient", "price_elasticity", project.price_elasticity
    )
    for name in list(project.categories):
        project.category_influence_factors[name] = _ask_float(
            f"Influence factor for category '{name}'",
            "category_influence_factor",
            project.get_influence_factor(name),
        )
    session.analysis = None
    print("Parameters updated. Re-run the analysis to see the effect.")


def run_full_analysis(project: Project) -> Dict[str, Any]:
    prediction = predict_daily_orders(project)
    analysis = analyze_costs_and_profits(project, prediction)
    analysis.update(perform_sensitivity_analysis(project, analysis))
    return analysis


def _print_results(project: Project, results: Dict[str, Any]) -> None:
    payback = results["payback_period_months"]
    payback_text = f"{payback:.1f} months" if payback != float("inf") else "Never"
    break_even = results["break_even_daily_orders"]
    break_even_text = f"{break_even:,.1f} orders/day" if break_even != float("inf") else "Not reachable"
    print(f"\n=== Analysis: {project.name} ===")
    print(f"  Average daily order volume : {results['predicted_daily_orders']:,.1f}")
    print(f"  Customer unit price        : {results['customer_unit_price']:,.2f}")
    print(f"  Gross profit margin        : {results['gross_profit_margin']:.2%}")
    print(f"  Net profit (monthly)       : {results['net_profit']:,.2f}")
    print(f"  Payback period             : {payback_text}")
    print(f"  Break-even volume          : {break_even_text}")
    print("  Time-period orders/day     :")
    for period, value in results["time_period_orders"].items():
        print(f"    {period:<8} {value:,.1f}")
    print("  Sensitivity ranking (monthly profit impact of a 10% change):")
    for rank, (name, value) in enumerate(results["sensitivity_analysis"], start=1):
        print(f"    {rank:>2}. {name:<30} {value:,.2f}")
    print("  Improvement suggestions:")
    for index, suggestion in enumerate(results["suggestions"], start=1):
        print(f"    {index}. {suggestion}")


def run_analysis_interactive(session: Session) -> None:
    project = _require_project(session)
    if project is None:
        return
    session.analysis = run_full_analysis(project)
    _print_results(project, session.analysis)


def export_report_interactive(session: Session) -> None:
    project = _require_project(session)
    if project is None:
        return
    if session.analysis is None:
        session.analysis = run_full_analysis(project)
    path = generate_md_report(project, session.analysis)
    print(f"Feasibility report written to {path}")


ACTIONS: Dict[str, Callable[[Session], None]] = {
    "1": create_project_interactive,
    "2": load_project_interactive,
    "3": save_project_interactive,
    "4": import_csv_interactive,
    "5": validate_project_interactive,
    "6": adjust_parameters_interactive,
    "7": run_analysis_interactive,
    "8": export_report_interactive,
}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Satellite Store Business Planning and Forecasting Tool")
    parser.add_argument("--project", help="Name or file path of a saved project to load at startup")
    args = parser.parse_args(argv)

    session = Session()
    if args.project:
        try:
            session.project = load_project(args.project)
            print(f"Loaded project '{session.project.name}'.")
        except (FileNotFoundError, ValueError, json.JSONDecodeError) as exc:
            print(f"Could not load project: {exc}")

    try:
        while True:
            print(MENU)
            choice = _ask("Select an option")
            if choice == "0":
                print("Goodbye.")
                return 0
            handler = ACTIONS.get(choice)
            if handler is None:
                print("Unknown option, please try again.")
                continue
            try:
                handler(session)
            except (FileNotFoundError, ValueError, OSError, KeyError) as exc:
                print(f"Error: {exc}")
    except (KeyboardInterrupt, EOFError):
        print()
        return 0
