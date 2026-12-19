"""Interactive command-line interface for the store forecasting tool."""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Dict, List, Optional

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.benchmarks import list_benchmarks
from ..core.data_import import TEMPLATE_PATH, import_projects_from_csv
from ..core.project_models import DEFAULT_OPTIONAL_VALUES, FIELD_RANGES, Project
from ..core.project_store import PROJECTS_DIR, list_project_files, load_project, save_project
from .report_generator import EVALUATION_DIR, generate_md_report

LABELS: Dict[str, str] = {
    "longitude": "Longitude",
    "latitude": "Latitude",
    "avg_item_price": "Average item price (CNY)",
    "daily_customers": "Daily customer traffic (people/day)",
    "conversion_rate": "In-store conversion rate (0-1)",
    "ingredient_cost_ratio": "Ingredient cost ratio (0-1)",
    "packaging_cost_ratio": "Packaging cost ratio (0-1)",
    "monthly_rent": "Monthly rent (CNY)",
    "monthly_labor_cost": "Monthly labor cost (CNY)",
    "monthly_marketing_cost": "Monthly marketing cost (CNY)",
    "commission_rate": "Platform commission rate (0-1)",
    "platform_fee_rate": "Platform fee rate (0-1)",
    "initial_investment": "Initial investment (CNY)",
    "platform_subsidy_rate": "Platform subsidy rate (0-1)",
    "price_elasticity_coefficient": "Price elasticity coefficient",
    "category_influence_factor": "Category influence factor",
}

PROMPT_ORDER: List[str] = list(FIELD_RANGES.keys())

BUSINESS_TYPE_HINT = (
    "commercial, business, office, residential, school, transport hub, tourist, mixed"
)


class Session:
    """Holds the currently active project and its latest analysis."""

    def __init__(self) -> None:
        self.project: Optional[Project] = None
        self.project_path: Optional[Path] = None
        self.analysis: Optional[Dict] = None


# ---------- input helpers ----------

def _ask_text(label: str, default: Optional[str] = None) -> str:
    while True:
        suffix = f" [{default}]" if default else ""
        raw = input(f"{label}{suffix}: ").strip()
        if not raw and default:
            return default
        if raw:
            return raw
        print("A value is required.")


def _ask_float(label: str, low: float, high: float, default: Optional[float] = None) -> float:
    while True:
        suffix = f" [{default}]" if default is not None else ""
        raw = input(f"{label} ({low} ~ {high}){suffix}: ").strip()
        if raw == "" and default is not None:
            return float(default)
        try:
            value = float(raw)
        except ValueError:
            print("Please enter a number.")
            continue
        if not (low <= value <= high):
            print(f"Value must be between {low} and {high}.")
            continue
        return value


def _ask_int(label: str, low: int, high: int, default: Optional[int] = None) -> int:
    while True:
        suffix = f" [{default}]" if default is not None else ""
        raw = input(f"{label} ({low} ~ {high}){suffix}: ").strip()
        if raw == "" and default is not None:
            return int(default)
        try:
            value = int(raw)
        except ValueError:
            print("Please enter an integer.")
            continue
        if not (low <= value <= high):
            print(f"Value must be between {low} and {high}.")
            continue
        return value


def _ask_categories() -> Dict[str, float]:
    count = _ask_int("Number of product categories", 1, 20, 3)
    categories: Dict[str, float] = {}
    for i in range(count):
        name = _ask_text(f"Category {i + 1} name")
        ratio = _ask_float(f"Category '{name}' proportion", 0.0, 1.0)
        categories[name] = ratio
    total = sum(categories.values())
    if total > 0 and abs(total - 1.0) > 0.01:
        print(f"Note: proportions sum to {total:.3f}; they will be normalized.")
    return categories


def _print_warnings(project: Project) -> bool:
    """Validate and print messages. Returns True when the project is valid."""
    try:
        warnings = project.validate()
    except ValueError as exc:
        print(f"[Error] {exc}")
        return False
    for message in warnings:
        print(f"[Warning] {message}")
    print("Validation passed.")
    return True


