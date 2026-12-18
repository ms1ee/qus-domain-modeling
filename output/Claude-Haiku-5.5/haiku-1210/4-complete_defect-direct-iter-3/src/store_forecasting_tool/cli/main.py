"""Interactive command-line interface."""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Optional, Tuple

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.csv_importer import TEMPLATE_PATH, extract_key_metrics, import_projects_from_csv
from ..core.project_models import Project, parse_categories_text, parse_number
from ..core.project_store import list_projects, load_project, save_project
from ..core.validator import validate_project
from .report_generator import EVALUATION_DIR, generate_md_report

MENU = """
==== Satellite Store Business Planning and Forecasting ====
1. Create new project
2. Load project
3. Save current project
4. Import projects from CSV (template)
5. Adjust forecasting parameters
6. Run forecast and cost analysis
7. Export feasibility report (Markdown)
8. Show current project
0. Exit
"""


class Session:
    def __init__(self) -> None:
        self.project: Optional[Project] = None
        self.prediction: Optional[dict] = None
        self.analysis: Optional[dict] = None


def _read(prompt: str) -> str:
    return input(prompt).strip()


def _ask_text(label: str, default: Optional[str] = None) -> str:
    while True:
        suffix = f" [{default}]" if default is not None else ""
        raw = _read(f"{label}{suffix}: ")
        if raw == "" and default is not None:
            return default
        if raw:
            return raw
        print("A value is required.")


def _ask_number(label: str, default: Optional[float] = None) -> float:
    while True:
        suffix = f" [{default}]" if default is not None else ""
        raw = _read(f"{label}{suffix}: ")
        if raw == "" and default is not None:
            return float(default)
        try:
            return parse_number(raw)
        except ValueError:
            print("Invalid number, please try again (decimals or percentages such as 32% are accepted).")


def _ask_categories() -> dict:
    while True:
        raw = _read("Category ratios (e.g. Rice:0.4, Noodles:0.3, Drinks:0.3): ")
        try:
            categories = parse_categories_text(raw)
        except ValueError as exc:
            print(f"Invalid input: {exc}")
            continue
        if categories:
            return categories
        print("At least one category is required.")


def _print_validation(project: Project) -> bool:
    errors, warnings = validate_project(project)
    for msg in errors:
        print(f"[ERROR] {msg}")
    for msg in warnings:
        print(f"[WARNING] {msg}")
    if not errors and not warnings:
        print("Validation passed with no issues.")
    return not errors


def create_project_interactive() -> Project:
    print("\n-- Create a new project --")
    name = _ask_text("Store name")
    city = _ask_text("City")
    area = _ask_text("Region / district")
    print("Business circle types: commercial, office, residential, campus, tourist, transit, mixed")
    business_circle_type = _ask_text("Business circle type", "mixed")
    longitude = _ask_number("Longitude", 0.0)
    latitude = _ask_number("Latitude", 0.0)
    categories = _ask_categories()
    avg_item_price = _ask_number("Average item price (CNY)", 35.0)
    daily_customers = _ask_number("Daily customers (exposure)", 500.0)
    conversion_rate = _ask_number("In-store conversion rate (decimal, e.g. 0.3)", 0.3)
    ingredient_cost_ratio = _ask_number("Ingredient cost ratio (e.g. 0.32)", 0.32)
    packaging_cost_ratio = _ask_number("Packaging cost ratio (e.g. 0.04)", 0.04)
    monthly_rent = _ask_number("Monthly rent (CNY)", 15000.0)
    monthly_labor_cost = _ask_number("Monthly labor cost (CNY)", 25000.0)
    monthly_marketing_cost = _ask_number("Monthly marketing cost (CNY)", 3000.0)
    commission_rate = _ask_number("Commission rate (e.g. 0.05)", 0.05)
    platform_fee_rate = _ask_number("Platform fee rate (e.g. 0.02)", 0.02)
    initial_investment = _ask_number("Initial investment (CNY)", 300000.0)
    project = Project(
        name=name, city=city, area=area, business_circle_type=business_circle_type,
        longitude=longitude, latitude=latitude, categories=categories,
        avg_item_price=avg_item_price, daily_customers=daily_customers,
        conversion_rate=conversion_rate, ingredient_cost_ratio=ingredient_cost_ratio,
        packaging_cost_ratio=packaging_cost_ratio, monthly_rent=monthly_rent,
        monthly_labor_cost=monthly_labor_cost, monthly_marketing_cost=monthly_marketing_cost,
        commission_rate=commission_rate, platform_fee_rate=platform_fee_rate,
        initial_investment=initial_investment,
    )
    if not _print_validation(project):
        if _read("Errors found. Keep this project anyway? (y/n): ").lower() != "y":
            raise ValueError("Project discarded due to validation errors")
    return project


def run_pipeline(project: Project) -> Tuple[dict, dict]:
    prediction = predict_daily_orders(project)
    analysis = analyze_costs_and_profits(project, prediction)
    analysis.update(perform_sensitivity_analysis(project, analysis))
    return prediction, analysis


def _fmt_payback(value: float) -> str:
    return "Not paid back under current assumptions" if not math.isfinite(value) else f"{value:.1f} months"


