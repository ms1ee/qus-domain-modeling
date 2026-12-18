"""Interactive command-line interface for the store planning system."""

from __future__ import annotations

import math

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.csv_importer import DEFAULT_TEMPLATE_PATH, import_projects_from_csv
from ..core.project_models import (
    DEFAULT_CATEGORY_INFLUENCE_FACTOR,
    DEFAULT_PRICE_ELASTICITY,
    DEFAULT_SUBSIDY_RATE,
    Project,
    parse_category_text,
)
from ..core.project_store import list_project_files, load_project, save_project
from ..core.validation import benchmark_table, validate_project
from .report_generator import generate_md_report

BUSINESS_CIRCLE_TYPES = ("commercial", "office", "residential", "university", "tourist", "transport", "mixed")

MENU = """
==== Satellite Store Business Planning & Forecasting ====
 1. Create a new project
 2. Load a project file
 3. Save the current project
 4. Import projects from CSV (template: src/data/template.csv)
 5. Adjust operating variables (subsidy, elasticity, category factor, categories)
 6. Validate the current project
 7. Show forecast, KPIs, break-even and suggestions
 8. Export feasibility report (Markdown)
 9. List stored project files
 0. Exit
"""


class Session:
    """Holds the currently selected project."""

    def __init__(self) -> None:
        self.current: Project | None = None


def _ask(prompt: str, default: object = None) -> str:
    suffix = f" [{default}]" if default not in (None, "") else ""
    try:
        raw = input(f"{prompt}{suffix}: ").strip()
    except EOFError:
        raise SystemExit("\nInput closed. Exiting.")
    if not raw and default is not None:
        return str(default)
    return raw


def _ask_required(prompt: str) -> str:
    while True:
        value = _ask(prompt)
        if value:
            return value
        print("  A value is required.")


def _ask_number(prompt: str, low: float, high: float, default: object = None) -> float:
    while True:
        raw = _ask(prompt, default)
        try:
            value = float(raw)
        except ValueError:
            print("  Please enter a number.")
            continue
        if not math.isfinite(value) or not low <= value <= high:
            print(f"  Value must be between {low} and {high}.")
            continue
        return value


def _ask_categories() -> dict[str, float]:
    print("  Enter category proportions as name:ratio, e.g. Rice:0.4,Noodles:0.3,Drinks:0.3")
    while True:
        raw = _ask("Categories")
        try:
            categories = parse_category_text(raw)
        except ValueError as exc:
            print(f"  {exc}")
            continue
        if not categories:
            print("  At least one category is required.")
            continue
        total = sum(categories.values())
        if abs(total - 1.0) > 0.01:
            print(f"  Proportions sum to {total:.3f}; they must sum to 1.00.")
            continue
        return categories


def _require_project(session: Session) -> Project | None:
    if session.current is None:
        print("No project is loaded. Create, load or import a project first.")
        return None
    return session.current


