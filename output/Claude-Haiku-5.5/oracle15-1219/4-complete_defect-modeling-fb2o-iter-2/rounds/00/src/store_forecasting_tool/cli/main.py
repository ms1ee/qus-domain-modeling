"""Interactive command-line interface."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Callable, Optional

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import (
    DEFAULT_CATEGORY_INFLUENCE,
    DEFAULT_PRICE_ELASTICITY,
    DEFAULT_SUBSIDY_RATE,
    build_forecast,
    normalize_categories,
)
from ..core.benchmarks import INDUSTRY_BENCHMARKS
from ..core.csv_importer import import_projects_from_csv
from ..core.paths import TEMPLATE_CSV_PATH
from ..core.project_models import Project
from ..core.project_storage import list_saved_projects, load_project, save_project
from ..core.validation import is_safe_project_name, validate_project
from .report_generator import generate_md_report


# ---------- input helpers ----------

def _ask(prompt: str, default: Optional[str] = None) -> str:
    suffix = f" [{default}]" if default not in (None, "") else ""
    raw = input(f"{prompt}{suffix}: ").strip()
    if not raw and default is not None:
        return str(default)
    return raw


def _ask_float(prompt: str, default: Optional[float] = None,
               minimum: Optional[float] = None, maximum: Optional[float] = None) -> float:
    while True:
        raw = _ask(prompt, None if default is None else f"{default:g}")
        try:
            value = float(raw)
        except ValueError:
            print("  Please enter a number.")
            continue
        if minimum is not None and value < minimum:
            print(f"  Value must be >= {minimum:g}.")
            continue
        if maximum is not None and value > maximum:
            print(f"  Value must be <= {maximum:g}.")
            continue
        return value


def _ask_int(prompt: str, default: int) -> int:
    while True:
        raw = _ask(prompt, str(default))
        try:
            return int(raw)
        except ValueError:
            print("  Please enter an integer.")


def _ask_yes_no(prompt: str, default: bool = False) -> bool:
    default_text = "y" if default else "n"
    raw = _ask(f"{prompt} (y/n)", default_text).lower()
    return raw in ("y", "yes")


def _ask_categories() -> dict[str, float]:
    while True:
        raw = _ask("Category proportions, e.g. Drinks:0.3,Main:0.5,Snacks:0.2")
        categories: dict[str, float] = {}
        try:
            for item in raw.replace(";", ",").split(","):
                if not item.strip():
                    continue
                name, value = item.split(":", 1)
                categories[name.strip()] = float(value)
        except ValueError:
            print("  Invalid format. Use name:proportion pairs separated by commas.")
            continue
        if categories and all(v >= 0 for v in categories.values()) and sum(categories.values()) > 0:
            return categories
        print("  Please enter at least one category with a positive proportion.")


# ---------- display helpers ----------

def _fmt(value: float, digits: int = 2) -> str:
    if value == float("inf"):
        return "never"
    return f"{value:,.{digits}f}"


def _print_kpis(results: dict) -> None:
    payback = float(results.get("payback_period_months", float("inf")))
    rows = [
        ("Average daily orders", _fmt(results["predicted_daily_orders"], 1), "orders/day"),
        ("Customer unit price", _fmt(results["avg_item_price"]), "CNY"),
        ("Gross profit margin", _fmt(results["gross_profit_margin"], 1), "%"),
        ("Net profit", _fmt(results["net_profit"], 0), "CNY/month"),
        ("Payback period", _fmt(payback, 1) if payback != float("inf") else "never", "months"),
        ("Break-even orders", _fmt(results["break_even_daily_orders"], 1), "orders/day"),
    ]
    for name, value, unit in rows:
        print(f"  {name:<24} {value:>16} {unit}")


def _print_menu(state: dict) -> None:
    project = state.get("project")
    current = project.name if project else "(none)"
    print("\n==== Satellite Store Business Planning & Forecasting ====")
    print(f"Current project: {current}")
    print(f"Forecast parameters: subsidy={state['subsidy_rate']:.1%}, "
          f"elasticity={state['price_elasticity']:.2f}, "
          f"category influence={state['category_influence']:.2f}")
    print("1. Create a new project")
    print("2. Load a project (JSON)")
    print("3. Save current project (JSON)")
    print("4. Bulk import projects from CSV")
    print("5. Set forecast parameters")
    print("6. Run order forecast and cost analysis")
    print("7. Sensitivity analysis and suggestions")
    print("8. Export feasibility report (Markdown + chart)")
    print("9. Show industry benchmarks")
    print("0. Exit")


# ---------- actions ----------

def _create_project() -> Optional[Project]:
    name = _ask("Store (project) name")
    while not is_safe_project_name(name):
        print("  Invalid name (empty, too long, or contains \\ / : * ? \" < > |).")
        name = _ask("Store (project) name")
    city = _ask("City")
    area = _ask("Region (area)")
    circle = _ask("Business district type (e.g. CBD, office, mall, school, residential, street)", "street")
    longitude = _ask_float("Longitude", 0.0, -180, 180)
    latitude = _ask_float("Latitude", 0.0, -90, 90)
    categories = _ask_categories()
    avg_price = _ask_float("Average item price (CNY)", 35.0, 0.01)
    daily_customers = _ask_float("Daily customer traffic (exposed customers)", 300.0, 0)
    conversion = _ask_float("Order conversion rate (0-1, e.g. 0.5)", 0.5, 0, 1)
    ingredient = _ask_float("Ingredient cost ratio (0-1)", 0.32, 0, 1)
    packaging = _ask_float("Packaging cost ratio (0-1)", 0.04, 0, 1)
    rent = _ask_float("Monthly rent (CNY)", 20000.0, 0)
    labor = _ask_float("Monthly core personnel cost (CNY)", 40000.0, 0)
    marketing = _ask_float("Monthly promotional expense (CNY)", 5000.0, 0)
    commission = _ask_float("Delivery commission rate (0-1)", 0.0, 0, 1)
    platform_fee = _ask_float("Platform fee rate (0-1)", 0.0, 0, 1)
    investment = _ask_float("Initial investment (CNY)", 600000.0, 0)

    project = Project(
        name=name, city=city, area=area, business_circle_type=circle,
        longitude=longitude, latitude=latitude, categories=categories,
        avg_item_price=avg_price, daily_customers=daily_customers,
        conversion_rate=conversion, ingredient_cost_ratio=ingredient,
        packaging_cost_ratio=packaging, monthly_rent=rent,
        monthly_labor_cost=labor, monthly_marketing_cost=marketing,
        commission_rate=commission, platform_fee_rate=platform_fee,
        initial_investment=investment,
    )
    errors, warnings = validate_project(project)
    for warning in warnings:
        print(f"  WARNING: {warning}")
    if errors:
        for error in errors:
            print(f"  ERROR: {error}")
        print("  Project was not created; please re-enter the values.")
        return None
    return project


def _cmd_create(state: dict) -> None:
    project = _create_project()
    if project is None:
        return
    state["project"] = project
    state["results"] = None
    print(f"Project '{project.name}' created.")
    if _ask_yes_no("Save this project to JSON now?", True):
        print(f"Saved to {save_project(project)}")


def _cmd_load(state: dict) -> None:
    names = list_saved_projects()
    if names:
        print("Saved projects: " + ", ".join(names))
    else:
        print("No saved projects found.")
    target = _ask("Project name or JSON file path")
    if not target:
        return
    project = load_project(target)
    state["project"] = project
    state["results"] = None
    print(f"Loaded project '{project.name}'.")


def _cmd_save(state: dict) -> None:
    if state["project"] is None:
        print("No current project.")
        return
    path = save_project(state["project"])
    print(f"Saved to {path}")


def _cmd_import(state: dict) -> None:
    path_text = _ask("CSV file path", str(TEMPLATE_CSV_PATH))
    projects = import_projects_from_csv(Path(path_text))
    if not projects:
        print("No valid rows imported.")
        return
    print(f"Imported {len(projects)} project(s):")
    for index, project in enumerate(projects, 1):
        print(f"  {index}. {project.name} ({project.city}, {project.business_circle_type}) "
              f"price={project.avg_item_price:g}, traffic={project.daily_customers:g}")
    while True:
        choice = _ask_int("Select a project number to work on", 1)
        if 1 <= choice <= len(projects):
            break
        print("  Number out of range.")
    state["project"] = projects[choice - 1]
    state["results"] = None
    print(f"Current project: {state['project'].name}")
    if _ask_yes_no("Save all imported projects to JSON?", False):
        for project in projects:
            save_project(project)
        print("All imported projects saved.")


def _cmd_params(state: dict) -> None:
    state["subsidy_rate"] = _ask_float("Platform subsidy rate (0-0.99)", state["subsidy_rate"], 0.0, 0.99)
    state["price_elasticity"] = _ask_float("Price elasticity coefficient", state["price_elasticity"], 0.0)
    state["category_influence"] = _ask_float("Category influence factor", state["category_influence"], 0.01)
    state["results"] = None


def _cmd_forecast(state: dict) -> None:
    project = state["project"]
    if project is None:
        print("No current project.")
        return
    prediction = build_forecast(
        project,
        subsidy_rate=state["subsidy_rate"],
        price_elasticity=state["price_elasticity"],
        category_influence=state["category_influence"],
    )
    results = analyze_costs_and_profits(project, prediction)
    state["prediction"] = prediction
    state["results"] = results

    print("\nConversion chain:")
    for stage in prediction["conversion_stages"]:
        print(f"  {stage['stage_order']}. {stage['stage_name']:<10} "
              f"{stage['conversion_rate']:.4f}  ({stage['basis']})")
    print("\nOrder volume by period type:")
    for period, curve in prediction["demand_curves"].items():
        print(f"  {period:<9} orders={curve['order_volume']:.1f} "
              f"trend={curve['trend_component']:.1f} seasonal={curve['seasonal_component']:+.1f} "
              f"residual={curve['residual_component']:+.1f}")
    print("\nKey performance indicators:")
    _print_kpis(results)
    print("\nBreak-even scenarios (CNY/month):")
    for scenario in results["break_even_scenarios"]:
        print(f"  {scenario['scenario_name']:<28} orders={scenario['order_volume']:>8.1f} "
              f"profit={scenario['profit']:>12,.0f}")


def _cmd_sensitivity(state: dict) -> None:
    project = state["project"]
    if project is None:
        print("No current project.")
        return
    if state.get("results") is None:
        _cmd_forecast(state)
    sensitivity = perform_sensitivity_analysis(project, state["results"])
    state["results"] = {**state["results"], **sensitivity}
    print("\nSensitivity ranking (net margin change per +10%, points):")
    for index, (factor, score) in enumerate(sensitivity["sensitivity_analysis"], 1):
        print(f"  {index:>2}. {factor:<26} {score:+.2f}")
    print("\nSuggestions:")
    for index, text in enumerate(sensitivity["suggestions"], 1):
        print(f"  {index}. {text}")


def _cmd_report(state: dict) -> None:
    project = state["project"]
    if project is None:
        print("No current project.")
        return
    if state.get("results") is None:
        _cmd_forecast(state)
    if "sensitivity_analysis" not in state["results"]:
        sensitivity = perform_sensitivity_analysis(project, state["results"])
        state["results"] = {**state["results"], **sensitivity}
    path = generate_md_report(project, state["results"])
    print(f"Feasibility report written to: {path}")


def _cmd_benchmarks(state: dict) -> None:
    print("\nIndustry benchmarks:")
    for benchmark in INDUSTRY_BENCHMARKS:
        direction = "higher is better" if benchmark.higher_is_better else "lower is better"
        print(f"  {benchmark.metric_name:<24} {benchmark.industry_value:>10g}  "
              f"({direction}) - {benchmark.source}")


def main() -> None:
    state: dict = {
        "project": None,
        "results": None,
        "prediction": None,
        "subsidy_rate": DEFAULT_SUBSIDY_RATE,
        "price_elasticity": DEFAULT_PRICE_ELASTICITY,
        "category_influence": DEFAULT_CATEGORY_INFLUENCE,
    }
    actions: dict[str, Callable[[dict], None]] = {
        "1": _cmd_create,
        "2": _cmd_load,
        "3": _cmd_save,
        "4": _cmd_import,
        "5": _cmd_params,
        "6": _cmd_forecast,
        "7": _cmd_sensitivity,
        "8": _cmd_report,
        "9": _cmd_benchmarks,
    }
    try:
        while True:
            _print_menu(state)
            choice = input("Select an option: ").strip()
            if choice == "0":
                print("Goodbye.")
                break
            action = actions.get(choice)
            if action is None:
                print("Unknown option.")
                continue
            try:
                action(state)
            except (ValueError, KeyError, FileNotFoundError, OSError) as exc:
                print(f"Error: {exc}")
    except (EOFError, KeyboardInterrupt):
        print("\nExiting.")
    sys.stdout.flush()


if __name__ == "__main__":
    main()
