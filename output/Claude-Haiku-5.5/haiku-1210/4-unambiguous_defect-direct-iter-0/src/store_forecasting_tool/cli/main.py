"""Interactive command-line interface.

Run from the task root with:  python -m src.store_forecasting_tool.cli.main
"""

from __future__ import annotations

import sys
from dataclasses import replace
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.csv_importer import import_projects_from_csv
from ..core.project_models import (
    PROJECTS_DIR,
    TEMPLATE_CSV_PATH,
    Project,
    list_project_files,
    load_project_by_name,
)
from .report_generator import EVALUATION_DIR, FACTOR_LABELS, generate_md_report

MENU = """
==== Satellite Store Business Planning & Forecasting ====
 1. Create a new project
 2. Load a project
 3. Save current project
 4. Import projects from CSV
 5. Run order forecast & cost analysis
 6. Adjust simulation parameters
 7. Export feasibility report (Markdown)
 8. List saved projects
 0. Exit
"""

# (attribute, prompt, default, low, high)
NUMERIC_INPUTS: Tuple[Tuple[str, str, float, float, float], ...] = (
    ("longitude", "Longitude (-180 to 180)", 121.47, -180.0, 180.0),
    ("latitude", "Latitude (-90 to 90)", 31.23, -90.0, 90.0),
    ("avg_item_price", "Average item price", 35.0, 0.01, 10000.0),
    ("daily_customers", "Daily passing customers (exposure base)", 300.0, 0.0, 1_000_000.0),
    ("conversion_rate", "In-store conversion rate (0-1)", 0.20, 0.0, 1.0),
    ("ingredient_cost_ratio", "Ingredient cost ratio (0-0.99)", 0.32, 0.0, 0.99),
    ("packaging_cost_ratio", "Packaging cost ratio (0-0.99)", 0.05, 0.0, 0.99),
    ("monthly_rent", "Monthly rent", 20000.0, 0.0, 1e12),
    ("monthly_labor_cost", "Monthly labor cost", 40000.0, 0.0, 1e12),
    ("monthly_marketing_cost", "Monthly marketing cost", 5000.0, 0.0, 1e12),
    ("commission_rate", "Delivery commission rate (0-0.99)", 0.10, 0.0, 0.99),
    ("platform_fee_rate", "Platform service fee rate (0-0.99)", 0.03, 0.0, 0.99),
    ("initial_investment", "Initial investment", 500000.0, 0.0, 1e12),
)
DEFAULT_CATEGORIES = "Staple:0.5,Snack:0.3,Drink:0.2"


class Session:
    """Holds the current project and the most recent analysis results."""

    def __init__(self) -> None:
        self.project: Optional[Project] = None


# ----------------------------------------------------------------- input helpers
def _input(prompt: str) -> str:
    return input(prompt).strip()


def _ask_text(prompt: str, default: str) -> str:
    raw = _input(f"{prompt} [{default}]: ")
    return raw or default


def _ask_number(prompt: str, default: float, low: float, high: float) -> float:
    while True:
        raw = _input(f"{prompt} [{default:g}]: ")
        if raw == "":
            return float(default)
        try:
            value = float(raw)
        except ValueError:
            print("Please enter a number.")
            continue
        if low <= value <= high:
            return value
        print(f"Value must be within [{low:g}, {high:g}].")


def _ask_yes_no(prompt: str, default: bool) -> bool:
    suffix = "Y/n" if default else "y/N"
    raw = _input(f"{prompt} ({suffix}): ").lower()
    if raw == "":
        return default
    return raw in ("y", "yes")


