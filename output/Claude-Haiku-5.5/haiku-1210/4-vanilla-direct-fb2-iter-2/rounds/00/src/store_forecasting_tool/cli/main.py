"""Interactive command-line interface for the store forecasting tool."""

from __future__ import annotations

import dataclasses
from pathlib import Path
from typing import Dict, Optional, Tuple

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.csv_importer import TEMPLATE_PATH, import_projects_from_csv
from ..core.project_models import (
    DEFAULT_CATEGORY_INFLUENCE,
    DEFAULT_PRICE_ELASTICITY,
    DEFAULT_SUBSIDY_RATE,
    Project,
)
from ..core.project_storage import PROJECTS_DIR, list_projects, load_project, save_project
from ..core.validation import validate_project
from .report_generator import EVALUATION_DIR, generate_md_report

MENU = """
==== Satellite Store Business Planning & Forecasting ====
 1. Create a new project
 2. Load a project
 3. Save current project
 4. Import projects from CSV (template: src/data/template.csv)
 5. Adjust parameters (subsidy, elasticity, category factor, category mix)
 6. Validate current project
 7. Show KPIs, forecast and suggestions
 8. Export feasibility report (Markdown)
 9. List saved projects
 0. Exit
"""


def _prompt(label: str, cast=str, default=None):
    suffix = f" [{default}]" if default is not None and default != "" else ""
    while True:
        raw = input(f"{label}{suffix}: ").strip()
        if raw == "" and default is not None:
            return default
        if raw == "":
            print("A value is required.")
            continue
        try:
            return cast(raw)
        except ValueError:
            print("Invalid value, please try again.")


def _parse_categories(text: str) -> Dict[str, float]:
    categories: Dict[str, float] = {}
    for part in text.split(","):
        part = part.strip()
        if not part:
            continue
        if ":" not in part:
            raise ValueError(f"Expected 'name:ratio', got '{part}'")
        name, ratio = part.split(":", 1)
        value = float(ratio.strip().rstrip("%"))
        if ratio.strip().endswith("%") or value > 1:
            value /= 100.0
        categories[name.strip()] = value
    if not categories:
        raise ValueError("At least one category is required")
    return categories


def _create_project() -> Project:
    print("\nEnter project data (ratios as fractions, e.g. 0.35 or 35%).")
    name = _prompt("Project name")
    city = _prompt("City")
    area = _prompt("Region / area")
    circle = _prompt("Business district type (commercial/office/residential/university/tourist/transport/mixed)")
    longitude = _prompt("Longitude", float, 0.0)
    latitude = _prompt("Latitude", float, 0.0)
    while True:
        try:
            categories = _parse_categories(
                _prompt("Category mix as name:ratio pairs", str, "main:0.5,snack:0.3,beverage:0.2")
            )
            break
        except ValueError as exc:
            print(f"Invalid categories: {exc}")
    avg_price = _prompt("Average item price", float, 25.0)
    daily_customers = _prompt("Daily exposed customers (exposure base)", float, 400.0)
    conversion = _prompt("Order conversion rate (benchmark 10%-45%)", float, 0.30)
    ingredient = _prompt("Ingredient cost ratio (benchmark 28%-38%)", float, 0.32)
    packaging = _prompt("Packaging cost ratio (benchmark 2%-6%)", float, 0.04)
    rent = _prompt("Monthly rent", float, 15000.0)
    labor = _prompt("Monthly core labor cost", float, 30000.0)
    marketing = _prompt("Monthly marketing cost", float, 5000.0)
    commission = _prompt("Commission rate (benchmark 0%-10%)", float, 0.05)
    platform = _prompt("Platform fee rate (benchmark 0%-6%)", float, 0.03)
    investment = _prompt("Initial investment", float, 300000.0)
    subsidy = _prompt("Platform subsidy rate", float, DEFAULT_SUBSIDY_RATE)
    elasticity = _prompt("Price elasticity coefficient", float, DEFAULT_PRICE_ELASTICITY)
    category_factor = _prompt("Category influence factor", float, DEFAULT_CATEGORY_INFLUENCE)

    def _ratio(value: float) -> float:
        return value / 100.0 if value > 1 else value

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
        conversion_rate=_ratio(conversion),
        ingredient_cost_ratio=_ratio(ingredient),
        packaging_cost_ratio=_ratio(packaging),
        monthly_rent=rent,
        monthly_labor_cost=labor,
        monthly_marketing_cost=marketing,
        commission_rate=_ratio(commission),
        platform_fee_rate=_ratio(platform),
        initial_investment=investment,
        subsidy_rate=_ratio(subsidy),
        price_elasticity=elasticity,
        category_influence_factor=category_factor,
    )


def _print_validation(project: Project) -> None:
    errors, warnings = validate_project(project)
    if not errors and not warnings:
        print("Validation passed with no issues.")
    for error in errors:
        print(f"  [ERROR]   {error}")
    for warning in warnings:
        print(f"  [WARNING] {warning}")