def _create_project() -> Project:
    print("\n== New project ==")
    kwargs = dict(
        name=_ask_required("Store / project name"),
        city=_ask_required("City"),
        area=_ask("Region / area", "Central"),
        business_circle_type=_ask(
            f"Business district type ({', '.join(BUSINESS_CIRCLE_TYPES)})", "commercial"
        ),
        longitude=_ask_number("Longitude (-180 to 180)", -180, 180, 0.0),
        latitude=_ask_number("Latitude (-90 to 90)", -90, 90, 0.0),
        categories=_ask_categories(),
        avg_item_price=_ask_number("Average item price (CNY, 1-500)", 1, 500),
        daily_customers=_ask_number("Expected daily customers (1-10000)", 1, 10000),
        conversion_rate=_ask_number("In-store conversion rate (0-1, benchmark ~0.30)", 0, 1, 0.30),
        ingredient_cost_ratio=_ask_number("Ingredient cost ratio (0-1, benchmark ~0.30)", 0, 1, 0.30),
        packaging_cost_ratio=_ask_number("Packaging cost ratio (0-0.5, benchmark ~0.04)", 0, 0.5, 0.04),
        monthly_rent=_ask_number("Monthly rent (CNY)", 0, 1_000_000, 15000),
        monthly_labor_cost=_ask_number("Monthly core labor cost (CNY)", 0, 1_000_000, 30000),
        monthly_marketing_cost=_ask_number("Monthly marketing cost (CNY)", 0, 1_000_000, 3000),
        commission_rate=_ask_number("Platform commission rate (0-0.5, benchmark ~0.10)", 0, 0.5, 0.10),
        platform_fee_rate=_ask_number("Platform fee rate (0-0.3, benchmark ~0.06)", 0, 0.3, 0.06),
        initial_investment=_ask_number("Initial investment (CNY)", 0, 10_000_000, 300000),
        subsidy_rate=_ask_number("Platform subsidy rate (0-0.5)", 0, 0.5, DEFAULT_SUBSIDY_RATE),
        price_elasticity=_ask_number("Price elasticity coefficient (0-5)", 0, 5, DEFAULT_PRICE_ELASTICITY),
        category_influence_factor=_ask_number(
            "Category influence factor (0.1-3)", 0.1, 3.0, DEFAULT_CATEGORY_INFLUENCE_FACTOR
        ),
    )
    return Project(**kwargs)  # type: ignore[arg-type]


def _print_validation(project: Project) -> None:
    errors, warnings = validate_project(project)
    if not errors and not warnings:
        print("Validation passed with no issues.")
    for message in errors:
        print(f"  [ERROR] {message}")
    for message in warnings:
        print(f"  [WARNING] {message}")


def _analyze(project: Project) -> tuple[dict, dict]:
    prediction = predict_daily_orders(project)
    results = analyze_costs_and_profits(project, prediction)
    return prediction, results


def _fmt_payback(months: float) -> str:
    if not math.isfinite(months):
        return "not reached"
    return f"{months:.1f} months"


def _show_analysis(project: Project) -> None:
    errors, _ = validate_project(project)
    if errors:
        print("Project has validation errors; fix them before analysis:")
        for message in errors:
            print(f"  [ERROR] {message}")
        return
    prediction, results = _analyze(project)
    sens = perform_sensitivity_analysis(project, results)
    print(f"\n-- Order volume forecast for '{project.name}' --")
    print(f"  Exposure count:          {prediction['exposure_count']}")
    print(f"  Location factor:         {prediction['location_factor']:.2f}")
    print(f"  Category match score:    {prediction['category_match_score']:.3f}")
    print(f"  In-store conversion:     {prediction['in_store_conversion_rate']:.3f}")
    print(f"  Order conversion:        {prediction['order_conversion_rate']:.3f}")
    print("  Demand curves (orders/day):")
    for period, value in prediction["demand_curves"].items():
        print(f"    {period:<8} {value:8.1f}")

    print("\n-- Key performance indicators --")
    print(f"  Average daily orders:    {results['predicted_daily_orders']:.1f}")
    print(f"  Customer unit price:     {results['avg_item_price']:.2f}")
    print(f"  Gross profit margin:     {results['gross_profit_margin'] * 100:.1f}%")
    print(f"  Net profit (monthly):    {results['net_profit']:,.2f}")
    print(f"  Payback period:          {_fmt_payback(results['payback_period_months'])}")
    print(f"  Break-even orders/day:   "
          f"{results['break_even_daily_orders']:.1f}" if math.isfinite(results['break_even_daily_orders'])
          else "  Break-even orders/day:   not reachable")

    print("\n-- Sensitivity ranking (impact on net profit of a +10% change) --")
    for rank, (name, value) in enumerate(sens["sensitivity_analysis"], start=1):
        print(f"  {rank:>2}. {name:<28} {value * 100:6.2f}%")

    print("\n-- Improvement suggestions --")
    for index, text in enumerate(sens["suggestions"], start=1):
        print(f"  {index}. {text}")

    print("\n-- Benchmark comparison --")
    for metric, value, bench, unit in benchmark_table(project):
        print(f"  {metric:<24} {value:8.3f}  (industry {bench:.3f}, {unit})")


