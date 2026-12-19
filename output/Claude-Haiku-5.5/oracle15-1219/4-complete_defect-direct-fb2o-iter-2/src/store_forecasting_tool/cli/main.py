"""Interactive command-line interface for the store planning tool."""
from __future__ import annotations

from typing import Optional

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.csv_importer import TEMPLATE_PATH, import_projects_from_csv
from ..core.project_io import list_projects, load_project, save_project
from ..core.project_models import DEFAULT_NUMERIC_VALUES, Project
from ..core.validators import RANGES, validate_project
from .report_generator import EVALUATION_DIR, generate_md_report

MENU = """
==== Satellite Store Business Planning & Forecasting ====
 1. Create a new project (interactive)
 2. Load a project from JSON
 3. Save the current project to JSON
 4. Bulk import projects from CSV
 5. Adjust simulation parameters
 6. Run analysis and show KPIs
 7. Export feasibility report (Markdown)
 8. List saved projects
 0. Exit
"""

TEXT_PROMPTS = [
    ("name", "Store name"),
    ("city", "City"),
    ("area", "Region / district"),
    ("business_circle_type",
     "Business district type (commercial/residential/office/school/tourist/transport/mixed/community)"),
]

NUMERIC_PROMPTS = [
    ("longitude", "Longitude"),
    ("latitude", "Latitude"),
    ("avg_item_price", "Average item price (CNY)"),
    ("daily_customers", "Daily customers in catchment (exposure base)"),
    ("conversion_rate", "Order conversion rate (0-1)"),
    ("ingredient_cost_ratio", "Ingredient cost ratio (0-1 of price)"),
    ("packaging_cost_ratio", "Packaging cost ratio (0-1 of price)"),
    ("monthly_rent", "Monthly rent (CNY)"),
    ("monthly_labor_cost", "Monthly labor cost (CNY)"),
    ("monthly_marketing_cost", "Monthly marketing cost (CNY)"),
    ("commission_rate", "Commission rate (0-1)"),
    ("platform_fee_rate", "Platform fee rate (0-1)"),
    ("initial_investment", "Initial investment (CNY)"),
]


def _ask(label: str, default=None) -> str:
    suffix = f" [{default}]" if default not in (None, "") else ""
    raw = input(f"{label}{suffix}: ").strip()
    if raw:
        return raw
    return "" if default is None else str(default)


def _ask_number(label: str, low: float, high: float, default=None) -> float:
    while True:
        raw = _ask(label, default)
        try:
            value = float(raw)
        except ValueError:
            print("Please enter a numeric value.")
            continue
        if low <= value <= high:
            return value
        print(f"Value must be between {low} and {high}.")


def _parse_categories(text: str) -> Optional[dict]:
    result = {}
    for part in text.split(","):
        if ":" not in part:
            return None
        name, value = part.split(":", 1)
        try:
            ratio = float(value)
        except ValueError:
            return None
        if not name.strip() or ratio < 0:
            return None
        result[name.strip()] = ratio
    if not result or sum(result.values()) <= 0:
        return None
    total = sum(result.values())
    return {k: v / total for k, v in result.items()}


def _ask_categories(default: str) -> dict:
    print("Enter categories as name:ratio pairs separated by commas (e.g. meal:0.6,drink:0.2,dessert:0.2).")
    while True:
        parsed = _parse_categories(_ask("Category mix", default))
        if parsed:
            return parsed
        print("Invalid category format. Please try again.")


def _print_validation(project: Project) -> bool:
    errors, warnings = validate_project(project)
    for message in errors:
        print(f"  [ERROR]   {message}")
    for message in warnings:
        print(f"  [WARNING] {message}")
    if not errors and not warnings:
        print("  Parameters pass validation and benchmark checks.")
    return not errors


def _create_project_interactive() -> Optional[Project]:
    values = {}
    for field, label in TEXT_PROMPTS:
        values[field] = _ask(label, "" if field == "name" else None) or ""
    for field, label in NUMERIC_PROMPTS:
        low, high = RANGES[field]
        values[field] = _ask_number(label, low, high, DEFAULT_NUMERIC_VALUES[field])
    categories = _ask_categories("meal:0.6,drink:0.2,dessert:0.2")
    project = Project(
        categories=categories,
        platform_subsidy_rate=DEFAULT_NUMERIC_VALUES["platform_subsidy_rate"],
        price_elasticity=DEFAULT_NUMERIC_VALUES["price_elasticity"],
        category_influence_factor=DEFAULT_NUMERIC_VALUES["category_influence_factor"],
        longitude=values.pop("longitude"),
        latitude=values.pop("latitude"),
        **values,
    )
    if not _print_validation(project):
        print("Project not created. Please re-enter the parameters.")
        return None
    return project


