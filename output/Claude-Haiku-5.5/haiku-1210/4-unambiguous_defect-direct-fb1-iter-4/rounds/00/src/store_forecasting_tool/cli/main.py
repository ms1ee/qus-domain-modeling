"""Interactive command-line interface for the store forecasting tool."""
from __future__ import annotations

import json
import sys

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.project_io import (
    PROJECTS_DIR,
    TEMPLATE_PATH,
    import_projects_from_csv,
    list_projects,
    load_project,
    parse_category_text,
    save_project,
)
from ..core.project_models import Project
from ..core.validators import RANGE_RULES, describe_benchmarks, validate_project
from .report_generator import EVALUATION_DIR, generate_md_report

NUMERIC_PROMPTS = [
    ("longitude", "Longitude (degrees)", 121.47),
    ("latitude", "Latitude (degrees)", 31.23),
    ("avg_item_price", "Average item price (CNY)", 35.0),
    ("daily_customers", "Daily exposed customers (foot traffic)", 500.0),
    ("conversion_rate", "Exposure-to-visit conversion rate", 0.15),
    ("ingredient_cost_ratio", "Ingredient cost ratio (share of revenue)", 0.32),
    ("packaging_cost_ratio", "Packaging cost ratio (share of revenue)", 0.04),
    ("monthly_rent", "Monthly rent (CNY)", 30000.0),
    ("monthly_labor_cost", "Monthly core personnel labor cost (CNY)", 45000.0),
    ("monthly_marketing_cost", "Monthly promotional expenses (CNY)", 5000.0),
    ("commission_rate", "Platform commission rate (share of revenue)", 0.05),
    ("platform_fee_rate", "Payment/platform fee rate (share of revenue)", 0.02),
    ("initial_investment", "Initial investment (CNY)", 400000.0),
    ("subsidy_rate", "Platform subsidy rate", 0.05),
    ("price_elasticity", "Price elasticity coefficient", 1.5),
    ("category_influence", "Category influence factor", 1.0),
]

DEFAULT_CATEGORIES = "Main dishes:0.5,Sides:0.2,Drinks:0.3"
MENU = """
==================== Store Forecasting Tool ====================
 1. Create new project
 2. Load project (name or JSON path)
 3. Save current project (JSON)
 4. Import projects from CSV (bulk)
 5. Adjust operational parameters
 6. Run forecast and cost analysis
 7. Export feasibility report (Markdown)
 8. Show industry benchmarks
 0. Exit
"""


def prompt_text(label: str, default: str | None = None) -> str:
    """Prompt for a non-empty text value."""
    suffix = f" [{default}]" if default else ""
    while True:
        raw = input(f"{label}{suffix}: ").strip()
        if not raw and default:
            return default
        if raw:
            return raw
        print("  A value is required.")


def prompt_number(label: str, low: float, high: float, default: float | None = None) -> float:
    """Prompt for a number inside ``[low, high]``."""
    suffix = f" [{default}]" if default is not None else ""
    while True:
        raw = input(f"{label} ({low} to {high}){suffix}: ").strip()
        if not raw and default is not None:
            return float(default)
        try:
            value = float(raw)
        except ValueError:
            print("  Please enter a number.")
            continue
        if not low <= value <= high:
            print(f"  Value must be between {low} and {high}.")
            continue
        return value


def prompt_yes_no(label: str) -> bool:
    """Prompt for a yes/no answer."""
    while True:
        raw = input(f"{label} (y/n): ").strip().lower()
        if raw in ("y", "yes"):
            return True
        if raw in ("n", "no"):
            return False
        print("  Please answer y or n.")


def prompt_categories(default: str = DEFAULT_CATEGORIES) -> dict[str, float]:
    """Prompt for category composition; ratios must sum to 1."""
    while True:
        raw = input(f"Category composition as name:ratio pairs [{default}]: ").strip() or default
        try:
            categories = parse_category_text(raw)
        except ValueError as exc:
            print(f"  {exc}")
            continue
        total = sum(categories.values())
        if not categories or abs(total - 1.0) > 0.01:
            print(f"  Category ratios must sum to 1.0 (current sum: {total:.3f}).")
            continue
        return categories


def run_analysis(project: Project) -> dict:
    """Run prediction, cost analysis and sensitivity analysis; return the merged results."""
    prediction = predict_daily_orders(project)
    analysis = analyze_costs_and_profits(project, prediction)
    analysis.update(perform_sensitivity_analysis(project, analysis))
    return analysis


def print_kpis(project: Project, analysis: dict) -> None:
    """Print key performance indicators for a project."""
    import math

    payback = analysis["payback_period_months"]
    payback_text = "never pays back" if not math.isfinite(payback) else f"{payback:.1f} months"
    be = analysis["break_even_daily_orders"]
    be_text = f"{be:.1f}" if math.isfinite(be) else "not reachable"
    print(f"\n--- KPIs for '{project.name}' ---")
    print(f"  Average daily orders      : {analysis['predicted_daily_orders']:.1f}")
    print(f"  Customer unit price       : {analysis['avg_item_price']:.2f}")
    print(f"  Gross profit margin       : {analysis['gross_profit_margin']:.2f}%")
    print(f"  Monthly net profit        : {analysis['net_profit']:,.2f}")
    print(f"  Payback period            : {payback_text}")
    print(f"  Break-even daily orders   : {be_text}")
    print("  Suggestions:")
    for index, text in enumerate(analysis.get("suggestions", []), start=1):
        print(f"    {index}. {text}")


