"""Interactive command-line interface for the store planning tool."""

from __future__ import annotations

import json
from typing import Optional

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import (
    DEFAULT_CATEGORY_INFLUENCE_FACTOR,
    DEFAULT_PRICE_ELASTICITY,
    DEFAULT_SUBSIDY_RATE,
    predict_with_parameters,
)
from ..core.csv_importer import TEMPLATE_PATH, import_projects_from_csv, parse_category_text
from ..core.project_models import Project
from ..core.project_storage import PROJECTS_DIR, list_project_files, load_project, save_project
from ..core.validation import BENCHMARKS, benchmark_comparison, check_single_value, validate_project
from .report_generator import generate_md_report

MENU = """
==== Satellite Store Business Planning & Forecasting ====
1. Create new project
2. Load project from JSON
3. Save current project
4. Import projects from CSV (template: src/data/template.csv)
5. Adjust forecast parameters (subsidy, elasticity, category factor)
6. Run order forecast and cost analysis
7. Export feasibility report (Markdown)
8. Show industry benchmark values
0. Exit
"""


class Session:
    """Holds the current project and forecast parameters."""

    def __init__(self) -> None:
        self.project: Optional[Project] = None
        self.subsidy_rate: float = DEFAULT_SUBSIDY_RATE
        self.price_elasticity: float = DEFAULT_PRICE_ELASTICITY
        self.category_influence_factor: float = DEFAULT_CATEGORY_INFLUENCE_FACTOR
        self.prediction: Optional[dict] = None
        self.results: Optional[dict] = None

    def invalidate(self) -> None:
        self.prediction = None
        self.results = None


def _ask(prompt: str) -> str:
    return input(prompt).strip()


def _ask_text(label: str) -> str:
    while True:
        value = _ask(f"{label}: ")
        if value:
            return value
        print("This field cannot be empty.")


def _ask_number(label: str, field_name: Optional[str] = None, default: Optional[float] = None,
                hint: str = "") -> float:
    suffix = f" [{default}]" if default is not None else ""
    hint_text = f" ({hint})" if hint else ""
    while True:
        raw = _ask(f"{label}{hint_text}{suffix}: ")
        if not raw and default is not None:
            value = float(default)
        else:
            try:
                value = float(raw.replace(",", ""))
            except ValueError:
                print("Please enter a valid number.")
                continue
        if field_name:
            problem = check_single_value(field_name, value)
            if problem:
                print(f"Invalid value: {problem}. Try again.")
                continue
        return value


def _ask_bounded(label: str, default: float, low: float, high: float) -> float:
    while True:
        value = _ask_number(label, default=default)
        if low <= value <= high:
            return value
        print(f"Value must be between {low} and {high}.")


def _ask_categories() -> dict[str, float]:
    while True:
        raw = _ask_text("Category proportions (e.g. Rice:0.5,Drinks:0.3,Desserts:0.2)")
        try:
            return parse_category_text(raw)
        except ValueError as exc:
            print(f"Invalid input: {exc}")


