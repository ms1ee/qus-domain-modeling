"""Interactive command-line interface."""
from __future__ import annotations

import math

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.csv_importer import TEMPLATE_PATH, import_projects_from_csv
from ..core.project_io import list_projects, load_project, save_project
from ..core.project_models import Project
from ..core.validators import (
    BUSINESS_CIRCLE_TYPES,
    PARAMETER_RULES,
    check_value,
    normalize_categories,
    validate_project,
)
from .report_generator import EVALUATION_DIR, generate_md_report

MENU = """
========== Satellite Store Planning & Forecasting ==========
 1. Create new project
 2. Load project
 3. Save current project
 4. List saved projects
 5. Import projects from CSV
 6. Adjust parameters
 7. Run forecast and cost analysis
 8. Export Markdown feasibility report
 0. Exit
============================================================"""

EDITABLE_TEXT_FIELDS = ("city", "area", "business_circle_type", "name")
DEFAULT_PROJECT_VALUES = {
    "city": "",
    "area": "",
    "business_circle_type": "residential",
    "longitude": 0.0,
    "latitude": 0.0,
    "avg_item_price": 35.0,
    "daily_customers": 300.0,
    "conversion_rate": 0.35,
    "ingredient_cost_ratio": 0.33,
    "packaging_cost_ratio": 0.04,
    "monthly_rent": 20000.0,
    "monthly_labor_cost": 50000.0,
    "monthly_marketing_cost": 5000.0,
    "commission_rate": 0.05,
    "platform_fee_rate": 0.06,
    "initial_investment": 300000.0,
    "platform_subsidy_rate": 0.05,
    "price_elasticity": 1.5,
    "category_influence_factor": 1.0,
}
NUMERIC_PROMPTS = {
    "longitude": "Longitude (degrees)",
    "latitude": "Latitude (degrees)",
    "avg_item_price": "Average item price (CNY)",
    "daily_customers": "Daily customers (exposure base)",
    "conversion_rate": "Base order conversion rate (0-1)",
    "ingredient_cost_ratio": "Ingredient cost ratio (0-1)",
    "packaging_cost_ratio": "Packaging cost ratio (0-1)",
    "monthly_rent": "Monthly rent (CNY)",
    "monthly_labor_cost": "Monthly core labour cost (CNY)",
    "monthly_marketing_cost": "Monthly marketing cost (CNY)",
    "commission_rate": "Delivery commission rate (0-1)",
    "platform_fee_rate": "Platform fee rate (0-1)",
    "initial_investment": "Initial investment (CNY)",
    "platform_subsidy_rate": "Platform subsidy rate (0-1)",
    "price_elasticity": "Price elasticity coefficient",
    "category_influence_factor": "Category influence factor",
}


def _ask(label: str, default=None) -> str:
    suffix = f" [{default}]" if default not in (None, "") else ""
    try:
        raw = input(f"{label}{suffix}: ").strip()
    except EOFError:
        raise SystemExit("\nInput closed. Exiting.")
    if raw == "" and default is not None:
        return str(default)
    return raw


def _ask_float(label: str, default, field: str | None = None) -> float:
    while True:
        raw = _ask(label, default)
        try:
            value = float(raw)
        except ValueError:
            print("Please enter a number.")
            continue
        if field:
            message = check_value(field, value)
            if message:
                print(message)
                continue
        return value


def _ask_text(label: str, default=None, required: bool = False) -> str:
    while True:
        raw = _ask(label, default)
        if raw or not required:
            return raw
        print("This value is required.")


def _parse_categories(raw: str) -> dict:
    categories = {}
    for part in raw.split(","):
        if ":" not in part:
            continue
        name, value = part.rsplit(":", 1)
        try:
            ratio = float(value.strip().rstrip("%"))
        except ValueError:
            continue
        if value.strip().endswith("%") or ratio > 1:
            ratio /= 100.0
        if name.strip() and ratio > 0:
            categories[name.strip()] = ratio
    return normalize_categories(categories)


