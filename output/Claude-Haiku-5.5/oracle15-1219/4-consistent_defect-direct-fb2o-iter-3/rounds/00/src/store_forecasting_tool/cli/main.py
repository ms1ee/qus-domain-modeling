"""Interactive command-line interface."""
from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from ..analysis.cost_analyzer import (
    analyze_costs_and_profits,
    format_payback,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import predict_daily_orders
from ..core.constants import ADJUSTABLE_FIELDS, BENCHMARKS, PARAMETER_ENTRY_ORDER, RANGES
from ..core.csv_importer import TEMPLATE_PATH, import_projects_from_csv
from ..core.project_io import list_projects, load_project, save_project
from ..core.project_models import TEXT_FIELDS, Project
from ..core.validation import validate_project
from .report_generator import generate_md_report

DEFAULT_INPUTS = {
    "name": "Demo Store",
    "city": "Shanghai",
    "area": "Pudong",
    "business_circle_type": "commercial",
    "longitude": 121.54,
    "latitude": 31.22,
    "categories": {"Main dishes": 0.5, "Sides": 0.3, "Drinks": 0.2},
    "avg_item_price": 35.0,
    "daily_customers": 800.0,
    "conversion_rate": 0.25,
    "ingredient_cost_ratio": 0.32,
    "packaging_cost_ratio": 0.04,
    "monthly_rent": 25000.0,
    "monthly_labor_cost": 45000.0,
    "monthly_marketing_cost": 5000.0,
    "commission_rate": 0.10,
    "platform_fee_rate": 0.03,
    "initial_investment": 400000.0,
}

MENU = """
==== Satellite Store Business Planning and Forecasting ====
 1. Create a new project
 2. Load a project from file
 3. Save the current project
 4. Import projects from CSV
 5. Adjust subsidy / elasticity / category influence
 6. Run analysis and show KPIs
 7. Export feasibility report (Markdown)
 8. Exit
"""

LABELS = {
    "name": "Project name",
    "city": "City",
    "area": "Area (region)",
    "business_circle_type": "Business district type (commercial/office/residential/campus/tourist/transport hub/community)",
    "longitude": "Longitude",
    "latitude": "Latitude",
    "avg_item_price": "Average item price",
    "daily_customers": "Base daily passing traffic",
    "conversion_rate": "In-store conversion rate (0-1)",
    "ingredient_cost_ratio": "Ingredient cost ratio (0-1)",
    "packaging_cost_ratio": "Packaging cost ratio (0-1)",
    "monthly_rent": "Monthly rent",
    "monthly_labor_cost": "Monthly core labour cost",
    "monthly_marketing_cost": "Monthly marketing cost",
    "commission_rate": "Platform commission rate (0-1)",
    "platform_fee_rate": "Platform fee rate (0-1)",
    "initial_investment": "Initial investment",
    "subsidy_rate": "Platform subsidy rate (0-1)",
    "price_elasticity": "Price elasticity coefficient",
    "category_influence": "Category influence factor",
}


# ---------------------------------------------------------------------------
# Input helpers
# ---------------------------------------------------------------------------
def _prompt(label: str, default=None) -> str:
    suffix = f" [{default}]" if default is not None and default != "" else ""
    raw = input(f"{label}{suffix}: ").strip()
    if raw == "" and default is not None:
        return str(default)
    return raw


def _prompt_text(label: str, default=None) -> str:
    while True:
        value = _prompt(label, default)
        if value:
            return value
        print("  This field is required.")


def _prompt_float(label: str, default, bounds=None) -> float:
    low, high = bounds if bounds else (None, None)
    while True:
        raw = _prompt(label, default)
        try:
            value = float(raw)
        except ValueError:
            print("  Please enter a valid number.")
            continue
        if (low is not None and value < low) or (high is not None and value > high):
            print(f"  Value must be between {low} and {high}.")
            continue
        return value


def _prompt_categories(default: dict) -> dict:
    defaults = list(default.items())
    while True:
        count = int(_prompt_float("Number of product categories", len(defaults), (1, 10)))
        categories: dict[str, float] = {}
        for index in range(count):
            if index < len(defaults):
                default_name, default_ratio = defaults[index]
            else:
                default_name, default_ratio = None, 1.0 / count
            name = _prompt_text(f"  Category {index + 1} name", default_name)
            ratio = _prompt_float(f"  Category {index + 1} ratio", round(default_ratio, 4), (0.0, 1.0))
            categories[name] = ratio
        total = sum(categories.values())
        if abs(total - 1.0) > 0.01:
            print(f"  Ratios sum to {total:.2f} but must sum to 1.00. Please re-enter the categories.")
            continue
        return categories


def _review(project: Project) -> list[str]:
    errors, warnings = validate_project(project)
    for message in errors:
        print(f"  ERROR: {message}")
    for message in warnings:
        print(f"  WARNING: {message}")
    if not errors and not warnings:
        print("  Validation passed with no warnings.")
    return errors


# ---------------------------------------------------------------------------
# Menu actions
# ---------------------------------------------------------------------------
def create_project_interactive() -> Project:
    """Collect project parameters in the fixed entry order and validate them."""
    while True:
        values: dict = {}
        for name in PARAMETER_ENTRY_ORDER:
            if name in ADJUSTABLE_FIELDS:
                continue
            if name == "categories":
                values[name] = _prompt_categories(DEFAULT_INPUTS["categories"])
            elif name in TEXT_FIELDS:
                values[name] = _prompt_text(LABELS[name], DEFAULT_INPUTS[name])
            else:
                values[name] = _prompt_float(LABELS[name], DEFAULT_INPUTS[name], RANGES.get(name))
        project = Project.from_dict(values)
        print("\nValidation results:")
        errors = _review(project)
        if errors and _prompt("Re-enter the parameters? (y/n)", "y").lower().startswith("y"):
            continue
        return project


def adjust_parameters(project: Project) -> Project:
    """Adjust the platform subsidy rate, price elasticity and category influence."""
    subsidy = _prompt_float(LABELS["subsidy_rate"], project.subsidy_rate, RANGES["subsidy_rate"])
    elasticity = _prompt_float(LABELS["price_elasticity"], project.price_elasticity, RANGES["price_elasticity"])
    influence = _prompt_float(LABELS["category_influence"], project.category_influence, RANGES["category_influence"])
    return replace(project, subsidy_rate=subsidy, price_elasticity=elasticity, category_influence=influence)


def print_kpis(results: dict) -> None:
    print("\n==== Key Performance Indicators ====")
    print(f"Average daily orders : {results['predicted_daily_orders']:.2f}")
    print(f"Customer unit price  : {results['avg_item_price']:.2f}")
    print(f"Gross profit margin  : {results['gross_profit_margin']:.2%}")
    print(f"Net profit (monthly) : {results['net_profit']:,.2f}")
    print(f"Payback period       : {format_payback(results['payback_period_months'])}")
    print(f"Break-even orders/day: {results['break_even_daily_orders']:.2f}")
    print(f"Margin of safety     : {results['margin_of_safety']:.2%}")


def print_sensitivity(results: dict) -> None:
    print("\n==== Sensitivity Ranking (net profit swing for +/-10%) ====")
    for rank, (name, value) in enumerate(results["sensitivity_analysis"], start=1):
        print(f"{rank:>2}. {name:<24} {value:,.2f}")
    print("\n==== Improvement Suggestions ====")
    for index, text in enumerate(results["suggestions"], start=1):
        print(f"{index}. {text}")


def run_analysis(project: Project):
    """Run the full analysis pipeline. Returns the merged results or None on error."""
    errors, _ = validate_project(project)
    if errors:
        print("The project has validation errors; fix them before analysis:")
        for message in errors:
            print(f"  ERROR: {message}")
        return None
    prediction = predict_daily_orders(project)
    results = analyze_costs_and_profits(project, prediction)
    results.update(perform_sensitivity_analysis(project, results))
    print_kpis(results)
    print_sensitivity(results)
    return results


def _choose_saved_project() -> Project | None:
    names = list_projects()
    if not names:
        print("No saved projects found in src/data/projects/.")
        return None
    for index, name in enumerate(names, start=1):
        print(f"  {index}. {name}")
    raw = _prompt("Select a project number or enter a file path", "1")
    if raw.isdigit() and 1 <= int(raw) <= len(names):
        return load_project(names[int(raw) - 1])
    return load_project(raw)


def _import_csv_flow() -> Project | None:
    raw = _prompt(f"CSV file path (blank = template {TEMPLATE_PATH.name})", "")
    projects = import_projects_from_csv(raw or None)
    if not projects:
        print("No project rows were found in the CSV file.")
        return None
    print(f"Imported {len(projects)} project(s):")
    for index, project in enumerate(projects, start=1):
        print(
            f"  {index}. {project.name} | {project.city}/{project.area} | "
            f"orders base traffic {project.daily_customers:.0f} | price {project.avg_item_price:.2f}"
        )
    choice = _prompt_float("Select the project to work on", 1, (1, len(projects)))
    return projects[int(choice) - 1]


# ---------------------------------------------------------------------------
# Main loop
# ---------------------------------------------------------------------------
def main() -> None:
    project: Project | None = None
    results: dict | None = None

    while True:
        print(MENU)
        choice = input("Select an option: ").strip()
        try:
            if choice == "1":
                project = create_project_interactive()
                results = None
                print("Project created.")
            elif choice == "2":
                loaded = _choose_saved_project()
                if loaded is not None:
                    project, results = loaded, None
                    print(f"Loaded project '{project.name}'.")
            elif choice == "3":
                if project is None:
                    print("No project to save. Create or load one first.")
                else:
                    print(f"Saved to {save_project(project)}")
            elif choice == "4":
                imported = _import_csv_flow()
                if imported is not None:
                    project, results = imported, None
                    print(f"Working project: '{project.name}'.")
            elif choice == "5":
                if project is None:
                    print("No project loaded.")
                else:
                    project = adjust_parameters(project)
                    results = None
                    print("Parameters updated.")
            elif choice == "6":
                if project is None:
                    print("No project loaded.")
                else:
                    results = run_analysis(project)
            elif choice == "7":
                if project is None:
                    print("No project loaded.")
                else:
                    if results is None:
                        results = run_analysis(project)
                    if results is not None:
                        print(f"Report written to {generate_md_report(project, results)}")
            elif choice == "8":
                print("Goodbye.")
                break
            else:
                print("Unknown option, please choose 1-8.")
        except (ValueError, OSError, KeyError) as exc:
            print(f"Error: {exc}")
        except KeyboardInterrupt:
            print("\nInterrupted. Goodbye.")
            break
