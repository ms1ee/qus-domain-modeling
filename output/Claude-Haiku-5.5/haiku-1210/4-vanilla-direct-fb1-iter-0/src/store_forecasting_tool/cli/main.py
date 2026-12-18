"""Interactive command-line interface for the forecasting tool."""

from __future__ import annotations

from typing import Callable, Dict, List, Optional, Tuple

from ..analysis.cost_analyzer import (
    MAX_BREAK_EVEN_DAILY_ORDERS,
    MAX_PAYBACK_MONTHS,
    SENSITIVITY_LABELS,
    analyze_costs_and_profits,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import predict_daily_orders
from ..core.csv_importer import import_projects_from_csv
from ..core.project_models import TEMPLATE_CSV_PATH, Project
from ..core.project_storage import list_projects, load_project, save_project
from ..core.validators import BUSINESS_CIRCLE_TYPES, benchmark_comparison, validate_project
from .report_generator import EVALUATION_DIR, generate_md_report

MENU = """
==== Satellite Store Business Planning & Forecasting ====
 1. Create new project
 2. Load project
 3. Save current project
 4. Adjust parameters
 5. Run forecast & cost analysis
 6. Import projects from CSV
 7. Export feasibility report (Markdown)
 8. List saved projects
 0. Exit
"""

EDITABLE_PARAMETERS: List[Tuple[str, str, bool]] = [
    ("Platform subsidy rate (%)", "platform_subsidy_rate", True),
    ("Price elasticity coefficient", "price_elasticity", False),
    ("Category influence factor", "category_influence_factor", False),
    ("Average item price (CNY)", "avg_item_price", False),
    ("Daily customer flow", "daily_customers", False),
    ("In-store conversion rate (%)", "conversion_rate", True),
    ("Ingredient cost ratio (%)", "ingredient_cost_ratio", True),
    ("Packaging cost ratio (%)", "packaging_cost_ratio", True),
    ("Commission rate (%)", "commission_rate", True),
    ("Platform fee rate (%)", "platform_fee_rate", True),
    ("Monthly rent (CNY)", "monthly_rent", False),
    ("Monthly labor cost (CNY)", "monthly_labor_cost", False),
    ("Monthly marketing cost (CNY)", "monthly_marketing_cost", False),
    ("Initial investment (CNY)", "initial_investment", False),
]


class Session:
    """Holds the current project and the latest analysis results."""

    def __init__(self) -> None:
        self.project: Optional[Project] = None
        self.results: Optional[Dict] = None


def _input(prompt: str) -> str:
    return input(prompt).strip()


def _ask_text(label: str, default: str = "") -> str:
    suffix = f" [{default}]" if default else ""
    raw = _input(f"{label}{suffix}: ")
    return raw or default


def _ask_number(label: str, default: float = 0.0, percent: bool = False) -> float:
    shown = default * 100.0 if percent else default
    unit = "%" if percent else ""
    while True:
        raw = _input(f"{label} [{shown:g}{unit}]: ")
        if not raw:
            return float(default)
        try:
            value = float(raw.replace(",", "").rstrip("%"))
        except ValueError:
            print("  Please enter a valid number.")
            continue
        return value / 100.0 if percent else value


def _ask_yes_no(label: str, default: bool = False) -> bool:
    hint = "Y/n" if default else "y/N"
    raw = _input(f"{label} ({hint}): ").lower()
    if not raw:
        return default
    return raw in ("y", "yes")


def _parse_categories(text: str) -> Dict[str, float]:
    result: Dict[str, float] = {}
    for part in text.replace(";", ",").split(","):
        if ":" not in part:
            continue
        key, value = part.split(":", 1)
        try:
            number = float(value.strip().rstrip("%"))
        except ValueError:
            continue
        if key.strip() and number > 0:
            result[key.strip()] = number
    return result


def _ensure_project(session: Session) -> bool:
    if session.project is None:
        print("No project loaded. Create (1) or load (2) a project first.")
        return False
    return True


def _run_forecast(project: Project) -> Dict:
    prediction = predict_daily_orders(project)
    results = analyze_costs_and_profits(project, prediction)
    results.update(perform_sensitivity_analysis(project, results))
    return results


def _print_validation(project: Project) -> None:
    errors, warnings = validate_project(project)
    for msg in errors:
        print(f"  [ERROR] {msg}")
    for msg in warnings:
        print(f"  [WARN]  {msg}")
    for msg in benchmark_comparison(project):
        print(f"  [BENCHMARK] {msg}")


def _print_results(project: Project, results: Dict) -> None:
    payback = float(results["payback_period_months"])
    payback_text = "does not pay back" if payback >= MAX_PAYBACK_MONTHS else f"{payback:.1f} months"
    be = float(results["break_even_daily_orders"])
    be_text = "not reachable" if be >= MAX_BREAK_EVEN_DAILY_ORDERS else f"{be:.1f} orders/day"
    print("\n---- Key performance indicators ----")
    print(f"Average daily orders      : {results['predicted_daily_orders']:,.1f}")
    print(f"Customer unit price       : {results['avg_item_price']:,.2f} CNY (list {results['list_price']:,.2f})")
    print(f"Gross profit margin       : {results['gross_profit_margin']:.1f}%")
    print(f"Monthly revenue           : {results['monthly_revenue']:,.0f} CNY")
    print(f"Monthly net profit        : {results['net_profit']:,.0f} CNY")
    print(f"Payback period            : {payback_text}")
    print(f"Break-even                : {be_text}")
    print("\n---- Sensitivity ranking (+10% change, monthly net profit impact) ----")
    for rank, (name, impact) in enumerate(results.get("sensitivity_analysis", []), start=1):
        print(f"{rank}. {SENSITIVITY_LABELS.get(name, name):<28} {impact:>14,.0f} CNY")
    print("\n---- Optimization suggestions ----")
    for idx, text in enumerate(results.get("suggestions", []), start=1):
        print(f"{idx}. {text}")


def create_project(session: Session) -> None:
    print("\n-- New project --")
    name = _ask_text("Project name")
    while not name:
        name = _ask_text("Project name (required)")
    city = _ask_text("City")
    area = _ask_text("Region / area")
    print("Business district types:", ", ".join(BUSINESS_CIRCLE_TYPES))
    btype = _ask_text("Business district type", "other")
    longitude = _ask_number("Longitude", 0.0)
    latitude = _ask_number("Latitude", 0.0)
    categories = _parse_categories(_ask_text("Category mix (e.g. Main Dish:50,Drink:30,Snack:20)", "Main Dish:100"))
    avg_price = _ask_number("Average item price (CNY)", 30.0)
    daily_customers = _ask_number("Daily customer flow nearby", 300.0)
    conversion = _ask_number("In-store conversion rate (%)", 0.35, percent=True)
    ingredient = _ask_number("Ingredient cost ratio (%)", 0.30, percent=True)
    packaging = _ask_number("Packaging cost ratio (%)", 0.04, percent=True)
    rent = _ask_number("Monthly rent (CNY)", 20000.0)
    labor = _ask_number("Monthly labor cost (CNY)", 25000.0)
    marketing = _ask_number("Monthly marketing cost (CNY)", 3000.0)
    commission = _ask_number("Commission rate (%)", 0.02, percent=True)
    platform_fee = _ask_number("Platform fee rate (%)", 0.06, percent=True)
    investment = _ask_number("Initial investment (CNY)", 300000.0)

    project = Project(
        name=name,
        city=city,
        area=area,
        business_circle_type=btype,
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
    session.project = project
    session.results = None
    print("\nValidation:")
    _print_validation(project)
    if _ask_yes_no("Save this project now?", True):
        print(f"Saved to {save_project(project)}")


def load_saved_project(session: Session) -> None:
    names = list_projects()
    if names:
        print("Saved projects:", ", ".join(names))
    name = _ask_text("Project name or JSON path")
    if not name:
        return
    session.project = load_project(name)
    session.results = None
    print(f"Loaded project '{session.project.name}'.")


def save_current_project(session: Session) -> None:
    if not _ensure_project(session):
        return
    path = save_project(session.project)
    print(f"Saved to {path}")


def adjust_parameters(session: Session) -> None:
    if not _ensure_project(session):
        return
    project = session.project
    print("\n-- Adjust parameters --")
    for idx, (label, attr, percent) in enumerate(EDITABLE_PARAMETERS, start=1):
        current = getattr(project, attr)
        shown = current * 100 if percent else current
        print(f"{idx:>2}. {label:<32} current: {shown:g}")
    raw = _input("Select parameter number (Enter to cancel): ")
    if not raw:
        return
    try:
        choice = int(raw)
        label, attr, percent = EDITABLE_PARAMETERS[choice - 1]
    except (ValueError, IndexError):
        print("Invalid selection.")
        return
    value = _ask_number(label, float(getattr(project, attr)), percent=percent)
    setattr(project, attr, value)
    session.results = None
    print(f"{attr} set to {value:g}")


def run_analysis(session: Session) -> None:
    if not _ensure_project(session):
        return
    errors, _ = validate_project(session.project)
    if errors:
        print("Please fix the following input errors before analysis:")
        for msg in errors:
            print(f"  [ERROR] {msg}")
        return
    session.results = _run_forecast(session.project)
    _print_results(session.project, session.results)


def import_csv(session: Session) -> None:
    raw_path = _ask_text("CSV path", str(TEMPLATE_CSV_PATH))
    try:
        projects = import_projects_from_csv(raw_path)
    except (OSError, ValueError) as exc:
        print(f"Import failed: {exc}")
        return
    if not projects:
        print("No project records found.")
        return

    print(f"\n{'Project':<22}{'Daily orders':>14}{'Gross margin':>14}{'Net profit/mo':>16}{'Payback (mo)':>14}")
    summaries: List[Tuple[Project, Dict]] = []
    for project in projects:
        results = analyze_costs_and_profits(project, predict_daily_orders(project))
        summaries.append((project, results))
        payback = results["payback_period_months"]
        payback_text = ">999" if payback >= MAX_PAYBACK_MONTHS else f"{payback:.1f}"
        print(
            f"{project.name[:21]:<22}{results['predicted_daily_orders']:>14,.1f}"
            f"{results['gross_profit_margin']:>13.1f}%{results['net_profit']:>16,.0f}{payback_text:>14}"
        )

    if _ask_yes_no(f"Save {len(projects)} imported project(s) to the projects folder?", True):
        for project in projects:
            save_project(project)
        print("Projects saved.")

    raw_idx = _input("Select a project number to make current (Enter to skip): ")
    if raw_idx:
        try:
            chosen = projects[int(raw_idx) - 1]
        except (ValueError, IndexError):
            print("Invalid selection.")
            return
        session.project = chosen
        session.results = None
        print(f"Current project: {chosen.name}")


def export_report(session: Session) -> None:
    if not _ensure_project(session):
        return
    errors, _ = validate_project(session.project)
    if errors:
        print("Cannot export: fix input errors first.")
        for msg in errors:
            print(f"  [ERROR] {msg}")
        return
    if session.results is None:
        session.results = _run_forecast(session.project)
    path = generate_md_report(session.project, session.results)
    print(f"Feasibility report written to: {path}")
    print(f"Charts directory: {EVALUATION_DIR}")


def show_saved_projects(session: Session) -> None:
    names = list_projects()
    if not names:
        print("No saved projects.")
        return
    for name in names:
        print(f" - {name}")


ACTIONS: Dict[str, Callable[[Session], None]] = {
    "1": create_project,
    "2": load_saved_project,
    "3": save_current_project,
    "4": adjust_parameters,
    "5": run_analysis,
    "6": import_csv,
    "7": export_report,
    "8": show_saved_projects,
}


def main(argv: Optional[List[str]] = None) -> int:
    session = Session()
    try:
        while True:
            print(MENU)
            if session.project is not None:
                print(f"Current project: {session.project.name}")
            choice = _input("Select option: ")
            if choice == "0":
                print("Goodbye.")
                return 0
            action = ACTIONS.get(choice)
            if action is None:
                print("Unknown option.")
                continue
            try:
                action(session)
            except (ValueError, KeyError, FileNotFoundError, OSError) as exc:
                print(f"Error: {exc}")
    except (EOFError, KeyboardInterrupt):
        print("\nExiting.")
        return 0
