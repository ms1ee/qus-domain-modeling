"""Interactive command-line interface."""
from __future__ import annotations

from pathlib import Path

from ..core.project_models import Project
from ..core.settings import FORECAST_SETTINGS
from ..core.validation import validate_project, benchmark_text, normalize_categories
from ..analysis.prediction_engine import predict_daily_orders
from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..storage.project_storage import save_project, load_project, list_project_names
from ..storage.csv_importer import import_projects_from_csv
from .report_generator import generate_md_report, EVALUATION_DIR  # noqa: F401

TEMPLATE_CSV = Path(__file__).resolve().parents[2] / "data" / "template.csv"

MENU = """
========== Satellite Store Business Planning and Forecasting ==========
 1. Create a new project
 2. Load a project (JSON)
 3. Save current project (JSON)
 4. Import projects from CSV (bulk)
 5. Adjust forecast parameters
 6. Forecast order volume (current project)
 7. Cost, profit and break-even analysis
 8. Export Markdown feasibility report
 9. Validate current project
 0. Exit
"""


# ---------------------------------------------------------------- input helpers

def _ask(label: str, default: object = None) -> str:
    suffix = f" [{default}]" if default is not None and str(default) != "" else ""
    raw = input(f"{label}{suffix}: ").strip()
    if raw == "" and default is not None:
        return str(default)
    return raw


def _ask_float(label: str, lo: float, hi: float, default: object = None, benchmark: str = "") -> float:
    hint = f" (range {lo}-{hi}"
    if benchmark:
        hint += f", benchmark {benchmark}"
    hint += ")"
    while True:
        raw = _ask(label + hint, default)
        try:
            value = float(raw)
        except ValueError:
            print("Please enter a number.")
            continue
        if not lo <= value <= hi:
            print(f"Value must be between {lo} and {hi}.")
            continue
        return value


def _ask_optional_float(label: str, current: float, lo: float, hi: float) -> float:
    while True:
        raw = input(f"{label} (current {current}, blank to keep): ").strip()
        if raw == "":
            return current
        try:
            value = float(raw)
        except ValueError:
            print("Please enter a number.")
            continue
        if lo <= value <= hi:
            return value
        print(f"Value must be between {lo} and {hi}.")


def _ask_categories() -> dict[str, float]:
    while True:
        raw = _ask("Category proportions as name:ratio, comma separated (e.g. Rice:0.4,Noodles:0.3,Drinks:0.3)")
        try:
            cats: dict[str, float] = {}
            for part in raw.split(","):
                name, ratio = part.split(":")
                cats[name.strip()] = float(ratio)
            if not cats:
                raise ValueError("no categories given")
            if abs(sum(cats.values()) - 1.0) > 0.01:
                cats = normalize_categories(cats)
                print("Category proportions normalised to sum to 1.")
            return cats
        except ValueError as exc:
            print(f"Invalid input ({exc}); please try again.")


# ---------------------------------------------------------------- domain helpers

def _print_validation(project: Project) -> bool:
    errors, warnings = validate_project(project)
    for msg in errors:
        print(f"  ERROR:   {msg}")
    for msg in warnings:
        print(f"  WARNING: {msg}")
    if not errors and not warnings:
        print("  Validation passed with no warnings.")
    return not errors


def _run_analysis(project: Project) -> tuple[dict, dict]:
    prediction = predict_daily_orders(project)
    analysis = analyze_costs_and_profits(project, prediction)
    analysis.update(perform_sensitivity_analysis(project, analysis))
    return prediction, analysis


def _require(state: dict) -> Project:
    if state["project"] is None:
        raise ValueError("No project loaded. Create, load or import a project first.")
    return state["project"]


