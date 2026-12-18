"""Interactive command-line interface for the store planning system."""

from __future__ import annotations

import math
from dataclasses import replace
from typing import Any, Dict, List, Optional

from ..analysis.cost_analyzer import (analyze_costs_and_profits, benchmark_metrics,
                                      perform_sensitivity_analysis)
from ..analysis.prediction_engine import predict_daily_orders
from ..core.csv_importer import TEMPLATE_PATH, import_projects_from_csv
from ..core.project_models import PROJECTS_DIR, Project, list_projects, load_project, save_project
from ..core.validators import RANGE_LIMITS, benchmark_comparison, consistency_warnings, normalize_categories
from .report_generator import EVALUATION_DIR, generate_md_report

MENU = """
========== Satellite Store Business Planning and Forecasting ==========
 1. Create new project
 2. Load project from JSON
 3. Save current project
 4. Import projects from CSV (template: src/data/template.csv)
 5. Select current project
 6. Run analysis and show KPIs
 7. Adjust operational variables
 8. Export Markdown feasibility report
 9. Exit
"""

ADJUSTABLE_FIELDS = (
    "avg_item_price",
    "daily_customers",
    "conversion_rate",
    "commission_rate",
    "monthly_rent",
    "subsidy_rate",
    "price_elasticity",
    "category_influence",
)

NUMERIC_INPUTS = (
    ("avg_item_price", "Average item price", None),
    ("daily_customers", "Daily customer flow (passing traffic)", None),
    ("conversion_rate", "Order conversion rate (0-1)", None),
    ("ingredient_cost_ratio", "Ingredient cost ratio (0-1)", None),
    ("packaging_cost_ratio", "Packaging cost ratio (0-1)", None),
    ("monthly_rent", "Monthly rent", None),
    ("monthly_labor_cost", "Monthly core labor cost", None),
    ("monthly_marketing_cost", "Monthly marketing cost", None),
    ("commission_rate", "Delivery commission rate (0-1)", None),
    ("platform_fee_rate", "Platform fee rate (0-1)", None),
    ("initial_investment", "Initial investment", None),
    ("subsidy_rate", "Platform subsidy rate (0-1)", 0.05),
    ("price_elasticity", "Price elasticity coefficient", 1.5),
    ("category_influence", "Category influence factor", 1.0),
)


def _ask(label: str, default: Optional[Any] = None) -> str:
    suffix = "" if default is None else f" [{default}]"
    while True:
        answer = input(f"{label}{suffix}: ").strip()
        if answer:
            return answer
        if default is not None:
            return str(default)
        print("  A value is required.")


def _ask_number(label: str, default: Optional[float], field: Optional[str] = None) -> float:
    while True:
        raw = _ask(label, default)
        try:
            value = float(raw)
        except ValueError:
            print("  Please enter a number.")
            continue
        if field in RANGE_LIMITS:
            low, high = RANGE_LIMITS[field]
            if not (low <= value <= high):
                print(f"  Value must be between {low} and {high}.")
                continue
        return value


def _ask_categories() -> Dict[str, float]:
    while True:
        raw = _ask("Category ratios (name:ratio, comma separated, e.g. main:0.5,side:0.25,beverage:0.25)")
        try:
            pairs: Dict[str, float] = {}
            for part in raw.split(","):
                name, ratio = part.split(":")
                pairs[name.strip()] = float(ratio)
            return normalize_categories(pairs)
        except ValueError as exc:
            print(f"  Invalid categories: {exc}")


def _months(value: float) -> str:
    return "not reached" if math.isinf(value) else f"{value:.1f}"


def create_project() -> Optional[Project]:
    print("\n=== New project ===")
    data: Dict[str, Any] = {}
    data["name"] = _ask("Project name")
    data["city"] = _ask("City", "")
    data["area"] = _ask("Region / district", "")
    data["business_circle_type"] = _ask(
        "Business district type (office/residential/campus/mall/tourist/community)", "residential")
    data["longitude"] = _ask_number("Longitude", None, "longitude")
    data["latitude"] = _ask_number("Latitude", None, "latitude")
    print("Category mix: enter the three-level category ratios.")
    data["categories"] = _ask_categories()
    for field_name, label, default in NUMERIC_INPUTS:
        data[field_name] = _ask_number(label, default, field_name)
    try:
        project = Project(**data)
    except ValueError as exc:
        print(f"Invalid project: {exc}")
        return None
    warnings = consistency_warnings(project)
    if warnings:
        print("Consistency warnings:")
        for warning in warnings:
            print(f"  - {warning}")
        if _ask("Keep this project anyway? (y/n)", "y").lower() != "y":
            return None
    return project


def run_analysis(project: Project) -> Dict[str, Any]:
    prediction = predict_daily_orders(project)
    results = analyze_costs_and_profits(project, prediction)
    results.update(perform_sensitivity_analysis(project, results))
    results["_prediction"] = prediction
    return results


