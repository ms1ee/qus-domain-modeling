"""Interactive command-line entry point of the forecasting tool.

Run from the task root with:
    python -m src.store_forecasting_tool.cli.main
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

from ..analysis.cost_analyzer import (
    analyze_costs_and_profits,
    compute_break_even_scenarios,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import predict_daily_orders
from ..core.benchmarks import format_metric_value
from ..core.csv_importer import (
    TEMPLATE_PATH,
    extract_key_metrics,
    import_projects_from_csv,
    parse_categories,
)
from ..core.project_models import Project
from ..core.project_storage import PROJECTS_DIR, list_project_files, load_project, save_project
from ..core.validation import validate_project
from .report_generator import generate_md_report

MENU = """
==== Satellite Store Business Planning and Forecasting System ====
 1. Create a new project
 2. Load a project (JSON)
 3. Save the current project (JSON)
 4. Import projects from CSV
 5. Adjust forecast settings
 6. Run forecast and cost analysis
 7. Export feasibility report (Markdown)
 8. Show current project
 0. Exit
"""

PROMPT_FIELDS: tuple[tuple[str, str, str], ...] = (
    ("name", "Project / store name", "text"),
    ("city", "City", "text"),
    ("area", "Region (area)", "text"),
    ("business_circle_type", "Business district type (Commercial/Office/Residential/University/Tourist/Transit/Community)", "text"),
    ("longitude", "Longitude", "float"),
    ("latitude", "Latitude", "float"),
    ("categories", "Category composition (e.g. Hot Dishes:0.5;Drinks:0.3;Desserts:0.2)", "categories"),
    ("avg_item_price", "Average item price (CNY)", "float"),
    ("daily_customers", "Daily customer flow (people)", "float"),
    ("conversion_rate", "In-store conversion rate (0-1)", "float"),
    ("ingredient_cost_ratio", "Ingredient cost ratio (0-1)", "float"),
    ("packaging_cost_ratio", "Packaging cost ratio (0-1)", "float"),
    ("monthly_rent", "Monthly rent (CNY)", "float"),
    ("monthly_labor_cost", "Monthly core labor cost (CNY)", "float"),
    ("monthly_marketing_cost", "Monthly promotional expense (CNY)", "float"),
    ("commission_rate", "Platform commission rate (0-1)", "float"),
    ("platform_fee_rate", "Platform service fee rate (0-1)", "float"),
    ("initial_investment", "Initial investment (CNY)", "float"),
)


class Session:
    """Holds the currently active project and its latest analysis."""

    def __init__(self) -> None:
        self.project: Project | None = None
        self.prediction: dict[str, Any] | None = None
        self.results: dict[str, Any] | None = None

    def clear_analysis(self) -> None:
        self.prediction = None
        self.results = None


def _display_default(value: Any) -> str:
    if isinstance(value, dict):
        return "; ".join(f"{key}:{val}" for key, val in value.items())
    return str(value)


def _ask_value(label: str, kind: str, default: Any = None) -> Any:
    while True:
        suffix = f" [{_display_default(default)}]" if default not in (None, "") else ""
        raw = input(f"{label}{suffix}: ").strip()
        if not raw:
            if default is not None and default != "":
                return default
            print("  A value is required.")
            continue
        try:
            if kind == "float":
                return float(raw.replace(",", ""))
            if kind == "categories":
                parsed = parse_categories(raw)
                if not parsed:
                    raise ValueError("no categories recognised")
                return parsed
            return raw
        except ValueError as exc:
            print(f"  Invalid input: {exc}")


def _ask_yes_no(question: str, default: bool = True) -> bool:
    hint = "[Y/n]" if default else "[y/N]"
    while True:
        raw = input(f"{question} {hint}: ").strip().lower()
        if not raw:
            return default
        if raw in ("y", "yes"):
            return True
        if raw in ("n", "no"):
            return False
        print("  Please answer y or n.")


def _ask_float_in_range(label: str, current: float, low: float, high: float) -> float:
    while True:
        raw = input(f"{label} [{current}]: ").strip()
        if not raw:
            return current
        try:
            value = float(raw)
        except ValueError:
            print("  Please enter a number.")
            continue
        if low <= value <= high:
            return value
        print(f"  Value must be between {low} and {high}.")


def _print_validation(result: dict[str, list[str]]) -> None:
    for message in result["errors"]:
        print(f"  [ERROR] {message}")
    for message in result["warnings"]:
        print(f"  [WARNING] {message}")
    if not result["errors"] and not result["warnings"]:
        print("  Validation passed.")


def create_project_interactively() -> Project | None:
    """Prompt for all project inputs with range and consistency validation."""
    values: dict[str, Any] = {}
    while True:
        for field, label, kind in PROMPT_FIELDS:
            values[field] = _ask_value(label, kind, values.get(field))
        project = Project(**values)
        result = validate_project(project)
        _print_validation(result)
        if result["errors"]:
            if _ask_yes_no("Re-enter the project information?", True):
                continue
            return None
        if result["warnings"]:
            if not _ask_yes_no("Warnings found. Keep this project anyway?", True):
                if _ask_yes_no("Re-enter the project information?", True):
                    continue
                return None
        return project


def load_project_interactively() -> Project | None:
    files = list_project_files()
    if files:
        print("Project files:")
        for index, path in enumerate(files, start=1):
            print(f"  {index}. {path.name}")
    else:
        print(f"No project files found in {PROJECTS_DIR}.")
    raw = input("Enter a file number or a path to a JSON file (blank to cancel): ").strip()
    if not raw:
        return None
    try:
        if raw.isdigit() and files and 1 <= int(raw) <= len(files):
            path: Path = files[int(raw) - 1]
        else:
            path = Path(raw)
        project = load_project(path)
        print(f"Loaded project '{project.name}' from {project.file_path}")
        return project
    except (OSError, ValueError) as exc:
        print(f"Failed to load project: {exc}")
        return None


def import_csv_interactively(session: Session) -> None:
    raw = input(f"CSV file path [{TEMPLATE_PATH}]: ").strip()
    csv_path = Path(raw) if raw else TEMPLATE_PATH
    try:
        projects, row_errors = import_projects_from_csv(csv_path)
    except (OSError, ValueError) as exc:
        print(f"Import failed: {exc}")
        return

    for error in row_errors:
        print(f"  [ROW ERROR] {error}")
    if not projects:
        print("No valid projects were imported.")
        return

    print(f"Imported {len(projects)} project(s). Key metrics:")
    for index, project in enumerate(projects, start=1):
        metrics = extract_key_metrics(project)
        print(
            f"  {index}. {metrics['store']}: price {metrics['avg_item_price']}, "
            f"customers {metrics['daily_customers']}, conversion {metrics['conversion_rate']}, "
            f"est. monthly revenue {metrics['estimated_monthly_revenue']:,.2f}, "
            f"fixed costs {metrics['monthly_fixed_costs']:,.2f}"
        )

    if _ask_yes_no("Save the imported projects to the projects folder?", True):
        for project in projects:
            path = save_project(project)
            print(f"  Saved {project.name} -> {path}")

    choice_raw = input(f"Select the project to make current [1-{len(projects)}] (default 1): ").strip()
    choice = int(choice_raw) if choice_raw.isdigit() and 1 <= int(choice_raw) <= len(projects) else 1
    session.project = projects[choice - 1]
    session.clear_analysis()
    print(f"Current project: {session.project.name}")


def adjust_settings(session: Session) -> None:
    project = session.project
    if project is None:
        print("Create or load a project first.")
        return
    print("Forecast settings (press Enter to keep the current value):")
    project.platform_subsidy_rate = _ask_float_in_range(
        "Platform subsidy rate (0-0.5)", project.platform_subsidy_rate, 0.0, 0.5
    )
    project.price_elasticity_coefficient = _ask_float_in_range(
        "Price elasticity coefficient (0-5)", project.price_elasticity_coefficient, 0.0, 5.0
    )
    project.category_influence_factor = _ask_float_in_range(
        "Category influence factor (0.5-1.5)", project.category_influence_factor, 0.5, 1.5
    )
    session.clear_analysis()
    print("Settings updated. Run the analysis again to refresh the results.")


def run_analysis(session: Session) -> None:
    project = session.project
    if project is None:
        print("Create or load a project first.")
        return
    prediction = predict_daily_orders(project)
    results = analyze_costs_and_profits(project, prediction)
    results.update(perform_sensitivity_analysis(project, results))
    session.prediction = prediction
    session.results = results

    print("\n-- Key performance indicators --")
    payback = results["payback_period_months"]
    payback_text = "not recovered" if math.isinf(payback) else f"{payback:.1f} months"
    print(f"Average daily orders : {results['predicted_daily_orders']:.1f}")
    print(f"Customer unit price  : {results['avg_item_price']:.2f} (after {project.platform_subsidy_rate:.1%} subsidy)")
    print(f"Gross profit margin  : {format_metric_value('gross_profit_margin', results['gross_profit_margin'])}")
    print(f"Net profit (monthly) : {results['net_profit']:,.2f}")
    print(f"Payback period       : {payback_text}")

    print("\n-- Break-even scenarios --")
    for scenario in compute_break_even_scenarios(results):
        break_even = scenario["break_even_daily_orders"]
        be_text = "N/A" if math.isinf(break_even) else f"{break_even:.1f} orders/day"
        print(f"{scenario['scenario']:<22}: {be_text}")

    print("\n-- Sensitivity ranking (monthly net profit swing for ±10%) --")
    for rank, (factor, impact) in enumerate(results["sensitivity_analysis"], start=1):
        print(f"{rank:>2}. {factor:<24} {impact:,.2f}")

    print("\n-- Suggestions --")
    for suggestion in results["suggestions"]:
        print(f"- {suggestion}")


def export_report(session: Session) -> None:
    if session.project is None:
        print("Create or load a project first.")
        return
    if session.results is None:
        run_analysis(session)
    if session.results is None:
        return
    path = generate_md_report(session.project, session.results)
    print(f"Feasibility report written to: {path}")


def save_current(session: Session) -> None:
    if session.project is None:
        print("No project to save.")
        return
    path = save_project(session.project)
    print(f"Project saved to: {path}")


def show_current(session: Session) -> None:
    project = session.project
    if project is None:
        print("No project is loaded.")
        return
    print(f"Project: {project.name}")
    print(f"  City / region / district : {project.city} / {project.area} / {project.business_circle_type}")
    print(f"  Coordinates (lat, lon)   : {project.latitude}, {project.longitude}")
    print(f"  Categories               : {_display_default(project.categories)}")
    print(f"  Average item price       : {project.avg_item_price}")
    print(f"  Daily customers          : {project.daily_customers}")
    print(f"  Conversion rate          : {project.conversion_rate}")
    print(f"  Subsidy / elasticity     : {project.platform_subsidy_rate} / {project.price_elasticity_coefficient}")
    print(f"  Category influence factor: {project.category_influence_factor}")
    print(f"  File                     : {project.file_path or 'not saved'}")


def main() -> int:
    """Run the interactive command-line loop. Returns the process exit code."""
    session = Session()
    while True:
        print(MENU)
        try:
            choice = input("Select an option: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nExiting.")
            return 0

        try:
            if choice == "1":
                project = create_project_interactively()
                if project is not None:
                    session.project = project
                    session.clear_analysis()
                    print(f"Project '{project.name}' created.")
            elif choice == "2":
                project = load_project_interactively()
                if project is not None:
                    session.project = project
                    session.clear_analysis()
            elif choice == "3":
                save_current(session)
            elif choice == "4":
                import_csv_interactively(session)
            elif choice == "5":
                adjust_settings(session)
            elif choice == "6":
                run_analysis(session)
            elif choice == "7":
                export_report(session)
            elif choice == "8":
                show_current(session)
            elif choice == "0":
                print("Goodbye.")
                return 0
            else:
                print("Unknown option, please choose again.")
        except (EOFError, KeyboardInterrupt):
            print("\nExiting.")
            return 0
        except (OSError, ValueError) as exc:
            print(f"Error: {exc}")


if __name__ == "__main__":
    raise SystemExit(main())
