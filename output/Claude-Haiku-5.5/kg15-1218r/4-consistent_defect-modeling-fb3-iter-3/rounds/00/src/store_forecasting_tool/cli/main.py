"""Interactive command-line interface for the store planning system."""

from __future__ import annotations

import dataclasses
import sys
from typing import Any, Dict, Optional

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..config import EVALUATION_DIR, TEMPLATE_CSV_PATH
from ..core.benchmarks import BENCHMARKS, VALIDATION_RULES
from ..core.csv_import import build_project_from_import, import_csv
from ..core.project_models import (
    DEFAULT_CATEGORIES,
    DEFAULT_PROJECT_VALUES,
    ENTRY_ORDER,
    Project,
    parse_category_text,
)
from ..core.validation import validate_project
from .report_generator import generate_md_report

ENTRY_LABELS: Dict[str, str] = {
    "avg_item_price": "Average item price (CNY)",
    "daily_customers": "Daily passing customers (exposure base)",
    "conversion_rate": "In-store conversion rate (0-1)",
    "ingredient_cost_ratio": "Ingredient cost ratio (share of revenue)",
    "packaging_cost_ratio": "Packaging cost ratio (share of revenue)",
    "monthly_rent": "Monthly rent (CNY)",
    "monthly_labor_cost": "Monthly core personnel cost (CNY)",
    "monthly_marketing_cost": "Monthly promotional expense (CNY)",
    "commission_rate": "Platform commission rate",
    "platform_fee_rate": "Platform service fee rate",
    "initial_investment": "Initial investment (CNY)",
}

MENU = """
==== Store Business Planning & Forecasting ====
1. Create new project
2. Load project (JSON)
3. Save current project (JSON)
4. Import metrics from CSV (template: src/data/template.csv)
5. Adjust key variables (subsidy, elasticity, category influence)
6. Run forecast, cost and break-even analysis
7. Export feasibility report (Markdown + chart)
0. Exit
"""

INVALID_NAME_CHARS = set('\\/:*?"<>|')


def _ask(label: str, default: Optional[str] = None) -> str:
    suffix = f" [{default}]" if default not in (None, "") else ""
    raw = input(f"{label}{suffix}: ").strip()
    if not raw and default is not None:
        return str(default)
    return raw


def _benchmark_hint(name: str) -> str:
    bench = BENCHMARKS.get(name)
    return f" (benchmark: {bench.value:g})" if bench else ""


def _ask_float(label: str, default: float, low: float, high: float, hint: str = "") -> float:
    while True:
        text = _ask(f"{label}{hint}", f"{default:g}")
        try:
            value = float(text)
        except ValueError:
            print("  Please enter a number.")
            continue
        if value < low or value > high:
            print(f"  Value must be within [{low:g}, {high:g}].")
            continue
        return value


def _ask_name(label: str, default: Optional[str] = None) -> str:
    while True:
        name = _ask(label, default)
        if not name:
            print("  Name must not be empty.")
            continue
        if any(ch in INVALID_NAME_CHARS for ch in name):
            print("  Name must not contain path characters: \\ / : * ? \" < > |")
            continue
        return name


def _ask_categories() -> Dict[str, float]:
    while True:
        text = _ask("Category proportions (name:ratio pairs, e.g. main:0.6,drink:0.2,snack:0.2)",
                    "main:0.6,drink:0.2,snack:0.2")
        try:
            categories = parse_category_text(text)
        except ValueError as exc:
            print(f"  Invalid input: {exc}")
            continue
        total = sum(categories.values())
        if abs(total - 1.0) > 0.01:
            print(f"  Note: proportions sum to {total:.2f}; validation will flag this.")
        return categories


def _print_validation(project: Project) -> None:
    report = validate_project(project)
    if not report.lines():
        print("Validation: no issues found.")
        return
    print("Validation results:")
    for line in report.lines():
        print(f"  {line}")


def create_project_interactive() -> Project:
    print("\n-- New project --")
    name = _ask_name("Store name")
    city = _ask("City", DEFAULT_PROJECT_VALUES["city"])
    area = _ask("Region (area)", DEFAULT_PROJECT_VALUES["area"])
    circle = _ask("Business district type (commercial/office/residential/university/tourist/"
                  "transport_hub/shopping_mall/community)", DEFAULT_PROJECT_VALUES["business_circle_type"])
    longitude = _ask_float("Longitude", DEFAULT_PROJECT_VALUES["longitude"], -180, 180)
    latitude = _ask_float("Latitude", DEFAULT_PROJECT_VALUES["latitude"], -90, 90)
    categories = _ask_categories()

    values: Dict[str, float] = {}
    for key in ENTRY_ORDER:
        rule = VALIDATION_RULES[key]
        values[key] = _ask_float(ENTRY_LABELS[key], float(DEFAULT_PROJECT_VALUES[key]),
                                 rule.min_value, rule.max_value, _benchmark_hint(key))

    return Project(
        name=name,
        city=city,
        area=area,
        business_circle_type=circle,
        longitude=longitude,
        latitude=latitude,
        categories=categories,
        subsidy_rate=float(DEFAULT_PROJECT_VALUES["subsidy_rate"]),
        price_elasticity=float(DEFAULT_PROJECT_VALUES["price_elasticity"]),
        category_influence_factor=float(DEFAULT_PROJECT_VALUES["category_influence_factor"]),
        **values,
    )


