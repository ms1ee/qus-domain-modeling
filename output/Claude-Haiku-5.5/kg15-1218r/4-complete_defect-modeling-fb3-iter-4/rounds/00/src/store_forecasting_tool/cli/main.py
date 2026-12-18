"""Interactive command-line interface for the store planning tool."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from ..analysis.cost_analyzer import (
    analyze_costs_and_profits,
    build_break_even_scenarios,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import predict_daily_orders
from ..core.project_io import (
    TEMPLATE_PATH,
    import_projects_from_csv,
    list_project_files,
    load_project,
    save_project,
)
from ..core.project_models import Project
from ..core.validation import validate_project
from .report_generator import EVALUATION_DIR, generate_md_report

MENU = """
==== Satellite Store Business Planning & Forecasting ====
1. Create new project
2. Load project (JSON)
3. Save current project (JSON)
4. Bulk import projects (CSV)
5. Adjust forecast parameters
6. Show KPIs and forecast
7. Show break-even and sensitivity analysis
8. Export feasibility report (Markdown)
0. Exit
"""


def _input(prompt: str) -> str:
    try:
        return input(prompt)
    except EOFError as exc:
        raise SystemExit(0) from exc


def _print_messages(errors: list[str], warnings: list[str]) -> None:
    for message in errors:
        print(f"  [ERROR] {message}")
    for message in warnings:
        print(f"  [WARNING] {message}")


def prompt_text(label: str, default: Optional[str] = None) -> str:
    """Prompt until a non-empty text value is entered (or the default is used)."""
    suffix = f" [{default}]" if default else ""
    while True:
        raw = _input(f"{label}{suffix}: ").strip()
        if not raw and default:
            return default
        if raw:
            return raw
        print("A value is required.")


def prompt_number(
    label: str, low: float, high: float, default: Optional[float] = None
) -> float:
    """Prompt for a number within [low, high]."""
    suffix = f" [{default}]" if default is not None else ""
    while True:
        raw = _input(f"{label}{suffix}: ").strip()
        if not raw and default is not None:
            return float(default)
        try:
            value = float(raw.replace(",", ""))
        except ValueError:
            print("Please enter a valid number.")
            continue
        if not low <= value <= high:
            print(f"Value must be between {low} and {high}.")
            continue
        return value


def prompt_percent(label: str, default_percent: Optional[float] = None) -> float:
    """Prompt for a percentage (0-100) and return a fraction (0-1)."""
    return prompt_number(f"{label} (%)", 0.0, 100.0, default_percent) / 100.0


def prompt_categories() -> dict[str, float]:
    """Prompt for category composition; proportions must total 100%."""
    while True:
        categories: dict[str, float] = {}
        print("Enter category composition. Leave the name empty to finish.")
        while True:
            name = _input("Category name (empty to finish): ").strip()
            if not name:
                break
            if name in categories:
                print("This category has already been entered.")
                continue
            categories[name] = prompt_percent(f"Proportion of '{name}'", 0.0)
        if not categories:
            print("At least one category is required.")
            continue
        total = sum(categories.values())
        if abs(total - 1.0) > 0.01:
            print(f"Proportions total {total:.1%}, but must total 100%. Please re-enter.")
            continue
        return categories


def create_project_interactive() -> Optional[Project]:
    """Collect project inputs, validate them and return the Project (or None)."""
    print("\n-- Create new project --")
    name = prompt_text("Project / store name")
    city = prompt_text("City")
    area = prompt_text("Region (area)")
    business_circle_type = prompt_text(
        "Business district type (e.g. core commercial, office, campus, community)"
    )
    longitude = prompt_number("Longitude", -180.0, 180.0)
    latitude = prompt_number("Latitude", -90.0, 90.0)
    categories = prompt_categories()
    avg_item_price = prompt_number("Average item price (per order)", 0.01, 100000.0)
    daily_customers = prompt_number("Daily potential customers", 0.0, 1000000.0)
    conversion_rate = prompt_percent("Order conversion rate", 0.0)
    ingredient_cost_ratio = prompt_percent("Ingredient cost ratio (% of revenue)", 0.0)
    packaging_cost_ratio = prompt_percent("Packaging cost ratio (% of revenue)", 0.0)
    monthly_rent = prompt_number("Monthly rent", 0.0, 1e9)
    monthly_labor_cost = prompt_number("Monthly core personnel labor cost", 0.0, 1e9)
    monthly_marketing_cost = prompt_number("Monthly promotion / marketing cost", 0.0, 1e9)
    commission_rate = prompt_percent("Platform commission rate", 0.0)
    platform_fee_rate = prompt_percent("Platform service fee rate", 0.0)
    initial_investment = prompt_number("Initial investment (equipment and fit-out)", 0.0, 1e9)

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
    errors, warnings = validate_project(project)
    _print_messages(errors, warnings)
    if errors:
        print("The project contains errors and was not created. Please re-enter the data.")
        return None
    print(f"Project '{project.name}' created.")
    return project


def _require_project(project: Optional[Project]) -> bool:
    if project is None:
        print("No project is loaded. Create, load or import a project first.")
        return False
    return True


def _load_interactive() -> Optional[Project]:
    files = list_project_files()
    if files:
        print("Available project files:")
        for index, path in enumerate(files, start=1):
            print(f"  {index}. {path.name}")
    else:
        print("No project files found in the projects directory.")
    raw = prompt_text("Enter the file number or a full path to a JSON file")
    if raw.isdigit() and files and 1 <= int(raw) <= len(files):
        path = files[int(raw) - 1]
    else:
        path = Path(raw)
    project = load_project(path)
    print(f"Loaded project '{project.name}' from {project.file_path}")
    return project


def _save_project(project: Optional[Project]) -> None:
    if not _require_project(project):
        return
    path = save_project(project)
    print(f"Project saved to {path}")


def _import_csv() -> Optional[Project]:
    raw = _input(f"CSV file path [{TEMPLATE_PATH}]: ").strip()
    csv_path = Path(raw) if raw else TEMPLATE_PATH
    projects = import_projects_from_csv(csv_path)
    accepted: list[Project] = []
    for project in projects:
        errors, warnings = validate_project(project)
        if errors:
            print(f"Skipped '{project.name}':")
            _print_messages(errors, [])
            continue
        _print_messages([], warnings)
        save_project(project)
        accepted.append(project)
    print(f"Imported {len(projects)} record(s); {len(accepted)} valid project(s) saved.")
    return accepted[-1] if accepted else None


def _adjust_parameters(project: Optional[Project]) -> None:
    if not _require_project(project):
        return
    print("\n-- Adjust forecast parameters (press Enter to keep current value) --")
    subsidy_pct = prompt_number(
        "Platform subsidy rate (%)", 0.0, 50.0, round(project.platform_subsidy_rate * 100, 4)
    )
    elasticity = prompt_number(
        "Price elasticity coefficient", 0.0, 5.0, project.price_elasticity_coefficient
    )
    influence = prompt_number(
        "Category influence factor", 0.1, 3.0, project.category_influence_factor
    )
    project.platform_subsidy_rate = subsidy_pct / 100.0
    project.price_elasticity_coefficient = elasticity
    project.category_influence_factor = influence
    project.touch()
    print("Forecast parameters updated.")


def _run_analysis(project: Project) -> dict:
    prediction = predict_daily_orders(project)
    return analyze_costs_and_profits(project, prediction)


def _show_kpis(project: Optional[Project]) -> None:
    if not _require_project(project):
        return
    prediction = predict_daily_orders(project)
    analysis = analyze_costs_and_profits(project, prediction)
    print(f"\n-- KPIs for '{project.name}' --")
    print(f"Average daily order volume : {analysis['predicted_daily_orders']:,.1f}")
    print(f"Customer unit price        : {analysis['customer_unit_price']:,.2f}")
    print(f"Gross profit margin        : {analysis['gross_profit_margin']:.1%}")
    print(f"Monthly net profit         : {analysis['net_profit']:,.2f}")
    payback = analysis["payback_period_months"]
    payback_text = "never pays back" if payback >= 999.0 else f"{payback:.1f} months"
    print(f"Payback period             : {payback_text}")
    print("\nConversion chain:")
    print(f"  Exposure rate            : {prediction['exposure_rate']:.1%}")
    print(f"  In-store conversion      : {prediction['in_store_conversion_rate']:.1%}")
    print(f"  Order conversion         : {prediction['order_conversion_rate']:.1%}")
    print(f"  Price demand multiplier  : {prediction['price_demand_multiplier']:.4f}")
    print("\nOrder volume fluctuation:")
    for curve in prediction["fluctuation_curves"]:
        volumes = ", ".join(f"{v:,.1f}" for v in curve["daily_order_volumes"])
        print(f"  {curve['period_type']:<8} index {curve['seasonality_index']:.3f}: {volumes}")


def _show_break_even(project: Optional[Project]) -> None:
    if not _require_project(project):
        return
    analysis = _run_analysis(project)
    print(f"\n-- Break-even analysis for '{project.name}' --")
    be = analysis["break_even_daily_orders"]
    be_text = "not reachable" if be >= 99999.0 else f"{be:,.1f} orders/day"
    print(f"Break-even point: {be_text}")
    for scenario in build_break_even_scenarios(project, analysis):
        sc_be = scenario["break_even_daily_orders"]
        sc_text = "not reachable" if sc_be >= 99999.0 else f"{sc_be:,.1f}"
        print(f"  {scenario['name']:<12} unit price {scenario['unit_price']:,.2f} -> break-even {sc_text}")
    sensitivity = perform_sensitivity_analysis(project, analysis)
    print("\nSensitivity ranking (net profit elasticity):")
    for rank, (factor, score) in enumerate(sensitivity["sensitivity_analysis"], start=1):
        print(f"  {rank:>2}. {factor:<28} {score:.4f}")
    print("\nSuggestions:")
    for suggestion in sensitivity["suggestions"]:
        print(f"  - {suggestion}")


def _export_report(project: Optional[Project]) -> None:
    if not _require_project(project):
        return
    analysis = _run_analysis(project)
    analysis.update(perform_sensitivity_analysis(project, analysis))
    path = generate_md_report(project, analysis)
    print(f"Feasibility report written to: {path}")
    print(f"Break-even chart saved in: {EVALUATION_DIR}")


def main(argv: Optional[list[str]] = None) -> int:
    """Run the interactive menu loop."""
    project: Optional[Project] = None
    while True:
        print(MENU)
        choice = _input("Select an option: ").strip()
        try:
            if choice == "1":
                created = create_project_interactive()
                project = created or project
            elif choice == "2":
                project = _load_interactive()
            elif choice == "3":
                _save_project(project)
            elif choice == "4":
                imported = _import_csv()
                project = imported or project
            elif choice == "5":
                _adjust_parameters(project)
            elif choice == "6":
                _show_kpis(project)
            elif choice == "7":
                _show_break_even(project)
            elif choice == "8":
                _export_report(project)
            elif choice == "0":
                print("Goodbye.")
                return 0
            else:
                print("Unknown option, please try again.")
        except SystemExit:
            raise
        except (ValueError, FileNotFoundError, OSError, KeyError) as exc:
            print(f"Error: {exc}")


if __name__ == "__main__":
    raise SystemExit(main())
