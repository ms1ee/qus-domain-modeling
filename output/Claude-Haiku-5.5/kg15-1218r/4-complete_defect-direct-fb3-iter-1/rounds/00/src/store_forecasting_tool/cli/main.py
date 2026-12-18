"""Interactive command-line interface for the store forecasting tool."""

from __future__ import annotations

from typing import Dict, Optional

from ..core import project_io
from ..core.csv_importer import import_projects_from_csv
from ..core.project_models import NUMERIC_FIELDS, Project
from ..core.validators import RANGE_RULES, validate_project
from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import (
    get_parameters,
    predict_daily_orders,
    reset_parameters,
    set_parameters,
)
from .report_generator import EVALUATION_DIR, generate_md_report

MENU = """
========== Satellite Store Planning & Forecasting ==========
 1. Create new project
 2. Load project (JSON)
 3. Save current project (JSON)
 4. Import projects from CSV (template: src/data/template.csv)
 5. Edit a project field
 6. Adjust forecasting parameters
 7. Show KPI dashboard
 8. Export feasibility report (Markdown + chart)
 9. Validate current project (ranges, consistency, benchmarks)
10. List saved projects
 0. Exit
============================================================"""


def _ask(prompt: str, default: Optional[str] = None) -> str:
    suffix = f" [{default}]" if default is not None else ""
    while True:
        try:
            raw = input(f"{prompt}{suffix}: ").strip()
        except EOFError as exc:
            raise SystemExit("\nInput closed. Exiting.") from exc
        if raw == "" and default is not None:
            return default
        if raw:
            return raw
        print("A value is required.")


def _ask_float(prompt: str, low: float, high: float, default: Optional[float] = None) -> float:
    while True:
        raw = _ask(prompt, None if default is None else str(default))
        try:
            value = float(raw)
        except ValueError:
            print("Please enter a number.")
            continue
        if low <= value <= high:
            return value
        print(f"Value must be between {low} and {high}.")


def _ask_categories() -> Dict[str, float]:
    while True:
        raw = _ask("Category ratios (name:ratio, comma separated, e.g. Rice:0.5,Noodles:0.3,Drinks:0.2)")
        try:
            categories: Dict[str, float] = {}
            for part in raw.split(","):
                name, value = part.split(":")
                categories[name.strip()] = float(value)
            if categories:
                return categories
        except ValueError:
            pass
        print("Invalid format, please try again.")


def _create_project_interactively() -> Project:
    print("\n-- New project --")
    name = _ask("Project name")
    city = _ask("City")
    area = _ask("Region (area)")
    circle = _ask("Business district type (commercial/residential/university/tourist/transport hub/...)", "commercial")
    longitude = _ask_float("Longitude", -180, 180, 113.0)
    latitude = _ask_float("Latitude", -90, 90, 23.0)
    categories = _ask_categories()
    price = _ask_float("Average item price", 5, 500, 35.0)
    customers = _ask_float("Daily passenger flow near store", 1, 100000, 300.0)
    conversion = _ask_float("Order conversion rate (0-1)", 0, 1, 0.30)
    ingredient = _ask_float("Ingredient cost ratio (0-1, benchmark 0.28-0.35)", 0, 1, 0.32)
    packaging = _ask_float("Packaging cost ratio (0-1, benchmark 0.02-0.06)", 0, 1, 0.04)
    rent = _ask_float("Monthly rent", 0, 5000000, 20000.0)
    labor = _ask_float("Monthly labor cost", 0, 5000000, 40000.0)
    marketing = _ask_float("Monthly marketing cost", 0, 1000000, 5000.0)
    commission = _ask_float("Platform commission rate (0-1, benchmark 0-0.20)", 0, 1, 0.15)
    platform_fee = _ask_float("Platform payment fee rate (0-1, benchmark 0-0.06)", 0, 1, 0.006)
    investment = _ask_float("Initial investment", 0, 50000000, 300000.0)
    return Project(
        name=name,
        city=city,
        area=area,
        business_circle_type=circle,
        longitude=longitude,
        latitude=latitude,
        categories=categories,
        avg_item_price=price,
        daily_customers=customers,
        conversion_rate=conversion,
        ingredient_cost_ratio=ingredient,
        packaging_cost_ratio=packaging,
        monthly_rent=rent,
        monthly_labor_cost=labor,
        monthly_marketing_cost=marketing,
        commission_rate=commission,
        platform_fee_rate=platform_fee,
        initial_investment=investment,
    )


def _print_validation(project: Project) -> bool:
    errors, warnings = validate_project(project)
    if errors:
        print("Errors:")
        for item in errors:
            print(f"  - {item}")
    if warnings:
        print("Warnings / prompts:")
        for item in warnings:
            print(f"  - {item}")
    if not errors and not warnings:
        print("Validation passed with no warnings.")
    return not errors


def _print_kpis(project: Project) -> Dict[str, object]:
    prediction = predict_daily_orders(project)
    results = analyze_costs_and_profits(project, prediction)
    print(f"\n-- KPI dashboard: {project.name} --")
    print(f"Average daily orders      : {results['predicted_daily_orders']:,.1f}")
    print(f"Customer unit price       : {results['avg_item_price']:,.2f}")
    print(f"Gross profit margin       : {results['gross_profit_margin']:,.1f}%")
    print(f"Monthly net profit        : {results['net_profit']:,.0f}")
    if results["payback_achieved"]:
        print(f"Payback period (months)   : {results['payback_period_months']:,.1f}")
    else:
        print("Payback period            : not achieved within model horizon")
    print(f"Break-even orders per day : {results['break_even_daily_orders']:,.1f}")
    period = prediction["period_orders"]
    print(
        "Weekday / weekend / holiday orders per day: "
        f"{period['weekday']:,.1f} / {period['weekend']:,.1f} / {period['holiday']:,.1f}"
    )
    return results