def _create_project_interactive() -> Project | None:
    print("Enter the project data. Benchmarks are shown in brackets.")
    name = _ask("Project name")
    city = _ask("City")
    area = _ask("Region / area")
    circle = _ask("Business district type (CBD, commercial, office, mall, residential, school, tourist, ...)")
    longitude = _ask_float("Longitude", -180, 180)
    latitude = _ask_float("Latitude", -90, 90)
    categories = _ask_categories()
    price = _ask_float("Average item price", 0.01, 100000)
    customers = _ask_float("Daily customer exposure (nearby potential customers per day)", 0, 10_000_000)
    conversion = _ask_float("In-store conversion rate (decimal)", 0.0001, 1, benchmark=benchmark_text("conversion_rate"))
    ingredient = _ask_float("Ingredient cost ratio (decimal)", 0, 1, benchmark=benchmark_text("ingredient_cost_ratio"))
    packaging = _ask_float("Packaging cost ratio (decimal)", 0, 1, benchmark=benchmark_text("packaging_cost_ratio"))
    rent = _ask_float("Monthly rent", 0, 100_000_000)
    labor = _ask_float("Monthly labor cost", 0, 100_000_000)
    marketing = _ask_float("Monthly marketing cost", 0, 100_000_000)
    commission = _ask_float("Commission rate (decimal)", 0, 1, benchmark=benchmark_text("commission_rate"))
    platform = _ask_float("Platform fee rate (decimal)", 0, 1, benchmark=benchmark_text("platform_fee_rate"))
    investment = _ask_float("Initial investment", 0, 1_000_000_000)

    project = Project(
        name=name,
        city=city,
        area=area,
        business_circle_type=circle,
        longitude=longitude,
        latitude=latitude,
        categories=categories,
        avg_item_price=price,
        daily_customers=customers,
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
    if not _print_validation(project):
        print("The project has errors and was not accepted. Please re-enter it.")
        return None
    return project


def _print_forecast(prediction: dict) -> None:
    print(f"  Average daily orders : {prediction['predicted_daily_orders']:.1f}")
    print(f"  Customer unit price  : {prediction['effective_unit_price']:.2f} "
          f"(list {prediction['original_unit_price']:.2f}, subsidy {prediction['platform_subsidy_rate'] * 100:.1f}%)")
    print(f"  Weekday orders       : {prediction['weekday_orders']:.1f}")
    print(f"  Weekend orders       : {prediction['weekend_orders']:.1f}")
    print(f"  Holiday orders       : {prediction['holiday_orders']:.1f} (factor {prediction['holiday_factor']:.2f})")
    print("  Fluctuation curve:")
    for day, value in prediction["fluctuation_curve"].items():
        print(f"    {day:<10} {value:8.1f}")


def _print_analysis(analysis: dict) -> None:
    payback = analysis["payback_period_months"]
    payback_text = f"{payback:.1f} months" if payback != float("inf") else "Never pays back"
    be = analysis["break_even_daily_orders"]
    be_text = f"{be:.1f} orders/day" if be != float("inf") else "Not reachable"
    print(f"  Average daily orders : {analysis['predicted_daily_orders']:.1f}")
    print(f"  Customer unit price  : {analysis['avg_item_price']:.2f}")
    print(f"  Monthly revenue      : {analysis['monthly_revenue']:,.0f}")
    print(f"  Gross profit margin  : {analysis['gross_profit_margin'] * 100:.2f}%")
    print(f"  Monthly net profit   : {analysis['net_profit']:,.0f}")
    print(f"  Payback period       : {payback_text}")
    print(f"  Break-even           : {be_text}")
    print("  Sensitivity ranking (impact on monthly net profit for +/-10%):")
    for i, (label, value) in enumerate(analysis["sensitivity_analysis"], start=1):
        print(f"    {i:>2}. {label:<28} {value:,.0f}")
    print("  Suggestions:")
    for suggestion in analysis["suggestions"]:
        print(f"    - {suggestion}")


# ---------------------------------------------------------------- handlers

def _handle_create(state: dict) -> None:
    project = _create_project_interactive()
    if project is None:
        return
    state["project"] = project
    path = save_project(project)
    print(f"Project '{project.name}' created and saved to {path}.")


def _handle_load(state: dict) -> None:
    names = list_project_names()
    if names:
        print("Saved projects: " + ", ".join(names))
    project = load_project(_ask("Project name or JSON file path"))
    state["project"] = project
    print(f"Project '{project.name}' loaded.")
    _print_validation(project)


def _handle_save(state: dict) -> None:
    project = _require(state)
    path = save_project(project)
    print(f"Project saved to {path}.")


def _handle_import(state: dict) -> None:
    path = _ask("CSV file path", str(TEMPLATE_CSV))
    projects, messages = import_projects_from_csv(path)
    for msg in messages:
        print(f"  {msg}")
    if not projects:
        print("No valid projects were imported.")
        return
    print(f"Imported {len(projects)} project(s). Key metrics:")
    print(f"  {'Name':<20} {'Orders/day':>11} {'Net profit':>14} {'Payback':>18}")
    for project in projects:
        save_project(project)
        _, analysis = _run_analysis(project)
        payback = analysis["payback_period_months"]
        payback_text = f"{payback:.1f} months" if payback != float("inf") else "Never"
        print(f"  {project.name:<20} {analysis['predicted_daily_orders']:>11.1f} "
              f"{analysis['net_profit']:>14,.0f} {payback_text:>18}")
    state["project"] = projects[0]
    print(f"'{projects[0].name}' is now the current project. All projects were saved as JSON.")


def _handle_settings(state: dict) -> None:
    s = FORECAST_SETTINGS
    print("Adjust forecast parameters (press Enter to keep the current value).")
    s.platform_subsidy_rate = _ask_optional_float("Platform subsidy rate (0-0.5)",
                                                  s.platform_subsidy_rate, 0.0, 0.5)
    s.price_elasticity = _ask_optional_float("Price elasticity coefficient (0-5)",
                                             s.price_elasticity, 0.0, 5.0)
    s.category_influence = _ask_optional_float("Category influence factor (0.1-3)",
                                               s.category_influence, 0.1, 3.0)
    print("Settings updated.")


def _handle_forecast(state: dict) -> None:
    project = _require(state)
    _print_forecast(predict_daily_orders(project))


def _handle_costs(state: dict) -> None:
    project = _require(state)
    _, analysis = _run_analysis(project)
    _print_analysis(analysis)


def _handle_report(state: dict) -> None:
    project = _require(state)
    _, analysis = _run_analysis(project)
    path = generate_md_report(project, analysis)
    print(f"Feasibility report written to {path}")


def _handle_validate(state: dict) -> None:
    project = _require(state)
    _print_validation(project)


HANDLERS = {
    "1": _handle_create,
    "2": _handle_load,
    "3": _handle_save,
    "4": _handle_import,
    "5": _handle_settings,
    "6": _handle_forecast,
    "7": _handle_costs,
    "8": _handle_report,
    "9": _handle_validate,
}


def main(argv: list[str] | None = None) -> int:
    """Run the interactive menu loop. Returns the process exit code."""
    state: dict = {"project": None}
    print("Satellite Store Business Planning and Forecasting System")
    while True:
        print(MENU)
        try:
            choice = input("Select an option: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nGoodbye.")
            return 0
        if choice in ("0", "q", "Q", "exit"):
            print("Goodbye.")
            return 0
        handler = HANDLERS.get(choice)
        if handler is None:
            print("Unknown option, please try again.")
            continue
        try:
            handler(state)
        except (ValueError, OSError) as exc:
            print(f"Error: {exc}")


if __name__ == "__main__":
    raise SystemExit(main())
