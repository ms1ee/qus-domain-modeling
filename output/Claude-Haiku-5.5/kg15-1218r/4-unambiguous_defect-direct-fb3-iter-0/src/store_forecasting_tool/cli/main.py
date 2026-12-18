"""Interactive command-line interface."""

from __future__ import annotations

from typing import Dict, Optional

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import (
    LOCATION_FACTORS,
    get_parameters,
    predict_daily_orders,
    set_parameters,
)
from ..core.csv_importer import import_projects_with_report
from ..core.project_io import TEMPLATE_PATH, list_projects, load_project, save_project
from ..core.project_models import Project
from ..core.validators import validate_project
from .report_generator import generate_md_report

MENU = """
==== Satellite Store Business Planning and Forecasting ====
1. Create a new project
2. Load a project (name or JSON path)
3. Save the current project
4. Import projects from CSV (template: src/data/template.csv)
5. Validate the current project
6. Run order forecast and profit analysis
7. Adjust forecast parameters
8. Export Markdown feasibility report
0. Exit
"""


def _input(prompt: str) -> str:
    return input(prompt)


def ask(label: str, default: Optional[str] = None) -> str:
    suffix = f" [{default}]" if default is not None else ""
    text = _input(f"{label}{suffix}: ").strip()
    if not text and default is not None:
        return default
    return text


def ask_number(label: str, default: Optional[float] = None,
               minimum: Optional[float] = None, maximum: Optional[float] = None) -> float:
    while True:
        raw = ask(label, None if default is None else f"{default}")
        try:
            value = float(raw)
        except ValueError:
            print("  Please enter a number.")
            continue
        if minimum is not None and value < minimum:
            print(f"  Value must be >= {minimum}.")
            continue
        if maximum is not None and value > maximum:
            print(f"  Value must be <= {maximum}.")
            continue
        return value


def prompt_categories() -> Dict[str, float]:
    print("Enter category composition as 'name ratio' (e.g. 'staple 0.5'). Blank line to finish.")
    categories: Dict[str, float] = {}
    while True:
        line = _input("  category: ").strip()
        if not line:
            break
        parts = line.split()
        if len(parts) != 2:
            print("  Format: name ratio")
            continue
        try:
            ratio = float(parts[1])
        except ValueError:
            print("  Ratio must be a number.")
            continue
        if ratio < 0:
            print("  Ratio must not be negative.")
            continue
        categories[parts[0]] = ratio
    if not categories:
        categories = {"general": 1.0}
    return categories


def create_project_interactive() -> Project:
    print("\n-- New project (ratios are decimals, e.g. 0.05 = 5%) --")
    name = ask("Project name")
    city = ask("City")
    area = ask("Area (region)")
    print("Business district types: " + ", ".join(LOCATION_FACTORS.keys()))
    circle = ask("Business district type", "mixed")
    longitude = ask_number("Longitude", 0.0, -180, 180)
    latitude = ask_number("Latitude", 0.0, -90, 90)
    categories = prompt_categories()
    avg_price = ask_number("Average item price", 35.0, 1, 1000)
    daily_customers = ask_number("Daily passing customers (exposure)", 800.0, 0)
    conversion = ask_number("In-store conversion rate", 0.30, 0, 1)
    ingredient = ask_number("Ingredient cost ratio", 0.32, 0, 1)
    packaging = ask_number("Packaging cost ratio", 0.04, 0, 1)
    rent = ask_number("Monthly rent", 30000.0, 0)
    labor = ask_number("Monthly labor cost", 45000.0, 0)
    marketing = ask_number("Monthly marketing cost", 5000.0, 0)
    commission = ask_number("Commission rate", 0.0, 0, 1)
    platform_fee = ask_number("Platform fee rate", 0.05, 0, 1)
    investment = ask_number("Initial investment", 500000.0, 0)
    return Project(
        name=name, city=city, area=area, business_circle_type=circle,
        longitude=longitude, latitude=latitude, categories=categories,
        avg_item_price=avg_price, daily_customers=daily_customers,
        conversion_rate=conversion, ingredient_cost_ratio=ingredient,
        packaging_cost_ratio=packaging, monthly_rent=rent,
        monthly_labor_cost=labor, monthly_marketing_cost=marketing,
        commission_rate=commission, platform_fee_rate=platform_fee,
        initial_investment=investment,
    )


def print_validation(project: Project) -> None:
    report = validate_project(project)
    print("\n-- Validation --")
    if report["errors"]:
        print("Errors:")
        for msg in report["errors"]:
            print(f"  [ERROR] {msg}")
    else:
        print("Range checks passed.")
    for msg in report["warnings"]:
        print(f"  [WARN] {msg}")
    print("Benchmarks:")
    for msg in report["benchmarks"]:
        print(f"  {msg}")


