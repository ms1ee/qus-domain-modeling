"""Interactive command-line interface for the Satellite Store Business Planning and Forecasting System."""

from __future__ import annotations

import sys
from dataclasses import replace
from pathlib import Path

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.csv_import import TEMPLATE_PATH, extract_key_metrics, import_projects_from_csv
from ..core.project_io import PROJECTS_DIR, list_project_files, load_project, save_project
from ..core.project_models import (
    DEFAULT_CATEGORY_INFLUENCE_FACTOR,
    DEFAULT_PRICE_ELASTICITY,
    DEFAULT_SUBSIDY_RATE,
    Project,
)
from ..core.validators import KNOWN_BUSINESS_CIRCLE_TYPES, validate_project
from .report_generator import EVALUATION_DIR, generate_md_report

ADJUSTABLE_FIELDS = (
    ("avg_item_price", "Average item price", 0.01, None),
    ("daily_customers", "Daily exposure customers", 0.0, None),
    ("conversion_rate", "In-store conversion rate (0-1)", 0.0, 1.0),
    ("subsidy_rate", "Platform subsidy rate (0-1)", 0.0, 1.0),
    ("price_elasticity", "Price elasticity coefficient", 0.0, 10.0),
    ("category_influence_factor", "Category influence factor (0.5-1.5)", 0.5, 1.5),
    ("ingredient_cost_ratio", "Ingredient cost ratio", 0.0, 1.0),
    ("packaging_cost_ratio", "Packaging cost ratio", 0.0, 1.0),
    ("monthly_rent", "Monthly rent", 0.0, None),
    ("monthly_labor_cost", "Monthly labor cost", 0.0, None),
    ("monthly_marketing_cost", "Monthly marketing cost", 0.0, None),
    ("commission_rate", "Platform commission rate", 0.0, 1.0),
    ("platform_fee_rate", "Platform service fee rate", 0.0, 1.0),
    ("initial_investment", "Initial investment", 0.0, None),
)

MENU_ITEMS = (
    "1. Create a new project",
    "2. Load a project from JSON",
    "3. Save the current project",
    "4. Import projects from CSV (template: src/data/template.csv)",
    "5. Adjust parameters of the current project",
    "6. Run forecast, cost and profit analysis",
    "7. Export Markdown feasibility report",
    "8. List saved projects",
    "0. Exit",
)


# ---------------------------------------------------------------- input helpers

def _input(prompt: str) -> str:
    return input(prompt).strip()


def ask_text(prompt: str, default: str | None = None) -> str:
    """Ask for a non-empty text value, optionally with a default."""
    while True:
        suffix = f" [{default}]" if default not in (None, "") else ""
        raw = _input(f"{prompt}{suffix}: ")
        if raw:
            return raw
        if default not in (None, ""):
            return str(default)
        print("  This value is required.")


def _parse_number_text(raw: str) -> float:
    text = raw.strip().replace(",", "")
    if text.endswith("%"):
        return float(text[:-1]) / 100.0
    return float(text)


def ask_number(prompt: str, default: float | None = None,
               low: float | None = None, high: float | None = None) -> float:
    """Ask for a numeric value (accepts fractions or percentages) with range checks."""
    default_text = None if default is None else f"{default:g}"
    while True:
        raw = ask_text(prompt, default_text)
        try:
            value = _parse_number_text(raw)
        except ValueError:
            print("  Please enter a valid number (e.g. 0.3 or 30%).")
            continue
        if (low is not None and value < low) or (high is not None and value > high):
            print(f"  The value must be between {low} and {high}.")
            continue
        return value


def ask_categories() -> dict[str, float]:
    """Ask for the three-level category composition."""
    print("Enter the category composition (leave the name blank to finish).")
    categories: dict[str, float] = {}
    while True:
        name = _input("  Category name: ")
        if not name:
            if categories:
                break
            print("  At least one category is required.")
            continue
        categories[name] = ask_number(f"  Share of '{name}' (0-1 or %)", low=0.0, high=1.0)
    total = sum(categories.values())
    if abs(total - 1.0) > 0.01:
        print(f"  Note: the shares sum to {total:.1%}; they will be normalized automatically.")
    return categories


def print_messages(errors: list[str], warnings: list[str]) -> None:
    for message in errors:
        print(f"  [ERROR] {message}")
    for message in warnings:
        print(f"  [WARNING] {message}")


