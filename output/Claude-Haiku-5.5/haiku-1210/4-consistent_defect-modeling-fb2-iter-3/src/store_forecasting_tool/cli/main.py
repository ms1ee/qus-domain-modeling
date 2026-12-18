"""Interactive command-line interface for the store forecasting tool."""
from __future__ import annotations

import dataclasses
import math
import sys
from typing import Optional

from ..analysis.cost_analyzer import (
    perform_sensitivity_analysis,
    run_full_analysis,
)
from ..core.benchmarks import benchmark_warnings
from ..core.csv_importer import TEMPLATE_PATH, import_project_from_csv
from ..core.project_models import (
    DEFAULT_CATEGORY_INFLUENCE,
    DEFAULT_PRICE_ELASTICITY,
    DEFAULT_SUBSIDY_RATE,
    PROJECTS_DIR,
    Project,
    consistency_warnings,
    list_project_files,
    load_project,
    parse_category_string,
    save_project,
)
from .report_generator import generate_md_report

MENU = """
==== Satellite Store Business Planning and Forecasting ====
 1. Create a new project
 2. Load a project (JSON)
 3. Save current project (JSON)
 4. Import project from CSV template
 5. Analyze current project
 6. Adjust operational parameters
 7. Export feasibility report (Markdown)
 0. Exit
"""

ADJUSTABLE = {
    "1": ("subsidy_rate", "Platform subsidy rate (0-0.5)", 0.0, 0.5),
    "2": ("price_elasticity", "Price elasticity coefficient (0-5)", 0.0, 5.0),
    "3": ("category_influence_factor", "Category influence factor (0.5-2.0)", 0.5, 2.0),
    "4": ("daily_customers", "Daily passing customers", 0.0, None),
    "5": ("avg_item_price", "Average item price", 0.01, None),
    "6": ("categories", "Category proportions", None, None),
}


def _ask(prompt: str, default: Optional[object] = None) -> str:
    suffix = f" [{default}]" if default is not None else ""
    raw = input(f"{prompt}{suffix}: ").strip()
    if not raw and default is not None:
        return str(default)
    return raw


def _ask_float(prompt: str, default: Optional[float] = None,
               low: Optional[float] = None, high: Optional[float] = None) -> float:
    while True:
        raw = _ask(prompt, default)
        try:
            value = float(raw)
        except ValueError:
            print("  Please enter a number.")
            continue
        if low is not None and value < low:
            print(f"  Value must be at least {low:g}.")
            continue
        if high is not None and value > high:
            print(f"  Value must be at most {high:g}.")
            continue
        return value


def _format_categories(categories: dict) -> str:
    return ",".join(f"{name}:{ratio:g}" for name, ratio in categories.items())


def _ask_categories(default: Optional[dict] = None) -> dict:
    print("Enter category proportions as name:ratio pairs separated by commas (ratios sum to 1).")
    print("Example: Staple:0.5,Drinks:0.3,Snacks:0.2")
    default_text = _format_categories(default) if default else None
    while True:
        raw = _ask("Categories", default_text)
        try:
            categories = parse_category_string(raw)
        except ValueError as exc:
            print(f"  {exc}")
            continue
        total = sum(categories.values())
        if abs(total - 1.0) > 0.01:
            print(f"  Proportions must sum to 1 (current sum {total:.3f}).")
            continue
        return categories


def _print_warnings(project: Project) -> None:
    for message in benchmark_warnings(project) + consistency_warnings(project):
        print(f"WARNING: {message}")


