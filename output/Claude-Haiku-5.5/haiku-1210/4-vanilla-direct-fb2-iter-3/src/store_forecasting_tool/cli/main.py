"""Interactive command-line interface for the store forecasting tool."""
from __future__ import annotations

from dataclasses import replace
from typing import Dict, List, Optional

from ..analysis.cost_analyzer import (
    PAYBACK_CAP_MONTHS,
    analyze_costs_and_profits,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import PERIOD_TYPES, predict_daily_orders
from ..core.csv_import import extract_key_metrics, import_projects_from_csv
from ..core.project_io import list_projects, load_project, sanitize_filename, save_project
from ..core.project_models import Project
from ..core.validators import NUMERIC_RANGES, validate_project
from .report_generator import generate_md_report

MENU = """
==== Satellite Store Business Planning and Forecasting ====
1. Create a new project
2. Load a project (JSON)
3. Save current project
4. Import projects from CSV template
5. Adjust key variables
6. Run forecast and cost analysis
7. Export Markdown feasibility report
0. Exit
"""

ADJUSTABLE_FIELDS = [
    ("avg_item_price", "Average item price (CNY)"),
    ("daily_customers", "Daily customer exposure"),
    ("conversion_rate", "In-store conversion rate"),
    ("platform_subsidy_rate", "Platform subsidy rate"),
    ("price_elasticity", "Price elasticity coefficient"),
    ("category_influence_factor", "Category influence factor"),
    ("ingredient_cost_ratio", "Ingredient cost ratio"),
    ("packaging_cost_ratio", "Packaging cost ratio"),
    ("monthly_rent", "Monthly rent (CNY)"),
    ("monthly_labor_cost", "Monthly labour cost (CNY)"),
    ("monthly_marketing_cost", "Monthly marketing cost (CNY)"),
    ("commission_rate", "Platform commission rate"),
    ("platform_fee_rate", "Platform fee rate"),
    ("initial_investment", "Initial investment (CNY)"),
]


def _ask_text(label: str, default: str = "") -> str:
    raw = input(f"{label} [{default}]: ").strip()
    return raw or default


def _ask_number(label: str, default: float, low: float, high: float) -> float:
    while True:
        raw = input(f"{label} [{default}] (range {low}-{high}): ").strip()
        if raw == "":
            return float(default)
        try:
            value = float(raw.replace(",", ""))
        except ValueError:
            print("Please enter a number.")
            continue
        if not low <= value <= high:
            print(f"Value must be within [{low}, {high}].")
            continue
        return value


def _ask_field(field_name: str, label: str, default: float) -> float:
    low, high = NUMERIC_RANGES[field_name]
    return _ask_number(label, default, low, high)


def _parse_categories(text: str) -> Dict[str, float]:
    result: Dict[str, float] = {}
    for part in text.split(","):
        if not part.strip():
            continue
        if ":" not in part:
            raise ValueError(f"invalid category entry '{part}', use name:ratio")
        name, ratio = part.split(":", 1)
        value = float(ratio)
        if not 0 <= value <= 1:
            raise ValueError(f"category ratio for '{name.strip()}' must be within [0, 1]")
        result[name.strip()] = value
    return result


def _ask_categories(default: Optional[Dict[str, float]] = None) -> Dict[str, float]:
    current = default or {}
    shown = ",".join(f"{k}:{v}" for k, v in current.items())
    print("Enter categories as name:ratio pairs separated by commas, e.g. main:0.5,drink:0.3,snack:0.2")
    while True:
        raw = input(f"Categories [{shown}]: ").strip()
        if raw == "":
            return dict(current)
        try:
            return _parse_categories(raw)
        except ValueError as exc:
            print(f"Invalid categories: {exc}")


def _require_project(state: dict) -> Project:
    project = state.get("project")
    if project is None:
        raise ValueError("no project is loaded; create, load or import a project first")
    return project


def _print_warnings(warnings: List[str]) -> None:
    for warning in warnings:
        print(f"  [warning] {warning}")


def create_project_interactive() -> Project:
    """Prompt the user for all project parameters."""
    name = sanitize_filename(_ask_text("Store name", "New Store"))
    city = _ask_text("City", "")
    area = _ask_text("Region / district", "")
    circle = _ask_text(
        "Business district type (core/office/community/campus/scenic/transport)", "community"
    )
    longitude = _ask_field("longitude", "Longitude", 0.0)
    latitude = _ask_field("latitude", "Latitude", 0.0)
    categories = _ask_categories({"main": 0.5, "drink": 0.3, "snack": 0.2})
    avg_price = _ask_field("avg_item_price", "Average item price (CNY)", 30.0)
    daily_customers = _ask_field("daily_customers", "Daily customer exposure", 300.0)
    conversion = _ask_field("conversion_rate", "In-store conversion rate", 0.30)
    ingredient = _ask_field("ingredient_cost_ratio", "Ingredient cost ratio", 0.30)
    packaging = _ask_field("packaging_cost_ratio", "Packaging cost ratio", 0.03)
    rent = _ask_field("monthly_rent", "Monthly rent (CNY)", 15000.0)
    labor = _ask_field("monthly_labor_cost", "Monthly labour cost (CNY)", 20000.0)
    marketing = _ask_field("monthly_marketing_cost", "Monthly marketing cost (CNY)", 3000.0)
    commission = _ask_field("commission_rate", "Platform commission rate", 0.10)
    platform_fee = _ask_field("platform_fee_rate", "Platform fee rate", 0.01)
    investment = _ask_field("initial_investment", "Initial investment (CNY)", 300000.0)
    subsidy = _ask_field("platform_subsidy_rate", "Platform subsidy rate", 0.05)
    elasticity = _ask_field("price_elasticity", "Price elasticity coefficient", 1.5)
    influence = _ask_field("category_influence_factor", "Category influence factor", 1.0)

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
        platform_subsidy_rate=subsidy,
        price_elasticity=elasticity,
        category_influence_factor=influence,
    )


