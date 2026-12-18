"""Interactive command-line interface."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.project_io import (
    TEMPLATE_CSV,
    import_projects_from_csv,
    list_projects,
    load_project,
    parse_category_text,
    save_project,
)
from ..core.project_models import (
    DEFAULT_CATEGORY_INFLUENCE,
    DEFAULT_PRICE_ELASTICITY,
    DEFAULT_SUBSIDY_RATE,
    Project,
)
from ..core.validators import BUSINESS_CIRCLE_TYPES, RANGES, validate_project
from .report_generator import EVALUATION_DIR, generate_md_report

MENU = """
========== Satellite Store Business Planning & Forecasting ==========
 1. Create a new project
 2. Load a project (JSON)
 3. Save the current project (JSON)
 4. Import projects from CSV
 5. Show current project and validation
 6. Adjust forecast parameters
 7. Run order forecast and cost/profit analysis
 8. Export Markdown feasibility report
 9. List saved projects
 0. Exit
"""


def _ask(prompt: str, default=None) -> str:
    suffix = f" [{default}]" if default not in (None, "") else ""
    try:
        text = input(f"{prompt}{suffix}: ").strip()
    except EOFError:
        raise SystemExit("\nInput closed. Exiting.")
    if text:
        return text
    return "" if default is None else str(default)


def _ask_number(prompt: str, default, low: float, high: float) -> float:
    while True:
        text = _ask(prompt, default)
        try:
            value = float(text)
        except ValueError:
            print("Please enter a number.")
            continue
        if low <= value <= high:
            return value
        print(f"Value must be between {low} and {high}.")


def _ask_yes_no(prompt: str, default: str = "n") -> bool:
    return _ask(f"{prompt} (y/n)", default).lower().startswith("y")


def _print_messages(errors, warnings) -> None:
    for message in errors:
        print(f"  [ERROR]   {message}")
    for message in warnings:
        print(f"  [WARNING] {message}")
    if not errors and not warnings:
        print("  Validation passed with no warnings.")


def _ask_categories(default: str = "staple:0.5,snack:0.3,beverage:0.2") -> dict:
    while True:
        text = _ask("Category proportions (name:ratio pairs, e.g. staple:0.5,snack:0.3,beverage:0.2)", default)
        categories = parse_category_text(text)
        if categories:
            total = sum(categories.values())
            if abs(total - 1.0) <= 0.02:
                return categories
            print(f"Ratios sum to {total:.2f}; they must sum to 1.00.")
        else:
            print("Could not parse categories.")


def create_project_interactive() -> Optional[Project]:
    """Prompt for all project inputs and return a Project (or None if cancelled)."""
    print("\n-- Geographic details --")
    name = _ask("Project name", "store_01")
    city = _ask("City", "Shanghai")
    area = _ask("Region / area", "Pudong")
    print(f"Business district types: {', '.join(BUSINESS_CIRCLE_TYPES)}")
    circle = _ask("Business district type", "mixed")
    longitude = _ask_number("Longitude", 121.47, *RANGES["longitude"])
    latitude = _ask_number("Latitude", 31.23, *RANGES["latitude"])

    print("\n-- Category composition --")
    categories = _ask_categories()

    print("\n-- Sales and traffic --")
    avg_price = _ask_number("Average item price", 32.0, *RANGES["avg_item_price"])
    daily_customers = _ask_number("Daily customer flow (passers-by)", 900, *RANGES["daily_customers"])
    conversion = _ask_number("Base in-store conversion rate (0-1)", 0.30, *RANGES["conversion_rate"])

    print("\n-- Cost parameters --")
    ingredient = _ask_number("Ingredient cost ratio (0-1)", 0.30, *RANGES["ingredient_cost_ratio"])
    packaging = _ask_number("Packaging cost ratio (0-1)", 0.05, *RANGES["packaging_cost_ratio"])
    commission = _ask_number("Delivery commission rate (0-1)", 0.10, *RANGES["commission_rate"])
    platform_fee = _ask_number("Platform fee rate (0-1)", 0.06, *RANGES["platform_fee_rate"])
    rent = _ask_number("Monthly rent", 15000, *RANGES["monthly_rent"])
    labor = _ask_number("Monthly labor cost", 22000, *RANGES["monthly_labor_cost"])
    marketing = _ask_number("Monthly marketing cost", 4000, *RANGES["monthly_marketing_cost"])
    investment = _ask_number("Initial investment", 450000, *RANGES["initial_investment"])

    project = Project(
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
        subsidy_rate=DEFAULT_SUBSIDY_RATE,
        price_elasticity=DEFAULT_PRICE_ELASTICITY,
        category_influence=DEFAULT_CATEGORY_INFLUENCE,
    )

    errors, warnings = validate_project(project)
    print("\nValidation result:")
    _print_messages(errors, warnings)
    if errors and not _ask_yes_no("Keep this project despite the errors?"):
        print("Project creation cancelled.")
        return None
    return project


def _show_project(state: dict) -> None:
    project = state["project"]
    if project is None:
        print("No project is loaded.")
        return
    print(f"\nProject: {project.name} ({project.city}, {project.area}, {project.business_circle_type})")
    print(f"  Location: lon {project.longitude}, lat {project.latitude}")
    print(f"  Categories: {project.categories}")
    print(f"  Avg price {project.avg_item_price}, daily customers {project.daily_customers}, "
          f"conversion {project.conversion_rate}")
    print(f"  Subsidy rate {project.subsidy_rate}, price elasticity {project.price_elasticity}, "
          f"category influence {project.category_influence}")
    print(f"  Monthly rent {project.monthly_rent}, labor {project.monthly_labor_cost}, "
          f"marketing {project.monthly_marketing_cost}, investment {project.initial_investment}")
    errors, warnings = validate_project(project)
    print("Validation:")
    _print_messages(errors, warnings)


def _adjust_parameters(state: dict) -> None:
    project = state["project"]
    if project is None:
        print("No project is loaded.")
        return
    options = {
        "1": ("Platform subsidy rate", "subsidy_rate", (0.0, 0.5)),
        "2": ("Price elasticity coefficient", "price_elasticity", (0.0, 5.0)),
        "3": ("Category influence factor", "category_influence", (0.5, 1.5)),
        "4": ("Average item price", "avg_item_price", RANGES["avg_item_price"]),
        "5": ("Daily customer flow", "daily_customers", RANGES["daily_customers"]),
        "6": ("Base conversion rate", "conversion_rate", RANGES["conversion_rate"]),
    }
    print("\nAdjust parameter:")
    for key, (label, _, _) in options.items():
        print(f"  {key}. {label} (current: {getattr(project, options[key][1])})")
    print("  7. Category proportions")
    print("  0. Back")
    choice = _ask("Choose", "0")
    if choice == "0":
        return
    if choice == "7":
        project.categories = _ask_categories()
    elif choice in options:
        label, field, (low, high) = options[choice]
        value = _ask_number(label, getattr(project, field), low, high)
        setattr(project, field, value)
    else:
        print("Unknown option.")
        return
    state["analysis"] = None
    print("Parameters updated. Re-run the analysis to refresh results.")


def _execute_analysis(state: dict) -> None:
    project = state["project"]
    if project is None:
        print("No project is loaded.")
        return
    errors, _ = validate_project(project)
    if errors:
        print("Cannot run analysis; fix these errors first:")
        _print_messages(errors, [])
        return

    prediction = predict_daily_orders(project)
    analysis = analyze_costs_and_profits(project, prediction)
    analysis.update(perform_sensitivity_analysis(project, analysis))
    state["prediction"] = prediction
    state["analysis"] = analysis

    print("\n-- Key performance indicators --")
    print(f"  Average daily orders : {analysis['predicted_daily_orders']:.2f}")
    print(f"  Customer unit price  : {analysis['avg_item_price']:.2f}")
    print(f"  Gross profit margin  : {analysis['gross_profit_margin']:.2f}%")
    print(f"  Monthly net profit   : {analysis['net_profit']:.2f}")
    print(f"  Payback period       : {analysis['payback_period_months']:.2f} months")
    print("\n-- Day-type order fluctuation (daily orders) --")
    print(f"  Weekday: {prediction['weekday_orders']:.2f}  "
          f"Weekend: {prediction['weekend_orders']:.2f}  "
          f"Holiday: {prediction['holiday_orders']:.2f}")
    print("\n-- Break-even --")
    print(f"  Break-even daily orders: {analysis['break_even_daily_orders']:.2f}")
    print(f"  Safety margin          : {analysis['safety_margin']:.2f}%")
    print("\n-- Sensitivity ranking (impact on monthly net profit) --")
    for rank, (factor, impact) in enumerate(analysis["sensitivity_analysis"], start=1):
        print(f"  {rank:>2}. {factor:<24} {impact:,.2f}")
    print("\n-- Improvement suggestions --")
    for index, suggestion in enumerate(analysis["suggestions"], start=1):
        print(f"  {index}. {suggestion}")


def _import_csv(state: dict) -> None:
    path_text = _ask("CSV file path", str(TEMPLATE_CSV))
    try:
        projects = import_projects_from_csv(Path(path_text))
    except (FileNotFoundError, ValueError, OSError) as exc:
        print(f"Import failed: {exc}")
        return
    if not projects:
        print("No project rows found in the CSV file.")
        return
    print(f"Imported {len(projects)} project(s):")
    for index, project in enumerate(projects):
        print(f"  {index}: {project.name} ({project.city}, {project.business_circle_type})")
    index = int(_ask_number("Select project index", 0, 0, len(projects) - 1))
    state["project"] = projects[index]
    state["analysis"] = None
    print(f"Loaded project '{state['project'].name}'.")
    _show_project(state)


def _load(state: dict) -> None:
    names = list_projects()
    if names:
        print("Saved projects: " + ", ".join(names))
    reference = _ask("Project name or JSON path")
    if not reference:
        return
    try:
        state["project"] = load_project(reference)
    except (FileNotFoundError, ValueError) as exc:
        print(f"Load failed: {exc}")
        return
    state["analysis"] = None
    print(f"Loaded project '{state['project'].name}'.")


def _save(state: dict) -> None:
    if state["project"] is None:
        print("No project is loaded.")
        return
    path = save_project(state["project"])
    print(f"Project saved to {path}")


def _export_report(state: dict) -> None:
    project = state["project"]
    if project is None:
        print("No project is loaded.")
        return
    if state["analysis"] is None:
        _execute_analysis(state)
        if state["analysis"] is None:
            return
    path = generate_md_report(project, state["analysis"])
    print(f"Feasibility report written to {path}")
    print(f"Break-even chart written to {EVALUATION_DIR / f'{project.name}_break_even_chart.png'}")


def _list_saved() -> None:
    names = list_projects()
    if not names:
        print("No saved projects.")
    for name in names:
        print(f"  - {name}")


def main() -> None:
    """Run the interactive command-line session."""
    state = {"project": None, "analysis": None, "prediction": None}
    while True:
        print(MENU)
        choice = _ask("Select an option", "0")
        if choice == "1":
            project = create_project_interactive()
            if project is not None:
                state["project"] = project
                state["analysis"] = None
                print(f"Project '{project.name}' created.")
        elif choice == "2":
            _load(state)
        elif choice == "3":
            _save(state)
        elif choice == "4":
            _import_csv(state)
        elif choice == "5":
            _show_project(state)
        elif choice == "6":
            _adjust_parameters(state)
        elif choice == "7":
            _execute_analysis(state)
        elif choice == "8":
            _export_report(state)
        elif choice == "9":
            _list_saved()
        elif choice == "0":
            print("Goodbye.")
            return
        else:
            print("Unknown option, please try again.")
