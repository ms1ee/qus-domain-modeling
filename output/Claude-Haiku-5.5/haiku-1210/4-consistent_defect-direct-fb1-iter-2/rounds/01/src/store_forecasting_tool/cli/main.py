"""Interactive command-line interface.

Run from the task root with:  python -m src.store_forecasting_tool.cli.main
"""

from __future__ import annotations

import json
from typing import Any, Dict, Optional

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import (
    DEFAULT_CATEGORY_INFLUENCE,
    DEFAULT_PRICE_ELASTICITY,
    DEFAULT_SUBSIDY_RATE,
    predict_with_parameters,
)
from ..core.csv_importer import import_projects_from_csv
from ..core.paths import PROJECTS_DIR, TEMPLATE_CSV
from ..core.project_io import list_project_files, load_project, save_project
from ..core.project_models import BUSINESS_CIRCLE_TYPES, NUMERIC_FIELDS, Project
from ..core.validation import RANGE_RULES, field_label, validate_project
from .report_generator import format_break_even, format_payback, generate_md_report

MENU = """
==== Satellite Store Business Planning & Forecasting ====
 1. Create a new project
 2. Load a project from JSON
 3. Save the current project
 4. Import projects from CSV
 5. Adjust operational parameters
 6. Run analysis and show KPIs
 7. Export feasibility report (Markdown)
 0. Exit
"""


def evaluate_project(
    project: Project,
    subsidy_rate: float = DEFAULT_SUBSIDY_RATE,
    price_elasticity: float = DEFAULT_PRICE_ELASTICITY,
    category_influence: float = DEFAULT_CATEGORY_INFLUENCE,
) -> Dict[str, Any]:
    """Forecast, analyse costs and profits, and run sensitivity analysis."""
    prediction = predict_with_parameters(project, subsidy_rate, price_elasticity, category_influence)
    results = analyze_costs_and_profits(project, prediction)
    results.update(perform_sensitivity_analysis(project, results))
    results["prediction_details"] = prediction
    return results


class Session:
    def __init__(self) -> None:
        self.project: Optional[Project] = None
        self.subsidy_rate = DEFAULT_SUBSIDY_RATE
        self.price_elasticity = DEFAULT_PRICE_ELASTICITY
        self.category_influence = DEFAULT_CATEGORY_INFLUENCE
        self.results: Optional[Dict[str, Any]] = None

    def set_project(self, project: Project) -> None:
        self.project = project
        self.results = None

    def ensure_results(self) -> Dict[str, Any]:
        if self.project is None:
            raise ValueError("No project is loaded.")
        if self.results is None:
            self.results = evaluate_project(
                self.project, self.subsidy_rate, self.price_elasticity, self.category_influence
            )
        return self.results


# ---------- input helpers ----------

def ask(label: str, default: Optional[str] = None) -> str:
    suffix = f" [{default}]" if default is not None else ""
    raw = input(f"{label}{suffix}: ").strip()
    if not raw and default is not None:
        return str(default)
    return raw


def ask_text(label: str, default: Optional[str] = None) -> str:
    while True:
        value = ask(label, default)
        if value:
            return value
        print("This field cannot be empty.")


def ask_number(label: str, low: float, high: float, default: Optional[float] = None) -> float:
    while True:
        raw = ask(label, None if default is None else f"{default:g}")
        try:
            value = float(raw)
        except ValueError:
            print("Please enter a number.")
            continue
        if not low <= value <= high:
            print(f"Value must be between {low:g} and {high:g}.")
            continue
        return value


def ask_categories() -> Dict[str, float]:
    while True:
        print("Enter category proportions (share between 0 and 1). Leave the name empty to finish.")
        categories: Dict[str, float] = {}
        while True:
            name = input("Category name: ").strip()
            if not name:
                break
            if name in categories:
                print("Duplicate category name.")
                continue
            categories[name] = ask_number(f"Share of '{name}'", 0.0, 1.0)
        if not categories:
            print("At least one category is required.")
            continue
        total = sum(categories.values())
        if abs(total - 1.0) > 0.01:
            print(f"Shares sum to {total:.2f}; they must sum to 1.00. Please re-enter.")
            continue
        return categories


# ---------- actions ----------

def create_project_interactive() -> Optional[Project]:
    print("Business circle types: " + ", ".join(BUSINESS_CIRCLE_TYPES))
    values: Dict[str, Any] = {
        "name": ask_text("Project name"),
        "city": ask_text("City"),
        "area": ask_text("Area (region)"),
        "business_circle_type": ask_text("Business circle type", BUSINESS_CIRCLE_TYPES[0]),
    }
    for field in NUMERIC_FIELDS:
        low, high = RANGE_RULES[field]
        values[field] = ask_number(field_label(field), low, high)
    categories = ask_categories()
    project = Project(categories=categories, **values)
    errors, warnings = validate_project(project)
    for warning in warnings:
        print(f"Warning: {warning}")
    if errors:
        for error in errors:
            print(f"Error: {error}")
        print("Project was not created. Please start again.")
        return None
    return project