def _ask_categories(default: dict | None = None) -> dict:
    default_text = ", ".join(f"{k}:{v:.2f}" for k, v in (default or {}).items()) or None
    while True:
        raw = _ask("Categories as name:ratio pairs (e.g. main:0.5,beverage:0.2,snack:0.3)", default_text)
        categories = _parse_categories(raw)
        if categories:
            return categories
        print("Please provide at least one valid category.")


def _print_validation(project: Project) -> bool:
    errors, warnings = validate_project(project)
    for message in errors:
        print(f"[ERROR] {message}")
    for message in warnings:
        print(f"[WARN ] {message}")
    return not errors


def create_project_interactive(existing: Project | None = None) -> Project:
    """Prompt for all project parameters and return a new Project."""
    print("\n--- Create a new store project ---")
    base = existing or Project(
        name="", city="", area="", business_circle_type="residential",
        longitude=0.0, latitude=0.0, categories={"main": 1.0},
        avg_item_price=35.0, daily_customers=300.0, conversion_rate=0.35,
        ingredient_cost_ratio=0.33, packaging_cost_ratio=0.04,
        monthly_rent=20000.0, monthly_labor_cost=50000.0,
        monthly_marketing_cost=5000.0, commission_rate=0.05,
        platform_fee_rate=0.06, initial_investment=300000.0,
    )
    print("Benchmark types: " + ", ".join(BUSINESS_CIRCLE_TYPES))
    while True:
        name = _ask_text("Project name", base.name or None, required=True)
        city = _ask_text("City", base.city)
        area = _ask_text("Region / area", base.area)
        circle = _ask_text("Business district type", base.business_circle_type)
        values = {}
        for field, label in NUMERIC_PROMPTS.items():
            default = getattr(base, field) if existing else DEFAULT_PROJECT_VALUES[field]
            values[field] = _ask_float(
                f"{label} (benchmark {PARAMETER_RULES[field][2]})" if PARAMETER_RULES[field][2] is not None else label,
                default,
                field,
            )
        categories = _ask_categories(base.categories if existing else None)
        project = Project(
            name=name,
            city=city,
            area=area,
            business_circle_type=circle,
            categories=categories,
            **values,
        )
        if _print_validation(project):
            return project
        if _ask("Re-enter parameters? (y/n)", "y").lower().startswith("y"):
            continue
        return project


def edit_parameters(project: Project) -> Project:
    """Adjust key operational variables of the current project."""
    print("\n--- Adjust parameters ---")
    editable = list(EDITABLE_TEXT_FIELDS) + list(NUMERIC_PROMPTS) + ["categories"]
    print("Editable fields: " + ", ".join(editable))
    field = _ask("Field to change (blank to cancel)")
    if not field:
        return project
    if field not in editable:
        print("Unknown field.")
        return project
    if field == "categories":
        project.categories = _ask_categories(project.categories)
    elif field in EDITABLE_TEXT_FIELDS:
        setattr(project, field, _ask_text(field, getattr(project, field)))
    else:
        value = _ask_float(NUMERIC_PROMPTS[field], getattr(project, field), field)
        setattr(project, field, value)
    _print_validation(project)
    return project


def print_kpis(prediction: dict, results: dict) -> None:
    print("\n--- Key performance indicators ---")
    print(f"Average daily order volume : {results['predicted_daily_orders']:.2f}")
    print(f"Customer unit price        : {results['avg_item_price']:.2f} CNY")
    print(f"Gross profit margin        : {results['gross_profit_margin'] * 100:.2f}%")
    print(f"Monthly net profit         : {results['net_profit']:,.2f} CNY")
    payback = results["payback_period_months"]
    payback_text = f"{payback:.1f} months" if math.isfinite(payback) else "Never"
    print(f"Payback period             : {payback_text}")
    break_even = results["break_even_daily_orders"]
    be_text = f"{break_even:.2f} orders/day" if math.isfinite(break_even) else "N/A"
    print(f"Break-even daily orders    : {be_text}")
    curves = prediction["fluctuation_curves"]
    print(
        f"Fluctuation (weekday/weekend/holiday): "
        f"{curves['weekday']:.1f} / {curves['weekend']:.1f} / {curves['holiday']:.1f}"
    )


