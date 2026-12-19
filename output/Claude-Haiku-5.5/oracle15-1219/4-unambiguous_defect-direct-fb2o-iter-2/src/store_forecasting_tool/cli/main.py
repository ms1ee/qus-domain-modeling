"""Interactive command-line interface for the store planning tool."""
from __future__ import annotations

from typing import Optional, Tuple

from ..analysis.cost_analyzer import analyze_costs_and_profits, format_metric, perform_sensitivity_analysis
from ..analysis.prediction_engine import (
    SIMULATION_PARAMS,
    predict_daily_orders,
    reset_simulation_params,
    set_simulation_param,
)
from ..core.csv_importer import CSV_TEMPLATE_PATH, import_projects_from_csv
from ..core.project_io import list_projects, load_project, save_project
from ..core.project_models import Project, normalise_ratio, parse_categories
from ..core.validation import validate_project
from .report_generator import EVALUATION_DIR, generate_md_report

MENU = """
==== Satellite Store Business Planning and Forecasting ====
1. Create new project (interactive)
2. Load project
3. Save current project
4. Import projects from CSV
5. Run forecast and cost analysis
6. Show break-even and sensitivity analysis
7. Adjust simulation parameters
8. Export feasibility report (Markdown)
0. Exit
"""

PARAM_LABELS = {
    "platform_subsidy_rate": "Platform subsidy rate (default 0.05)",
    "price_elasticity": "Price elasticity coefficient (default 1.5)",
    "category_influence": "Category influence factor (default 1.0)",
    "holiday_uplift": "Holiday uplift multiplier (default 1.3)",
}


class _State:
    def __init__(self) -> None:
        self.project: Optional[Project] = None


def _ask(prompt: str, default: Optional[str] = None) -> str:
    suffix = f" [{default}]" if default not in (None, "") else ""
    raw = input(f"{prompt}{suffix}: ").strip()
    if raw:
        return raw
    return "" if default is None else str(default)


def _ask_float(prompt: str, default: float, low: float, high: float) -> float:
    while True:
        raw = _ask(prompt, default)
        try:
            value = float(raw)
        except ValueError:
            print("Please enter a number.")
            continue
        if value < low or value > high:
            print(f"Value must be between {low} and {high}.")
            continue
        return value


def _ask_ratio(prompt: str, default: float) -> float:
    value = _ask_float(prompt + " (fraction or percent)", normalise_ratio(default) if default > 1 else default, 0.0, 100.0)
    return normalise_ratio(value)


def _show_validation(project: Project) -> bool:
    errors, warnings = validate_project(project)
    for message in errors:
        print(f"  [ERROR] {message}")
    for message in warnings:
        print(f"  [WARNING] {message}")
    if not errors and not warnings:
        print("  Validation passed with no warnings.")
    return not errors


def create_project_interactive() -> Project:
    """Prompt the user for all project inputs."""
    defaults = Project(name="draft")
    name = _ask("Project name", "new_store")
    city = _ask("City", "")
    area = _ask("Region / district", "")
    print("Business district types: commercial, office, mixed, university, tourist, transport hub, residential, suburban")
    circle = _ask("Business district type", defaults.business_circle_type).lower()
    longitude = _ask_float("Longitude", 0.0, -180.0, 180.0)
    latitude = _ask_float("Latitude", 0.0, -90.0, 90.0)
    while True:
        categories = parse_categories(_ask("Category proportions (e.g. Main:0.5,Drink:0.3,Dessert:0.2)", "Main:0.6,Drink:0.4"))
        if categories:
            break
        print("Please enter at least one category.")
    avg_price = _ask_float("Average item price", defaults.avg_item_price, 0.01, 10000.0)
    daily_customers = _ask_float("Daily customers (exposure base)", defaults.daily_customers, 0.0, 100000.0)
    conversion = _ask_ratio("In-store conversion rate", defaults.conversion_rate)
    ingredient = _ask_ratio("Ingredient cost ratio", defaults.ingredient_cost_ratio)
    packaging = _ask_ratio("Packaging cost ratio", defaults.packaging_cost_ratio)
    rent = _ask_float("Monthly rent", defaults.monthly_rent, 0.0, 1e8)
    labor = _ask_float("Monthly core labor cost", defaults.monthly_labor_cost, 0.0, 1e8)
    marketing = _ask_float("Monthly marketing cost", defaults.monthly_marketing_cost, 0.0, 1e8)
    commission = _ask_ratio("Commission rate", defaults.commission_rate)
    platform_fee = _ask_ratio("Platform fee rate", defaults.platform_fee_rate)
    investment = _ask_float("Initial investment", defaults.initial_investment, 0.0, 1e10)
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
    )


def _run_analysis(project: Project) -> Tuple[dict, dict]:
    prediction = predict_daily_orders(project)
    analysis = analyze_costs_and_profits(project, prediction)
    analysis.update(perform_sensitivity_analysis(project, analysis))
    return prediction, analysis


