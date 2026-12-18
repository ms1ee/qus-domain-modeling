"""Interactive command-line interface for the store planning and forecasting tool."""

from __future__ import annotations

import sys
from dataclasses import fields, replace

from ..analysis.cost_analyzer import (
    UNREACHABLE_ORDERS,
    analyze_costs_and_profits,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import configure, get_settings, predict_daily_orders
from ..core.data_importer import import_projects_from_csv
from ..core.project_models import (
    NUMERIC_RANGES,
    PROJECTS_DIR,
    TEMPLATE_PATH,
    Project,
    list_saved_projects,
    parse_categories,
)
from .report_generator import generate_md_report

TEXT_INPUTS = (
    ("name", "Project name", None),
    ("city", "City", None),
    ("area", "Region / district", None),
    ("business_circle_type", "Business district type (commercial/office/residential/campus/tourist/transport_hub/community)", "commercial"),
)

NUMERIC_INPUTS = (
    ("longitude", "Longitude", 116.40),
    ("latitude", "Latitude", 39.90),
    ("avg_item_price", "Average item price (CNY)", 35.0),
    ("daily_customers", "Daily passing customers", 500.0),
    ("conversion_rate", "Order conversion rate (0-1)", 0.6),
    ("ingredient_cost_ratio", "Ingredient cost ratio (0-1)", 0.32),
    ("packaging_cost_ratio", "Packaging cost ratio (0-1)", 0.04),
    ("commission_rate", "Delivery commission rate (0-1)", 0.15),
    ("platform_fee_rate", "Platform fee rate (0-1)", 0.01),
    ("monthly_rent", "Monthly rent (CNY)", 30000.0),
    ("monthly_labor_cost", "Monthly labor cost (CNY)", 60000.0),
    ("monthly_marketing_cost", "Monthly marketing cost (CNY)", 8000.0),
    ("initial_investment", "Initial investment (CNY)", 800000.0),
)

MENU = """
==== Satellite Store Business Planning and Forecasting ====
1. Create new project
2. Load saved project
3. Save current project
4. Import projects from CSV
5. Edit a project field
6. Adjust forecast parameters
7. Run analysis and show KPIs
8. Export feasibility report (Markdown)
9. Show current settings
0. Exit
"""


class Session:
    """Holds the current project and its latest analysis results."""

    def __init__(self) -> None:
        self.project: Project | None = None
        self.results: dict | None = None


def _ask(prompt: str, default=None) -> str:
    suffix = f" [{default}]" if default not in (None, "") else ""
    raw = input(f"{prompt}{suffix}: ").strip()
    if raw:
        return raw
    return "" if default is None else str(default)


def _ask_text(prompt: str, default=None) -> str:
    while True:
        value = _ask(prompt, default)
        if value:
            return value
        print("A value is required.")


def _ask_float(prompt: str, default=None) -> float:
    while True:
        raw = _ask(prompt, default)
        try:
            return float(raw)
        except ValueError:
            print("Please enter a number.")


def _ask_int(prompt: str, default: int, low: int, high: int) -> int:
    while True:
        raw = _ask(prompt, default)
        try:
            value = int(raw)
        except ValueError:
            print("Please enter a whole number.")
            continue
        if low <= value <= high:
            return value
        print(f"Please enter a number between {low} and {high}.")


def _ask_categories(default: str = "main:0.5;side:0.3;drink:0.2") -> dict[str, float]:
    while True:
        try:
            return parse_categories(_ask("Category mix (e.g. main:0.5;side:0.3;drink:0.2)", default))
        except ValueError as exc:
            print(f"Invalid category mix: {exc}")


def _print_issues(project: Project) -> bool:
    """Print validation messages; return True when there are no blocking errors."""
    issues = project.validate()
    for issue in issues:
        print(issue)
    return not any(issue.startswith("ERROR") for issue in issues)


def _create_project_interactive() -> Project:
    data: dict = {}
    for key, label, default in TEXT_INPUTS:
        data[key] = _ask_text(label, default)
    data["categories"] = _ask_categories()
    for key, label, default in NUMERIC_INPUTS:
        data[key] = _ask_float(label, default)
    return Project.from_dict(data)


def _compute_results(project: Project) -> dict:
    prediction = predict_daily_orders(project)
    results = analyze_costs_and_profits(project, prediction)
    results.update(perform_sensitivity_analysis(project, results))
    return results


def _show_kpis(results: dict) -> None:
    payback = results["payback_period_months"]
    break_even = results["break_even_daily_orders"]
    print("\n--- Key performance indicators ---")
    print(f"Average daily orders      : {results['predicted_daily_orders']:.1f}")
    print(f"Customer unit price (CNY) : {results['customer_unit_price']:.2f}")
    print(f"Gross profit margin       : {results['gross_profit_margin'] * 100:.2f}%")
    print(f"Monthly net profit (CNY)  : {results['net_profit']:,.2f}")
    if payback >= 999.0:
        print("Payback period            : never pays back")
    else:
        print(f"Payback period            : {payback:.1f} months")
    if break_even >= UNREACHABLE_ORDERS:
        print("Break-even daily orders   : not reachable")
    else:
        print(f"Break-even daily orders   : {break_even:.1f}")
    print("\nTop sensitivity drivers:")
    for name, delta in results.get("sensitivity_analysis", [])[:5]:
        print(f"  {name:<24} {delta:+,.2f} CNY/month for +10%")
    print("\nSuggestions:")
    for suggestion in results.get("suggestions", []):
        print(f"  - {suggestion}")


def _require_project(session: Session) -> bool:
    if session.project is None:
        print("No project is loaded. Create, load or import a project first.")
        return False
    return True


def create_project(session: Session) -> None:
    project = _create_project_interactive()
    _print_issues(project)
    session.project = project
    session.results = None
    print(f"Project '{project.name}' created.")


def load_project(session: Session) -> None:
    names = list_saved_projects()
    if not names:
        print(f"No saved projects found in {PROJECTS_DIR}.")
        return
    for index, name in enumerate(names, 1):
        print(f"{index:3d}. {name}")
    choice = _ask_text("Enter a project number or name")
    if choice.isdigit() and 1 <= int(choice) <= len(names):
        choice = names[int(choice) - 1]
    session.project = Project.load(choice)
    session.results = None
    _print_issues(session.project)
    print(f"Project '{session.project.name}' loaded.")


def save_project(session: Session) -> None:
    if not _require_project(session):
        return
    path = session.project.save()
    print(f"Project saved to {path}")


def import_csv(session: Session) -> None:
    path = _ask("CSV file path", str(TEMPLATE_PATH))
    projects, errors = import_projects_from_csv(path)
    for error in errors:
        print(f"Rejected {error}")
    if not projects:
        print("No valid projects were imported.")
        return
    print(f"Imported {len(projects)} project(s):")
    for index, project in enumerate(projects, 1):
        print(f"{index:3d}. {project.name} ({project.city}, {project.area})")
    choice = _ask_int("Select the project to work on", 1, 1, len(projects))
    session.project = projects[choice - 1]
    session.results = None
    if _ask("Save all imported projects as JSON? (y/n)", "n").lower().startswith("y"):
        for project in projects:
            print(f"Saved {project.save()}")


def edit_field(session: Session) -> None:
    if not _require_project(session):
        return
    names = [item.name for item in fields(Project)]
    for index, name in enumerate(names, 1):
        print(f"{index:3d}. {name} = {getattr(session.project, name)}")
    index = _ask_int("Field number", 1, 1, len(names))
    name = names[index - 1]
    text = _ask_text(f"New value for {name}")
    try:
        if name in NUMERIC_RANGES:
            value = float(text)
        elif name == "categories":
            value = parse_categories(text)
        else:
            value = text
    except ValueError as exc:
        print(f"Invalid value: {exc}")
        return
    candidate = replace(session.project, **{name: value})
    _print_issues(candidate)
    session.project = candidate
    session.results = None
    print(f"Field '{name}' updated.")


def adjust_parameters(session: Session) -> None:
    current = get_settings()
    print("Current forecast parameters:")
    for key, value in current.items():
        print(f"  {key} = {value}")
    subsidy_percent = _ask_float("Platform subsidy rate in % (0-50)", round(current["subsidy_rate"] * 100, 4))
    elasticity = _ask_float("Price elasticity coefficient", current["price_elasticity"])
    influence = _ask_float("Category influence factor", current["category_influence"])
    holiday = _ask_float("Holiday demand factor", current["holiday_factor"])
    try:
        configure(
            subsidy_rate=subsidy_percent / 100.0,
            price_elasticity=elasticity,
            category_influence=influence,
            holiday_factor=holiday,
        )
    except ValueError as exc:
        print(f"Parameters not updated: {exc}")
        return
    session.results = None
    print("Forecast parameters updated.")


def run_analysis(session: Session) -> None:
    if not _require_project(session):
        return
    _print_issues(session.project)
    session.results = _compute_results(session.project)
    _show_kpis(session.results)


def export_report(session: Session) -> None:
    if not _require_project(session):
        return
    if session.results is None:
        session.results = _compute_results(session.project)
    path = generate_md_report(session.project, session.results)
    print(f"Feasibility report written to: {path}")


def show_settings(session: Session) -> None:
    print("Forecast parameters:")
    for key, value in get_settings().items():
        print(f"  {key} = {value}")
    if session.project is not None:
        print(f"Current project: {session.project.name} ({session.project.city}, {session.project.area})")
    else:
        print("No project is loaded.")


ACTIONS = {
    "1": create_project,
    "2": load_project,
    "3": save_project,
    "4": import_csv,
    "5": edit_field,
    "6": adjust_parameters,
    "7": run_analysis,
    "8": export_report,
    "9": show_settings,
}


def main(argv=None) -> int:
    """Run the interactive menu loop. Returns the process exit code."""
    session = Session()
    while True:
        print(MENU)
        try:
            choice = _ask("Select an option")
            if choice == "0":
                print("Goodbye.")
                return 0
            action = ACTIONS.get(choice)
            if action is None:
                print("Unknown option, please try again.")
                continue
            action(session)
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        except (OSError, ValueError, KeyError) as exc:
            print(f"Error: {exc}")


if __name__ == "__main__":
    sys.exit(main())
