"""Interactive command-line interface for the store forecasting tool."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.csv_importer import TEMPLATE_PATH, import_projects_from_csv
from ..core.project_models import Project
from ..core.project_storage import (
    PROJECTS_DIR,
    list_project_files,
    load_project,
    save_project,
)
from ..core.validation import get_rule, validate_project
from .report_generator import generate_md_report

BUSINESS_CIRCLE_TYPES = (
    "commercial",
    "office",
    "residential",
    "university",
    "tourist",
    "transport hub",
    "mixed",
)

MENU = """
==== Satellite Store Business Planning and Forecasting ====
1. Create a new store project
2. Load a project from JSON
3. Save current project
4. Import projects from CSV (default template: src/data/template.csv)
5. Adjust forecasting parameters (subsidy rate / elasticity / category influence)
6. Run analysis and show KPIs
7. Export feasibility report (Markdown)
0. Exit
"""


@dataclass
class Session:
    project: Optional[Project] = None
    prediction: Optional[Dict[str, Any]] = None
    analysis: Optional[Dict[str, Any]] = None


def _input(prompt: str) -> str:
    try:
        return input(prompt)
    except EOFError:
        print()
        raise SystemExit(0)


def ask_text(prompt: str, default: Optional[str] = None) -> str:
    while True:
        suffix = f" [{default}]" if default else ""
        raw = _input(f"{prompt}{suffix}: ").strip()
        if raw:
            return raw
        if default is not None:
            return default
        print("A value is required.")


def ask_number(
    prompt: str,
    parameter: Optional[str] = None,
    default: Optional[float] = None,
    percent: bool = False,
) -> float:
    """Ask for a number; percent inputs are converted to fractions before range checks."""
    rule = get_rule(parameter) if parameter else None
    while True:
        suffix = f" [{default:g}]" if default is not None else ""
        unit = " (%)" if percent else ""
        raw = _input(f"{prompt}{unit}{suffix}: ").strip()
        if raw == "" and default is not None:
            return default
        try:
            value = float(raw.replace(",", ""))
        except ValueError:
            print("Please enter a number.")
            continue
        if percent:
            value /= 100.0
        if rule is not None:
            message = rule.check(value)
            if message:
                print(f"Invalid input: {message}")
                continue
        return value


def ask_categories() -> Dict[str, float]:
    while True:
        categories: Dict[str, float] = {}
        print("Enter product categories and their proportions (%). Leave the name blank to finish.")
        while True:
            name = _input("Category name: ").strip()
            if not name:
                break
            proportion = ask_number(f"Proportion of '{name}'", percent=False)
            categories[name] = proportion / 100.0
        total = sum(categories.values())
        if categories and abs(total - 1.0) <= 0.005:
            return categories
        print(f"Proportions sum to {total * 100:.1f}%; they must total 100%. Please re-enter.")


def ask_business_circle_type() -> str:
    print("Business district types: " + ", ".join(BUSINESS_CIRCLE_TYPES))
    return ask_text("Business district type", default="mixed")


def create_project_interactive() -> Project:
    print("\n-- New store project --")
    name = ask_text("Store name")
    city = ask_text("City")
    area = ask_text("Region / area")
    circle = ask_business_circle_type()
    longitude = ask_number("Longitude", "longitude")
    latitude = ask_number("Latitude", "latitude")
    categories = ask_categories()
    avg_price = ask_number("Average item price (customer unit price)", "avg_item_price")
    daily_customers = ask_number("Daily customer traffic (exposure base)", "daily_customers")
    conversion = ask_number("In-store conversion rate", "conversion_rate", percent=True)
    ingredient = ask_number("Ingredient cost ratio", "ingredient_cost_ratio", percent=True)
    packaging = ask_number("Packaging cost ratio", "packaging_cost_ratio", percent=True)
    rent = ask_number("Monthly rent", "monthly_rent")
    labor = ask_number("Monthly core personnel labour cost", "monthly_labor_cost")
    marketing = ask_number("Monthly marketing / promotion cost", "monthly_marketing_cost")
    commission = ask_number("Platform commission rate", "commission_rate", percent=True)
    platform_fee = ask_number("Platform / delivery fee rate", "platform_fee_rate", percent=True)
    investment = ask_number("Initial investment", "initial_investment")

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
    )
    print_validation(project)
    return project


def print_validation(project: Project) -> None:
    messages = validate_project(project)
    if not messages:
        print("Validation passed: no range or consistency issues found.")
    else:
        print("Validation prompts:")
        for message in messages:
            print(f"  - {message}")


def run_analysis(project: Project) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    prediction = predict_daily_orders(project)
    results = analyze_costs_and_profits(project, prediction)
    results.update(perform_sensitivity_analysis(project, results))
    return prediction, results


def print_kpis(project: Project, prediction: Dict[str, Any], results: Dict[str, Any]) -> None:
    payback = results["payback_period_months"]
    payback_text = f"{payback:.1f} months" if payback != float("inf") else "never pays back"
    print(f"\n==== KPIs: {project.name} ====")
    print(f"Average daily order volume : {results['predicted_daily_orders']:.2f} orders/day")
    print(f"Customer unit price        : {results['avg_item_price']:.2f}")
    print(f"Gross profit margin        : {results['gross_profit_margin'] * 100:.2f}%")
    print(f"Net profit (monthly)       : {results['net_profit']:.2f}")
    print(f"Payback period             : {payback_text}")
    be = results["break_even_daily_orders"]
    be_text = f"{be:.2f} orders/day" if be != float("inf") else "not reachable"
    print(f"Break-even volume          : {be_text}")
    print("\nFluctuation curves (daily orders, Mon..Sun slots):")
    for period, values in prediction["fluctuation_curves"].items():
        print(f"  {period:8s}: " + ", ".join(f"{v:.1f}" for v in values))
    print("\nSensitivity ranking (impact on monthly net profit of a +10% change):")
    for rank, (name, impact) in enumerate(results["sensitivity_analysis"], start=1):
        print(f"  {rank}. {name}: {impact:.2f}")
    print("\nImprovement suggestions:")
    for index, suggestion in enumerate(results["suggestions"], start=1):
        print(f"  {index}. {suggestion}")


def require_project(session: Session) -> bool:
    if session.project is None:
        print("No project is loaded. Create, load or import a project first.")
        return False
    return True


def ensure_analysis(session: Session) -> None:
    assert session.project is not None
    session.prediction, session.analysis = run_analysis(session.project)


def handle_load(session: Session) -> None:
    files = list_project_files()
    if files:
        print(f"Project files in {PROJECTS_DIR}:")
        for index, path in enumerate(files, start=1):
            print(f"  {index}. {path.name}")
    else:
        print(f"No project files found in {PROJECTS_DIR}.")
    raw = _input("Enter a number from the list or a JSON file path (blank to cancel): ").strip()
    if not raw:
        return
    path = None
    if raw.isdigit() and files and 1 <= int(raw) <= len(files):
        path = files[int(raw) - 1]
    else:
        path = raw
    try:
        session.project = load_project(path)
        session.prediction = None
        session.analysis = None
        print(f"Loaded project '{session.project.name}'.")
    except (OSError, ValueError, KeyError) as exc:
        print(f"Could not load project: {exc}")


def handle_save(session: Session) -> None:
    if not require_project(session):
        return
    assert session.project is not None
    path = save_project(session.project)
    print(f"Project saved to {path}")


def handle_import(session: Session) -> None:
    raw = _input(f"CSV path [{TEMPLATE_PATH}]: ").strip()
    csv_path = raw or TEMPLATE_PATH
    try:
        projects = import_projects_from_csv(csv_path)
    except (OSError, ValueError) as exc:
        print(f"CSV import failed: {exc}")
        return
    if not projects:
        print("The CSV file contains no store rows.")
        return
    print(f"Imported {len(projects)} store(s). Key metrics:")
    for index, project in enumerate(projects, start=1):
        prediction = predict_daily_orders(project)
        results = analyze_costs_and_profits(project, prediction)
        print(
            f"  {index}. {project.name} | city={project.city} | "
            f"orders/day={results['predicted_daily_orders']:.1f} | "
            f"gross margin={results['gross_profit_margin'] * 100:.1f}% | "
            f"net profit={results['net_profit']:.2f}"
        )
    choice = _input("Enter the store number to make it the current project (blank to skip): ").strip()
    if choice.isdigit() and 1 <= int(choice) <= len(projects):
        session.project = projects[int(choice) - 1]
        session.prediction = None
        session.analysis = None
        print(f"Current project: {session.project.name}")
        print_validation(session.project)
    if _input("Save all imported stores as JSON project files? (y/N): ").strip().lower() == "y":
        for project in projects:
            path = save_project(project)
            print(f"Saved {path}")


def handle_adjust(session: Session) -> None:
    if not require_project(session):
        return
    assert session.project is not None
    project = session.project
    print("Press Enter to keep the current value.")
    subsidy_pct = ask_number(
        "Platform subsidy rate", None, default=project.platform_subsidy_rate * 100, percent=False
    )
    project.platform_subsidy_rate = max(0.0, min(0.5, subsidy_pct / 100.0))
    project.price_elasticity = ask_number(
        "Price elasticity coefficient", "price_elasticity", default=project.price_elasticity
    )
    project.category_influence_factor = ask_number(
        "Category influence factor", "category_influence_factor",
        default=project.category_influence_factor,
    )
    session.analysis = None
    session.prediction = None
    print("Parameters updated.")


def handle_analysis(session: Session) -> None:
    if not require_project(session):
        return
    ensure_analysis(session)
    assert session.project is not None and session.prediction is not None and session.analysis is not None
    print_kpis(session.project, session.prediction, session.analysis)


def handle_report(session: Session) -> None:
    if not require_project(session):
        return
    if session.analysis is None or session.prediction is None:
        ensure_analysis(session)
    assert session.project is not None and session.analysis is not None
    path = generate_md_report(session.project, session.analysis)
    print(f"Feasibility report written to {path}")


def main() -> None:
    session = Session()
    handlers = {
        "1": lambda: setattr(session, "project", create_project_interactive()),
        "2": lambda: handle_load(session),
        "3": lambda: handle_save(session),
        "4": lambda: handle_import(session),
        "5": lambda: handle_adjust(session),
        "6": lambda: handle_analysis(session),
        "7": lambda: handle_report(session),
    }
    while True:
        print(MENU)
        choice = _input("Select an option: ").strip()
        if choice == "0":
            print("Goodbye.")
            break
        handler = handlers.get(choice)
        if handler is None:
            print("Unknown option, please try again.")
            continue
        try:
            if choice == "1":
                session.project = create_project_interactive()
                session.prediction = None
                session.analysis = None
            else:
                handler()
        except ValueError as exc:
            print(f"Error: {exc}")


if __name__ == "__main__":
    main()
