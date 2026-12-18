"""Interactive command-line interface."""

from __future__ import annotations

import math
from typing import Dict, List, Optional

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.csv_importer import import_projects_from_csv
from ..core.project_io import TEMPLATE_PATH, list_project_files, load_project, save_project
from ..core.project_models import Project
from ..core.validation import VALIDATION_RULES, check_parameter, validate_project
from .report_generator import EVALUATION_DIR, generate_md_report

MENU = """
==== Satellite Store Business Planning & Forecasting ====
1. Create new project
2. Load project (JSON)
3. Save current project
4. Import projects from CSV (template: src/data/template.csv)
5. Edit parameters / simulation settings
6. Run forecast and profit analysis
7. Export Markdown feasibility report
8. Show current project
0. Exit
"""

EDITABLE_FIELDS = (
    "daily_customers",
    "conversion_rate",
    "avg_item_price",
    "subsidy_rate",
    "price_elasticity",
    "category_influence_factor",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "monthly_rent",
    "monthly_labor_cost",
    "monthly_marketing_cost",
    "commission_rate",
    "platform_fee_rate",
    "initial_investment",
)


# ---------------------------------------------------------------- input helpers
def _ask(prompt: str, default: Optional[str] = None) -> str:
    suffix = f" [{default}]" if default not in (None, "") else ""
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


def _ask_number(label: str, field_name: str, default: Optional[float] = None) -> float:
    default_text = None if default is None else f"{default:g}"
    while True:
        raw = _ask(label, default_text)
        try:
            value = float(raw)
        except ValueError:
            print("  Please enter a number.")
            continue
        error = check_parameter(field_name, value)
        if error:
            print(f"  {error}")
            continue
        return value


def _ask_categories(default: Optional[Dict[str, float]] = None) -> Dict[str, float]:
    print("Enter category proportions as name:ratio pairs, e.g. main:0.5,drink:0.3,snack:0.2")
    default_text = None
    if default:
        default_text = ",".join(f"{k}:{v:g}" for k, v in default.items())
    while True:
        raw = _ask("Categories", default_text)
        categories: Dict[str, float] = {}
        try:
            for pair in [p.strip() for p in raw.split(",") if p.strip()]:
                if ":" not in pair:
                    raise ValueError(f"'{pair}' is not in name:ratio form")
                name, value = pair.split(":", 1)
                categories[name.strip()] = float(value)
        except ValueError as exc:
            print(f"  {exc}")
            continue
        if not categories:
            print("  At least one category is required.")
            continue
        total = sum(categories.values())
        if abs(total - 1.0) > 0.01:
            print(f"  Proportions must sum to 1 (current sum {total:.3f}).")
            continue
        return categories


# ---------------------------------------------------------------- display helpers
def _print_validation(project: Project) -> bool:
    errors, warnings = validate_project(project)
    for message in errors:
        print(f"  [ERROR] {message}")
    for message in warnings:
        print(f"  [WARNING] {message}")
    if not errors and not warnings:
        print("  Validation passed with no warnings.")
    return not errors


def _print_project(project: Project) -> None:
    print(f"\nProject: {project.name}")
    print(f"  City / region / district : {project.city} / {project.area} / {project.business_circle_type}")
    print(f"  Location (lat, lon)      : {project.latitude}, {project.longitude}")
    print(f"  Categories               : {', '.join(f'{k} {v:.0%}' for k, v in project.categories.items())}")
    print(f"  Avg item price           : {project.avg_item_price:.2f} CNY")
    print(f"  Daily customers          : {project.daily_customers:.0f}")
    print(f"  Conversion rate          : {project.conversion_rate:.2%}")
    print(f"  Subsidy rate / elasticity: {project.subsidy_rate:.2%} / {project.price_elasticity:.2f}")
    print(f"  Category influence factor: {project.category_influence_factor:.2f}")
    print(f"  Initial investment       : {project.initial_investment:,.2f} CNY")


def _format_payback(months: float) -> str:
    if not math.isfinite(months):
        return "never (no payback at current volume)"
    return f"{months:.1f} months"