def create_project_interactive() -> Project | None:
    """Collect project data interactively, validate it and return the project or None."""
    print("\n--- New project ---")
    name = prompt_text("Project name")
    city = prompt_text("City")
    area = prompt_text("Region / area")
    circle = prompt_text(
        "Business district type (commercial, office, residential, university, tourist, transport hub, ...)"
    )
    values: dict[str, float] = {}
    for field_name, label, default in NUMERIC_PROMPTS:
        low, high = RANGE_RULES[field_name]
        values[field_name] = prompt_number(label, low, high, default)
    categories = prompt_categories()

    project = Project(
        name=name,
        city=city,
        area=area,
        business_circle_type=circle,
        categories=categories,
        **values,
    )
    errors, warnings = validate_project(project)
    for warning in warnings:
        print(f"  Warning: {warning}")
    if errors:
        for error in errors:
            print(f"  Error: {error}")
        print("Project rejected. Please re-enter the data.")
        return None
    if warnings and not prompt_yes_no("Benchmark/consistency warnings found. Keep this project"):
        return None
    return project


def edit_parameters(project: Project) -> None:
    """Adjust subsidy, elasticity, category influence and category composition."""
    print("\n--- Adjust operational parameters ---")
    print(f"  Current subsidy rate      : {project.subsidy_rate}")
    print(f"  Current price elasticity  : {project.price_elasticity}")
    print(f"  Current category influence: {project.category_influence}")
    project.subsidy_rate = prompt_number(
        "Platform subsidy rate", *RANGE_RULES["subsidy_rate"], default=project.subsidy_rate
    )
    project.price_elasticity = prompt_number(
        "Price elasticity coefficient", *RANGE_RULES["price_elasticity"], default=project.price_elasticity
    )
    project.category_influence = prompt_number(
        "Category influence factor", *RANGE_RULES["category_influence"], default=project.category_influence
    )
    if prompt_yes_no("Change category composition"):
        default_text = ",".join(f"{k}:{v}" for k, v in project.categories.items())
        project.categories = prompt_categories(default_text)
    errors, warnings = validate_project(project)
    for warning in warnings:
        print(f"  Warning: {warning}")
    for error in errors:
        print(f"  Error: {error}")


def import_csv_interactive() -> list[Project]:
    """Bulk import projects from CSV, print key metrics and optionally save them."""
    path = prompt_text(f"CSV file path (template: {TEMPLATE_PATH})", str(TEMPLATE_PATH))
    projects = import_projects_from_csv(path)
    print(f"Imported {len(projects)} store(s).")
    for project in projects:
        analysis = run_analysis(project)
        print(
            f"  {project.name}: daily orders {analysis['predicted_daily_orders']:.1f}, "
            f"monthly net profit {analysis['net_profit']:,.2f}, "
            f"gross margin {analysis['gross_profit_margin']:.2f}%"
        )
    if projects and prompt_yes_no(f"Save imported projects to {PROJECTS_DIR}"):
        for project in projects:
            save_project(project)
        print("Projects saved.")
    return projects


def main(argv: list[str] | None = None) -> int:
    """Run the interactive menu loop. Returns an exit code."""
    _ = sys.argv[1:] if argv is None else argv
    current: Project | None = None
    print("Satellite Store Business Planning and Forecasting System")

    while True:
        print(MENU)
        try:
            choice = input("Select an option: ").strip()
            if choice == "1":
                project = create_project_interactive()
                if project is not None:
                    current = project
                    print(f"Project '{current.name}' is now active.")
                    if prompt_yes_no("Save this project to JSON"):
                        print(f"Saved to {save_project(current)}")
            elif choice == "2":
                print("Saved projects:", ", ".join(list_projects()) or "none")
                source = prompt_text("Project name or JSON file path")
                current = load_project(source)
                print(f"Loaded project '{current.name}'.")
            elif choice == "3":
                if current is None:
                    print("No active project.")
                    continue
                print(f"Saved to {save_project(current)}")
            elif choice == "4":
                projects = import_csv_interactive()
                if projects:
                    current = projects[0]
                    print(f"First imported store '{current.name}' is now active.")
            elif choice == "5":
                if current is None:
                    print("No active project.")
                    continue
                edit_parameters(current)
            elif choice == "6":
                if current is None:
                    print("No active project.")
                    continue
                print_kpis(current, run_analysis(current))
            elif choice == "7":
                if current is None:
                    print("No active project.")
                    continue
                report_path = generate_md_report(current, run_analysis(current))
                print(f"Report written to {report_path}")
                print(f"Charts written to {EVALUATION_DIR}")
            elif choice == "8":
                print("\nIndustry benchmarks:")
                for line in describe_benchmarks():
                    print(f"  {line}")
            elif choice == "0":
                print("Goodbye.")
                return 0
            else:
                print("Unknown option.")
        except (ValueError, FileNotFoundError, KeyError, json.JSONDecodeError) as exc:
            print(f"Error: {exc}")
        except (EOFError, KeyboardInterrupt):
            print("\nExiting.")
            return 0


if __name__ == "__main__":
    sys.exit(main())
