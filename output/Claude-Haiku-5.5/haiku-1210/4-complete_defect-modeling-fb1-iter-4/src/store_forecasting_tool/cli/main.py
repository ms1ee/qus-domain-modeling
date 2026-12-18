"""Interactive command-line interface for the store planning and forecasting tool."""

from __future__ import annotations

from typing import Any, Callable, Dict, Optional

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..config import BENCHMARKS, TEMPLATE_CSV
from ..core.csv_importer import import_projects_from_csv
from ..core.project_io import list_project_files, load_project, save_project
from ..core.project_models import Project, TieredCostRule, parse_category_text
from ..core.validation import validate_project
from .report_generator import generate_md_report

MENU = """
==== Satellite Store Business Planning & Forecasting ====
 1. Create a new store project
 2. Load a project (JSON)
 3. Import stores from CSV (bulk)
 4. Show current project and validation
 5. Edit store parameters
 6. Adjust forecast variables
 7. Run forecast and cost analysis
 8. Export feasibility report (Markdown)
 9. Save current project (JSON)
 0. Exit
"""

FORECAST_MENU = """
-- Forecast variables --
 1. Platform subsidy rate (current: {subsidy:.1%})
 2. Price elasticity coefficient (current: {elasticity:.2f})
 3. Category influence factor (current: {influence:.2f})
 4. Category structure (current: {categories})
 5. Add tiered cost rule
 6. Clear tiered cost rules ({rule_count} defined)
 0. Back
"""

EDITABLE_FIELDS = [
    ("city", "text", None, None),
    ("area", "text", None, None),
    ("business_circle_type", "text", None, None),
    ("longitude", "float", -180.0, 180.0),
    ("latitude", "float", -90.0, 90.0),
    ("avg_item_price", "float", 1.0, 500.0),
    ("daily_customers", "float", 0.0, 50000.0),
    ("conversion_rate", "float", 0.0, 1.0),
    ("ingredient_cost_ratio", "float", 0.0, 1.0),
    ("packaging_cost_ratio", "float", 0.0, 0.5),
    ("monthly_rent", "float", 0.0, 1000000.0),
    ("monthly_labor_cost", "float", 0.0, 1000000.0),
    ("monthly_marketing_cost", "float", 0.0, 1000000.0),
    ("commission_rate", "float", 0.0, 0.5),
    ("platform_fee_rate", "float", 0.0, 0.5),
    ("initial_investment", "float", 0.0, 10000000.0),
]


class _Session:
    """Holds the currently open project and the latest analysis results."""

    def __init__(self) -> None:
        self.project: Optional[Project] = None
        self.prediction: Optional[Dict[str, Any]] = None
        self.results: Optional[Dict[str, Any]] = None


def _ask_text(prompt: str, default: Optional[str] = None) -> str:
    suffix = f" [{default}]" if default else ""
    while True:
        raw = input(f"{prompt}{suffix}: ").strip()
        if not raw and default is not None:
            return default
        if raw:
            return raw
        print("A value is required.")


def _ask_number(prompt: str, default: Optional[float] = None, low: Optional[float] = None, high: Optional[float] = None) -> float:
    default_text = None if default is None else f"{default:g}"
    while True:
        raw = _ask_text(prompt, default_text)
        try:
            value = float(raw)
        except ValueError:
            print("Please enter a number.")
            continue
        if low is not None and value < low:
            print(f"Value must be at least {low:g}.")
            continue
        if high is not None and value > high:
            print(f"Value must be at most {high:g}.")
            continue
        return value


def _ask_categories(default: Optional[Dict[str, float]] = None) -> Dict[str, float]:
    default_text = None
    if default:
        default_text = ",".join(f"{k}:{v:g}" for k, v in default.items())
    while True:
        raw = _ask_text("Category proportions (e.g. rice:0.4,noodles:0.3,drinks:0.3)", default_text)
        try:
            categories = parse_category_text(raw)
        except ValueError as exc:
            print(f"Invalid input: {exc}")
            continue
        if not categories:
            print("At least one category is required.")
            continue
        total = sum(categories.values())
        if abs(total - 1.0) > 0.01:
            print(f"Proportions sum to {total:.2f}; they should sum to 1.00. Please re-enter.")
            continue
        return categories


