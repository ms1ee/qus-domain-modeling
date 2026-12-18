"""Interactive command-line interface."""
from __future__ import annotations

from dataclasses import fields, replace
from pathlib import Path

from ..analysis.cost_analyzer import analyze_costs_and_profits, describe_factor, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.data_importer import import_projects_from_csv
from ..core.project_models import (
    BUSINESS_CIRCLE_TYPES,
    PARAMETER_ORDER,
    RANGE_LIMITS,
    Project,
    list_projects,
    load_project,
    save_project,
    validate_project,
)
from .report_generator import generate_md_report

TEMPLATE_CSV = Path(__file__).resolve().parents[2] / "data" / "template.csv"

DEFAULTS = {
    "avg_item_price": 35.0,
    "daily_customers": 800.0,
    "conversion_rate": 0.25,
    "ingredient_cost_ratio": 0.30,
    "packaging_cost_ratio": 0.04,
    "monthly_rent": 30000.0,
    "monthly_labor_cost": 45000.0,
    "monthly_marketing_cost": 8000.0,
    "commission_rate": 0.03,
    "platform_fee_rate": 0.18,
    "initial_investment": 300000.0,
    "platform_subsidy_rate": 0.05,
    "price_elasticity": 1.5,
    "category_influence_factor": 1.0,
}

MENU = """
==== Satellite Store Business Planning and Forecasting ====
 1. Create a new project
 2. Load a project
 3. Save current project
 4. Import projects from CSV
 5. Adjust a parameter
 6. Run analysis and show KPIs
 7. Export feasibility report (Markdown)
 8. Show current project
 0. Exit
"""


def _ask_text(prompt: str, default: str = "") -> str:
    if default != "":
        raw = input(f"{prompt} [{default}]: ").strip()
    else:
        raw = input(f"{prompt}: ").strip()
    return raw or default


def _ask_number(prompt: str, default: float, low: float = None, high: float = None) -> float:
    while True:
        raw = _ask_text(prompt, f"{default:g}")
        try:
            value = float(raw)
        except ValueError:
            print("  Please enter a number.")
            continue
        if (low is not None and value < low) or (high is not None and value > high):
            print(f"  Value must be within [{low}, {high}].")
            continue
        return value


def _ask_categories() -> dict:
    print("Enter category composition (name, then share). Blank name to finish.")
    categories = {}
    while True:
        name = input("  Category name: ").strip()
        if not name:
            break
        categories[name] = _ask_number(f"  Share of '{name}' (0-1)", 0.0, 0.0, 1.0)
    if not categories:
        print("  No categories entered; using default mix main/side/beverage = 0.5/0.3/0.2.")
        categories = {"main": 0.5, "side": 0.3, "beverage": 0.2}
    return categories


def _input_project() -> Project:
    print("Enter project parameters (press Enter to accept the default).")
    name = _ask_text("Project name", "store_001")
    city = _ask_text("City", "Shanghai")
    area = _ask_text("Region / area", "Downtown")
    print("  Business district types: " + ", ".join(BUSINESS_CIRCLE_TYPES))
    circle = _ask_text("Business district type", "mixed")
    longitude = _ask_number("Longitude", 121.47, *RANGE_LIMITS["longitude"])
    latitude = _ask_number("Latitude", 31.23, *RANGE_LIMITS["latitude"])
    categories = _ask_categories()

    values = {}
    for attr in PARAMETER_ORDER:
        low, high = RANGE_LIMITS[attr]
        values[attr] = _ask_number(f"{describe_factor(attr)}", DEFAULTS[attr], low, high)

    return Project(
        name=name,
        city=city,
        area=area,
        business_circle_type=circle,
        longitude=longitude,
        latitude=latitude,
        categories=categories,
        **values,
    )


def _run_analysis(project: Project):
    for warning in validate_project(project):
        print(f"  [warning] {warning}")
    prediction = predict_daily_orders(project)
    results = analyze_costs_and_profits(project, prediction)
    results.update(perform_sensitivity_analysis(project, results))
    return results, prediction