def _adjust_parameters(project: Project) -> None:
    project.platform_subsidy_rate = _ask_number(
        "Platform subsidy rate (0-0.5)", 0.0, 0.5, project.platform_subsidy_rate)
    project.price_elasticity = _ask_number(
        "Price elasticity coefficient (0-5)", 0.0, 5.0, project.price_elasticity)
    project.category_influence_factor = _ask_number(
        "Category influence factor (0.1-3)", 0.1, 3.0, project.category_influence_factor)
    if _ask("Edit category mix? (y/n)", "n").lower().startswith("y"):
        current = ",".join(f"{k}:{v:.3f}" for k, v in project.normalized_categories().items())
        project.categories = _ask_categories(current)
    _print_validation(project)


def _format_payback(value: float) -> str:
    if value == float("inf"):
        return "Not recovered"
    return f"{value:.1f} months"


def _show_kpis(project: Project) -> None:
    prediction = predict_daily_orders(project)
    analysis = analyze_costs_and_profits(project, prediction)
    print(f"\n--- KPIs for {project.name} ---")
    print(f"Average daily orders      : {analysis['predicted_daily_orders']:.1f}")
    print(f"Customer unit price (CNY) : {analysis['avg_item_price']:.2f}")
    print(f"Gross profit margin       : {analysis['gross_profit_margin']:.1%}")
    print(f"Net profit (monthly, CNY) : {analysis['net_profit']:,.2f}")
    print(f"Payback period            : {_format_payback(analysis['payback_period_months'])}")
    be = analysis["break_even_daily_orders"]
    print(f"Break-even daily orders   : {be:.1f}" if be != float("inf") else
          "Break-even daily orders   : N/A (unit contribution <= 0)")
    print("Weekday/weekend/holiday orders per day:",
          ", ".join(f"{k}={v:.1f}" for k, v in prediction["period_orders"].items()))


def _export_report(project: Project) -> None:
    prediction = predict_daily_orders(project)
    analysis = analyze_costs_and_profits(project, prediction)
    sensitivity = perform_sensitivity_analysis(project, analysis)
    merged = {**analysis, **sensitivity}
    path = generate_md_report(project, merged)
    print(f"Feasibility report written to: {path}")
    print(f"Break-even chart saved in: {EVALUATION_DIR}")


def _require(project: Optional[Project]) -> Optional[Project]:
    if project is None:
        print("No project is loaded. Create or load a project first.")
    return project


def main() -> int:
    current: Optional[Project] = None
    while True:
        print(MENU)
        try:
            choice = input("Select an option: ").strip()
            if choice == "1":
                project = _create_project_interactive()
                if project is not None:
                    current = project
                    print(f"Project '{project.name}' is now active.")
            elif choice == "2":
                names = list_projects()
                print("Saved projects:", ", ".join(names) if names else "(none)")
                current = load_project(_ask("Project name or JSON path"))
                print(f"Loaded project '{current.name}'.")
            elif choice == "3":
                project = _require(current)
                if project:
                    print(f"Saved to {save_project(project)}")
            elif choice == "4":
                path = _ask("CSV path", str(TEMPLATE_PATH))
                projects = import_projects_from_csv(path)
                print(f"Imported {len(projects)} project(s).")
                for idx, project in enumerate(projects, start=1):
                    print(f"  {idx}. {project.name} ({project.city}, {project.area})")
                if projects:
                    pick = int(_ask_number("Select project to activate", 1, len(projects), 1))
                    current = projects[pick - 1]
                    if _ask("Save all imported projects to JSON? (y/n)", "n").lower().startswith("y"):
                        for project in projects:
                            save_project(project)
                        print("All imported projects saved.")
            elif choice == "5":
                project = _require(current)
                if project:
                    _adjust_parameters(project)
            elif choice == "6":
                project = _require(current)
                if project:
                    _show_kpis(project)
            elif choice == "7":
                project = _require(current)
                if project:
                    _export_report(project)
            elif choice == "8":
                names = list_projects()
                print("Saved projects:", ", ".join(names) if names else "(none)")
            elif choice == "0":
                print("Goodbye.")
                return 0
            else:
                print("Unknown option.")
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        except (OSError, ValueError, TypeError, KeyError) as exc:
            print(f"Error: {exc}")


if __name__ == "__main__":
    raise SystemExit(main())