def review_project(project: Project) -> bool:
    """Validate a project and ask the user whether to keep it when only warnings exist."""
    errors, warnings = validate_project(project)
    if not errors and not warnings:
        print("  Validation passed.")
        return True
    print_messages(errors, warnings)
    if errors:
        print("  The project has errors and was rejected.")
        return False
    answer = ask_text("Keep the project despite the warnings? (y/n)", "y")
    return answer.lower().startswith("y")


# ---------------------------------------------------------------- project actions

def create_project_interactively() -> Project:
    print("\n--- New project ---")
    name = ask_text("Project / store name")
    city = ask_text("City")
    area = ask_text("Region / district")
    circle = ask_text(
        f"Business district type ({'/'.join(KNOWN_BUSINESS_CIRCLE_TYPES)})", "commercial"
    )
    longitude = ask_number("Longitude", low=-180.0, high=180.0)
    latitude = ask_number("Latitude", low=-90.0, high=90.0)
    categories = ask_categories()
    avg_price = ask_number("Average item price (customer unit price)", low=0.01)
    daily_customers = ask_number("Daily exposure customers in the area", low=0.0)
    conversion = ask_number("In-store conversion rate (0-1 or %)", 0.30, 0.0, 1.0)
    ingredient = ask_number("Ingredient cost ratio (0-1 or %)", 0.32, 0.0, 1.0)
    packaging = ask_number("Packaging cost ratio (0-1 or %)", 0.04, 0.0, 1.0)
    rent = ask_number("Monthly rent", low=0.0)
    labor = ask_number("Monthly labor cost (core staff)", low=0.0)
    marketing = ask_number("Monthly marketing / promotion cost", 0.0, 0.0)
    commission = ask_number("Platform commission rate (0-1 or %)", 0.10, 0.0, 1.0)
    platform_fee = ask_number("Platform service fee rate (0-1 or %)", 0.05, 0.0, 1.0)
    investment = ask_number("Initial investment", low=0.0)
    subsidy = ask_number("Platform subsidy rate (0-1 or %)", DEFAULT_SUBSIDY_RATE, 0.0, 1.0)
    elasticity = ask_number("Price elasticity coefficient", DEFAULT_PRICE_ELASTICITY, 0.0, 10.0)
    influence = ask_number("Category influence factor", DEFAULT_CATEGORY_INFLUENCE_FACTOR, 0.5, 1.5)

    return Project(
        name=name,
        city=city,
        area=area,
        business_circle_type=circle,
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
        subsidy_rate=subsidy,
        price_elasticity=elasticity,
        category_influence_factor=influence,
    )


def handle_load() -> Project | None:
    files = list_project_files()
    if not files:
        print(f"No saved projects found in {PROJECTS_DIR}")
        return None
    for index, path in enumerate(files, 1):
        print(f"  {index}. {path.stem}")
    choice = int(ask_number("Select a project number", 1, 1, len(files)))
    project = load_project(files[choice - 1])
    print(f"Loaded project '{project.name}'.")
    return project


def handle_save(project: Project | None) -> None:
    if project is None:
        print("No project is loaded.")
        return
    path = save_project(project)
    print(f"Project saved to {path}")


def handle_import() -> Project | None:
    path_text = ask_text("CSV file path", str(TEMPLATE_PATH))
    projects, errors = import_projects_from_csv(Path(path_text))
    for message in errors:
        print(f"  [ERROR] {message}")
    if not projects:
        print("No valid rows were imported.")
        return None

    print(f"Imported {len(projects)} project(s). Key metrics:")
    for index, project in enumerate(projects, 1):
        metrics = extract_key_metrics(project)
        print(f"  {index}. {metrics['name']} | {metrics['city']} {metrics['area']} | "
              f"{metrics['business_circle_type']} | price {metrics['avg_item_price']:g} | "
              f"daily customers {metrics['daily_customers']:g} | "
              f"conversion {metrics['conversion_rate']:.1%} | "
              f"variable cost {metrics['variable_cost_ratio']:.1%} | "
              f"fixed cost {metrics['monthly_fixed_cost']:,.0f} | "
              f"investment {metrics['initial_investment']:,.0f}")

    if ask_text("Save all imported projects to the project directory? (y/n)", "y").lower().startswith("y"):
        for project in projects:
            print(f"  saved: {save_project(project)}")

    choice = int(ask_number("Select the project to work on", 1, 1, len(projects)))
    return projects[choice - 1]


