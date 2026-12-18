"""Interactive command-line interface for the store forecasting tool."""
from __future__ import annotations

from dataclasses import replace
from typing import Optional, Tuple

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.csv_import import TEMPLATE_PATH, import_projects_from_csv
from ..core.project_io import list_projects, load_project, save_project
from ..core.project_models import Project
from ..core.validation import (
    BENCHMARKS,
    BUSINESS_CIRCLE_TYPES,
    check_range,
    validate_project,
)
from .report_generator import generate_md_report

MENU = """
==== Satellite Store Business Planning and Forecasting ====
1. Create a new project
2. Load a project
3. Save current project
4. Import projects from CSV
5. Adjust operational variables
6. Run forecast and cost analysis
7. Export Markdown feasibility report
0. Exit
"""


# ---------- input helpers ----------

def _ask(prompt: str, default: Optional[str] = None) -> str:
    suffix = f" [{default}]" if default not in (None, "") else ""
    raw = input(f"{prompt}{suffix}: ").strip()
    if raw == "" and default is not None:
        return str(default)
    return raw


def _ask_float(prompt: str, field_name: str, default: Optional[float] = None) -> float:
    while True:
        raw = _ask(prompt, None if default is None else f"{default:g}")
        try:
            value = float(raw)
        except ValueError:
            print("Please enter a number.")
            continue
        message = check_range(field_name, value)
        if message:
            print(f"Invalid: {message}")
            continue
        return value


def _ask_text(prompt: str, default: Optional[str] = None) -> str:
    while True:
        value = _ask(prompt, default)
        if value:
            return value
        print("This field is required.")


def _ask_circle_type(default: Optional[str]) -> str:
    print("Business district types: " + ", ".join(BUSINESS_CIRCLE_TYPES))
    while True:
        value = _ask("Business district type", default)
        if value.lower() in BUSINESS_CIRCLE_TYPES:
            return value.lower()
        print("Please choose one of the listed types.")


def _parse_categories(raw: str) -> dict:
    categories = {}
    for item in raw.replace(";", ",").split(","):
        if ":" not in item:
            raise ValueError(f"Invalid category entry '{item.strip()}', use name:ratio")
        key, value = item.split(":", 1)
        categories[key.strip()] = float(value.strip())
    if not categories:
        raise ValueError("No categories given")
    return categories


def _ask_categories(default: Optional[dict]) -> dict:
    default_text = ",".join(f"{k}:{v:g}" for k, v in default.items()) if default else None
    print("Enter category ratios as name:ratio pairs separated by commas, e.g. main:0.5,side:0.3,beverage:0.2")
    while True:
        raw = _ask("Category ratios", default_text)
        try:
            categories = _parse_categories(raw)
        except ValueError as exc:
            print(f"Invalid: {exc}")
            continue
        total = sum(categories.values())
        if any(v < 0 or v > 1 for v in categories.values()):
            print("Each ratio must be between 0 and 1.")
            continue
        if abs(total - 1.0) > 0.01:
            print(f"Ratios must sum to 1.0 (current sum {total:.3f}).")
            continue
        return categories


def _print_benchmarks() -> None:
    print("Industry benchmarks:")
    for field_name, (low, high, text) in BENCHMARKS.items():
        print(f"  - {field_name}: {low:g} to {high:g} ({text})")


# ---------- project flows ----------

