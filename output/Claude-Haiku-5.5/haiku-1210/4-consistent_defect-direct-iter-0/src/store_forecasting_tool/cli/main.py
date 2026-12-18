"""Interactive command-line interface for the store forecasting tool."""

from __future__ import annotations

from dataclasses import replace
from typing import Dict, Optional

from ..analysis.cost_analyzer import (
    NEVER_PAYBACK_MONTHS,
    UNREACHABLE_BREAK_EVEN,
    analyze_costs_and_profits,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import predict_daily_orders
from ..core.csv_import import TEMPLATE_PATH, extract_key_metrics, import_projects_from_csv
from ..core.project_io import list_projects, load_project, save_project
from ..core.project_models import (
    DEFAULT_CATEGORY_INFLUENCE_FACTOR,
    DEFAULT_PRICE_ELASTICITY,
    DEFAULT_SUBSIDY_RATE,
    Project,
)
from ..core.validation import KNOWN_CIRCLE_TYPES, RANGES, check_range, validate_project
from .report_generator import generate_md_report

MENU = """
==== Satellite Store Business Planning and Forecasting ====
1. Create new project (interactive input)
2. Load project from JSON
3. Save current project
4. Import projects from CSV
5. Adjust parameters (subsidy, price elasticity, category influence)
6. Run forecast and analysis
7. Export feasibility report (Markdown)
8. Validate current project
0. Exit
"""

NUMERIC_PROMPTS = (
    ("longitude", "Longitude"),
    ("latitude", "Latitude"),
    ("avg_item_price", "Average item price"),
    ("daily_customers", "Daily customer exposure (people per day)"),
    ("conversion_rate", "In-store conversion rate (0-1, e.g. 0.3)"),
    ("ingredient_cost_ratio", "Ingredient cost ratio (0-1, e.g. 0.3)"),
    ("packaging_cost_ratio", "Packaging cost ratio (0-1, e.g. 0.05)"),
    ("monthly_rent", "Monthly rent"),
    ("monthly_labor_cost", "Monthly labor cost"),
    ("monthly_marketing_cost", "Monthly marketing cost"),
    ("commission_rate", "Platform commission rate (0-1, e.g. 0.18)"),
    ("platform_fee_rate", "Platform fee rate (0-1, e.g. 0.02)"),
    ("initial_investment", "Initial investment"),
)


class _Session:
    """Holds the currently active project."""

    def __init__(self) -> None:
        self.project: Optional[Project] = None


def _ask(prompt: str, default: Optional[str] = None) -> str:
    suffix = f" (default: {default})" if default not in (None, "") else ""
    raw = input(f"{prompt}{suffix}: ").strip()
    if raw == "" and default is not None:
        return str(default)
    return raw


def _ask_text(prompt: str, default: Optional[str] = None) -> str:
    while True:
        value = _ask(prompt, default)
        if value:
            return value
        print("  A value is required.")


def _ask_number(label: str, field: str, default: Optional[float] = None) -> float:
    low, high = RANGES[field]
    default_text = None if default is None else f"{default:g}"
    while True:
        raw = _ask(f"{label} [{low:g} to {high:g}]", default_text)
        try:
            value = float(raw.replace(",", ""))
        except ValueError:
            print("  Please enter a numeric value.")
            continue
        problem = check_range(field, value)
        if problem:
            print(f"  {problem}")
            continue
        return value


def _ask_categories() -> Dict[str, float]:
    print("Enter the category composition (up to three levels, e.g. 'Drinks > Milk tea').")
    print("Leave the category name blank to finish.")
    categories: Dict[str, float] = {}
    while True:
        name = _ask("Category name")
        if not name:
            if categories:
                break
            print("  At least one category is required.")
            continue
        if name in categories:
            print("  This category has already been entered.")
            continue
        while True:
            try:
                ratio = float(_ask(f"Share of '{name}' (0-1)"))
            except ValueError:
                print("  Please enter a number between 0 and 1.")
                continue
            if 0.0 <= ratio <= 1.0:
                break
            print("  Share must be between 0 and 1.")
        categories[name] = ratio

    total = sum(categories.values())
    if total <= 0:
        raise ValueError("Category shares must sum to a positive value.")
    if abs(total - 1.0) > 0.01:
        print(f"  Shares sum to {total:.2f}; normalising to 1.00.")
        categories = {k: v / total for k, v in categories.items()}
    return categories


def _collect_project() -> Project:
    print("\n-- New project --")
    name = _ask_text("Project name (no / \\ : * ? \" < > |)")
    city = _ask_text("City")
    area = _ask_text("Region / area (district)")
    circle = _ask_text(
        f"Business district type ({'/'.join(KNOWN_CIRCLE_TYPES)})", default="commercial"
    )
    values: Dict[str, float] = {}
    for field, label in NUMERIC_PROMPTS:
        values[field] = _ask_number(label, field)
    categories = _ask_categories()
    return Project(
        name=name,
        city=city,
        area=area,
        business_circle_type=circle,
        categories=categories,
        **values,
    )


def _print_validation(project: Project) -> bool:
    result = validate_project(project)
    if result["errors"]:
        print("Errors:")
        for message in result["errors"]:
            print(f"  - {message}")
    if result["warnings"]:
        print("Warnings / consistency prompts:")
        for message in result["warnings"]:
            print(f"  - {message}")
    if not result["errors"] and not result["warnings"]:
        print("Validation passed with no warnings.")
    return not result["errors"]


def _require_project(session: _Session) -> Project:
    if session.project is None:
        raise ValueError("No project loaded. Create, load or import a project first.")
    return session.project


def _format_payback(months: float) -> str:
    if months >= NEVER_PAYBACK_MONTHS:
        return "never (no payback)"
    return f"{months:.1f} months"


def _compute_all(project: Project) -> Dict[str, object]:
    prediction = predict_daily_orders(project)
    analysis = analyze_costs_and_profits(project, prediction)
    sensitivity = perform_sensitivity_analysis(project, analysis)
    return {**analysis, **sensitivity}


def _print_forecast(project: Project, results: Dict[str, object]) -> None:
    print(f"\n==== Forecast and analysis: {project.name} ====")
    print(f"Average daily orders : {float(results['predicted_daily_orders']):.2f}")
    print(f"Customer unit price  : {float(results['avg_item_price']):.2f} (after subsidy)")
    print(f"Gross profit margin  : {float(results['gross_profit_margin']):.1%}")
    print(f"Monthly net profit   : {float(results['net_profit']):,.2f}")
    print(f"Payback period       : {_format_payback(float(results['payback_period_months']))}")
    print(f"Break-even orders/day: {float(results['break_even_daily_orders']):.2f}")

    curves = results["fluctuation_curves"]
    print("\nOrder fluctuation (orders/day):")
    print(f"  Weekday: {curves['weekday']:.2f}   Weekend: {curves['weekend']:.2f}   "
          f"Holiday: {curves['holiday']:.2f}")

    print("\nSensitivity ranking (impact on monthly net profit):")
    for rank, (factor, impact) in enumerate(results["sensitivity_analysis"], start=1):
        print(f"  {rank:>2}. {factor:<28} {impact:,.2f}")

    print("\nKey profitability factors:")
    for factor in results["key_factors"]:
        print(f"  - {factor}")

    print("\nImprovement suggestions:")
    for index, suggestion in enumerate(results["suggestions"], start=1):
        print(f"  {index}. {suggestion}")


def _option_create(session: _Session) -> None:
    project = _collect_project()
    if not _print_validation(project):
        print("Project not accepted because of errors. Please create it again.")
        return
    session.project = project
    print(f"Project '{project.name}' created (not saved yet).")


def _option_load(session: _Session) -> None:
    names = list_projects()
    if names:
        print("Saved projects: " + ", ".join(names))
    else:
        print("No saved projects yet.")
    reference = _ask_text("Project name or JSON file path")
    session.project = load_project(reference)
    print(f"Loaded project '{session.project.name}'.")


def _option_save(session: _Session) -> None:
    project = _require_project(session)
    path = save_project(project)
    print(f"Project saved to {path}")


def _option_import(session: _Session) -> None:
    path = _ask("CSV file path", default=str(TEMPLATE_PATH))
    projects = import_projects_from_csv(path)
    if not projects:
        print("No project rows found in the CSV file.")
        return
    print(f"Imported {len(projects)} project(s). Extracted key metrics:")
    for index, project in enumerate(projects, start=1):
        metrics = extract_key_metrics(project)
        print(
            f"  {index}. {project.name}: orders {metrics['predicted_daily_orders']:.1f}/day, "
            f"price {metrics['avg_item_price']:.2f}, gross margin {metrics['gross_profit_margin']:.1%}, "
            f"net profit {metrics['net_profit']:,.2f}, "
            f"payback {_format_payback(metrics['payback_period_months'])}"
        )

    chosen = 0
    while True:
        raw = _ask("Select a project number to make it active", default="1")
        try:
            chosen = int(raw)
        except ValueError:
            print("  Please enter a project number.")
            continue
        if 1 <= chosen <= len(projects):
            break
        print(f"  Enter a number between 1 and {len(projects)}.")
    session.project = projects[chosen - 1]
    print(f"Active project: '{session.project.name}'.")
    if _ask("Save this project to src/data/projects? (y/n)", "n").lower().startswith("y"):
        print(f"Saved to {save_project(session.project)}")


def _option_adjust(session: _Session) -> None:
    project = _require_project(session)
    subsidy = _ask_number(
        "Platform subsidy rate", "subsidy_rate",
        default=project.subsidy_rate if project.subsidy_rate is not None else DEFAULT_SUBSIDY_RATE,
    )
    elasticity = _ask_number(
        "Price elasticity coefficient", "price_elasticity",
        default=project.price_elasticity if project.price_elasticity is not None else DEFAULT_PRICE_ELASTICITY,
    )
    influence = _ask_number(
        "Category influence factor", "category_influence_factor",
        default=project.category_influence_factor
        if project.category_influence_factor is not None else DEFAULT_CATEGORY_INFLUENCE_FACTOR,
    )
    session.project = replace(
        project,
        subsidy_rate=subsidy,
        price_elasticity=elasticity,
        category_influence_factor=influence,
    )
    print("Parameters updated for this session. Save the project to keep them.")


def _option_forecast(session: _Session) -> None:
    project = _require_project(session)
    if not _print_validation(project):
        print("Fix the errors before running the analysis.")
        return
    _print_forecast(project, _compute_all(project))


def _option_report(session: _Session) -> None:
    project = _require_project(session)
    if not _print_validation(project):
        print("Fix the errors before exporting a report.")
        return
    prediction = predict_daily_orders(project)
    analysis = analyze_costs_and_profits(project, prediction)
    path = generate_md_report(project, analysis)
    print(f"Feasibility report written to {path}")


def _option_validate(session: _Session) -> None:
    project = _require_project(session)
    _print_validation(project)


def main(argv: Optional[list] = None) -> int:
    """Run the interactive menu loop. Returns the process exit code."""
    session = _Session()
    handlers = {
        "1": _option_create,
        "2": _option_load,
        "3": _option_save,
        "4": _option_import,
        "5": _option_adjust,
        "6": _option_forecast,
        "7": _option_report,
        "8": _option_validate,
    }
    try:
        while True:
            print(MENU)
            choice = _ask("Select an option").strip()
            if choice == "0":
                print("Goodbye.")
                return 0
            handler = handlers.get(choice)
            if handler is None:
                print("Unknown option, please try again.")
                continue
            try:
                handler(session)
            except (ValueError, FileNotFoundError, KeyError, OSError) as exc:
                print(f"Error: {exc}")
    except (EOFError, KeyboardInterrupt):
        print("\nExiting.")
        return 0
