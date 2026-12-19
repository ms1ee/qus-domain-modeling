"""Interactive command-line interface."""

from __future__ import annotations

import dataclasses
from pathlib import Path
from typing import Optional, Tuple

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.csv_importer import import_projects_from_csv
from ..core.paths import TEMPLATE_CSV
from ..core.project_io import list_projects, load_project, save_project
from ..core.project_models import CIRCLE_TYPE_ALIASES, Project
from ..core.validation import RANGE_RULES, validate_project
from .report_generator import generate_md_report

ADJUSTABLE_FIELDS = [
    "avg_item_price", "daily_customers", "conversion_rate",
    "ingredient_cost_ratio", "packaging_cost_ratio", "monthly_rent",
    "monthly_labor_cost", "monthly_marketing_cost", "commission_rate",
    "platform_fee_rate", "initial_investment", "platform_subsidy_rate",
    "price_elasticity", "category_influence_factor",
]

MENU = """
==== Satellite Store Business Planning & Forecasting ====
Current project: {current}
 1. Create new project
 2. Load project
 3. Save current project
 4. Import projects from CSV
 5. Adjust parameters
 6. Run forecast & cost analysis
 7. Export Markdown feasibility report
 8. Show validation report
 0. Exit
"""


def _ask_text(prompt: str, default: Optional[str] = None, required: bool = False) -> str:
    suffix = f" [{default}]" if default not in (None, "") else ""
    while True:
        raw = input(f"{prompt}{suffix}: ").strip()
        if raw:
            return raw
        if default is not None:
            return default
        if not required:
            return ""
        print("  A value is required.")


def _ask_number(prompt: str, low: float, high: float, default: Optional[float] = None) -> float:
    while True:
        suffix = f" [{default:g}]" if default is not None else ""
        raw = input(f"{prompt} ({low:g} to {high:g}){suffix}: ").strip()
        if raw == "" and default is not None:
            return float(default)
        try:
            value = float(raw.replace(",", ""))
        except ValueError:
            print("  Please enter a number.")
            continue
        if low <= value <= high:
            return value
        print(f"  Value must be between {low:g} and {high:g}.")


def _bounds(field_name: str) -> Tuple[float, float]:
    return RANGE_RULES[field_name]


def _ask_categories() -> dict:
    print("Enter category composition (name and ratio, blank name to finish).")
    categories = {}
    while True:
        name = input("  Category name: ").strip()
        if not name:
            break
        ratio = _ask_number("  Ratio", 0.0, 1.0)
        categories[name] = ratio
    if categories:
        total = sum(categories.values())
        if abs(total - 1.0) > 0.01:
            print(f"  Note: ratios sum to {total:.2f}; they are expected to sum to 1.00.")
    return categories


def create_project_interactive() -> Project:
    print("\n-- Create new project --")
    name = _ask_text("Project name", required=True)
    city = _ask_text("City", default="")
    area = _ask_text("Area / region", default="")
    print("Business district types: " + ", ".join(sorted(set(CIRCLE_TYPE_ALIASES.values()))))
    circle = _ask_text("Business district type", default="default")
    longitude = _ask_number("Longitude", *_bounds("longitude"), default=0.0)
    latitude = _ask_number("Latitude", *_bounds("latitude"), default=0.0)
    categories = _ask_categories()
    avg_price = _ask_number("Average item price (CNY)", *_bounds("avg_item_price"), default=35.0)
    daily_customers = _ask_number("Daily customer flow", *_bounds("daily_customers"), default=300.0)
    conversion = _ask_number("Order conversion rate", *_bounds("conversion_rate"), default=0.30)
    ingredient = _ask_number("Ingredient cost ratio", *_bounds("ingredient_cost_ratio"), default=0.32)
    packaging = _ask_number("Packaging cost ratio", *_bounds("packaging_cost_ratio"), default=0.05)
    rent = _ask_number("Monthly rent (CNY)", *_bounds("monthly_rent"), default=20000.0)
    labor = _ask_number("Monthly labor cost (CNY)", *_bounds("monthly_labor_cost"), default=30000.0)
    marketing = _ask_number("Monthly marketing cost (CNY)", *_bounds("monthly_marketing_cost"), default=5000.0)
    commission = _ask_number("Delivery commission rate", *_bounds("commission_rate"), default=0.10)
    platform_fee = _ask_number("Platform fee rate", *_bounds("platform_fee_rate"), default=0.06)
    investment = _ask_number("Initial investment (CNY)", *_bounds("initial_investment"), default=300000.0)
    subsidy = _ask_number("Platform subsidy rate", *_bounds("platform_subsidy_rate"), default=0.05)
    elasticity = _ask_number("Price elasticity coefficient", *_bounds("price_elasticity"), default=1.5)
    category_factor = _ask_number("Category influence factor", *_bounds("category_influence_factor"), default=1.0)

    project = Project(
        name=name,
        city=city,
        area=area,
        business_circle_type=circle,
        longitude=longitude,
        latitude=latitude,
        categories=categories,
        avg_item_price=avg_price,
        daily_customers=daily_customers,
        conversion_rate=conversion,
        ingredient_cost_ratio=ingredient,
        packaging_cost_ratio=packaging,
        monthly_rent=rent,
        monthly_labor_cost=labor,
        monthly_marketing_cost=marketing,
        commission_rate=commission,
        platform_fee_rate=platform_fee,
        initial_investment=investment,
        platform_subsidy_rate=subsidy,
        price_elasticity=elasticity,
        category_influence_factor=category_factor,
    )
    errors, warnings = validate_project(project)
    _print_messages(errors, warnings)
    return project


def _print_messages(errors, warnings) -> None:
    if not errors and not warnings:
        print("Validation passed with no issues.")
    for message in errors:
        print(f"  [ERROR] {message}")
    for message in warnings:
        print(f"  [WARNING] {message}")