def _ask_categories(default: str = DEFAULT_CATEGORIES) -> Dict[str, float]:
    while True:
        raw = _input(f"Category composition, e.g. Staple:0.5,Snack:0.3 [{default}]: ") or default
        categories: Dict[str, float] = {}
        valid = True
        for part in raw.split(","):
            if ":" not in part:
                valid = False
                break
            name, value = part.split(":", 1)
            try:
                number = float(value)
            except ValueError:
                valid = False
                break
            if not name.strip() or number < 0:
                valid = False
                break
            categories[name.strip()] = number
        if not valid or not categories:
            print("Invalid format. Use name:ratio pairs separated by commas.")
            continue
        total = sum(categories.values())
        if total <= 0:
            print("Category ratios must sum to a positive value.")
            continue
        if abs(total - 1.0) > 0.01:
            print(f"Ratios sum to {total:.2f}; they will be normalised to 1.00.")
        return {k: v / total for k, v in categories.items()}


def _print_issues(issues: List[str]) -> None:
    if not issues:
        print("Validation passed: no range or consistency issues.")
        return
    print("Validation messages:")
    for item in issues:
        print(f"  - {item}")


def _require_project(session: Session) -> Optional[Project]:
    if session.project is None:
        print("No current project. Create, load or import a project first.")
        return None
    return session.project


# ----------------------------------------------------------------- actions
def create_project_interactive() -> Project:
    print("\n-- Basic information --")
    name = _ask_text("Project name", "New Store")
    city = _ask_text("City", "Shanghai")
    area = _ask_text("Region / district", "Downtown")
    circle = _ask_text(
        "Business district type (CBD, office, university, residential, transport hub, mall, tourist, scenic)",
        "mall",
    )
    print("\n-- Location and operating parameters --")
    values = {attr: _ask_number(prompt, default, low, high)
              for attr, prompt, default, low, high in NUMERIC_INPUTS}
    print("\n-- Category composition --")
    categories = _ask_categories()
    project = Project(
        name=name,
        city=city,
        area=area,
        business_circle_type=circle,
        categories=categories,
        **values,
    )
    _print_issues(project.validate())
    return project


def run_analysis(project: Project) -> Tuple[Dict, Dict, Dict]:
    predictions = predict_daily_orders(project)
    analysis = analyze_costs_and_profits(project, predictions)
    sensitivity = perform_sensitivity_analysis(project, analysis)
    return predictions, analysis, sensitivity


def print_results(project: Project, predictions: Dict, analysis: Dict, sensitivity: Dict) -> None:
    print(f"\n==== Results: {project.name} ====")
    print(f"Average daily orders      : {analysis['predicted_daily_orders']:.1f}")
    print(f"Customer unit price       : {analysis['avg_item_price']:,.2f} (after {predictions['subsidy_rate']:.1%} subsidy)")
    print(f"Gross profit margin       : {analysis['gross_profit_margin']:.2%}")
    print(f"Monthly net profit        : {analysis['net_profit']:,.2f}")
    print(f"Annual net profit         : {analysis['annual_net_profit']:,.2f}")
    payback = analysis["payback_period_months"]
    payback_text = f"{payback:.1f} months" if payback >= 0 else "Not paid back"
    print(f"Payback period            : {payback_text}")
    be = analysis["break_even_daily_orders"]
    be_text = f"{be:.1f} orders/day" if be >= 0 else "not achievable"
    print(f"Break-even daily orders   : {be_text}")
    print("\nOrder fluctuation (daily orders):")
    for key, value in predictions["fluctuation_curve"].items():
        print(f"  {key:<8}: {value:.1f}")
    print("\nSensitivity ranking (net profit change for +10%):")
    for name, change in sensitivity["sensitivity_analysis"][:6]:
        label = FACTOR_LABELS.get(name, name)
        print(f"  {label:<28}: {change:+,.2f}")
    print("\nSuggestions:")
    for i, tip in enumerate(sensitivity["suggestions"], start=1):
        print(f"  {i}. {tip}")


def handle_load(session: Session) -> None:
    files = list_project_files()
    if not files:
        print(f"No saved projects in {PROJECTS_DIR}.")
        return
    for i, path in enumerate(files, start=1):
        print(f"  {i}. {path.stem}")
    choice = _input("Enter number or project name: ")
    try:
        if choice.isdigit() and 1 <= int(choice) <= len(files):
            session.project = Project.load(files[int(choice) - 1])
        else:
            session.project = load_project_by_name(choice)
        print(f"Loaded project '{session.project.name}'.")
        _print_issues(session.project.validate())
    except (OSError, ValueError, KeyError) as exc:
        print(f"Could not load project: {exc}")