def print_sensitivity(sensitivity: dict) -> None:
    print("\n--- Sensitivity ranking (net profit swing, CNY/month) ---")
    for rank, (factor, swing) in enumerate(sensitivity["sensitivity_analysis"], start=1):
        print(f"{rank:>2}. {factor:<35} {swing:>14,.2f}")
    print("\n--- Improvement suggestions ---")
    for index, suggestion in enumerate(sensitivity["suggestions"], start=1):
        print(f"{index}. {suggestion}")


def run_analysis(project: Project) -> dict | None:
    errors, _ = validate_project(project)
    if errors:
        print("Please fix the following errors before analysis:")
        for message in errors:
            print(f"  - {message}")
        return None
    prediction = predict_daily_orders(project)
    results = analyze_costs_and_profits(project, prediction)
    results.update(perform_sensitivity_analysis(project, results))
    print_kpis(prediction, results)
    print_sensitivity(results)
    return results


def _import_csv_flow() -> list[Project]:
    path = _ask_text("CSV path", str(TEMPLATE_PATH))
    try:
        projects = import_projects_from_csv(path)
    except (FileNotFoundError, ValueError) as exc:
        print(f"Import failed: {exc}")
        return []
    print(f"Imported {len(projects)} project(s):")
    for project in projects:
        print(f"  - {project.name} ({project.city}, {project.area})")
    if projects and _ask("Save imported projects to the projects folder? (y/n)", "y").lower().startswith("y"):
        for project in projects:
            save_project(project)
        print("Saved.")
    return projects


def main() -> None:
    """Run the interactive command-line loop."""
    current: Project | None = None
    last_results: dict | None = None
    print(f"Templates: {TEMPLATE_PATH}")
    while True:
        print(MENU)
        if current is not None:
            print(f"Current project: {current.name}")
        choice = _ask("Select an option", "0")
        try:
            if choice == "1":
                current = create_project_interactive()
                last_results = None
                print(f"Project '{current.name}' created (not yet saved).")
            elif choice == "2":
                names = list_projects()
                if names:
                    print("Saved projects: " + ", ".join(names))
                else:
                    print("No saved projects found.")
                name = _ask_text("Project name or file path", required=True)
                current = load_project(name)
                last_results = None
                print(f"Loaded project '{current.name}'.")
            elif choice == "3":
                if current is None:
                    print("No project to save.")
                else:
                    print(f"Saved to {save_project(current)}")
            elif choice == "4":
                names = list_projects()
                print("Saved projects:" if names else "No saved projects found.")
                for name in names:
                    print(f"  - {name}")
            elif choice == "5":
                imported = _import_csv_flow()
                if imported and current is None:
                    current = imported[0]
                    last_results = None
                    print(f"Current project set to '{current.name}'.")
            elif choice == "6":
                if current is None:
                    print("Create or load a project first.")
                else:
                    current = edit_parameters(current)
                    last_results = None
            elif choice == "7":
                if current is None:
                    print("Create or load a project first.")
                else:
                    last_results = run_analysis(current)
            elif choice == "8":
                if current is None:
                    print("Create or load a project first.")
                else:
                    if last_results is None:
                        last_results = run_analysis(current)
                    if last_results is not None:
                        path = generate_md_report(current, last_results)
                        print(f"Report written to {path}")
                        print(f"Chart written to {EVALUATION_DIR}")
            elif choice == "0":
                print("Goodbye.")
                return
            else:
                print("Unknown option.")
        except FileNotFoundError as exc:
            print(f"Error: {exc}")
        except (ValueError, KeyError, TypeError) as exc:
            print(f"Error: {exc}")


if __name__ == "__main__":
    main()
