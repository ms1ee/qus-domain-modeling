"""Interactive command-line interface."""
from __future__ import annotations

from dataclasses import replace

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.csv_importer import TEMPLATE_PATH, import_projects_from_csv
from ..core.project_io import list_saved_projects, load_project, save_project
from ..core.project_models import Project, parse_categories_text
from ..core.validation import validate_project
from .report_generator import generate_md_report

MENU = """
==== Satellite Store Business Planning and Forecasting ====
 1. Create new project
 2. Load project
 3. Save current project
 4. Bulk import projects from CSV (template: src/data/template.csv)
 5. Show forecast and key indicators
 6. Adjust parameters (subsidy, elasticity, category influence, categories)
 7. Export feasibility report (Markdown)
 8. List saved projects
 0. Exit
"""


def _ask(prompt: str, default=None) -> str:
    suffix = f" [{default}]" if default not in (None, "") else ""
    value = input(f"{prompt}{suffix}: ").strip()
    if value:
        return value
    return "" if default is None else str(default)


def _ask_float(prompt: str, default: float, lo: float = None, hi: float = None) -> float:
    while True:
        raw = _ask(prompt, default)
        try:
            value = float(raw)
        except ValueError:
            print("Please enter a number.")
            continue
        if (lo is not None and value < lo) or (hi is not None and value > hi):
            print(f"Please enter a value between {lo} and {hi}.")
            continue
        return value


def _ask_categories(default: str = "main:0.5,side:0.3,beverage:0.2") -> dict:
    while True:
        try:
            return parse_categories_text(_ask("Category ratios (name:ratio,...)", default))
        except ValueError as exc:
            print(f"Invalid categories: {exc}")


def _print_validation(result: dict) -> None:
    for err in result["errors"]:
        print(f"  [ERROR] {err}")
    for warn in result["warnings"]:
        print(f"  [WARNING] {warn}")


def create_project_interactive():
    print("\n-- New project (benchmarks: ingredient 28-38%, packaging 2-6%, conversion 20-40%) --")
    project = Project(
        name=_ask("Store name", "Store-001"),
        city=_ask("City", "Shanghai"),
        area=_ask("Region", "Pudong"),
        business_circle_type=_ask("Business district type (commercial/office/university/residential/tourist/community/transport)", "commercial"),
        longitude=_ask_float("Longitude", 121.5, -180, 180),
        latitude=_ask_float("Latitude", 31.2, -90, 90),
        categories=_ask_categories(),
        avg_item_price=_ask_float("Average item price (CNY)", 35.0, 5, 300),
        daily_customers=_ask_float("Daily customers (exposed traffic base)", 400, 10, 5000),
        conversion_rate=_ask_float("Conversion rate", 0.30, 0.05, 0.55),
        ingredient_cost_ratio=_ask_float("Ingredient cost ratio", 0.32, 0.10, 0.60),
        packaging_cost_ratio=_ask_float("Packaging cost ratio", 0.04, 0.0, 0.15),
        monthly_rent=_ask_float("Monthly rent (CNY)", 35000, 0, 500000),
        monthly_labor_cost=_ask_float("Monthly labor cost (CNY)", 60000, 0, 1000000),
        monthly_marketing_cost=_ask_float("Monthly marketing cost (CNY)", 8000, 0, 300000),
        commission_rate=_ask_float("Commission rate", 0.05, 0.0, 0.30),
        platform_fee_rate=_ask_float("Platform fee rate", 0.10, 0.0, 0.25),
        initial_investment=_ask_float("Initial investment (CNY)", 600000, 0, 5000000),
        subsidy_rate=_ask_float("Platform subsidy rate", 0.05, 0.0, 0.30),
        price_elasticity=_ask_float("Price elasticity coefficient", 1.5, 0.0, 5.0),
        category_influence=_ask_float("Category influence factor", 1.0, 0.5, 1.5),
    )
    result = validate_project(project)
    _print_validation(result)
    if result["errors"]:
        print("Project not created because of errors above.")
        return None
    return project


