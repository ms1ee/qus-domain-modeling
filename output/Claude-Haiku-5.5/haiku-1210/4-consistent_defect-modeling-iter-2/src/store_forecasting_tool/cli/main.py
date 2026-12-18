"""Interactive command-line interface for the store planning and forecasting tool."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Callable, Dict, Optional

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.csv_importer import import_projects_from_csv, read_template_columns
from ..core.project_models import (
    PROJECTS_DIR,
    TEMPLATE_PATH,
    VALIDATION_RULES,
    Project,
    list_project_files,
)
from .report_generator import EVALUATION_DIR, generate_md_report

MENU = """
==== Satellite Store Business Planning and Forecasting System ====
1. Create new project
2. Load project
3. Save current project
4. Import projects from CSV (template: src/data/template.csv)
5. Adjust forecast parameters (subsidy, elasticity, category factor)
6. Run analysis and show KPIs
7. Export feasibility report (Markdown)
8. Show current project
0. Exit
"""


class Session:
    """Holds the project currently being edited or analysed."""

    def __init__(self) -> None:
        self.current: Optional[Project] = None


# ---------------------------------------------------------------- prompt helpers
def _ask(prompt: str, default: Any = None) -> str:
    suffix = f" [{default}]" if default not in (None, "") else ""
    text = input(f"{prompt}{suffix}: ").strip()
    if not text and default is not None:
        return str(default)
    return text


def _ask_nonempty(prompt: str) -> str:
    while True:
        text = _ask(prompt)
        if text:
            return text
        print("  A value is required.")


def _ask_float(prompt: str, default: Any = None, low: Optional[float] = None,
               high: Optional[float] = None) -> float:
    while True:
        raw = _ask(prompt, default)
        try:
            value = float(raw)
        except ValueError:
            print("  Please enter a number.")
            continue
        if (low is not None and value < low) or (high is not None and value > high):
            print(f"  Value must be between {low} and {high}.")
            continue
        return value


def _ask_metric(label: str, metric: str, default: Any = None) -> float:
    rule = VALIDATION_RULES[metric]
    return _ask_float(f"{label} ({rule.min_value}-{rule.max_value})", default,
                      rule.min_value, rule.max_value)


def _ask_yes_no(prompt: str, default: bool = False) -> bool:
    hint = "Y/n" if default else "y/N"
    while True:
        text = input(f"{prompt} [{hint}]: ").strip().lower()
        if not text:
            return default
        if text in ("y", "yes"):
            return True
        if text in ("n", "no"):
            return False
        print("  Please answer y or n.")


def _ask_categories() -> Dict[str, float]:
    from ..core.project_models import parse_category_text

    while True:
        raw = _ask("Category proportions (name:ratio, comma separated, e.g. hotpot:0.6,drink:0.4)")
        try:
            parsed = parse_category_text(raw)
        except ValueError as exc:
            print(f"  {exc}")
            continue
        if parsed:
            return parsed
        print("  At least one category is required.")


def _print_validation(errors: list, warnings: list) -> None:
    for error in errors:
        print(f"  [ERROR] {error}")
    for warning in warnings:
        print(f"  [WARNING] {warning}")


def _require_project(session: Session) -> Project:
    if session.current is None:
        raise ValueError("no project is loaded; create or load a project first")
    return session.current


# ---------------------------------------------------------------- analysis
def run_analysis(project: Project) -> Dict[str, Any]:
    """Forecast orders, analyse costs and profits, and run sensitivity analysis."""
    prediction = predict_daily_orders(project)
    results = analyze_costs_and_profits(project, prediction)
    results.update(perform_sensitivity_analysis(project, results))
    return results


def print_results(project: Project, results: Dict[str, Any]) -> None:
    print(f"\n--- KPIs for '{project.name}' ---")
    if results.get("payback_achievable", True):
        payback = f"{float(results['payback_period_months']):.1f} months"
    else:
        payback = "not recovered within the cap"
    rows = [
        ("Average daily order volume", f"{results['predicted_daily_orders']:.1f} orders"),
        ("Customer unit price", f"{results['customer_unit_price']:.2f}"),
        ("Gross profit margin", f"{results['gross_profit_margin']:.2%}"),
        ("Net profit (monthly)", f"{results['net_profit']:,.2f}"),
        ("Payback period", payback),
        ("Break-even daily orders", f"{results['break_even_daily_orders']:.1f}"),
        ("Margin of safety", f"{results['margin_of_safety']:.2%}"),
    ]
    for label, value in rows:
        print(f"  {label:<30}{value}")

    print("\n--- Sensitivity ranking (profit swing, monthly) ---")
    pairs = sorted(results["sensitivity_analysis"], key=lambda p: -p[1])
    for rank, (name, impact) in enumerate(pairs, start=1):
        print(f"  {rank:>2}. {name:<28}{impact:,.2f}")

    print("\n--- Improvement suggestions ---")
    for position, suggestion in enumerate(results["suggestions"], start=1):
        print(f"  {position}. {suggestion}")


# ---------------------------------------------------------------- actions
def action_create(session: Session) -> None:
    print("\n--- New project ---")
    name = _ask_nonempty("Store name")
    city = _ask_nonempty("City")
    area = _ask_nonempty("Region / area")
    business_circle_type = _ask_nonempty(
        "Business district type (e.g. CBD, commercial street, residential, campus)"
    )
    longitude = _ask_metric("Longitude", "longitude")
    latitude = _ask_metric("Latitude", "latitude")
    categories = _ask_categories()
    avg_item_price = _ask_metric("Average item price", "avg_item_price")
    daily_customers = _ask_metric("Daily customer flow", "daily_customers")
    conversion_rate = _ask_metric("Order conversion rate (0-1, e.g. 0.2)", "conversion_rate")
    ingredient_cost_ratio = _ask_metric("Ingredient cost ratio (e.g. 0.32)", "ingredient_cost_ratio")
    packaging_cost_ratio = _ask_metric("Packaging cost ratio (e.g. 0.04)", "packaging_cost_ratio")
    monthly_rent = _ask_metric("Monthly rent", "monthly_rent")
    monthly_labor_cost = _ask_metric("Monthly labor cost", "monthly_labor_cost")
    monthly_marketing_cost = _ask_metric("Monthly marketing cost", "monthly_marketing_cost")
    commission_rate = _ask_metric("Platform commission rate (e.g. 0.18)", "commission_rate")
    platform_fee_rate = _ask_metric("Platform fee rate (e.g. 0.02)", "platform_fee_rate")
    initial_investment = _ask_metric("Initial investment", "initial_investment")

    project = Project(
        name=name,
        city=city,
        area=area,
        business_circle_type=business_circle_type,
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
    _print_validation(errors, warnings)
    if errors:
        print("Project was not created because of validation errors. Please try again.")
        return
    if warnings and not _ask_yes_no("Continue despite the warnings above?", default=True):
        print("Project creation cancelled.")
        return

    session.current = project
    print(f"Project '{project.name}' created.")
    if _ask_yes_no("Save the project now?", default=True):
        print(f"Saved to {project.save()}")


def action_load(session: Session) -> None:
    files = list_project_files()
    if not files:
        print(f"No saved projects found in {PROJECTS_DIR}")
        return
    for index, file_path in enumerate(files, start=1):
        print(f"  {index}. {file_path.name}")
    choice = _ask("Enter a project number or a file path")
    if choice.isdigit() and 1 <= int(choice) <= len(files):
        path = files[int(choice) - 1]
    else:
        path = Path(choice)
    session.current = Project.load(path)
    print(f"Loaded project '{session.current.name}' from {path}")


def action_save(session: Session) -> None:
    project = _require_project(session)
    print(f"Saved to {project.save()}")


def action_import(session: Session) -> None:
    try:
        columns = read_template_columns()
        print("Template columns: " + ", ".join(columns))
    except OSError:
        print(f"Template not found at {TEMPLATE_PATH}")
    path = Path(_ask("CSV file path", str(TEMPLATE_PATH)))
    projects, errors = import_projects_from_csv(path)
    for error in errors:
        print(f"  import error: {error}")
    if not projects:
        print("No projects imported.")
        return

    valid = []
    for project in projects:
        project_errors, project_warnings = project.validate()
        if project_errors:
            print(f"  skipped '{project.name}': {'; '.join(project_errors)}")
            continue
        for warning in project_warnings:
            print(f"  [{project.name}] WARNING: {warning}")
        valid.append(project)
    if not valid:
        print("No valid projects to analyse.")
        return

    header = f"{'Store':<20}{'Orders/day':>12}{'Unit price':>12}{'GM':>9}{'Net profit/mo':>16}{'Payback(m)':>12}"
    print("\n" + header)
    print("-" * len(header))
    for project in valid:
        results = run_analysis(project)
        payback = (
            f"{float(results['payback_period_months']):.1f}"
            if results.get("payback_achievable", True) else "n/a"
        )
        print(
            f"{project.name[:19]:<20}"
            f"{results['predicted_daily_orders']:>12.1f}"
            f"{results['customer_unit_price']:>12.2f}"
            f"{results['gross_profit_margin']:>9.2%}"
            f"{results['net_profit']:>16,.2f}"
            f"{payback:>12}"
        )

    if _ask_yes_no(f"Save the {len(valid)} imported project(s) to {PROJECTS_DIR}?", default=True):
        for project in valid:
            print(f"Saved to {project.save()}")
    session.current = valid[0]
    print(f"Current project set to '{valid[0].name}'.")


def action_adjust(session: Session) -> None:
    project = _require_project(session)
    print("\n--- Forecast parameters ---")
    project.subsidy_rate = _ask_metric(
        "Platform subsidy rate (e.g. 0.05 = 5%)", "subsidy_rate", project.subsidy_rate
    )
    project.price_elasticity = _ask_metric(
        "Price elasticity coefficient", "price_elasticity", project.price_elasticity
    )
    project.category_influence_factor = _ask_metric(
        "Category influence factor", "category_influence_factor", project.category_influence_factor
    )
    print("Parameters updated.")


def action_run(session: Session) -> None:
    project = _require_project(session)
    results = run_analysis(project)
    print_results(project, results)


def action_report(session: Session) -> None:
    project = _require_project(session)
    results = run_analysis(project)
    path = generate_md_report(project, results)
    print(f"Feasibility report written to {path}")
    print(f"Break-even chart written to {EVALUATION_DIR / (project.name + '_break_even_chart.png')}")


def action_show(session: Session) -> None:
    project = _require_project(session)
    print(f"\n--- Project '{project.name}' ---")
    print(f"  id: {project.id}")
    print(f"  city: {project.city}, area: {project.area}, type: {project.business_circle_type}")
    print(f"  coordinates: ({project.longitude}, {project.latitude})")
    print("  categories: " + ", ".join(f"{k}={v:.1%}" for k, v in project.categories.items()))
    print(f"  avg item price: {project.avg_item_price}, daily customers: {project.daily_customers}")
    print(f"  conversion rate: {project.conversion_rate}")
    print(f"  subsidy rate: {project.subsidy_rate}, elasticity: {project.price_elasticity}, "
          f"category factor: {project.category_influence_factor}")
    print(f"  created: {project.created_at}, last modified: {project.last_modified_at}")


HANDLERS: Dict[str, Callable[[Session], None]] = {
    "1": action_create,
    "2": action_load,
    "3": action_save,
    "4": action_import,
    "5": action_adjust,
    "6": action_run,
    "7": action_report,
    "8": action_show,
}


def main() -> int:
    session = Session()
    print(MENU)
    while True:
        try:
            choice = input("\nSelect an option: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        if choice == "0":
            print("Goodbye.")
            return 0
        handler = HANDLERS.get(choice)
        if handler is None:
            print("Unknown option, please choose from the menu.")
            print(MENU)
            continue
        try:
            handler(session)
        except (ValueError, OSError, KeyError, TypeError, ZeroDivisionError) as exc:
            print(f"Error: {exc}")


if __name__ == "__main__":
    sys.exit(main())
