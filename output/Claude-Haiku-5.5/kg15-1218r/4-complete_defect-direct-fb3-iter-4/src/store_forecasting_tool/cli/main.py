"""Interactive command-line interface for the store planning and forecasting tool.

Run from the task root with:
    python -m src.store_forecasting_tool.cli.main
"""
from __future__ import annotations

import dataclasses
from dataclasses import dataclass, field
from typing import Optional

from ..core.paths import TEMPLATE_PATH
from ..core.project_models import Project, save_project, load_project, list_projects
from ..core.validators import (
    validate_project,
    FIELD_RANGES,
    INDUSTRY_BENCHMARKS,
    KNOWN_BUSINESS_CIRCLE_TYPES,
)
from ..core.data_import import import_projects_from_csv
from ..analysis.prediction_engine import (
    predict_daily_orders,
    DEFAULT_SUBSIDY_RATE,
    DEFAULT_PRICE_ELASTICITY,
    DEFAULT_CATEGORY_INFLUENCE,
)
from ..analysis.cost_analyzer import (
    analyze_costs_and_profits,
    perform_sensitivity_analysis,
    NEVER_PAYBACK_MONTHS,
)
from .report_generator import generate_md_report

TEXT_FIELDS = ("name", "city", "area", "business_circle_type")


@dataclass
class Session:
    project: Optional[Project] = None
    prediction: Optional[dict] = None
    analysis: Optional[dict] = None
    settings: dict = field(default_factory=lambda: {
        "subsidy_rate": DEFAULT_SUBSIDY_RATE,
        "price_elasticity": DEFAULT_PRICE_ELASTICITY,
        "category_influence": DEFAULT_CATEGORY_INFLUENCE,
    })

    def invalidate(self) -> None:
        self.prediction = None
        self.analysis = None


# ---------- input helpers ----------

def _ask(prompt: str, default=None) -> str:
    suffix = f" [{default}]" if default is not None else ""
    text = input(f"{prompt}{suffix}: ").strip()
    if not text and default is not None:
        return str(default)
    return text


def _ask_text(prompt: str, default=None) -> str:
    while True:
        text = _ask(prompt, default)
        if text:
            return text
        print("A value is required.")


def _ask_number(prompt: str, default=None, low=None, high=None) -> float:
    while True:
        text = _ask(prompt, default)
        try:
            value = float(text)
        except ValueError:
            print("Please enter a number.")
            continue
        if low is not None and value < low:
            print(f"Value must be at least {low}.")
            continue
        if high is not None and value > high:
            print(f"Value must be at most {high}.")
            continue
        return value


def _input_categories(existing: Optional[dict] = None) -> dict:
    defaults = ["main", "side", "drink"]
    default_count = len(existing) if existing else 3
    count = int(_ask_number("Number of categories", default_count, 1, 10))
    names = list(existing.keys()) if existing else []
    values = list(existing.values()) if existing else []
    categories = {}
    for i in range(count):
        default_name = names[i] if i < len(names) else (defaults[i] if i < len(defaults) else f"category{i + 1}")
        cat_name = _ask_text(f"Category {i + 1} name", default_name)
        default_share = round(values[i] * 100, 2) if i < len(values) else round(100.0 / count, 2)
        share = _ask_number(f"Share of '{cat_name}' (%)", default_share, 0, 100)
        categories[cat_name] = share / 100.0
    total = sum(categories.values())
    if total <= 0:
        print("Shares sum to zero; using equal shares.")
        categories = {k: 1.0 / len(categories) for k in categories}
    else:
        categories = {k: v / total for k, v in categories.items()}
        if abs(total - 1.0) > 0.005:
            print(f"Shares summed to {total * 100:.1f}% and were normalized to 100%.")
    return categories


def _print_messages(errors: list, warnings: list) -> None:
    if not errors and not warnings:
        print("Validation passed: no errors or warnings.")
    for msg in errors:
        print(f"[ERROR] {msg}")
    for msg in warnings:
        print(f"[WARNING] {msg}")


def _format_payback(months: float) -> str:
    if months >= NEVER_PAYBACK_MONTHS:
        return "not recoverable"
    return f"{months:.1f} months"


# ---------- menu actions ----------

