"""Interactive command-line interface for the store planning and forecasting system."""

from __future__ import annotations

from typing import Dict, Optional

from ..analysis.cost_analyzer import (
    analyze_costs_and_profits,
    benchmark_values,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import predict_daily_orders
from ..core import project_storage
from ..core.benchmarks import BENCHMARKS, compare_with_benchmark
from ..core.csv_importer import TEMPLATE_PATH, import_projects_from_csv
from ..core.project_models import Project, consistency_warnings
from .report_generator import format_number, generate_md_report

BUSINESS_DISTRICT_TYPES = ["office", "residential", "commercial", "tourist", "university", "transport hub"]

MENU_TEXT = """
==== Satellite Store Business Planning and Forecasting ====
 1. Create new project
 2. Load project (JSON)
 3. Save current project
 4. Import projects from CSV
 5. Adjust forecast parameters (subsidy, elasticity, category influence, categories)
 6. Show forecast and KPIs
 7. Show sensitivity ranking and improvement suggestions
 8. Export feasibility report (Markdown)
 9. List saved projects
 0. Exit
"""


def _ask(prompt: str) -> str:
    return input(f"{prompt}: ").strip()


def _ask_text(label: str, default: Optional[str] = None) -> str:
    while True:
        suffix = f" [{default}]" if default else ""
        raw = _ask(f"{label}{suffix}")
        if raw:
            return raw
        if default is not None:
            return default
        print("  A value is required.")


def _parse_number(raw: str, percent: bool) -> float:
    text = raw.strip()
    if text.endswith("%"):
        return float(text[:-1].strip()) / 100.0
    value = float(text)
    if percent and value > 1.0:
        return value / 100.0
    return value


def _ask_float(
    label: str,
    minimum: Optional[float] = None,
    maximum: Optional[float] = None,
    default: Optional[float] = None,
    percent: bool = False,
) -> float:
    while True:
        hint = f" [default {default}]" if default is not None else ""
        raw = _ask(f"{label}{hint}")
        if not raw and default is not None:
            return float(default)
        try:
            value = _parse_number(raw, percent)
        except ValueError:
            print("  Please enter a number (percent values such as 30% are accepted).")
            continue
        if minimum is not None and value < minimum:
            print(f"  Value must be >= {minimum}.")
            continue
        if maximum is not None and value > maximum:
            print(f"  Value must be <= {maximum}.")
            continue
        return value


def _ask_categories() -> Dict[str, float]:
    while True:
        raw = _ask("Category proportions, e.g. main:0.5,side:0.3,drink:0.2")
        try:
            categories: Dict[str, float] = {}
            for part in raw.split(","):
                if not part.strip():
                    continue
                name, value = part.split(":")
                categories[name.strip()] = _parse_number(value, percent=True)
            if categories:
                return categories
        except ValueError:
            pass
        print("  Invalid format. Use name:proportion pairs separated by commas.")


def _pct(value: float) -> str:
    return f"{value:.0%}"


def _print_warnings(project: Project) -> None:
    warnings = consistency_warnings(project)
    if warnings:
        print("Consistency prompts:")
        for warning in warnings:
            print(f"  - {warning}")
    else:
        print("Consistency check passed.")


def create_project() -> Optional[Project]:
    print("\n-- New store project --")
    name = _ask_text("Store name")
    city = _ask_text("City")
    area = _ask_text("Region / area")
    print("Business district types: " + ", ".join(BUSINESS_DISTRICT_TYPES))
    circle = _ask_text("Business district type", default="commercial")
    longitude = _ask_float("Longitude (-180 to 180)", -180, 180, default=0.0)
    latitude = _ask_float("Latitude (-90 to 90)", -90, 90, default=0.0)
    categories = _ask_categories()
    avg_price = _ask_float("Average item price / customer unit price (CNY)", minimum=0.01)
    daily_customers = _ask_float("Daily exposed customers in catchment area", minimum=0)
    conversion = _ask_float(
        f"In-store conversion rate (benchmark >= {_pct(BENCHMARKS['conversion_rate']['value'])}), 0-1 or %",
        0, 1, percent=True,
    )
    ingredient = _ask_float(
        f"Ingredient cost ratio (benchmark <= {_pct(BENCHMARKS['ingredient_cost_ratio']['value'])}), 0-1 or %",
        0, 1, percent=True,
    )
    packaging = _ask_float(
        f"Packaging cost ratio (benchmark <= {_pct(BENCHMARKS['packaging_cost_ratio']['value'])}), 0-1 or %",
        0, 1, percent=True,
    )
    rent = _ask_float("Monthly rent (CNY)", minimum=0)
    labor = _ask_float("Monthly core personnel labor cost (CNY)", minimum=0)
    marketing = _ask_float("Monthly promotional expenses (CNY)", minimum=0)
    commission = _ask_float(
        f"Delivery commission rate (benchmark <= {_pct(BENCHMARKS['commission_rate']['value'])}), 0-1 or %",
        0, 1, percent=True,
    )
    platform = _ask_float(
        f"Platform fee rate (benchmark <= {_pct(BENCHMARKS['platform_fee_rate']['value'])}), 0-1 or %",
        0, 1, percent=True,
    )
    investment = _ask_float("Initial investment (CNY)", minimum=0)
    try:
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
            platform_fee_rate=platform,
            initial_investment=investment,
        )
    except ValueError as exc:
        print(f"  Invalid project: {exc}")
        return None


def load_project_interactive() -> Optional[Project]:
    names = project_storage.list_projects()
    if names:
        print("Saved projects: " + ", ".join(names))
    raw = _ask("Project name or JSON file path")
    try:
        return project_storage.load_project(raw)
    except (OSError, ValueError, KeyError) as exc:
        print(f"  Could not load project: {exc}")
        return None


