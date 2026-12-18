"""Interactive command-line interface for the store forecasting tool."""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from ..analysis.cost_analyzer import (
    NEVER_PAYBACK_MONTHS,
    analyze_costs_and_profits,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import (
    DEFAULT_CATEGORY_INFLUENCE_FACTOR,
    DEFAULT_PRICE_ELASTICITY,
    DEFAULT_SUBSIDY_RATE,
    predict_with_parameters,
)
from ..core.csv_importer import TEMPLATE_PATH, import_projects_from_csv
from ..core.project_models import Project
from ..core.project_store import PROJECTS_DIR, list_projects, load_project, save_project
from ..core.validation import validate_project
from .report_generator import EVALUATION_DIR, generate_md_report

FIELD_PROMPTS = [
    ("name", "Store name", None, str),
    ("city", "City", None, str),
    ("area", "Region / area", None, str),
    ("business_circle_type", "Business district type (e.g. commercial, residential, university, transport hub)", None, str),
    ("longitude", "Longitude", "0", float),
    ("latitude", "Latitude", "0", float),
    ("avg_item_price", "Average item price", "35", float),
    ("daily_customers", "Daily exposed customers", "300", float),
    ("conversion_rate", "In-store conversion rate (0-1)", "0.3", float),
    ("ingredient_cost_ratio", "Ingredient cost ratio (0-1)", "0.33", float),
    ("packaging_cost_ratio", "Packaging cost ratio (0-1)", "0.04", float),
    ("monthly_rent", "Monthly rent", "30000", float),
    ("monthly_labor_cost", "Monthly labor cost", "40000", float),
    ("monthly_marketing_cost", "Monthly marketing cost", "5000", float),
    ("commission_rate", "Commission rate (0-1)", "0.05", float),
    ("platform_fee_rate", "Platform fee rate (0-1)", "0.06", float),
    ("initial_investment", "Initial investment", "800000", float),
]


class Session:
    """Holds the current project, forecast parameters and latest results."""

    def __init__(self) -> None:
        self.project: Optional[Project] = None
        self.params: Dict[str, float] = {
            "subsidy_rate": DEFAULT_SUBSIDY_RATE,
            "price_elasticity": DEFAULT_PRICE_ELASTICITY,
            "category_influence_factor": DEFAULT_CATEGORY_INFLUENCE_FACTOR,
        }
        self.results: Optional[Dict[str, Any]] = None

    def reset_results(self) -> None:
        self.results = None


def _ask(label: str, default: Optional[str] = None) -> str:
    suffix = f" [{default}]" if default not in (None, "") else ""
    while True:
        text = input(f"{label}{suffix}: ").strip()
        if text:
            return text
        if default is not None:
            return str(default)
        print("  A value is required.")


def _ask_float(label: str, default: Optional[str] = None,
               minimum: Optional[float] = None, maximum: Optional[float] = None) -> float:
    while True:
        text = _ask(label, default)
        try:
            value = float(text)
        except ValueError:
            print("  Please enter a number.")
            continue
        if minimum is not None and value < minimum:
            print(f"  Value must be at least {minimum}.")
            continue
        if maximum is not None and value > maximum:
            print(f"  Value must be at most {maximum}.")
            continue
        return value


def _ask_categories() -> Dict[str, float]:
    while True:
        text = _ask("Categories as name:ratio pairs (e.g. Rice:0.5,Noodles:0.3,Drinks:0.2)")
        try:
            categories: Dict[str, float] = {}
            for part in text.split(","):
                name, value = part.rsplit(":", 1)
                ratio = float(value)
                if ratio > 1:
                    ratio /= 100.0
                categories[name.strip()] = ratio
            if not categories or any(not key for key in categories):
                raise ValueError("empty category name")
            return categories
        except ValueError:
            print("  Invalid format. Use name:ratio pairs separated by commas.")


def _show_validation(project: Project) -> bool:
    errors, warnings = validate_project(project)
    for error in errors:
        print(f"  [ERROR] {error}")
    for warning in warnings:
        print(f"  [WARNING] {warning}")
    if not errors and not warnings:
        print("  Validation passed with no issues.")
    return not errors


def create_project_interactive() -> Project:
    values: Dict[str, Any] = {}
    print("\n--- New project ---")
    for key, label, default, kind in FIELD_PROMPTS:
        if kind is str:
            values[key] = _ask(label, default)
        else:
            values[key] = _ask_float(label, default)
    values["categories"] = _ask_categories()
    project = Project(**values)
    _show_validation(project)
    return project


def print_kpis(results: Dict[str, Any]) -> None:
    payback = results["payback_period_months"]
    payback_text = "never pays back" if payback >= NEVER_PAYBACK_MONTHS else f"{payback:.1f} months"
    print("\n--- Key performance indicators ---")
    print(f"  Average daily order volume : {results['predicted_daily_orders']:.2f}")
    print(f"  Customer unit price        : {results['avg_item_price']:.2f}")
    print(f"  Gross profit margin        : {results['gross_profit_margin']:.2%}")
    print(f"  Monthly net profit         : {results['net_profit']:,.2f}")
    print(f"  Payback period             : {payback_text}")
    print(f"  Break-even daily orders    : {results['break_even_daily_orders']:.2f}")


def run_analysis(session: Session) -> None:
    if session.project is None:
        print("No project loaded.")
        return
    project = session.project
    prediction = predict_with_parameters(project, **session.params)
    results = analyze_costs_and_profits(project, prediction)
    results.update(perform_sensitivity_analysis(project, results))
    session.results = results

    print_kpis(results)
    print("\n--- Sensitivity ranking (10% increase) ---")
    for rank, (name, impact) in enumerate(results["sensitivity_analysis"], start=1):
        print(f"  {rank:2d}. {name:<25} {impact:.2%}")
    print("\n--- Suggestions ---")
    for suggestion in results["suggestions"]:
        print(f"  - {suggestion}")


def adjust_parameters(session: Session) -> None:
    print("\n--- Forecast parameters ---")
    session.params["subsidy_rate"] = _ask_float(
        "Platform subsidy rate (0-0.5)", str(session.params["subsidy_rate"]), 0.0, 0.5)
    session.params["price_elasticity"] = _ask_float(
        "Price elasticity coefficient (0-5)", str(session.params["price_elasticity"]), 0.0, 5.0)
    session.params["category_influence_factor"] = _ask_float(
        "Category influence factor (0.1-3)", str(session.params["category_influence_factor"]), 0.1, 3.0)
    session.reset_results()
    print("Parameters updated. Run the analysis again to apply them.")


def load_project_menu(session: Session) -> None:
    names = list_projects()
    if names:
        print("Stored projects: " + ", ".join(names))
    else:
        print(f"No stored projects in {PROJECTS_DIR}")
    name = _ask("Project name or JSON path (blank to cancel)", "")
    if not name:
        return
    try:
        session.project = load_project(name)
        session.reset_results()
        print(f"Loaded project '{session.project.name}'.")
    except (FileNotFoundError, ValueError) as exc:
        print(f"  Could not load project: {exc}")


def save_project_menu(session: Session) -> None:
    if session.project is None:
        print("No project to save.")
        return
    path = save_project(session.project)
    print(f"Saved to {path}")


def import_csv_menu(session: Session) -> None:
    path = _ask("CSV file path", str(TEMPLATE_PATH))
    try:
        projects, issues = import_projects_from_csv(path)
    except (FileNotFoundError, ValueError) as exc:
        print(f"  Import failed: {exc}")
        return
    for issue in issues:
        print(f"  [SKIPPED] {issue}")
    if not projects:
        print("No valid projects were imported.")
        return
    for project in projects:
        print(f"  Imported '{project.name}' | city={project.city} | price={project.avg_item_price} | "
              f"daily customers={project.daily_customers} | conversion={project.conversion_rate:.2%} | "
              f"ingredient ratio={project.ingredient_cost_ratio:.2%}")
        save_project(project)
    session.project = projects[0]
    session.reset_results()
    print(f"Imported {len(projects)} project(s); '{projects[0].name}' is now active.")


def export_report(session: Session) -> None:
    if session.project is None:
        print("No project loaded.")
        return
    if session.results is None:
        run_analysis(session)
    if session.results is None:
        return
    path = generate_md_report(session.project, session.results)
    print(f"Feasibility report written to {path}")
    print(f"Break-even chart written to {EVALUATION_DIR}")


def show_validation(session: Session) -> None:
    if session.project is None:
        print("No project loaded.")
        return
    _show_validation(session.project)


MENU = [
    "1. Create new project",
    "2. Load project",
    "3. Save current project",
    "4. List stored projects",
    "5. Import projects from CSV",
    "6. Adjust forecast parameters",
    "7. Run analysis (KPIs, sensitivity, suggestions)",
    "8. Export Markdown feasibility report",
    "9. Validate current project",
    "0. Exit",
]


def main(argv: Optional[List[str]] = None) -> None:
    session = Session()
    print("Satellite Store Business Planning and Forecasting System")
    try:
        while True:
            print("\n" + "\n".join(MENU))
            if session.project is not None:
                print(f"[Current project: {session.project.name}]")
            choice = input("Select an option: ").strip()
            try:
                if choice == "1":
                    session.project = create_project_interactive()
                    session.reset_results()
                    save_now = _ask("Save project to store? (y/n)", "y").lower()
                    if save_now.startswith("y"):
                        print(f"Saved to {save_project(session.project)}")
                elif choice == "2":
                    load_project_menu(session)
                elif choice == "3":
                    save_project_menu(session)
                elif choice == "4":
                    names = list_projects()
                    print("\n".join(names) if names else "No stored projects.")
                elif choice == "5":
                    import_csv_menu(session)
                elif choice == "6":
                    adjust_parameters(session)
                elif choice == "7":
                    run_analysis(session)
                elif choice == "8":
                    export_report(session)
                elif choice == "9":
                    show_validation(session)
                elif choice == "0":
                    print("Goodbye.")
                    return
                else:
                    print("Unknown option.")
            except (ValueError, FileNotFoundError, OSError) as exc:
                print(f"  Error: {exc}")
    except (KeyboardInterrupt, EOFError):
        print("\nExiting.")
