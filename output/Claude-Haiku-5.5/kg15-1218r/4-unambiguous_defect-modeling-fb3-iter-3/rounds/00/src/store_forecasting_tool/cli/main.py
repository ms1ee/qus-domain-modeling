"""Interactive command-line interface for the store business planning tool."""

from __future__ import annotations

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.csv_importer import TEMPLATE_PATH, import_projects_from_csv
from ..core.project_models import Project, list_project_files, PROJECTS_DIR
from ..core.validation import check_parameter, validate_project
from .report_generator import EVALUATION_DIR, generate_md_report

MENU = """
==== Satellite Store Business Planning and Forecasting ====
1. Create new project
2. Load project (JSON)
3. Save current project (JSON)
4. Adjust parameters (subsidy rate, price elasticity, category influence)
5. Import projects from CSV
6. Run order forecast and cost analysis
7. Export feasibility report (Markdown)
8. Validate current project
0. Exit
"""

FIELD_SPECS: tuple[tuple[str, str, object, bool], ...] = (
    ("city", "City", "Shanghai", False),
    ("area", "Region / district", "Pudong", False),
    (
        "business_circle_type",
        "Business district type (Core commercial / Commercial street / Office / Residential / Campus / Transport hub / Tourist / Mixed)",
        "Mixed",
        False,
    ),
    ("longitude", "Longitude", 121.5, True),
    ("latitude", "Latitude", 31.2, True),
    ("avg_item_price", "Average item price (currency units)", 35.0, True),
    ("daily_customers", "Daily passing customers in the catchment", 1500.0, True),
    ("conversion_rate", "Order conversion base rate (0-1)", 0.25, True),
    ("ingredient_cost_ratio", "Ingredient cost ratio (0-1 of revenue)", 0.35, True),
    ("packaging_cost_ratio", "Packaging cost ratio (0-1 of revenue)", 0.05, True),
    ("monthly_rent", "Monthly rent", 30000.0, True),
    ("monthly_labor_cost", "Monthly core labor cost", 60000.0, True),
    ("monthly_marketing_cost", "Monthly marketing cost", 5000.0, True),
    ("commission_rate", "Delivery commission rate (0-1)", 0.05, True),
    ("platform_fee_rate", "Platform fee rate (0-1)", 0.06, True),
    ("initial_investment", "Initial investment", 800000.0, True),
)


class _Session:
    """Holds the currently active project."""

    def __init__(self) -> None:
        self.project: Project | None = None


def _ask(prompt: str, default: object = None) -> str:
    suffix = f" [{default}]" if default not in (None, "") else ""
    raw = input(f"{prompt}{suffix}: ").strip()
    if raw == "" and default is not None:
        return str(default)
    return raw


def _ask_number(prompt: str, default: float, parameter: str | None = None) -> float:
    while True:
        raw = _ask(prompt, default)
        try:
            value = float(raw)
        except ValueError:
            print("  Please enter a number.")
            continue
        if parameter is not None:
            problem = check_parameter(parameter, value)
            if problem:
                print(f"  {problem}")
                continue
        return value


def _ask_categories(default: str = "Hot dishes:0.5,Drinks:0.2,Staple food:0.3") -> dict[str, float]:
    while True:
        raw = _ask("Category proportions (name:ratio, comma separated)", default)
        categories: dict[str, float] = {}
        try:
            for part in raw.split(","):
                name, ratio = part.rsplit(":", 1)
                categories[name.strip()] = float(ratio)
        except ValueError:
            print("  Invalid format. Example: Hot dishes:0.5,Drinks:0.5")
            continue
        if not categories or any(v < 0 for v in categories.values()):
            print("  Provide at least one category with a non-negative proportion.")
            continue
        total = sum(categories.values())
        if total <= 0:
            print("  Proportions must sum to a positive value.")
            continue
        if abs(total - 1.0) > 1e-6:
            print(f"  Proportions sum to {total:.3f}; normalizing to 1.0.")
            categories = {key: value / total for key, value in categories.items()}
        return categories


def _format_payback(months: float) -> str:
    if months == float("inf"):
        return "Never pays back"
    return f"{months:.1f} months"


def _format_orders(orders: float) -> str:
    return f"{orders:.1f}" if orders != float("inf") else "N/A"


def _require_project(session: _Session) -> Project | None:
    if session.project is None:
        print("No active project. Create, load or import a project first.")
        return None
    return session.project


def _create_project() -> Project:
    print("\n-- Create new project --")
    name = _ask("Project / store name", "New Store")
    values: dict[str, object] = {}
    for field_name, prompt, default, numeric in FIELD_SPECS:
        if numeric:
            values[field_name] = _ask_number(prompt, float(default), field_name)
        else:
            values[field_name] = _ask(prompt, default)
    categories = _ask_categories()
    project = Project(name=name, categories=categories, **values)
    _print_validation(project)
    return project


def _print_validation(project: Project) -> None:
    messages = validate_project(project)
    if not messages:
        print("Validation passed: all parameters are within range and consistent.")
        return
    print("Validation messages:")
    for message in messages:
        print(f"  - {message}")


def _load_project() -> Project | None:
    files = list_project_files()
    if files:
        print("Available project files:")
        for index, path in enumerate(files, start=1):
            print(f"  {index}. {path.name}")
    else:
        print(f"No project files found in {PROJECTS_DIR}.")
    raw = _ask("Enter a number from the list or a file path", "1" if files else "")
    if not raw:
        return None
    if raw.isdigit() and files:
        index = int(raw)
        if not 1 <= index <= len(files):
            print("  Invalid selection.")
            return None
        path = files[index - 1]
    else:
        path = raw
    project = Project.load(path)
    print(f"Loaded project '{project.name}' from {project.file_path}")
    _print_validation(project)
    return project