def _analyze(project: Project) -> Tuple[Dict, Dict]:
    prediction = predict_daily_orders(project)
    results = analyze_costs_and_profits(project, prediction)
    results.update(perform_sensitivity_analysis(project, results))
    return prediction, results


def _show_results(project: Project) -> None:
    prediction, results = _analyze(project)
    print(f"\n--- KPIs for '{project.name}' ---")
    print(f"Average daily orders      : {results['predicted_daily_orders']:.1f}")
    print(f"Customer unit price       : {results['avg_item_price']:.2f}")
    print(f"Gross profit margin       : {results['gross_profit_margin']:.1f}%")
    print(f"Monthly net profit        : {results['net_profit']:,.2f}")
    payback = results["payback_period_months"]
    print(f"Payback period            : {'Never' if payback == float('inf') else f'{payback:.1f} months'}")
    be = results["break_even_daily_orders"]
    print(f"Break-even orders/day     : {'N/A' if be == float('inf') else f'{be:.1f}'}")

    print("\n--- Order fluctuation (orders/day) ---")
    for period, value in prediction["period_daily_orders"].items():
        print(f"  {period:<8}: {value:.1f}")

    print("\n--- Sensitivity ranking (net profit swing for +/-10%) ---")
    for rank, (factor, swing) in enumerate(results["sensitivity_analysis"], start=1):
        print(f"  {rank:>2}. {factor:<26} {swing:,.2f}")

    print("\n--- Improvement suggestions ---")
    for index, suggestion in enumerate(results["suggestions"], start=1):
        print(f"  {index}. {suggestion}")


def _adjust_parameters(project: Project) -> Project:
    print(
        f"Current: subsidy={project.subsidy_rate:.1%}, elasticity={project.price_elasticity:.2f}, "
        f"category factor={project.category_influence_factor:.2f}"
    )
    print("1. Platform subsidy rate\n2. Price elasticity\n3. Category influence factor\n4. Category mix\n0. Back")
    choice = input("Select: ").strip()
    if choice == "1":
        value = _prompt("New subsidy rate (e.g. 5%)", float, project.subsidy_rate)
        value = value / 100.0 if value > 1 else value
        return dataclasses.replace(project, subsidy_rate=value)
    if choice == "2":
        value = _prompt("New price elasticity", float, project.price_elasticity)
        return dataclasses.replace(project, price_elasticity=value)
    if choice == "3":
        value = _prompt("New category influence factor", float, project.category_influence_factor)
        return dataclasses.replace(project, category_influence_factor=value)
    if choice == "4":
        categories = _parse_categories(_prompt("Category mix as name:ratio pairs", str, ",".join(
            f"{k}:{v}" for k, v in project.categories.items())))
        return dataclasses.replace(project, categories=categories)
    return project


def _import_csv() -> list:
    path_text = _prompt("CSV path", str, str(TEMPLATE_PATH))
    projects = import_projects_from_csv(Path(path_text))
    print(f"Imported {len(projects)} project(s):")
    for project in projects:
        _, results = _analyze(project)
        print(
            f"  - {project.name}: orders={results['predicted_daily_orders']:.1f}/day, "
            f"net profit={results['net_profit']:,.2f}/month"
        )
        save_project(project)
    return projects


def _require_project(project: Optional[Project]) -> Project:
    if project is None:
        raise ValueError("No project is loaded. Create, load or import a project first.")
    return project


def main(argv=None) -> int:
    """Run the interactive menu loop. Returns the process exit code."""
    current: Optional[Project] = None
    while True:
        print(MENU)
        if current is not None:
            print(f"Current project: {current.name}")
        try:
            choice = input("Select option: ").strip()
            if choice == "1":
                current = _create_project()
                save_project(current)
                print(f"Project saved to {PROJECTS_DIR / (current.name + '.json')}")
            elif choice == "2":
                print("Saved projects:", ", ".join(list_projects()) or "(none)")
                current = load_project(_prompt("Project name or file path"))
                print(f"Loaded '{current.name}'.")
            elif choice == "3":
                project = _require_project(current)
                path = save_project(project)
                print(f"Saved to {path}")
            elif choice == "4":
                imported = _import_csv()
                if imported:
                    current = imported[0]
                    print(f"Current project set to '{current.name}'.")
            elif choice == "5":
                current = _adjust_parameters(_require_project(current))
            elif choice == "6":
                _print_validation(_require_project(current))
            elif choice == "7":
                _show_results(_require_project(current))
            elif choice == "8":
                project = _require_project(current)
                path = generate_md_report(project, _analyze(project)[1])
                print(f"Report written to {path}")
                print(f"Charts stored in {EVALUATION_DIR}")
            elif choice == "9":
                names = list_projects()
                print("\n".join(names) if names else "No saved projects.")
            elif choice == "0":
                print("Goodbye.")
                return 0
            else:
                print("Unknown option.")
        except (ValueError, KeyError, OSError) as exc:
            print(f"Error: {exc}")
        except (EOFError, KeyboardInterrupt):
            print("\nExiting.")
            return 0
