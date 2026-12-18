"""Interactive command-line interface for the store planning and forecasting tool."""

from __future__ import annotations

from dataclasses import fields, replace
from typing import Optional

from ..analysis.cost_analyzer import (
    BREAK_EVEN_CAP_ORDERS,
    analyze_costs_and_profits,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import predict_daily_orders
from ..core.csv_import import TEMPLATE_PATH, import_projects_from_csv
from ..core.project_io import list_projects, load_project, save_project
from ..core.project_models import Project
from ..core.validation import PARAMETER_RANGES, validate_project
from .report_generator import EVALUATION_DIR, generate_md_report

MENU = """
==== Satellite Store Business Planning & Forecasting ====
1. Create a new project (interactive)
2. Load a project
3. Save current project
4. Adjust forecasting / cost parameters
5. Show KPI dashboard and break-even summary
6. Import projects from CSV (template: src/data/template.csv)
7. Export feasibility report (Markdown + charts)
8. List saved projects
0. Exit
"""

NUMERIC_FIELDS = (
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
    "platform_subsidy_rate",
    "price_elasticity",
    "category_influence_factor",
)

ADJUSTABLE_FIELDS = NUMERIC_FIELDS + ("categories",)

_DEFAULTS = Project(name="default")


def _ask(prompt: str, default: Optional[str] = None) -> str:
    suffix = f" [{default}]" if default not in (None, "") else ""
    raw = input(f"{prompt}{suffix}: ").strip()
    if not raw and default is not None:
        return str(default)
    return raw


def _ask_yes_no(prompt: str, default: bool = False) -> bool:
    hint = "Y/n" if default else "y/N"
    raw = _ask(f"{prompt} ({hint})", "").lower()
    if not raw:
        return default
    return raw in ("y", "yes")


def _bounds(field_name: str) -> tuple[Optional[float], Optional[float]]:
    if field_name in PARAMETER_RANGES:
        low, high, _ = PARAMETER_RANGES[field_name]
        return low, high
    return None, None


def _label(field_name: str) -> str:
    if field_name in PARAMETER_RANGES:
        return PARAMETER_RANGES[field_name][2]
    return field_name.replace("_", " ").capitalize()


def _ask_number(prompt: str, default: float, low: Optional[float], high: Optional[float]) -> float:
    while True:
        raw = _ask(prompt, str(default))
        try:
            value = float(raw)
        except ValueError:
            print("Please enter a number.")
            continue
        if low is not None and value < low:
            print(f"Value must be at least {low}.")
            continue
        if high is not None and value > high:
            print(f"Value must be at most {high}.")
            continue
        return value


def _parse_categories(text: str) -> dict[str, float]:
    categories: dict[str, float] = {}
    for part in text.split(","):
        if ":" not in part:
            continue
        name, ratio = part.split(":", 1)
        name = name.strip()
        try:
            value = float(ratio.strip().rstrip("%"))
        except ValueError:
            continue
        if value > 1.0:
            value /= 100.0
        if name:
            categories[name] = value
    return categories


def _ask_categories(default: dict[str, float]) -> dict[str, float]:
    default_text = ",".join(f"{name}:{ratio}" for name, ratio in default.items())
    while True:
        parsed = _parse_categories(_ask("Category ratios (name:ratio, comma separated)", default_text))
        if parsed:
            return parsed
        print("Please provide at least one 'name:ratio' pair.")


def _report_validation(project: Project) -> bool:
    result = validate_project(project)
    for message in result["errors"]:
        print(f"  [ERROR] {message}")
    for message in result["warnings"]:
        print(f"  [WARNING] {message}")
    for message in result["benchmarks"]:
        print(f"  [BENCHMARK] {message}")
    return not result["errors"]


def _create_project_interactive() -> Project:
    name = ""
    while not name:
        name = _ask("Project name")
    values: dict = {"name": name}
    values["city"] = _ask("City", _DEFAULTS.city)
    values["area"] = _ask("Region / area", _DEFAULTS.area)
    values["business_circle_type"] = _ask(
        "Business district type (commercial/office/residential/campus/tourist/transport hub/mixed)",
        _DEFAULTS.business_circle_type,
    )
    for field_name in NUMERIC_FIELDS:
        low, high = _bounds(field_name)
        values[field_name] = _ask_number(
            _label(field_name), float(getattr(_DEFAULTS, field_name)), low, high
        )
    values["categories"] = _ask_categories(dict(_DEFAULTS.categories))
    return Project(**values)


def _show_parameters(project: Project) -> None:
    for index, field_name in enumerate(ADJUSTABLE_FIELDS, start=1):
        value = getattr(project, field_name)
        print(f"  {index:2d}. {_label(field_name):<35} {value}")


def _adjust_parameters(project: Project) -> Project:
    _show_parameters(project)
    raw = _ask("Enter parameter number to change (0 to cancel)", "0")
    try:
        choice = int(raw)
    except ValueError:
        print("Invalid selection.")
        return project
    if choice == 0:
        return project
    if not 1 <= choice <= len(ADJUSTABLE_FIELDS):
        print("Invalid selection.")
        return project

    field_name = ADJUSTABLE_FIELDS[choice - 1]
    if field_name == "categories":
        new_value: object = _ask_categories(dict(project.categories))
    else:
        low, high = _bounds(field_name)
        new_value = _ask_number(_label(field_name), float(getattr(project, field_name)), low, high)
    updated = replace(project, **{field_name: new_value})
    _report_validation(updated)
    return updated


def _run_analysis(project: Project) -> tuple[dict, dict]:
    prediction = predict_daily_orders(project)
    analysis = analyze_costs_and_profits(project, prediction)
    return prediction, analysis


def _show_dashboard(project: Project) -> None:
    prediction, analysis = _run_analysis(project)
    sensitivity = perform_sensitivity_analysis(project, analysis)
    break_even = analysis["break_even_daily_orders"]
    break_even_text = (
        f"{break_even:.2f} orders/day"
        if break_even < BREAK_EVEN_CAP_ORDERS
        else "not reached"
    )
    print("\n--- Key performance indicators ---")
    print(f"Average daily orders      : {analysis['predicted_daily_orders']:.2f}")
    print(f"Average item price        : {analysis['avg_item_price']:.2f}")
    print(f"Customer unit price       : {analysis['customer_unit_price']:.2f}")
    print(f"Gross profit margin       : {analysis['gross_profit_margin']:.2%}")
    print(f"Monthly net profit        : {analysis['net_profit']:,.2f}")
    print(f"Payback period            : {analysis['payback_period_months']:.1f} months")
    print(f"Break-even volume         : {break_even_text}")
    print("\n--- Time-period order curves (daily orders) ---")
    print(f"Weekday : {prediction['period_orders']['weekday']:.2f}")
    print(f"Weekend : {prediction['period_orders']['weekend']:.2f}")
    print(f"Holiday : {prediction['period_orders']['holiday']:.2f}")
    print("\n--- Cost structure (monthly) ---")
    for group, items in analysis["cost_breakdown"].items():
        print(f"{group.capitalize()} costs:")
        for key, value in items.items():
            print(f"  {key:<24} {value:,.2f}")
    print("\n--- Sensitivity ranking (net profit swing for +/-10%) ---")
    for index, (name, value) in enumerate(sensitivity["sensitivity_analysis"], start=1):
        print(f"{index:2d}. {name:<28} {value:,.2f}")
    print("\n--- Improvement suggestions ---")
    for index, text in enumerate(sensitivity["suggestions"], start=1):
        print(f"{index}. {text}")


def _import_flow() -> Optional[Project]:
    path = _ask("CSV file path", str(TEMPLATE_PATH))
    projects, messages = import_projects_from_csv(path)
    print(f"Imported {len(projects)} project(s).")
    for message in messages:
        print(f"  - {message}")
    for project in projects:
        prediction, analysis = _run_analysis(project)
        print(
            f"  {project.name}: orders/day={analysis['predicted_daily_orders']:.2f}, "
            f"gross margin={analysis['gross_profit_margin']:.2%}, "
            f"net profit={analysis['net_profit']:,.2f}, "
            f"payback={analysis['payback_period_months']:.1f} months"
        )
    if projects and _ask_yes_no("Save all imported projects to src/data/projects/?", False):
        for project in projects:
            path_saved = save_project(project)
            print(f"  saved {path_saved}")
    return projects[0] if projects else None


def _export_report(project: Project) -> None:
    _, analysis = _run_analysis(project)
    path = generate_md_report(project, analysis)
    print(f"Feasibility report written to: {path}")
    print(f"Charts directory: {EVALUATION_DIR}")


def main(argv: Optional[list[str]] = None) -> int:
    """Run the interactive command-line loop. Returns the process exit code."""
    current: Optional[Project] = None
    while True:
        print(MENU)
        try:
            choice = input("Select option: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return 0

        try:
            if choice == "0":
                return 0

            if choice == "1":
                project = _create_project_interactive()
                valid = _report_validation(project)
                if valid or _ask_yes_no("Validation errors found. Keep this project anyway?", False):
                    current = project
                    if _ask_yes_no("Save this project now?", True):
                        print(f"Saved to {save_project(current)}")
                else:
                    print("Project discarded.")

            elif choice == "2":
                names = list_projects()
                if names:
                    print("Saved projects: " + ", ".join(names))
                else:
                    print("No saved projects yet.")
                target = _ask("Project name or JSON file path")
                if target:
                    current = load_project(target)
                    print(f"Loaded project '{current.name}'.")
                    _report_validation(current)

            elif choice == "3":
                if current is None:
                    print("No project loaded.")
                else:
                    print(f"Saved to {save_project(current)}")

            elif choice == "4":
                if current is None:
                    print("No project loaded.")
                else:
                    current = _adjust_parameters(current)

            elif choice == "5":
                if current is None:
                    print("No project loaded.")
                else:
                    _show_dashboard(current)

            elif choice == "6":
                imported = _import_flow()
                if imported is not None:
                    current = imported
                    print(f"Current project set to '{current.name}'.")

            elif choice == "7":
                if current is None:
                    print("No project loaded.")
                else:
                    _export_report(current)

            elif choice == "8":
                names = list_projects()
                print("\n".join(names) if names else "No saved projects yet.")

            else:
                print("Unknown option.")
        except FileNotFoundError as exc:
            print(f"Error: {exc}")
        except (ValueError, OSError, KeyError) as exc:
            print(f"Error: {exc}")
