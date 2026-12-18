"""Interactive command-line interface."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from ..analysis.cost_analyzer import (
    PAYBACK_CAP_MONTHS,
    BREAK_EVEN_CAP,
    analyze_costs_and_profits,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import (
    DEFAULT_CATEGORY_INFLUENCE,
    DEFAULT_PRICE_ELASTICITY,
    DEFAULT_SUBSIDY_RATE,
    predict_daily_orders,
)
from ..core.csv_importer import extract_key_metrics, import_projects_from_csv
from ..core.project_io import TEMPLATE_CSV, list_projects, load_project, save_project
from ..core.project_models import NUMERIC_FIELDS, Project, parse_category_text
from ..core.validators import RANGES, validate_project
from .report_generator import generate_md_report

MENU = """
==== Satellite Store Business Planning & Forecasting ====
 1. Create new project
 2. Load project from JSON
 3. Save current project
 4. Import projects from CSV
 5. Edit project fields
 6. Adjust forecast parameters (subsidy / elasticity / category influence)
 7. Run forecast & cost analysis
 8. Show validation & benchmark check
 9. Export Markdown feasibility report
 0. Exit
"""


class InputClosed(Exception):
    """Raised when standard input is closed."""


@dataclass
class Session:
    project: Optional[Project] = None
    subsidy_rate: float = DEFAULT_SUBSIDY_RATE
    price_elasticity: float = DEFAULT_PRICE_ELASTICITY
    category_influence: float = DEFAULT_CATEGORY_INFLUENCE
    prediction: Optional[dict] = None
    results: Optional[dict] = None
    extra: dict = field(default_factory=dict)

    def require_project(self) -> Project:
        if self.project is None:
            raise ValueError("No project loaded. Create, load or import a project first.")
        return self.project


def _ask(prompt: str, default: Optional[str] = None) -> str:
    suffix = f" [{default}]" if default not in (None, "") else ""
    try:
        raw = input(f"{prompt}{suffix}: ").strip()
    except EOFError as exc:
        raise InputClosed() from exc
    if raw:
        return raw
    return default if default is not None else ""


def _ask_required(prompt: str, default: Optional[str] = None) -> str:
    while True:
        value = _ask(prompt, default)
        if value:
            return value
        print("A value is required.")


def _ask_float(prompt: str, low: float, high: float, default: Optional[float] = None) -> float:
    default_text = None if default is None else f"{default:g}"
    while True:
        raw = _ask(prompt, default_text)
        try:
            value = float(raw)
        except ValueError:
            print("Please enter a number.")
            continue
        if not low <= value <= high:
            print(f"Value must be between {low} and {high}.")
            continue
        return value


def _payback_text(months: float) -> str:
    if months >= PAYBACK_CAP_MONTHS:
        return "Not paid back within horizon"
    return f"{months:.1f} months"


def _break_even_text(value: float) -> str:
    if value >= BREAK_EVEN_CAP:
        return "Not reachable"
    return f"{value:,.1f} orders/day"


def _print_validation(project: Project) -> None:
    report = validate_project(project)
    print("\n-- Validation --")
    if report["errors"]:
        for item in report["errors"]:
            print(f"  ERROR:   {item}")
    else:
        print("  No range errors.")
    for item in report["warnings"]:
        print(f"  WARNING: {item}")
    print("-- Industry benchmarks --")
    for item in report["benchmarks"]:
        print(f"  {item}")


def create_project_interactive() -> Project:
    """Prompt the user for all project parameters."""
    print("\n-- New project --")
    name = _ask_required("Project (store) name")
    city = _ask_required("City")
    area = _ask_required("Region / area")
    business_type = _ask_required(
        "Business district type (e.g. commercial, office, residential, university, transport hub)",
        "commercial",
    )
    longitude = _ask_float("Longitude", -180, 180, 113.0)
    latitude = _ask_float("Latitude", -90, 90, 23.0)
    avg_item_price = _ask_float("Average item price (currency)", 1, 500, 35.0)
    daily_customers = _ask_float("Daily passenger exposure (customers)", 0, 50000, 500.0)
    conversion_rate = _ask_float("In-store conversion rate (0-1)", 0, 1, 0.30)
    ingredient = _ask_float("Ingredient cost ratio (0-1)", 0, 1, 0.31)
    packaging = _ask_float("Packaging cost ratio (0-0.5)", 0, 0.5, 0.04)
    commission = _ask_float("Delivery commission rate (0-0.5)", 0, 0.5, 0.18)
    platform_fee = _ask_float("Platform fee rate (0-0.5)", 0, 0.5, 0.0)
    rent = _ask_float("Monthly rent", 0, 1_000_000, 20000.0)
    labor = _ask_float("Monthly labor cost", 0, 10_000_000, 40000.0)
    marketing = _ask_float("Monthly marketing cost", 0, 1_000_000, 3000.0)
    investment = _ask_float("Initial investment", 0, 100_000_000, 300000.0)
    categories_text = _ask_required("Category mix (name:ratio, e.g. main:0.5,side:0.2,drink:0.3)",
                                    "main:0.5,side:0.2,drink:0.3")
    while True:
        try:
            categories = parse_category_text(categories_text)
            break
        except ValueError as exc:
            print(f"Invalid category mix: {exc}")
            categories_text = _ask_required("Category mix (name:ratio)")

    return Project(
        name=name,
        city=city,
        area=area,
        business_circle_type=business_type,
        longitude=longitude,
        latitude=latitude,
        avg_item_price=avg_item_price,
        daily_customers=daily_customers,
        conversion_rate=conversion_rate,
        ingredient_cost_ratio=ingredient,
        packaging_cost_ratio=packaging,
        monthly_rent=rent,
        monthly_labor_cost=labor,
        monthly_marketing_cost=marketing,
        commission_rate=commission,
        platform_fee_rate=platform_fee,
        initial_investment=investment,
        categories=categories,
    )


def edit_project_field(session: Session) -> None:
    project = session.require_project()
    print("\nEditable fields:")
    editable = list(NUMERIC_FIELDS) + ["name", "city", "area", "business_circle_type", "categories"]
    for index, field_name in enumerate(editable, start=1):
        print(f"  {index:2d}. {field_name}")
    choice = _ask("Field name or number")
    if choice.isdigit() and 1 <= int(choice) <= len(editable):
        choice = editable[int(choice) - 1]
    if choice not in editable:
        print("Unknown field.")
        return
    if choice == "categories":
        text = _ask_required("New category mix (name:ratio,...)")
        project.categories = parse_category_text(text)
    elif choice in ("name", "city", "area", "business_circle_type"):
        setattr(project, choice, _ask_required(f"New {choice}", str(getattr(project, choice))))
    else:
        low, high = RANGES[choice]
        value = _ask_float(f"New value for {choice}", low, high, float(getattr(project, choice)))
        setattr(project, choice, value)
    session.results = None
    session.prediction = None
    _print_validation(project)


def edit_forecast_parameters(session: Session) -> None:
    print("\n-- Forecast parameters --")
    session.subsidy_rate = _ask_float("Platform subsidy rate (0-0.5)", 0.0, 0.5, session.subsidy_rate)
    session.price_elasticity = _ask_float("Price elasticity coefficient (0-5)", 0.0, 5.0, session.price_elasticity)
    session.category_influence = _ask_float("Category influence factor (0-3)", 0.0, 3.0, session.category_influence)
    session.results = None
    session.prediction = None


def run_forecast(session: Session) -> None:
    project = session.require_project()
    prediction = predict_daily_orders(
        project,
        subsidy_rate=session.subsidy_rate,
        price_elasticity=session.price_elasticity,
        category_influence=session.category_influence,
    )
    results = analyze_costs_and_profits(project, prediction)
    results.update(perform_sensitivity_analysis(project, results))
    results["fluctuation"] = prediction["fluctuation"]
    session.prediction = prediction
    session.results = results
    print_kpis(session)


def print_kpis(session: Session) -> None:
    if session.results is None or session.prediction is None:
        raise ValueError("Run the forecast first (option 7).")
    r = session.results
    fluct = session.prediction["fluctuation"]
    print("\n=== Key Performance Indicators ===")
    print(f"Average daily orders     : {r['predicted_daily_orders']:,.1f}")
    print(f"Customer unit price      : {r['avg_item_price']:,.2f} (list {r['list_item_price']:,.2f})")
    print(f"Gross profit margin      : {r['gross_profit_margin']:.1%}")
    print(f"Monthly revenue          : {r['monthly_revenue']:,.2f}")
    print(f"Net profit (monthly)     : {r['net_profit']:,.2f}")
    print(f"Payback period           : {_payback_text(r['payback_period_months'])}")
    print(f"Break-even volume        : {_break_even_text(r['break_even_daily_orders'])}")
    print(f"Margin of safety         : {r['margin_of_safety']:.1%}")
    print("\n-- Order fluctuation by day type --")
    print(f"  Weekday: {fluct['weekday']:,.1f}   Weekend: {fluct['weekend']:,.1f}   "
          f"Holiday: {fluct['holiday']:,.1f}")
    print("\n-- Top sensitivity factors (+10% change, monthly net profit impact) --")
    for factor, impact in r["sensitivity_analysis"][:5]:
        print(f"  {factor:<24} {float(impact):+,.2f}")
    print("\n-- Suggested improvement areas --")
    for index, text in enumerate(r["suggestions"], start=1):
        print(f"  {index}. {text}")


def load_interactive(session: Session) -> None:
    names = list_projects()
    if names:
        print("Saved projects: " + ", ".join(names))
    else:
        print("No saved projects found in src/data/projects/.")
    name = _ask_required("Project name or JSON file path")
    session.project = load_project(name)
    session.results = None
    session.prediction = None
    print(f"Loaded project '{session.project.name}'.")
    _print_validation(session.project)


def save_interactive(session: Session) -> None:
    project = session.require_project()
    path = save_project(project)
    print(f"Saved to {path}")


def import_interactive(session: Session) -> None:
    path_text = _ask("CSV file path", str(TEMPLATE_CSV))
    projects = import_projects_from_csv(path_text)
    if not projects:
        print("No project rows found in the CSV file.")
        return
    print(f"Imported {len(projects)} project(s):")
    for index, project in enumerate(projects, start=1):
        metrics = extract_key_metrics(project)
        print(f"  {index}. {project.name} | {project.city}/{project.area} | "
              f"customers {metrics['daily_customers']:.0f} | price {metrics['avg_item_price']:.2f} | "
              f"conversion {metrics['conversion_rate']:.1%}")
    chosen = int(_ask_float("Select project number to work on", 1, len(projects), 1))
    session.project = projects[chosen - 1]
    session.results = None
    session.prediction = None
    if _ask("Save all imported projects as JSON? (y/n)", "n").lower().startswith("y"):
        for project in projects:
            save_project(project)
        print("All imported projects were saved.")
    _print_validation(session.project)


def export_report(session: Session) -> None:
    project = session.require_project()
    if session.results is None:
        run_forecast(session)
    path = generate_md_report(project, session.results)
    print(f"Feasibility report written to: {path}")


def main(argv: Optional[list] = None) -> int:
    session = Session()
    print("Satellite Store Business Planning and Forecasting System")
    actions = {
        "1": lambda: _set_project(session, create_project_interactive()),
        "2": lambda: load_interactive(session),
        "3": lambda: save_interactive(session),
        "4": lambda: import_interactive(session),
        "5": lambda: edit_project_field(session),
        "6": lambda: edit_forecast_parameters(session),
        "7": lambda: run_forecast(session),
        "8": lambda: _print_validation(session.require_project()),
        "9": lambda: export_report(session),
    }
    try:
        while True:
            print(MENU)
            choice = _ask("Select an option", "0")
            if choice == "0":
                print("Goodbye.")
                return 0
            action = actions.get(choice)
            if action is None:
                print("Unknown option.")
                continue
            try:
                action()
            except (ValueError, KeyError, OSError) as exc:
                print(f"Error: {exc}")
    except InputClosed:
        print("\nInput closed. Exiting.")
        return 0
    except KeyboardInterrupt:
        print("\nInterrupted. Exiting.")
        return 130


def _set_project(session: Session, project: Project) -> None:
    session.project = project
    session.results = None
    session.prediction = None
    _print_validation(project)


if __name__ == "__main__":
    raise SystemExit(main())