def _print_results(prediction: dict, results: dict) -> None:
    print("\n--- Order volume forecast ---")
    print(f"  Exposure                : {prediction['exposure']:.1f}")
    print(f"  In-store conversion     : {prediction['in_store_conversion_rate']:.2%}")
    print(f"  Order conversion        : {prediction['order_conversion_rate']:.2%}")
    print(f"  Average daily orders    : {prediction['average_daily_orders']:.1f}")
    print("  Fluctuation curves (orders/day):")
    for period, values in prediction["period_daily_orders"].items():
        print(f"    {period:<8}: {values}")
    print("\n--- Key performance indicators ---")
    print(f"  Average daily orders    : {results['predicted_daily_orders']:.1f}")
    print(f"  Customer unit price     : {results['avg_item_price']:.2f} CNY (after subsidy)")
    print(f"  Gross profit margin     : {results['gross_profit_margin']:.1%}")
    print(f"  Net profit (monthly)    : {results['net_profit']:,.2f} CNY")
    print(f"  Payback period          : {_format_payback(results['payback_period_months'])}")
    be = results["break_even_orders"]
    be_text = f"{be:.1f} orders/day" if math.isfinite(be) else "not reachable"
    print(f"  Break-even volume       : {be_text}")
    print(f"  Margin of safety        : {results['margin_of_safety']:.1%}")
    if "sensitivity_analysis" in results:
        print("\n--- Sensitivity ranking (net profit impact of +10% change) ---")
        for rank, (factor, impact) in enumerate(results["sensitivity_analysis"], start=1):
            print(f"  {rank:>2}. {factor:<28} {impact:+.2%}")
    if "suggestions" in results:
        print("\n--- Suggestions ---")
        for index, text in enumerate(results["suggestions"], start=1):
            print(f"  {index}. {text}")


# ---------------------------------------------------------------- actions
def _create_project() -> Project:
    print("\nEnter project parameters (press Enter to accept defaults in brackets).")
    name = _ask_text("Project name")
    city = _ask_text("City")
    area = _ask_text("Region / area")
    business_type = _ask_text("Business district type (e.g. commercial, office, residential, university, tourist)")
    longitude = _ask_number("Longitude", "longitude")
    latitude = _ask_number("Latitude", "latitude")
    categories = _ask_categories()
    avg_price = _ask_number("Average item price (CNY)", "avg_item_price")
    daily_customers = _ask_number("Daily customer exposure", "daily_customers")
    conversion = _ask_number("In-store conversion rate (0-1)", "conversion_rate")
    ingredient = _ask_number("Ingredient cost ratio (0-1)", "ingredient_cost_ratio")
    packaging = _ask_number("Packaging cost ratio (0-1)", "packaging_cost_ratio")
    rent = _ask_number("Monthly rent (CNY)", "monthly_rent")
    labor = _ask_number("Monthly labor cost (CNY)", "monthly_labor_cost")
    marketing = _ask_number("Monthly marketing cost (CNY)", "monthly_marketing_cost")
    commission = _ask_number("Commission rate (0-1)", "commission_rate")
    platform_fee = _ask_number("Platform fee rate (0-1)", "platform_fee_rate")
    investment = _ask_number("Initial investment (CNY)", "initial_investment")
    subsidy = _ask_number("Platform subsidy rate", "subsidy_rate", 0.05)
    elasticity = _ask_number("Price elasticity coefficient", "price_elasticity", 1.5)
    cat_factor = _ask_number("Category influence factor", "category_influence_factor", 1.0)

    return Project(
        name=name,
        city=city,
        area=area,
        business_circle_type=business_type,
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
        subsidy_rate=subsidy,
        price_elasticity=elasticity,
        category_influence_factor=cat_factor,
    )


def _load_project_interactive() -> Optional[Project]:
    files = list_project_files()
    if files:
        print("Saved projects:")
        for index, path in enumerate(files, start=1):
            print(f"  {index}. {path.name}")
    else:
        print("No saved projects found in src/data/projects/.")
    choice = _ask("Enter a number, a project name or a file path (blank to cancel)")
    if not choice:
        return None
    if choice.isdigit() and files and 1 <= int(choice) <= len(files):
        target = str(files[int(choice) - 1])
    else:
        target = choice
    try:
        return load_project(target)
    except (FileNotFoundError, ValueError) as exc:
        print(f"  Could not load project: {exc}")
        return None