def _print_kpis(prediction: dict, analysis: dict) -> None:
    print("\n--- Forecast ---")
    print(f"  Exposed customers/day : {prediction['exposure_customers']:,.1f}")
    print(f"  In-store conversion   : {prediction['in_store_conversion']:.1%}")
    print(f"  Order conversion      : {prediction['order_conversion']:.1%}")
    print(f"  Weekday / weekend / holiday orders: "
          f"{prediction['period_orders']['weekday']:.1f} / "
          f"{prediction['period_orders']['weekend']:.1f} / "
          f"{prediction['period_orders']['holiday']:.1f}")
    print("\n--- Key performance indicators ---")
    print(f"  Average daily orders  : {analysis['predicted_daily_orders']:,.1f}")
    print(f"  Customer unit price   : {analysis['avg_item_price']:,.2f}")
    print(f"  Gross profit margin   : {format_metric(analysis['gross_profit_margin'], 'pct')}")
    print(f"  Monthly net profit    : {analysis['net_profit']:,.2f}")
    print(f"  Payback period        : {format_metric(analysis['payback_period_months'], 'months')}")
    print(f"  Break-even orders/day : {format_metric(analysis['break_even_daily_orders'], 'pct') if False else _fmt_be(analysis['break_even_daily_orders'])}")


def _fmt_be(value: float) -> str:
    if value == float("inf"):
        return "not reached"
    return f"{value:,.1f}"


def _print_sensitivity(analysis: dict) -> None:
    print("\n--- Sensitivity ranking (impact on monthly net profit of +10%) ---")
    for rank, (factor, impact) in enumerate(analysis["sensitivity_analysis"], start=1):
        print(f"  {rank}. {factor:<24} {impact:+,.2f}")
    print("\n--- Suggestions ---")
    for index, text in enumerate(analysis["suggestions"], start=1):
        print(f"  {index}. {text}")


def _require_project(state: _State) -> Optional[Project]:
    if state.project is None:
        print("No project loaded. Create, load or import a project first.")
        return None
    return state.project


def _handle_import(state: _State) -> None:
    path = _ask("CSV file path", str(CSV_TEMPLATE_PATH))
    try:
        projects = import_projects_from_csv(path)
    except (OSError, ValueError) as exc:
        print(f"Import failed: {exc}")
        return
    print(f"Imported {len(projects)} project(s):")
    for index, project in enumerate(projects, start=1):
        print(f"  {index}. {project.name} ({project.city} {project.area}), "
              f"price={project.avg_item_price}, customers={project.daily_customers}")
    choice = int(_ask_float("Select project number to work on", 1, 1, len(projects)))
    state.project = projects[choice - 1]
    _show_validation(state.project)
    if _ask("Save imported project to src/data/projects? (y/n)", "y").lower().startswith("y"):
        print(f"Saved to {save_project(state.project)}")


def _handle_params() -> None:
    keys = list(PARAM_LABELS)
    for index, key in enumerate(keys, start=1):
        print(f"  {index}. {PARAM_LABELS[key]} - current {SIMULATION_PARAMS[key]}")
    print("  R. Reset to defaults")
    choice = _ask("Select parameter (or R)", "")
    if choice.lower() == "r":
        reset_simulation_params()
        print("Parameters reset to defaults.")
        return
    if not choice.isdigit() or not (1 <= int(choice) <= len(keys)):
        print("Invalid selection.")
        return
    key = keys[int(choice) - 1]
    low_high = {
        "platform_subsidy_rate": (0.0, 0.5),
        "price_elasticity": (0.0, 5.0),
        "category_influence": (0.1, 3.0),
        "holiday_uplift": (1.0, 3.0),
    }[key]
    value = _ask_float(f"New value for {key}", SIMULATION_PARAMS[key], low_high[0], low_high[1])
    set_simulation_param(key, value)
    print(f"{key} set to {value}.")


def main(argv: Optional[list] = None) -> int:
    """Run the interactive command-line application and return an exit code."""
    state = _State()
    try:
        while True:
            print(MENU)
            choice = _ask("Select option", "5")
            if choice == "0":
                print("Goodbye.")
                return 0
            elif choice == "1":
                project = create_project_interactive()
                if _show_validation(project):
                    state.project = project
                    print(f"Project '{project.name}' created.")
                    if _ask("Save project to src/data/projects? (y/n)", "y").lower().startswith("y"):
                        print(f"Saved to {save_project(project)}")
                else:
                    print("Project not accepted because of validation errors; please re-enter it.")
            elif choice == "2":
                print("Saved projects:", ", ".join(list_projects()) or "(none)")
                name = _ask("Project name or file path")
                try:
                    state.project = load_project(name)
                    print(f"Loaded '{state.project.name}'.")
                    _show_validation(state.project)
                except (OSError, ValueError) as exc:
                    print(f"Load failed: {exc}")
            elif choice == "3":
                project = _require_project(state)
                if project is not None:
                    print(f"Saved to {save_project(project)}")
            elif choice == "4":
                _handle_import(state)
            elif choice == "5":
                project = _require_project(state)
                if project is not None:
                    _show_validation(project)
                    prediction, analysis = _run_analysis(project)
                    _print_kpis(prediction, analysis)
            elif choice == "6":
                project = _require_project(state)
                if project is not None:
                    _, analysis = _run_analysis(project)
                    print(f"\nBreak-even average daily orders: {_fmt_be(analysis['break_even_daily_orders'])}")
                    print(f"Contribution per order: {analysis['contribution_per_order']:,.2f}")
                    _print_sensitivity(analysis)
            elif choice == "7":
                _handle_params()
            elif choice == "8":
                project = _require_project(state)
                if project is not None:
                    _, analysis = _run_analysis(project)
                    path = generate_md_report(project, analysis)
                    print(f"Report written to {path}")
                    print(f"Chart written to {EVALUATION_DIR / (project.name + '_break_even_chart.png')}")
            else:
                print("Unknown option.")
    except (EOFError, KeyboardInterrupt):
        print("\nExiting.")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