def _adjust_variables(session: Session) -> None:
    project = _require_project(session)
    if project is None:
        return
    print("\n1. Platform subsidy rate\n2. Price elasticity\n3. Category influence factor\n4. Category structure")
    choice = _ask("Select variable")
    if choice == "1":
        value = _ask_number("Platform subsidy rate (0-0.5)", 0, 0.5, project.subsidy_rate)
        session.current = project.copy_with(subsidy_rate=value)
    elif choice == "2":
        value = _ask_number("Price elasticity coefficient (0-5)", 0, 5, project.price_elasticity)
        session.current = project.copy_with(price_elasticity=value)
    elif choice == "3":
        value = _ask_number("Category influence factor (0.1-3)", 0.1, 3.0, project.category_influence_factor)
        session.current = project.copy_with(category_influence_factor=value)
    elif choice == "4":
        session.current = project.copy_with(categories=_ask_categories())
    else:
        print("Unknown option.")
        return
    print("Variable updated.")


def _import_csv(session: Session) -> None:
    path = _ask("CSV file path", str(DEFAULT_TEMPLATE_PATH))
    try:
        projects = import_projects_from_csv(path)
    except (OSError, ValueError) as exc:
        print(f"Import failed: {exc}")
        return
    if not projects:
        print("No project rows found in the CSV file.")
        return
    print(f"Imported {len(projects)} project(s). Key metrics:")
    for project in projects:
        _, results = _analyze(project)
        print(
            f"  - {project.name}: orders/day={results['predicted_daily_orders']:.1f}, "
            f"net profit={results['net_profit']:,.2f}, payback={_fmt_payback(results['payback_period_months'])}"
        )
        save_project(project)
    session.current = projects[0]
    print(f"Projects saved under the projects folder. Current project: {session.current.name}")


def main(argv: list[str] | None = None) -> int:
    """Run the interactive menu loop. Returns the process exit code."""
    session = Session()
    print("Satellite Store Business Planning and Forecasting System")
    while True:
        print(MENU)
        if session.current is not None:
            print(f"Current project: {session.current.name}")
        choice = _ask("Select option")
        try:
            if choice == "1":
                session.current = _create_project()
                _print_validation(session.current)
                if _ask("Save the project now? (y/n)", "y").lower().startswith("y"):
                    print(f"Saved to {save_project(session.current)}")
            elif choice == "2":
                files = list_project_files()
                if not files:
                    print("No project files found.")
                    continue
                for index, path in enumerate(files, start=1):
                    print(f"  {index}. {path.name}")
                selected = int(_ask_number("Select file number", 1, len(files)))
                session.current = load_project(files[selected - 1])
                print(f"Loaded '{session.current.name}'.")
            elif choice == "3":
                project = _require_project(session)
                if project is not None:
                    print(f"Saved to {save_project(project)}")
            elif choice == "4":
                _import_csv(session)
            elif choice == "5":
                _adjust_variables(session)
            elif choice == "6":
                project = _require_project(session)
                if project is not None:
                    _print_validation(project)
            elif choice == "7":
                project = _require_project(session)
                if project is not None:
                    _show_analysis(project)
            elif choice == "8":
                project = _require_project(session)
                if project is not None:
                    errors, _ = validate_project(project)
                    if errors:
                        print("Fix validation errors before exporting the report.")
                    else:
                        _, results = _analyze(project)
                        print(f"Report written to {generate_md_report(project, results)}")
            elif choice == "9":
                files = list_project_files()
                print("\n".join(f"  {p.name}" for p in files) if files else "No project files found.")
            elif choice == "0":
                print("Goodbye.")
                return 0
            else:
                print("Unknown option, please try again.")
        except (OSError, ValueError, KeyError) as exc:
            print(f"Operation failed: {exc}")


if __name__ == "__main__":
    raise SystemExit(main())