def handle_create(session: Session) -> None:
    project = create_project_interactive()
    if project is None:
        return
    session.set_project(project)
    print(f"Project '{project.name}' created and set as current.")
    if ask("Save to projects directory now? (y/n)", "y").lower().startswith("y"):
        print(f"Saved to {save_project(project)}")


def handle_load(session: Session) -> None:
    files = list_project_files()
    if files:
        for i, path in enumerate(files, 1):
            print(f"  {i}. {path.name}")
    else:
        print(f"No saved projects found in {PROJECTS_DIR}")
    raw = ask("Enter a number from the list or a JSON file path")
    if not raw:
        return
    if raw.isdigit() and 1 <= int(raw) <= len(files):
        target: Any = files[int(raw) - 1]
    else:
        target = raw
    project = load_project(target)
    errors, warnings = validate_project(project)
    for message in errors + warnings:
        print(f"Note: {message}")
    session.set_project(project)
    print(f"Loaded project '{project.name}'.")


def handle_save(session: Session) -> None:
    if session.project is None:
        print("No project is loaded.")
        return
    print(f"Saved to {save_project(session.project)}")


def handle_import(session: Session) -> None:
    raw = ask("CSV file path", str(TEMPLATE_CSV))
    projects, messages = import_projects_from_csv(raw)
    for message in messages:
        print(message)
    if not projects:
        print("No valid projects imported.")
        return
    for project in projects:
        results = evaluate_project(project)
        path = save_project(project)
        print(
            f"  {project.name}: {results['predicted_daily_orders']:,.1f} orders/day, "
            f"net profit {results['net_profit']:,.2f}/month, "
            f"payback {format_payback(results['payback_period_months'])} (saved to {path})"
        )
    choice = ask("Number of an imported project to set as current (blank to skip)")
    if choice.isdigit() and 1 <= int(choice) <= len(projects):
        session.set_project(projects[int(choice) - 1])
        print(f"Current project: {session.project.name}")


def handle_adjust(session: Session) -> None:
    print("Adjust operational parameters (press Enter to keep the current value).")
    session.subsidy_rate = ask_number("Platform subsidy rate (0-0.5)", 0.0, 0.5, session.subsidy_rate)
    session.price_elasticity = ask_number("Price elasticity coefficient (0-5)", 0.0, 5.0, session.price_elasticity)
    session.category_influence = ask_number("Category influence factor (0.5-1.5)", 0.5, 1.5, session.category_influence)
    session.results = None


def print_analysis(results: Dict[str, Any]) -> None:
    print("\n=== Key performance indicators ===")
    rows = [
        ("Average daily orders", f"{results['predicted_daily_orders']:,.1f}"),
        ("Customer unit price (after subsidy)", f"{results['avg_item_price']:,.2f}"),
        ("Monthly revenue", f"{results['monthly_revenue']:,.2f}"),
        ("Gross profit margin", f"{results['gross_profit_margin']:.1%}"),
        ("Monthly net profit", f"{results['net_profit']:,.2f}"),
        ("Payback period", format_payback(results["payback_period_months"])),
        ("Break-even daily orders", format_break_even(results["break_even_daily_orders"])),
    ]
    width = max(len(k) for k, _ in rows)
    for key, value in rows:
        print(f"  {key.ljust(width)} : {value}")
    curves = results.get("prediction_details", {}).get("fluctuation_curves", {})
    if curves:
        print(
            f"  Order curves (orders/day): weekday {curves['weekday']:,.1f}, "
            f"weekend {curves['weekend']:,.1f}, holiday {curves['holiday']:,.1f}"
        )
    print("\n=== Sensitivity ranking (net profit swing for +/-10% change) ===")
    for rank, (name, swing) in enumerate(results["sensitivity_analysis"], 1):
        print(f"  {rank}. {name}: {swing:,.2f}")
    print("\n=== Operational suggestions ===")
    for i, text in enumerate(results["suggestions"], 1):
        print(f"  {i}. {text}")


def handle_analysis(session: Session) -> None:
    if session.project is None:
        print("No project is loaded.")
        return
    print_analysis(session.ensure_results())


def handle_export(session: Session) -> None:
    if session.project is None:
        print("No project is loaded.")
        return
    results = session.ensure_results()
    path = generate_md_report(session.project, results)
    print(f"Feasibility report written to {path}")


def main() -> int:
    session = Session()
    while True:
        try:
            choice = input(MENU + "Select an option: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if choice == "0":
            break
        handlers = {
            "1": handle_create,
            "2": handle_load,
            "3": handle_save,
            "4": handle_import,
            "5": handle_adjust,
            "6": handle_analysis,
            "7": handle_export,
        }
        handler = handlers.get(choice)
        if handler is None:
            print("Unknown option.")
            continue
        try:
            handler(session)
        except (ValueError, OSError, KeyError, json.JSONDecodeError) as exc:
            print(f"Error: {exc}")
    print("Goodbye.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
