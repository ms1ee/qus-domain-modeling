"""Interactive command-line interface for the store forecasting system."""

from __future__ import annotations

from typing import Dict, List, Optional

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.csv_importer import TEMPLATE_PATH, import_projects_from_csv
from ..core.project_models import NUMERIC_FIELDS, Project
from ..core.project_storage import PROJECTS_DIR, list_project_files, load_project, save_project
from ..core.validation import check_value_range, validate_project
from .report_generator import EVALUATION_DIR, generate_md_report


FIELD_LABELS: Dict[str, str] = {
    "longitude": "Longitude (degrees)",
    "latitude": "Latitude (degrees)",
    "avg_item_price": "Average item price (unit price)",
    "daily_customers": "Daily customer exposure (passers-by)",
    "conversion_rate": "Order conversion rate (0-1)",
    "ingredient_cost_ratio": "Ingredient cost ratio of revenue (0-1)",
    "packaging_cost_ratio": "Packaging cost ratio of revenue (0-1)",
    "monthly_rent": "Monthly rent",
    "monthly_labor_cost": "Monthly core personnel cost",
    "monthly_marketing_cost": "Monthly promotional expense",
    "commission_rate": "Commission rate (0-1)",
    "platform_fee_rate": "Platform fee rate (0-1)",
    "initial_investment": "Initial investment",
}

MENU = """
==== Satellite Store Business Planning and Forecasting System ====
 1. Create a new project
 2. Load a project
 3. Save current project
 4. Adjust operational parameters (subsidy, elasticity, category influence)
 5. Edit store data of current project
 6. Import projects from CSV template
 7. Run analysis and show key performance indicators
 8. Export feasibility report (Markdown)
 0. Exit
"""


class Session:
    """Holds the current project and last analysis results."""

    def __init__(self) -> None:
        self.project: Optional[Project] = None
        self.results: Optional[dict] = None


def _ask_text(label: str, default: Optional[str] = None) -> str:
    while True:
        suffix = f" [{default}]" if default else ""
        raw = input(f"{label}{suffix}: ").strip()
        if raw == "" and default is not None:
            return default
        if raw:
            return raw
        print("A value is required.")


def _ask_float(label: str, default: Optional[float], field: Optional[str] = None) -> float:
    while True:
        suffix = f" [{default}]" if default is not None else ""
        raw = input(f"{label}{suffix}: ").strip()
        if raw == "" and default is not None:
            return float(default)
        try:
            value = float(raw)
        except ValueError:
            print("Please enter a number.")
            continue
        message = check_value_range(field, value) if field else None
        if message:
            print(f"Invalid value: {message}")
            continue
        return value


def _ask_categories(default: Optional[Dict[str, float]]) -> Dict[str, float]:
    shown = ",".join(f"{k}:{v}" for k, v in (default or {}).items())
    print("Enter category proportions as name:ratio pairs separated by commas,")
    print("e.g. main:0.5,side:0.2,drink:0.3 (ratios should sum to 1).")
    while True:
        raw = input(f"Categories [{shown}]: ").strip()
        if raw == "" and default:
            return dict(default)
        categories: Dict[str, float] = {}
        ok = True
        for pair in raw.split(","):
            if not pair.strip():
                continue
            if ":" not in pair:
                print(f"Invalid pair '{pair}'. Use name:ratio.")
                ok = False
                break
            key, _, value = pair.partition(":")
            try:
                ratio = float(value)
            except ValueError:
                print(f"Invalid ratio in '{pair}'.")
                ok = False
                break
            message = check_value_range("category_ratio", ratio)
            if message:
                print(f"Invalid ratio in '{pair}': {message}")
                ok = False
                break
            categories[key.strip()] = ratio
        if ok and categories:
            return categories
        if ok:
            print("At least one category is required.")


def _collect_project(existing: Optional[Project] = None) -> Project:
    print("\n-- Geographic details --")
    name = _ask_text("Store name", existing.name if existing else None)
    city = _ask_text("City", existing.city if existing else None)
    area = _ask_text("Region / area", existing.area if existing else None)
    business = _ask_text("Business district type (e.g. commercial, residential, office, university, tourist, transport)",
                         existing.business_circle_type if existing else None)
    values: Dict[str, float] = {}
    print("\n-- Location and business data --")
    for field in NUMERIC_FIELDS:
        default = getattr(existing, field) if existing else None
        values[field] = _ask_float(FIELD_LABELS[field], default, field)
    print("\n-- Category composition --")
    categories = _ask_categories(existing.categories if existing else None)

    project = Project(
        name=name,
        city=city,
        area=area,
        business_circle_type=business,
        categories=categories,
        avg_item_price=values["avg_item_price"],
        daily_customers=values["daily_customers"],
        conversion_rate=values["conversion_rate"],
        ingredient_cost_ratio=values["ingredient_cost_ratio"],
        packaging_cost_ratio=values["packaging_cost_ratio"],
        monthly_rent=values["monthly_rent"],
        monthly_labor_cost=values["monthly_labor_cost"],
        monthly_marketing_cost=values["monthly_marketing_cost"],
        commission_rate=values["commission_rate"],
        platform_fee_rate=values["platform_fee_rate"],
        initial_investment=values["initial_investment"],
        longitude=values["longitude"],
        latitude=values["latitude"],
    )
    if existing:
        project.platform_subsidy_rate = existing.platform_subsidy_rate
        project.price_elasticity = existing.price_elasticity
        project.category_influence = existing.category_influence
        project.created_at = existing.created_at
    return project