def load_project_interactive() -> Project:
    files = Project.list_saved_projects()
    if files:
        print("Saved projects:")
        for idx, path in enumerate(files, start=1):
            print(f"  {idx}. {path.name}")
    path_text = _ask("Enter project index or JSON file path")
    if path_text.isdigit() and files:
        index = int(path_text)
        if not 1 <= index <= len(files):
            raise ValueError("project index out of range")
        path = files[index - 1]
    else:
        path = path_text
    return Project.load(path)


def import_csv_interactive() -> Project:
    path_text = _ask("CSV file path", str(TEMPLATE_CSV_PATH))
    result = import_csv(path_text)
    print(f"Extracted {result.extracted_metric_count} metrics from {result.file_path}")
    for warning in result.warnings:
        print(f"  Warning: {warning}")
    name = _ask_name("Store name for the imported project", "imported_store")
    return build_project_from_import(result, name)


def adjust_variables(project: Project) -> None:
    print("\n-- Adjust variables (press Enter to keep current value) --")
    project.subsidy_rate = _ask_float("Platform subsidy rate", project.subsidy_rate, 0.0, 0.5,
                                      _benchmark_hint("subsidy_rate"))
    project.price_elasticity = _ask_float("Price elasticity coefficient", project.price_elasticity, 0.0, 5.0)
    project.category_influence_factor = _ask_float(
        "Category influence factor", project.category_influence_factor, 0.5, 2.0)


def run_analysis(project: Project) -> Dict[str, Any]:
    prediction = predict_daily_orders(project)
    analysis = analyze_costs_and_profits(project, prediction)
    sensitivity = perform_sensitivity_analysis(project, analysis)
    results = {**analysis, **sensitivity}
    print_summary(project, results)
    return results


def print_summary(project: Project, r: Dict[str, Any]) -> None:
    def fmt(v: float) -> str:
        return "N/A" if v == float("inf") else f"{v:,.2f}"

    payback = r["payback_period_months"]
    be = r["break_even_daily_orders"]
    print(f"\n==== Results for {project.name} ====")
    print(f"Average daily order volume : {r['predicted_daily_orders']:.2f}")
    print(f"Customer unit price        : {r['avg_item_price']:.2f}")
    print(f"Gross profit margin        : {r['gross_profit_margin']:.2%}")
    print(f"Monthly net profit         : {fmt(r['net_profit'])}")
    print(f"Payback period             : {'never pays back' if payback == float('inf') else f'{payback:.1f} months'}")
    print(f"Break-even order volume    : {'not reachable' if be == float('inf') else f'{be:.2f} orders/day'}")
    print("\nSensitivity ranking (impact on monthly net profit for ±10% change):")
    for item in r["sensitivity_details"]:
        print(f"  {item['rank']:>2}. {item['parameter']:<24} {item['impact']:>12,.2f}")
    print("\nKey factors (entry order):")
    for item in r["key_factors"]:
        print(f"  #{item['entry_order']:<2} {item['parameter']:<24} {item['impact']:>12,.2f}")
    print("\nImprovement suggestions:")
    for idx, text in enumerate(r["suggestions"], start=1):
        print(f"  {idx}. {text}")


def _set_project(state: Dict[str, Any], project: Project) -> None:
    state["project"] = project
    state["analysis"] = None
    _print_validation(project)


def main(argv: Optional[list] = None) -> int:
    state: Dict[str, Any] = {"project": None, "analysis": None}
    print("Satellite Store Business Planning and Forecasting System")
    while True:
        print(MENU)
        try:
            choice = input("Select an option: ").strip()
            if choice == "0":
                print("Goodbye.")
                return 0
            if choice == "1":
                _set_project(state, create_project_interactive())
            elif choice == "2":
                _set_project(state, load_project_interactive())
            elif choice == "3":
                if state["project"] is None:
                    print("No project loaded.")
                else:
                    path = state["project"].save()
                    print(f"Project saved to {path}")
            elif choice == "4":
                _set_project(state, import_csv_interactive())
            elif choice == "5":
                if state["project"] is None:
                    print("No project loaded.")
                else:
                    adjust_variables(state["project"])
                    state["analysis"] = None
                    _print_validation(state["project"])
            elif choice == "6":
                if state["project"] is None:
                    print("No project loaded.")
                else:
                    state["analysis"] = run_analysis(state["project"])
            elif choice == "7":
                if state["project"] is None:
                    print("No project loaded.")
                else:
                    if state["analysis"] is None:
                        state["analysis"] = run_analysis(state["project"])
                    report_path = generate_md_report(state["project"], state["analysis"])
                    print(f"Feasibility report written to: {report_path}")
                    print(f"Break-even chart written to: {EVALUATION_DIR / (state['project'].name + '_break_even_chart.png')}")
            else:
                print("Unknown option, please try again.")
        except (EOFError, KeyboardInterrupt):
            print("\nGoodbye.")
            return 0
        except (ValueError, OSError, KeyError, TypeError) as exc:
            print(f"Error: {exc}")


if __name__ == "__main__":
    sys.exit(main())