def create_project(session: Session) -> None:
    print("\n-- Create a new store project --")
    name = _ask_text("Project (store) name")
    city = _ask_text("City")
    area = _ask_text("Region (area)")
    print("Known business circle types: " + ", ".join(KNOWN_BUSINESS_CIRCLE_TYPES))
    circle = _ask_text("Business circle type", "community")
    lon = _ask_number("Longitude", 0.0, -180, 180)
    lat = _ask_number("Latitude", 0.0, -90, 90)
    categories = _input_categories()
    avg_price = _ask_number("Average item price (CNY)", 35.0, 0.01)
    daily_customers = _ask_number("Daily customers (passenger flow)", 300.0, 0)
    conversion = _ask_number("In-store conversion rate (0-1)", 0.35, 0, 1)
    ingredient = _ask_number("Ingredient cost ratio (0-1)", 0.32, 0, 1)
    packaging = _ask_number("Packaging cost ratio (0-0.5)", 0.04, 0, 0.5)
    rent = _ask_number("Monthly rent (CNY)", 30000.0, 0)
    labor = _ask_number("Monthly labor cost (CNY)", 40000.0, 0)
    marketing = _ask_number("Monthly marketing cost (CNY)", 5000.0, 0)
    commission = _ask_number("Platform commission rate (0-0.5)", 0.06, 0, 0.5)
    platform_fee = _ask_number("Platform fee rate (0-0.5)", 0.03, 0, 0.5)
    investment = _ask_number("Initial investment (CNY)", 300000.0, 0)

    session.project = Project(
        name=name, city=city, area=area, business_circle_type=circle,
        longitude=lon, latitude=lat, categories=categories,
        avg_item_price=avg_price, daily_customers=daily_customers,
        conversion_rate=conversion, ingredient_cost_ratio=ingredient,
        packaging_cost_ratio=packaging, monthly_rent=rent,
        monthly_labor_cost=labor, monthly_marketing_cost=marketing,
        commission_rate=commission, platform_fee_rate=platform_fee,
        initial_investment=investment,
    )
    session.invalidate()
    print(f"Project '{name}' created.")
    errors, warnings = validate_project(session.project)
    _print_messages(errors, warnings)


def load_project_menu(session: Session) -> None:
    names = list_projects()
    if names:
        print("Saved projects: " + ", ".join(names))
    else:
        print("No saved projects found.")
    name = _ask_text("Project name or JSON file path")
    session.project = load_project(name)
    session.invalidate()
    print(f"Loaded project '{session.project.name}'.")


def save_project_menu(session: Session) -> None:
    if session.project is None:
        print("No current project to save.")
        return
    path = save_project(session.project)
    print(f"Project saved to {path}")


def _summary_line(project: Project, results: dict) -> str:
    return (f"{project.name}: orders/day={results['predicted_daily_orders']:.2f}, "
            f"net profit/month={results['net_profit']:,.2f} CNY, "
            f"payback={_format_payback(results['payback_period_months'])}")


def import_csv_menu(session: Session) -> None:
    path = _ask("CSV file path", str(TEMPLATE_PATH))
    try:
        projects = import_projects_from_csv(path)
    except (FileNotFoundError, ValueError) as exc:
        print(f"Import failed: {exc}")
        return
    if not projects:
        print("No projects found in the CSV file.")
        return

    print(f"Imported {len(projects)} project(s). Key metrics:")
    for project in projects:
        errors, warnings = validate_project(project)
        prediction = predict_daily_orders(project)
        results = analyze_costs_and_profits(project, prediction)
        print("  " + _summary_line(project, results))
        for msg in errors:
            print(f"    [ERROR] {msg}")
        for msg in warnings:
            print(f"    [WARNING] {msg}")
        save_project(project)

    session.project = projects[0]
    session.invalidate()
    print(f"All imported projects were saved to the projects directory. "
          f"Current project set to '{projects[0].name}'.")


def edit_parameters(session: Session) -> None:
    if session.project is None:
        print("No current project. Create or load one first.")
        return
    editable = [f.name for f in dataclasses.fields(Project) if f.name != "name"]
    print("\nEditable parameters:")
    for i, name in enumerate(editable, start=1):
        current = getattr(session.project, name)
        print(f"  {i:2d}. {name} = {current}")
    choice = _ask_number("Select parameter number", None, 1, len(editable))
    field_name = editable[int(choice) - 1]
    project = session.project

    if field_name == "categories":
        project.categories = _input_categories(project.categories)
    elif field_name in TEXT_FIELDS:
        setattr(project, field_name, _ask_text(f"New value for {field_name}", getattr(project, field_name)))
    else:
        low, high = FIELD_RANGES[field_name]
        value = _ask_number(f"New value for {field_name} [{low}, {high}]", getattr(project, field_name), low, high)
        setattr(project, field_name, float(value))

    session.invalidate()
    print(f"Parameter '{field_name}' updated.")
    errors, warnings = validate_project(project)
    _print_messages(errors, warnings)