def create_project_interactive() -> Optional[Project]:
    """Prompt for every project field, then validate and return the project."""
    print("\n-- New project (see option 8 for industry benchmarks) --")
    name = _ask_text("Store name")
    city = _ask_text("City")
    area = _ask_text("Region / area")
    circle = _ask_text("Business district type (e.g. CBD, Commercial, Residential, University, Tourist)")
    longitude = _ask_number("Longitude", "longitude")
    latitude = _ask_number("Latitude", "latitude")
    categories = _ask_categories()
    avg_item_price = _ask_number("Average item price", "avg_item_price")
    daily_customers = _ask_number("Daily customer exposure (passing customers)", "daily_customers")
    conversion_rate = _ask_number("Order conversion rate", "conversion_rate", hint="0-1, e.g. 0.5")
    ingredient = _ask_number("Ingredient cost ratio", "ingredient_cost_ratio", hint="0-1, benchmark 0.32")
    packaging = _ask_number("Packaging cost ratio", "packaging_cost_ratio", hint="0-1, benchmark 0.04")
    rent = _ask_number("Monthly rent", "monthly_rent")
    labor = _ask_number("Monthly core personnel cost", "monthly_labor_cost")
    marketing = _ask_number("Monthly marketing cost", "monthly_marketing_cost")
    commission = _ask_number("Delivery commission rate", "commission_rate", hint="0-1")
    platform_fee = _ask_number("Platform fee rate", "platform_fee_rate", hint="0-1")
    investment = _ask_number("Initial investment", "initial_investment")

    project = Project(
        name=name,
        city=city,
        area=area,
        business_circle_type=circle,
        longitude=longitude,
        latitude=latitude,
        categories=categories,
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
    )
    errors, warnings = validate_project(project)
    if errors:
        print("The project has invalid inputs and was not created:")
        for message in errors:
            print(f"  - {message}")
        return None
    if warnings:
        print("Consistency prompts:")
        for message in warnings:
            print(f"  - {message}")
        if _ask("Continue despite these warnings? (y/N): ").lower() != "y":
            print("Project discarded.")
            return None
    return project


def _ensure_project(session: Session) -> bool:
    if session.project is None:
        print("No project is loaded. Create, load or import a project first.")
        return False
    return True


def action_create(session: Session) -> None:
    project = create_project_interactive()
    if project is not None:
        session.project = project
        session.invalidate()
        print(f"Project '{project.name}' created. Save it with option 3.")


def action_load(session: Session) -> None:
    files = list_project_files()
    if not files:
        print(f"No project files found in {PROJECTS_DIR}")
        return
    for index, path in enumerate(files, start=1):
        print(f"{index}. {path.name}")
    choice = _ask("Select project number: ")
    try:
        path = files[int(choice) - 1]
    except (ValueError, IndexError):
        print("Invalid selection.")
        return
    try:
        session.project = load_project(path)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"Failed to load project: {exc}")
        return
    session.invalidate()
    print(f"Loaded project '{session.project.name}' from {path}")


def action_save(session: Session) -> None:
    if not _ensure_project(session):
        return
    errors, _ = validate_project(session.project)
    if errors:
        print("Cannot save an invalid project:")
        for message in errors:
            print(f"  - {message}")
        return
    path = save_project(session.project)
    print(f"Project saved to {path}")


def action_import_csv(session: Session) -> None:
    raw = _ask(f"CSV path [{TEMPLATE_PATH}]: ")
    path = raw or str(TEMPLATE_PATH)
    try:
        projects = import_projects_from_csv(path)
    except (OSError, ValueError) as exc:
        print(f"Import failed: {exc}")
        return
    saved = 0
    for project in projects:
        errors, warnings = validate_project(project)
        if errors:
            print(f"Skipped '{project.name}': " + "; ".join(errors))
            continue
        for message in warnings:
            print(f"[{project.name}] warning: {message}")
        save_project(project)
        prediction = predict_with_parameters(project)
        analysis = analyze_costs_and_profits(project, prediction)
        print(
            f"- {project.name}: orders/day {analysis['predicted_daily_orders']:.2f}, "
            f"gross margin {analysis['gross_profit_margin']:.1%}, "
            f"net profit {analysis['net_profit']:,.2f}, "
            f"payback {analysis['payback_period_months']}"
        )
        saved += 1
        if session.project is None:
            session.project = project
            session.invalidate()
    print(f"Imported {len(projects)} record(s); saved {saved} project(s).")


def action_adjust(session: Session) -> None:
    print(
        f"Current: subsidy {session.subsidy_rate:.1%}, elasticity {session.price_elasticity:.2f}, "
        f"category influence {session.category_influence_factor:.2f}"
    )
    session.subsidy_rate = _ask_bounded("Platform subsidy rate", session.subsidy_rate, 0.0, 0.5)
    session.price_elasticity = _ask_bounded("Price elasticity coefficient", session.price_elasticity, 0.0, 5.0)
    session.category_influence_factor = _ask_bounded(
        "Category influence factor", session.category_influence_factor, 0.1, 5.0
    )
    session.invalidate()
    print("Forecast parameters updated.")


