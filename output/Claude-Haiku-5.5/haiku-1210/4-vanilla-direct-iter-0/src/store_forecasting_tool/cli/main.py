"""Interactive command-line interface."""

from __future__ import annotations

import csv
from typing import Dict, List, Optional

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import (
    get_scenario,
    predict_daily_orders,
    reset_scenario,
    set_scenario,
)
from ..core.benchmarks import FIELD_RANGES
from ..core.csv_importer import DEFAULT_VALUES, extract_key_metrics, import_projects_with_warnings
from ..core.project_io import TEMPLATE_PATH, list_projects, load_project, save_project
from ..core.project_models import Project
from ..core.validators import validate_project
from .report_generator import EVALUATION_DIR, generate_md_report


def _rate(text: str) -> float:
    value = float(text)
    if value > 1.0:
        value /= 100.0
    return value


PROMPTS = [
    ("name", "Project (store) name", str),
    ("city", "City", str),
    ("area", "Region / area", str),
    ("business_circle_type",
     "Business district type (commercial/office/university/residential/tourist/transport hub/mixed/community)",
     str),
    ("longitude", "Longitude", float),
    ("latitude", "Latitude", float),
    ("avg_item_price", "Average item price", float),
    ("daily_customers", "Daily passing customers", float),
    ("conversion_rate", "In-store conversion rate (0-1 or %)", _rate),
    ("ingredient_cost_ratio", "Ingredient cost ratio (0-1 or %)", _rate),
    ("packaging_cost_ratio", "Packaging cost ratio (0-1 or %)", _rate),
    ("monthly_rent", "Monthly rent", float),
    ("monthly_labor_cost", "Monthly labor cost", float),
    ("monthly_marketing_cost", "Monthly marketing cost", float),
    ("commission_rate", "Platform commission rate (0-1 or %)", _rate),
    ("platform_fee_rate", "Platform fee rate (0-1 or %)", _rate),
    ("initial_investment", "Initial investment", float),
]

TEXT_FIELDS = ("name", "city", "area", "business_circle_type")


def _ask(prompt: str, default=None, caster=str):
    suffix = f" [{default}]" if default is not None and default != "" else ""
    while True:
        raw = input(f"{prompt}{suffix}: ").strip()
        if not raw:
            if default is not None and default != "":
                return default
            print("A value is required.")
            continue
        try:
            return caster(raw)
        except ValueError:
            print("Invalid input, please try again.")


def _ask_yes_no(prompt: str, default: bool = False) -> bool:
    hint = "Y/n" if default else "y/N"
    while True:
        raw = input(f"{prompt} ({hint}): ").strip().lower()
        if not raw:
            return default
        if raw in ("y", "yes"):
            return True
        if raw in ("n", "no"):
            return False


def _parse_category_text(text: str) -> Dict[str, float]:
    categories: Dict[str, float] = {}
    for part in text.split(","):
        part = part.strip()
        if not part:
            continue
        if ":" not in part:
            raise ValueError("Use the format name:ratio,name:ratio")
        cat_name, ratio_text = part.split(":", 1)
        categories[cat_name.strip()] = _rate(ratio_text.strip())
    if not categories:
        raise ValueError("At least one category is required.")
    return categories


def _format_categories(categories: Dict[str, float]) -> str:
    return ",".join(f"{k}:{v}" for k, v in categories.items())


def _collect_project(defaults: Optional[Dict[str, object]] = None) -> Project:
    defaults = dict(defaults or {})
    values: Dict[str, object] = {}
    print("\nEnter project parameters (press Enter to accept the default).")
    for field_name, label, caster in PROMPTS:
        if field_name in defaults:
            default = defaults[field_name]
        elif field_name in DEFAULT_VALUES:
            default = DEFAULT_VALUES[field_name]
        elif field_name == "city":
            default = "Shanghai"
        elif field_name == "area":
            default = "Unknown"
        elif field_name == "business_circle_type":
            default = "commercial"
        else:
            default = None
        if field_name == "name" and "name" not in defaults:
            default = None
        value = _ask(label, default=default, caster=caster)
        values[field_name] = value if field_name in TEXT_FIELDS else float(value)

    cat_default = _format_categories(defaults.get("categories", {"main_dish": 0.5, "side_dish": 0.2, "beverage": 0.3}))
    while True:
        try:
            categories = _parse_category_text(_ask("Categories (name:ratio,...)", default=cat_default))
            break
        except ValueError as exc:
            print(f"Invalid categories: {exc}")
    values["categories"] = categories
    return Project(**values)  # type: ignore[arg-type]


