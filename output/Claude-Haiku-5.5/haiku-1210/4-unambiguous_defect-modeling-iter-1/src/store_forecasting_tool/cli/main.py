"""Interactive command-line interface for the store planning tool."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

from ..analysis.cost_analyzer import (
    analyze_costs_and_profits,
    perform_sensitivity_analysis,
    SENSITIVITY_LABELS,
)
from ..analysis.prediction_engine import (
    DEFAULT_CATEGORY_INFLUENCE,
    DEFAULT_PLATFORM_SUBSIDY_RATE,
    DEFAULT_PRICE_ELASTICITY,
    simulate_orders,
)
from ..core.csv_importer import import_projects_from_csv
from ..core.paths import TEMPLATE_CSV_PATH
from ..core.project_models import KNOWN_BUSINESS_CIRCLE_TYPES, Project
from ..core.project_storage import list_projects, load_project, save_project
from .report_generator import generate_md_report

EDITABLE_TEXT_FIELDS = ("city", "area", "business_circle_type")
EDITABLE_NUMBER_FIELDS = (
    "longitude",
    "latitude",
    "avg_item_price",
    "daily_customers",
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "monthly_rent",
    "monthly_labor_cost",
    "monthly_marketing_cost",
    "commission_rate",
    "platform_fee_rate",
    "initial_investment",
)

MENU = """
==== Satellite Store Business Planning & Forecasting ====
 1. Create new project
 2. Load project file
 3. Save current project
 4. Edit current project parameters
 5. Import projects from CSV (template: src/data/template.csv)
 6. Adjust forecast parameters (subsidy / elasticity / category influence)
 7. Run analysis and show KPIs
 8. Export Markdown feasibility report
 0. Exit
