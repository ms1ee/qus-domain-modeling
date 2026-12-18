"""Interactive command-line interface."""

from __future__ import annotations

from pathlib import Path
from typing import Dict, Optional

from ..analysis.cost_analyzer import (
    PARAMETER_ORDER,
    analyze_costs_and_profits,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import SETTINGS, predict_daily_orders
from ..core.csv_importer import TEMPLATE_PATH, import_projects_from_csv, parse_categories
from ..core.project_models import Project
from ..core.project_store import PROJECTS_DIR, list_project_files, load_project, save_project
from ..core.validation import RULES_BY_NAME, benchmark_status, has_errors, validate_project
from .report_generator import generate_md_report


def _ask(text: str, default: Optional[str] = None) -> str:
    suffix = f" [{default}]" if default not in (None, "") else ""
    raw = input(f"{text}{suffix}: ").strip()
    if raw == "" and default is not None:
        return str(default)
    return raw


def _ask_text(label: str, default: Optional[str] = None) -> str:
    while True:
        value = _ask(label, default)
        if value:
            return value
        print("A value is required.")


def _ask_number(label: str, rule_name: Optional[str] = None, default: Optional[float] = None) -> float:
    rule = RULES_BY_NAME.get(rule_name) if rule_name else None
    hint = f" ({rule.min_value} to {rule.max_value})" if rule else ""
    while True:
        raw = _ask(label + hint, None if default is None else str(default))
        try:
            value = float(raw)
        except ValueError:
            print("Please enter a number.")
            continue
        if rule is not None and not rule.check(value):
            print(f"Value must be between {rule.min_value} and {rule.max_value}.")
            continue
        return value


def _ask_categories() -> Dict[str, float]:
    print("Enter category proportions as name:ratio separated by commas (e.g. drink:0.3,staple:0.5,snack:0.2).")
    while True:
        raw = _ask("Categories")
        try:
            categories = parse_categories(raw.replace(",", ";"))
        except ValueError as exc:
            print(f"Invalid input: {exc}")
            continue
        if not categories:
            print("At least one category is required.")
            continue
        return categories


def _create_project() -> Project:
    print("\n--- New project ---")
    name = _ask_text("Store name")
    city = _ask_text("City")
    area = _ask_text("Region (area)")
    business_type = _ask_text(
        "Business district type (core, commercial, university, office, residential, tourist, suburban)"
    )
    longitude = _ask_number("Longitude", "longitude")
    latitude = _ask_number("Latitude", "latitude")
    categories = _ask_categories()

    values: Dict[str, float] = {}
    defaults = {
        "ingredient_cost_ratio": 0.30,
        "packaging_cost_ratio": 0.05,
        "commission_rate": 0.18,
        "platform_fee_rate": 0.0,
    }
    for field_name in PARAMETER_ORDER:
        values[field_name] = _ask_number(field_name.replace("_", " ").capitalize(), field_name, defaults.get(field_name))

    project = Project(
        name=name,
        city=city,
        area=area,
        business_circle_type=business_type,
        longitude=longitude,
        latitude=latitude,
        categories=categories,
        **values,
    )
    _print_validation(project)
    return project


def _print_validation(project: Project) -> bool:
    issues = validate_project(project)
    if not issues:
        print("Validation passed: no issues found.")
    else:
        print("Validation results:")
        for message in issues:
            print(f"  - {message}")
    return not has_errors(issues)


def _evaluate(project: Project) -> dict:
    prediction = predict_daily_orders(project)
    results = analyze_costs_and_profits(project, prediction)
    results.update(perform_sensitivity_analysis(project, results))
    return {"prediction": prediction, "results": results}


def _print_summary(project: Project) -> None:
    evaluation = _evaluate(project)
    prediction = evaluation["prediction"]
    results = evaluation["results"]

    payback = float(results["payback_period_months"])
    payback_text = "not recovered under current assumptions" if payback < 0 else f"{payback:.1f} months"

    print("\n=== Key performance indicators ===")
    print(f"Average daily orders : {results['predicted_daily_orders']:.1f}")
    print(f"Customer unit price  : {results['avg_item_price']:.2f}")
    print(f"Gross profit margin  : {results['gross_profit_margin']:.2%}")
    print(f"Net profit (monthly) : {results['net_profit']:,.2f}")
    print(f"Payback period       : {payback_text}")

    print("\n=== Order volume forecast ===")
    print(f"Exposure rate              : {prediction['exposure_rate']:.2%}")
    print(f"In-store conversion rate   : {prediction['in_store_conversion_rate']:.2%}")
    print(f"Order conversion rate      : {prediction['order_conversion_rate']:.2%}")
    for period in ("weekday", "weekend", "holiday"):
        print(
            f"{period.capitalize():<27}: factor {prediction['volume_fluctuation'][period]:.3f}, "
            f"{prediction['period_daily_orders'][period]:.1f} orders/day"
        )

    print("\n=== Break-even analysis ===")
    be_daily = float(results["break_even_daily_orders"])
    if be_daily >= 0:
        print(f"Break-even daily orders    : {be_daily:.1f}")
        print(f"Break-even monthly revenue : {results['break_even_monthly_revenue']:,.2f}")
    else:
        print("Break-even daily orders    : not reachable (contribution per order not positive)")
    print(f"Margin of safety           : {results['margin_of_safety']:.2%}")

    print("\n=== Sensitivity ranking (impact of 10% parameter change) ===")
    ranking = sorted(results["sensitivity_analysis"], key=lambda item: item[1], reverse=True)
    for rank, (name, impact) in enumerate(ranking, start=1):
        print(f"{rank:>2}. {name:<26} {impact:.2%}")

    print("\n=== Key profitability factors (entry order) ===")
    key_names = {name for name, _ in ranking[:5]}
    for name, impact in results["sensitivity_analysis"]:
        if name in key_names:
            print(f"- {name}: {impact:.2%}")

    print("\n=== Benchmark status ===")
    for metric, value in (
        ("gross_profit_margin", results["gross_profit_margin"]),
        ("labor_cost_ratio", results["labor_cost_ratio"]),
        ("rent_cost_ratio", results["rent_cost_ratio"]),
    ):
        print(f"{metric:<22}: {value:.2%} ({benchmark_status(metric, value)})")

    print("\n=== Improvement suggestions ===")
    for index, text in enumerate(results["suggestions"], start=1):
        print(f"{index}. {text}")


def _adjust_settings(project: Optional[Project]) -> None:
    print("\n--- Forecast settings ---")
    SETTINGS.platform_subsidy_rate = _ask_number(
        "Platform subsidy rate (0-1)", default=SETTINGS.platform_subsidy_rate
    )
    SETTINGS.price_elasticity = _ask_number("Price elasticity coefficient", default=SETTINGS.price_elasticity)
    if project is None:
        print("Load or create a project to adjust category influence factors.")
        return
    for name in project.categories:
        current = SETTINGS.category_influence.get(name, SETTINGS.default_category_influence)
        SETTINGS.category_influence[name] = _ask_number(f"Category influence factor for '{name}'", default=current)
    print("Settings updated.")


def _print_menu(current: Optional[Project]) -> None:
    label = current.name if current else "none"
    print("\n==============================================")
    print("Satellite Store Business Planning and Forecasting System")
    print(f"Current project: {label}")
    print("==============================================")
    print("1. Create a new project")
    print("2. Load a project (JSON)")
    print("3. Save current project (JSON)")
    print("4. Import projects from CSV")
    print("5. Validate current project")
    print("6. Run forecast and cost analysis")
    print("7. Adjust forecast settings")
    print("8. Export feasibility report (Markdown)")
    print("0. Exit")


def _load_interactive() -> Optional[Project]:
    files = list_project_files()
    if files:
        print(f"Projects in {PROJECTS_DIR}:")
        for path in files:
            print(f"  - {path.stem}")
    else:
        print("No saved projects found.")
    target = _ask_text("Project name or JSON file path")
    project = load_project(target)
    print(f"Loaded project '{project.name}'.")
    return project


def _import_csv_interactive(current: Optional[Project]) -> Optional[Project]:
    path = _ask("CSV file path", str(TEMPLATE_PATH))
    projects = import_projects_from_csv(Path(path))
    for project in projects:
        saved = save_project(project)
        print(f"Imported '{project.name}' -> {saved}")
    print(f"Imported {len(projects)} project(s).")
    return projects[0] if projects else current


def _dispatch(choice: str, current: Optional[Project]) -> Optional[Project]:
    if choice == "1":
        project = _create_project()
        save_now = _ask("Save this project as JSON? (y/n)", "y").lower().startswith("y")
        if save_now:
            print(f"Saved to {save_project(project)}")
        return project

    if choice == "2":
        return _load_interactive()

    if choice == "3":
        if current is None:
            print("No project is loaded.")
            return current
        print(f"Saved to {save_project(current)}")
        return current

    if choice == "4":
        return _import_csv_interactive(current)

    if choice == "5":
        if current is None:
            print("No project is loaded.")
            return current
        _print_validation(current)
        return current

    if choice == "6":
        if current is None:
            print("No project is loaded.")
            return current
        if not _print_validation(current):
            print("Fix the errors before running the analysis.")
            return current
        _print_summary(current)
        return current

    if choice == "7":
        _adjust_settings(current)
        return current

    if choice == "8":
        if current is None:
            print("No project is loaded.")
            return current
        if not _print_validation(current):
            print("Fix the errors before exporting the report.")
            return current
        evaluation = _evaluate(current)
        path = generate_md_report(current, evaluation["results"])
        print(f"Feasibility report written to: {path}")
        return current

    print("Unknown option, please try again.")
    return current


def run() -> None:
    """Start the interactive command-line session."""
    current: Optional[Project] = None
    print("Satellite Store Business Planning and Forecasting System")
    while True:
        _print_menu(current)
        try:
            choice = input("Select an option: ").strip()
        except EOFError:
            print()
            break
        if choice == "0":
            print("Goodbye.")
            break
        try:
            current = _dispatch(choice, current)
        except KeyboardInterrupt:
            print("\nOperation cancelled.")
        except (ValueError, OSError, KeyError) as exc:
            print(f"Error: {exc}")