def _print_validation(project: Project) -> bool:
    errors, warnings = validate_project(project)
    for message in errors:
        print(f"[ERROR] {message}")
    for message in warnings:
        print(f"[WARNING] {message}")
    if not errors and not warnings:
        print("Validation passed with no issues.")
    return not errors


def _run_analysis(project: Project) -> dict:
    prediction = predict_daily_orders(project)
    results = analyze_costs_and_profits(project, prediction)
    results.update(perform_sensitivity_analysis(project, results))
    return results


def _show_results(results: dict) -> None:
    print("\n==== Key Performance Indicators ====")
    print(f"Average daily order volume : {results['predicted_daily_orders']:.1f} orders/day")
    print(f"Customer unit price        : {results['avg_item_price']:.2f}")
    print(f"Gross profit margin        : {results['gross_profit_margin'] * 100:.2f}%")
    print(f"Net profit (monthly)       : {results['net_profit']:,.2f}")
    payback = results["payback_period_months"]
    payback_text = "Not recovered within the forecast horizon" if payback < 0 else f"{payback:.1f} months"
    print(f"Payback period             : {payback_text}")
    be = results["break_even_daily_orders"]
    print(f"Break-even daily orders    : {be:.1f}" if be > 0 else "Break-even daily orders    : not reachable")
    print("\n==== Sensitivity ranking (net profit swing for +/-10% change) ====")
    for rank, (factor, impact) in enumerate(results.get("sensitivity_analysis", []), start=1):
        print(f"{rank:>2}. {factor:<32} {impact:,.2f}")
    print("\n==== Improvement suggestions ====")
    for index, suggestion in enumerate(results.get("suggestions", []), start=1):
        print(f"{index}. {suggestion}")


def _require_project(session: Session) -> bool:
    if session.project is None:
        print("No project is loaded. Create, load or import a project first.")
        return False
    return True


def _action_create(session: Session) -> None:
    session.project = _collect_project()
    session.results = None
    _print_validation(session.project)
    print("Project created. Use option 3 to save it.")


def _action_load(session: Session) -> None:
    files = list_project_files()
    if not files:
        print(f"No project files found in {PROJECTS_DIR}.")
        return
    for index, path in enumerate(files, start=1):
        print(f"{index}. {path.name}")
    choice = _ask_float("Select project number", None)
    index = int(choice) - 1
    if index < 0 or index >= len(files):
        print("Invalid selection.")
        return
    try:
        session.project = load_project(files[index])
        session.results = None
        print(f"Loaded project '{session.project.name}'.")
    except (OSError, ValueError) as exc:
        print(f"Failed to load project: {exc}")


def _action_save(session: Session) -> None:
    if not _require_project(session):
        return
    path = save_project(session.project)
    print(f"Project saved to {path}")


def _action_adjust(session: Session) -> None:
    if not _require_project(session):
        return
    project = session.project
    project.platform_subsidy_rate = _ask_float(
        "Platform subsidy rate (0-1)", project.platform_subsidy_rate, "platform_subsidy_rate")
    project.price_elasticity = _ask_float(
        "Price elasticity coefficient", project.price_elasticity, "price_elasticity")
    project.category_influence = _ask_float(
        "Category influence factor", project.category_influence, "category_influence")
    project.touch()
    print("Operational parameters updated.")


def _action_edit(session: Session) -> None:
    if not _require_project(session):
        return
    session.project = _collect_project(existing=session.project)
    session.results = None
    _print_validation(session.project)


def _action_import(session: Session) -> None:
    raw = input(f"CSV path [{TEMPLATE_PATH}]: ").strip()
    path = raw or str(TEMPLATE_PATH)
    try:
        projects = import_projects_from_csv(path)
    except (OSError, ValueError) as exc:
        print(f"Import failed: {exc}")
        return
    if not projects:
        print("No project rows were found in the CSV file.")
        return
    for project in projects:
        print(f"- {project.name}: price {project.avg_item_price:.2f}, "
              f"customers {project.daily_customers:.0f}, categories {len(project.categories)}")
        save_project(project)
    session.project = projects[0]
    session.results = None
    print(f"Imported and saved {len(projects)} project(s). '{projects[0].name}' is now current.")


def _action_analysis(session: Session) -> None:
    if not _require_project(session):
        return
    _print_validation(session.project)
    session.results = _run_analysis(session.project)
    _show_results(session.results)


def _action_export(session: Session) -> None:
    if not _require_project(session):
        return
    if not _print_validation(session.project):
        print("Export cancelled: resolve the errors first.")
        return
    results = _run_analysis(session.project)
    session.results = results
    path = generate_md_report(session.project, results)
    print(f"Feasibility report written to {path}")
    print(f"Charts are stored in {EVALUATION_DIR}")


ACTIONS = {
    "1": _action_create,
    "2": _action_load,
    "3": _action_save,
    "4": _action_adjust,
    "5": _action_edit,
    "6": _action_import,
    "7": _action_analysis,
    "8": _action_export,
}


def main() -> None:
    """Run the interactive command-line loop."""
    session = Session()
    while True:
        print(MENU)
        try:
            choice = input("Select an option: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nExiting.")
            break
        if choice == "0":
            print("Goodbye.")
            break
        action = ACTIONS.get(choice)
        if action is None:
            print("Unknown option. Please try again.")
            continue
        try:
            action(session)
        except (EOFError, KeyboardInterrupt):
            print("\nOperation cancelled.")
        except (OSError, ValueError, ZeroDivisionError) as exc:
            print(f"Error: {exc}")


if __name__ == "__main__":
    main()