def _print_kpis(results: Dict) -> None:
    print("\n=== Key Performance Indicators ===")
    print(f"Average daily orders      : {results['predicted_daily_orders']:,.1f}")
    print(f"List item price (CNY)     : {results['avg_item_price']:,.2f}")
    print(f"Customer unit price (CNY) : {results['customer_unit_price']:,.2f}")
    print(f"Gross profit margin       : {results['gross_profit_margin']:.1%}")
    print(f"Monthly net profit (CNY)  : {results['net_profit']:,.2f}")
    print(f"Payback period (months)   : {results['payback_period_months']:.1f}")
    print(f"Break-even daily orders   : {results['break_even_daily_orders']:,.1f}")


def _print_analysis(project: Project, results: Dict) -> None:
    _print_kpis(results)
    print("\n=== Sensitivity Ranking ===")
    for rank, (factor, score) in enumerate(results.get("sensitivity_analysis", []), start=1):
        print(f"{rank:>2}. {factor:<30} {score:.4f}")
    print("\n=== Suggestions ===")
    for idx, text in enumerate(results.get("suggestions", []), start=1):
        print(f"{idx}. {text}")


def _run_analysis(session: Session) -> Optional[Dict]:
    if session.project is None:
        print("No active project. Create, load or import a project first.")
        return None
    if not _print_warnings(session.project):
        print("Fix the errors before running the analysis.")
        return None
    predictions = predict_daily_orders(session.project)
    results = analyze_costs_and_profits(session.project, predictions)
    results.update(perform_sensitivity_analysis(session.project, results))
    session.analysis = results
    _print_analysis(session.project, results)
    return results


# ---------- actions ----------

def create_project_interactively() -> Project:
    print("\n--- Create new project ---")
    name = _ask_text("Project name")
    city = _ask_text("City")
    area = _ask_text("Region / area")
    print(f"Business district type options: {BUSINESS_TYPE_HINT}")
    business_type = _ask_text("Business district type")

    values: Dict[str, float] = {}
    for field_name in PROMPT_ORDER:
        low, high = FIELD_RANGES[field_name]
        default = DEFAULT_OPTIONAL_VALUES.get(field_name)
        values[field_name] = _ask_float(LABELS[field_name], low, high, default)

    print("Enter the category composition (proportions should sum to 1).")
    categories = _ask_categories()

    return Project(
        name=name,
        city=city,
        area=area,
        business_circle_type=business_type,
        categories=categories,
        **values,
    )


def adjust_parameters(session: Session) -> None:
    if session.project is None:
        print("No active project.")
        return
    print("\n--- Adjust parameters ---")
    for idx, field_name in enumerate(PROMPT_ORDER, start=1):
        current = getattr(session.project, field_name)
        print(f"{idx:>2}. {LABELS[field_name]} = {current}")
    print(f"{len(PROMPT_ORDER) + 1:>2}. Category influence / composition")
    print(" 0. Back")
    choice = _ask_int("Select parameter", 0, len(PROMPT_ORDER) + 1, 0)
    if choice == 0:
        return
    if choice == len(PROMPT_ORDER) + 1:
        session.project.categories = _ask_categories()
    else:
        field_name = PROMPT_ORDER[choice - 1]
        low, high = FIELD_RANGES[field_name]
        new_value = _ask_float(LABELS[field_name], low, high, float(getattr(session.project, field_name)))
        setattr(session.project, field_name, new_value)
    _print_warnings(session.project)
    session.analysis = None


def load_project_action(session: Session) -> None:
    files = list_project_files()
    if files:
        print(f"Saved projects in {PROJECTS_DIR}:")
        for idx, path in enumerate(files, start=1):
            print(f"  {idx}. {path.name}")
    raw = _ask_text("Project file name or path")
    try:
        session.project = load_project(raw)
    except (FileNotFoundError, ValueError, KeyError) as exc:
        print(f"Failed to load project: {exc}")
        return
    session.project_path = None
    session.analysis = None
    print(f"Loaded project '{session.project.name}'.")
    _print_warnings(session.project)


