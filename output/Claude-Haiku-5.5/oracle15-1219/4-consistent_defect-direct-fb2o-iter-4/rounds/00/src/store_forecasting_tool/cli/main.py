"""Interactive command-line interface."""

from __future__ import annotations

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.csv_import import import_projects_from_csv
from ..core.paths import TEMPLATE_CSV
from ..core.project_io import list_projects, load_project, save_project
from ..core.project_models import DEFAULT_SIMULATION, Project
from ..core.validators import NUMERIC_RANGES, validate_project
from .report_generator import generate_md_report

# (field, label, is_numeric) in parameter entry order.
PROMPT_SEQUENCE: tuple[tuple[str, str, bool], ...] = (
    ("name", "Store name", False),
    ("city", "City", False),
    ("area", "Region / district", False),
    ("business_circle_type", "Business district type (CBD/Office park/Commercial street/Transport hub/University/Residential/Other)", False),
    ("longitude", "Longitude (degrees)", True),
    ("latitude", "Latitude (degrees)", True),
    ("avg_item_price", "Average item price (CNY)", True),
    ("daily_customers", "Daily passing customers (exposure base)", True),
    ("conversion_rate", "Order conversion rate (0-1, e.g. 0.4)", True),
    ("ingredient_cost_ratio", "Ingredient cost ratio (0-1)", True),
    ("packaging_cost_ratio", "Packaging cost ratio (0-1)", True),
    ("monthly_rent", "Monthly rent (CNY)", True),
    ("monthly_labor_cost", "Monthly core personnel salaries (CNY)", True),
    ("monthly_marketing_cost", "Monthly promotion expenses (CNY)", True),
    ("commission_rate", "Commission rate (0-1)", True),
    ("platform_fee_rate", "Platform fee rate (0-1)", True),
    ("initial_investment", "Initial investment (CNY)", True),
)

CATEGORY_LEVELS = ("Main", "Side", "Beverage")

SIMULATION_RANGES: dict[str, tuple[float, float]] = {
    "subsidy_rate": (0.0, 0.5),
    "price_elasticity": (0.0, 5.0),
    "category_factor": (0.1, 3.0),
    "holiday_uplift": (1.0, 3.0),
}


def _ask_text(label: str) -> str:
    while True:
        raw = input(f"{label}: ").strip()
        if raw:
            return raw
        print("  A value is required.")


def _ask_number(label: str, low: float, high: float, default: float | None = None) -> float:
    while True:
        raw = input(f"{label} [{low} to {high}]: ").strip()
        if not raw and default is not None:
            return default
        try:
            value = float(raw)
        except ValueError:
            print("  Please enter a number.")
            continue
        if not low <= value <= high:
            print(f"  Value must be between {low} and {high}.")
            continue
        return value


def _ask_categories() -> dict[str, float]:
    while True:
        categories = {}
        for level in CATEGORY_LEVELS:
            categories[level] = _ask_number(f"Share of '{level}' category", 0.0, 1.0)
        total = sum(categories.values())
        if abs(total - 1.0) <= 0.01:
            return categories
        print(f"  Category shares must sum to 1.0 (current sum {total:.3f}). Please re-enter.")


def _show_validation(project: Project) -> bool:
    errors, warnings = validate_project(project)
    for text in errors:
        print(f"  ERROR: {text}")
    for text in warnings:
        print(f"  WARNING: {text}")
    return not errors


def _create_project() -> Project | None:
    values: dict[str, object] = {}
    for field, label, is_numeric in PROMPT_SEQUENCE:
        if is_numeric:
            low, high, _ = NUMERIC_RANGES[field]
            values[field] = _ask_number(label, low, high)
        else:
            values[field] = _ask_text(label)
    values["categories"] = _ask_categories()
    project = Project(**values)  # type: ignore[arg-type]
    if not _show_validation(project):
        print("Project rejected due to validation errors.")
        return None
    return project


def _adjust_simulation(project: Project) -> None:
    print("Simulation parameters (press Enter to keep the current value):")
    for key, default in DEFAULT_SIMULATION.items():
        low, high = SIMULATION_RANGES[key]
        current = project.get_setting(key)
        raw = input(f"  {key} (current {current:.3f}, default {default}) [{low}-{high}]: ").strip()
        if not raw:
            continue
        try:
            value = float(raw)
        except ValueError:
            print("  Not a number; keeping current value.")
            continue
        if not low <= value <= high:
            print("  Out of range; keeping current value.")
            continue
        project.set_setting(key, value)
    print("Simulation parameters updated.")


def _run_analysis(project: Project) -> dict:
    prediction = predict_daily_orders(project)
    results = analyze_costs_and_profits(project, prediction)
    results.update(perform_sensitivity_analysis(project, results))
    results["fluctuation_curves"] = prediction["fluctuation_curves"]
    return results