def _create_project(session: "_Session") -> None:
    project = _collect_project(session.project.to_dict() if session.project else None)
    while True:
        errors, warnings = validate_project(project)
        for message in warnings:
            print(f"[warning] {message}")
        if not errors:
            print("Project is valid.")
            break
        for message in errors:
            print(f"[error] {message}")
        if not _ask_yes_no("Re-enter the parameters?", default=True):
            break
        project = _collect_project(project.to_dict())
    session.project = project
    session.analysis = None
    session.sensitivity = None
    print(f"Project '{project.name}' is now the active project (not saved yet).")


def _load_project(session: "_Session") -> None:
    names = list_projects()
    if names:
        print("Stored projects: " + ", ".join(names))
    name = _ask("Project name or JSON path")
    try:
        session.project = load_project(name)
    except (FileNotFoundError, ValueError) as exc:
        print(f"Could not load project: {exc}")
        return
    session.analysis = None
    session.sensitivity = None
    print(f"Loaded project '{session.project.name}'.")


def _save_project(session: "_Session") -> None:
    if session.project is None:
        print("No active project to save.")
        return
    errors, _ = validate_project(session.project)
    if errors:
        print("Project has errors and cannot be saved:")
        for message in errors:
            print(f"  - {message}")
        return
    path = save_project(session.project)
    print(f"Project saved to {path}")


def _import_csv(session: "_Session") -> None:
    print(f"Template file: {TEMPLATE_PATH}")
    if TEMPLATE_PATH.exists():
        with TEMPLATE_PATH.open("r", encoding="utf-8-sig") as handle:
            header = next(csv.reader(handle), [])
        print("Template columns: " + ", ".join(header))
    path = _ask("CSV file path", default=str(TEMPLATE_PATH))
    try:
        projects, warnings = import_projects_with_warnings(path)
    except (FileNotFoundError, ValueError) as exc:
        print(f"Import failed: {exc}")
        return
    for message in warnings[:20]:
        print(f"[warning] {message}")
    if not projects:
        print("No projects found in the CSV file.")
        return
    print(f"Imported {len(projects)} project(s):")
    for index, project in enumerate(projects, start=1):
        metrics = extract_key_metrics(project)
        print(
            f"  {index}. {project.name} | orders/day {metrics['estimated_daily_orders']:.1f} | "
            f"monthly net profit {metrics['net_profit']:,.2f}"
        )
    choice = _ask("Select a project number to activate (0 to skip)", default="0", caster=int)
    if 1 <= choice <= len(projects):
        session.project = projects[choice - 1]
        session.analysis = None
        session.sensitivity = None
        print(f"Activated '{session.project.name}'.")


def _adjust_scenario() -> None:
    current = get_scenario()
    print(
        f"Current scenario: subsidy {current['subsidy_rate']:.1%}, "
        f"elasticity {current['price_elasticity']}, "
        f"category factor {current['category_influence_factor']}"
    )
    if _ask_yes_no("Restore default scenario parameters?", default=False):
        reset_scenario()
        print("Defaults restored.")
        return
    try:
        subsidy = _ask("Platform subsidy rate (%)", default=round(current["subsidy_rate"] * 100, 4), caster=float)
        elasticity = _ask("Price elasticity coefficient", default=current["price_elasticity"], caster=float)
        category = _ask("Category influence factor", default=current["category_influence_factor"], caster=float)
        set_scenario(subsidy_rate=subsidy / 100.0, price_elasticity=elasticity, category_influence_factor=category)
        print("Scenario updated.")
    except ValueError as exc:
        print(f"Invalid scenario value: {exc}")


def _run_analysis(session: "_Session") -> None:
    if session.project is None:
        print("No active project.")
        return
    errors, warnings = validate_project(session.project)
    for message in warnings:
        print(f"[warning] {message}")
    if errors:
        for message in errors:
            print(f"[error] {message}")
        return
    prediction = predict_daily_orders(session.project)
    analysis = analyze_costs_and_profits(session.project, prediction)
    sensitivity = perform_sensitivity_analysis(session.project, analysis)
    session.analysis = analysis
    session.sensitivity = sensitivity
    _print_results(session.project, analysis, sensitivity)


