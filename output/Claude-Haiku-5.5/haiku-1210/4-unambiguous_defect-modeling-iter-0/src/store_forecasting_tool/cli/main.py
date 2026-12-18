"""Interactive command-line interface for the store planning tool."""

from __future__ import annotations

import math
from typing import List, Optional, Tuple

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.csv_importer import import_projects_from_csv
from ..core.project_models import Project
from ..core.project_store import (
    PROJECTS_DIR,
    list_project_files,
    load_project,
    save_project,
)
from ..core.validators import NUMERIC_RANGES, check_range, validate_project
from .report_generator import EVALUATION_DIR, generate_md_report

# (attribute, label, default value) for numeric parameters.
NUMERIC_PARAMS: List[Tuple[str, str, float]] = [
    ("longitude", "Longitude", 0.0),
    ("latitude", "Latitude", 0.0),
    ("avg_item_price", "Average item price (currency/order)", 30.0),
    ("daily_customers", "Daily exposure (potential customers/day)", 500.0),
    ("conversion_rate", "In-store conversion rate (0-1)", 0.30),
    ("ingredient_cost_ratio", "Ingredient cost ratio (0-1)", 0.30),
    ("packaging_cost_ratio", "Packaging cost ratio (0-1)", 0.05),
    ("commission_rate", "Commission rate (0-1)", 0.02),
    ("platform_fee_rate", "Platform fee rate (0-1)", 0.10),
    ("monthly_rent", "Monthly rent", 20000.0),
    ("monthly_labor_cost", "Monthly core labor cost", 45000.0),
    ("monthly_marketing_cost", "Monthly promotion cost", 5000.0),
    ("initial_investment", "Initial investment", 600000.0),
    ("platform_subsidy_rate", "Platform subsidy rate (0-1)", 0.05),
    ("price_elasticity", "Price elasticity coefficient", 1.5),
    ("category_influence_factor", "Category influence factor", 1.0),
]
DEFAULT_CATEGORIES = {"Staple": 0.4, "Snack": 0.3, "Beverage": 0.3}

MENU = """
==== Satellite Store Planning Tool ====
 1. Create new project
 2. Load project (JSON)
 3. Save current project
 4. Edit project parameters
 5. Import projects from CSV
 6. Run analysis and show results
 7. Export feasibility report (Markdown)
 8. List saved projects
 0. Exit
"""


def _prompt(label: str, default: Optional[str] = None) -> str:
    suffix = f" [{default}]" if default not in (None, "") else ""
    value = input(f"{label}{suffix}: ").strip()
    if value:
        return value
    return "" if default is None else str(default)


def _prompt_number(label: str, default: float, field: Optional[str] = None) -> float:
    while True:
        raw = _prompt(label, f"{default:g}")
        try:
            value = float(raw)
            if field:
                value = check_range(field, value)
            return value
        except ValueError as exc:
            print(f"  Invalid input: {exc}")


def _parse_category_text(text: str) -> dict:
    categories = {}
    for part in text.split(";"):
        part = part.strip()
        if not part:
            continue
        if ":" not in part:
            raise ValueError(f"'{part}' must be written as name:ratio")
        name, ratio_text = part.split(":", 1)
        ratio = float(ratio_text.strip())
        if not 0.0 <= ratio <= 1.0:
            raise ValueError(f"ratio for '{name.strip()}' must be between 0 and 1")
        categories[name.strip()] = ratio
    if not categories:
        raise ValueError("at least one category is required")
    return categories


def _prompt_categories(default: dict) -> dict:
    default_text = ";".join(f"{k}:{v:g}" for k, v in default.items())
    while True:
        raw = _prompt("Category composition (name:ratio;name:ratio)", default_text)
        try:
            categories = _parse_category_text(raw)
        except ValueError as exc:
            print(f"  Invalid input: {exc}")
            continue
        total = sum(categories.values())
        if abs(total - 1.0) > 0.01:
            print(f"  Warning: category proportions sum to {total:.1%}, expected 100%.")
        return categories


