"""Interactive command-line interface."""

from __future__ import annotations

from pathlib import Path

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core import project_io
from ..core.paths import TEMPLATE_CSV_PATH
from ..core.project_models import Project
from ..core.validators import RANGE_RULES, validate_project
from .report_generator import generate_md_report

FIELD_SPECS: list[tuple[str, str, str]] = [
    ("name", "Project name", "str"),
    ("city", "City", "str"),
    ("area", "Region (area)", "str"),
    ("business_circle_type", "Business district type (e.g. CBD, residential, university, scenic, transport hub)", "str"),
    ("longitude", "Longitude", "float"),
    ("latitude", "Latitude", "float"),
    ("avg_item_price", "Average item price", "float"),
    ("daily_customers", "Daily passing customers (exposure base)", "float"),
    ("conversion_rate", "In-store conversion rate (e.g. 25 or 25%)", "rate"),
    ("ingredient_cost_ratio", "Ingredient cost ratio (e.g. 30 or 30%)", "rate"),
    ("packaging_cost_ratio", "Packaging cost ratio (e.g. 3 or 3%)", "rate"),
    ("monthly_rent", "Monthly rent", "float"),
    ("monthly_labor_cost", "Monthly labor cost", "float"),
    ("monthly_marketing_cost", "Monthly marketing cost", "float"),
    ("commission_rate", "Commission rate (e.g. 5 or 5%)", "rate"),
    ("platform_fee_rate", "Platform fee rate (e.g. 2 or 2%)", "rate"),
    ("initial_investment", "Initial investment", "float"),
]

MENU = """
==== Satellite Store Business Planning and Forecasting ====
1. Create new project
2. Load project
3. Import projects from CSV
4. Save current project
5. Adjust forecasting parameters
6. Run analysis
7. Export feasibility report (Markdown)
8. List saved projects
0. Exit
"""


def _convert(raw: str, kind: str):
    if kind == "str":
        return raw
    if kind == "float":
        return float(raw.replace(",", ""))
    if kind == "rate":
        is_percent = raw.endswith("%")
        value = float(raw.rstrip("%").strip())
        if is_percent or value > 1.0:
            value /= 100.0
        return value
    raise ValueError(f"unknown kind {kind}")


def _ask(prompt: str, kind: str = "str", default=None):
    while True:
        suffix = f" [{default}]" if default not in (None, "") else ""
        raw = input(f"{prompt}{suffix}: ").strip()
        if raw == "":
            if default is not None:
                return default
            print("A value is required.")
            continue
        try:
            return _convert(raw, kind)
        except ValueError:
            print("Invalid input, please try again.")


def _ask_in_range(prompt: str, field_name: str, default=None) -> float:
    low, high, label = RANGE_RULES[field_name]
    while True:
        value = _ask(f"{prompt} ({low} to {high})", "float", default)
        if low <= value <= high:
            return float(value)
        print(f"{label} must be between {low} and {high}.")


def _ask_categories() -> dict[str, float]:
    while True:
        raw = input("Menu categories as name:share pairs, separated by commas (e.g. Rice:50,Noodles:30,Drinks:20): ").strip()
        categories: dict[str, float] = {}
        try:
            for part in raw.split(","):
                name, sep, share = part.rpartition(":")
                if not sep or not name.strip():
                    raise ValueError
                value = float(share.strip().rstrip("%"))
                categories[name.strip()] = value / 100.0 if value > 1.0 else value
            if categories:
                return categories
        except ValueError:
            pass
        print("Invalid category input, please try again.")


def _print_messages(errors: list[str], warns: list[str]) -> None:
    for message in errors:
        print(f"  ERROR: {message}")
    for message in warns:
        print(f"  WARNING: {message}")
    if not errors and not warns:
        print("  Validation passed with no warnings.")


def create_project_interactive() -> Project:
    values: dict[str, object] = {}
    for field_name, prompt, kind in FIELD_SPECS:
        if field_name in ("conversion_rate", "ingredient_cost_ratio", "packaging_cost_ratio",
                          "commission_rate", "platform_fee_rate"):
            values[field_name] = _ask(prompt, "rate")
        elif field_name in RANGE_RULES:
            values[field_name] = _ask_in_range(prompt, field_name)
        else:
            values[field_name] = _ask(prompt, kind)
    values["categories"] = _ask_categories()
    values["subsidy_rate"] = _ask_in_range("Platform subsidy rate, e.g. 0.05 = 5%", "subsidy_rate", 0.05)
    values["price_elasticity"] = _ask_in_range("Price elasticity coefficient", "price_elasticity", 1.5)
    values["category_influence_factor"] = _ask_in_range(
        "Category influence factor", "category_influence_factor", 1.0
    )
    project = Project(**values)  # type: ignore[arg-type]
    errors, warns = validate_project(project)
    print("Validation result:")
    _print_messages(errors, warns)
    return project