def print_summary(project: Project, results: Dict[str, Any]) -> None:
    prediction = results["_prediction"]
    print(f"\n=== Performance summary: {project.name} ===")
    rows = [
        ("Average daily orders", f"{results['predicted_daily_orders']:.1f}"),
        ("Customer unit price", f"{results['avg_item_price']:.2f}"),
        ("Gross profit margin", f"{results['gross_profit_margin']:.1%}"),
        ("Monthly net profit", f"{results['net_profit']:,.2f}"),
        ("Payback period (months)", _months(results["payback_period_months"])),
        ("Break-even daily orders", _months(results["break_even_daily_orders"])),
        ("Safety margin", f"{results['safety_margin']:.1%}"),
    ]
    for label, value in rows:
        print(f"  {label:<28}{value}")

    print("Order fluctuation curves (orders per time slot):")
    for day_type in ("weekday", "weekend", "holiday"):
        curve = prediction["period_curves"][day_type]
        slots = ", ".join(f"{slot}: {orders:.1f}" for slot, orders in curve.items())
        print(f"  {day_type}: {slots}")

    print("Benchmark comparison:")
    for line in benchmark_comparison(benchmark_metrics(project, results)):
        print(f"  {line}")

    print("Sensitivity ranking (impact on monthly net profit for a 10% change):")
    for rank, (name, impact) in enumerate(results["sensitivity_analysis"], start=1):
        print(f"  {rank:>2}. {name:<24}{impact:,.2f}")

    print("Optimization suggestions:")
    for index, suggestion in enumerate(results["suggestions"], start=1):
        print(f"  {index}. {suggestion}")


def _select_name(options: List[str], title: str) -> Optional[str]:
    if not options:
        print("  Nothing available.")
        return None
    print(title)
    for index, option in enumerate(options, start=1):
        print(f"  {index}. {option}")
    raw = _ask("Choose a number", "")
    if not raw.isdigit() or not (1 <= int(raw) <= len(options)):
        print("  Invalid selection.")
        return None
    return options[int(raw) - 1]


def main(argv: Optional[List[str]] = None) -> int:
    workspace: Dict[str, Project] = {}
    current: Optional[str] = None

    while True:
        print(MENU)
        try:
            choice = input("Select an option: ").strip()
        except EOFError:
            print()
            return 0
        try:
            if choice == "1":
                project = create_project()
                if project is not None:
                    workspace[project.name] = project
                    current = project.name
                    print(f"Project '{project.name}' created and selected.")

            elif choice == "2":
                name = _select_name(list_projects(PROJECTS_DIR), f"Projects in {PROJECTS_DIR}:")
                if name:
                    project = load_project(name, PROJECTS_DIR)
                    workspace[project.name] = project
                    current = project.name
                    print(f"Loaded project '{project.name}'.")

            elif choice == "3":
                project = workspace.get(current or "")
                if project is None:
                    print("No current project.")
                else:
                    path = save_project(project, PROJECTS_DIR)
                    print(f"Saved to {path}")

            elif choice == "4":
                path = _ask("CSV file path", str(TEMPLATE_PATH))
                projects, errors = import_projects_from_csv(path)
                for error in errors:
                    print(f"  Rejected {error}")
                for project in projects:
                    workspace[project.name] = project
                    quick = run_analysis(project)
                    print(f"  Imported '{project.name}': orders/day {quick['predicted_daily_orders']:.1f}, "
                          f"monthly net profit {quick['net_profit']:,.2f}, "
                          f"payback {_months(quick['payback_period_months'])} months")
                if projects:
                    current = projects[-1].name
                print(f"Imported {len(projects)} project(s), {len(errors)} rejected.")

            elif choice == "5":
                name = _select_name(sorted(workspace), "Workspace projects:")
                if name:
                    current = name
                    print(f"Current project: {name}")

            elif choice in ("6", "8", "7"):
                project = workspace.get(current or "")
                if project is None:
                    print("No current project. Create, load or import one first.")
                    continue
                if choice == "7":
                    field_name = _select_name(list(ADJUSTABLE_FIELDS), "Adjustable variables:")
                    if field_name:
                        value = _ask_number(f"New value for {field_name}", getattr(project, field_name), field_name)
                        try:
                            project = replace(project, **{field_name: value})
                            workspace[project.name] = project
                            print(f"{field_name} set to {value}.")
                        except ValueError as exc:
                            print(f"  Invalid value: {exc}")
                    continue
                results = run_analysis(project)
                if choice == "6":
                    print_summary(project, results)
                else:
                    report_path = generate_md_report(project, results)
                    chart_path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
                    print(f"Feasibility report: {report_path}")
                    print(f"Break-even chart: {chart_path}")

            elif choice == "9":
                print("Goodbye.")
                return 0
            else:
                print("Unknown option.")
        except (ValueError, OSError, KeyError) as exc:
            print(f"Error: {exc}")