def run_analysis(project: Project) -> Dict:
    prediction = predict_daily_orders(project)
    results = analyze_costs_and_profits(project, prediction)
    results.update(perform_sensitivity_analysis(project, results))
    return results


def _payback_text(months: float) -> str:
    if months >= 999.0:
        return "not recovered within the modelled horizon"
    return f"{months:.1f} months"


def print_kpis(results: Dict) -> None:
    print("\n-- Key performance indicators --")
    print(f"  Average daily orders : {results['predicted_daily_orders']:.1f}")
    print(f"  Customer unit price  : {results['avg_item_price']:.2f}")
    print(f"  Gross profit margin  : {results['gross_profit_margin']:.1%}")
    print(f"  Monthly net profit   : {results['net_profit']:,.2f}")
    print(f"  Payback period       : {_payback_text(results['payback_period_months'])}")
    print(f"  Break-even orders/day: {results['break_even_daily_orders']:.1f}")
    print("\n  Sensitivity ranking (net profit change for +10% factor):")
    for idx, (name, change) in enumerate(results.get("sensitivity_analysis", []), start=1):
        print(f"    {idx:>2}. {name:<26} {change:+.2%}")
    print("\n  Suggested improvement areas:")
    for text in results.get("suggestions", []):
        print(f"    - {text}")


def import_csv_flow() -> Optional[Project]:
    raw = ask("CSV path", str(TEMPLATE_PATH))
    projects, errors = import_projects_with_report(raw)
    print(f"Imported {len(projects)} project(s).")
    for err in errors:
        print(f"  [skipped] {err}")
    if not projects:
        return None
    for idx, proj in enumerate(projects, start=1):
        print(f"  {idx}. {proj.name} | {proj.city} {proj.area} | "
              f"price {proj.avg_item_price} | customers {proj.daily_customers}")
    choice = ask("Select project number to work on (blank to skip)", "")
    if not choice:
        return None
    try:
        selected = projects[int(choice) - 1]
    except (ValueError, IndexError):
        print("Invalid selection.")
        return None
    if ask("Save this project to src/data/projects? (y/n)", "y").lower().startswith("y"):
        print(f"Saved to {save_project(selected)}")
    return selected


def adjust_parameters_flow() -> None:
    params = get_parameters()
    print("\n-- Forecast parameters --")
    subsidy = ask_number("Platform subsidy rate (0-0.5)", params.platform_subsidy_rate, 0, 0.5)
    elasticity = ask_number("Price elasticity coefficient (0-5)", params.price_elasticity, 0, 5)
    influence = ask_number("Category influence factor (0.1-3)", params.category_influence, 0.1, 3)
    set_parameters(platform_subsidy_rate=subsidy, price_elasticity=elasticity,
                   category_influence=influence)
    print("Parameters updated.")


def main(argv: Optional[list] = None) -> int:
    project: Optional[Project] = None
    results: Optional[Dict] = None
    print("Satellite Store Business Planning and Forecasting System")
    try:
        while True:
            print(MENU)
            choice = ask("Select an option", "0")
            if choice == "1":
                project = create_project_interactive()
                results = None
                print_validation(project)
            elif choice == "2":
                name = ask("Project name or JSON path")
                try:
                    project = load_project(name)
                    results = None
                    print(f"Loaded project '{project.name}'.")
                except (FileNotFoundError, ValueError) as exc:
                    print(f"Load failed: {exc}")
                    if list_projects():
                        print("Available projects: " + ", ".join(list_projects()))
            elif choice == "3":
                if project is None:
                    print("No project loaded.")
                else:
                    print(f"Saved to {save_project(project)}")
            elif choice == "4":
                imported = import_csv_flow()
                if imported is not None:
                    project = imported
                    results = None
            elif choice == "5":
                if project is None:
                    print("No project loaded.")
                else:
                    print_validation(project)
            elif choice == "6":
                if project is None:
                    print("No project loaded.")
                else:
                    results = run_analysis(project)
                    print_kpis(results)
            elif choice == "7":
                adjust_parameters_flow()
                results = None
            elif choice == "8":
                if project is None:
                    print("No project loaded.")
                else:
                    if results is None:
                        results = run_analysis(project)
                    path = generate_md_report(project, results)
                    print(f"Report written to {path}")
            elif choice == "0":
                print("Goodbye.")
                return 0
            else:
                print("Invalid option.")
    except (EOFError, KeyboardInterrupt):
        print("\nExiting.")
        return 0
