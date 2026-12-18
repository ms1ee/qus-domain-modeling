"""Interactive command-line interface for the satellite store planning tool."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.config import (
    DEFAULT_NUMERIC_VALUES,
    DEFAULT_TEXT_VALUES,
    PROJECTS_DIR,
    TEMPLATE_CSV_PATH,
)
from ..core.data_importer import import_projects_from_csv, parse_category_text
from ..core.project_models import Project
from ..core.project_storage import list_project_files, load_project, save_project
from ..core.validation import KNOWN_BUSINESS_CIRCLE_TYPES, validate_project
from .report_generator import generate_md_report

MENU_TEXT = """
========== Satellite Store Planning & Forecasting ==========
 1. Create a new project
 2. Load a project from JSON
 3. Save the current project
 4. Import projects from CSV (template)
 5. Adjust forecasting parameters
 6. Run forecast and cost analysis
 7. Export feasibility report (Markdown)
 8. Show input validation prompts
 0. Exit
"""


@dataclass
class Session:
    """Mutable state of the interactive session."""

    project: Project | None = None
    prediction: dict | None = None
    analysis: dict | None = None

    def invalidate(self) -> None:
        self.prediction = None
        self.analysis = None


# ---------------------------------------------------------------- prompt helpers

def _prompt_text(label: str, default: str = "") -> str:
    suffix = f" [{default}]" if default else ""
    answer = input(f"{label}{suffix}: ").strip()
    return answer or default


def _prompt_required_text(label: str) -> str:
    while True:
        answer = _prompt_text(label)
        if answer:
            return answer
        print("  A value is required.")


def _prompt_number(label: str, default: float, low: float, high: float) -> float:
    while True:
        raw = _prompt_text(label, f"{default:g}")
        try:
            value = float(raw)
        except ValueError:
            print("  Please enter a number.")
            continue
        if not low <= value <= high:
            print(f"  The value must be between {low:g} and {high:g}.")
            continue
        return value


def _prompt_categories(default_text: str = "") -> dict[str, float]:
    print("Enter category proportions as name:ratio pairs, e.g. Hotpot:0.5,Snacks:0.3,Drinks:0.2")
    while True:
        text = _prompt_text("Category composition", default_text)
        try:
            return parse_category_text(text)
        except ValueError as exc:
            print(f"  {exc}")


def _require_project(session: Session) -> bool:
    if session.project is None:
        print("No project is loaded. Create, load or import a project first.")
        return False
    return True


def _report_validation(project: Project) -> bool:
    errors, warnings = validate_project(project)
    for message in errors:
        print(f"  [ERROR] {message}")
    for message in warnings:
        print(f"  [WARNING] {message}")
    if not errors and not warnings:
        print("  No validation issues found.")
    return not errors


# ---------------------------------------------------------------- actions

def create_project_interactively() -> Project:
    """Prompt the user for all project inputs and build a Project."""
    print("\n-- New project --")
    name = _prompt_required_text("Store name")
    city = _prompt_text("City", DEFAULT_TEXT_VALUES["city"])
    area = _prompt_text("Region / area", DEFAULT_TEXT_VALUES["area"])
    print("Business district types: " + ", ".join(KNOWN_BUSINESS_CIRCLE_TYPES))
    business_type = _prompt_text("Business district type", DEFAULT_TEXT_VALUES["business_circle_type"])
    longitude = _prompt_number("Longitude", DEFAULT_NUMERIC_VALUES["longitude"], -180, 180)
    latitude = _prompt_number("Latitude", DEFAULT_NUMERIC_VALUES["latitude"], -90, 90)
    categories = _prompt_categories("Hotpot:0.5,Snacks:0.3,Drinks:0.2")
    avg_price = _prompt_number("Average item price", DEFAULT_NUMERIC_VALUES["avg_item_price"], 5, 500)
    daily_customers = _prompt_number("Daily customer traffic (exposure base)",
                                     DEFAULT_NUMERIC_VALUES["daily_customers"], 0, 10000)
    conversion = _prompt_number("In-store conversion rate (0-1)",
                                DEFAULT_NUMERIC_VALUES["conversion_rate"], 0, 1)
    ingredient = _prompt_number("Ingredient cost ratio (0-1)",
                                DEFAULT_NUMERIC_VALUES["ingredient_cost_ratio"], 0, 0.9)
    packaging = _prompt_number("Packaging cost ratio (0-1)",
                               DEFAULT_NUMERIC_VALUES["packaging_cost_ratio"], 0, 0.3)
    rent = _prompt_number("Monthly rent", DEFAULT_NUMERIC_VALUES["monthly_rent"], 0, 1000000)
    labor = _prompt_number("Monthly labor cost", DEFAULT_NUMERIC_VALUES["monthly_labor_cost"], 0, 2000000)
    marketing = _prompt_number("Monthly marketing cost", DEFAULT_NUMERIC_VALUES["monthly_marketing_cost"],
                               0, 1000000)
    commission = _prompt_number("Commission rate (0-1)", DEFAULT_NUMERIC_VALUES["commission_rate"], 0, 0.5)
    platform_fee = _prompt_number("Platform fee rate (0-1)",
                                  DEFAULT_NUMERIC_VALUES["platform_fee_rate"], 0, 0.3)
    investment = _prompt_number("Initial investment", DEFAULT_NUMERIC_VALUES["initial_investment"], 0, 50000000)

    return Project(
        name=name,
        city=city,
        area=area,
        business_circle_type=business_type,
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


def action_create(session: Session) -> None:
    project = create_project_interactively()
    session.project = project
    session.invalidate()
    _report_validation(project)
    print("Project created in memory. Use option 3 to save it to src/data/projects/.")


def action_load(session: Session) -> None:
    files = list_project_files()
    if files:
        print("Available project files:")
        for index, file_path in enumerate(files, start=1):
            print(f"  {index}. {file_path.name}")
    else:
        print(f"No project files found in {PROJECTS_DIR}.")
    choice = _prompt_text("Enter the file number or a full path to a JSON file")
    if not choice:
        return
    if choice.isdigit() and files and 1 <= int(choice) <= len(files):
        path = files[int(choice) - 1]
    else:
        path = Path(choice)
    session.project = load_project(path)
    session.invalidate()
    print(f"Loaded project '{session.project.name}' from {path}.")
    _report_validation(session.project)


def action_save(session: Session) -> None:
    if not _require_project(session):
        return
    path = save_project(session.project)
    print(f"Project saved to {path}.")


def _key_metrics(project: Project) -> tuple[dict, dict]:
    prediction = predict_daily_orders(project)
    analysis = analyze_costs_and_profits(project, prediction)
    return prediction, analysis


def action_import(session: Session) -> None:
    path = _prompt_text("CSV file path", str(TEMPLATE_CSV_PATH))
    projects = import_projects_from_csv(path)
    if not projects:
        print("The CSV file contains no data rows.")
        return
    print(f"Imported {len(projects)} project(s). Key metrics:")
    print(f"  {'Name':<24}{'Orders/day':>12}{'Net profit':>16}{'Payback (months)':>20}")
    for project in projects:
        save_project(project)
        errors, _ = validate_project(project)
        if errors:
            print(f"  {project.name:<24} skipped metrics: {errors[0]}")
            continue
        _, analysis = _key_metrics(project)
        payback = analysis["payback_period_months"]
        payback_text = "Not recoverable" if payback == float("inf") else f"{payback:.1f}"
        print(f"  {project.name:<24}{analysis['predicted_daily_orders']:>12,.1f}"
              f"{analysis['net_profit']:>16,.2f}{payback_text:>20}")
    session.project = projects[0]
    session.invalidate()
    print(f"Current project set to '{session.project.name}'.")


def action_adjust(session: Session) -> None:
    if not _require_project(session):
        return
    project = session.project
    print("\n1. Platform subsidy rate (current {:.1%})".format(project.subsidy_rate))
    print("2. Price elasticity coefficient (current {:.2f})".format(project.elasticity_coefficient))
    print("3. Category influence factor (current {:.2f})".format(project.category_influence))
    print("4. Category composition")
    print("0. Back")
    choice = _prompt_text("Select a parameter")
    if choice == "1":
        project.subsidy_rate = _prompt_number("Platform subsidy rate (0-0.49)", project.subsidy_rate, 0, 0.49)
    elif choice == "2":
        project.elasticity_coefficient = _prompt_number("Price elasticity coefficient (0-5)",
                                                        project.elasticity_coefficient, 0, 5)
    elif choice == "3":
        project.category_influence = _prompt_number("Category influence factor (0.1-3)",
                                                    project.category_influence, 0.1, 3.0)
    elif choice == "4":
        current = ",".join(f"{k}:{v:g}" for k, v in project.categories.items())
        project.categories = _prompt_categories(current)
    elif choice == "0" or not choice:
        return
    else:
        print("Unknown parameter.")
        return
    session.invalidate()
    print("Parameter updated. Run the analysis again (option 6) to refresh the results.")


def run_analysis(session: Session) -> bool:
    """Run forecasting, cost analysis and sensitivity analysis on the current project."""
    project = session.project
    errors, warnings = validate_project(project)
    for message in errors:
        print(f"  [ERROR] {message}")
    if errors:
        print("Analysis aborted: fix the input errors first.")
        return False
    for message in warnings:
        print(f"  [WARNING] {message}")

    prediction = predict_daily_orders(project)
    analysis = analyze_costs_and_profits(project, prediction)
    sensitivity = perform_sensitivity_analysis(project, analysis)
    merged = {**analysis, **sensitivity}

    session.prediction = prediction
    session.analysis = merged
    _print_summary(project, prediction, merged)
    return True


def _print_summary(project: Project, prediction: dict, results: dict) -> None:
    payback = results["payback_period_months"]
    payback_text = "Not recoverable" if payback == float("inf") else f"{payback:.1f} months"
    be_daily = results["break_even_daily_orders"]
    be_text = "Not reachable" if be_daily == float("inf") else f"{be_daily:.1f} orders/day"
    print(f"\n========== Results for {project.name} ==========")
    print(f"  Average daily orders : {results['predicted_daily_orders']:,.1f}")
    print(f"  Customer unit price  : {results['customer_unit_price']:,.2f}")
    print(f"  Gross profit margin  : {results['gross_profit_margin']:.1%}")
    print(f"  Monthly net profit   : {results['net_profit']:,.2f}")
    print(f"  Payback period       : {payback_text}")
    print(f"  Break-even volume    : {be_text}")
    print("\n  Weekday / weekend / holiday volumes (orders/day):")
    curves = prediction["time_series_curves"]
    for key in ("weekday", "weekend", "holiday"):
        values = ", ".join(f"{v:.1f}" for v in curves[key]["volumeValues"])
        print(f"    {key:<8}: {values}")
    print("\n  Sensitivity ranking (net profit impact):")
    for rank, (name, impact) in enumerate(results["sensitivity_analysis"], start=1):
        print(f"    {rank}. {name:<24} {impact:,.2f}")
    print("\n  Improvement suggestions:")
    for index, suggestion in enumerate(results["suggestions"], start=1):
        print(f"    {index}. {suggestion}")


def action_run(session: Session) -> None:
    if not _require_project(session):
        return
    run_analysis(session)


def action_export(session: Session) -> None:
    if not _require_project(session):
        return
    if session.analysis is None and not run_analysis(session):
        return
    path = generate_md_report(session.project, session.analysis)
    print(f"Feasibility report written to {path}")


def action_validate(session: Session) -> None:
    if not _require_project(session):
        return
    _report_validation(session.project)


HANDLERS = {
    "1": action_create,
    "2": action_load,
    "3": action_save,
    "4": action_import,
    "5": action_adjust,
    "6": action_run,
    "7": action_export,
    "8": action_validate,
}


def main() -> int:
    """Run the interactive command loop. Returns the process exit code."""
    session = Session()
    print(MENU_TEXT)
    while True:
        try:
            choice = input("Select an option: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        if choice == "0":
            print("Goodbye.")
            return 0
        handler = HANDLERS.get(choice)
        if handler is None:
            print("Unknown option. Please choose a number from the menu.")
            continue
        try:
            handler(session)
        except (ValueError, OSError, KeyError, TypeError) as exc:
            print(f"Error: {exc}")