def save_project_action(session: Session) -> None:
    if session.project is None:
        print("No active project to save.")
        return
    raw = input("Save file name (blank = default name in src/data/projects/): ").strip()
    try:
        path = save_project(session.project, raw or None)
    except (OSError, ValueError) as exc:
        print(f"Save failed: {exc}")
        return
    session.project_path = path
    print(f"Project saved to {path}")


def import_csv_action(session: Session) -> None:
    raw = input(f"CSV path [{TEMPLATE_PATH}]: ").strip()
    path = Path(raw) if raw else TEMPLATE_PATH
    try:
        projects = import_projects_from_csv(path)
    except (FileNotFoundError, ValueError) as exc:
        print(f"Import failed: {exc}")
        return
    if not projects:
        print("No records found in the CSV file.")
        return
    print(f"Imported {len(projects)} record(s) from {path}.")
    if len(projects) == 1:
        chosen = projects[0]
    else:
        for idx, project in enumerate(projects, start=1):
            print(f"  {idx}. {project.name} ({project.city}, {project.area})")
        index = _ask_int("Select record to activate", 1, len(projects), 1)
        chosen = projects[index - 1]
    session.project = chosen
    session.project_path = None
    session.analysis = None
    print(f"Active project: '{chosen.name}'.")
    _print_warnings(chosen)


def export_report_action(session: Session) -> None:
    if session.project is None:
        print("No active project.")
        return
    if not _print_warnings(session.project):
        print("Fix the errors before exporting.")
        return
    try:
        path = generate_md_report(session.project, session.analysis or _analysis_for(session.project))
    except (OSError, ValueError) as exc:
        print(f"Export failed: {exc}")
        return
    print(f"Feasibility report written to: {path}")
    print(f"Break-even chart written to : {EVALUATION_DIR / (session.project.name + '_break_even_chart.png')}")


def _analysis_for(project: Project) -> Dict:
    predictions = predict_daily_orders(project)
    return analyze_costs_and_profits(project, predictions)


def show_project(session: Session) -> None:
    if session.project is None:
        print("No active project.")
        return
    print(f"\n--- Project: {session.project.name} ---")
    for key, value in session.project.to_dict().items():
        print(f"{key:<32}: {value}")


def show_benchmarks() -> None:
    print("\n--- Industry benchmarks ---")
    for bench in list_benchmarks():
        print(f"{bench.metric_name:<24} typical {bench.value:<8} range {bench.min_value} ~ {bench.max_value}")


MENU = """
==== Satellite Store Business Planning & Forecasting ====
 1. Create new project
 2. Load project
 3. Save project
 4. Import projects from CSV (template: src/data/template.csv)
 5. Show active project
 6. Adjust parameters
 7. Run forecast and cost analysis
 8. Export feasibility report (Markdown)
 9. Show industry benchmarks
 0. Exit
"""


def main(argv: Optional[List[str]] = None) -> int:
    session = Session()
    print("Satellite Store Business Planning and Forecasting System")
    while True:
        print(MENU)
        choice = input("Select an option: ").strip()
        try:
            if choice == "1":
                session.project = create_project_interactively()
                session.project_path = None
                session.analysis = None
                _print_warnings(session.project)
            elif choice == "2":
                load_project_action(session)
            elif choice == "3":
                save_project_action(session)
            elif choice == "4":
                import_csv_action(session)
            elif choice == "5":
                show_project(session)
            elif choice == "6":
                adjust_parameters(session)
            elif choice == "7":
                _run_analysis(session)
            elif choice == "8":
                export_report_action(session)
            elif choice == "9":
                show_benchmarks()
            elif choice == "0":
                print("Goodbye.")
                return 0
            else:
                print("Unknown option.")
        except (KeyboardInterrupt, EOFError):
            print("\nExiting.")
            return 0
        except Exception as exc:  # keep the interactive session alive on unexpected errors
            print(f"Unexpected error: {exc}")


if __name__ == "__main__":
    sys.exit(main())
