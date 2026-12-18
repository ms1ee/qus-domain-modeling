"""Interactive command-line interface.

Run from the task root with:  python -m src.store_forecasting_tool.cli.main
"""
from __future__ import annotations

import math
import sys
from typing import Any, Dict, List, Optional, Sequence

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.csv_import import TEMPLATE_PATH, extract_key_metrics, import_projects_from_csv
from ..core.project_models import Project, parse_categories, parse_number
from ..core.project_storage import PROJECTS_DIR, list_projects, load_project, save_project
from ..core.validation import BENCHMARKS, KNOWN_BUSINESS_CIRCLE_TYPES, check_value, validate_project
from .report_generator import EVALUATION_DIR, generate_md_report

MENU = """
==== Satellite Store Business Planning and Forecasting ====
 1) Create a new project
 2) Load a project
 3) Save the current project
 4) List saved projects
 5) Import projects from CSV (template: src/data/template.csv)
 6) Edit parameters of the current project
 7) Run forecast and cost analysis
 8) Export feasibility report (Markdown)
 0) Exit
"""

EDITABLE_FIELDS = (
    ("categories", None, "Category composition"),
    ("avg_item_price", "avg_item_price", "Average list price"),
    ("daily_customers", "daily_customers", "Daily passing customers"),
    ("conversion_rate", "conversion_rate", "In-store conversion rate"),
    ("ingredient_cost_ratio", "ingredient_cost_ratio", "Ingredient cost ratio"),
    ("packaging_cost_ratio", "packaging_cost_ratio", "Packaging cost ratio"),
    ("monthly_rent", "monthly_rent", "Monthly rent"),
    ("monthly_labor_cost", "monthly_labor_cost", "Monthly labor cost"),
    ("monthly_marketing_cost", "monthly_marketing_cost", "Monthly marketing cost"),
    ("commission_rate", "commission_rate", "Platform commission rate"),
    ("platform_fee_rate", "platform_fee_rate", "Platform service fee rate"),
    ("initial_investment", "initial_investment", "Initial investment"),
    ("platform_subsidy_rate", "platform_subsidy_rate", "Platform subsidy rate"),
    ("price_elasticity_coefficient", "price_elasticity_coefficient", "Price elasticity coefficient"),
    ("category_influence_factor", "category_influence_factor", "Category influence factor"),
)


def _ask(prompt: str, default: Optional[str] = None) -> str:
    suffix = f" [{default}]" if default not in (None, "") else ""
    raw = input(f"{prompt}{suffix}: ").strip()
    if raw == "" and default is not None:
        return str(default)
    return raw


def _ask_nonempty(prompt: str, default: Optional[str] = None) -> str:
    while True:
        value = _ask(prompt, default)
        if value:
            return value
        print("  A value is required.")


def _ask_number(prompt: str, default: Optional[float] = None, metric: Optional[str] = None) -> float:
    while True:
        raw = _ask(prompt, None if default is None else f"{default:g}")
        try:
            value = parse_number(raw, prompt)
        except ValueError as exc:
            print(f"  {exc}. Please try again.")
            continue
        if metric is not None:
            message = check_value(metric, value)
            if message:
                print(f"  {message}. Please try again.")
                continue
        return value


def _ask_categories(default_text: str = "Main:0.6;Drink:0.25;Dessert:0.15") -> Dict[str, float]:
    while True:
        raw = _ask("Category proportions (name:ratio;name:ratio)", default_text)
        try:
            categories = parse_categories(raw)
        except ValueError as exc:
            print(f"  {exc}. Please try again.")
            continue
        total = sum(categories.values())
        if abs(total - 1.0) > 0.01:
            print(f"  Warning: proportions sum to {total:.2f}; they should sum to 1.00.")
        return categories


def _print_issues(project: Project) -> None:
    issues = validate_project(project)
    if not issues:
        print("  Validation passed with no warnings.")
        return
    print("  Validation messages:")
    for issue in issues:
        print(f"   - {issue}")