def _fmt(value: float, digits: int = 2) -> str:
    if value is None or not math.isfinite(float(value)):
        return "N/A"
    return f"{float(value):,.{digits}f}"


def _create_project_interactive() -> Project:
    print("\n-- Create new project --")
    name = _prompt("Store name", "New Store")
    city = _prompt("City", "Shanghai")
    area = _prompt("Region", "Pudong")
    business_type = _prompt("Business district type (commercial/office/residential/university/tourist/...)", "commercial")
    values = {}
    for attr, label, default in NUMERIC_PARAMS:
        values[attr] = _prompt_number(label, default, field=attr)
    categories = _prompt_categories(DEFAULT_CATEGORIES)
    project = Project(
        name=name,
        city=city,
        area=area,
        business_circle_type=business_type,
        longitude=values["longitude"],
        latitude=values["latitude"],
        categories=categories,
        avg_item_price=values["avg_item_price"],
        daily_customers=values["daily_customers"],
        conversion_rate=values["conversion_rate"],
        ingredient_cost_ratio=values["ingredient_cost_ratio"],
        packaging_cost_ratio=values["packaging_cost_ratio"],
        monthly_rent=values["monthly_rent"],
        monthly_labor_cost=values["monthly_labor_cost"],
        monthly_marketing_cost=values["monthly_marketing_cost"],
        commission_rate=values["commission_rate"],
        platform_fee_rate=values["platform_fee_rate"],
        initial_investment=values["initial_investment"],
    )
    for attr in ("platform_subsidy_rate", "price_elasticity", "category_influence_factor"):
        setattr(project, attr, values[attr])
    return project


def _edit_project(project: Project) -> None:
    items = [(attr, label) for attr, label, _ in NUMERIC_PARAMS]
    items.append(("categories", "Category composition"))
    print("\n-- Editable parameters --")
    for index, (attr, label) in enumerate(items, start=1):
        current = project.categories if attr == "categories" else getattr(project, attr)
        print(f"{index:>3}. {label}: {current}")
    choice = _prompt("Parameter number to change (blank to cancel)")
    if not choice:
        return
    try:
        index = int(choice)
        attr, label = items[index - 1]
    except (ValueError, IndexError):
        print("  Invalid selection.")
        return
    if attr == "categories":
        project.categories = _prompt_categories(project.categories)
        return
    default = float(getattr(project, attr))
    new_value = _prompt_number(label, default, field=attr)
    setattr(project, attr, new_value)
    print(f"  {label} set to {new_value:g}")


def _analyze(project: Project) -> Tuple[dict, dict, List[str]]:
    warnings = validate_project(project)
    prediction = predict_daily_orders(project)
    results = analyze_costs_and_profits(project, prediction)
    results.update(perform_sensitivity_analysis(project, results))
    return prediction, results, warnings


def _print_results(project: Project, prediction: dict, results: dict, warnings: List[str]) -> None:
    print(f"\n==== Results: {project.name} ====")
    for warning in warnings:
        print(f"  [warning] {warning}")
    print("Key performance indicators:")
    print(f"  Average daily order volume : {_fmt(results['predicted_daily_orders'])} orders/day")
    print(f"  Customer unit price        : {_fmt(results['effective_unit_price'])}")
    print(f"  Gross profit margin        : {_fmt(results['gross_profit_margin'] * 100)}%")
    print(f"  Net profit (monthly)       : {_fmt(results['net_profit'])}")
    payback = results["payback_period_months"]
    payback_text = "never pays back" if not math.isfinite(payback) else f"{payback:.1f} months"
    print(f"  Payback period             : {payback_text}")
    print(f"  Break-even volume          : {_fmt(results['break_even_daily_orders'])} orders/day")
    print("Order volume fluctuation:")
    for period in prediction["time_period_volumes"]:
        print(f"  {period['period_type']:<8}: {_fmt(period['order_volume'])} orders/day "
              f"({period['fluctuation_rate']:+.1%})")
    print("Sensitivity ranking (profit swing per +/-10% change):")
    for rank, (factor, score) in enumerate(results["sensitivity_analysis"], start=1):
        print(f"  {rank:>2}. {factor:<28} {score:.4f}")
    print("Improvement suggestions:")
    for index, text in enumerate(results["suggestions"], start=1):
        print(f"  {index}. {text}")