def _format_months(value: float) -> str:
    if value == float("inf"):
        return "Never (no positive net profit)"
    return f"{value:.1f} months"


def _print_results(project: Project, analysis: Dict[str, object], sensitivity: Dict[str, object]) -> None:
    print(f"\n=== Key results for '{project.name}' ===")
    print(f"Average daily orders      : {analysis['predicted_daily_orders']:.1f}")
    print(f"Average item price        : {analysis['avg_item_price']:,.2f}")
    print(f"Customer unit price       : {analysis['customer_unit_price']:,.2f}")
    print(f"Monthly revenue           : {analysis['monthly_revenue']:,.2f}")
    print(f"Gross profit margin       : {analysis['gross_profit_margin']:.2%}")
    print(f"Monthly net profit        : {analysis['net_profit']:,.2f}")
    print(f"Payback period            : {_format_months(analysis['payback_period_months'])}")
    be = analysis["break_even_daily_orders"]
    print(f"Break-even daily orders   : {'not reachable' if be == float('inf') else f'{be:.1f}'}")
    print("\nSensitivity ranking (net profit swing for +/-10% change):")
    for rank, (factor, swing) in enumerate(sensitivity["sensitivity_analysis"], start=1):
        print(f"  {rank:2d}. {factor:<24} {swing:>14,.2f}")
    print("\nKey factors: " + ", ".join(sensitivity["key_factors"]))
    print("\nImprovement suggestions:")
    for index, item in enumerate(sensitivity["suggestions"], start=1):
        print(f"  {index}. {item}")
    print()


def _export_report(session: "_Session") -> None:
    if session.project is None:
        print("No active project.")
        return
    if session.analysis is None:
        _run_analysis(session)
        if session.analysis is None:
            return
    merged = {**session.analysis, **(session.sensitivity or {})}
    path = generate_md_report(session.project, merged)
    print(f"Report written to {path}")
    print(f"Charts written to {EVALUATION_DIR}")


def _validate_current(session: "_Session") -> None:
    if session.project is None:
        print("No active project.")
        return
    errors, warnings = validate_project(session.project)
    if not errors and not warnings:
        print("No issues found.")
    for message in errors:
        print(f"[error] {message}")
    for message in warnings:
        print(f"[warning] {message}")


def _print_ranges() -> None:
    print("Allowed ranges:")
    for field_name, (low, high, bench, label) in FIELD_RANGES.items():
        print(f"  {label:<28} [{low}, {high}]  benchmark {bench}")


class _Session:
    def __init__(self) -> None:
        self.project: Optional[Project] = None
        self.analysis: Optional[Dict[str, object]] = None
        self.sensitivity: Optional[Dict[str, object]] = None


MENU = """
==== Satellite Store Business Planning and Forecasting ====
 1. Create a new project
 2. Load a project (JSON)
 3. Save the active project (JSON)
 4. Import projects from CSV
 5. Adjust scenario parameters (subsidy / elasticity / category factor)
 6. Run forecast, cost and break-even analysis
 7. Export Markdown feasibility report
 8. Validate the active project
 9. Show allowed parameter ranges
 0. Exit
"""


def main() -> None:
    session = _Session()
    actions = {
        "1": lambda: _create_project(session),
        "2": lambda: _load_project(session),
        "3": lambda: _save_project(session),
        "4": lambda: _import_csv(session),
        "5": _adjust_scenario,
        "6": lambda: _run_analysis(session),
        "7": lambda: _export_report(session),
        "8": lambda: _validate_current(session),
        "9": _print_ranges,
    }
    while True:
        print(MENU)
        if session.project is not None:
            print(f"Active project: {session.project.name}")
        choice = input("Select an option: ").strip()
        if choice == "0":
            print("Goodbye.")
            break
        action = actions.get(choice)
        if action is None:
            print("Unknown option, please try again.")
            continue
        try:
            action()
        except KeyboardInterrupt:
            print("\nOperation cancelled.")
        except Exception as exc:  # keep the interactive session alive
            print(f"Error: {exc}")


if __name__ == "__main__":
    main()
