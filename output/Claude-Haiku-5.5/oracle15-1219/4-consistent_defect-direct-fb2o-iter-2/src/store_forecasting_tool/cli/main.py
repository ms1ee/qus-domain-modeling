"""Interactive command-line interface for the store forecasting tool."""
from __future__ import annotations

import json
from typing import Dict, Optional

from ..analysis.cost_analyzer import (
    PAYBACK_CAP_MONTHS,
    UNREACHABLE_ORDERS,
    analyze_costs_and_profits,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import predict_daily_orders
from ..core.data_import import TEMPLATE_PATH, extract_key_metrics, import_projects_from_csv
from ..core.project_io import list_projects, load_project, save_project
from ..core.project_models import (
    DEFAULT_CATEGORY_INFLUENCE,
    DEFAULT_PRICE_ELASTICITY,
    DEFAULT_SUBSIDY_RATE,
    PARAMETER_ORDER,
    SENSITIVITY_FACTORS,
    Project,
)
from ..core.validators import check_field, validate_project
from .report_generator import EVALUATION_DIR, generate_md_report

ADJUSTABLE = SENSITIVITY_FACTORS + ("categories",)

MENU = """
========== Satellite Store Forecasting ==========
 1. Create new project
 2. Load project
 3. Import projects from CSV
 4. Adjust forecast variables
 5. Show KPIs and forecast
 6. Export feasibility report (Markdown + chart)
 7. Save current project
 8. Exit
=================================================
"""


def _input(prompt: str) -> str:
    return input(prompt).strip()


def ask_text(label: str, default: Optional[str] = None) -> str:
    suffix = "" if default is None else f" [{default}]"
    while True:
        raw = _input(f"{label}{suffix}: ")
        if raw == "" and default is not None:
            return default
        if raw:
            return raw
        print("  A value is required.")


def ask_number(field_name: str, label: str, default: Optional[float] = None) -> float:
    suffix = "" if default is None else f" [{default}]"
    while True:
        raw = _input(f"{label}{suffix}: ")
        if raw == "" and default is not None:
            raw = str(default)
        try:
            value = float(raw)
        except ValueError:
            print("  Please enter a valid number.")
            continue
        message = check_field(field_name, value)
        if message:
            print(f"  {message}")
            continue
        return value


def ask_categories() -> Dict[str, float]:
    print("Enter category proportions as name=percent pairs, e.g. main_dish=50,side_dish=30,beverage_dessert=20")
    while True:
        raw = _input("Categories: ")
        try:
            pairs: Dict[str, float] = {}
            for chunk in raw.split(","):
                if "=" not in chunk:
                    raise ValueError("each entry must look like name=percent")
                name, pct = chunk.split("=", 1)
                name = name.strip()
                if not name:
                    raise ValueError("empty category name")
                value = float(pct.strip().rstrip("%")) / 100.0
                if value < 0:
                    raise ValueError("proportions cannot be negative")
                pairs[name] = value
            if not pairs:
                raise ValueError("no categories entered")
            total = sum(pairs.values())
            if abs(total - 1.0) > 0.01:
                raise ValueError(f"proportions sum to {total * 100:.1f}%, expected 100%")
            return pairs
        except ValueError as exc:
            print(f"  Invalid input: {exc}")


def create_project_interactively() -> Project:
    print("\n-- New project --")
    name = ask_text("Project name")
    city = ask_text("City")
    area = ask_text("Region")
    circle = ask_text(
        "Business district type (commercial, office, residential, university, tourist, "
        "transport_hub, mixed, community)"
    )
    longitude = ask_number("longitude", "Longitude (-180 to 180)")
    latitude = ask_number("latitude", "Latitude (-90 to 90)")
    categories = ask_categories()
    avg_price = ask_number("avg_item_price", "Average item price (CNY)")
    daily_customers = ask_number("daily_customers", "Daily passing customers (traffic)")
    conversion = ask_number("conversion_rate", "Conversion rate (0-1, e.g. 0.3)")
    ingredient = ask_number("ingredient_cost_ratio", "Ingredient cost ratio (0-1, e.g. 0.32)")
    packaging = ask_number("packaging_cost_ratio", "Packaging cost ratio (0-1, e.g. 0.05)")
    rent = ask_number("monthly_rent", "Monthly rent (CNY)")
    labor = ask_number("monthly_labor_cost", "Monthly labor cost (CNY)")
    marketing = ask_number("monthly_marketing_cost", "Monthly marketing cost (CNY)")
    commission = ask_number("commission_rate", "Commission rate (0-1)")
    platform_fee = ask_number("platform_fee_rate", "Platform fee rate (0-1)")
    investment = ask_number("initial_investment", "Initial investment (CNY)")
    subsidy = ask_number("subsidy_rate", "Platform subsidy rate", DEFAULT_SUBSIDY_RATE)
    elasticity = ask_number("price_elasticity", "Price elasticity coefficient", DEFAULT_PRICE_ELASTICITY)
    influence = ask_number("category_influence", "Category influence factor", DEFAULT_CATEGORY_INFLUENCE)

    return Project(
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
        subsidy_rate=subsidy,
        price_elasticity=elasticity,
        category_influence=influence,
    )


def review_project(project: Project) -> bool:
    """Print validation messages. Returns True when there are no blocking errors."""
    messages = validate_project(project)
    for error in messages["errors"]:
        print(f"  ERROR: {error}")
    for warning in messages["warnings"]:
        print(f"  WARNING: {warning}")
    if not messages["errors"] and not messages["warnings"]:
        print("  Validation passed with no warnings.")
    return not messages["errors"]


def show_kpis(project: Project) -> None:
    prediction = predict_daily_orders(project)
    results = analyze_costs_and_profits(project, prediction)
    sensitivity = perform_sensitivity_analysis(project, results)

    payback = float(results["payback_period_months"])
    payback_text = "not recoverable" if payback >= PAYBACK_CAP_MONTHS else f"{payback:.1f} months"
    break_even = float(results["break_even_daily_orders"])
    break_even_text = "unreachable" if break_even >= UNREACHABLE_ORDERS else f"{break_even:.1f} orders/day"

    print(f"\n-- KPIs for {project.name} --")
    print(f"  Average daily orders      : {results['predicted_daily_orders']:.1f}")
    print(f"  Customer unit price       : {results['avg_item_price']:.2f} CNY")
    print(f"  Gross profit margin       : {results['gross_profit_margin']:.1%}")
    print(f"  Monthly net profit        : {results['net_profit']:,.2f} CNY")
    print(f"  Payback period            : {payback_text}")
    print(f"  Break-even daily orders   : {break_even_text}")
    print(f"  Weekday / weekend / holiday orders: {prediction['weekday_orders']:.1f} / "
          f"{prediction['weekend_orders']:.1f} / {prediction['holiday_orders']:.1f}")
    print("  Top sensitivity factors (impact on monthly net profit):")
    for name, impact in sensitivity["sensitivity_analysis"][:5]:
        print(f"    - {name}: {impact:,.2f} CNY")
    print("  Improvement suggestions:")
    for index, text in enumerate(sensitivity["suggestions"], start=1):
        print(f"    {index}. {text}")


def adjust_variables(project: Project) -> None:
    print("\nAdjustable variables:")
    for index, name in enumerate(ADJUSTABLE, start=1):
        value = getattr(project, name) if name != "categories" else project.categories
        print(f"  {index:2d}. {name} = {value}")
    while True:
        raw = _input("Variable to change (name, blank to finish): ")
        if not raw:
            break
        if raw not in ADJUSTABLE:
            print("  Unknown variable name.")
            continue
        if raw == "categories":
            project.categories = ask_categories()
        else:
            setattr(project, raw, ask_number(raw, f"New value for {raw}", float(getattr(project, raw))))
        print(f"  {raw} updated.")


def import_from_csv() -> Optional[Project]:
    raw = _input(f"CSV path [{TEMPLATE_PATH}]: ") or str(TEMPLATE_PATH)
    try:
        projects = import_projects_from_csv(raw)
    except (OSError, ValueError) as exc:
        print(f"  Import failed: {exc}")
        return None
    if not projects:
        print("  No data rows found in the CSV file.")
        return None

    first_valid: Optional[Project] = None
    for project in projects:
        print(f"\n-- Imported: {project.name} --")
        for key, value in extract_key_metrics(project).items():
            print(f"  {key}: {value}")
        messages = validate_project(project)
        for warning in messages["warnings"]:
            print(f"  WARNING: {warning}")
        if messages["errors"]:
            for error in messages["errors"]:
                print(f"  ERROR: {error}")
            print("  Skipped saving this project because of errors.")
            continue
        path = save_project(project)
        print(f"  Saved to {path}")
        if first_valid is None:
            first_valid = project
    return first_valid


def choose_project() -> Optional[Project]:
    names = list_projects()
    if names:
        print("Stored projects: " + ", ".join(names))
    else:
        print("No stored projects found.")
    raw = _input("Project name or JSON path: ")
    if not raw:
        return None
    try:
        return load_project(raw)
    except (FileNotFoundError, ValueError, TypeError, json.JSONDecodeError) as exc:
        print(f"  Load failed: {exc}")
        return None


def export_report(project: Project) -> None:
    prediction = predict_daily_orders(project)
    results = analyze_costs_and_profits(project, prediction)
    sensitivity = perform_sensitivity_analysis(project, results)
    merged = {**results, **sensitivity}
    md_path = generate_md_report(project, merged)
    chart_path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    print(f"  Markdown report written to: {md_path}")
    print(f"  Break-even chart written to: {chart_path}")


def _require(project: Optional[Project]) -> Optional[Project]:
    if project is None:
        print("  Create, load or import a project first.")
    return project


def main() -> None:
    current: Optional[Project] = None
    print("Satellite Store Business Planning and Forecasting System")
    while True:
        print(MENU)
        choice = _input("Select an option: ")
        try:
            if choice == "1":
                project = create_project_interactively()
                if review_project(project):
                    current = project
                    path = save_project(project)
                    print(f"  Project saved to {path}")
                else:
                    print("  Project not saved; please correct the errors and try again.")
            elif choice == "2":
                loaded = choose_project()
                if loaded is not None:
                    current = loaded
                    print(f"  Loaded project '{loaded.name}'.")
            elif choice == "3":
                imported = import_from_csv()
                if imported is not None:
                    current = imported
            elif choice == "4":
                project = _require(current)
                if project is not None:
                    adjust_variables(project)
            elif choice == "5":
                project = _require(current)
                if project is not None:
                    show_kpis(project)
            elif choice == "6":
                project = _require(current)
                if project is not None:
                    export_report(project)
            elif choice == "7":
                project = _require(current)
                if project is not None:
                    path = save_project(project)
                    print(f"  Project saved to {path}")
            elif choice in ("8", "q", "Q", "exit"):
                break
            else:
                print("  Unknown option.")
        except (ValueError, OSError, KeyError, ZeroDivisionError) as exc:
            print(f"  Error: {exc}")
    print("Goodbye.")


if __name__ == "__main__":
    main()