def _prompt_project(base: Optional[Project]) -> Project:
    def d(attr: str):
        return getattr(base, attr) if base is not None else None

    name = _ask_text("Project name", d("name"))
    city = _ask_text("City", d("city"))
    area = _ask_text("Region / area", d("area"))
    circle = _ask_circle_type(d("business_circle_type"))
    longitude = _ask_float("Longitude", "longitude", d("longitude"))
    latitude = _ask_float("Latitude", "latitude", d("latitude"))
    categories = _ask_categories(d("categories"))
    avg_price = _ask_float("Average item price", "avg_item_price", d("avg_item_price"))
    daily_customers = _ask_float("Daily customer traffic (exposure)", "daily_customers", d("daily_customers"))
    conversion = _ask_float("In-store conversion rate (0-1)", "conversion_rate", d("conversion_rate"))
    ingredient = _ask_float("Ingredient cost ratio (0-1)", "ingredient_cost_ratio", d("ingredient_cost_ratio"))
    packaging = _ask_float("Packaging cost ratio (0-1)", "packaging_cost_ratio", d("packaging_cost_ratio"))
    rent = _ask_float("Monthly rent", "monthly_rent", d("monthly_rent"))
    labor = _ask_float("Monthly labor cost", "monthly_labor_cost", d("monthly_labor_cost"))
    marketing = _ask_float("Monthly marketing cost", "monthly_marketing_cost", d("monthly_marketing_cost"))
    commission = _ask_float("Commission rate (0-1)", "commission_rate", d("commission_rate"))
    platform_fee = _ask_float("Platform fee rate (0-1)", "platform_fee_rate", d("platform_fee_rate"))
    investment = _ask_float("Initial investment", "initial_investment", d("initial_investment"))
    subsidy = _ask_float("Platform subsidy rate (0-1)", "subsidy_rate",
                         d("subsidy_rate") if base is not None else 0.05)
    elasticity = _ask_float("Price elasticity coefficient", "price_elasticity",
                            d("price_elasticity") if base is not None else 1.5)
    influence = _ask_float("Category influence factor", "category_influence",
                           d("category_influence") if base is not None else 1.0)

    return Project(
        name=name,
        city=city,
        area=area,
        business_circle_type=circle,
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
        category_influence=influence,
    )


def create_project_interactive(base: Optional[Project] = None) -> Project:
    """Prompt for all parameters, validate them, and loop until the input is consistent."""
    print("\nPress Enter to keep the default shown in brackets.")
    _print_benchmarks()
    while True:
        project = _prompt_project(base)
        errors, warnings = validate_project(project)
        for message in warnings:
            print(f"Warning: {message}")
        for message in errors:
            print(f"Error: {message}")
        if errors:
            print("Please correct the errors above.")
            base = project
            continue
        if warnings and _ask("Accept these warnings? (y/n)", "y").lower() != "y":
            base = project
            continue
        return project


def adjust_variables(project: Project) -> Project:
    """Adjust subsidy, price elasticity, category influence and categories."""
    print("\nAdjust operational variables (Enter keeps current value).")
    subsidy = _ask_float("Platform subsidy rate (0-1)", "subsidy_rate", project.subsidy_rate)
    elasticity = _ask_float("Price elasticity coefficient", "price_elasticity", project.price_elasticity)
    influence = _ask_float("Category influence factor", "category_influence", project.category_influence)
    categories = project.categories
    if _ask("Change category ratios? (y/n)", "n").lower() == "y":
        categories = _ask_categories(project.categories)
    updated = replace(
        project,
        subsidy_rate=subsidy,
        price_elasticity=elasticity,
        category_influence=influence,
        categories=categories,
    )
    errors, warnings = validate_project(updated)
    for message in warnings:
        print(f"Warning: {message}")
    for message in errors:
        print(f"Error: {message}")
    if errors:
        print("Changes were not applied because of errors.")
        return project
    return updated


# ---------- analysis output ----------

def _run_analysis(project: Project) -> Tuple[dict, dict]:
    prediction = predict_daily_orders(project)
    analysis = analyze_costs_and_profits(project, prediction)
    return prediction, analysis


def _payback_text(value: float) -> str:
    if value == float("inf"):
        return "Never (no payback under current assumptions)"
    return f"{value:.1f} months"