def _print_results(project: Project, results: dict) -> None:
    print("")
    print(f"=== Key performance indicators: {project.name} ===")
    print(f"Average daily orders          : {results['predicted_daily_orders']:.1f}")
    print(f"Customer unit price (CNY)     : {results['avg_item_price']:.2f}")
    print(f"Gross profit margin           : {results['gross_profit_margin']:.1%}")
    print(f"Monthly net profit (CNY)      : {results['net_profit']:,.2f}")
    payback = results["payback_period_months"]
    suffix = "" if results["payback_reachable"] else " (never pays back within cap)"
    print(f"Payback period (months)       : {payback:.1f}{suffix}")
    print(f"Break-even daily orders       : {results['break_even_daily_orders']:.1f}")
    curves = results.get("fluctuation_curves", {})
    if curves:
        print("Order fluctuation curves (orders/day):")
        print(f"  Weekday avg : {curves['weekday_orders']:.1f}")
        print(f"  Weekend avg : {curves['weekend_orders']:.1f}")
        print(f"  Holiday     : {curves['holiday_orders']:.1f}")
    print("Optimization suggestions:")
    for idx, text in enumerate(results.get("suggestions", []), start=1):
        print(f"  {idx}. {text}")
    print("")


def _pick_project_name() -> str | None:
    names = list_projects()
    if not names:
        print("No saved projects found in src/data/projects/.")
        return None
    for idx, name in enumerate(names, start=1):
        print(f"  {idx}. {name}")
    raw = input("Select project number or name (blank to cancel): ").strip()
    if not raw:
        return None
    if raw.isdigit() and 1 <= int(raw) <= len(names):
        return names[int(raw) - 1]
    return raw


def _import_csv(session: dict) -> None:
    raw = input(f"CSV path [{TEMPLATE_CSV}]: ").strip()
    path = raw or str(TEMPLATE_CSV)
    try:
        projects, errors = import_projects_from_csv(path)
    except (OSError, ValueError) as exc:
        print(f"Import failed: {exc}")
        return
    print(f"Imported {len(projects)} valid project(s); {len(errors)} row(s) rejected.")
    for text in errors:
        print(f"  {text}")
    if not projects:
        return
    if input("Save all imported projects to src/data/projects/? (y/n): ").strip().lower() == "y":
        for project in projects:
            saved = save_project(project)
            print(f"  Saved {saved.name}")
    session["project"] = projects[0]
    session["results"] = None
    print(f"Active project set to '{projects[0].name}'.")


def main() -> None:
    """Run the interactive command-line menu."""
    session: dict = {"project": None, "results": None}
    menu = (
        "\n=== Satellite Store Business Planning and Forecasting System ===\n"
        "1. Create new project\n"
        "2. Load project from file\n"
        "3. Save current project\n"
        "4. Bulk import projects from CSV\n"
        "5. Adjust simulation parameters\n"
        "6. Run forecast and cost analysis\n"
        "7. Export Markdown feasibility report\n"
        "0. Exit"
    )
    while True:
        print(menu)
        print(f"Active project: {session['project'].name if session['project'] else 'none'}")
        choice = input("Choose an option: ").strip()
        try:
            if choice == "1":
                project = _create_project()
                if project is not None:
                    session["project"], session["results"] = project, None
                    if input("Save project now? (y/n): ").strip().lower() == "y":
                        print(f"Saved to {save_project(project)}")
            elif choice == "2":
                name = _pick_project_name()
                if name:
                    project = load_project(name)
                    _show_validation(project)
                    session["project"], session["results"] = project, None
                    print(f"Loaded project '{project.name}'.")
            elif choice == "3":
                if session["project"] is None:
                    print("No active project.")
                elif _show_validation(session["project"]):
                    print(f"Saved to {save_project(session['project'])}")
                else:
                    print("Project not saved because of validation errors.")
            elif choice == "4":
                _import_csv(session)
            elif choice == "5":
                if session["project"] is None:
                    print("No active project.")
                else:
                    _adjust_simulation(session["project"])
                    session["results"] = None
            elif choice == "6":
                if session["project"] is None:
                    print("No active project.")
                else:
                    session["results"] = _run_analysis(session["project"])
                    _print_results(session["project"], session["results"])
            elif choice == "7":
                if session["project"] is None:
                    print("No active project.")
                else:
                    if session["results"] is None:
                        session["results"] = _run_analysis(session["project"])
                    path = generate_md_report(session["project"], session["results"])
                    print(f"Feasibility report written to: {path}")
            elif choice == "0":
                print("Goodbye.")
                return
            else:
                print("Unknown option.")
        except (OSError, ValueError, KeyError) as exc:
            print(f"Error: {exc}")