def configure_forecast(session: Session) -> None:
    print("\n-- Forecast settings --")
    settings = session.settings
    settings["subsidy_rate"] = _ask_number("Platform subsidy rate (0-0.5)", settings["subsidy_rate"], 0.0, 0.5)
    settings["price_elasticity"] = _ask_number("Price elasticity coefficient (0-5)", settings["price_elasticity"], 0.0, 5.0)
    settings["category_influence"] = _ask_number("Category influence factor (0-5)", settings["category_influence"], 0.0, 5.0)
    session.invalidate()
    print("Forecast settings updated.")


def validate_menu(session: Session) -> None:
    if session.project is None:
        print("No current project.")
        return
    errors, warnings = validate_project(session.project)
    _print_messages(errors, warnings)
    print("\nIndustry benchmarks:")
    for name, (low, high) in INDUSTRY_BENCHMARKS.items():
        print(f"  {name}: {low:.0%} - {high:.0%}")


def run_analysis(session: Session):
    if session.project is None:
        print("No current project. Create or load one first.")
        return None
    project = session.project
    errors, warnings = validate_project(project)
    if errors:
        _print_messages(errors, warnings)
        print("Fix the errors above before running the analysis.")
        return None

    settings = session.settings
    prediction = predict_daily_orders(
        project,
        subsidy_rate=settings["subsidy_rate"],
        price_elasticity=settings["price_elasticity"],
        category_influence=settings["category_influence"],
    )
    analysis = analyze_costs_and_profits(project, prediction)
    sensitivity = perform_sensitivity_analysis(project, analysis)
    results = {**analysis, **sensitivity}
    session.prediction = prediction
    session.analysis = results

    print("\n== Key performance indicators ==")
    print(f"Average daily orders      : {results['predicted_daily_orders']:.2f}")
    print(f"Average item price (CNY)  : {results['avg_item_price']:.2f}")
    print(f"Customer unit price (CNY) : {results['customer_unit_price']:.2f}")
    print(f"Gross profit margin       : {results['gross_profit_margin']:.2%}")
    print(f"Monthly net profit (CNY)  : {results['net_profit']:,.2f}")
    print(f"Payback period            : {_format_payback(results['payback_period_months'])}")
    be = results["break_even_orders_per_day"]
    be_text = f"{be:.2f} orders/day" if be != float("inf") else "not reachable"
    print(f"Break-even volume         : {be_text}")

    print("\n== Weekly fluctuation curves (orders/day) ==")
    for period, values in prediction["fluctuation_curves"].items():
        print(f"  {period:8s}: {values}")

    print("\n== Sensitivity ranking (net profit change % for +10% factor) ==")
    for name, change in results["sensitivity_analysis"]:
        print(f"  {name:24s} {change:+.2f}%")

    print("\n== Suggestions ==")
    for item in results["suggestions"]:
        print(f"  - {item}")
    return results


def export_report(session: Session) -> None:
    if session.project is None:
        print("No current project.")
        return
    if session.analysis is None:
        if run_analysis(session) is None:
            return
    path = generate_md_report(session.project, session.analysis)
    print(f"Feasibility report written to: {path}")


MENU_TEXT = """
==== Satellite Store Business Planning and Forecasting ====
 1. Create new project
 2. Load project
 3. Save current project
 4. Import projects from CSV
 5. Edit project parameters
 6. Forecast settings (subsidy / elasticity / category influence)
 7. Validate current project
 8. Run forecast and analysis
 9. Export Markdown feasibility report
 0. Exit
"""


def main() -> None:
    session = Session()
    actions = {
        "1": create_project,
        "2": load_project_menu,
        "3": save_project_menu,
        "4": import_csv_menu,
        "5": edit_parameters,
        "6": configure_forecast,
        "7": validate_menu,
        "8": run_analysis,
        "9": export_report,
    }
    while True:
        print(MENU_TEXT)
        try:
            choice = input("Select an option: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nExiting.")
            break
        if choice == "0":
            print("Goodbye.")
            break
        action = actions.get(choice)
        if action is None:
            print("Invalid option, please try again.")
            continue
        try:
            action(session)
        except (ValueError, OSError, KeyError) as exc:
            print(f"Error: {exc}")


if __name__ == "__main__":
    main()
