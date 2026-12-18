"""Interactive command-line interface for the store forecasting tool."""

from __future__ import annotations

import math
from typing import Any, Dict, Optional, Tuple

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.csv_importer import TEMPLATE_PATH, import_projects_from_csv, summarize_key_metrics
from ..core.project_models import ADJUSTABLE_PARAMETERS, Project, parse_categories
from ..core.project_store import list_project_names, load_project, save_project
from ..core.validators import validate_project
from .report_generator import EVALUATION_DIR, generate_md_report

MENU = """
==== Satellite Store Business Planning and Forecasting ====
 1. Create a new project
 2. Load a saved project
 3. Save the current project
 4. List saved projects
 5. Import projects from CSV
 6. Adjust key parameters
 7. Show validation and benchmark check
 8. Run forecast and cost analysis
 9. Export feasibility report (Markdown)
 0. Exit
"""

PARAMETER_HELP = {
    "platform_subsidy_rate": "Platform subsidy rate (default 0.05)",
    "price_elasticity": "Price elasticity coefficient (default 1.5)",
    "category_influence": "Category influence factor (default 1.0)",
    "operating_days": "Operating days per month (default 30)",
}


def _ask(prompt: str, default: Any = None) -> str:
    suffix = f" [{default}]" if default not in (None, "") else ""
    raw = input(f"{prompt}{suffix}: ").strip()
    if raw:
        return raw
    return "" if default is None else str(default)


def _ask_float(prompt: str, default: Optional[float] = None) -> float:
    while True:
        raw = _ask(prompt, default)
        try:
            return float(raw)
        except ValueError:
            print("  Please enter a valid number.")


def _ask_yes_no(prompt: str, default: str = "n") -> bool:
    return _ask(f"{prompt} (y/n)", default).lower().startswith("y")


def _ask_categories(default: Optional[str] = None) -> Dict[str, float]:
    while True:
        raw = _ask("Category proportions, e.g. staple:0.5,drink:0.3,snack:0.2", default)
        try:
            return parse_categories(raw)
        except ValueError as exc:
            print(f"  {exc}")


def _print_validation(project: Project) -> bool:
    errors, warnings = validate_project(project)
    if errors:
        print("Validation errors:")
        for item in errors:
            print(f"  - {item}")
    if warnings:
        print("Consistency and benchmark prompts:")
        for item in warnings:
            print(f"  - {item}")
    if not errors and not warnings:
        print("Validation passed with no warnings.")
    return not errors


def _create_project() -> Optional[Project]:
    print("\n-- Create a new project --")
    try:
        name = _ask("Project name (no / \\ : * ? \" < > |)")
        city = _ask("City")
        area = _ask("Region / area")
        business_circle_type = _ask(
            "Business district type (commercial/office/residential/university/tourist/transport_hub/mixed)",
            "commercial",
        )
        longitude = _ask_float("Longitude", 116.4)
        latitude = _ask_float("Latitude", 39.9)
        categories = _ask_categories("staple:0.5,drink:0.3,snack:0.2")
        avg_item_price = _ask_float("Average item price (currency units)", 35.0)
        daily_customers = _ask_float("Daily exposed customers in trade area", 1500)
        conversion_rate = _ask_float("In-store conversion rate (0-1)", 0.15)
        ingredient_cost_ratio = _ask_float("Ingredient cost ratio (0-1)", 0.32)
        packaging_cost_ratio = _ask_float("Packaging cost ratio (0-1)", 0.04)
        monthly_rent = _ask_float("Monthly rent", 15000)
        monthly_labor_cost = _ask_float("Monthly labor cost", 30000)
        monthly_marketing_cost = _ask_float("Monthly marketing cost", 3000)
        commission_rate = _ask_float("Platform commission rate (0-1)", 0.10)
        platform_fee_rate = _ask_float("Platform service fee rate (0-1)", 0.03)
        initial_investment = _ask_float("Initial investment", 300000)
    except (EOFError, KeyboardInterrupt):
        raise
    project = Project(
        name=name,
        city=city,
        area=area,
        business_circle_type=business_circle_type,
        longitude=longitude,
        latitude=latitude,
        categories=categories,
        avg_item_price=avg_item_price,
        daily_customers=daily_customers,
        conversion_rate=conversion_rate,
        ingredient_cost_ratio=ingredient_cost_ratio,
        packaging_cost_ratio=packaging_cost_ratio,
        monthly_rent=monthly_rent,
        monthly_labor_cost=monthly_labor_cost,
        monthly_marketing_cost=monthly_marketing_cost,
        commission_rate=commission_rate,
        platform_fee_rate=platform_fee_rate,
        initial_investment=initial_investment,
    )
    if not _print_validation(project):
        print("Project not created. Please correct the inputs and try again.")
        return None
    if _ask_yes_no("Save this project now?", "y"):
        path = save_project(project)
        print(f"Saved to {path}")
    return project


def _load_project_flow() -> Optional[Project]:
    names = list_project_names()
    if not names:
        print("No saved projects found.")
        return None
    print("Saved projects:")
    for index, name in enumerate(names, start=1):
        print(f"  {index}. {name}")
    choice = _ask("Enter project name or number")
    if choice.isdigit() and 1 <= int(choice) <= len(names):
        choice = names[int(choice) - 1]
    try:
        project = load_project(choice)
    except (FileNotFoundError, ValueError) as exc:
        print(f"Could not load project: {exc}")
        return None
    print(f"Loaded project '{project.name}'.")
    return project