def _run_analysis(project: Project):
    prediction = predict_daily_orders(project)
    analysis = analyze_costs_and_profits(project, prediction)
    sensitivity = perform_sensitivity_analysis(project, analysis)
    analysis.update(sensitivity)
    return prediction, analysis


def _print_summary(project: Project) -> None:
    prediction, analysis = _run_analysis(project)
    print(f"\n==== Results for '{project.name}' ====")
    print(f"Average daily orders      : {analysis['predicted_daily_orders']:.1f}")
    print(f"List price (CNY)          : {analysis['avg_item_price']:.2f}")
    print(f"Customer unit price (CNY) : {analysis['customer_unit_price']:.2f}")
    print(f"Gross profit margin       : {analysis['gross_profit_margin']:.1%}")
    print(f"Monthly net profit (CNY)  : {analysis['net_profit']:,.2f}")
    payback = analysis["payback_period_months"]
    print("Payback period            : " + ("not recovered" if payback < 0 else f"{payback:.1f} months"))
    be = analysis["break_even_daily_orders"]
    print("Break-even orders per day : " + (f"{be:.1f}" if be > 0 else "not reachable"))
    print("Contribution per order    : " + f"{analysis['contribution_margin_per_order']:.2f} CNY")
    print("Period orders/day         : " + ", ".join(
        f"{k}={v:.1f}" for k, v in prediction["period_daily_orders"].items()))
    print("Sensitivity ranking (net profit change for +/-10%):")
    for factor, impact in analysis["sensitivity_analysis"][:6]:
        print(f"  {factor:<26} {impact:+,.2f}")
    print("Improvement suggestions:")
    for index, text in enumerate(analysis["suggestions"], start=1):
        print(f"  {index}. {text}")


def _choose_project_name() -> Optional[str]:
    names = list_projects()
    if not names:
        print("No saved projects found in src/data/projects/.")
        return None
    for index, name in enumerate(names, start=1):
        print(f"  {index}. {name}")
    raw = input("Select project number or name: ").strip()
    if raw.isdigit() and 1 <= int(raw) <= len(names):
        return names[int(raw) - 1]
    return raw or None


def _adjust_parameters(project: Project) -> Project:
    print("\nAdjustable parameters:")
    for index, field_name in enumerate(ADJUSTABLE_FIELDS, start=1):
        print(f"  {index:>2}. {field_name:<26} current = {getattr(project, field_name)}")
    raw = input("Select parameter number (blank to cancel): ").strip()
    if not raw:
        return project
    if not (raw.isdigit() and 1 <= int(raw) <= len(ADJUSTABLE_FIELDS)):
        print("Invalid selection.")
        return project
    field_name = ADJUSTABLE_FIELDS[int(raw) - 1]
    low, high = _bounds(field_name)
    new_value = _ask_number(f"New value for {field_name}", low, high,
                            default=float(getattr(project, field_name)))
    updated = dataclasses.replace(project, **{field_name: new_value})
    print(f"Updated {field_name} to {new_value:g}.")
    return updated


def _import_csv(current: Optional[Project]) -> Optional[Project]:
    raw = input(f"CSV path [{TEMPLATE_CSV}]: ").strip()
    path = Path(raw) if raw else TEMPLATE_CSV
    projects = import_projects_from_csv(path)
    print(f"Imported {len(projects)} project(s).")
    for project in projects:
        prediction = predict_daily_orders(project)
        analysis = analyze_costs_and_profits(project, prediction)
        payback = analysis["payback_period_months"]
        payback_text = "n/a" if payback < 0 else f"{payback:.1f}"
        print(
            f"  {project.name:<20} orders/day={analysis['predicted_daily_orders']:>8.1f} "
            f"unit_price={analysis['customer_unit_price']:>7.2f} "
            f"gross_margin={analysis['gross_profit_margin']:>6.1%} "
            f"net_profit={analysis['net_profit']:>12,.2f} payback={payback_text}"
        )
    if projects:
        choice = input("Set which project as current? (number, blank to skip): ").strip()
        if choice.isdigit() and 1 <= int(choice) <= len(projects):
            current = projects[int(choice) - 1]
        if input("Save all imported projects to src/data/projects/? (y/n): ").strip().lower() == "y":
            for project in projects:
                save_project(project)
            print("Saved imported projects.")
    return current


def main() -> None:
    current: Optional[Project] = None
    while True:
        label = current.name if current else "(none)"
        print(MENU.format(current=label))
        choice = input("Select an option: ").strip()
        try:
            if choice == "1":
                current = create_project_interactive()
            elif choice == "2":
                name = _choose_project_name()
                if name:
                    current = load_project(name)
                    print(f"Loaded project '{current.name}'.")
            elif choice == "3":
                if current is None:
                    print("No current project.")
                else:
                    path = save_project(current)
                    print(f"Saved to {path}")
            elif choice == "4":
                current = _import_csv(current)
            elif choice == "5":
                if current is None:
                    print("No current project.")
                else:
                    current = _adjust_parameters(current)
            elif choice == "6":
                if current is None:
                    print("No current project.")
                else:
                    _print_summary(current)
            elif choice == "7":
                if current is None:
                    print("No current project.")
                else:
                    _, analysis = _run_analysis(current)
                    path = generate_md_report(current, analysis)
                    print(f"Report written to {path}")
            elif choice == "8":
                if current is None:
                    print("No current project.")
                else:
                    errors, warnings = validate_project(current)
                    _print_messages(errors, warnings)
            elif choice == "0":
                print("Goodbye.")
                break
            else:
                print("Unknown option.")
        except (ValueError, OSError, KeyError) as exc:
            print(f"Error: {exc}")
