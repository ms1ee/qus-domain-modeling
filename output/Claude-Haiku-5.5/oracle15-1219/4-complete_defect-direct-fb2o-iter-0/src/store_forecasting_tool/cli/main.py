"""Interactive command-line interface."""

from __future__ import annotations

import math
from typing import Optional, Tuple

from ..analysis.config import get_settings, reset_settings
from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.csv_importer import TEMPLATE_PATH, import_projects_from_csv, parse_category_text
from ..core.project_models import RATIO_FIELDS, Project
from ..core.project_storage import list_projects, load_project, save_project
from ..core.validators import NUMERIC_RANGES, check_range, validate_project
from .report_generator import EVALUATION_DIR, generate_md_report

MENU = """
========== Satellite Store Planning & Forecasting ==========
 1. Create a new project
 2. Load a project (JSON)
 3. Save current project (JSON)
 4. Import projects from CSV (default: src/data/template.csv)
 5. Adjust model parameters
 6. Run analysis and show KPIs
 7. Export feasibility report (Markdown)
 8. List saved projects
 0. Exit
"""


def _ask(prompt: str, default: Optional[str] = None) -> str:
    suffix = f" [{default}]" if default not in (None, "") else ""
    value = input(f"{prompt}{suffix}: ").strip()
    if not value and default is not None:
        return default
    return value


def _ask_number(prompt: str, field: str, default: Optional[float] = None) -> float:
    default_text = None if default is None else f"{default:g}"
    while True:
        raw = _ask(prompt, default_text)
        try:
            if raw.endswith("%"):
                value = float(raw[:-1].replace(",", "")) / 100.0
            else:
                value = float(raw.replace(",", ""))
        except ValueError:
            print("  Please enter a number.")
            continue
        if field in RATIO_FIELDS and value > 1.0 and value <= 100.0:
            value = value / 100.0
            print(f"  Interpreted as {value:.1%}.")
        problem = check_range(field, value)
        if problem:
            print(f"  {problem}. Please try again.")
            continue
        return value


def _ask_categories(default: str = "staple:0.5,side:0.3,drink:0.2") -> dict:
    while True:
        raw = _ask("Category composition (name:ratio, comma separated)", default)
        try:
            cats = parse_category_text(raw)
        except ValueError as exc:
            print(f"  {exc}")
            continue
        if cats:
            return cats
        print("  At least one category is required.")


def create_project_interactively() -> Project:
    """Collect all project parameters from the user."""
    print("\n-- New project --")
    name = _ask("Project name")
    while not name:
        name = _ask("Project name (required)")
    city = _ask("City", "")
    area = _ask("Region / area", "")
    btype = _ask(
        "Business district type (commercial/office/residential/tourist/university/transit hub/community)",
        "commercial",
    )
    longitude = _ask_number("Longitude", "longitude", 0.0)
    latitude = _ask_number("Latitude", "latitude", 0.0)
    categories = _ask_categories()
    avg_item_price = _ask_number("Average item price (CNY)", "avg_item_price", 35.0)
    daily_customers = _ask_number("Daily passing customers (exposure base)", "daily_customers", 2000.0)
    conversion_rate = _ask_number("Order conversion rate (0-1 or %)", "conversion_rate", 0.6)
    ingredient = _ask_number("Ingredient cost ratio (e.g. 33%)", "ingredient_cost_ratio", 0.33)
    packaging = _ask_number("Packaging cost ratio (e.g. 4%)", "packaging_cost_ratio", 0.04)
    rent = _ask_number("Monthly rent", "monthly_rent", 15000.0)
    labor = _ask_number("Monthly core labor cost", "monthly_labor_cost", 30000.0)
    marketing = _ask_number("Monthly marketing cost", "monthly_marketing_cost", 3000.0)
    commission = _ask_number("Commission rate (e.g. 15%)", "commission_rate", 0.0)
    platform_fee = _ask_number("Platform fee rate (e.g. 2%)", "platform_fee_rate", 0.0)
    investment = _ask_number("Initial investment", "initial_investment", 300000.0)

    return Project(
        name=name,
        city=city,
        area=area,
        business_circle_type=btype,
        longitude=longitude,
        latitude=latitude,
        categories=categories,
        avg_item_price=avg_item_price,
        daily_customers=daily_customers,
        conversion_rate=conversion_rate,
        ingredient_cost_ratio=ingredient,
        packaging_cost_ratio=packaging,
        monthly_rent=rent,
        monthly_labor_cost=labor,
        monthly_marketing_cost=marketing,
        commission_rate=commission,
        platform_fee_rate=platform_fee,
        initial_investment=investment,
    )


def review_project(project: Project) -> bool:
    """Print validation results. Return True if the project should be kept."""
    errors, warnings = validate_project(project)
    for msg in errors:
        print(f"  ERROR: {msg}")
    for msg in warnings:
        print(f"  WARNING: {msg}")
    if errors:
        return input("Keep this project despite errors? [y/N]: ").strip().lower() == "y"
    if not warnings:
        print("  Validation passed with no warnings.")
    return True


def run_analysis(project: Project) -> dict:
    """Run forecasting, cost analysis and sensitivity analysis."""
    prediction = predict_daily_orders(project)
    analysis = analyze_costs_and_profits(project, prediction)
    analysis.update(perform_sensitivity_analysis(project, analysis))
    return analysis