def _import_csv_interactive() -> Optional[Project]:
    path = _ask("CSV file path", str(TEMPLATE_PATH))
    projects, record = import_projects_from_csv(path, TEMPLATE_PATH)
    print(f"Import status: {record.status} ({record.imported_count} project(s) imported)")
    for message in record.messages:
        print(f"  - {message}")
    if not projects:
        return None
    for index, project in enumerate(projects, start=1):
        print(f"  {index}. {project.name} ({project.city}, {project.area})")
    choice = _ask("Select project number to work on", "1")
    try:
        selected = projects[int(choice) - 1]
    except (ValueError, IndexError):
        print("  Invalid selection; nothing selected.")
        return None
    return selected


def _edit_parameters(project: Project) -> None:
    options: List[str] = list(EDITABLE_FIELDS) + ["categories"]
    print("\nEditable parameters:")
    for index, field_name in enumerate(options, start=1):
        if field_name == "categories":
            current = ", ".join(f"{k}:{v:g}" for k, v in project.categories.items())
        else:
            current = f"{getattr(project, field_name):g}"
        print(f"  {index:>2}. {field_name:<28} current: {current}")
    choice = _ask("Select parameter number (blank to cancel)")
    if not choice:
        return
    try:
        field_name = options[int(choice) - 1]
    except (ValueError, IndexError):
        print("  Invalid selection.")
        return
    if field_name == "categories":
        project.categories = _ask_categories(project.categories)
    else:
        new_value = _ask_number(f"New value for {field_name}", field_name, getattr(project, field_name))
        setattr(project, field_name, float(new_value))
    project.touch()
    print("  Parameter updated.")


def _run_analysis(project: Project) -> Optional[dict]:
    if not _print_validation(project):
        print("Fix the errors above before running the analysis.")
        return None
    prediction = predict_daily_orders(project)
    results = analyze_costs_and_profits(project, prediction)
    results.update(perform_sensitivity_analysis(project, results))
    _print_results(prediction, results)
    return results


def _export_report(project: Project, results: Optional[dict]) -> None:
    if results is None:
        results = _run_analysis(project)
        if results is None:
            return
    path = generate_md_report(project, results)
    print(f"Feasibility report written to: {path}")
    print(f"Break-even chart saved in: {EVALUATION_DIR}")


# ---------------------------------------------------------------- main loop
def main(argv: Optional[List[str]] = None) -> int:
    """Run the interactive menu. Returns a process exit code."""
    project: Optional[Project] = None
    results: Optional[dict] = None

    while True:
        print(MENU)
        choice = _ask("Select an option", "0")
        try:
            if choice == "1":
                project = _create_project()
                results = None
                print("\nValidation:")
                _print_validation(project)
                saved = _ask("Save project now? (y/n)", "y").lower().startswith("y")
                if saved:
                    print(f"Saved to {save_project(project)}")
            elif choice == "2":
                loaded = _load_project_interactive()
                if loaded:
                    project, results = loaded, None
                    print(f"Loaded project '{project.name}'.")
            elif choice == "3":
                if project is None:
                    print("No project to save.")
                else:
                    print(f"Saved to {save_project(project)}")
            elif choice == "4":
                imported = _import_csv_interactive()
                if imported:
                    project, results = imported, None
                    print(f"Working on imported project '{project.name}'.")
            elif choice == "5":
                if project is None:
                    print("Create or load a project first.")
                else:
                    _edit_parameters(project)
                    results = None
            elif choice == "6":
                if project is None:
                    print("Create or load a project first.")
                else:
                    results = _run_analysis(project)
            elif choice == "7":
                if project is None:
                    print("Create or load a project first.")
                else:
                    _export_report(project, results)
                    results = results if results else None
            elif choice == "8":
                if project is None:
                    print("No project loaded.")
                else:
                    _print_project(project)
            elif choice == "0":
                print("Goodbye.")
                return 0
            else:
                print("Unknown option.")
        except (ValueError, OSError, KeyError, ZeroDivisionError) as exc:
            print(f"Error: {exc}")
