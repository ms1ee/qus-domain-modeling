"""Interactive command-line entry point.

Run from the task root with:
    python -m src.store_forecasting_tool.cli.main
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core import storage
from ..core.csv_importer import import_projects_from_csv
from ..core.project_models import TIER_TARGETS, Project, TieredCostRule
from ..core.validation import BENCHMARKS, benchmark_status, consistency_warnings
from .report_generator import generate_md_report

MENU = """
==== Satellite Store Business Planning and Forecasting ====
 1. Create a new project
 2. Load a project (JSON)
 3. Save current project
 4. Import projects from CSV
 5. Adjust simulation parameters
 6. Run forecast and cost analysis
 7. Export feasibility report (Markdown)
 0. Exit
"""


class Session:
    """Holds the currently active project and its latest analysis."""

    def __init__(self) -> None:
        self.project: Optional[Project] = None
        self.analysis: Optional[Dict[str, Any]] = None


# ---------------------------------------------------------------------- #
# Input helpers
# ---------------------------------------------------------------------- #
def _ask(prompt: str, default: Any = None, cast: type = str) -> Any:
    suffix = f" [{default}]" if default is not None else ""
    while True:
        raw = input(f"{prompt}{suffix}: ").strip()
        if raw == "":
            if default is not None:
                return default
            print("A value is required.")
            continue
        try:
            return cast(raw)
        except ValueError:
            print(f"Invalid value for {cast.__name__}, please try again.")


def _ask_yes_no(prompt: str, default: bool = False) -> bool:
    hint = "Y/n" if default else "y/N"
    raw = input(f"{prompt} ({hint}): ").strip().lower()
    if raw == "":
        return default
    return raw in ("y", "yes")


def _parse_category_text(text: str) -> Dict[str, float]:
    categories: Dict[str, float] = {}
    for part in text.split(","):
        part = part.strip()
        if not part:
            continue
        if ":" not in part:
            raise ValueError(f"invalid entry '{part}', use name:ratio")
        name, ratio = part.rsplit(":", 1)
        categories[name.strip()] = float(ratio)
    if not categories:
        raise ValueError("at least one category is required")
    return categories


# ---------------------------------------------------------------------- #
# Actions
# ---------------------------------------------------------------------- #
def _create_project_interactive() -> Optional[Project]:
    print("Enter project information (press Enter to accept the default in brackets).")
    print("Categories format: Name:ratio,Name:ratio  (ratios must sum to 1)")
    while True:
        try:
            categories_text = _ask("Category composition", "Main dishes:0.5,Drinks:0.2,Snacks:0.3")
            project = Project(
                name=_ask("Store name", "Demo Store"),
                city=_ask("City", "Shanghai"),
                area=_ask("Region (area)", "Pudong"),
                business_circle_type=_ask("Business district type", "commercial"),
                longitude=_ask("Longitude", 121.47, float),
                latitude=_ask("Latitude", 31.23, float),
                categories=_parse_category_text(categories_text),
                avg_item_price=_ask("Average item price (CNY)", 45.0, float),
                daily_customers=_ask("Daily customer flow (exposed passers-by)", 800.0, float),
                conversion_rate=_ask("Order conversion rate (0-1)", 0.75, float),
                ingredient_cost_ratio=_ask("Ingredient cost ratio (0-1)", 0.30, float),
                packaging_cost_ratio=_ask("Packaging cost ratio (0-1)", 0.04, float),
                monthly_rent=_ask("Monthly rent (CNY)", 40000.0, float),
                monthly_labor_cost=_ask("Monthly core personnel salary (CNY)", 60000.0, float),
                monthly_marketing_cost=_ask("Monthly marketing cost (CNY)", 5000.0, float),
                commission_rate=_ask("Delivery commission rate (0-1)", 0.03, float),
                platform_fee_rate=_ask("Platform fee rate (0-1)", 0.06, float),
                initial_investment=_ask("Initial investment (CNY)", 600000.0, float),
                operating_days=_ask("Operating days per month", 30, int),
                subsidy_rate=_ask("Platform subsidy rate (0-1)", 0.05, float),
                price_elasticity=_ask("Price elasticity coefficient", 1.5, float),
                category_influence_factor=_ask("Category influence factor", 1.0, float),
            )
            break
        except ValueError as exc:
            print(f"Invalid input: {exc}. Please re-enter the project information.")

    if _ask_yes_no("Add a tiered cost rule (e.g. bulk ingredient discount)?"):
        _add_tier_rule(project)

    for warning in consistency_warnings(project):
        print(f"WARNING: {warning}")
    return project


def _add_tier_rule(project: Project) -> None:
    try:
        rule = TieredCostRule(
            threshold_value=_ask("Monthly revenue threshold (CNY)", 300000.0, float),
            discount_rate=_ask("Discount rate (0-1)", 0.05, float),
            target=_ask(f"Cost target ({', '.join(TIER_TARGETS)})", "ingredient"),
            description=_ask("Description", "Bulk purchasing discount"),
        )
        project.tiered_cost_rules.append(rule)
        print("Tiered cost rule added.")
    except ValueError as exc:
        print(f"Rule not added: {exc}")


def _load_project_interactive() -> Optional[Project]:
    files = storage.list_project_files()
    if files:
        print("Available project files:")
        for index, path in enumerate(files, start=1):
            print(f"  {index}. {path.name}")
    else:
        print(f"No project files found in {storage.PROJECTS_DIR}.")
    raw = input("Enter a number or a full file path (blank to cancel): ").strip()
    if not raw:
        return None
    path = files[int(raw) - 1] if raw.isdigit() and 0 < int(raw) <= len(files) else Path(raw)
    try:
        return storage.load_project(path)
    except (OSError, ValueError, KeyError) as exc:
        print(f"Failed to load project: {exc}")
        return None


def _import_csv_interactive() -> List[Project]:
    raw = input(f"CSV file path [{storage.TEMPLATE_PATH}]: ").strip()
    path = Path(raw) if raw else storage.TEMPLATE_PATH
    try:
        projects, errors = import_projects_from_csv(path)
    except (OSError, ValueError) as exc:
        print(f"Import failed: {exc}")
        return []
    print(f"Imported {len(projects)} project(s).")
    for error in errors:
        print(f"  skipped - {error}")
    return projects


def _adjust_parameters(project: Project) -> None:
    print("Current simulation parameters:")
    print(f"  Platform subsidy rate: {project.subsidy_rate:.2%}")
    print(f"  Price elasticity: {project.price_elasticity}")
    print(f"  Category influence factor: {project.category_influence_factor}")
    print(f"  Operating days per month: {project.operating_days}")
    previous = (
        project.subsidy_rate,
        project.price_elasticity,
        project.category_influence_factor,
        project.operating_days,
    )
    try:
        project.subsidy_rate = _ask("Platform subsidy rate (0-1)", project.subsidy_rate, float)
        project.price_elasticity = _ask("Price elasticity coefficient", project.price_elasticity, float)
        project.category_influence_factor = _ask(
            "Category influence factor", project.category_influence_factor, float
        )
        project.operating_days = _ask("Operating days per month", project.operating_days, int)
        project.validate()
        print("Parameters updated.")
    except ValueError as exc:
        (project.subsidy_rate, project.price_elasticity,
         project.category_influence_factor, project.operating_days) = previous
        print(f"Parameters not updated: {exc}")


def _run_analysis(project: Project) -> Dict[str, Any]:
    prediction = predict_daily_orders(project)
    results = analyze_costs_and_profits(project, prediction)
    results.update(perform_sensitivity_analysis(project, results))
    results["demand_curves"] = prediction["demand_curves"]
    results["exposure_rate"] = prediction["exposure_rate"]
    results["in_store_conversion_rate"] = prediction["in_store_conversion_rate"]
    results["order_conversion_rate"] = prediction["order_conversion_rate"]
    return results


def _print_analysis(project: Project, results: Dict[str, Any]) -> None:
    gross = results["gross_profit_margin"]
    payback = results["payback_period_months"]
    payback_text = "never pays back" if payback == float("inf") else f"{payback:.1f} months"
    be = results["break_even_daily_orders"]
    be_text = "not reachable" if be == float("inf") else f"{be:.1f} orders/day"

    print(f"\n--- Key performance indicators: {project.name} ---")
    print(f"Average daily orders : {results['predicted_daily_orders']:.1f}")
    print(f"Customer unit price  : {results['avg_item_price']:.2f} CNY (after subsidy)")
    print(f"Gross profit margin  : {gross:.1f}% ({benchmark_status('gross_profit_margin', gross)})")
    print(f"Net profit           : {results['net_profit']:,.2f} CNY/month")
    print(f"Payback period       : {payback_text}")
    print(f"Break-even           : {be_text}")

    print("\n--- Demand fluctuation curves (daily orders) ---")
    for period, values in results["demand_curves"].items():
        print(f"{period:>8}: {', '.join(f'{v:.1f}' for v in values)}")

    print("\n--- Sensitivity ranking (net profit impact of a 10% change) ---")
    for rank, (factor, impact) in enumerate(results["sensitivity_analysis"], start=1):
        print(f"{rank:>2}. {factor:<26} {impact:,.2f}")

    print("\n--- Improvement suggestions ---")
    for index, suggestion in enumerate(results["suggestions"], start=1):
        print(f"{index}. {suggestion}")


def _run_analysis_action(session: Session) -> None:
    if session.project is None:
        print("No active project. Create, load or import a project first.")
        return
    session.analysis = _run_analysis(session.project)
    _print_analysis(session.project, session.analysis)


def _export_report_action(session: Session) -> None:
    if session.project is None:
        print("No active project. Create, load or import a project first.")
        return
    if session.analysis is None:
        session.analysis = _run_analysis(session.project)
    report_path = generate_md_report(session.project, session.analysis)
    print(f"Feasibility report written to: {report_path}")
    print(f"Break-even chart written to: {storage.SRC_DIR.parent / 'evaluation'}")


def _save_action(session: Session) -> None:
    if session.project is None:
        print("No active project to save.")
        return
    path = storage.save_project(session.project)
    print(f"Project saved to: {path}")


def _choose_imported_project(projects: List[Project]) -> Optional[Project]:
    if not projects:
        return None
    if len(projects) == 1:
        return projects[0]
    for index, project in enumerate(projects, start=1):
        print(f"  {index}. {project.name} ({project.city}, {project.area})")
    raw = input("Select the project to activate (blank for the first): ").strip()
    if raw.isdigit() and 0 < int(raw) <= len(projects):
        return projects[int(raw) - 1]
    return projects[0]


# ---------------------------------------------------------------------- #
# Main loop
# ---------------------------------------------------------------------- #
def main() -> int:
    session = Session()
    while True:
        print(MENU)
        if session.project is not None:
            print(f"Active project: {session.project.name}")
        choice = input("Select an option: ").strip()

        if choice == "1":
            project = _create_project_interactive()
            if project is not None:
                session.project = project
                session.analysis = None
                if _ask_yes_no("Save this project to the projects directory?", default=True):
                    print(f"Saved to: {storage.save_project(project)}")
        elif choice == "2":
            project = _load_project_interactive()
            if project is not None:
                session.project = project
                session.analysis = None
                print(f"Loaded project '{project.name}'.")
        elif choice == "3":
            _save_action(session)
        elif choice == "4":
            projects = _import_csv_interactive()
            selected = _choose_imported_project(projects)
            if selected is not None:
                session.project = selected
                session.analysis = None
                print(f"Active project set to '{selected.name}'.")
        elif choice == "5":
            if session.project is None:
                print("No active project.")
            else:
                _adjust_parameters(session.project)
                session.analysis = None
        elif choice == "6":
            _run_analysis_action(session)
        elif choice == "7":
            _export_report_action(session)
        elif choice == "0":
            print("Goodbye.")
            return 0
        else:
            print("Unknown option, please try again.")


if __name__ == "__main__":
    raise SystemExit(main())
