"""Interactive command-line interface for the store forecasting tool."""

from __future__ import annotations

import sys
from dataclasses import dataclass
from typing import Optional

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import (
    DEFAULT_CATEGORY_FACTOR,
    DEFAULT_PRICE_ELASTICITY,
    DEFAULT_SUBSIDY_RATE,
    predict_with_parameters,
)
from ..core.csv_importer import import_projects_from_csv, parse_categories_text
from ..core.project_io import TEMPLATE_PATH, list_projects, load_project, save_project
from ..core.project_models import Project
from ..core.validators import BENCHMARKS, check_consistency, validate_project
from .report_generator import EVALUATION_DIR, generate_md_report

MENU = """
==== Satellite Store Business Planning & Forecasting ====
1. Create new project
2. Import projects from CSV
3. Load project
4. Save current project
5. Adjust model parameters (subsidy, elasticity, category factor)
6. Run forecast and cost analysis
7. Export feasibility report (Markdown)
8. List saved projects
0. Exit
"""


@dataclass
class Session:
    project: Optional[Project] = None
    subsidy_rate: float = DEFAULT_SUBSIDY_RATE
    price_elasticity: float = DEFAULT_PRICE_ELASTICITY
    category_factor: float = DEFAULT_CATEGORY_FACTOR
    results: Optional[dict] = None


def _ask(prompt: str, default: Optional[str] = None) -> str:
    suffix = f" [{default}]" if default not in (None, "") else ""
    raw = input(f"{prompt}{suffix}: ").strip()
    if not raw and default is not None:
        return str(default)
    return raw


def _ask_float(prompt: str, default: Optional[float] = None) -> float:
    while True:
        raw = _ask(prompt, None if default is None else str(default))
        try:
            return float(raw)
        except ValueError:
            print("Please enter a numeric value.")


def _ask_yes_no(prompt: str, default: bool = False) -> bool:
    hint = "Y/n" if default else "y/N"
    raw = input(f"{prompt} ({hint}): ").strip().lower()
    if not raw:
        return default
    return raw in ("y", "yes")


def _ask_categories() -> dict[str, float]:
    while True:
        raw = _ask("Categories (name:share, comma separated, e.g. Rice:60,Noodles:40)")
        try:
            categories = parse_categories_text(raw.replace(",", ";"), 0)
        except ValueError as exc:
            print(exc)
            continue
        if not categories:
            print("At least one category is required.")
            continue
        total = sum(categories.values())
        if total > 1.5 or any(v > 1.0 for v in categories.values()):
            categories = {k: v / 100.0 for k, v in categories.items()}
        return categories


def _print_benchmarks() -> None:
    print("Industry benchmarks:")
    for key in ("ingredient_cost_ratio", "packaging_cost_ratio", "conversion_rate",
                "commission_rate", "platform_fee_rate"):
        low, high = BENCHMARKS[key]
        print(f"  {key}: {low * 100:.0f}% - {high * 100:.0f}%")
    print(f"  payback period: <= {BENCHMARKS['payback_months'][1]:.0f} months")


def create_project_interactive() -> Project:
    """Prompt the user for all project parameters until they pass validation."""
    _print_benchmarks()
    while True:
        name = _ask("Project name")
        if not name:
            print("Project name is required.")
            continue
        city = _ask("City")
        area = _ask("Region / area")
        business_type = _ask("Business district type", "core commercial")
        longitude = _ask_float("Longitude")
        latitude = _ask_float("Latitude")
        categories = _ask_categories()
        avg_price = _ask_float("Average item price (CNY)")
        daily_customers = _ask_float("Daily customer flow (persons)")
        conversion_rate = _ask_float("Order conversion rate (0-1)", 0.35)
        ingredient_ratio = _ask_float("Ingredient cost ratio (0-1)", 0.32)
        packaging_ratio = _ask_float("Packaging cost ratio (0-1)", 0.05)
        monthly_rent = _ask_float("Monthly rent (CNY)")
        monthly_labor = _ask_float("Monthly core labor cost (CNY)")
        monthly_marketing = _ask_float("Monthly marketing cost (CNY)", 0.0)
        commission_rate = _ask_float("Platform commission rate (0-1)", 0.18)
        platform_fee_rate = _ask_float("Platform fee rate (0-1)", 0.03)
        initial_investment = _ask_float("Initial investment (CNY)")

        project = Project(
            name=name,
            city=city,
            area=area,
            business_circle_type=business_type,
            longitude=longitude,
            latitude=latitude,
            categories=categories,
            avg_item_price=avg_price,
            daily_customers=daily_customers,
            conversion_rate=conversion_rate,
            ingredient_cost_ratio=ingredient_ratio,
            packaging_cost_ratio=packaging_ratio,
            monthly_rent=monthly_rent,
            monthly_labor_cost=monthly_labor,
            monthly_marketing_cost=monthly_marketing,
            commission_rate=commission_rate,
            platform_fee_rate=platform_fee_rate,
            initial_investment=initial_investment,
        )

        errors = validate_project(project)
        if errors:
            print("Input validation failed:")
            for message in errors:
                print(f"  - {message}")
            print("Please re-enter the parameters.")
            continue

        warnings = check_consistency(project)
        if warnings:
            print("Consistency prompts:")
            for message in warnings:
                print(f"  * {message}")
        return project


