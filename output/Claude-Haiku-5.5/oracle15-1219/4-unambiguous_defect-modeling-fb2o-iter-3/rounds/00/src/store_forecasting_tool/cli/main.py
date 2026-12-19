"""Interactive command-line interface for the store forecasting tool."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

from ..analysis.cost_analyzer import (NEVER_PAYBACK_MONTHS,
                                      UNREACHABLE_BREAK_EVEN_ORDERS,
                                      analyze_costs_and_profits,
                                      perform_sensitivity_analysis)
from ..analysis.prediction_engine import predict_daily_orders
from ..config import PROJECTS_DIR, TEMPLATE_CSV
from ..core.csv_importer import import_projects
from ..core.project_models import Project
from ..core.validation import RULES, get_benchmark
from .report_generator import generate_md_report

MENU = """
==== Satellite Store Business Planning & Forecasting ====
1. Create new project
2. Load project from JSON
3. Save current project
4. Import projects from CSV template
5. Adjust forecast parameters (subsidy / elasticity / category influence)
6. Run forecast and cost analysis
7. Export Markdown feasibility report
8. Show current project
0. Quit
"""


class Session:
    """Holds the currently active project and its latest analysis."""

    def __init__(self) -> None:
        self.project: Optional[Project] = None
        self.analysis: Optional[dict] = None


# ----- input helpers ---------------------------------------------------
def _text(label: str, default: str = "") -> str:
    suffix = f" [{default}]" if default else ""
    raw = input(f"{label}{suffix}: ").strip()
    return raw or default


def _number(label: str, attr: str, default: float) -> float:
    rule = RULES[attr]
    hint = f"{rule.min_value:g} to {rule.max_value:g}"
    while True:
        raw = input(f"{label} [{default:g}] ({hint}): ").strip()
        if not raw:
            value = float(default)
        else:
            try:
                value = float(raw)
            except ValueError:
                print("Please enter a number.")
                continue
        message = rule.check(value)
        if message:
            print(message)
            continue
        return value


def _categories() -> dict:
    while True:
        raw = input("Categories as name:ratio pairs, comma-separated "
                    "(e.g. Staple:0.5,Drinks:0.3,Snacks:0.2): ").strip()
        try:
            cats = {}
            for part in raw.split(","):
                name, ratio = part.split(":")
                if name.strip():
                    cats[name.strip()] = float(ratio)
            if cats:
                return cats
        except ValueError:
            pass
        print("Invalid format, please try again.")


# ----- actions -----------------------------------------------------------
def create_project() -> Optional[Project]:
    print("\n-- New project --")
    print(f"Industry benchmarks: ingredient cost {get_benchmark('ingredient_cost_ratio'):.0%}, "
          f"packaging {get_benchmark('packaging_cost_ratio'):.0%}, "
          f"conversion {get_benchmark('conversion_rate'):.0%}")
    name = _text("Project name", "Store-001")
    city = _text("City", "")
    area = _text("Region / area", "")
    business_type = _text("Business district type (commercial, office, residential, "
                          "university, transport, tourist, mixed, community)", "commercial")
    longitude = _number("Longitude", "longitude", 113.0)
    latitude = _number("Latitude", "latitude", 23.0)
    categories = _categories()
    avg_item_price = _number("Average item price", "avg_item_price", 30.0)
    daily_customers = _number("Daily customer flow", "daily_customers", 300.0)
    conversion_rate = _number("In-store conversion rate (fraction)", "conversion_rate", 0.35)
    ingredient_ratio = _number("Ingredient cost ratio (fraction of revenue)",
                               "ingredient_cost_ratio", 0.30)
    packaging_ratio = _number("Packaging cost ratio (fraction of revenue)",
                              "packaging_cost_ratio", 0.04)
    rent = _number("Monthly rent", "monthly_rent", 15000.0)
    labor = _number("Monthly labor cost", "monthly_labor_cost", 30000.0)
    marketing = _number("Monthly marketing cost", "monthly_marketing_cost", 3000.0)
    commission = _number("Delivery commission rate", "commission_rate", 0.05)
    platform_fee = _number("Platform fee rate", "platform_fee_rate", 0.03)
    investment = _number("Initial investment", "initial_investment", 300000.0)
    subsidy = _number("Platform subsidy rate", "subsidy_rate", 0.05)
    elasticity = _number("Price elasticity coefficient", "price_elasticity", 1.5)
    influence = _number("Category influence factor", "category_influence", 1.0)

    project = Project(
        name=name, city=city, area=area, business_circle_type=business_type,
        longitude=longitude, latitude=latitude, categories=categories,
        avg_item_price=avg_item_price, daily_customers=daily_customers,
        conversion_rate=conversion_rate, ingredient_cost_ratio=ingredient_ratio,
        packaging_cost_ratio=packaging_ratio, monthly_rent=rent,
        monthly_labor_cost=labor, monthly_marketing_cost=marketing,
        commission_rate=commission, platform_fee_rate=platform_fee,
        initial_investment=investment, subsidy_rate=subsidy,
        price_elasticity=elasticity, category_influence=influence,
    )
    errors, warnings = project.validate()
    for message in warnings:
        print("Warning:", message)
    if errors:
        for message in errors:
            print("Error:", message)
        print("Project was not created.")
        return None
    print(f"Project '{name}' created.")
    return project


def load_project(session: Session) -> None:
    files = Project.list_saved_projects()
    if not files:
        print(f"No saved projects found in {PROJECTS_DIR}")
        return
    for index, file_path in enumerate(files, start=1):
        print(f"{index}. {file_path.name}")
    choice = _text("Select a number or enter a file path")
    if choice.isdigit() and 1 <= int(choice) <= len(files):
        path = files[int(choice) - 1]
    else:
        path = Path(choice)
    try:
        session.project = Project.load(path)
    except (OSError, ValueError) as exc:
        print("Failed to load project:", exc)
        return
    session.analysis = None
    print(f"Loaded project '{session.project.name}'.")


def save_project(session: Session) -> None:
    if session.project is None:
        print("No project to save.")
        return
    path = session.project.save()
    print(f"Project saved to {path}")


def import_csv(session: Session) -> None:
    path_text = _text("CSV file path", str(TEMPLATE_CSV))
    try:
        projects, messages = import_projects(path_text)
    except (OSError, ValueError) as exc:
        print("Import failed:", exc)
        return
    for message in messages:
        print(" -", message)
    print(f"Imported {len(projects)} store project(s).")
    if not projects:
        return
    for project in projects:
        project.save()
    session.project = projects[0]
    session.analysis = None
    print(f"Active project set to '{session.project.name}'.")


def adjust_parameters(session: Session) -> None:
    if session.project is None:
        print("No project loaded.")
        return
    project = session.project
    project.subsidy_rate = _number("Platform subsidy rate", "subsidy_rate", project.subsidy_rate)
    project.price_elasticity = _number("Price elasticity coefficient", "price_elasticity",
                                       project.price_elasticity)
    project.category_influence = _number("Category influence factor", "category_influence",
                                         project.category_influence)
    session.analysis = None
    print("Parameters updated.")


def _print_summary(analysis: dict) -> None:
    payback = analysis["payback_period_months"]
    payback_text = ("not within model horizon" if payback >= NEVER_PAYBACK_MONTHS
                    else f"{payback:.1f} months")
    break_even = analysis["break_even_daily_orders"]
    break_even_text = ("not reachable" if break_even >= UNREACHABLE_BREAK_EVEN_ORDERS
                       else f"{break_even:.1f} orders/day")
    print("\n-- Key performance indicators --")
    print(f"Average daily orders : {analysis['predicted_daily_orders']:.1f}")
    print(f"Customer unit price  : {analysis['avg_item_price']:.2f}")
    print(f"Gross profit margin  : {analysis['gross_profit_margin']:.1%}")
    print(f"Net profit (monthly) : {analysis['net_profit']:,.2f}")
    print(f"Payback period       : {payback_text}")
    print(f"Break-even volume    : {break_even_text}")
    print("\n-- Sensitivity ranking (impact on net profit for +10% change) --")
    for rank, (name, value) in enumerate(analysis.get("sensitivity_analysis", []), start=1):
        print(f"{rank:>2}. {name:<28} {value:+.2f}%")
    print("\n-- Improvement suggestions --")
    for index, text in enumerate(analysis.get("suggestions", []), start=1):
        print(f"{index}. {text}")


def run_analysis(session: Session) -> None:
    if session.project is None:
        print("No project loaded.")
        return
    prediction = predict_daily_orders(session.project)
    analysis = analyze_costs_and_profits(session.project, prediction)
    analysis.update(perform_sensitivity_analysis(session.project, analysis))
    session.analysis = analysis
    _print_summary(analysis)


def export_report(session: Session) -> None:
    if session.project is None:
        print("No project loaded.")
        return
    if session.analysis is None:
        run_analysis(session)
    path = generate_md_report(session.project, session.analysis)
    print(f"Feasibility report written to {path}")


def show_project(session: Session) -> None:
    if session.project is None:
        print("No project loaded.")
        return
    print(json.dumps(session.project.to_dict(), ensure_ascii=False, indent=2))


def main() -> None:
    session = Session()
    while True:
        print(MENU)
        try:
            choice = input("Select option: ").strip()
            if choice == "0":
                print("Goodbye.")
                return
            if choice == "1":
                project = create_project()
                if project is not None:
                    session.project = project
                    session.analysis = None
            elif choice == "2":
                load_project(session)
            elif choice == "3":
                save_project(session)
            elif choice == "4":
                import_csv(session)
            elif choice == "5":
                adjust_parameters(session)
            elif choice == "6":
                run_analysis(session)
            elif choice == "7":
                export_report(session)
            elif choice == "8":
                show_project(session)
            else:
                print("Unknown option, please try again.")
        except (EOFError, KeyboardInterrupt):
            print()
            return