def show_results(project: Project) -> dict:
    prediction = predict_daily_orders(project)
    results = analyze_costs_and_profits(project, prediction)
    sensitivity = perform_sensitivity_analysis(project, results)
    print(f"\n-- Forecast for {project.name} --")
    print(f"Average daily orders : {results['predicted_daily_orders']:.1f}")
    print(f"Customer unit price  : {results['avg_item_price']:.2f} CNY")
    print(f"Gross profit margin  : {results['gross_profit_margin']:.2%}")
    print(f"Monthly net profit   : {results['net_profit']:,.0f} CNY")
    payback = results["payback_period_months"]
    print(f"Payback period       : {'not within horizon' if payback == float('inf') else f'{payback:.1f} months'}")
    be = results["break_even_daily_orders"]
    print(f"Break-even orders    : {'not reachable' if be == float('inf') else f'{be:.1f}/day'}")
    print("Day-type daily orders:")
    for k, v in prediction["day_type_daily_orders"].items():
        print(f"  {k:<8}: {v:.1f}")
    print("Sensitivity ranking (+10% change):")
    for name, value in sensitivity["sensitivity_ranking"]:
        print(f"  {name:<24} {value:.4f}")
    print("Suggestions:")
    for i, text in enumerate(sensitivity["suggestions"], start=1):
        print(f"  {i}. {text}")
    return {**results, **sensitivity}


def adjust_parameters(project: Project) -> None:
    project.subsidy_rate = _ask_float("Platform subsidy rate", project.subsidy_rate, 0.0, 0.30)
    project.price_elasticity = _ask_float("Price elasticity coefficient", project.price_elasticity, 0.0, 5.0)
    project.category_influence = _ask_float("Category influence factor", project.category_influence, 0.5, 1.5)
    project.categories = _ask_categories(
        ",".join(f"{k}:{v}" for k, v in project.categories.items()))
    print("Parameters updated.")


def bulk_import() -> list:
    path = _ask("CSV path", str(TEMPLATE_PATH))
    projects = import_projects_from_csv(path)
    print(f"Imported {len(projects)} project(s).")
    for p in projects:
        result = validate_project(p)
        status = "OK" if not result["errors"] else "ERRORS"
        print(f"  - {p.name}: {status}")
        if save_project_flag():
            print(f"    saved to {save_project(p)}")
    return projects


def save_project_flag() -> bool:
    return _ask("Save imported projects to src/data/projects? (y/n)", "y").lower().startswith("y")


def main() -> None:
    current = None
    while True:
        print(MENU)
        choice = _ask("Select an option", "5")
        try:
            if choice == "1":
                project = create_project_interactive()
                if project is not None:
                    current = project
                    print("Project created.")
            elif choice == "2":
                print("Saved projects:", ", ".join(list_saved_projects()) or "(none)")
                current = load_project(_ask("Project name or JSON path"))
                print(f"Loaded project '{current.name}'.")
            elif choice == "3":
                if current is None:
                    print("No project in memory.")
                else:
                    print(f"Saved to {save_project(current)}")
            elif choice == "4":
                projects = bulk_import()
                if projects:
                    current = projects[0]
                    print(f"Current project set to '{current.name}'.")
            elif choice == "5":
                if current is None:
                    print("No project in memory.")
                else:
                    show_results(current)
            elif choice == "6":
                if current is None:
                    print("No project in memory.")
                else:
                    adjust_parameters(current)
            elif choice == "7":
                if current is None:
                    print("No project in memory.")
                else:
                    results = analyze_costs_and_profits(current, predict_daily_orders(current))
                    print(f"Report written to {generate_md_report(current, results)}")
            elif choice == "8":
                print("\n".join(list_saved_projects()) or "(no saved projects)")
            elif choice == "0":
                print("Goodbye.")
                return
            else:
                print("Unknown option.")
        except (ValueError, FileNotFoundError, KeyError, TypeError) as exc:
            print(f"Error: {exc}")