def print_summary(prediction: dict, analysis: dict) -> None:
    print("\n-- Key Performance Indicators --")
    print(f"Average daily orders      : {analysis['predicted_daily_orders']:.2f}")
    print(f"Customer unit price (CNY) : {analysis['avg_item_price']:.2f}")
    print(f"Gross profit margin       : {analysis['gross_profit_margin']:.2f}%")
    print(f"Net profit (monthly, CNY) : {analysis['net_profit']:,.2f}")
    print(f"Payback period            : {_fmt_payback(analysis['payback_period_months'])}")
    be = analysis["break_even_daily_orders"]
    print(f"Break-even daily orders   : {'N/A' if not math.isfinite(be) else f'{be:.2f}'}")
    print("\n-- Order fluctuation curves (CNY-free order counts) --")
    print(f"Weekday : {prediction['weekday_curve']}")
    print(f"Weekend : {prediction['weekend_curve']}")
    print(f"Holiday : {prediction['holiday_curve']}")
    print("\n-- Sensitivity ranking (10% change, impact on net profit %) --")
    for name, value in analysis["sensitivity_analysis"]:
        print(f"  {name:<24} {value:+.2f}%")
    print("\n-- Suggestions --")
    for suggestion in analysis["suggestions"]:
        print(f"  - {suggestion}")


def _ensure_analysis(session: Session) -> None:
    if session.project is None:
        raise ValueError("No project loaded. Create, load or import a project first.")
    if session.analysis is None:
        session.prediction, session.analysis = run_pipeline(session.project)


def _adjust_parameters(session: Session) -> None:
    if session.project is None:
        raise ValueError("No project loaded.")
    project = session.project
    print("\n-- Adjust forecasting parameters --")
    print(f"1. Platform subsidy rate (current {project.platform_subsidy_rate})")
    print(f"2. Price elasticity coefficient (current {project.price_elasticity})")
    print(f"3. Category influence factor (current {project.category_influence})")
    print("4. In-store conversion rate")
    print("5. Average item price")
    print("6. Daily customers")
    choice = _read("Select parameter: ")
    if choice == "1":
        project.platform_subsidy_rate = _ask_number("Platform subsidy rate", project.platform_subsidy_rate)
    elif choice == "2":
        project.price_elasticity = _ask_number("Price elasticity", project.price_elasticity)
    elif choice == "3":
        project.category_influence = _ask_number("Category influence factor", project.category_influence)
    elif choice == "4":
        project.conversion_rate = _ask_number("In-store conversion rate", project.conversion_rate)
    elif choice == "5":
        project.avg_item_price = _ask_number("Average item price", project.avg_item_price)
    elif choice == "6":
        project.daily_customers = _ask_number("Daily customers", project.daily_customers)
    else:
        print("Unknown parameter.")
        return
    _print_validation(project)
    session.prediction = None
    session.analysis = None


def _load_project_interactive(session: Session) -> None:
    names = list_projects()
    if names:
        print("Stored projects: " + ", ".join(names))
    else:
        print("No stored projects found in src/data/projects/.")
    target = _read("Project name or JSON file path: ")
    if not target:
        return
    session.project = load_project(target)
    session.prediction = None
    session.analysis = None
    print(f"Loaded project '{session.project.name}'.")
    _print_validation(session.project)


def _import_csv_interactive(session: Session) -> None:
    raw = _read(f"CSV path [{TEMPLATE_PATH}]: ")
    path = Path(raw) if raw else TEMPLATE_PATH
    projects = import_projects_from_csv(path)
    print(f"Imported {len(projects)} project(s).")
    for project in projects:
        print(f"\n[{project.name}] key metrics:")
        for key, value in extract_key_metrics(project).items():
            print(f"   {key}: {value}")
        errors, warnings = validate_project(project)
        for msg in errors + warnings:
            print(f"   note: {msg}")
    for project in projects:
        save_project(project)
    print("All imported projects were saved to src/data/projects/.")
    if projects:
        session.project = projects[0]
        session.prediction = None
        session.analysis = None
        print(f"Current project set to '{projects[0].name}'.")


def main(argv=None) -> int:
    session = Session()
    try:
        while True:
            print(MENU)
            choice = _read("Select an option: ")
            try:
                if choice == "1":
                    session.project = create_project_interactive()
                    session.prediction = None
                    session.analysis = None
                    save_path = save_project(session.project)
                    print(f"Project saved to {save_path}")
                elif choice == "2":
                    _load_project_interactive(session)
                elif choice == "3":
                    if session.project is None:
                        raise ValueError("No project to save.")
                    print(f"Saved to {save_project(session.project)}")
                elif choice == "4":
                    _import_csv_interactive(session)
                elif choice == "5":
                    _adjust_parameters(session)
                elif choice == "6":
                    _ensure_analysis(session)
                    session.prediction, session.analysis = run_pipeline(session.project)
                    print_summary(session.prediction, session.analysis)
                elif choice == "7":
                    _ensure_analysis(session)
                    report_path = generate_md_report(session.project, session.analysis)
                    print(f"Report written to {report_path}")
                    print(f"Chart written to {EVALUATION_DIR / (session.project.name + '_break_even_chart.png')}")
                elif choice == "8":
                    if session.project is None:
                        print("No project loaded.")
                    else:
                        print(json.dumps(session.project.to_dict(), ensure_ascii=False, indent=2))
                elif choice == "0":
                    print("Goodbye.")
                    return 0
                else:
                    print("Unknown option.")
            except (ValueError, FileNotFoundError, OSError, KeyError, json.JSONDecodeError) as exc:
                print(f"Error: {exc}")
    except EOFError:
        return 0
    except KeyboardInterrupt:
        print()
        return 130