def print_kpis(project: Project, prediction: dict, analysis: dict) -> None:
    print(f"\n--- Key performance indicators: {project.name} ---")
    print(f"Average daily orders          : {analysis['predicted_daily_orders']:.1f}")
    print(f"Customer unit price (subsidy) : {analysis['avg_item_price']:,.2f}")
    print(f"Gross profit margin           : {analysis['gross_profit_margin']:.2%}")
    print(f"Monthly net profit            : {analysis['net_profit']:,.2f}")
    print(f"Payback period                : {_payback_text(analysis['payback_period_months'])}")
    print(f"Break-even daily orders       : {analysis['break_even_daily_orders']:.2f}")

    profile = prediction["weekly_profile"]
    print("\nOrder volume profile:")
    print(f"  Weekday : {profile['weekday']:.1f}")
    print(f"  Weekend : {profile['weekend']:.1f}")
    print(f"  Holiday : {profile['holiday']:.1f}")
    print("  Daily   : " + ", ".join(f"{k} {v:.1f}" for k, v in profile["daily_curve"].items()))


def print_sensitivity(sensitivity: dict) -> None:
    print("\nSensitivity ranking (net profit impact of +10% change):")
    for rank, (name, value) in enumerate(sensitivity["sensitivity_analysis"], start=1):
        print(f"  {rank:2d}. {name:<24} {value:,.2f}")
    print("\nImprovement suggestions:")
    for index, suggestion in enumerate(sensitivity["suggestions"], start=1):
        print(f"  {index}. {suggestion}")


# ---------- menu actions ----------

def import_csv_flow() -> Optional[Project]:
    path = _ask("CSV file path", str(TEMPLATE_PATH))
    projects = import_projects_from_csv(path)
    last: Optional[Project] = None
    for project in projects:
        errors, _ = validate_project(project)
        prediction, analysis = _run_analysis(project)
        print(
            f"- {project.name}: orders/day {analysis['predicted_daily_orders']:.1f}, "
            f"net profit {analysis['net_profit']:,.2f}, "
            f"payback {_payback_text(analysis['payback_period_months'])}"
        )
        if errors:
            print("  Not saved; validation errors: " + "; ".join(errors))
            continue
        save_project(project)
        last = project
    print(f"Imported {len(projects)} project(s).")
    return last


def load_flow() -> Optional[Project]:
    names = list_projects()
    if names:
        print("Saved projects: " + ", ".join(names))
    else:
        print("No saved projects found.")
        return None
    name = _ask_text("Project name to load")
    project = load_project(name)
    print(f"Loaded project '{project.name}'.")
    return project


def main() -> None:
    current: Optional[Project] = None
    while True:
        print(MENU)
        if current is not None:
            print(f"Current project: {current.name}")
        choice = _ask("Select an option", "0")
        try:
            if choice == "1":
                current = create_project_interactive()
                if _ask("Save project now? (y/n)", "y").lower() == "y":
                    path = save_project(current)
                    print(f"Saved to {path}")
            elif choice == "2":
                loaded = load_flow()
                if loaded is not None:
                    current = loaded
            elif choice == "3":
                if current is None:
                    print("No project in memory.")
                else:
                    print(f"Saved to {save_project(current)}")
            elif choice == "4":
                imported = import_csv_flow()
                if imported is not None:
                    current = imported
            elif choice == "5":
                if current is None:
                    print("No project in memory.")
                else:
                    current = adjust_variables(current)
            elif choice == "6":
                if current is None:
                    print("No project in memory.")
                else:
                    prediction, analysis = _run_analysis(current)
                    print_kpis(current, prediction, analysis)
                    sensitivity = perform_sensitivity_analysis(current, analysis)
                    print_sensitivity(sensitivity)
            elif choice == "7":
                if current is None:
                    print("No project in memory.")
                else:
                    _, analysis = _run_analysis(current)
                    analysis.update(perform_sensitivity_analysis(current, analysis))
                    report_path = generate_md_report(current, analysis)
                    print(f"Markdown report written to {report_path}")
            elif choice == "0":
                print("Goodbye.")
                return
            else:
                print("Unknown option.")
        except (ValueError, FileNotFoundError, KeyError) as exc:
            print(f"Error: {exc}")
        except EOFError:
            print("\nInput closed. Exiting.")
            return


if __name__ == "__main__":
    main()