def _adjust_parameters(project: Project) -> None:
    print("\n-- Adjust simulation parameters --")
    project.subsidy_rate = _ask_number(
        f"Platform subsidy rate (0-0.5)", project.subsidy_rate, "subsidy_rate"
    )
    project.price_elasticity = _ask_number(
        "Price elasticity coefficient (0-5)", project.price_elasticity, "price_elasticity"
    )
    project.category_influence_factor = _ask_number(
        "Category influence factor (0.5-1.5)",
        project.category_influence_factor,
        "category_influence_factor",
    )
    project.touch()
    print("Parameters updated.")


def _import_csv() -> Project | None:
    path = _ask("CSV file path", str(TEMPLATE_PATH))
    projects = import_projects_from_csv(path, TEMPLATE_PATH)
    print(f"Imported {len(projects)} project(s):")
    for index, project in enumerate(projects, start=1):
        print(
            f"  {index}. {project.name} | {project.city} {project.area} | "
            f"price {project.avg_item_price:.2f} | customers {project.daily_customers:.0f}"
        )
    selection = _ask("Select a project to make active", "1")
    if not selection.isdigit() or not 1 <= int(selection) <= len(projects):
        print("Invalid selection; no project activated.")
        return None
    chosen = projects[int(selection) - 1]
    _print_validation(chosen)
    return chosen


def _compute(project: Project) -> tuple[dict, dict, dict]:
    prediction = predict_daily_orders(project)
    analysis = analyze_costs_and_profits(project, prediction)
    sensitivity = perform_sensitivity_analysis(project, analysis)
    return prediction, analysis, sensitivity


def _print_results(project: Project, prediction: dict, analysis: dict, sensitivity: dict) -> None:
    print(f"\n==== Results for '{project.name}' ====")
    print(f"Average daily orders      : {analysis['predicted_daily_orders']:.1f}")
    print(f"Customer unit price       : {analysis['avg_item_price']:.2f}")
    print(f"Gross profit margin       : {analysis['gross_profit_margin']:.1f}%")
    print(f"Monthly net profit        : {analysis['net_profit']:,.0f}")
    print(f"Payback period            : {_format_payback(analysis['payback_period_months'])}")
    print(f"Break-even daily orders   : {_format_orders(analysis['break_even_daily_orders'])}")
    print(
        f"Conversion chain          : exposure {prediction['exposure_rate']:.2%}, "
        f"in-store {prediction['in_store_conversion_rate']:.2%}, "
        f"order {prediction['order_conversion_rate']:.2%}"
    )
    print("\nBenchmark comparison:")
    for metric, item in analysis["benchmark_comparison"].items():
        actual = item["actual"]
        actual_text = f"{actual:.1f}" if actual != float("inf") else "N/A"
        print(f"  {metric:<24} actual {actual_text:>8} | benchmark {item['benchmark']:.1f} | {item['status']}")
    print("\nSensitivity ranking (monthly net profit change for +10%):")
    for rank, (factor, score) in enumerate(sensitivity["sensitivity_analysis"][:6], start=1):
        print(f"  {rank}. {factor:<30} {score:,.0f}")
    print("\nVolume curves (orders/day):")
    for curve in analysis["volume_curves"]:
        values = ", ".join(f"{v:.1f}" for v in curve["values"])
        print(f"  {curve['period_type']:<8}: {values}")
    print("\nRecommendations:")
    for index, suggestion in enumerate(sensitivity["suggestions"], start=1):
        print(f"  {index}. {suggestion}")


def _run_analysis(session: _Session) -> None:
    project = _require_project(session)
    if project is None:
        return
    prediction, analysis, sensitivity = _compute(project)
    _print_results(project, prediction, analysis, sensitivity)


def _export_report(session: _Session) -> None:
    project = _require_project(session)
    if project is None:
        return
    _, analysis, sensitivity = _compute(project)
    merged = {**analysis, **sensitivity}
    path = generate_md_report(project, merged)
    print(f"Feasibility report written to: {path}")
    print(f"Break-even chart directory : {EVALUATION_DIR}")


def main(argv: list[str] | None = None) -> int:
    """Run the interactive menu loop. Returns the process exit code."""
    del argv  # The tool is fully interactive.
    session = _Session()
    print("Satellite Store Business Planning and Forecasting System")

    while True:
        print(MENU)
        try:
            choice = _ask("Select an option", "0")
            if choice == "1":
                session.project = _create_project()
            elif choice == "2":
                loaded = _load_project()
                if loaded is not None:
                    session.project = loaded
            elif choice == "3":
                project = _require_project(session)
                if project is not None:
                    saved_path = project.save(None)
                    print(f"Project saved to: {saved_path}")
            elif choice == "4":
                project = _require_project(session)
                if project is not None:
                    _adjust_parameters(project)
            elif choice == "5":
                imported = _import_csv()
                if imported is not None:
                    session.project = imported
            elif choice == "6":
                _run_analysis(session)
            elif choice == "7":
                _export_report(session)
            elif choice == "8":
                project = _require_project(session)
                if project is not None:
                    _print_validation(project)
            elif choice == "0":
                print("Goodbye.")
                return 0
            else:
                print("Unknown option, please try again.")
        except (EOFError, KeyboardInterrupt):
            print("\nExiting.")
            return 0
        except (OSError, ValueError, KeyError) as exc:
            print(f"Error: {exc}")


if __name__ == "__main__":
    raise SystemExit(main())
