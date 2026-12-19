"""Interactive command-line interface for the store planning system."""

from __future__ import annotations

from pathlib import Path
from typing import Dict, Optional

from ..analysis.cost_analyzer import (
    NEVER_PAYBACK_MONTHS,
    UNREACHABLE_VALUE,
    analyze_costs_and_profits,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import predict_daily_orders
from ..core.csv_importer import TEMPLATE_PATH, import_projects_from_csv
from ..core.project_models import DEFAULT_PRICE_ELASTICITY, DEFAULT_SUBSIDY_RATE, Project
from ..core.project_storage import list_projects, load_project, save_project
from ..core.validation import BENCHMARKS, RULE_BY_NAME, check_consistency, compare_with_benchmark
from .report_generator import generate_md_report

MENU = """
==== Satellite Store Business Planning and Forecasting System ====
1. Create new project (manual input)
2. Load project (JSON)
3. Save current project (JSON)
4. Import projects from CSV
5. Forecast order volume and KPIs
6. Cost structure and break-even analysis
7. Export feasibility report (Markdown)
8. Adjust forecast parameters (subsidy, elasticity, category influence)
9. Show current project summary
0. Exit
"""


class _Session:
    def __init__(self) -> None:
        self.project: Optional[Project] = None
        self.prediction: Optional[Dict] = None
        self.results: Optional[Dict] = None


def _ask_text(label: str, default: Optional[str] = None) -> str:
    suffix = f" [{default}]" if default else ""
    while True:
        raw = input(f"{label}{suffix}: ").strip()
        if raw:
            return raw
        if default is not None:
            return default
        print("A value is required.")


def _ask_float(label: str, low: float, high: float, default: Optional[float] = None, percent: bool = False) -> float:
    unit = " (%)" if percent else ""
    shown_low = low * 100 if percent else low
    shown_high = high * 100 if percent else high
    default_text = ""
    if default is not None:
        default_text = f", default {default * 100 if percent else default:g}"
    while True:
        raw = input(f"{label}{unit} [{shown_low:g} to {shown_high:g}{default_text}]: ").strip()
        if raw == "" and default is not None:
            return float(default)
        try:
            value = float(raw.rstrip("%"))
        except ValueError:
            print("Please enter a number.")
            continue
        if percent:
            value /= 100.0
        if low <= value <= high:
            return value
        print(f"Value must be between {shown_low:g} and {shown_high:g}.")


def _rule_bounds(parameter: str):
    rule = RULE_BY_NAME[parameter]
    return rule.min_value, rule.max_value


def _ask_categories() -> Dict[str, float]:
    print("Enter product categories and their proportions. Leave the name empty to finish.")
    categories: Dict[str, float] = {}
    while True:
        name = input("Category name: ").strip()
        if not name:
            if categories:
                break
            print("At least one category is required.")
            continue
        ratio = _ask_float(f"Proportion of '{name}'", 0.0, 1.0, percent=True)
        categories[name] = ratio
        total = sum(categories.values())
        if total > 1.0 + 1e-9:
            print(f"Warning: proportions now total {total * 100:.1f}%.")
    total = sum(categories.values())
    if abs(total - 1.0) > 0.01:
        print(f"Warning: proportions total {total * 100:.1f}% instead of 100%.")
    return categories


def _create_project_interactively() -> Project:
    name = _ask_text("Store name")
    city = _ask_text("City")
    area = _ask_text("Region")
    business_type = _ask_text("Business district type (e.g. office, mall, residential, transit)")
    longitude = _ask_float("Longitude", *_rule_bounds("longitude"))
    latitude = _ask_float("Latitude", *_rule_bounds("latitude"))
    categories = _ask_categories()
    avg_price = _ask_float("Average item price (currency)", *_rule_bounds("avg_item_price"))
    daily_customers = _ask_float("Daily passing customers (exposure base)", *_rule_bounds("daily_customers"))
    conversion = _ask_float("In-store conversion rate", *_rule_bounds("conversion_rate"), default=0.30, percent=True)
    ingredient = _ask_float("Ingredient cost ratio", *_rule_bounds("ingredient_cost_ratio"),
                            default=0.30, percent=True)
    packaging = _ask_float("Packaging cost ratio", *_rule_bounds("packaging_cost_ratio"),
                           default=0.05, percent=True)
    rent = _ask_float("Monthly rent", *_rule_bounds("monthly_rent"))
    labor = _ask_float("Monthly core personnel salaries", *_rule_bounds("monthly_labor_cost"))
    marketing = _ask_float("Monthly promotional expenses", *_rule_bounds("monthly_marketing_cost"))
    commission = _ask_float("Commission rate", *_rule_bounds("commission_rate"), default=0.10, percent=True)
    platform = _ask_float("Platform fee rate", *_rule_bounds("platform_fee_rate"), default=0.05, percent=True)
    investment = _ask_float("Initial investment", *_rule_bounds("initial_investment"))

    project = Project(
        name=name,
        city=city,
        area=area,
        business_circle_type=business_type,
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
    return project


def _print_warnings(project: Project) -> None:
    for warning in check_consistency(project):
        print(f"Consistency warning: {warning}")


def _print_benchmarks(results: Dict) -> None:
    print("Benchmark comparison:")
    gross = results["gross_profit_margin"]
    print(f"  Gross profit margin: {gross:.1%} -> {compare_with_benchmark('gross_profit_margin', gross)}")
    eff_ing = results["effective_ingredient_cost_ratio"]
    print(f"  Ingredient cost ratio: {eff_ing:.1%} -> {compare_with_benchmark('ingredient_cost_ratio', eff_ing)}")
    labor = results["labor_cost_ratio"]
    print(f"  Labor cost ratio: {labor:.1%} -> {compare_with_benchmark('labor_cost_ratio', labor)}")
    rent = results["rent_cost_ratio"]
    print(f"  Rent cost ratio: {rent:.1%} -> {compare_with_benchmark('rent_cost_ratio', rent)}")


def _run_analysis(project: Project):
    prediction = predict_daily_orders(project)
    results = analyze_costs_and_profits(project, prediction)
    results.update(perform_sensitivity_analysis(project, results))
    return prediction, results


def _require_project(session: _Session) -> Project:
    if session.project is None:
        raise ValueError("No project is loaded. Create, load or import a project first.")
    return session.project


def _ensure_analysis(session: _Session) -> None:
    project = _require_project(session)
    if session.results is None or session.prediction is None:
        session.prediction, session.results = _run_analysis(project)


def _payback_text(months: float) -> str:
    if months >= NEVER_PAYBACK_MONTHS:
        return "not recoverable"
    return f"{months:.1f} months"


def _handle_create(session: _Session) -> None:
    project = _create_project_interactively()
    _print_warnings(project)
    session.project = project
    session.prediction = None
    session.results = None
    print(f"Project '{project.name}' created. Use option 3 to save it.")


def _handle_load(session: _Session) -> None:
    available = list_projects()
    if available:
        print("Saved projects: " + ", ".join(available))
    target = _ask_text("Project name or JSON file path")
    session.project = load_project(target)
    session.prediction = None
    session.results = None
    print(f"Loaded project '{session.project.name}' from {session.project.file_path}")


def _handle_save(session: _Session) -> None:
    project = _require_project(session)
    path = save_project(project)
    print(f"Project saved to {path}")


def _handle_import(session: _Session) -> None:
    path = _ask_text("CSV file path", default=str(TEMPLATE_PATH))
    projects = import_projects_from_csv(path)
    if not projects:
        print("No valid rows were imported.")
        return
    for index, project in enumerate(projects, start=1):
        print(f"{index}. {project.name} ({project.city}, {project.area})")
    choice = _ask_float("Select a project number to work with", 1, len(projects), default=1.0)
    session.project = projects[int(choice) - 1]
    session.prediction = None
    session.results = None
    _print_warnings(session.project)
    print(f"Imported project '{session.project.name}' is now active. Use option 3 to save it.")


def _handle_forecast(session: _Session) -> None:
    _ensure_analysis(session)
    results = session.results
    prediction = session.prediction
    print("\n--- Order volume forecast ---")
    print(f"Average daily orders: {results['predicted_daily_orders']:.2f}")
    print(f"Customer unit price (after {prediction['subsidy_rate']:.1%} subsidy): "
          f"{results['avg_item_price']:.2f}")
    for period_type, curve in prediction["volume_curves"].items():
        points = ", ".join(f"{v:.1f}" for v in curve["data_points"])
        print(f"  {period_type:8s} index {curve['index']:.3f} | weekly points: {points}")

    print("\n--- Key performance indicators ---")
    print(f"Average daily orders : {results['predicted_daily_orders']:.2f}")
    print(f"Customer unit price  : {results['avg_item_price']:.2f}")
    print(f"Gross profit margin  : {results['gross_profit_margin']:.2%}")
    print(f"Net profit (monthly) : {results['net_profit']:.2f}")
    print(f"Payback period       : {_payback_text(results['payback_period_months'])}")
    _print_benchmarks(results)


def _handle_cost(session: _Session) -> None:
    _ensure_analysis(session)
    results = session.results
    print("\n--- Cost structure ---")
    for label, value in results["cost_breakdown"].items():
        print(f"  {label:24s}: {value:12.2f}")
    print(f"Variable cost per order : {results['variable_cost_per_order']:.2f}")
    print(f"Contribution per order  : {results['contribution_per_order']:.2f}")
    print(f"Monthly fixed costs     : {results['fixed_costs_monthly']:.2f}")

    print("\n--- Break-even analysis ---")
    be = results["break_even_daily_orders"]
    be_text = "not reachable" if be >= UNREACHABLE_VALUE else f"{be:.2f} orders/day"
    print(f"Break-even volume       : {be_text}")
    rev = results["break_even_revenue_monthly"]
    rev_text = "not reachable" if rev >= UNREACHABLE_VALUE else f"{rev:.2f} per month"
    print(f"Break-even revenue      : {rev_text}")
    print(f"Margin of safety        : {results['margin_of_safety']:.2%}")

    print("\n--- Sensitivity ranking (impact on net profit) ---")
    for rank, (name, impact) in enumerate(results["sensitivity_analysis"], start=1):
        print(f"  {rank:2d}. {name:24s} {impact:12.2f}")

    print("\n--- Improvement suggestions ---")
    for index, suggestion in enumerate(results["suggestions"], start=1):
        print(f"  {index}. {suggestion}")


def _handle_export(session: _Session) -> None:
    project = _require_project(session)
    _ensure_analysis(session)
    path = generate_md_report(project, session.results)
    print(f"Feasibility report written to {path}")


def _handle_adjust(session: _Session) -> None:
    project = _require_project(session)
    project.subsidy_rate = _ask_float(
        "Platform subsidy rate", 0.0, 0.5, default=project.subsidy_rate or DEFAULT_SUBSIDY_RATE, percent=True
    )
    project.price_elasticity = _ask_float(
        "Price elasticity coefficient", 0.0, 5.0, default=project.price_elasticity or DEFAULT_PRICE_ELASTICITY
    )
    print("Category influence factors (1.0 = no change):")
    for name in list(project.categories):
        current = project.category_influence.get(name, 1.0)
        project.category_influence[name] = _ask_float(f"Influence factor for '{name}'", 0.0, 5.0, default=current)
    session.prediction = None
    session.results = None
    print("Forecast parameters updated.")


def _handle_summary(session: _Session) -> None:
    project = _require_project(session)
    print(f"\nStore: {project.name} | City: {project.city} | Region: {project.area}")
    print(f"Business district: {project.business_circle_type} | Location: ({project.longitude}, {project.latitude})")
    print("Categories:")
    for name, ratio in project.categories.items():
        print(f"  {name}: {ratio:.1%} (influence {project.category_influence.get(name, 1.0):.2f})")
    print(f"Subsidy rate: {project.subsidy_rate:.1%} | Price elasticity: {project.price_elasticity:.2f}")
    print(f"Item price: {project.avg_item_price:.2f} | Daily customers: {project.daily_customers:.0f}")
    print(f"Conversion rate: {project.conversion_rate:.1%} | Initial investment: {project.initial_investment:.2f}")


HANDLERS = {
    "1": _handle_create,
    "2": _handle_load,
    "3": _handle_save,
    "4": _handle_import,
    "5": _handle_forecast,
    "6": _handle_cost,
    "7": _handle_export,
    "8": _handle_adjust,
    "9": _handle_summary,
}


def main(argv=None) -> int:
    """Run the interactive command-line program. Returns the process exit code."""
    session = _Session()
    print(MENU)
    while True:
        try:
            choice = input("Select an option: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return 0

        if choice == "0":
            print("Goodbye.")
            return 0

        handler = HANDLERS.get(choice)
        if handler is None:
            print("Unknown option. Please choose a number from the menu.")
            continue

        try:
            handler(session)
        except (ValueError, KeyError, FileNotFoundError, OSError) as exc:
            print(f"Error: {exc}")
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
