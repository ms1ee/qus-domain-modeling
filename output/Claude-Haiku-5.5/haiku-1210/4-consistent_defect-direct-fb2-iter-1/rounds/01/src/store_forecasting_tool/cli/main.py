"""Interactive command-line interface."""
from __future__ import annotations

import sys
from dataclasses import replace
from typing import Any, Dict, List, Optional

from ..analysis.cost_analyzer import (
    NEVER_PAYBACK_MONTHS,
    analyze_costs_and_profits,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import predict_daily_orders
from ..core import validation
from ..core.csv_importer import format_category_text, import_projects_from_csv, parse_category_text
from ..core.paths import TEMPLATE_PATH
from ..core.project_io import list_projects, load_project, save_project
from ..core.project_models import (
    DEFAULT_CATEGORY_INFLUENCE,
    DEFAULT_PRICE_ELASTICITY,
    DEFAULT_SUBSIDY_RATE,
    Project,
)
from . import report_generator

# (field, label, kind, default) in the order parameters are entered
PROMPT_SPEC = [
    ("name", "Project name", "str", "Demo Store"),
    ("city", "City", "str", "Shanghai"),
    ("area", "Region / district", "str", "Pudong"),
    ("business_circle_type", "Business district type (commercial, CBD, office, university, "
     "residential, community, scenic, transport hub)", "str", "commercial"),
    ("longitude", "Longitude", "float", 121.47),
    ("latitude", "Latitude", "float", 31.23),
    ("categories", "Category ratios as name:ratio pairs, comma separated", "categories",
     "staple:0.5,drink:0.2,snack:0.3"),
    ("avg_item_price", "Average item price (CNY)", "float", 35.0),
    ("daily_customers", "Daily passenger flow nearby", "float", 800),
    ("conversion_rate", "In-store conversion rate (0-1)", "float", 0.15),
    ("ingredient_cost_ratio", "Ingredient cost ratio (0-1)", "float", 0.32),
    ("packaging_cost_ratio", "Packaging cost ratio (0-0.5)", "float", 0.04),
    ("monthly_rent", "Monthly rent (CNY)", "float", 15000),
    ("monthly_labor_cost", "Monthly labour cost (CNY)", "float", 30000),
    ("monthly_marketing_cost", "Monthly marketing cost (CNY)", "float", 3000),
    ("commission_rate", "Delivery commission rate (0-0.5)", "float", 0.05),
    ("platform_fee_rate", "Platform fee rate (0-0.5)", "float", 0.03),
    ("initial_investment", "Initial investment (CNY)", "float", 300000),
]
LABELS = {field: label for field, label, _, _ in PROMPT_SPEC}
LABELS.update({
    "platform_subsidy_rate": "Platform subsidy rate (0-0.5, default 5%)",
    "price_elasticity": "Price elasticity coefficient (0-5, default 1.5)",
    "category_influence": "Category influence factor (0-3, default 1.0)",
})
ADJUSTABLE_NUMERIC = [f for f, _, kind, _ in PROMPT_SPEC if kind == "float"] + [
    "platform_subsidy_rate", "price_elasticity", "category_influence",
]


def _parse_value(kind: str, raw: str) -> Any:
    if kind == "str":
        if not raw.strip():
            raise ValueError("value cannot be empty")
        return raw.strip()
    if kind == "float":
        return float(raw)
    if kind == "categories":
        categories = parse_category_text(raw)
        if not categories:
            raise ValueError("at least one category is required")
        return categories
    raise ValueError(f"unknown kind {kind}")


def _ask_value(field_name: str, label: str, kind: str, default: Any = None) -> Any:
    while True:
        suffix = f" [{default}]" if default is not None else ""
        raw = input(f"{label}{suffix}: ").strip()
        if raw == "" and default is not None:
            raw = str(default)
        try:
            value = _parse_value(kind, raw)
        except ValueError as exc:
            print(f"  Invalid input: {exc}")
            continue
        if kind == "float":
            error = validation.check_field_range(field_name, value)
            if error:
                print(f"  {error}")
                continue
        return value


def create_project_interactive() -> Project:
    values: Dict[str, Any] = {}
    for field_name, label, kind, default in PROMPT_SPEC:
        values[field_name] = _ask_value(field_name, label, kind, default)
    project = Project(**values)
    print("Project created.")
    _print_warnings(project)
    return project


def _print_warnings(project: Project) -> None:
    for message in validation.consistency_warnings(project):
        print(f"  WARNING: {message}")
    for note in validation.benchmark_notes(project):
        print(f"  BENCHMARK: {note}")


def _payback_text(months: float) -> str:
    if months >= NEVER_PAYBACK_MONTHS:
        return "never pays back"
    return f"{months:.1f} months"


def _run_analysis(project: Project) -> Optional[Dict[str, Any]]:
    errors = validation.validate_project(project)
    if errors:
        for error in errors:
            print(f"  ERROR: {error}")
        return None
    for message in validation.consistency_warnings(project):
        print(f"  WARNING: {message}")

    prediction = predict_daily_orders(project)
    results = analyze_costs_and_profits(project, prediction)
    sensitivity = perform_sensitivity_analysis(project, results)
    merged = {**results, **sensitivity}

    print("\n=== Key Performance Indicators ===")
    print(f"  Average daily orders : {results['predicted_daily_orders']:.2f}")
    print(f"  Customer unit price  : {results['avg_item_price']:.2f} CNY")
    print(f"  Gross profit margin  : {results['gross_profit_margin']:.2f}%")
    print(f"  Monthly net profit   : {results['net_profit']:.2f} CNY")
    print(f"  Payback period       : {_payback_text(results['payback_period_months'])}")
    print(f"  Break-even orders    : {results['break_even_daily_orders']:.2f} per day")
    curves = prediction["fluctuation_curves"]
    print("\n=== Order Fluctuation Curves (STL) ===")
    print(f"  Weekday : {curves['weekday']:.2f} orders/day")
    print(f"  Weekend : {curves['weekend']:.2f} orders/day")
    print(f"  Holiday : {curves['holiday']:.2f} orders/day")
    print("\n=== Sensitivity Ranking ===")
    for rank, (factor, value) in enumerate(sensitivity["sensitivity_analysis"], start=1):
        print(f"  {rank:2d}. {factor:<24s} swing {value:.2f} CNY/month")
    print("\n=== Suggestions ===")
    for index, suggestion in enumerate(sensitivity["suggestions"], start=1):
        print(f"  {index}. {suggestion}")
    return merged


def _adjust_parameters(project: Project) -> Project:
    while True:
        print("\n--- Adjust parameters ---")
        print("  1. Platform subsidy rate        (current: %.3f)" % project.platform_subsidy_rate)
        print("  2. Price elasticity coefficient (current: %.2f)" % project.price_elasticity)
        print("  3. Category influence factor    (current: %.2f)" % project.category_influence)
        print("  4. Category structure           (current: %s)" % format_category_text(project.categories))
        print("  5. Other numeric parameter")
        print("  0. Back")
        choice = input("Select: ").strip()
        if choice == "0":
            return project
        if choice == "1":
            value = _ask_value("platform_subsidy_rate", LABELS["platform_subsidy_rate"], "float",
                               project.platform_subsidy_rate)
            project = replace(project, platform_subsidy_rate=value)
        elif choice == "2":
            value = _ask_value("price_elasticity", LABELS["price_elasticity"], "float",
                               project.price_elasticity)
            project = replace(project, price_elasticity=value)
        elif choice == "3":
            value = _ask_value("category_influence", LABELS["category_influence"], "float",
                               project.category_influence)
            project = replace(project, category_influence=value)
        elif choice == "4":
            value = _ask_value("categories", LABELS.get("categories", "Category ratios"), "categories",
                               format_category_text(project.categories))
            project = replace(project, categories=value)
        elif choice == "5":
            field_name = input(f"Parameter name ({', '.join(ADJUSTABLE_NUMERIC)}): ").strip()
            if field_name not in ADJUSTABLE_NUMERIC:
                print("  Unknown or non-adjustable parameter.")
                continue
            value = _ask_value(field_name, LABELS.get(field_name, field_name), "float",
                               getattr(project, field_name))
            project = replace(project, **{field_name: value})
        else:
            print("  Unknown option.")
            continue
        print("  Parameter updated.")
        _print_warnings(project)


def _import_interactive() -> Optional[Project]:
    path = input(f"CSV path [{TEMPLATE_PATH}]: ").strip() or str(TEMPLATE_PATH)
    projects, messages = import_projects_from_csv(path)
    for message in messages:
        print("  " + message)
    if not projects:
        return None
    print("\nImported projects (key metrics):")
    for index, project in enumerate(projects, start=1):
        prediction = predict_daily_orders(project)
        results = analyze_costs_and_profits(project, prediction)
        print(
            f"  {index}. {project.name}: orders {results['predicted_daily_orders']:.1f}/day, "
            f"net profit {results['net_profit']:.1f} CNY/month, "
            f"payback {_payback_text(results['payback_period_months'])}"
        )
    choice = input("Select a project to work on (Enter to skip): ").strip()
    if not choice:
        return None
    try:
        return projects[int(choice) - 1]
    except (ValueError, IndexError):
        print("  Invalid selection.")
        return None


def _print_menu(current: Optional[Project]) -> None:
    print("\n==============================================")
    print(" Satellite Store Business Planning & Forecasting")
    print("==============================================")
    print(f" Current project: {current.name if current else '(none)'}")
    print(" 1. Create new project")
    print(" 2. Load project")
    print(" 3. Save current project")
    print(" 4. Import projects from CSV")
    print(" 5. Adjust parameters")
    print(" 6. Run forecast and cost analysis")
    print(" 7. Export feasibility report (Markdown)")
    print(" 8. List saved projects")
    print(" 0. Exit")


def main(argv: Optional[List[str]] = None) -> int:
    current: Optional[Project] = None
    while True:
        _print_menu(current)
        try:
            choice = input("Select an option: ").strip()
            if choice == "0":
                print("Goodbye.")
                return 0
            if choice == "1":
                current = create_project_interactive()
            elif choice == "2":
                names = list_projects()
                if names:
                    print("Saved projects: " + ", ".join(names))
                name = input("Project name or JSON path: ").strip()
                if name:
                    current = load_project(name)
                    print(f"Loaded project '{current.name}'.")
            elif choice == "3":
                if current is None:
                    print("No project to save.")
                else:
                    path = save_project(current)
                    print(f"Saved to {path}")
            elif choice == "4":
                imported = _import_interactive()
                if imported is not None:
                    current = imported
                    print(f"Working on imported project '{current.name}'.")
            elif choice == "5":
                if current is None:
                    print("Create or load a project first.")
                else:
                    current = _adjust_parameters(current)
            elif choice == "6":
                if current is None:
                    print("Create or load a project first.")
                else:
                    _run_analysis(current)
            elif choice == "7":
                if current is None:
                    print("Create or load a project first.")
                else:
                    merged = _run_analysis(current)
                    if merged is not None:
                        path = report_generator.generate_md_report(current, merged)
                        print(f"\nReport written to: {path}")
                        print(f"Break-even chart: {report_generator.EVALUATION_DIR / (current.name + '_break_even_chart.png')}")
            elif choice == "8":
                names = list_projects()
                print("No saved projects." if not names else "\n".join(f"  - {n}" for n in names))
            else:
                print("Unknown option.")
        except (ValueError, FileNotFoundError, OSError) as exc:
            print(f"Error: {exc}")
        except (EOFError, KeyboardInterrupt):
            print("\nExiting.")
            return 0


if __name__ == "__main__":
    sys.exit(main())