def import_csv_interactive(current: Optional[Project]) -> Optional[Project]:
    raw = _ask(f"CSV file path [default {TEMPLATE_PATH}]")
    path = raw or str(TEMPLATE_PATH)
    projects = import_projects_from_csv(path)
    if not projects:
        print("No store rows found in the CSV file.")
        return current
    print(f"Imported {len(projects)} store(s):")
    for project in projects:
        results = analyze_costs_and_profits(project, predict_daily_orders(project))
        print(
            f"  {project.name}: {format_number(results['predicted_daily_orders'], 1)} orders/day, "
            f"gross margin {format_number(results['gross_profit_margin'], 1)}%, "
            f"net profit {format_number(results['net_profit'], 0)} CNY/month, "
            f"payback {format_number(results['payback_period_months'], 1, 'never')} months"
        )
        saved = project_storage.save_project(project)
        print(f"    saved to {saved}")
    return projects[0]


def adjust_parameters(project: Project) -> None:
    print("\n-- Forecast parameters --")
    print(f"Current subsidy rate: {project.subsidy_rate:.2%}, elasticity: {project.price_elasticity}, "
          f"category influence: {project.category_influence}")
    subsidy = _ask_float(
        "Platform subsidy rate (0-50%)", 0, 0.5, default=project.subsidy_rate, percent=True
    )
    elasticity = _ask_float("Price elasticity coefficient (0-5]", 0.0001, 5, default=project.price_elasticity)
    influence = _ask_float("Category influence factor (0-3]", 0.0001, 3, default=project.category_influence)
    project.set_model_parameter("subsidy_rate", subsidy)
    project.set_model_parameter("price_elasticity", elasticity)
    project.set_model_parameter("category_influence", influence)
    if _ask("Change category proportions? (y/n) [n]").lower() in ("y", "yes"):
        project.categories = _ask_categories()
    print("Parameters updated.")


def show_forecast(project: Project) -> None:
    prediction = predict_daily_orders(project)
    results = analyze_costs_and_profits(project, prediction)
    print("\n-- Forecast and KPIs --")
    print(f"Average daily order volume : {format_number(results['predicted_daily_orders'], 1)} orders/day")
    print(f"Customer unit price        : {format_number(results['avg_item_price'], 2)} CNY")
    print(f"Gross profit margin        : {format_number(results['gross_profit_margin'], 1)} %")
    print(f"Net profit                 : {format_number(results['net_profit'], 0)} CNY/month")
    print(f"Payback period             : {format_number(results['payback_period_months'], 1, 'never')} months")
    print(f"Break-even daily orders    : {format_number(results['breakeven_daily_orders'], 1, 'not reachable')}")
    print("Demand fluctuation curves:")
    for period, curve in prediction["fluctuation_curves"].items():
        print(f"  {period:<8} factor {curve['volume_factor']:.3f}  "
              f"daily orders {curve['daily_orders']:.1f}")
    print("Benchmark check:")
    values = benchmark_values(project, results)
    for metric, value in values.items():
        check = compare_with_benchmark(metric, value)
        status = "OK" if check["meets"] else "ATTENTION"
        print(f"  [{status}] {BENCHMARKS[metric]['label']}: {format_number(value, 3)} "
              f"(benchmark {check['benchmark']:g})")


def show_sensitivity(project: Project) -> None:
    results = analyze_costs_and_profits(project, predict_daily_orders(project))
    analysis = perform_sensitivity_analysis(project, results)
    print("\n-- Sensitivity ranking (impact on monthly net profit of a +10% change) --")
    for rank, (name, impact) in enumerate(analysis["sensitivity_analysis"], start=1):
        print(f"  {rank:>2}. {name:<26} {format_number(impact, 0)} CNY")
    print("\n-- Improvement suggestions --")
    for index, text in enumerate(analysis["suggestions"], start=1):
        print(f"  {index}. {text}")


def export_report(project: Project) -> None:
    results = analyze_costs_and_profits(project, predict_daily_orders(project))
    results.update(perform_sensitivity_analysis(project, results))
    path = generate_md_report(project, results)
    print(f"Feasibility report written to: {path}")


def handle_choice(choice: str, current: Optional[Project]) -> Optional[Project]:
    if choice == "1":
        project = create_project()
        if project is None:
            return current
        _print_warnings(project)
        if _ask("Save project to src/data/projects? (y/n) [y]").lower() in ("", "y", "yes"):
            print(f"Saved to {project_storage.save_project(project)}")
        return project
    if choice == "2":
        loaded = load_project_interactive()
        if loaded is not None:
            print(f"Loaded project '{loaded.name}'.")
            return loaded
        return current
    if choice == "3":
        if current is None:
            print("No project is loaded.")
            return current
        print(f"Saved to {project_storage.save_project(current)}")
        return current
    if choice == "4":
        return import_csv_interactive(current) or current
    if choice in ("5", "6", "7", "8"):
        if current is None:
            print("No project is loaded. Create or load a project first.")
            return current
        if choice == "5":
            adjust_parameters(current)
        elif choice == "6":
            show_forecast(current)
        elif choice == "7":
            show_sensitivity(current)
        else:
            export_report(current)
        return current
    if choice == "9":
        names = project_storage.list_projects()
        print("Saved projects: " + (", ".join(names) if names else "(none)"))
        return current
    print("Unknown option.")
    return current


def main(argv: Optional[list] = None) -> int:
    current: Optional[Project] = None
    while True:
        print(MENU_TEXT)
        try:
            choice = _ask("Select an option")
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        if choice == "0":
            print("Goodbye.")
            return 0
        try:
            current = handle_choice(choice, current)
        except (ValueError, OSError, KeyError, ZeroDivisionError) as exc:
            print(f"Error: {exc}")