def load_project_interactive() -> Project | None:
    files = project_io.list_project_files()
    if not files:
        print("No saved projects found.")
        return None
    for index, path in enumerate(files, start=1):
        print(f"  {index}. {path.name}")
    choice = _ask("Enter number or file name")
    try:
        if choice.isdigit() and 1 <= int(choice) <= len(files):
            path = files[int(choice) - 1]
        else:
            path = choice
        project = project_io.load_project(path)
    except (FileNotFoundError, ValueError, OSError) as exc:
        print(f"Load failed: {exc}")
        return None
    print(f"Loaded project '{project.name}'.")
    return project


def import_csv_interactive() -> list[Project]:
    path_text = _ask("CSV file path", "str", str(TEMPLATE_CSV_PATH))
    try:
        projects = project_io.import_projects_from_csv(Path(path_text))
    except (OSError, ValueError) as exc:
        print(f"Import failed: {exc}")
        return []
    for project in projects:
        saved = project_io.save_project(project)
        results = run_analysis(project)
        print(
            f"Imported '{project.name}' -> {saved.name}: "
            f"daily orders {results['predicted_daily_orders']:.1f}, "
            f"net profit {results['net_profit']:,.2f}, "
            f"payback {results['payback_period_months']:.1f} months"
        )
    print(f"Imported {len(projects)} project(s).")
    return projects


def run_analysis(project: Project) -> dict:
    prediction = predict_daily_orders(project)
    results = analyze_costs_and_profits(project, prediction)
    results.update(perform_sensitivity_analysis(project, results))
    return results


def show_analysis(project: Project) -> None:
    errors, warns = validate_project(project)
    print("Validation:")
    _print_messages(errors, warns)
    results = run_analysis(project)
    payback = (
        f"{results['payback_period_months']:.1f} months"
        if results["payback_within_horizon"]
        else "not reached"
    )
    print("\nKey performance indicators:")
    print(f"  Average daily orders : {results['predicted_daily_orders']:.1f}")
    print(f"  Customer unit price  : {results['avg_item_price']:,.2f}")
    print(f"  Gross profit margin  : {results['gross_profit_margin']:.1%}")
    print(f"  Monthly net profit   : {results['net_profit']:,.2f}")
    print(f"  Payback period       : {payback}")
    print(f"  Break-even orders/day: {results['break_even_daily_orders']:.1f}")
    print("\nSensitivity ranking (elasticity of net profit):")
    for name, value in results["sensitivity_analysis"]:
        print(f"  {name:<24} {value:+.4f}")
    print("\nSuggestions:")
    for index, text in enumerate(results["suggestions"], start=1):
        print(f"  {index}. {text}")


def adjust_parameters(project: Project) -> None:
    print(f"Current subsidy rate: {project.subsidy_rate:.2%}, elasticity: {project.price_elasticity}, "
          f"category influence: {project.category_influence_factor}")
    project.subsidy_rate = _ask_in_range("Platform subsidy rate (0.05 = 5%)", "subsidy_rate", project.subsidy_rate)
    project.price_elasticity = _ask_in_range("Price elasticity coefficient", "price_elasticity", project.price_elasticity)
    project.category_influence_factor = _ask_in_range(
        "Category influence factor", "category_influence_factor", project.category_influence_factor
    )


def main(argv: list[str] | None = None) -> int:
    current: Project | None = None
    while True:
        print(MENU)
        if current is not None:
            print(f"Current project: {current.name}")
        choice = input("Select an option: ").strip()
        try:
            if choice == "0":
                print("Goodbye.")
                return 0
            if choice == "1":
                current = create_project_interactive()
            elif choice == "2":
                loaded = load_project_interactive()
                current = loaded or current
            elif choice == "3":
                imported = import_csv_interactive()
                if imported:
                    current = imported[-1]
            elif choice == "4":
                if current is None:
                    print("No current project.")
                else:
                    print(f"Saved to {project_io.save_project(current)}")
            elif choice == "5":
                if current is None:
                    print("No current project.")
                else:
                    adjust_parameters(current)
            elif choice == "6":
                if current is None:
                    print("No current project.")
                else:
                    show_analysis(current)
            elif choice == "7":
                if current is None:
                    print("No current project.")
                else:
                    results = run_analysis(current)
                    path = generate_md_report(current, results)
                    print(f"Report written to {path}")
            elif choice == "8":
                files = project_io.list_project_files()
                if not files:
                    print("No saved projects.")
                for path in files:
                    print(f"  {path.name}")
            else:
                print("Unknown option.")
        except (ValueError, OSError, KeyError, FileNotFoundError) as exc:
            print(f"Error: {exc}")