def create_project_interactively() -> Project:
    """Collect all store parameters from the user, with benchmark defaults and range checks."""
    print("=== New project ===")
    name = _ask_nonempty("Project (store) name")
    city = _ask("City", "")
    area = _ask("Region / area", "")
    print("  Known business district types: " + ", ".join(t.title() for t in KNOWN_BUSINESS_CIRCLE_TYPES))
    circle_type = _ask("Business district type", "Other")
    longitude = _ask_number("Longitude", 0.0, "longitude")
    latitude = _ask_number("Latitude", 0.0, "latitude")
    categories = _ask_categories()
    avg_price = _ask_number("Average item price", BENCHMARKS["avg_item_price"], "avg_item_price")
    daily_customers = _ask_number("Daily passing customers", BENCHMARKS["daily_customers"], "daily_customers")
    conversion = _ask_number("In-store conversion rate (e.g. 0.3 or 30%)", BENCHMARKS["conversion_rate"],
                             "conversion_rate")
    ingredient = _ask_number("Ingredient cost ratio", BENCHMARKS["ingredient_cost_ratio"],
                             "ingredient_cost_ratio")
    packaging = _ask_number("Packaging cost ratio", BENCHMARKS["packaging_cost_ratio"], "packaging_cost_ratio")
    rent = _ask_number("Monthly rent", BENCHMARKS["monthly_rent"], "monthly_rent")
    labor = _ask_number("Monthly labor cost", BENCHMARKS["monthly_labor_cost"], "monthly_labor_cost")
    marketing = _ask_number("Monthly marketing cost", BENCHMARKS["monthly_marketing_cost"],
                            "monthly_marketing_cost")
    commission = _ask_number("Platform commission rate", BENCHMARKS["commission_rate"], "commission_rate")
    platform_fee = _ask_number("Platform service fee rate", BENCHMARKS["platform_fee_rate"], "platform_fee_rate")
    investment = _ask_number("Initial investment", BENCHMARKS["initial_investment"], "initial_investment")

    project = Project(
        name=name,
        city=city,
        area=area,
        business_circle_type=circle_type,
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
    )
    _print_issues(project)
    return project


def print_summary(project: Project, prediction: Dict[str, Any], results: Dict[str, Any]) -> None:
    """Print key performance indicators, sensitivity ranking and suggestions."""
    payback = results["payback_period_months"]
    payback_text = "never pays back" if math.isinf(payback) else f"{payback:.1f} months"
    print(f"\n=== Results for {project.name} ===")
    print(f"Average daily order volume : {results['predicted_daily_orders']:.1f}")
    print(f"Customer unit price        : {results['avg_item_price']:.2f}")
    print(f"Gross profit margin        : {results['gross_profit_margin'] * 100:.1f}%")
    print(f"Monthly net profit         : {results['net_profit']:,.0f}")
    print(f"Payback period             : {payback_text}")
    be = results["break_even_daily_orders"]
    print(f"Break-even daily orders    : {'never' if math.isinf(be) else f'{be:.1f}'}")
    print("\nVolume curves (daily orders):")
    for period_type, volumes in prediction["volume_curves"].items():
        print(f"  {period_type:<8}: " + ", ".join(f"{v:.1f}" for v in volumes))
    print("\nSensitivity ranking (net profit swing for ±10% change):")
    for rank, (label, value) in enumerate(results["sensitivity_analysis"], start=1):
        print(f"  {rank:>2}. {label:<32} {value:,.0f}")
    print("\nImprovement suggestions:")
    for index, suggestion in enumerate(results["suggestions"], start=1):
        print(f"  {index}. {suggestion}")


def run_analysis(project: Project) -> Dict[str, Any]:
    prediction = predict_daily_orders(project)
    results = analyze_costs_and_profits(project, prediction)
    results.update(perform_sensitivity_analysis(project, results))
    print_summary(project, prediction, results)
    return results


def _choose_saved_project() -> Optional[Project]:
    files = list_projects()
    if not files:
        print(f"No saved projects found in {PROJECTS_DIR}")
        return None
    for index, path in enumerate(files, start=1):
        print(f"  {index}. {path.stem}")
    choice = _ask("Enter a number or project name")
    if choice.isdigit() and 1 <= int(choice) <= len(files):
        return load_project(files[int(choice) - 1])
    return load_project(choice)


