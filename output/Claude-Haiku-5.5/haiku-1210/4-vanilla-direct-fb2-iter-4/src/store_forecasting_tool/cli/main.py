"""Interactive command-line interface for the store planning tool."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Dict, Optional

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.constants import LOCATION_EXPOSURE_FACTORS
from ..core.csv_importer import import_projects_from_csv
from ..core.project_models import (
    PROJECTS_DIR,
    Project,
    list_project_names,
    load_project,
    save_project,
)
from ..core.validation import validate_project
from .report_generator import EVALUATION_DIR, generate_md_report

TEMPLATE_PATH = Path(__file__).resolve().parents[2] / "data" / "template.csv"

MENU = """
==== Satellite Store Business Planning & Forecasting ====
1. Create new project
2. Load project
3. Save current project
4. Import projects from CSV
5. Adjust operational variables
6. Run analysis (KPIs, break-even, sensitivity)
7. Export Markdown feasibility report
8. List saved projects
0. Exit
"""


def _ask(prompt: str, default: str = "") -> str:
    suffix = f" [{default}]" if default else ""
    value = input(f"{prompt}{suffix}: ").strip()
    return value or default


def _parse_number(text: str) -> float:
    text = text.strip().replace(",", "")
    if text.endswith("%"):
        return float(text[:-1]) / 100.0
    return float(text)


def _ask_number(prompt: str, default: float) -> float:
    while True:
        raw = _ask(prompt, f"{default:g}")
        try:
            return _parse_number(raw)
        except ValueError:
            print("Please enter a numeric value (percentages such as 5% are accepted).")


def _ask_categories(default: Dict[str, float]) -> Dict[str, float]:
    default_text = ",".join(f"{k}:{v:g}" for k, v in default.items())
    while True:
        raw = _ask("Category ratios (name:ratio, comma separated)", default_text)
        try:
            categories: Dict[str, float] = {}
            for part in raw.split(","):
                name, value = part.split(":", 1)
                categories[name.strip()] = _parse_number(value)
            if categories:
                return categories
        except ValueError:
            pass
        print("Invalid format. Example: main:0.45,side:0.25,drink:0.2,dessert:0.1")


def _ask_circle_type(default: str) -> str:
    options = ", ".join(LOCATION_EXPOSURE_FACTORS)
    while True:
        value = _ask(f"Business district type ({options})", default)
        if value:
            return value


def create_project_interactive(existing: Optional[Project] = None) -> Project:
    """Prompt the user for all project parameters."""
    base = existing or Project(
        name="New Store", city="Shanghai", area="Pudong",
        business_circle_type="core commercial",
        longitude=121.5, latitude=31.2,
        categories={"main": 0.45, "side": 0.25, "drink": 0.20, "dessert": 0.10},
        avg_item_price=32.0, daily_customers=800.0, conversion_rate=0.35,
        ingredient_cost_ratio=0.32, packaging_cost_ratio=0.05,
        monthly_rent=30000.0, monthly_labor_cost=45000.0,
        monthly_marketing_cost=8000.0, commission_rate=0.15,
        platform_fee_rate=0.05, initial_investment=500000.0,
    )
    print("\nEnter project parameters (press Enter to accept the default).")
    return Project(
        name=_ask("Store / project name", base.name),
        city=_ask("City", base.city),
        area=_ask("Region (area)", base.area),
        business_circle_type=_ask_circle_type(base.business_circle_type),
        longitude=_ask_number("Longitude", base.longitude),
        latitude=_ask_number("Latitude", base.latitude),
        categories=_ask_categories(base.categories),
        avg_item_price=_ask_number("Average item price", base.avg_item_price),
        daily_customers=_ask_number("Daily passenger traffic (customers)", base.daily_customers),
        conversion_rate=_ask_number("In-store conversion rate", base.conversion_rate),
        ingredient_cost_ratio=_ask_number("Ingredient cost ratio", base.ingredient_cost_ratio),
        packaging_cost_ratio=_ask_number("Packaging cost ratio", base.packaging_cost_ratio),
        monthly_rent=_ask_number("Monthly rent", base.monthly_rent),
        monthly_labor_cost=_ask_number("Monthly labor cost", base.monthly_labor_cost),
        monthly_marketing_cost=_ask_number("Monthly marketing cost", base.monthly_marketing_cost),
        commission_rate=_ask_number("Platform commission rate", base.commission_rate),
        platform_fee_rate=_ask_number("Platform fee rate", base.platform_fee_rate),
        initial_investment=_ask_number("Initial investment", base.initial_investment),
        platform_subsidy_rate=base.platform_subsidy_rate,
        price_elasticity=base.price_elasticity,
        category_influence_factor=base.category_influence_factor,
    )


def _report_validation(project: Project) -> bool:
    errors, warnings = validate_project(project)
    for message in errors:
        print(f"  [ERROR] {message}")
    for message in warnings:
        print(f"  [WARNING] {message}")
    if not errors and not warnings:
        print("  Validation passed with no warnings.")
    return not errors


def _run_analysis(project: Project) -> Dict:
    prediction = predict_daily_orders(project)
    results = analyze_costs_and_profits(project, prediction)
    results.update(perform_sensitivity_analysis(project, results))
    return results


def _fmt_payback(value: float) -> str:
    return f"{value:.1f} months" if math.isfinite(value) else "Never recovered"


def _print_results(project: Project, results: Dict) -> None:
    print(f"\n---- Results for '{project.name}' ----")
    print(f"Average daily orders      : {results['predicted_daily_orders']:.1f}")
    print(f"Customer unit price       : {results['avg_item_price']:,.2f}")
    print(f"Gross profit margin       : {results['gross_profit_margin']:.1%}")
    print(f"Monthly net profit        : {results['net_profit']:,.2f}")
    print(f"Payback period            : {_fmt_payback(results['payback_period_months'])}")
    be = results["break_even_daily_orders"]
    print(f"Break-even orders/day     : {be:.1f}" if math.isfinite(be)
          else "Break-even orders/day     : not reachable")
    print("\nSensitivity ranking (impact on monthly net profit of +10% change):")
    for rank, (factor, impact) in enumerate(results["sensitivity_analysis"], start=1):
        print(f"  {rank}. {factor:<25} {impact:>14,.2f}")
    print("\nOptimization suggestions:")
    for idx, suggestion in enumerate(results["suggestions"], start=1):
        print(f"  {idx}. {suggestion}")


def _print_import_summary(project: Project) -> None:
    results = _run_analysis(project)
    print(f"  {project.name}: orders/day={results['predicted_daily_orders']:.1f}, "
          f"monthly net profit={results['net_profit']:,.2f}, "
          f"payback={_fmt_payback(results['payback_period_months'])}")


def _adjust_variables(project: Project) -> Project:
    print("\nAdjust operational variables (press Enter to keep current value):")
    subsidy = _ask_number("Platform subsidy rate", project.platform_subsidy_rate)
    elasticity = _ask_number("Price elasticity coefficient", project.price_elasticity)
    influence = _ask_number("Category influence factor", project.category_influence_factor)
    return project.with_changes(platform_subsidy_rate=subsidy,
                                price_elasticity=elasticity,
                                category_influence_factor=influence)


def main() -> None:
    """Run the interactive command-line loop."""
    current: Optional[Project] = None
    while True:
        print(MENU)
        choice = _ask("Select an option", "0")
        try:
            if choice == "1":
                project = create_project_interactive()
                print("\nValidation:")
                while not _report_validation(project):
                    retry = _ask("Errors found. Re-enter the parameters? (y/n)", "y")
                    if retry.lower() != "y":
                        break
                    project = create_project_interactive(project)
                    print("\nValidation:")
                current = project
                print(f"Project '{current.name}' is now active (not yet saved).")

            elif choice == "2":
                names = list_project_names()
                if names:
                    print("Saved projects: " + ", ".join(names))
                target = _ask("Project name or JSON path")
                if not target:
                    continue
                current = load_project(target)
                print(f"Loaded project '{current.name}'.")
                _report_validation(current)

            elif choice == "3":
                if current is None:
                    print("No active project.")
                    continue
                path = save_project(current)
                print(f"Saved to {path}")

            elif choice == "4":
                csv_path = _ask("CSV file path", str(TEMPLATE_PATH))
                projects, errors = import_projects_from_csv(csv_path)
                for message in errors:
                    print(f"  [IMPORT ERROR] {message}")
                print(f"Imported {len(projects)} project(s). Key metrics:")
                saved = []
                for project in projects:
                    _print_import_summary(project)
                    saved.append(save_project(project))
                if projects:
                    current = projects[0]
                    print(f"Saved to {PROJECTS_DIR}; first imported project is now active.")

            elif choice == "5":
                if current is None:
                    print("No active project.")
                    continue
                current = _adjust_variables(current)
                _report_validation(current)

            elif choice == "6":
                if current is None:
                    print("No active project.")
                    continue
                _report_validation(current)
                results = _run_analysis(current)
                _print_results(current, results)

            elif choice == "7":
                if current is None:
                    print("No active project.")
                    continue
                results = _run_analysis(current)
                report = generate_md_report(current, results)
                print(f"Report written to {report}")
                print(f"Charts directory: {EVALUATION_DIR}")

            elif choice == "8":
                names = list_project_names()
                print("Saved projects:" if names else "No saved projects.")
                for name in names:
                    print(f"  - {name}")

            elif choice == "0":
                print("Goodbye.")
                break
            else:
                print("Unknown option.")
        except (ValueError, FileNotFoundError, OSError) as exc:
            print(f"Error: {exc}")


if __name__ == "__main__":
    main()
