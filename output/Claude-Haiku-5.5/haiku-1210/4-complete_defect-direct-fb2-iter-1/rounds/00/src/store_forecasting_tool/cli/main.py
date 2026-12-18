"""Interactive command-line interface."""

from __future__ import annotations

from dataclasses import dataclass

from ..analysis.assumptions import ASSUMPTION_LIMITS, get_assumptions, update_assumptions
from ..analysis.cost_analyzer import (
    NEVER_PAYBACK_MONTHS,
    analyze_costs_and_profits,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import predict_daily_orders
from ..core.csv_importer import import_projects_from_csv
from ..core.project_io import (
    PROJECTS_DIR,
    TEMPLATE_PATH,
    list_projects,
    load_project,
    save_project,
)
from ..core.project_models import Project
from ..core.validators import validate_project
from .report_generator import generate_md_report

MENU = """
========== Satellite Store Business Planning and Forecasting ==========
 1. Create a new project
 2. Load a project (JSON)
 3. Save the current project (JSON)
 4. Import projects from CSV
 5. Adjust forecast assumptions
 6. Run analysis and show KPIs
 7. Export Markdown feasibility report
 8. List saved projects
 0. Exit
"""

BUSINESS_TYPES = "commercial/office/residential/university/tourist/transport_hub/community"


@dataclass
class Session:
    project: Project | None = None
    analysis: dict | None = None


def _ask(prompt: str, default: object | None = None) -> str:
    suffix = f" [{default}]" if default is not None else ""
    value = input(f"{prompt}{suffix}: ").strip()
    if value == "" and default is not None:
        return str(default)
    return value


def _ask_float(prompt: str, default: float, low: float, high: float) -> float:
    while True:
        raw = _ask(prompt, default)
        try:
            value = float(raw)
        except ValueError:
            print("  Please enter a number.")
            continue
        if low <= value <= high:
            return value
        print(f"  Value must be between {low} and {high}.")


def _ask_categories(default_text: str) -> dict[str, float]:
    while True:
        raw = _ask("Category composition (name:ratio,name:ratio,...)", default_text)
        categories: dict[str, float] = {}
        try:
            for chunk in raw.split(","):
                if not chunk.strip():
                    continue
                name, value = chunk.split(":", 1)
                ratio = float(value)
                if ratio < 0:
                    raise ValueError
                categories[name.strip().lower()] = ratio
            if categories:
                return categories
        except ValueError:
            pass
        print("  Invalid format. Example: main_dish:0.5,drink:0.2,dessert:0.3")


def _create_project_interactive() -> Project | None:
    print("Enter project information (press Enter to accept the default).")
    name = _ask("Project name", "new_store")
    city = _ask("City", "")
    area = _ask("Region (area)", "")
    circle = _ask(f"Business district type ({BUSINESS_TYPES})", "commercial")
    longitude = _ask_float("Longitude", 121.47, -180.0, 180.0)
    latitude = _ask_float("Latitude", 31.23, -90.0, 90.0)
    categories = _ask_categories("main_dish:0.5,drink:0.2,snack:0.15,dessert:0.15")
    price = _ask_float("Average item price (CNY, benchmark 20-80)", 35.0, 1.0, 1000.0)
    customers = _ask_float("Daily customer flow", 500.0, 1.0, 50000.0)
    conversion = _ask_float("In-store conversion rate (0-1, benchmark 0.20-0.45)", 0.30, 0.0, 1.0)
    ingredient = _ask_float("Ingredient cost ratio (benchmark 0.28-0.35)", 0.30, 0.0, 1.0)
    packaging = _ask_float("Packaging cost ratio (benchmark 0.03-0.06)", 0.04, 0.0, 1.0)
    rent = _ask_float("Monthly rent (CNY)", 30000.0, 0.0, 1e8)
    labor = _ask_float("Monthly core labor cost (CNY)", 60000.0, 0.0, 1e8)
    marketing = _ask_float("Monthly marketing cost (CNY)", 8000.0, 0.0, 1e8)
    commission = _ask_float("Commission rate (0-1)", 0.02, 0.0, 1.0)
    platform = _ask_float("Platform fee rate (0-1)", 0.06, 0.0, 1.0)
    investment = _ask_float("Initial investment (CNY)", 600000.0, 0.0, 1e10)

    project = Project(
        name=name,
        city=city,
        area=area,
        business_circle_type=circle,
        longitude=longitude,
        latitude=latitude,
        categories=categories,
        avg_item_price=price,
        daily_customers=customers,
        conversion_rate=conversion,
        ingredient_cost_ratio=ingredient,
        packaging_cost_ratio=packaging,
        monthly_rent=rent,
        monthly_labor_cost=labor,
        monthly_marketing_cost=marketing,
        commission_rate=commission,
        platform_fee_rate=platform,
        initial_investment=investment,
    )
    errors, warnings = validate_project(project)
    for message in warnings:
        print(f"  Warning: {message}")
    if errors:
        for message in errors:
            print(f"  Error: {message}")
        print("The project was not created. Please re-enter the data.")
        return None
    return project


def _run_full_analysis(project: Project) -> tuple[dict, dict]:
    prediction = predict_daily_orders(project)
    results = analyze_costs_and_profits(project, prediction)
    results.update(perform_sensitivity_analysis(project, results))
    return prediction, results


def _print_kpis(prediction: dict, results: dict) -> None:
    print("\n----- Key Performance Indicators -----")
    print(f"Average daily orders      : {results['predicted_daily_orders']:.1f}")
    print(f"Customer unit price       : {results['avg_item_price']:.2f} CNY (list {results['list_price']:.2f})")
    print(f"Gross profit margin       : {results['gross_profit_margin']:.1%}")
    print(f"Monthly net profit        : {results['net_profit']:,.2f} CNY")
    payback = float(results["payback_period_months"])
    if payback >= NEVER_PAYBACK_MONTHS:
        print("Payback period            : not achieved within model horizon")
    else:
        print(f"Payback period            : {payback:.1f} months")
    be = float(results["break_even_daily_orders"])
    print(f"Break-even daily orders   : {'not reachable' if be >= 999999.0 else f'{be:.1f}'}")
    curves = prediction["period_order_curves"]
    print("\nOrder fluctuation (daily orders):")
    print(f"  Weekday: {curves['weekday']:.1f}   Weekend: {curves['weekend']:.1f}   Holiday: {curves['holiday']:.1f}")
    print("\nTop sensitivity drivers (net profit swing for +/-10%):")
    for factor, value in results.get("sensitivity_analysis", [])[:5]:
        print(f"  {factor:<28} {value:>14,.2f} CNY")
    print("\nSuggestions:")
    for suggestion in results.get("suggestions", []):
        print(f"  - {suggestion}")


def _cmd_create(session: Session) -> None:
    project = _create_project_interactive()
    if project is not None:
        session.project = project
        session.analysis = None
        print(f"Project '{project.name}' created and set as current.")


def _cmd_load(session: Session) -> None:
    print("Saved projects:", ", ".join(list_projects()) or "(none)")
    name = _ask("Project name or JSON path")
    if not name:
        return
    session.project = load_project(name)
    session.analysis = None
    print(f"Project '{session.project.name}' loaded.")


def _cmd_save(session: Session) -> None:
    if session.project is None:
        print("No current project to save.")
        return
    path = save_project(session.project)
    print(f"Saved to {path}")


def _cmd_import(session: Session) -> None:
    path = _ask("CSV file path", str(TEMPLATE_PATH))
    projects, warnings = import_projects_from_csv(path)
    for message in warnings:
        print(f"  Warning: {message}")
    if not projects:
        print("No projects found in the CSV file.")
        return

    summaries: list[tuple[Project, dict]] = []
    for project in projects:
        errors, _ = validate_project(project)
        if errors:
            print(f"  Skipped '{project.name}': " + "; ".join(errors))
            continue
        prediction, results = _run_full_analysis(project)
        summaries.append((project, results))
        payback = float(results["payback_period_months"])
        payback_text = "never" if payback >= NEVER_PAYBACK_MONTHS else f"{payback:.1f}m"
        print(
            f"  {project.name:<20} orders={results['predicted_daily_orders']:>8.1f}  "
            f"GPM={results['gross_profit_margin']:>6.1%}  "
            f"net={results['net_profit']:>14,.2f}  payback={payback_text}"
        )
    if not summaries:
        return

    if _ask("Save imported projects to src/data/projects? (y/n)", "n").lower().startswith("y"):
        for project, _ in summaries:
            save_project(project)
        print(f"Saved {len(summaries)} projects to {PROJECTS_DIR}")

    index_text = _ask(f"Select project index to make current (1-{len(summaries)})", 1)
    try:
        index = int(index_text) - 1
    except ValueError:
        index = 0
    index = min(max(index, 0), len(summaries) - 1)
    session.project, session.analysis = summaries[index][0], summaries[index][1]
    print(f"Current project: {session.project.name}")


def _cmd_assumptions() -> None:
    current = get_assumptions()
    print("Adjust forecast assumptions (press Enter to keep the current value).")
    changes: dict[str, float] = {}
    for key in ("subsidy_rate", "price_elasticity", "category_influence"):
        low, high = ASSUMPTION_LIMITS[key]
        current_value = getattr(current, key)
        while True:
            raw = _ask(f"{key} ({low}-{high})", current_value)
            try:
                value = float(raw)
            except ValueError:
                print("  Please enter a number.")
                continue
            if low <= value <= high:
                changes[key] = value
                break
            print(f"  Value must be between {low} and {high}.")
    try:
        update_assumptions(**changes)
        print("Assumptions updated.")
    except ValueError as exc:
        print(f"Error: {exc}")


def _cmd_analysis(session: Session) -> None:
    if session.project is None:
        print("No current project. Create, load or import a project first.")
        return
    prediction, results = _run_full_analysis(session.project)
    session.analysis = results
    _print_kpis(prediction, results)


def _cmd_export(session: Session) -> None:
    if session.project is None:
        print("No current project. Create, load or import a project first.")
        return
    if session.analysis is None:
        _, session.analysis = _run_full_analysis(session.project)
    path = generate_md_report(session.project, session.analysis)
    print(f"Feasibility report written to: {path}")


def _cmd_list() -> None:
    names = list_projects()
    if not names:
        print("No saved projects.")
    for name in names:
        print(f"  - {name}")


def main(argv: list[str] | None = None) -> int:
    """Run the interactive command-line loop. Returns an exit code."""
    session = Session()
    handlers = {
        "1": lambda: _cmd_create(session),
        "2": lambda: _cmd_load(session),
        "3": lambda: _cmd_save(session),
        "4": lambda: _cmd_import(session),
        "5": _cmd_assumptions,
        "6": lambda: _cmd_analysis(session),
        "7": lambda: _cmd_export(session),
        "8": _cmd_list,
    }
    try:
        while True:
            print(MENU)
            choice = input("Select an option: ").strip()
            if choice == "0":
                print("Goodbye.")
                return 0
            handler = handlers.get(choice)
            if handler is None:
                print("Unknown option.")
                continue
            try:
                handler()
            except (ValueError, FileNotFoundError, KeyError, OSError) as exc:
                print(f"Error: {exc}")
    except (EOFError, KeyboardInterrupt):
        print("\nExiting.")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
