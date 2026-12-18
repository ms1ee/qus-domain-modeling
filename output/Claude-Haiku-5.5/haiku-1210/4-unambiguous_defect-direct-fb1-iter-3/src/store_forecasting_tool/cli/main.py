"""Interactive command-line interface for the store forecasting tool."""

from __future__ import annotations

from dataclasses import replace
from typing import Any, Dict, Optional, Tuple

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core import project_io
from ..core.project_models import (
    DEFAULT_CATEGORIES,
    DEFAULT_PROJECT_VALUES,
    Project,
    normalize_categories,
)
from ..core.validators import validate_project
from .report_generator import generate_md_report

EDITABLE_FIELDS: Tuple[Tuple[str, str, str], ...] = (
    ("city", "City", "str"),
    ("area", "Region", "str"),
    ("business_circle_type", "Business district type", "str"),
    ("longitude", "Longitude", "float"),
    ("latitude", "Latitude", "float"),
    ("categories", "Category composition", "categories"),
    ("avg_item_price", "Average item price", "float"),
    ("daily_customers", "Daily customer exposure", "float"),
    ("conversion_rate", "In-store conversion rate", "float"),
    ("ingredient_cost_ratio", "Ingredient cost ratio", "float"),
    ("packaging_cost_ratio", "Packaging cost ratio", "float"),
    ("monthly_rent", "Monthly rent", "float"),
    ("monthly_labor_cost", "Monthly core labor cost", "float"),
    ("monthly_marketing_cost", "Monthly marketing cost", "float"),
    ("commission_rate", "Commission rate", "float"),
    ("platform_fee_rate", "Platform fee rate", "float"),
    ("initial_investment", "Initial investment", "float"),
    ("platform_subsidy_rate", "Platform subsidy rate", "float"),
    ("price_elasticity", "Price elasticity coefficient", "float"),
    ("category_influence_factor", "Category influence factor", "float"),
)

MENU = """
==== Satellite Store Business Planning & Forecasting ====
1. Create new project
2. Load project
3. Save current project
4. Edit project parameters
5. Validate current project
6. Run forecast & analysis (show KPIs)
7. Export feasibility report (Markdown)
8. Import projects from CSV
9. List saved projects
0. Exit
"""


def _ask(prompt: str, default: Optional[str] = None) -> str:
    suffix = f" [{default}]" if default not in (None, "") else ""
    answer = input(f"{prompt}{suffix}: ").strip()
    if answer == "" and default is not None:
        return str(default)
    return answer


def _ask_required(prompt: str) -> str:
    while True:
        answer = _ask(prompt)
        if answer:
            return answer
        print("This value is required.")


def _ask_float(prompt: str, default: float) -> float:
    while True:
        raw = _ask(prompt, str(default))
        try:
            return float(raw)
        except ValueError:
            print("Please enter a valid number.")


def _parse_category_text(text: str) -> Dict[str, float]:
    result: Dict[str, float] = {}
    for token in text.split(","):
        if not token.strip():
            continue
        if ":" not in token:
            raise ValueError(f"Invalid entry '{token.strip()}', expected name:ratio")
        name, ratio = token.rsplit(":", 1)
        result[name.strip()] = float(ratio)
    if not result:
        raise ValueError("At least one category is required.")
    return result


def _ask_categories(default: Dict[str, float]) -> Dict[str, float]:
    default_text = ", ".join(f"{k}:{v:g}" for k, v in default.items())
    while True:
        raw = _ask("Category composition (name:ratio, comma separated)", default_text)
        try:
            parsed = _parse_category_text(raw)
        except ValueError as exc:
            print(f"Invalid input: {exc}")
            continue
        total = sum(parsed.values())
        normalized = normalize_categories(parsed)
        if not normalized:
            print("Ratios must sum to a positive value.")
            continue
        if abs(total - 1.0) > 0.01:
            print(f"Ratios sum to {total:.3f}; they will be normalized to 1.")
        return normalized


def _prompt_value(label: str, field_name: str, kind: str, default: Any) -> Any:
    if kind == "categories":
        return _ask_categories(default)
    if kind == "float":
        return _ask_float(label, float(default))
    return _ask(label, str(default))


def _print_validation(project: Project) -> bool:
    errors, warnings = validate_project(project)
    for warning in warnings:
        print(f"  [warning] {warning}")
    for error in errors:
        print(f"  [error] {error}")
    if not errors and not warnings:
        print("  Validation passed.")
    return not errors


def create_project_interactive() -> Project:
    """Prompt the user for all project parameters and return a new project."""
    print("\n-- Create a new project --")
    name = _ask_required("Project name")
    values: Dict[str, Any] = {}
    for field_name, label, kind in EDITABLE_FIELDS:
        default = DEFAULT_CATEGORIES if kind == "categories" else DEFAULT_PROJECT_VALUES[field_name]
        values[field_name] = _prompt_value(label, field_name, kind, default)
    categories = values.pop("categories")
    project = Project(name=name, categories=categories, **values)
    _print_validation(project)
    return project