def print_kpis(project: Project, prediction: dict, results: dict) -> None:
    """Display the key performance indicators."""
    print()
    print(f"---- KPIs for {project.name} ----")
    print(f"Average daily orders      : {results['predicted_daily_orders']:.1f}")
    print(f"Customer unit price (CNY) : {results['avg_item_price']:.2f}")
    print(f"Gross profit margin       : {results['gross_profit_margin']:.2f}%")
    print(f"Monthly net profit (CNY)  : {results['net_profit']:,.2f}")
    payback = results["payback_period_months"]
    payback_text = "never pays back" if payback == float("inf") else f"{payback:.1f} months"
    print(f"Payback period            : {payback_text}")
    be = results["break_even_daily_orders"]
    be_text = "not reachable" if be == float("inf") else f"{be:.1f} orders/day"
    print(f"Break-even orders         : {be_text}")
    print("Period order volumes      : " + ", ".join(
        f"{k}={v:.1f}" for k, v in prediction["period_order_volumes"].items()))
    print("Sensitivity ranking (net profit impact of +10%):")
    for rank, (factor, impact) in enumerate(results.get("sensitivity_analysis", []), start=1):
        print(f"  {rank}. {factor}: {impact:+,.2f}")
    print("Suggestions:")
    for suggestion in results.get("suggestions", []):
        print(f"  - {suggestion}")
    print()


def run_analysis(session: Session) -> None:
    """Run forecasting, cost analysis and sensitivity analysis on the current project."""
    project = _require_project(session)
    prediction = predict_with_parameters(
        project,
        subsidy_rate=session.subsidy_rate,
        price_elasticity=session.price_elasticity,
        category_factor=session.category_factor,
    )
    results = analyze_costs_and_profits(project, prediction)
    results.update(perform_sensitivity_analysis(project, results))
    session.results = results
    print_kpis(project, prediction, results)


def _require_project(session: Session) -> Project:
    if session.project is None:
        raise ValueError("No project is loaded. Create, import or load a project first.")
    return session.project


def handle_create(session: Session) -> None:
    session.project = create_project_interactive()
    session.results = None
    print(f"Project '{session.project.name}' created (not yet saved).")
    if _ask_yes_no("Save the project now?", True):
        path = save_project(session.project)
        print(f"Saved to {path}")


def handle_import(session: Session) -> None:
    path = _ask("CSV file path", str(TEMPLATE_PATH))
    projects = import_projects_from_csv(path)
    print(f"Imported {len(projects)} record(s).")
    valid: list[Project] = []
    for project in projects:
        errors = validate_project(project)
        if errors:
            print(f"[{project.name}] rejected:")
            for message in errors:
                print(f"  - {message}")
            continue
        for message in check_consistency(project):
            print(f"[{project.name}] {message}")
        valid.append(project)
    if not valid:
        print("No valid records were imported.")
        return
    session.project = valid[0]
    session.results = None
    if _ask_yes_no(f"Save {len(valid)} valid project(s) to the projects directory?", True):
        for project in valid:
            print(f"Saved to {save_project(project)}")


def handle_load(session: Session) -> None:
    names = list_projects()
    if not names:
        print("No saved projects found.")
        return
    print("Saved projects: " + ", ".join(names))
    name = _ask("Project name to load")
    session.project = load_project(name)
    session.results = None
    print(f"Loaded project '{session.project.name}'.")


def handle_save(session: Session) -> None:
    project = _require_project(session)
    print(f"Saved to {save_project(project)}")


def handle_adjust(session: Session) -> None:
    print("Press Enter to keep the current value.")
    session.subsidy_rate = _ask_float("Platform subsidy rate (0-0.9)", session.subsidy_rate)
    if not (0.0 <= session.subsidy_rate < 1.0):
        raise ValueError("Platform subsidy rate must be within [0, 1).")
    session.price_elasticity = _ask_float("Price elasticity coefficient", session.price_elasticity)
    if session.price_elasticity < 0:
        raise ValueError("Price elasticity must be non-negative.")
    session.category_factor = _ask_float("Category influence factor", session.category_factor)
    if session.category_factor < 0:
        raise ValueError("Category influence factor must be non-negative.")
    print("Model parameters updated.")


def handle_export(session: Session) -> None:
    project = _require_project(session)
    if session.results is None:
        run_analysis(session)
    path = generate_md_report(project, session.results)
    print(f"Feasibility report written to {path}")
    print(f"Break-even chart written to {EVALUATION_DIR / (project.name + '_break_even_chart.png')}")


def handle_list() -> None:
    names = list_projects()
    if not names:
        print("No saved projects found.")
    for name in names:
        print(f"- {name}")


def main(argv: Optional[list[str]] = None) -> int:
    """Run the interactive command-line loop. Returns an exit code."""
    session = Session()
    actions = {
        "1": lambda: handle_create(session),
        "2": lambda: handle_import(session),
        "3": lambda: handle_load(session),
        "4": lambda: handle_save(session),
        "5": lambda: handle_adjust(session),
        "6": lambda: run_analysis(session),
        "7": lambda: handle_export(session),
        "8": handle_list,
    }
    while True:
        print(MENU)
        try:
            choice = input("Select an option: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if choice == "0":
            print("Goodbye.")
            break
        action = actions.get(choice)
        if action is None:
            print("Unknown option, please try again.")
            continue
        try:
            action()
        except (ValueError, FileNotFoundError, OSError) as exc:
            print(f"Error: {exc}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