def _print_results(session: Session) -> None:
    prediction = session.prediction or {}
    results = session.results or {}
    print("\n=== Key performance indicators ===")
    print(f"Average daily orders : {results['predicted_daily_orders']:.2f}")
    print(f"Customer unit price  : {results['avg_item_price']:.2f} "
          f"(after {prediction.get('subsidy_rate', 0.0):.1%} platform subsidy)")
    print(f"Gross profit margin  : {results['gross_profit_margin']:.1%}")
    print(f"Monthly net profit   : {results['net_profit']:,.2f}")
    payback = results["payback_period_months"]
    payback_text = "not paid back under current assumptions" if payback < 0 else f"{payback:.1f} months"
    print(f"Payback period       : {payback_text}")
    print(f"Break-even           : {results['break_even_daily_orders']} orders/day")

    print("\n=== Conversion funnel ===")
    for stage in prediction.get("conversion_stages", []):
        print(f"{stage['stage_name']}: rate {stage['rate']:.4f} ({stage['basis']})")
    print(f"Exposure count: {prediction.get('exposure_count')}")

    print("\n=== Fluctuation curves (orders/day) ===")
    for period, curve in prediction.get("fluctuation_curves", {}).items():
        pairs = ", ".join(f"{label}={value}" for label, value in zip(curve["labels"], curve["values"]))
        print(f"{period}: {pairs}")

    print("\n=== Sensitivity ranking (net profit swing for +/-10%) ===")
    for rank, (factor, score) in enumerate(results.get("sensitivity_analysis", []), start=1):
        print(f"{rank}. {factor}: {score:,.2f}")

    print("\n=== Improvement suggestions ===")
    for index, suggestion in enumerate(results.get("suggestions", []), start=1):
        print(f"{index}. {suggestion}")

    if session.project is not None:
        comparisons = benchmark_comparison(session.project)
        if comparisons:
            print("\n=== Benchmark comparison ===")
            for line in comparisons:
                print(f"- {line}")


def action_run(session: Session) -> bool:
    if not _ensure_project(session):
        return False
    project = session.project
    prediction = predict_with_parameters(
        project,
        subsidy_rate=session.subsidy_rate,
        price_elasticity=session.price_elasticity,
        category_influence_factor=session.category_influence_factor,
    )
    analysis = analyze_costs_and_profits(project, prediction)
    sensitivity = perform_sensitivity_analysis(project, analysis)
    session.prediction = prediction
    session.results = {**analysis, **sensitivity}
    _print_results(session)
    return True


def action_report(session: Session) -> None:
    if not _ensure_project(session):
        return
    if session.results is None and not action_run(session):
        return
    path = generate_md_report(session.project, session.results)
    print(f"Feasibility report written to {path}")


def action_benchmarks() -> None:
    print("\n=== Industry benchmark values ===")
    for benchmark in BENCHMARKS:
        print(f"- {benchmark.metric_name}: {benchmark.value} ({benchmark.source})")


def main() -> None:
    """Run the interactive menu loop."""
    session = Session()
    actions = {
        "1": lambda: action_create(session),
        "2": lambda: action_load(session),
        "3": lambda: action_save(session),
        "4": lambda: action_import_csv(session),
        "5": lambda: action_adjust(session),
        "6": lambda: action_run(session),
        "7": lambda: action_report(session),
        "8": action_benchmarks,
    }
    try:
        while True:
            print(MENU)
            choice = _ask("Select an option: ")
            if choice == "0":
                print("Goodbye.")
                break
            action = actions.get(choice)
            if action is None:
                print("Unknown option.")
                continue
            action()
    except (EOFError, KeyboardInterrupt):
        print("\nExiting.")
