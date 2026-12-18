"""Interactive command-line interface."""

from __future__ import annotations

import json
from typing import Optional

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.csv_import import TEMPLATE_PATH, import_csv
from ..core.project_models import (
    DEFAULT_VALUES,
    NUMERIC_FIELDS,
    RULE_BY_FIELD,
    Project,
    check_benchmarks,
    is_valid_project_name,
    parse_category_string,
    validate_project,
)
from ..core.project_storage import list_projects, load_project, save_project
from .report_generator import FACTOR_LABELS, generate_md_report

MENU_TEXT = """
==== Satellite Store Business Planning & Forecasting ====
 1. Create new project
 2. Load project (JSON)
 3. Save current project (JSON)
 4. Import projects from CSV
 5. Adjust subsidy / price elasticity / category factor
 6. Validate current project
 7. Run forecast and analysis
 8. Export feasibility report (Markdown)
 9. List saved projects
 0. Exit
"""

PROMPTS = {
    "longitude": "Longitude (-180 to 180)",
    "latitude": "Latitude (-90 to 90)",
    "avg_item_price": "Average item price (currency)",
    "daily_customers": "Daily customer traffic (people passing by)",
    "conversion_rate": "Order conversion rate (0-1, e.g. 0.12)",
    "ingredient_cost_ratio": "Ingredient cost ratio of revenue (e.g. 0.30)",
    "packaging_cost_ratio": "Packaging cost ratio of revenue (e.g. 0.05)",
    "monthly_rent": "Monthly rent (currency)",
    "monthly_labor_cost": "Monthly labor cost (currency)",
    "monthly_marketing_cost": "Monthly marketing cost (currency)",
    "commission_rate": "Platform commission rate (e.g. 0.18)",
    "platform_fee_rate": "Platform fee rate (e.g. 0.06)",
    "initial_investment": "Initial investment (currency)",
}


def _ask(prompt: str, default: Optional[str] = None) -> str:
    suffix = f" [{default}]" if default not in (None, "") else ""
    try:
        raw = input(f"{prompt}{suffix}: ").strip()
    except EOFError:
        raise SystemExit("\nInput closed. Exiting.")
    if raw == "" and default is not None:
        return str(default)
    return raw


def _ask_required(prompt: str) -> str:
    while True:
        value = _ask(prompt)
        if value:
            return value
        print("This field is required.")


def _ask_float(prompt: str, default: float, low: float, high: float) -> float:
    while True:
        raw = _ask(prompt, f"{default:g}")
        try:
            value = float(raw)
        except ValueError:
            print("Please enter a number.")
            continue
        if low <= value <= high:
            return value
        print(f"Value must be between {low:g} and {high:g}.")


def _ask_name() -> str:
    while True:
        name = _ask_required("Project name")
        if is_valid_project_name(name):
            return name
        print("Name must not contain \\ / : * ? \" < > | or '..'.")


def _ask_categories() -> dict:
    print("Enter category proportions as name:ratio pairs, e.g. Rice:0.5,Noodles:0.3,Drinks:0.2")
    while True:
        try:
            return parse_category_string(_ask_required("Categories"))
        except ValueError as exc:
            print(f"Invalid input: {exc}")


def create_project_interactive() -> Project:
    name = _ask_name()
    city = _ask_required("City")
    area = _ask_required("Region (area)")
    business_type = _ask_required("Business district type (e.g. business district, residential, campus)")
    categories = _ask_categories()
    values = {}
    for field in NUMERIC_FIELDS:
        rule = RULE_BY_FIELD[field]
        values[field] = _ask_float(PROMPTS[field], DEFAULT_VALUES[field],
                                   rule.min_value, rule.max_value)
    return Project(name=name, city=city, area=area, business_circle_type=business_type,
                   categories=categories, **values)


def _print_issues(issues) -> None:
    if not issues:
        print("Validation passed: no issues found.")
        return
    for issue in issues:
        print(issue)