def action_create(state: dict) -> None:
    project = create_project_interactive()
    warnings = validate_project(project)
    state["project"] = project
    state["analysis"] = None
    print(f"Project '{project.name}' created.")
    _print_warnings(warnings)


def action_load(state: dict) -> None:
    names = list_projects()
    if names:
        print("Saved projects: " + ", ".join(names))
    target = _ask_text("Project name or JSON path", names[0] if names else "")
    if not target:
        raise ValueError("no project specified")
    project = load_project(target)
    state["project"] = project
    state["analysis"] = None
    print(f"Project '{project.name}' loaded.")


def action_save(state: dict) -> None:
    project = _require_project(state)
    path = save_project(project)
    print(f"Project saved to {path}")


def _print_metrics(metrics: dict) -> None:
    for key, value in metrics.items():
        print(f"  {key}: {value}")


def action_import_csv(state: dict) -> None:
    projects, warnings = import_projects_from_csv()
    for warning in warnings:
        print(f"  [import warning] {warning}")
    if not projects:
        print("No projects found in the CSV template.")
        return
    for index, project in enumerate(projects, start=1):
        print(f"[{index}] key metrics:")
        _print_metrics(extract_key_metrics(project))
    selection = _ask_number("Select project number to use", 1, 1, len(projects))
    state["project"] = projects[int(selection) - 1]
    state["analysis"] = None
    print(f"Imported project '{state['project'].name}' is now active.")


def action_adjust(state: dict) -> None:
    project = _require_project(state)
    print("Adjustable variables:")
    for index, (field_name, label) in enumerate(ADJUSTABLE_FIELDS, start=1):
        print(f"  {index}. {label} = {getattr(project, field_name)}")
    print("  c. Category composition")
    print("  s. Business district type / region")
    choice = input("Select a variable to adjust (blank to cancel): ").strip().lower()
    if choice == "":
        return
    if choice == "c":
        project = replace(project, categories=_ask_categories(project.categories))
    elif choice == "s":
        project = replace(
            project,
            business_circle_type=_ask_text("Business district type", project.business_circle_type),
            area=_ask_text("Region / district", project.area),
        )
    else:
        index = int(choice)
        if not 1 <= index <= len(ADJUSTABLE_FIELDS):
            raise ValueError("invalid selection")
        field_name, label = ADJUSTABLE_FIELDS[index - 1]
        value = _ask_field(field_name, label, float(getattr(project, field_name)))
        project = replace(project, **{field_name: value})
    state["project"] = project
    state["analysis"] = None
    validate_project(project)
    print("Variables updated. Re-run the analysis to see new results.")


def _print_kpis(project: Project, results: dict, prediction: dict) -> None:
    payback = float(results["payback_period_months"])
    payback_text = (
        "not reached" if payback >= PAYBACK_CAP_MONTHS else f"{payback:.1f} months"
    )
    print(f"\n--- Key performance indicators: {project.name} ---")
    print(f"  Average daily orders:       {results['predicted_daily_orders']:.1f}")
    print(f"  Customer unit price:        {results['customer_unit_price']:.2f} CNY")
    print(f"  Gross profit margin:        {results['gross_profit_margin']:.2%}")
    print(f"  Monthly net profit:         {results['net_profit']:,.2f} CNY")
    print(f"  Payback period:             {payback_text}")
    print(f"  Break-even daily orders:    {results['break_even_daily_orders']:.1f}")
    print("  Period order curves (daily orders):")
    for period in PERIOD_TYPES:
        print(f"    {period:<8} {prediction['period_order_curves'].get(period, 0.0):.1f}")
    ranking = results.get("sensitivity_analysis", [])
    if ranking:
        print("  Top sensitivity factors (impact on net profit %):")
        for factor, impact in ranking[:3]:
            print(f"    {factor}: {impact:.2f}%")
    suggestions = results.get("suggestions", [])
    if suggestions:
        print("  Suggestions:")
        for suggestion in suggestions:
            print(f"    - {suggestion}")


def run_analysis(state: dict) -> dict:
    project = _require_project(state)
    warnings = validate_project(project)
    _print_warnings(warnings)
    prediction = predict_daily_orders(project)
    results = analyze_costs_and_profits(project, prediction)
    results.update(perform_sensitivity_analysis(project, results))
    state["analysis"] = results
    state["prediction"] = prediction
    _print_kpis(project, results, prediction)
    return results


def action_analyze(state: dict) -> None:
    run_analysis(state)


def action_report(state: dict) -> None:
    project = _require_project(state)
    if state.get("analysis") is None:
        run_analysis(state)
    path = generate_md_report(project, state["analysis"])
    print(f"Feasibility report written to: {path}")


def main(argv=None) -> int:
    """Run the interactive menu. Returns process exit code."""
    state: dict = {"project": None, "analysis": None, "prediction": None}
    actions = {
        "1": action_create,
        "2": action_load,
        "3": action_save,
        "4": action_import_csv,
        "5": action_adjust,
        "6": action_analyze,
        "7": action_report,
    }
    while True:
        print(MENU)
        try:
            choice = input("Select an option: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        if choice == "0":
            return 0
        action = actions.get(choice)
        if action is None:
            print("Unknown option, please try again.")
            continue
        try:
            action(state)
        except (ValueError, FileNotFoundError, OSError, KeyError) as exc:
            print(f"Error: {exc}")
        except (EOFError, KeyboardInterrupt):
            print()
            return 0


if __name__ == "__main__":
    raise SystemExit(main())
