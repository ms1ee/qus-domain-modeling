"""Interactive command-line interface for the store planning tool."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Callable, Dict, List, Optional

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.constants import (
    DEFAULT_CATEGORY_INFLUENCE_FACTOR,
    DEFAULT_PLATFORM_SUBSIDY_RATE,
    DEFAULT_PRICE_ELASTICITY,
    PROJECTS_DIR,
    SETTING_CATEGORY_INFLUENCE,
    SETTING_PRICE_ELASTICITY,
    SETTING_SUBSIDY_RATE,
    TEMPLATE_PATH,
)
from ..core.csv_import import import_projects_from_csv
from ..core.project_io import list_project_files, load_project, save_project
from ..core.project_models import Project
from ..core.validation import ValidationResult, has_errors, validate_project
from .report_generator import EVALUATION_DIR, generate_md_report

MENU = """
========== Satellite Store Business Planning & Forecasting ==========
 1. Create new project
 2. Load project from JSON
 3. Save current project
 4. Import projects from CSV
 5. Adjust forecast parameters
 6. Run order volume forecast
 7. Run cost / profit / break-even analysis
 8. Export feasibility report (Markdown)
 9. Show current project
 0. Exit
"""


class AppState:
    """Holds the current project and the latest computed results."""

    def __init__(self) -> None:
        self.project: Optional[Project] = None
        self.prediction: Optional[Dict] = None
        self.results: Optional[Dict] = None

    def reset_results(self) -> None:
        self.prediction = None
        self.results = None


def _ask(prompt: str, default: Optional[str] = None) -> str:
    suffix = f" [{default}]" if default not in (None, "") else ""
    text = input(f"{prompt}{suffix}: ").strip()
    if not text and default is not None:
        return str(default)
    return text


def _ask_text(prompt: str, default: Optional[str] = None) -> str:
    while True:
        value = _ask(prompt, default)
        if value:
            return value
        print("A value is required.")


def _ask_number(
    prompt: str,
    default: float,
    minimum: Optional[float] = None,
    maximum: Optional[float] = None,
    percent: bool = False,
) -> float:
    shown = default * 100 if percent else default
    label = prompt + (" (%)" if percent else "")
    while True:
        raw = _ask(label, f"{shown:g}")
        try:
            value = float(raw.rstrip("%").replace(",", ""))
        except ValueError:
            print("Please enter a number.")
            continue
        if percent:
            value /= 100.0
        if minimum is not None and value < minimum:
            print(f"Value must be >= {minimum * 100 if percent else minimum:g}.")
            continue
        if maximum is not None and value > maximum:
            print(f"Value must be <= {maximum * 100 if percent else maximum:g}.")
            continue
        return value


def _ask_yes_no(prompt: str, default: bool = False) -> bool:
    hint = "Y/n" if default else "y/N"
    while True:
        raw = _ask(f"{prompt} ({hint})", None).lower()
        if raw == "":
            return default
        if raw in ("y", "yes"):
            return True
        if raw in ("n", "no"):
            return False
        print("Please answer y or n.")


def _ask_categories() -> Dict[str, float]:
    print("Enter category proportions as 'name=percent' (e.g. Staple=40).")
    print("Press Enter on an empty line to finish.")
    categories: Dict[str, float] = {}
    while True:
        raw = input("Category: ").strip()
        if not raw:
            if categories:
                break
            print("At least one category is required.")
            continue
        if "=" not in raw:
            print("Use the format name=percent.")
            continue
        name, value = raw.split("=", 1)
        try:
            percent = float(value.strip().rstrip("%"))
        except ValueError:
            print("Percent must be a number.")
            continue
        categories[name.strip()] = percent / 100.0
        total = sum(categories.values()) * 100
        print(f"  Total so far: {total:.1f}%")
    return categories


def _print_validation(results: List[ValidationResult]) -> None:
    for item in results:
        status = "OK" if item.is_valid else "ERROR"
        print(f"  [{status}] {item.parameter_name}: {item.message}")


def _fmt_money(value: float) -> str:
    return f"{value:,.2f}" if math.isfinite(value) else "N/A"


def _fmt_months(value: float) -> str:
    return f"{value:.1f} months" if math.isfinite(value) else "Not paid back"


def _print_kpis(results: Dict) -> None:
    print("\n--- Key performance indicators ---")
    print(f"Average daily order volume : {results['predicted_daily_orders']:.2f} orders")
    print(f"Customer unit price        : {_fmt_money(float(results['avg_item_price']))}")
    print(f"Gross profit margin        : {float(results['gross_profit_margin']) * 100:.2f}%")
    print(f"Monthly net profit         : {_fmt_money(float(results['net_profit']))}")
    print(f"Payback period             : {_fmt_months(float(results['payback_period_months']))}")
    be = float(results["break_even_daily_orders"])
    print(f"Break-even order volume    : {be:.2f} orders/day" if math.isfinite(be) else
          "Break-even order volume    : N/A")


def _print_prediction(prediction: Dict) -> None:
    print("\n--- Order volume forecast ---")
    print(f"Exposure                   : {prediction['exposure']:.2f}")
    print(f"In-store conversion rate   : {prediction['in_store_conversion_rate'] * 100:.2f}%")
    print(f"Order conversion rate      : {prediction['order_conversion_rate'] * 100:.2f}%")
    print(f"Platform subsidy rate      : {prediction['platform_subsidy_rate'] * 100:.2f}%")
    print(f"Price elasticity           : {prediction['price_elasticity_coefficient']:.2f}")
    print(f"Subsidy-adjusted price     : {prediction['subsidy_adjusted_unit_price']:.2f}")
    print(f"Category influence factor  : {prediction['category_influence_factor']:.2f}")
    print(f"Predicted daily orders     : {prediction['predicted_daily_orders']:.2f}")
    for period, values in prediction["fluctuation_curves"].items():
        print(f"Fluctuation ({period:<8}): " + ", ".join(f"{v:.2f}" for v in values))


def _require_project(state: AppState) -> Optional[Project]:
    if state.project is None:
        print("No current project. Create, load or import one first.")
        return None
    return state.project


def handle_create(state: AppState) -> None:
    print("\nEnter store information (press Enter to accept the default in brackets).")
    name = _ask_text("Project name", "store_1")
    city = _ask_text("City", "Shanghai")
    area = _ask_text("Region / area", "Downtown")
    business_type = _ask_text("Business district type (e.g. commercial, office, residential)", "commercial")
    longitude = _ask_number("Longitude", 121.47, -180, 180)
    latitude = _ask_number("Latitude", 31.23, -90, 90)
    categories = _ask_categories()
    avg_price = _ask_number("Average item price", 35.0, 0.01)
    daily_customers = _ask_number("Daily customers (exposure base)", 300.0, 0)
    conversion = _ask_number("Order conversion base rate", 0.35, 0, 1, percent=True)
    ingredient = _ask_number("Ingredient cost ratio", 0.30, 0, 1, percent=True)
    packaging = _ask_number("Packaging cost ratio", 0.05, 0, 1, percent=True)
    rent = _ask_number("Monthly rent", 30000.0, 0)
    labor = _ask_number("Monthly labor cost", 45000.0, 0)
    marketing = _ask_number("Monthly marketing cost", 5000.0, 0)
    commission = _ask_number("Commission rate", 0.18, 0, 1, percent=True)
    platform_fee = _ask_number("Platform fee rate", 0.06, 0, 1, percent=True)
    investment = _ask_number("Initial investment", 800000.0, 0)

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
        platform_fee_rate=platform_fee,
        initial_investment=investment,
    )

    print("\nValidation results:")
    results = validate_project(project)
    _print_validation(results)
    if has_errors(results):
        if not _ask_yes_no("Errors were found. Keep this project anyway?", False):
            print("Project discarded.")
            return

    state.project = project
    state.reset_results()
    print(f"Project '{name}' is now the current project.")
    if _ask_yes_no("Save the project to JSON now?", True):
        path = save_project(project)
        print(f"Saved to {path}")


def handle_load(state: AppState) -> None:
    files = list_project_files()
    if files:
        print(f"\nProject files in {PROJECTS_DIR}:")
        for index, path in enumerate(files, start=1):
            print(f"  {index}. {path.name}")
    else:
        print(f"\nNo project files found in {PROJECTS_DIR}.")
    raw = _ask_text("Enter a file number, file name or path")
    if raw.isdigit() and files and 1 <= int(raw) <= len(files):
        target: Path = files[int(raw) - 1]
    else:
        target = Path(raw)
        if not target.exists() and (PROJECTS_DIR / raw).exists():
            target = PROJECTS_DIR / raw
    state.project = load_project(target)
    state.reset_results()
    print(f"Loaded project '{state.project.name}'.")


def handle_save(state: AppState) -> None:
    project = _require_project(state)
    if project is None:
        return
    path = save_project(project)
    print(f"Project saved to {path}")


def handle_import(state: AppState) -> None:
    raw = _ask("CSV file path", str(TEMPLATE_PATH))
    job = import_projects_from_csv(Path(raw))
    print(f"\nImport status    : {job['status']}")
    print(f"Extracted metrics: {job['extracted_metrics']}")
    print(f"Projects read    : {len(job['projects'])}")
    for error in job["errors"]:
        print(f"  - {error}")

    projects: List[Project] = job["projects"]
    if not projects:
        return
    for index, project in enumerate(projects, start=1):
        print(f"  {index}. {project.name} ({project.city}, {project.area})")

    choice = _ask("Row number to use as current project (blank to skip)", "")
    if choice.isdigit() and 1 <= int(choice) <= len(projects):
        state.project = projects[int(choice) - 1]
        state.reset_results()
        print(f"Current project set to '{state.project.name}'.")

    if _ask_yes_no("Save all imported projects to JSON?", False):
        for project in projects:
            path = save_project(project)
            print(f"  saved {path}")


def handle_settings(state: AppState) -> None:
    project = _require_project(state)
    if project is None:
        return
    print("\nForecast parameters (press Enter to keep the value shown):")
    current_subsidy = project.setting(SETTING_SUBSIDY_RATE, DEFAULT_PLATFORM_SUBSIDY_RATE)
    current_elasticity = project.setting(SETTING_PRICE_ELASTICITY, DEFAULT_PRICE_ELASTICITY)
    current_category = project.setting(SETTING_CATEGORY_INFLUENCE, DEFAULT_CATEGORY_INFLUENCE_FACTOR)

    subsidy = _ask_number("Platform subsidy rate", current_subsidy, 0, 0.9, percent=True)
    elasticity = _ask_number("Price elasticity coefficient", current_elasticity, 0, 10)
    category = _ask_number("Category influence factor", current_category, 0, 10)

    project.forecast_settings[SETTING_SUBSIDY_RATE] = subsidy
    project.forecast_settings[SETTING_PRICE_ELASTICITY] = elasticity
    project.forecast_settings[SETTING_CATEGORY_INFLUENCE] = category
    state.reset_results()
    print("Forecast parameters updated.")


def handle_forecast(state: AppState) -> None:
    project = _require_project(state)
    if project is None:
        return
    state.prediction = predict_daily_orders(project)
    _print_prediction(state.prediction)


def _run_full_analysis(state: AppState) -> Optional[Dict]:
    project = _require_project(state)
    if project is None:
        return None
    prediction = predict_daily_orders(project)
    analysis = analyze_costs_and_profits(project, prediction)
    sensitivity = perform_sensitivity_analysis(project, analysis)
    state.prediction = prediction
    state.results = {**analysis, **sensitivity}
    return state.results


def handle_analysis(state: AppState) -> None:
    results = _run_full_analysis(state)
    if results is None:
        return
    _print_prediction(state.prediction)
    _print_kpis(results)
    print("\n--- Sensitivity ranking (impact on monthly net profit for +/-10%) ---")
    for rank, (name, score) in enumerate(results["sensitivity_analysis"], start=1):
        print(f"  {rank:>2}. {name:<26} {score:,.2f}")
    print("\n--- Suggestions ---")
    for suggestion in results["suggestions"]:
        print(f"  - {suggestion}")


def handle_export(state: AppState) -> None:
    project = _require_project(state)
    if project is None:
        return
    results = state.results if state.results else _run_full_analysis(state)
    if results is None:
        return
    report_path = generate_md_report(project, results)
    chart_path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    print(f"Feasibility report written to: {report_path}")
    print(f"Break-even chart written to : {chart_path}")


def handle_show(state: AppState) -> None:
    project = _require_project(state)
    if project is None:
        return
    print(f"\nProject: {project.name}")
    for key, value in project.to_dict().items():
        print(f"  {key}: {value}")


def main(argv: Optional[List[str]] = None) -> int:
    """Run the interactive menu loop. Returns the process exit code."""
    state = AppState()
    handlers: Dict[str, Callable[[AppState], None]] = {
        "1": handle_create,
        "2": handle_load,
        "3": handle_save,
        "4": handle_import,
        "5": handle_settings,
        "6": handle_forecast,
        "7": handle_analysis,
        "8": handle_export,
        "9": handle_show,
    }

    while True:
        print(MENU)
        try:
            choice = input("Select an option: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return 0

        if choice == "0":
            print("Goodbye.")
            return 0
        handler = handlers.get(choice)
        if handler is None:
            print("Unknown option, please try again.")
            continue
        try:
            handler(state)
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        except Exception as exc:  # keep the interactive session alive
            print(f"Error: {exc}")