def _print_parameters() -> None:
    params = get_parameters()
    print("\nCurrent forecasting parameters:")
    print(f"  Platform subsidy rate    : {params['platform_subsidy_rate']:.2%}")
    print(f"  Price elasticity         : {params['price_elasticity']:.2f}")
    print(f"  Category influence factor: {params['category_influence']:.2f}")


class _App:
    def __init__(self) -> None:
        self.project: Optional[Project] = None

    def _require_project(self) -> Optional[Project]:
        if self.project is None:
            print("No project is loaded. Create, load or import a project first.")
        return self.project

    def create(self) -> None:
        project = _create_project_interactively()
        if _print_validation(project):
            self.project = project
            print(f"Project '{project.name}' created.")
        else:
            print("Project was not created because of errors.")

    def load(self) -> None:
        name = _ask("Project name, file name or path")
        try:
            self.project = project_io.load_project(name)
            print(f"Loaded project '{self.project.name}'.")
            _print_validation(self.project)
        except (FileNotFoundError, ValueError) as exc:
            print(f"Load failed: {exc}")

    def save(self) -> None:
        project = self._require_project()
        if project is None:
            return
        path = project_io.save_project(project)
        print(f"Project saved to {path}")

    def import_csv(self) -> None:
        path = _ask("CSV path", str(project_io.TEMPLATE_PATH))
        try:
            projects, errors = import_projects_from_csv(path)
        except (FileNotFoundError, OSError) as exc:
            print(f"Import failed: {exc}")
            return
        for error in errors:
            print(f"Skipped row: {error}")
        print(f"Imported {len(projects)} project(s).")
        for project in projects:
            prediction = predict_daily_orders(project)
            results = analyze_costs_and_profits(project, prediction)
            print(
                f"  {project.name}: orders/day={results['predicted_daily_orders']:,.1f}, "
                f"net profit/month={results['net_profit']:,.0f}, "
                f"payback={results['payback_period_months']:,.1f} months"
            )
        if projects:
            self.project = projects[0]
            print(f"First imported project '{self.project.name}' is now the current project.")

    def edit_field(self) -> None:
        project = self._require_project()
        if project is None:
            return
        print("Editable numeric fields:")
        for index, attr in enumerate(NUMERIC_FIELDS, start=1):
            print(f"  {index:2d}. {attr} = {getattr(project, attr)}")
        raw = _ask("Field number")
        try:
            attr = NUMERIC_FIELDS[int(raw) - 1]
        except (ValueError, IndexError):
            print("Invalid field number.")
            return
        low, high = RANGE_RULES[attr]
        value = _ask_float(f"New value for {attr}", low, high, getattr(project, attr))
        self.project = project.with_changes(**{attr: value})
        _print_validation(self.project)

    def adjust_parameters(self) -> None:
        _print_parameters()
        current = get_parameters()
        subsidy = _ask_float("Platform subsidy rate (0-0.5)", 0.0, 0.5, current["platform_subsidy_rate"])
        elasticity = _ask_float("Price elasticity coefficient (0-5)", 0.0, 5.0, current["price_elasticity"])
        influence = _ask_float("Category influence factor (0.1-3)", 0.1, 3.0, current["category_influence"])
        set_parameters(
            platform_subsidy_rate=subsidy,
            price_elasticity=elasticity,
            category_influence=influence,
        )
        if _ask("Reset to defaults instead? (y/N)", "N").lower() == "y":
            reset_parameters()
        _print_parameters()

    def dashboard(self) -> None:
        project = self._require_project()
        if project is None:
            return
        _print_kpis(project)
        results = analyze_costs_and_profits(project, predict_daily_orders(project))
        sens = perform_sensitivity_analysis(project, results)
        print("\nSensitivity ranking (net profit change per +10%):")
        for rank, (name, value) in enumerate(sens["sensitivity_analysis"], start=1):
            print(f"  {rank:2d}. {name:<25} {value:,.2f}")
        print("\nSuggestions:")
        for item in sens["suggestions"]:
            print(f"  - {item}")

    def export_report(self) -> None:
        project = self._require_project()
        if project is None:
            return
        results = analyze_costs_and_profits(project, predict_daily_orders(project))
        sens = perform_sensitivity_analysis(project, results)
        merged = dict(results)
        merged.update(sens)
        path = generate_md_report(project, merged)
        print(f"Feasibility report written to {path}")
        print(f"Break-even chart written to {EVALUATION_DIR / (project.name + '_break_even_chart.png')}")

    def validate(self) -> None:
        project = self._require_project()
        if project is None:
            return
        _print_validation(project)

    def list_saved(self) -> None:
        names = project_io.list_projects()
        if not names:
            print("No saved projects found.")
        for name in names:
            print(f"  - {name}")


def main() -> None:
    app = _App()
    actions = {
        "1": app.create,
        "2": app.load,
        "3": app.save,
        "4": app.import_csv,
        "5": app.edit_field,
        "6": app.adjust_parameters,
        "7": app.dashboard,
        "8": app.export_report,
        "9": app.validate,
        "10": app.list_saved,
    }
    while True:
        print(MENU)
        choice = _ask("Select an option", "0")
        if choice == "0":
            print("Goodbye.")
            break
        action = actions.get(choice)
        if action is None:
            print("Unknown option.")
            continue
        try:
            action()
        except (ValueError, KeyError, ZeroDivisionError, OSError) as exc:
            print(f"Operation failed: {exc}")


if __name__ == "__main__":
    main()