"""


# ---------------------------------------------------------------------- #
# Input helpers
# ---------------------------------------------------------------------- #
def _read(prompt: str, default: Optional[Any] = None) -> str:
    hint = f" [{default}]" if default not in (None, "") else ""
    try:
        raw = input(f"{prompt}{hint}: ").strip()
    except EOFError:
        raise SystemExit("Input closed; exiting.")
    if raw == "" and default is not None:
        return str(default)
    return raw


def _ask_text(prompt: str, default: Optional[str] = None, allow_empty: bool = False) -> str:
    while True:
        raw = _read(prompt, default)
        if raw or allow_empty:
            return raw
        print("A value is required.")


def _ask_number(
    prompt: str,
    default: Optional[float] = None,
    minimum: Optional[float] = None,
    maximum: Optional[float] = None,
) -> float:
    while True:
        raw = _read(prompt, default)
        try:
            value = float(raw)
        except ValueError:
            print("Please enter a valid number.")
            continue
        if minimum is not None and value < minimum:
            print(f"Value must be >= {minimum}.")
            continue
        if maximum is not None and value > maximum:
            print(f"Value must be <= {maximum}.")
            continue
        return value


def parse_categories(text: str) -> Dict[str, float]:
    """Parse 'name:ratio,name:ratio' into a dictionary; ratios above 1 are read as percentages."""
    result: Dict[str, float] = {}
    for part in text.split(","):
        part = part.strip()
        if not part:
            continue
        if ":" not in part:
            raise ValueError(f"Invalid category entry '{part}'; use name:ratio")
        name, ratio = part.split(":", 1)
        value = float(ratio)
        if 1.0 < value <= 100.0:
            value /= 100.0
        if not name.strip():
            raise ValueError("Category name must not be empty.")
        result[name.strip()] = value
    if not result:
        raise ValueError("At least one category is required.")
    return result


def _ask_categories(default: str) -> Dict[str, float]:
    while True:
        text = _ask_text("Category proportions (name:ratio,...)", default)
        try:
            return parse_categories(text)
        except ValueError as exc:
            print(f"Invalid input: {exc}")


def _print_warnings_and_errors(errors: List[str], warnings: List[str]) -> None:
    for warning in warnings:
        print(f"  WARNING: {warning}")
    for error in errors:
        print(f"  ERROR: {error}")


# ---------------------------------------------------------------------- #
# Analysis helpers
# ---------------------------------------------------------------------- #
def run_full_analysis(project: Project, forecast_params: Dict[str, float]) -> Dict[str, Any]:
    prediction = simulate_orders(project, **forecast_params)
    analysis = analyze_costs_and_profits(project, prediction)
    sensitivity = perform_sensitivity_analysis(project, analysis)
    return {**analysis, **sensitivity}


def print_kpis(project: Project, results: Dict[str, Any]) -> None:
    print(f"\n--- Key performance indicators: {project.name} ---")
    print(f"Average daily order volume : {results['predicted_daily_orders']:.2f} orders/day")
    print(f"Customer unit price        : {results['customer_unit_price']:,.2f}")
    print(f"Gross profit margin        : {results['gross_profit_margin']:.2%}")
    print(f"Monthly net profit         : {results['net_profit']:,.2f}")
    print(f"Payback period             : {results['payback_period_months']:.1f} months "
          f"({results['payback_note']})")
    be = results["break_even_order_volume"]
    print(f"Break-even volume          : {be:,.2f} orders/day")

    print("\nSensitivity ranking (impact of +10% on monthly net profit):")
    for rank, (factor, impact) in enumerate(results["sensitivity_analysis"], start=1):
        label = SENSITIVITY_LABELS.get(factor, factor)
        print(f"  {rank:>2}. {label:<28} {impact:,.2f}")

    print("\nImprovement suggestions:")
    for index, suggestion in enumerate(results["suggestions"], start=1):
        print(f"  {index}. {suggestion}")


def _ensure_results(state: Dict[str, Any]) -> Dict[str, Any]:
    project = state.get("project")
    if project is None:
        raise ValueError("No project is loaded. Create, load or import a project first.")
    if state.get("results") is None:
        state["results"] = run_full_analysis(project, state["forecast"])
    return state["results"]


# ---------------------------------------------------------------------- #
# Actions
# ---------------------------------------------------------------------- #
def create_project_interactive() -> Optional[Project]:
    print("\n--- Create a new satellite store project ---")
    print("Known business district types: " + ", ".join(KNOWN_BUSINESS_CIRCLE_TYPES))
    print("Ratios are fractions (enter 0.30 for 30%).")

    name = _ask_text("Project name")
    city = _ask_text("City", "", allow_empty=True)
    area = _ask_text("Area / region", "", allow_empty=True)
    circle = _ask_text("Business district type", "commercial")
    longitude = _ask_number("Longitude (-180 to 180)", 0.0, -180.0, 180.0)
    latitude = _ask_number("Latitude (-90 to 90)", 0.0, -90.0, 90.0)
    categories = _ask_categories("main:0.6,drink:0.2,snack:0.2")
    avg_item_price = _ask_number("Average item price", 30.0, minimum=0.01)
    daily_customers = _ask_number("Daily exposed customers", 800.0, minimum=0.0)
    conversion_rate = _ask_number("In-store conversion rate (0-1)", 0.30, 0.0001, 1.0)
    ingredient_cost_ratio = _ask_number("Ingredient cost ratio (0-1)", 0.30, 0.0, 1.0)
    packaging_cost_ratio = _ask_number("Packaging cost ratio (0-1)", 0.05, 0.0, 1.0)
    monthly_rent = _ask_number("Monthly rent", 30000.0, minimum=0.0)
    monthly_labor_cost = _ask_number("Monthly core labor cost", 60000.0, minimum=0.0)
    monthly_marketing_cost = _ask_number("Monthly marketing cost", 5000.0, minimum=0.0)
    commission_rate = _ask_number("Delivery commission rate (0-1)", 0.03, 0.0, 1.0)
    platform_fee_rate = _ask_number("Platform fee rate (0-1)", 0.06, 0.0, 1.0)
    initial_investment = _ask_number("Initial investment", 500000.0, minimum=0.0)

    project = Project(
        name=name,
        city=city,
        area=area,
        business_circle_type=circle,
        longitude=longitude,
        latitude=latitude,
        categories=categories,
        avg_item_price=avg_item_price,
        daily_customers=daily_customers,
        conversion_rate=conversion_rate,
        ingredient_cost_ratio=ingredient_cost_ratio,
        packaging_cost_ratio=packaging_cost_ratio,
        monthly_rent=monthly_rent,
        monthly_labor_cost=monthly_labor_cost,
        monthly_marketing_cost=monthly_marketing_cost,
        commission_rate=commission_rate,
        platform_fee_rate=platform_fee_rate,
        initial_investment=initial_investment,
    )
    errors, warnings = project.validate()
    _print_warnings_and_errors(errors, warnings)
    if errors:
        print("Project was not created because of the errors above.")
        return None
    return project


def action_create(state: Dict[str, Any]) -> None:
    project = create_project_interactive()
    if project is not None:
        state.update(project=project, project_path=None, results=None)
        print(f"Project '{project.name}' created and set as current.")


def action_load(state: Dict[str, Any]) -> None:
    files = list_projects()
    if files:
        print("\nAvailable project files:")
        for index, path in enumerate(files, start=1):
            print(f"  {index}. {path.name}")
    else:
        print("No project files found in src/data/projects/.")
    raw = _read("Enter a project number or a file path")
    if not raw:
        return
    if raw.isdigit() and files:
        number = int(raw)
        if not 1 <= number <= len(files):
            raise ValueError("Project number out of range.")
        path = files[number - 1]
    else:
        path = Path(raw)
    project = load_project(path)
    errors, warnings = project.validate()
    _print_warnings_and_errors(errors, warnings)
    state.update(project=project, project_path=path, results=None)
    print(f"Loaded project '{project.name}' from {path}.")


def action_save(state: Dict[str, Any]) -> None:
    project = state.get("project")
    if project is None:
        raise ValueError("No project is loaded.")
    errors, warnings = project.validate()
    _print_warnings_and_errors(errors, warnings)
    if errors:
        raise ValueError("Fix the errors before saving.")
    path = save_project(project, file_path=state.get("project_path"))
    state["project_path"] = path
    print(f"Project saved to {path}.")


def action_edit(state: Dict[str, Any]) -> None:
    project = state.get("project")
    if project is None:
        raise ValueError("No project is loaded.")
    fields = EDITABLE_TEXT_FIELDS + EDITABLE_NUMBER_FIELDS + ("categories",)
    print("\nEditable fields: " + ", ".join(fields))
    field_name = _read("Field to edit").strip()
    if field_name not in fields:
        raise ValueError(f"Unknown field '{field_name}'.")

    if field_name in EDITABLE_TEXT_FIELDS:
        candidate = project.copy_with(**{field_name: _ask_text(field_name, getattr(project, field_name), True)})
    elif field_name == "categories":
        current = ",".join(f"{k}:{v}" for k, v in project.categories.items())
        candidate = project.copy_with(categories=_ask_categories(current))
    else:
        value = _ask_number(field_name, float(getattr(project, field_name)))
        candidate = project.copy_with(**{field_name: value})

    errors, warnings = candidate.validate()
    _print_warnings_and_errors(errors, warnings)
    if errors:
        print("Change rejected; the project is unchanged.")
        return
    state.update(project=candidate, results=None)
    print("Project parameter updated.")


def action_import_csv(state: Dict[str, Any]) -> None:
    path = _ask_text("CSV file path", str(TEMPLATE_CSV_PATH))
    projects, messages = import_projects_from_csv(path)
    for message in messages:
        print(message)
    if not projects:
        print("No valid projects were imported.")
        return

    print("\nImported project summary:")
    for index, project in enumerate(projects, start=1):
        results = run_full_analysis(project, state["forecast"])
        print(
            f"  {index}. {project.name}: orders/day {results['predicted_daily_orders']:.2f}, "
            f"monthly net profit {results['net_profit']:,.2f}, "
            f"payback {results['payback_period_months']:.1f} months"
        )

    choice = int(_ask_number("Select a project number to make current (0 to skip)", 1, 0, len(projects)))
    if choice:
        state.update(project=projects[choice - 1], project_path=None, results=None)
        print(f"Current project set to '{projects[choice - 1].name}'.")

    if _read("Save all imported projects to src/data/projects/? (y/N)", "n").lower() == "y":
        for project in projects:
            saved = save_project(project)
            print(f"Saved {saved}.")


def action_forecast_params(state: Dict[str, Any]) -> None:
    subsidy = _ask_number(
        "Platform subsidy rate (0-0.5)", DEFAULT_PLATFORM_SUBSIDY_RATE, 0.0, 0.5
    )
    elasticity = _ask_number("Price elasticity coefficient", DEFAULT_PRICE_ELASTICITY, 0.01)
    influence = _ask_number("Category influence factor", DEFAULT_CATEGORY_INFLUENCE, 0.01)
    state["forecast"] = {
        "platform_subsidy_rate": subsidy,
        "price_elasticity_coefficient": elasticity,
        "category_influence_factor": influence,
    }
    state["results"] = None
    print("Forecast parameters updated.")


def action_analyze(state: Dict[str, Any]) -> None:
    state["results"] = None
    results = _ensure_results(state)
    print_kpis(state["project"], results)


def action_export(state: Dict[str, Any]) -> None:
    results = _ensure_results(state)
    path = generate_md_report(state["project"], results)
    print(f"Feasibility report written to {path}")


# ---------------------------------------------------------------------- #
# Main loop
# ---------------------------------------------------------------------- #
def main(argv: Optional[List[str]] = None) -> int:
    state: Dict[str, Any] = {
        "project": None,
        "project_path": None,
        "forecast": {
            "platform_subsidy_rate": DEFAULT_PLATFORM_SUBSIDY_RATE,
            "price_elasticity_coefficient": DEFAULT_PRICE_ELASTICITY,
            "category_influence_factor": DEFAULT_CATEGORY_INFLUENCE,
        },
        "results": None,
    }
    handlers = {
        "1": action_create,
        "2": action_load,
        "3": action_save,
        "4": action_edit,
        "5": action_import_csv,
        "6": action_forecast_params,
        "7": action_analyze,
        "8": action_export,
    }

    while True:
        print(MENU)
        choice = _read("Select an option")
        if choice == "0":
            print("Goodbye.")
            return 0
        handler = handlers.get(choice)
        if handler is None:
            print("Unknown option, please try again.")
            continue
        try:
            handler(state)
        except (ValueError, OSError, KeyError, FileNotFoundError) as exc:
            print(f"Error: {exc}")