def _print_validation(project: Project) -> None:
    result = validate_project(project)
    if not result["errors"] and not result["warnings"]:
        print("Validation passed.")
    for message in result["errors"]:
        print(f"  [ERROR] {message}")
    for message in result["warnings"]:
        print(f"  [WARNING] {message}")


def _require_project(session: _Session) -> bool:
    if session.project is None:
        print("No project is open. Create, load or import a project first.")
        return False
    return True


def _run_analysis(session: _Session) -> Dict[str, Any]:
    assert session.project is not None
    prediction = predict_daily_orders(session.project)
    analysis = analyze_costs_and_profits(session.project, prediction)
    analysis.update(perform_sensitivity_analysis(session.project, analysis))
    session.prediction = prediction
    session.results = analysis
    return analysis


def _print_kpis(results: Dict[str, Any]) -> None:
    payback = float(results["payback_period_months"])
    payback_text = "never pays back" if payback < 0 else f"{payback:.1f} months"
    break_even = float(results.get("break_even_daily_orders", 0.0))
    break_even_text = "unreachable" if break_even < 0 else f"{break_even:.1f} orders/day"
    print("\n--- Key performance indicators ---")
    print(f"Average daily orders : {results['predicted_daily_orders']:.1f}")
    print(f"Customer unit price  : {results['avg_item_price']:.2f}")
    print(f"Gross profit margin  : {results['gross_profit_margin']:.1%}")
    print(f"Net profit (monthly) : {results['net_profit']:,.2f}")
    print(f"Payback period       : {payback_text}")
    print(f"Break-even volume    : {break_even_text}")
    print("\n--- Sensitivity ranking (net profit change for +10%) ---")
    for rank, (factor, change) in enumerate(results.get("sensitivity_analysis", []), start=1):
        print(f"{rank:>2}. {factor:<24} {change:>14,.2f}")
    print("\n--- Suggestions ---")
    for suggestion in results.get("suggestions", []):
        print(f"- {suggestion}")


def action_create(session: _Session) -> None:
    print("\nCreate a new store project (fractions for rates, e.g. 0.25 = 25%).")
    name = _ask_text("Store name")
    city = _ask_text("City")
    area = _ask_text("Region / area")
    business_type = _ask_text(
        "Business district type (cbd, commercial, office, university, tourist, transit, residential, mixed)",
        "mixed",
    )
    longitude = _ask_number("Longitude", 116.40, -180, 180)
    latitude = _ask_number("Latitude", 39.90, -90, 90)
    categories = _ask_categories()
    price = _ask_number("Average item price", 35.0, 1, 500)
    customers = _ask_number("Daily customer exposure (people)", 300.0, 0, 50000)
    conversion = _ask_number("In-store conversion rate (0-1)", 0.25, 0, 1)
    ingredient = _ask_number("Ingredient cost ratio (0-1)", 0.30, 0, 1)
    packaging = _ask_number("Packaging cost ratio (0-0.5)", 0.04, 0, 0.5)
    rent = _ask_number("Monthly rent", 30000.0, 0)
    labor = _ask_number("Monthly core labor cost", 45000.0, 0)
    marketing = _ask_number("Monthly marketing cost", 5000.0, 0)
    commission = _ask_number("Delivery commission rate (0-0.5)", 0.18, 0, 0.5)
    platform_fee = _ask_number("Platform fee rate (0-0.5)", 0.06, 0, 0.5)
    investment = _ask_number("Initial investment", 300000.0, 0)

    project = Project(
        name=name,
        city=city,
        area=area,
        business_circle_type=business_type,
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
        platform_fee_rate=platform_fee,
        initial_investment=investment,
    )
    session.project = project
    session.results = None
    session.prediction = None
    _print_validation(project)
    print(f"Project '{name}' created.")