def _edit_parameters(project: Project) -> None:
    while True:
        print("\nEditable parameters:")
        for index, (attr, _, label) in enumerate(EDITABLE_FIELDS, start=1):
            value = getattr(project, attr)
            shown = value if attr != "categories" else "; ".join(f"{k}:{v:g}" for k, v in value.items())
            print(f"  {index:>2}. {label:<32} {shown}")
        choice = _ask("Select a parameter to change (Enter to finish)", "")
        if choice == "":
            return
        if not choice.isdigit() or not (1 <= int(choice) <= len(EDITABLE_FIELDS)):
            print("  Invalid selection.")
            continue
        attr, metric, label = EDITABLE_FIELDS[int(choice) - 1]
        if attr == "categories":
            project.categories = _ask_categories("; ".join(f"{k}:{v:g}" for k, v in project.categories.items()))
        else:
            value = _ask_number(f"New value for {label}", float(getattr(project, attr)), metric)
            setattr(project, attr, value)
        print("  Updated.")


def _import_csv(current: Optional[Project]) -> Optional[Project]:
    path = _ask("CSV file path", str(TEMPLATE_PATH))
    projects = import_projects_from_csv(path, TEMPLATE_PATH)
    print(f"\nImported {len(projects)} store(s). Key metrics:")
    for project in projects:
        metrics = extract_key_metrics(project)
        payback = metrics["payback_period_months"]
        payback_text = "never" if math.isinf(payback) else f"{payback:.1f}"
        print(f"  - {project.name}: daily orders {metrics['average_daily_orders']:.1f}, "
              f"unit price {metrics['customer_unit_price']:.2f}, "
              f"gross margin {metrics['gross_profit_margin'] * 100:.1f}%, "
              f"net profit {metrics['net_profit']:,.0f}, payback {payback_text} months")
    if _ask("Save imported projects to src/data/projects? (y/n)", "y").lower().startswith("y"):
        for project in projects:
            saved = save_project(project)
            print(f"  Saved {saved}")
    return projects[0]


def main(argv: Optional[Sequence[str]] = None) -> int:
    current: Optional[Project] = None
    last_results: Optional[Dict[str, Any]] = None

    while True:
        print(MENU)
        print(f"Current project: {current.name if current else '(none)'}")
        try:
            choice = _ask("Select an option", "")
            if choice == "0":
                print("Goodbye.")
                return 0
            if choice == "1":
                current = create_project_interactively()
                last_results = None
                saved = save_project(current)
                print(f"Project saved to {saved}")
            elif choice == "2":
                loaded = _choose_saved_project()
                if loaded is not None:
                    current = loaded
                    last_results = None
                    print(f"Loaded project {current.name}")
            elif choice == "3":
                if current is None:
                    print("No project is loaded.")
                else:
                    print(f"Saved to {save_project(current)}")
            elif choice == "4":
                files = list_projects()
                print("\n".join(f"  {path.name}" for path in files) or "  (no saved projects)")
            elif choice == "5":
                imported = _import_csv(current)
                if imported is not None:
                    current = imported
                    last_results = None
            elif choice == "6":
                if current is None:
                    print("No project is loaded.")
                else:
                    _edit_parameters(current)
                    last_results = None
                    print_issues = validate_project(current)
                    for issue in print_issues:
                        print(f"   - {issue}")
            elif choice == "7":
                if current is None:
                    print("No project is loaded.")
                else:
                    last_results = run_analysis(current)
            elif choice == "8":
                if current is None:
                    print("No project is loaded.")
                else:
                    if last_results is None:
                        last_results = analyze_costs_and_profits(current, predict_daily_orders(current))
                    md_path = generate_md_report(current, last_results)
                    print(f"Feasibility report written to {md_path}")
                    print(f"Charts are stored in {EVALUATION_DIR}")
            else:
                print("Unknown option.")
        except (ValueError, FileNotFoundError, KeyError, OSError) as exc:
            print(f"Error: {exc}")
        except (EOFError, KeyboardInterrupt):
            print("\nExiting.")
            return 0


if __name__ == "__main__":
    sys.exit(main())