def edit_parameters(project: Project) -> Project:
    """Interactively adjust key operational variables of a project."""
    while True:
        print("\nEditable parameters:")
        for index, (field_name, label, _) in enumerate(EDITABLE_FIELDS, start=1):
            print(f"{index:>3}. {label} ({field_name}) = {_display(getattr(project, field_name))}")
        choice = _ask("Parameter number to change (blank to finish)", "")
        if not choice:
            return project
        if not choice.isdigit() or not 1 <= int(choice) <= len(EDITABLE_FIELDS):
            print("Invalid choice.")
            continue
        field_name, label, kind = EDITABLE_FIELDS[int(choice) - 1]
        current = getattr(project, field_name)
        if kind == "categories":
            new_value: Any = _ask_categories(current)
        elif kind == "float":
            new_value = _ask_float(label, float(current))
        else:
            new_value = _ask(label, str(current))
        project = replace(project, **{field_name: new_value})
        _print_validation(project)


def _display(value: Any) -> str:
    if isinstance(value, dict):
        return ", ".join(f"{k}:{v:.3f}" for k, v in value.items())
    if isinstance(value, float):
        return f"{value:g}"
    return str(value)


def _analyze(project: Project) -> Dict[str, Any]:
    prediction = predict_daily_orders(project)
    return analyze_costs_and_profits(project, prediction)


def show_results(project: Project) -> None:
    """Run the forecast and print key indicators, sensitivity ranking and suggestions."""
    results = _analyze(project)
    sensitivity = perform_sensitivity_analysis(project, results)
    payback = results["payback_period_months"]
    payback_text = "never (no payback)" if payback == float("inf") else f"{payback:.1f} months"
    print("\n==== Key performance indicators ====")
    print(f"Average daily orders      : {results['predicted_daily_orders']:.1f}")
    print(f"Customer unit price       : {results['avg_item_price']:.2f}")
    print(f"Monthly revenue           : {results['monthly_revenue']:,.2f}")
    print(f"Gross profit margin       : {results['gross_profit_margin']:.1%}")
    print(f"Monthly net profit        : {results['net_profit']:,.2f}")
    print(f"Payback period            : {payback_text}")
    print("\n==== Top factors affecting net profit (+10% change) ====")
    for factor, delta in sensitivity["sensitivity_analysis"][:5]:
        print(f"  {factor:<26} {delta:>14,.2f}")
    print("\n==== Suggestions ====")
    for index, suggestion in enumerate(sensitivity["suggestions"], start=1):
        print(f"  {index}. {suggestion}")


def export_report(project: Project) -> str:
    """Generate the Markdown feasibility report and return its path."""
    results = _analyze(project)
    return generate_md_report(project, results)


def import_csv_menu() -> Optional[Project]:
    """Bulk import projects from CSV and save them into the projects directory."""
    raw = _ask("CSV path", str(project_io.TEMPLATE_PATH))
    projects = project_io.import_csv(raw)
    if not projects:
        print("No rows found in the CSV file.")
        return None
    for project in projects:
        print(f"- {project.name}")
        _print_validation(project)
        path = project_io.save_project(project)
        print(f"  saved to {path}")
    print(f"Imported {len(projects)} project(s).")
    return projects[0]


def load_project_menu() -> Project:
    """Show saved projects and load the one chosen by the user."""
    names = project_io.list_projects()
    if names:
        print("Saved projects:")
        for name in names:
            print(f"  - {name}")
    else:
        print("No saved projects yet.")
    target = _ask_required("Project name or JSON path")
    return project_io.load_project(target)


def main() -> int:
    """Run the interactive menu loop."""
    current: Optional[Project] = None
    try:
        while True:
            print(MENU)
            if current is not None:
                print(f"Current project: {current.name}")
            choice = _ask("Select an option", "0")
            try:
                if choice == "1":
                    current = create_project_interactive()
                elif choice == "2":
                    current = load_project_menu()
                    print(f"Loaded project '{current.name}'.")
                elif choice == "3":
                    if current is None:
                        print("No project in memory.")
                    else:
                        print(f"Saved to {project_io.save_project(current)}")
                elif choice == "4":
                    if current is None:
                        print("No project in memory.")
                    else:
                        current = edit_parameters(current)
                elif choice == "5":
                    if current is None:
                        print("No project in memory.")
                    else:
                        _print_validation(current)
                elif choice == "6":
                    if current is None:
                        print("No project in memory.")
                    else:
                        show_results(current)
                elif choice == "7":
                    if current is None:
                        print("No project in memory.")
                    else:
                        print(f"Report written to {export_report(current)}")
                elif choice == "8":
                    imported = import_csv_menu()
                    if imported is not None:
                        current = imported
                elif choice == "9":
                    names = project_io.list_projects()
                    print("\n".join(names) if names else "No saved projects yet.")
                elif choice == "0":
                    print("Goodbye.")
                    return 0
                else:
                    print("Unknown option.")
            except (ValueError, KeyError, TypeError, OSError, ZeroDivisionError) as exc:
                print(f"Error: {exc}")
    except (EOFError, KeyboardInterrupt):
        print("\nExiting.")
        return 0