def handle_adjust(project: Project) -> Project:
    options = list(ADJUSTABLE_FIELDS)
    print("\nAdjustable parameters:")
    for index, (field_name, label, _, _) in enumerate(options, 1):
        print(f"  {index:2d}. {label} [{getattr(project, field_name):g}]")
    categories_index = len(options) + 1
    print(f"  {categories_index:2d}. Category composition")
    print("   0. Back")
    choice = int(ask_number("Select a parameter", 0, 0, categories_index))
    if choice == 0:
        return project
    if choice == categories_index:
        candidate = replace(project, categories=ask_categories())
    else:
        field_name, label, low, high = options[choice - 1]
        value = ask_number(f"New value for {label}", float(getattr(project, field_name)), low, high)
        candidate = replace(project, **{field_name: value})

    errors, warnings = validate_project(candidate)
    print_messages(errors, warnings)
    if errors:
        print("  Change rejected.")
        return project
    print("  Parameter updated.")
    return candidate


def run_analysis(project: Project) -> dict:
    prediction = predict_daily_orders(project)
    results = analyze_costs_and_profits(project, prediction)
    results.update(perform_sensitivity_analysis(project, results))
    return results


def print_results(results: dict) -> None:
    def payback_text(value: float) -> str:
        return "never pays back" if value == float("inf") else f"{value:.1f} months"

    def orders_text(value: float) -> str:
        return "N/A" if value == float("inf") else f"{value:,.1f}"

    print("\n=== Key performance indicators ===")
    print(f"  Average daily orders      : {results['predicted_daily_orders']:,.1f}")
    print(f"  Customer unit price       : {results['avg_item_price']:,.2f}")
    print(f"  Monthly revenue           : {results['monthly_revenue']:,.2f}")
    print(f"  Gross profit margin       : {results['gross_profit_margin']:.1%}")
    print(f"  Monthly net profit        : {results['net_profit']:,.2f}")
    print(f"  Payback period            : {payback_text(results['payback_period_months'])}")
    print(f"  Break-even monthly orders : {orders_text(results['break_even_monthly_orders'])}")
    print(f"  Margin of safety          : {results['margin_of_safety']:.1%}")

    print("\n=== Sensitivity ranking (+10% factor change -> monthly net profit change) ===")
    for name, delta in results.get("sensitivity_analysis", []):
        print(f"  {name:<24} {float(delta):+,.2f}")

    print("\n=== Suggestions ===")
    for index, text in enumerate(results.get("suggestions", []), 1):
        print(f"  {index}. {text}")


def handle_export(project: Project | None, results: dict | None) -> None:
    if project is None:
        print("No project is loaded.")
        return
    if results is None:
        results = run_analysis(project)
    path = generate_md_report(project, results)
    print(f"Report written to {path}")
    print(f"Charts written to {EVALUATION_DIR}")


def print_menu(project: Project | None) -> None:
    current = project.name if project else "(none)"
    print(f"\n==== Satellite Store Business Planning & Forecasting ====\nCurrent project: {current}")
    for item in MENU_ITEMS:
        print("  " + item)


# ---------------------------------------------------------------- main loop

def main(argv: list[str] | None = None) -> int:
    project: Project | None = None
    results: dict | None = None
    try:
        while True:
            print_menu(project)
            choice = _input("Select an option: ")
            try:
                if choice == "1":
                    candidate = create_project_interactively()
                    if review_project(candidate):
                        project = candidate
                        results = None
                elif choice == "2":
                    loaded = handle_load()
                    if loaded is not None:
                        project, results = loaded, None
                elif choice == "3":
                    handle_save(project)
                elif choice == "4":
                    imported = handle_import()
                    if imported is not None:
                        project, results = imported, None
                elif choice == "5":
                    if project is None:
                        print("No project is loaded.")
                    else:
                        updated = handle_adjust(project)
                        if updated is not project:
                            project, results = updated, None
                elif choice == "6":
                    if project is None:
                        print("No project is loaded.")
                    else:
                        results = run_analysis(project)
                        print_results(results)
                elif choice == "7":
                    handle_export(project, results)
                elif choice == "8":
                    files = list_project_files()
                    if not files:
                        print("No saved projects.")
                    for path in files:
                        print(f"  {path.name}")
                elif choice == "0":
                    print("Goodbye.")
                    return 0
                else:
                    print("Unknown option.")
            except (OSError, ValueError, KeyError) as exc:
                print(f"Error: {exc}")
    except (EOFError, KeyboardInterrupt):
        print("\nExiting.")
        return 0


if __name__ == "__main__":
    sys.exit(main())