def _create_project() -> Optional[Project]:
    print("\n-- New project --")
    name = _ask("Project (store) name")
    city = _ask("City")
    area = _ask("Region / area")
    print("Business district types: commercial, business, office, mixed, campus, residential, tourist, transit")
    circle_type = _ask("Business district type", "commercial")
    longitude = _ask_float("Longitude (-180 to 180)", low=-180, high=180)
    latitude = _ask_float("Latitude (-90 to 90)", low=-90, high=90)
    categories = _ask_categories()
    avg_price = _ask_float("Average item price", low=0.01)
    daily_customers = _ask_float("Daily passing customers (exposure base)", low=0)
    conversion = _ask_float("In-store conversion rate (0-1, e.g. 0.25)", 0.25, 0, 1)
    ingredient = _ask_float("Ingredient cost ratio (0-1, e.g. 0.32)", 0.32, 0, 1)
    packaging = _ask_float("Packaging cost ratio (0-0.5, e.g. 0.05)", 0.05, 0, 0.5)
    rent = _ask_float("Monthly rent", low=0)
    labor = _ask_float("Monthly labor cost", low=0)
    marketing = _ask_float("Monthly marketing / promotion cost", low=0)
    commission = _ask_float("Delivery commission rate (0-0.5, e.g. 0.18)", 0.18, 0, 0.5)
    platform_fee = _ask_float("Platform fee rate (0-0.5, e.g. 0.03)", 0.03, 0, 0.5)
    investment = _ask_float("Initial investment", low=0)
    subsidy = _ask_float("Platform subsidy rate (0-0.5)", DEFAULT_SUBSIDY_RATE, 0, 0.5)
    elasticity = _ask_float("Price elasticity coefficient (0-5)", DEFAULT_PRICE_ELASTICITY, 0, 5)
    influence = _ask_float("Category influence factor (0.5-2.0)", DEFAULT_CATEGORY_INFLUENCE, 0.5, 2.0)
    try:
        project = Project(
            name=name,
            city=city,
            area=area,
            business_circle_type=circle_type,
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
    except ValueError as exc:
        print(f"Invalid project: {exc}")
        return None
    _print_warnings(project)
    print(f"Project '{project.name}' created.")
    return project


def _load_project_interactive() -> Optional[Project]:
    files = list_project_files()
    if files:
        print(f"Projects in {PROJECTS_DIR}:")
        for i, path in enumerate(files, start=1):
            print(f"  {i}. {path.name}")
    else:
        print(f"No project files found in {PROJECTS_DIR}.")
    raw = _ask("Enter project number or JSON file path")
    if not raw:
        return None
    path = None
    if raw.isdigit() and files and 1 <= int(raw) <= len(files):
        path = files[int(raw) - 1]
    else:
        path = raw
    try:
        project = load_project(path)
    except (OSError, ValueError, TypeError) as exc:
        print(f"Could not load project: {exc}")
        return None
    _print_warnings(project)
    print(f"Loaded project '{project.name}'.")
    return project


def _import_csv_interactive() -> Optional[Project]:
    raw = _ask("CSV file path", str(TEMPLATE_PATH))
    try:
        project = import_project_from_csv(raw)
    except (OSError, ValueError) as exc:
        print(f"Import failed: {exc}")
        return None
    _print_warnings(project)
    print(f"Imported project '{project.name}' from CSV.")
    return project


def _compute_results(project: Project) -> dict:
    results = run_full_analysis(project)
    results.update(perform_sensitivity_analysis(project, results))
    return results


def _print_results(project: Project, results: dict) -> None:
    payback = results["payback_period_months"]
    print(f"\n==== Results for '{project.name}' ====")
    print(f"Average daily order volume : {results['predicted_daily_orders']:.1f}")
    print(f"Customer unit price        : {results['avg_item_price']:.2f}")
    print(f"Gross profit margin        : {results['gross_profit_margin'] * 100:.2f}%")
    print(f"Monthly net profit         : {results['net_profit']:,.2f}")
    print("Payback period (months)    : " + (
        "never (no positive net profit)" if not math.isfinite(payback) else f"{payback:.1f}"))
    be = results["break_even_daily_orders"]
    print("Break-even daily orders    : " + ("n/a" if not math.isfinite(be) else f"{be:.1f}"))
    print("\nSensitivity ranking (impact on monthly net profit of a +/-10% change):")
    for rank, (name, impact) in enumerate(results["sensitivity_analysis"], start=1):
        print(f"  {rank:2d}. {name:<28} {impact:,.2f}")
    print("\nImprovement suggestions:")
    for i, suggestion in enumerate(results["suggestions"], start=1):
        print(f"  {i}. {suggestion}")


def _adjust_parameters(project: Project) -> Project:
    print("\nAdjustable parameters:")
    for key, (attr, label, _, _) in ADJUSTABLE.items():
        print(f"  {key}. {label} (current: {_current_text(project, attr)})")
    choice = _ask("Select parameter (blank to cancel)")
    if choice not in ADJUSTABLE:
        return project
    attr, label, low, high = ADJUSTABLE[choice]
    if attr == "categories":
        value = _ask_categories(project.categories)
    else:
        current = float(getattr(project, attr))
        value = _ask_float(label, current, low, high)
    try:
        updated = dataclasses.replace(project, **{attr: value})
    except ValueError as exc:
        print(f"Rejected: {exc}")
        return project
    _print_warnings(updated)
    print(f"Updated {attr}.")
    return updated


def _current_text(project: Project, attr: str) -> str:
    value = getattr(project, attr)
    if attr == "categories":
        return _format_categories(value)
    return f"{value:g}"


def main(argv: Optional[list] = None) -> int:
    current: Optional[Project] = None
    try:
        while True:
            print(MENU)
            if current is not None:
                print(f"Current project: {current.name}")
            choice = _ask("Select an option", "5")
            if choice == "0":
                print("Goodbye.")
                return 0
            elif choice == "1":
                project = _create_project()
                if project is not None:
                    current = project
            elif choice == "2":
                project = _load_project_interactive()
                if project is not None:
                    current = project
            elif choice == "3":
                if current is None:
                    print("No project loaded.")
                else:
                    path = save_project(current)
                    print(f"Saved to {path}")
            elif choice == "4":
                project = _import_csv_interactive()
                if project is not None:
                    current = project
            elif choice == "5":
                if current is None:
                    print("No project loaded.")
                else:
                    _print_results(current, _compute_results(current))
            elif choice == "6":
                if current is None:
                    print("No project loaded.")
                else:
                    current = _adjust_parameters(current)
            elif choice == "7":
                if current is None:
                    print("No project loaded.")
                else:
                    results = _compute_results(current)
                    path = generate_md_report(current, results)
                    print(f"Feasibility report written to {path}")
            else:
                print("Unknown option.")
    except (EOFError, KeyboardInterrupt):
        print("\nExiting.")
        return 0


if __name__ == "__main__":
    sys.exit(main())