def _show_analysis(project: Project) -> None:
    results, prediction = _run_analysis(project)
    print("\n-- Key performance indicators --")
    print(f"  Average daily orders : {results['predicted_daily_orders']:.1f}")
    print(f"  Customer unit price  : {results['avg_item_price']:.2f}")
    print(f"  Gross profit margin  : {results['gross_profit_margin']:.2f}%")
    print(f"  Monthly net profit   : {results['net_profit']:.2f}")
    payback = results["payback_period_months"]
    payback_text = f"{payback:.1f} months" if payback != float("inf") else "Not paid back"
    print(f"  Payback period       : {payback_text}")
    be = results["break_even_daily_orders"]
    be_text = f"{be:.1f} orders/day" if be != float("inf") else "Not reachable"
    print(f"  Break-even orders    : {be_text}")
    print("\n-- Day-type order fluctuation --")
    for day_type, value in results["daily_orders_by_day_type"].items():
        print(f"  {day_type:<8}: {value:.1f}")
    print("\n-- Sensitivity ranking (impact on monthly net profit) --")
    for rank, (name, impact) in enumerate(results["sensitivity_analysis"], start=1):
        print(f"  {rank:>2}. {describe_factor(name):<30} {impact:,.2f}")
    print("\n-- Optimisation suggestions --")
    for i, text in enumerate(results["suggestions"], start=1):
        print(f"  {i}. {text}")


def _adjust_parameter(project: Project) -> Project:
    editable = ["city", "area", "business_circle_type"] + list(RANGE_LIMITS.keys())
    print("Editable fields: " + ", ".join(editable))
    field_name = input("Field to adjust: ").strip()
    if field_name not in editable:
        print("  Unknown field.")
        return project
    if field_name in ("city", "area", "business_circle_type"):
        return replace(project, **{field_name: _ask_text("New value", str(getattr(project, field_name)))})
    low, high = RANGE_LIMITS[field_name]
    value = _ask_number("New value", float(getattr(project, field_name)), low, high)
    return replace(project, **{field_name: value})


def _import_csv(csv_path: str):
    projects = import_projects_from_csv(csv_path)
    if not projects:
        print("  No projects found in CSV.")
        return None
    for i, p in enumerate(projects, start=1):
        print(f"  {i}. {p.name} ({p.city}, {p.area})")
    index = int(_ask_number("Select project index to work on", 1, 1, len(projects)))
    return projects[index - 1]


def main() -> None:
    current = None
    while True:
        print(MENU)
        if current is not None:
            print(f"Current project: {current.name}")
        choice = input("Select an option: ").strip()
        try:
            if choice == "1":
                current = _input_project()
                print("Project created.")
            elif choice == "2":
                print("Saved projects: " + (", ".join(list_projects()) or "none"))
                current = load_project(input("Project name or file path: ").strip())
                print(f"Loaded project '{current.name}'.")
            elif choice == "3":
                if current is None:
                    print("No project to save.")
                else:
                    print(f"Saved to {save_project(current)}")
            elif choice == "4":
                csv_path = _ask_text("CSV file path", str(TEMPLATE_CSV))
                imported = _import_csv(csv_path)
                if imported is not None:
                    current = imported
                    print(f"Imported and selected project '{current.name}'.")
            elif choice == "5":
                if current is None:
                    print("No project loaded.")
                else:
                    current = _adjust_parameter(current)
            elif choice == "6":
                if current is None:
                    print("No project loaded.")
                else:
                    _show_analysis(current)
            elif choice == "7":
                if current is None:
                    print("No project loaded.")
                else:
                    results, _ = _run_analysis(current)
                    print(f"Report written to {generate_md_report(current, results)}")
            elif choice == "8":
                if current is None:
                    print("No project loaded.")
                else:
                    for f in fields(Project):
                        print(f"  {f.name}: {getattr(current, f.name)}")
            elif choice == "0":
                print("Goodbye.")
                break
            else:
                print("Unknown option.")
        except (ValueError, FileNotFoundError, OSError) as exc:
            print(f"Error: {exc}")


if __name__ == "__main__":
    main()