def _analyze_current(current: Optional[Project]) -> Tuple[Optional[Project], Optional[dict]]:
    if current is None:
        print("No project loaded. Create, load or import a project first.")
        return None, None
    try:
        prediction, results, warnings = _analyze(current)
    except ValueError as exc:
        print(f"Validation failed: {exc}")
        return current, None
    _print_results(current, prediction, results, warnings)
    return current, results


def main(argv: Optional[List[str]] = None) -> int:
    current: Optional[Project] = None
    last_results: Optional[dict] = None
    try:
        while True:
            print(MENU)
            if current is not None:
                print(f"Current project: {current.name} ({current.city}/{current.area})")
            choice = _prompt("Select an option", "0")
            if choice == "1":
                try:
                    current = _create_project_interactive()
                    validate_project(current)
                    print(f"Project '{current.name}' created (not yet saved).")
                except ValueError as exc:
                    print(f"Project rejected: {exc}")
                    current = None
            elif choice == "2":
                path = _prompt("Project file path or name")
                try:
                    current = load_project(path)
                    print(f"Loaded project '{current.name}' from {current.file_path}")
                except (FileNotFoundError, ValueError) as exc:
                    print(f"Load failed: {exc}")
            elif choice == "3":
                if current is None:
                    print("No project to save.")
                else:
                    try:
                        validate_project(current)
                        path = save_project(current, _prompt("Save path (blank for default)") or None)
                        print(f"Saved to {path}")
                    except ValueError as exc:
                        print(f"Save rejected: {exc}")
            elif choice == "4":
                if current is None:
                    print("No project loaded.")
                else:
                    _edit_project(current)
            elif choice == "5":
                path = _prompt("CSV file path")
                try:
                    projects, record = import_projects_from_csv(path)
                    print(f"Import {record['status']}: {record['imported_count']}/{record['row_count']} rows")
                    for error in record["errors"]:
                        print(f"  [error] {error}")
                    for key, value in record["key_metrics"].items():
                        print(f"  {key}: {_fmt(value)}")
                    saved = []
                    for project in projects:
                        try:
                            validate_project(project)
                            saved.append(save_project(project))
                        except ValueError as exc:
                            print(f"  Skipped '{project.name}': {exc}")
                    print(f"Saved {len(saved)} project(s) to {PROJECTS_DIR}")
                    if projects:
                        current = projects[0]
                        print(f"Current project set to '{current.name}'.")
                except (OSError, ValueError) as exc:
                    print(f"Import failed: {exc}")
            elif choice == "6":
                current, last_results = _analyze_current(current)
            elif choice == "7":
                if current is None:
                    print("No project loaded.")
                else:
                    if last_results is None:
                        try:
                            _, last_results, _ = _analyze(current)
                        except ValueError as exc:
                            print(f"Validation failed: {exc}")
                            continue
                    path = generate_md_report(current, last_results)
                    print(f"Report written to {path}")
                    print(f"Chart directory: {EVALUATION_DIR}")
            elif choice == "8":
                files = list_project_files()
                if not files:
                    print(f"No saved projects in {PROJECTS_DIR}")
                for path in files:
                    print(f"  {path.name}")
            elif choice == "0":
                print("Goodbye.")
                return 0
            else:
                print("Unknown option.")
    except (EOFError, KeyboardInterrupt):
        print("\nExiting.")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