def handle_save(session: Session) -> None:
    project = _require_project(session)
    if project is None:
        return
    path = project.save()
    print(f"Project saved to {path}")


def handle_import(session: Session) -> None:
    path_text = _ask_text("CSV path", str(TEMPLATE_CSV_PATH))
    try:
        projects = import_projects_from_csv(path_text)
    except (OSError, ValueError) as exc:
        print(f"Import failed: {exc}")
        return
    print(f"Imported {len(projects)} project(s):")
    for project in projects:
        print(
            f"  - {project.name}: city={project.city}, district={project.area}, "
            f"type={project.business_circle_type}, price={project.avg_item_price:g}, "
            f"customers={project.daily_customers:g}, conversion={project.conversion_rate:.1%}, "
            f"investment={project.initial_investment:,.0f}"
        )
    if _ask_yes_no("Save imported projects to the projects folder?", True):
        for project in projects:
            project.save()
        print(f"Saved {len(projects)} project(s) to {PROJECTS_DIR}")
    session.project = projects[0]
    print(f"Current project set to '{session.project.name}'.")


def handle_analysis(session: Session) -> None:
    project = _require_project(session)
    if project is None:
        return
    predictions, analysis, sensitivity = run_analysis(project)
    print_results(project, predictions, analysis, sensitivity)


def handle_adjust(session: Session) -> None:
    project = _require_project(session)
    if project is None:
        return
    print("\n-- Simulation parameters --")
    subsidy = _ask_number("Platform subsidy rate (0-0.5)", project.platform_subsidy_rate, 0.0, 0.5)
    elasticity = _ask_number("Price elasticity coefficient (0-10)", project.price_elasticity, 0.0, 10.0)
    influence = _ask_number("Category influence factor (0-5)", project.category_influence_factor, 0.0, 5.0)
    if _ask_yes_no("Change category composition too?", False):
        categories = _ask_categories(
            ",".join(f"{k}:{v:.2f}" for k, v in project.normalized_categories().items())
        )
    else:
        categories = project.categories
    session.project = replace(
        project,
        platform_subsidy_rate=subsidy,
        price_elasticity=elasticity,
        category_influence_factor=influence,
        categories=categories,
    )
    _print_issues(session.project.validate())
    print("Simulation parameters updated.")


def handle_export(session: Session) -> None:
    project = _require_project(session)
    if project is None:
        return
    _, analysis, sensitivity = run_analysis(project)
    merged = dict(analysis)
    merged.update(sensitivity)
    report_path = generate_md_report(project, merged)
    print(f"Feasibility report written to {report_path}")
    print(f"Break-even chart written to {EVALUATION_DIR / (project.name.replace(' ', '_') + '_break_even_chart.png')}")


def handle_list() -> None:
    files = list_project_files()
    if not files:
        print(f"No saved projects in {PROJECTS_DIR}.")
        return
    for path in files:
        print(f"  - {path.stem}")


# ----------------------------------------------------------------- main loop
def main(argv: Optional[List[str]] = None) -> int:
    session = Session()
    print(MENU)
    try:
        while True:
            choice = _input("Select an option: ")
            if choice == "0":
                break
            if choice == "1":
                session.project = create_project_interactive()
                print(f"Current project set to '{session.project.name}'.")
            elif choice == "2":
                handle_load(session)
            elif choice == "3":
                handle_save(session)
            elif choice == "4":
                handle_import(session)
            elif choice == "5":
                handle_analysis(session)
            elif choice == "6":
                handle_adjust(session)
            elif choice == "7":
                handle_export(session)
            elif choice == "8":
                handle_list()
            else:
                print("Unknown option.")
            print(MENU)
    except (EOFError, KeyboardInterrupt):
        print("\nExiting.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
