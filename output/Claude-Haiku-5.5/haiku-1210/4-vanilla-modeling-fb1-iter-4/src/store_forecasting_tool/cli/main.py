"""Interactive command-line entry point.

Run from the task root with:
    python -m src.store_forecasting_tool.cli.main
"""

from __future__ import annotations

import dataclasses
from typing import Any, Callable, Dict, Optional

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.csv_importer import TEMPLATE_PATH, import_projects_from_csv
from ..core.project_models import Project, parse_categories
from ..core.project_storage import list_projects, load_project, save_project
from ..core.validation import validate_project
from .report_generator import generate_md_report

MENU = """
==== Satellite Store Business Planning and Forecasting ====
1. Create new project
2. Load project from JSON
3. Save current project
4. Import stores from CSV
5. Adjust key variables (subsidy, elasticity, category influence)
6. Run forecast, cost and break-even analysis
7. Export feasibility report (Markdown)
8. Validate current project
0. Exit
"""

NUMERIC_PROMPTS = [
    ("longitude", "Longitude"),
    ("latitude", "Latitude"),
    ("avg_item_price", "Average item price (CNY)"),
    ("daily_customers", "Daily customer exposure (people/day)"),
    ("conversion_rate", "In-store conversion rate (0-1)"),
    ("ingredient_cost_ratio", "Ingredient cost ratio (0-1)"),
    ("packaging_cost_ratio", "Packaging cost ratio (0-1)"),
    ("monthly_rent", "Monthly rent (CNY)"),
    ("monthly_labor_cost", "Monthly core labor cost (CNY)"),
    ("monthly_marketing_cost", "Monthly marketing cost (CNY)"),
    ("commission_rate", "Delivery commission rate (0-1)"),
    ("platform_fee_rate", "Platform fee rate (0-1)"),
    ("initial_investment", "Initial investment (CNY)"),
]


def _ask(prompt: str, default: Any, caster: Callable[[str], Any] = str) -> Any:
    raw = input(f"{prompt} [{default}]: ").strip()
    if raw == "":
        return default
    try:
        return caster(raw)
    except ValueError:
        print("Invalid input; the default value is used.")
        return default


def _prompt_new_project() -> Project:
    defaults = Project(name="default")
    name = _ask("Project name", "New Store")
    city = _ask("City", "Shanghai")
    area = _ask("Region / district", "Downtown")
    business = _ask("Business district type (commercial/office/university/tourist/residential/mixed)", "mixed")
    category_text = _ask(
        "Category proportions (name:ratio;name:ratio)",
        "Rice Bowl/Braised:0.4;Noodles/Soup:0.3;Snacks/Drinks:0.3",
    )
    categories = parse_categories(category_text)

    kwargs: Dict[str, Any] = {}
    for field_name, label in NUMERIC_PROMPTS:
        kwargs[field_name] = _ask(label, getattr(defaults, field_name), float)

    return Project(
        name=name,
        city=city,
        area=area,
        business_circle_type=business,
        categories=categories,
        **kwargs,
    )


def _print_results(merged: Dict[str, Any]) -> None:
    print("\n--- Key Performance Indicators ---")
    print(f"Average daily orders : {merged['predicted_daily_orders']:.1f} orders/day")
    print(f"Customer unit price  : CNY {merged['avg_item_price']:.2f}")
    print(f"Gross profit margin  : {merged['gross_profit_margin']:.1%}")
    print(f"Net profit (monthly) : CNY {merged['net_profit']:,.2f}")
    payback = merged["payback_period_months"]
    print(f"Payback period       : {'never' if payback == float('inf') else f'{payback:.1f} months'}")
    be = merged["break_even_daily_orders"]
    print(f"Break-even volume    : {'N/A' if be == float('inf') else f'{be:.1f} orders/day'}")
    print("\n--- Sensitivity Ranking (impact on monthly net profit) ---")
    for rank, (name, impact) in enumerate(merged.get("sensitivity_analysis", []), start=1):
        print(f"{rank}. {name}: CNY {impact:,.2f}")
    print("\n--- Improvement Suggestions ---")
    for i, text in enumerate(merged.get("suggestions", []), start=1):
        print(f"{i}. {text}")


def _run_analysis(project: Project) -> Dict[str, Any]:
    prediction = predict_daily_orders(project)
    analysis = analyze_costs_and_profits(project, prediction)
    sensitivity = perform_sensitivity_analysis(project, analysis)
    merged = {**analysis, **sensitivity}
    _print_results(merged)
    return merged


def _adjust_variables(project: Project) -> None:
    project.platform_subsidy_rate = _ask(
        "Platform subsidy rate (default 0.05)", project.platform_subsidy_rate, float
    )
    project.price_elasticity = _ask(
        "Price elasticity coefficient (default 1.5)", project.price_elasticity, float
    )
    project.category_influence_factor = _ask(
        "Category influence factor (default 1.0)", project.category_influence_factor, float
    )
    project.touch()
    print("Variables updated.")


def _show_validation(project: Project) -> None:
    messages = validate_project(project)
    if not messages:
        print("No validation issues found.")
    for message in messages:
        print(message)


def main() -> None:
    current: Optional[Project] = None
    last_results: Optional[Dict[str, Any]] = None

    while True:
        print(MENU)
        if current is not None:
            print(f"Current project: {current.name}")
        choice = input("Select an option: ").strip()

        if choice == "0":
            print("Goodbye.")
            break

        if choice == "1":
            current = _prompt_new_project()
            last_results = None
            _show_validation(current)
            print(f"Project '{current.name}' created (not yet saved).")

        elif choice == "2":
            names = list_projects()
            if names:
                print("Saved projects: " + ", ".join(names))
            name = _ask("Project name or JSON path", names[0] if names else "")
            if not name:
                print("No project specified.")
                continue
            try:
                current = load_project(name)
                last_results = None
                print(f"Loaded project '{current.name}'.")
            except (FileNotFoundError, ValueError, TypeError) as exc:
                print(f"Could not load project: {exc}")

        elif choice == "3":
            if current is None:
                print("No project to save.")
                continue
            path = save_project(current)
            print(f"Saved to {path}")

        elif choice == "4":
            path = _ask("CSV file path", str(TEMPLATE_PATH))
            try:
                projects = import_projects_from_csv(path)
            except (FileNotFoundError, ValueError) as exc:
                print(f"Import failed: {exc}")
                continue
            if not projects:
                print("No store rows found in the CSV file.")
                continue
            for index, project in enumerate(projects, start=1):
                print(f"{index}. {project.name} ({project.city}, {project.area})")
            selected = _ask("Select store number", 1, int)
            if 1 <= selected <= len(projects):
                current = projects[selected - 1]
                last_results = None
                print(f"Imported '{current.name}' as the current project.")
            else:
                print("Invalid store number.")

        elif choice == "5":
            if current is None:
                print("Create or load a project first.")
                continue
            _adjust_variables(current)
            last_results = None

        elif choice == "6":
            if current is None:
                print("Create or load a project first.")
                continue
            last_results = _run_analysis(current)

        elif choice == "7":
            if current is None:
                print("Create or load a project first.")
                continue
            if last_results is None:
                last_results = _run_analysis(current)
            report_path = generate_md_report(current, last_results)
            print(f"Feasibility report written to {report_path}")

        elif choice == "8":
            if current is None:
                print("Create or load a project first.")
                continue
            _show_validation(current)

        else:
            print("Unknown option.")


if __name__ == "__main__":
    main()