def run_analysis(project: Project) -> dict:
    prediction = predict_daily_orders(project)
    results = analyze_costs_and_profits(project, prediction)
    sensitivity = perform_sensitivity_analysis(project, results)
    full = {**results, **sensitivity}

    print(f"\n--- Results for '{project.name}' ---")
    print(f"Average daily order volume : {full['predicted_daily_orders']:,.1f} orders/day")
    print(f"Customer unit price        : {full['customer_unit_price']:,.2f}")
    print(f"Gross profit margin        : {full['gross_profit_margin']:.2%}")
    print(f"Net profit (monthly)       : {full['net_profit']:,.2f}")
    payback = full["payback_period_months"]
    print(f"Payback period             : "
          f"{'never pays back' if payback == float('inf') else f'{payback:.1f} months'}")
    be = full["break_even_daily_orders"]
    print(f"Break-even daily orders    : "
          f"{'not reachable' if be == float('inf') else f'{be:,.1f}'}")

    print("\nForecast by period:")
    for period, curve in full["volume_fluctuation"].items():
        print(f"  {period:<8} {curve['predicted_daily_orders']:,.1f} orders/day")

    print("\nSensitivity ranking (impact of +10% change on monthly net profit):")
    ranked = sorted(full["sensitivity_analysis"], key=lambda item: item[1], reverse=True)
    for rank, (name, impact) in enumerate(ranked, start=1):
        print(f"  {rank:>2}. {FACTOR_LABELS.get(name, name):<30} {impact:,.2f}")

    print("\nImprovement suggestions:")
    for i, text in enumerate(full["suggestions"], start=1):
        print(f"  {i}. {text}")

    print("\nBenchmark check:")
    for line in check_benchmarks(project, full["monthly_revenue"]):
        print(f"  {line}")
    return full


def _adjust_parameters(project: Project) -> None:
    project.platform_subsidy_rate = _ask_float(
        "Platform subsidy rate", project.platform_subsidy_rate, 0.0, 0.5)
    project.price_elasticity = _ask_float(
        "Price elasticity coefficient", project.price_elasticity, 0.0, 5.0)
    project.category_influence_factor = _ask_float(
        "Category influence factor", project.category_influence_factor, 0.1, 3.0)
    print("Forecasting parameters updated.")


def _choose_imported(projects) -> Project:
    for i, p in enumerate(projects, start=1):
        print(f"  {i}. {p.name} ({p.city}, {p.area})")
    while True:
        raw = _ask("Choose project number", "1")
        try:
            index = int(raw)
        except ValueError:
            print("Please enter a number.")
            continue
        if 1 <= index <= len(projects):
            return projects[index - 1]
        print("Number out of range.")


def main(argv=None) -> int:
    current: Optional[Project] = None
    print("Template for CSV import:", TEMPLATE_PATH)
    while True:
        print(MENU_TEXT)
        choice = _ask("Select an option", "0")
        try:
            if choice == "1":
                current = create_project_interactive()
                print("Project created.")
                _print_issues(validate_project(current))
            elif choice == "2":
                files = list_projects()
                if files:
                    print("Saved projects:", ", ".join(f.stem for f in files))
                target = _ask_required("Project name or file path")
                current = load_project(target)
                print(f"Loaded project '{current.name}'.")
            elif choice == "3":
                if current is None:
                    print("No project in memory.")
                else:
                    path = save_project(current)
                    print(f"Saved to {path}")
            elif choice == "4":
                source = _ask("CSV file path", str(TEMPLATE_PATH))
                projects, status = import_csv(source)
                print(status)
                if projects:
                    print("Imported projects:")
                    current = _choose_imported(projects)
                    print(f"Current project: '{current.name}'.")
            elif choice == "5":
                if current is None:
                    print("No project in memory.")
                else:
                    _adjust_parameters(current)
            elif choice == "6":
                if current is None:
                    print("No project in memory.")
                else:
                    _print_issues(validate_project(current))
            elif choice == "7":
                if current is None:
                    print("No project in memory.")
                else:
                    run_analysis(current)
            elif choice == "8":
                if current is None:
                    print("No project in memory.")
                else:
                    results = run_analysis(current)
                    path = generate_md_report(current, results)
                    print(f"Feasibility report written to: {path}")
            elif choice == "9":
                files = list_projects()
                if not files:
                    print("No saved projects.")
                for f in files:
                    print(f" - {f.stem}: {f}")
            elif choice == "0":
                print("Goodbye.")
                return 0
            else:
                print("Unknown option.")
        except json.JSONDecodeError as exc:
            print(f"Error: project file is not valid JSON ({exc})")
        except (ValueError, OSError) as exc:
            print(f"Error: {exc}")
