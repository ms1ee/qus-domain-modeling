"""Interactive command-line interface for the store planning and forecasting system."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from ..analysis.cost_analyzer import (
    analyze_costs_and_profits,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import LOCATION_FACTORS, predict_daily_orders
from ..core.benchmarks import compare_with_benchmarks
from ..core.csv_importer import import_projects_from_csv
from ..core.paths import PROJECTS_DIR, TEMPLATE_CSV_PATH
from ..core.project_models import (
    DEFAULT_CATEGORY_INFLUENCE_FACTOR,
    DEFAULT_PLATFORM_SUBSIDY_RATE,
    DEFAULT_PRICE_ELASTICITY,
    Project,
)
from ..core.project_storage import list_project_files, load_project, save_project
from ..core.validation import (
    check_field_value,
    parse_category_spec,
    validate_project,
)
from .report_generator import (
    EVALUATION_DIR,
    format_money,
    format_months,
    format_orders,
    format_percent,
    generate_md_report,
)

MENU = """
==== Satellite Store Business Planning and Forecasting ====
1. Create new project
2. Load project
3. Bulk import projects from CSV
4. Adjust forecast parameters
5. Run analysis and show KPIs
6. Export feasibility report (Markdown)
7. Save current project
0. Exit
"""

# (field, prompt, default, is_ratio)
NUMERIC_PROMPTS: Tuple[Tuple[str, str, float, bool], ...] = (
    ("longitude", "Longitude (-180 to 180)", 121.47, False),
    ("latitude", "Latitude (-90 to 90)", 31.23, False),
    ("avg_item_price", "Average item price (currency)", 35.0, False),
    ("daily_customers", "Daily passing customers (exposure base)", 800.0, False),
    ("conversion_rate", "In-store conversion rate (0-1, e.g. 0.25)", 0.25, True),
    ("ingredient_cost_ratio", "Ingredient cost ratio (e.g. 0.30)", 0.30, True),
    ("packaging_cost_ratio", "Packaging cost ratio (e.g. 0.04)", 0.04, True),
    ("monthly_rent", "Monthly rent", 20000.0, False),
    ("monthly_labor_cost", "Monthly core labor cost", 30000.0, False),
    ("monthly_marketing_cost", "Monthly marketing / promotion cost", 5000.0, False),
    ("commission_rate", "Platform commission rate (e.g. 0.05)", 0.05, True),
    ("platform_fee_rate", "Platform delivery fee rate (e.g. 0.05)", 0.05, True),
    ("initial_investment", "Initial investment", 300000.0, False),
)


def _ask_text(prompt: str, default: Optional[str] = None) -> str:
    while True:
        suffix = f" [{default}]" if default else ""
        raw = input(f"{prompt}{suffix}: ").strip()
        if raw:
            return raw
        if default is not None:
            return default
        print("  A value is required.")


def _ask_number(prompt: str, field: str, default: float, ratio: bool = False) -> float:
    while True:
        raw = input(f"{prompt} [{default:g}]: ").strip()
        if not raw:
            value = float(default)
        else:
            try:
                value = float(raw.rstrip("%"))
            except ValueError:
                print("  Please enter a numeric value.")
                continue
            if raw.endswith("%"):
                value /= 100.0
        if ratio and 1 < value <= 100:
            value /= 100.0
            print(f"  Interpreted as {value:.4f}")
        error = check_field_value(field, value)
        if error:
            print(f"  {error}")
            continue
        return value


def _ask_choice(prompt: str, options: list, default: str) -> str:
    print(f"  Common options: {', '.join(options)}")
    return _ask_text(prompt, default)


def _ask_categories(default_text: str = "main meal:0.6, drink:0.2, snack:0.2") -> Dict[str, float]:
    while True:
        raw = input(f"Category proportions, e.g. '{default_text}' [{default_text}]: ").strip()
        try:
            return parse_category_spec(raw or default_text)
        except ValueError as exc:
            print(f"  {exc}")


def create_project_interactive() -> Optional[Project]:
    print("\n-- Create a new project --")
    name = _ask_text("Project / store name", "Store-01")
    city = _ask_text("City", "Shanghai")
    area = _ask_text("Region (area)", "Central")
    business_type = _ask_choice("Business district type", sorted(LOCATION_FACTORS), "commercial")
    categories = _ask_categories()

    values: Dict[str, float] = {}
    for field, prompt, default, ratio in NUMERIC_PROMPTS:
        values[field] = _ask_number(prompt, field, default, ratio)

    project = Project(
        name=name,
        city=city,
        area=area,
        business_circle_type=business_type,
        categories=categories,
        **values,
    )
    errors, warnings = validate_project(project)
    _print_messages(errors, warnings)
    if errors:
        print("Project was not created because of the errors above.")
        return None
    print(f"Project '{project.name}' created.")
    return project


def _print_messages(errors, warnings) -> None:
    for message in errors:
        print(f"[Error] {message}")
    for message in warnings:
        print(f"[Consistency] {message}")


def load_project_interactive() -> Optional[Project]:
    files = list_project_files()
    if files:
        print(f"\nProjects in {PROJECTS_DIR}:")
        for index, path in enumerate(files, start=1):
            print(f"  {index}. {path.name}")
    else:
        print(f"\nNo project files found in {PROJECTS_DIR}.")
    raw = input("Enter a project number or a JSON file path: ").strip()
    if not raw:
        return None
    if raw.isdigit() and files:
        number = int(raw)
        if not 1 <= number <= len(files):
            print("  Invalid project number.")
            return None
        path = files[number - 1]
    else:
        path = Path(raw)
    project = load_project(path)
    print(f"Loaded project '{project.name}' from {project.file_path}.")
    return project


def bulk_import_interactive() -> Optional[Project]:
    raw = input(f"CSV file path [{TEMPLATE_CSV_PATH}]: ").strip()
    path = Path(raw) if raw else TEMPLATE_CSV_PATH
    result = import_projects_from_csv(path)
    print(f"Imported {len(result.projects)} project(s); skipped {len(result.skipped)} row(s).")
    for message in result.skipped:
        print(f"  [Skipped] {message}")
    for project in result.projects:
        prediction = predict_daily_orders(project)
        print(f"  - {project.name}: predicted daily orders "
              f"{prediction['average_daily_orders']:.1f}, unit price "
              f"{format_money(prediction['customer_unit_price'])}")
    if not result.projects:
        return None

    selection = input("Save all imported projects? (y/N): ").strip().lower()
    if selection == "y":
        for project in result.projects:
            save_project(project)
        print(f"Saved {len(result.projects)} project(s) to {PROJECTS_DIR}.")

    chosen = input(f"Enter the row number to work with (1-{len(result.projects)}) [1]: ").strip()
    index = int(chosen) - 1 if chosen.isdigit() else 0
    if not 0 <= index < len(result.projects):
        print("  Invalid selection; using the first project.")
        index = 0
    return result.projects[index]


def adjust_parameters(project: Project) -> None:
    print("\n-- Adjust forecast parameters --")
    project.platform_subsidy_rate = _ask_number(
        "Platform subsidy rate (0-0.5)", "platform_subsidy_rate",
        project.platform_subsidy_rate or DEFAULT_PLATFORM_SUBSIDY_RATE, ratio=True)
    project.price_elasticity = _ask_number(
        "Price elasticity coefficient (0-5)", "price_elasticity",
        project.price_elasticity or DEFAULT_PRICE_ELASTICITY)
    project.category_influence_factor = _ask_number(
        "Category influence factor (0.5-1.5)", "category_influence_factor",
        project.category_influence_factor or DEFAULT_CATEGORY_INFLUENCE_FACTOR)
    change = input("Update category proportions? (y/N): ").strip().lower()
    if change == "y":
        project.categories = _ask_categories(
            ", ".join(f"{k}:{v:.2f}" for k, v in project.categories.items()))
    errors, warnings = validate_project(project)
    _print_messages(errors, warnings)
    print("Parameters updated.")


def run_full_analysis(project: Project) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    prediction = predict_daily_orders(project)
    analysis = analyze_costs_and_profits(project, prediction)
    analysis.update(perform_sensitivity_analysis(project, analysis))
    return prediction, analysis


def show_analysis(project: Project) -> None:
    prediction, analysis = run_full_analysis(project)
    errors, warnings = validate_project(project)
    _print_messages(errors, warnings)

    print("\n== Key Performance Indicators ==")
    print(f"Average daily orders : {analysis['predicted_daily_orders']:.1f}")
    print(f"Customer unit price  : {format_money(analysis['customer_unit_price'])}")
    print(f"Gross profit margin  : {format_percent(analysis['gross_profit_margin'])}")
    print(f"Net profit (monthly) : {format_money(analysis['net_profit'])}")
    print(f"Payback period       : {format_months(analysis['payback_period_months'])}")
    print(f"Break-even orders/day: {format_orders(analysis['break_even_daily_orders'])}")

    print("\n== Benchmark comparison ==")
    for row in compare_with_benchmarks(analysis, prediction):
        print(f"  {row['metric']:<26} actual={row['actual']:.4f} "
              f"benchmark={row['benchmark']:.4f} -> {row['status']}")

    print("\n== Sensitivity ranking (impact on monthly net profit) ==")
    for rank, (name, impact) in enumerate(analysis["sensitivity_analysis"], start=1):
        print(f"  {rank:>2}. {name:<32} {format_money(impact)}")

    print("\n== Improvement suggestions ==")
    for index, suggestion in enumerate(analysis["suggestions"], start=1):
        print(f"  {index}. {suggestion}")


def export_report(project: Project) -> None:
    _, analysis = run_full_analysis(project)
    report_path = generate_md_report(project, analysis)
    chart_path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    print(f"Feasibility report written to: {report_path}")
    print(f"Break-even chart written to : {chart_path}")


def main(argv=None) -> int:
    project: Optional[Project] = None
    while True:
        print(MENU)
        if project is not None:
            print(f"Current project: {project.name}")
        try:
            choice = input("Select an option: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return 0

        try:
            if choice == "1":
                created = create_project_interactive()
                if created is not None:
                    project = created
            elif choice == "2":
                loaded = load_project_interactive()
                if loaded is not None:
                    project = loaded
            elif choice == "3":
                imported = bulk_import_interactive()
                if imported is not None:
                    project = imported
            elif choice in ("4", "5", "6", "7"):
                if project is None:
                    print("Create, load or import a project first.")
                elif choice == "4":
                    adjust_parameters(project)
                elif choice == "5":
                    show_analysis(project)
                elif choice == "6":
                    export_report(project)
                else:
                    path = save_project(project)
                    print(f"Project saved to {path}")
            elif choice == "0":
                print("Goodbye.")
                return 0
            else:
                print("Unknown option, please try again.")
        except (ValueError, OSError, KeyError) as exc:
            print(f"Error: {exc}")