def action_load(session: _Session) -> None:
    files = list_project_files()
    if files:
        print("\nSaved projects:")
        for index, path in enumerate(files, start=1):
            print(f"  {index}. {path.name}")
    else:
        print("\nNo saved projects found in the projects directory.")
    choice = _ask_text("Enter a project number or a JSON file path")
    if choice.isdigit() and files and 1 <= int(choice) <= len(files):
        target = files[int(choice) - 1]
    else:
        target = choice
    session.project = load_project(target)
    session.results = None
    session.prediction = None
    print(f"Loaded project '{session.project.name}'.")
    _print_validation(session.project)


def action_import(session: _Session) -> None:
    path = _ask_text("CSV file path", str(TEMPLATE_CSV))
    try:
        projects, messages = import_projects_from_csv(path)
    except Exception as exc:  # noqa: BLE001 - report any import problem to the user
        print(f"Import failed: {exc}")
        return
    for message in messages:
        print(message)
    print("\nImported stores:")
    for index, project in enumerate(projects, start=1):
        print(f"  {index}. {project.name} ({project.city}, {project.area})")
    if len(projects) == 1:
        chosen = projects[0]
    else:
        index = int(_ask_number("Select the store to open", 1, 1, len(projects)))
        chosen = projects[index - 1]
    session.project = chosen
    session.results = None
    session.prediction = None
    _print_validation(chosen)
    if _ask_text("Save all imported stores as JSON projects? (y/n)", "y").lower().startswith("y"):
        for project in projects:
            saved = save_project(project)
            print(f"Saved {project.name} -> {saved}")


def action_show(session: _Session) -> None:
    if not _require_project(session):
        return
    project = session.project
    assert project is not None
    print(f"\nProject: {project.name}")
    print(f"City / region / district: {project.city} / {project.area} / {project.business_circle_type}")
    print(f"Coordinates: ({project.longitude}, {project.latitude})")
    print("Categories: " + ", ".join(f"{k}={v:.0%}" for k, v in project.categories.items()))
    print(f"Average item price: {project.avg_item_price}")
    print(f"Daily customer exposure: {project.daily_customers}, conversion: {project.conversion_rate:.1%}")
    print(f"Ingredient {project.ingredient_cost_ratio:.1%}, packaging {project.packaging_cost_ratio:.1%}, "
          f"commission {project.commission_rate:.1%}, platform fee {project.platform_fee_rate:.1%}")
    print(f"Rent {project.monthly_rent:,.0f}, labor {project.monthly_labor_cost:,.0f}, "
          f"marketing {project.monthly_marketing_cost:,.0f}, investment {project.initial_investment:,.0f}")
    print(f"Subsidy {project.platform_subsidy_rate:.1%}, elasticity {project.price_elasticity:.2f}, "
          f"category influence {project.category_influence_factor:.2f}")
    print(f"Tiered cost rules: {len(project.tiered_cost_rules)}")
    _print_validation(project)


def action_edit(session: _Session) -> None:
    if not _require_project(session):
        return
    project = session.project
    assert project is not None
    print("\nEditable parameters:")
    for index, (attr, kind, _low, _high) in enumerate(EDITABLE_FIELDS, start=1):
        print(f"  {index:>2}. {attr} = {getattr(project, attr)}")
    choice = _ask_number("Select a parameter number (0 to cancel)", 0, 0, len(EDITABLE_FIELDS))
    if int(choice) == 0:
        return
    attr, kind, low, high = EDITABLE_FIELDS[int(choice) - 1]
    if kind == "text":
        value: Any = _ask_text(attr, str(getattr(project, attr)))
    else:
        value = _ask_number(attr, float(getattr(project, attr)), low, high)
    setattr(project, attr, value)
    project.touch()
    session.results = None
    _print_validation(project)