def _adjust_parameters(project: Project) -> None:
    print("\n-- Adjust key parameters --")
    for index, key in enumerate(ADJUSTABLE_PARAMETERS, start=1):
        print(f"  {index}. {PARAMETER_HELP[key]}  current: {getattr(project, key)}")
    print("  5. Category proportions")
    print("  6. Category influence factor (see item 3)")
    choice = _ask("Select item to change (blank to cancel)")
    if not choice:
        return
    try:
        if choice == "5":
            project.categories = _ask_categories(
                ",".join(f"{k}:{v}" for k, v in project.categories.items())
            )
        elif choice.isdigit() and 1 <= int(choice) <= len(ADJUSTABLE_PARAMETERS):
            key = ADJUSTABLE_PARAMETERS[int(choice) - 1]
            project.set_parameter(key, _ask_float(f"New value for {key}", getattr(project, key)))
        else:
            print("Unknown selection.")
            return
    except ValueError as exc:
        print(f"Invalid value: {exc}")
        return
    _print_validation(project)


def _run_analysis(project: Project) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    prediction = predict_daily_orders(project)
    results = analyze_costs_and_profits(project, prediction)
    results.update(perform_sensitivity_analysis(project, results))
    return prediction, results


def _show_analysis(project: Project) -> Dict[str, Any]:
    prediction, results = _run_analysis(project)
    print(f"\n-- Results for '{project.name}' --")
    print(f"Average daily order volume : {results['predicted_daily_orders']:.1f}")
    print(f"Customer unit price        : {results['customer_unit_price']:.2f}")
    print(f"Gross profit margin        : {results['gross_profit_margin']:.1%}")
    print(f"Monthly net profit         : {results['net_profit']:,.2f}")
    payback = results["payback_period_months"]
    payback_text = f"{payback:.1f} months" if math.isfinite(payback) else "never (net profit <= 0)"
    print(f"Payback period             : {payback_text}")
    be = results["break_even_orders_per_day"]
    be_text = f"{be:.1f} orders/day" if math.isfinite(be) else "not reachable"
    print(f"Break-even volume          : {be_text}")

    print("\nOrder volume curves (factor vs. average day):")
    for period, factor in prediction["period_factors"].items():
        print(f"  {period:<8}: {factor:.3f}  ({prediction['period_daily_orders'][period]:.1f} orders/day)")

    print("\nSensitivity ranking (impact on monthly net profit for +/-10%):")
    for rank, (name, value) in enumerate(results["sensitivity_analysis"], start=1):
        print(f"  {rank}. {name:<24} {value:,.2f}")

    print("\nImprovement suggestions:")
    for index, suggestion in enumerate(results["suggestions"], start=1):
        print(f"  {index}. {suggestion}")
    return results


def _import_flow() -> Optional[Project]:
    path = _ask("CSV file path", str(TEMPLATE_PATH))
    try:
        projects = import_projects_from_csv(path)
    except (FileNotFoundError, ValueError) as exc:
        print(f"Import failed: {exc}")
        return None
    if not projects:
        print("No project rows found in the CSV file.")
        return None
    print(f"Imported {len(projects)} project(s):")
    for project in projects:
        metrics = summarize_key_metrics(project)
        print(
            f"  - {metrics['name']}: price={metrics['avg_item_price']}, "
            f"exposure={metrics['daily_customers']}, conversion={metrics['conversion_rate']}, "
            f"investment={metrics['initial_investment']}"
        )

    saved_first: Optional[Project] = None
    if _ask_yes_no("Validate and save all imported projects?", "y"):
        for project in projects:
            errors, _ = validate_project(project)
            if errors:
                print(f"  Skipped '{project.name}': {'; '.join(errors)}")
                continue
            save_project(project)
            print(f"  Saved '{project.name}'")
            if saved_first is None:
                saved_first = project
    if saved_first is None and projects:
        if _ask_yes_no("Use the first imported project as the current project?", "y"):
            return projects[0]
    return saved_first


def main() -> int:
    """Run the interactive command-line loop. Returns the process exit code."""
    current: Optional[Project] = None
    try:
        while True:
            print(MENU)
            if current is not None:
                print(f"Current project: {current.name}")
            choice = _ask("Select an option")
            try:
                if choice == "1":
                    created = _create_project()
                    if created is not None:
                        current = created
                elif choice == "2":
                    loaded = _load_project_flow()
                    if loaded is not None:
                        current = loaded
                elif choice == "3":
                    if current is None:
                        print("No current project to save.")
                    else:
                        print(f"Saved to {save_project(current)}")
                elif choice == "4":
                    names = list_project_names()
                    print("Saved projects: " + (", ".join(names) if names else "(none)"))
                elif choice == "5":
                    imported = _import_flow()
                    if imported is not None:
                        current = imported
                elif choice == "6":
                    if current is None:
                        print("Load or create a project first.")
                    else:
                        _adjust_parameters(current)
                elif choice == "7":
                    if current is None:
                        print("Load or create a project first.")
                    else:
                        _print_validation(current)
                elif choice == "8":
                    if current is None:
                        print("Load or create a project first.")
                    else:
                        _show_analysis(current)
                elif choice == "9":
                    if current is None:
                        print("Load or create a project first.")
                    else:
                        results = _run_analysis(current)[1]
                        report = generate_md_report(current, results)
                        print(f"Report written to {report}")
                        print(f"Charts written to {EVALUATION_DIR}")
                elif choice == "0":
                    print("Goodbye.")
                    return 0
                else:
                    print("Unknown option, please try again.")
            except (ValueError, KeyError, FileNotFoundError, OSError) as exc:
                print(f"Error: {exc}")
    except (EOFError, KeyboardInterrupt):
        print("\nExiting.")
        return 0