def _fmt_money(v: float) -> str:
    return f"{v:,.2f}" if math.isfinite(v) else "N/A"


def print_kpis(project: Project, a: dict) -> None:
    """Print key performance indicators to the console."""
    payback = a["payback_period_months"]
    payback_text = f"{payback:.1f} months" if math.isfinite(payback) else "never (under current assumptions)"
    be = a["break_even_daily_orders"]
    be_text = f"{be:.1f} orders/day" if math.isfinite(be) else "not reachable"
    print(f"\n----- KPIs for '{project.name}' -----")
    print(f"  Average daily orders      : {a['predicted_daily_orders']:.1f}")
    print(f"  Customer unit price       : {a['avg_item_price']:.2f}")
    print(f"  Gross profit margin       : {a['gross_profit_margin']:.1%}")
    print(f"  Monthly net profit        : {_fmt_money(a['net_profit'])}")
    print(f"  Payback period            : {payback_text}")
    print(f"  Break-even daily orders   : {be_text}")
    print("  Sensitivity ranking (10% change -> monthly net profit change):")
    for i, (name, delta) in enumerate(a["sensitivity_analysis"], 1):
        print(f"    {i}. {name:<24} {delta:,.2f}")
    print("  Suggestions:")
    for s in a["suggestions"]:
        print(f"    - {s}")


def adjust_parameters() -> None:
    """Adjust subsidy rate, price elasticity and category influence factor."""
    settings = get_settings()
    print("\n-- Model parameters (press Enter to keep current value) --")
    print(f"  Current: subsidy={settings.subsidy_rate:.1%}, elasticity={settings.price_elasticity}, "
          f"category influence={settings.category_influence}")
    while True:
        raw = _ask("Platform subsidy rate (0-30%)", f"{settings.subsidy_rate:.4f}")
        try:
            value = float(raw[:-1]) / 100.0 if raw.endswith("%") else float(raw)
            if 0.0 <= value <= 0.30:
                settings.subsidy_rate = value
                break
        except ValueError:
            pass
        print("  Enter a value between 0 and 0.30 (or a percentage such as 5%).")
    while True:
        try:
            value = float(_ask("Price elasticity coefficient (0-5)", f"{settings.price_elasticity}"))
            if 0.0 <= value <= 5.0:
                settings.price_elasticity = value
                break
        except ValueError:
            pass
        print("  Enter a number between 0 and 5.")
    while True:
        try:
            value = float(_ask("Category influence factor (0.5-2.0)", f"{settings.category_influence}"))
            if 0.5 <= value <= 2.0:
                settings.category_influence = value
                break
        except ValueError:
            pass
        print("  Enter a number between 0.5 and 2.0.")
    print("  Parameters updated.")


def _choose_saved_project() -> Optional[str]:
    names = list_projects()
    if not names:
        print("  No saved projects found.")
        return None
    print("  Saved projects: " + ", ".join(names))
    return _ask("Project name").strip() or None


def main(argv: Optional[list] = None) -> int:
    """Run the interactive CLI loop. Returns a process exit code."""
    current: Optional[Project] = None
    last_analysis: Optional[dict] = None
    print(MENU)
    while True:
        try:
            choice = input("Select an option: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return 0

        try:
            if choice == "1":
                project = create_project_interactively()
                if review_project(project):
                    current, last_analysis = project, None
                    print(f"Project '{project.name}' is now the current project.")
            elif choice == "2":
                name = _choose_saved_project()
                if name:
                    current = load_project(name)
                    last_analysis = None
                    print(f"Loaded project '{current.name}'.")
            elif choice == "3":
                if current is None:
                    print("No current project to save.")
                else:
                    print(f"Saved to {save_project(current)}")
            elif choice == "4":
                path_text = _ask("CSV path", str(TEMPLATE_PATH))
                projects = import_projects_from_csv(path_text)
                print(f"Imported {len(projects)} project(s).")
                for p in projects:
                    errors, warnings = validate_project(p)
                    print(f"  - {p.name}: {len(errors)} error(s), {len(warnings)} warning(s)")
                    for msg in errors:
                        print(f"      ERROR: {msg}")
                for p in projects:
                    save_project(p)
                if projects:
                    current, last_analysis = projects[0], None
                    print(f"Saved imported projects; current project is '{current.name}'.")
            elif choice == "5":
                adjust_parameters()
                last_analysis = None
            elif choice == "6":
                if current is None:
                    print("No current project. Create, load or import one first.")
                else:
                    last_analysis = run_analysis(current)
                    print_kpis(current, last_analysis)
            elif choice == "7":
                if current is None:
                    print("No current project.")
                else:
                    if last_analysis is None:
                        last_analysis = run_analysis(current)
                    path = generate_md_report(current, last_analysis)
                    print(f"Report written to {path}")
                    print(f"Chart written to {EVALUATION_DIR / (current.name + '_break_even_chart.png')}")
            elif choice == "8":
                names = list_projects()
                print("Saved projects: " + (", ".join(names) if names else "(none)"))
            elif choice == "0":
                return 0
            else:
                print("Unknown option.")
        except (FileNotFoundError, ValueError, KeyError) as exc:
            print(f"Error: {exc}")
    # unreachable
    return 0  # pragma: no cover


__all__ = ["main", "create_project_interactively", "run_analysis", "print_kpis", "reset_settings"]
