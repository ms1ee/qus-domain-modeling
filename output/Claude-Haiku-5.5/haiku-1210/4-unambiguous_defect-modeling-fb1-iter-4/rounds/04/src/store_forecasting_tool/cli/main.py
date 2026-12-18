"""Interactive command-line interface for the store planning tool."""
from __future__ import annotations

import math
from pathlib import Path
from typing import Dict, Optional

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.csv_importer import TEMPLATE_PATH, import_projects_from_csv
from ..core.project_io import PROJECTS_DIR, list_project_files, load_project, save_project
from ..core.project_models import Project
from ..core.validation import VALIDATION_RULES, ValidationRule, validate_project
from .report_generator import generate_md_report

ADJUSTABLE_PARAMETERS = (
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

MENU = """
==== Satellite Store Business Planning & Forecasting ====
 1. Create new project
 2. Load project from data/projects
 3. Save current project
 4. Import projects from CSV (template: src/data/template.csv)
 5. Adjust key parameters
 6. Run forecast, cost and break-even analysis
 7. Export feasibility report (Markdown)
 8. Validate current project
 0. Exit
"""


def _rule_for(name: str) -> Optional[ValidationRule]:
    for rule in VALIDATION_RULES:
        if rule.parameter_name == name:
            return rule
    return None


def _ask(prompt: str, default: Optional[str] = None) -> str:
    suffix = f" [{default}]" if default not in (None, "") else ""
    answer = input(f"{prompt}{suffix}: ").strip()
    if not answer and default is not None:
        return str(default)
    return answer


def _ask_float(prompt: str, default: Optional[float] = None,
               low: Optional[float] = None, high: Optional[float] = None) -> float:
    while True:
        raw = _ask(prompt, None if default is None else f"{default:g}")
        try:
            value = float(raw.replace(",", ""))
        except ValueError:
            print("Please enter a number.")
            continue
        if low is not None and value < low:
            print(f"Value must be at least {low:g}.")
            continue
        if high is not None and value > high:
            print(f"Value must be at most {high:g}.")
            continue
        return value


def _ask_categories() -> Dict[str, float]:
    print("Enter category proportions as name:ratio pairs separated by commas, e.g. Staples:0.5,Drinks:0.2")
    raw = _ask("Category composition (blank for none)", "")
    categories: Dict[str, float] = {}
    for part in raw.split(","):
        part = part.strip()
        if not part:
            continue
        if ":" not in part:
            print(f"Ignoring invalid entry '{part}'.")
            continue
        name, ratio = part.split(":", 1)
        try:
            categories[name.strip()] = float(ratio.strip())
        except ValueError:
            print(f"Ignoring invalid ratio in '{part}'.")
    return categories


def create_project_interactive() -> Optional[Project]:
    """Prompt the user for all project inputs and build a Project."""
    print("=== Create new project ===")
    try:
        name = _ask("Project / store name")
        while not name:
            name = _ask("Project / store name (required)")
        city = _ask("City", "")
        area = _ask("Region / area", "")
        business_type = _ask(
            "Business district type (e.g. Commercial Core, Office, Residential, University, "
            "Transport Hub, Tourist)", "Commercial Core")
        longitude = _ask_float("Longitude", 116.4, -180, 180)
        latitude = _ask_float("Latitude", 39.9, -90, 90)
        categories = _ask_categories()
        avg_item_price = _ask_float("Average item price (CNY)", 35.0, 0.01)
        daily_customers = _ask_float("Daily exposure traffic (passing customers)", 800.0, 0)
        conversion_rate = _ask_float("In-store conversion rate (0-1)", 0.25, 0, 1)
        ingredient_ratio = _ask_float("Ingredient cost ratio (0-1 of item price)", 0.30, 0, 1)
        packaging_ratio = _ask_float("Packaging cost ratio (0-1 of item price)", 0.05, 0, 1)
        rent = _ask_float("Monthly rent (CNY)", 15000.0, 0)
        labor = _ask_float("Monthly core personnel cost (CNY)", 25000.0, 0)
        marketing = _ask_float("Monthly promotional expenses (CNY)", 3000.0, 0)
        commission = _ask_float("Platform commission rate (0-1)", 0.05, 0, 1)
        platform_fee = _ask_float("Platform fee rate (0-1)", 0.03, 0, 1)
        investment = _ask_float("Initial investment (CNY)", 500000.0, 0)
        return Project(
            name=name,
            city=city,
            area=area,
            business_circle_type=business_type,
            longitude=longitude,
            latitude=latitude,
            categories=categories,
            avg_item_price=avg_item_price,
            daily_customers=daily_customers,
            conversion_rate=conversion_rate,
            ingredient_cost_ratio=ingredient_ratio,
            packaging_cost_ratio=packaging_ratio,
            monthly_rent=rent,
            monthly_labor_cost=labor,
            monthly_marketing_cost=marketing,
            commission_rate=commission,
            platform_fee_rate=platform_fee,
            initial_investment=investment,
        )
    except ValueError as exc:
        print(f"Could not create project: {exc}")
        return None


def _print_validation(project: Project) -> bool:
    errors, warnings = validate_project(project)
    for msg in errors:
        print(f"[ERROR] {msg}")
    for msg in warnings:
        print(f"[WARN]  {msg}")
    if not errors and not warnings:
        print("Validation passed: no errors or warnings.")
    return not errors


def _format_payback(value: float) -> str:
    return "never (no payback)" if math.isinf(value) else f"{value:.1f} months"


def show_analysis(project: Project) -> dict:
    """Run the forecasting and analysis pipeline and print the KPIs."""
    prediction = predict_daily_orders(project)
    results = analyze_costs_and_profits(project, prediction)
    sensitivity = perform_sensitivity_analysis(project, results)
    full = {**results, **sensitivity}

    print("\n--- Key performance indicators ---")
    print(f"Average daily order volume : {results['predicted_daily_orders']:.1f} orders/day")
    print(f"Customer unit price        : {results['customer_unit_price']:.2f} CNY")
    print(f"Gross profit margin        : {results['gross_profit_margin']:.1%}")
    print(f"Net profit (monthly)       : {results['net_profit']:,.2f} CNY")
    print(f"Net profit margin          : {results['net_profit_margin']:.1%}")
    print(f"Payback period             : {_format_payback(results['payback_period_months'])}")
    be_orders = results["break_even_orders_per_day"]
    be_text = "N/A" if math.isinf(be_orders) else f"{be_orders:.1f} orders/day"
    print(f"Break-even volume          : {be_text}")

    print("\n--- Sensitivity ranking (10% increase in factor -> net profit change) ---")
    for label, impact in sensitivity["sensitivity_analysis"]:
        print(f"  {label:<42} {impact:+8.2f}%")

    print("\n--- Improvement suggestions ---")
    for index, text in enumerate(sensitivity["suggestions"], start=1):
        print(f"  {index}. {text}")
    return full


def _choose_index(count: int, prompt: str) -> Optional[int]:
    if count == 0:
        return None
    value = _ask_float(prompt, 1, 1, count)
    return int(value) - 1


def main(argv: Optional[list] = None) -> int:
    """Run the interactive menu loop. Returns the process exit code."""
    current: Optional[Project] = None
    last_analysis: Optional[dict] = None
    adjust_options = {str(i + 1): name for i, name in enumerate(ADJUSTABLE_PARAMETERS)}

    try:
        while True:
            print(MENU)
            if current is not None:
                print(f"Current project: {current.name} ({current.city} {current.area})")
            choice = _ask("Select an option", "0")

            if choice == "1":
                project = create_project_interactive()
                if project is not None:
                    ok = _print_validation(project)
                    if ok or _ask("Keep this project despite errors? (y/n)", "n").lower().startswith("y"):
                        current = project
                        last_analysis = None
                        print("Project created.")

            elif choice == "2":
                files = list_project_files()
                if not files:
                    print(f"No project files found in {PROJECTS_DIR}.")
                    continue
                for i, path in enumerate(files, start=1):
                    print(f"  {i}. {path.name}")
                index = _choose_index(len(files), "Choose project number")
                if index is not None:
                    current = load_project(files[index])
                    last_analysis = None
                    print(f"Loaded {current.name}.")

            elif choice == "3":
                if current is None:
                    print("No project to save.")
                else:
                    path = save_project(current)
                    print(f"Saved to {path}")

            elif choice == "4":
                csv_path = _ask("CSV file path", str(TEMPLATE_PATH))
                try:
                    projects, errors = import_projects_from_csv(Path(csv_path))
                except (OSError, ValueError) as exc:
                    print(f"Import failed: {exc}")
                    continue
                print(f"Imported {len(projects)} project(s).")
                for msg in errors:
                    print(f"[SKIPPED] {msg}")
                if projects:
                    for i, project in enumerate(projects, start=1):
                        print(f"  {i}. {project.name}")
                    index = _choose_index(len(projects), "Choose project to work on")
                    if index is not None:
                        current = projects[index]
                        last_analysis = None
                    if _ask("Save all imported projects to data/projects? (y/n)", "n").lower().startswith("y"):
                        for project in projects:
                            save_project(project)
                        print("Imported projects saved.")

            elif choice == "5":
                if current is None:
                    print("Create or load a project first.")
                    continue
                for key, name in adjust_options.items():
                    print(f"  {key}. {name} (current: {getattr(current, name):g})")
                selected = _ask("Choose parameter number", "")
                if selected not in adjust_options:
                    print("Unknown parameter.")
                    continue
                attr = adjust_options[selected]
                rule = _rule_for(attr)
                low = rule.min_value if rule else None
                high = rule.max_value if rule else None
                value = _ask_float(f"New value for {attr}", getattr(current, attr), low, high)
                setattr(current, attr, value)
                current.touch()
                last_analysis = None
                print(f"{attr} updated to {value:g}.")

            elif choice == "6":
                if current is None:
                    print("Create or load a project first.")
                    continue
                last_analysis = show_analysis(current)

            elif choice == "7":
                if current is None:
                    print("Create or load a project first.")
                    continue
                analysis = last_analysis if last_analysis is not None else show_analysis(current)
                md_path = generate_md_report(current, analysis)
                print(f"Feasibility report written to {md_path}")

            elif choice == "8":
                if current is None:
                    print("Create or load a project first.")
                    continue
                _print_validation(current)

            elif choice == "0":
                print("Goodbye.")
                return 0
            else:
                print("Unknown option.")
    except (EOFError, KeyboardInterrupt):
        print("\nExiting.")
        return 0