def action_forecast_vars(session: _Session) -> None:
    if not _require_project(session):
        return
    project = session.project
    assert project is not None
    while True:
        print(
            FORECAST_MENU.format(
                subsidy=project.platform_subsidy_rate,
                elasticity=project.price_elasticity,
                influence=project.category_influence_factor,
                categories=", ".join(f"{k}={v:.0%}" for k, v in project.categories.items()),
                rule_count=len(project.tiered_cost_rules),
            )
        )
        choice = input("Select an option: ").strip()
        if choice == "0":
            break
        if choice == "1":
            project.platform_subsidy_rate = _ask_number("Platform subsidy rate (0-0.5)", project.platform_subsidy_rate, 0, 0.5)
        elif choice == "2":
            project.price_elasticity = _ask_number("Price elasticity coefficient (0-5)", project.price_elasticity, 0, 5)
        elif choice == "3":
            project.category_influence_factor = _ask_number("Category influence factor (0-3)", project.category_influence_factor, 0, 3)
        elif choice == "4":
            project.categories = _ask_categories(project.categories)
        elif choice == "5":
            threshold = _ask_number("Daily order threshold", 50.0, 0)
            discount = _ask_number("Discount rate (0-1)", 0.05, 0, 1)
            cost_item = _ask_text("Cost item (ingredient / delivery)", "ingredient").lower()
            if cost_item not in ("ingredient", "delivery"):
                print("Cost item must be 'ingredient' or 'delivery'.")
                continue
            description = _ask_text("Description", "Volume discount")
            project.tiered_cost_rules.append(
                TieredCostRule(threshold=threshold, discount_rate=discount, description=description, cost_item=cost_item)
            )
            print("Tiered cost rule added.")
        elif choice == "6":
            project.tiered_cost_rules = []
            print("Tiered cost rules cleared.")
        else:
            print("Unknown option.")
            continue
        project.touch()
        session.results = None
        _print_validation(project)


def action_analyze(session: _Session) -> None:
    if not _require_project(session):
        return
    _print_validation(session.project)  # type: ignore[arg-type]
    _run_analysis(session)
    _print_kpis(session.results)  # type: ignore[arg-type]


def action_export(session: _Session) -> None:
    if not _require_project(session):
        return
    if session.results is None:
        _run_analysis(session)
    path = generate_md_report(session.project, session.results)  # type: ignore[arg-type]
    print(f"Feasibility report written to: {path}")


def action_save(session: _Session) -> None:
    if not _require_project(session):
        return
    path = save_project(session.project)  # type: ignore[arg-type]
    print(f"Project saved to: {path}")


HANDLERS: Dict[str, Callable[[_Session], None]] = {
    "1": action_create,
    "2": action_load,
    "3": action_import,
    "4": action_show,
    "5": action_edit,
    "6": action_forecast_vars,
    "7": action_analyze,
    "8": action_export,
    "9": action_save,
}


def main() -> int:
    """Run the interactive command-line loop. Returns the process exit code."""
    session = _Session()
    print("Satellite Store Business Planning and Forecasting System")
    print(f"Industry benchmarks: gross margin {BENCHMARKS['gross_profit_margin']:.0%}, "
          f"payback {BENCHMARKS['payback_period_months']:.0f} months")
    while True:
        print(MENU)
        try:
            choice = input("Select an option: ").strip()
            if choice == "0":
                print("Goodbye.")
                return 0
            handler = HANDLERS.get(choice)
            if handler is None:
                print("Unknown option, please try again.")
                continue
            handler(session)
        except (EOFError, KeyboardInterrupt):
            print()
            print("Goodbye.")
            return 0
        except Exception as exc:  # noqa: BLE001 - keep the interactive session alive
            print(f"Error: {exc}")
