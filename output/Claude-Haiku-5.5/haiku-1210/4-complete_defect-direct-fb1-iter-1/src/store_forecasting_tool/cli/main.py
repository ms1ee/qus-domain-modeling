"""Interactive command-line interface for the store forecasting tool."""

from __future__ import annotations

import math
import sys
from typing import Any, Dict, Optional

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.csv_import import TEMPLATE_PATH, extract_key_metrics, read_projects_from_csv
from ..core.project_io import PROJECTS_DIR, list_projects, load_project, save_project
from ..core.project_models import (
    DEFAULT_CATEGORY_INFLUENCE_FACTOR,
    DEFAULT_PLATFORM_SUBSIDY_RATE,
    DEFAULT_PRICE_ELASTICITY,
    Project,
)
from ..core.validation import RANGES, check_categories, parse_category_text, validate_project
from .report_generator import EVALUATION_DIR, generate_md_report

MENU = """
==== Satellite Store Business Planning and Forecasting ====
 1. Create a new project
 2. Load a project
 3. Save current project
 4. Import projects from CSV
 5. Run forecast and cost analysis
 6. Adjust operating variables
 7. Export feasibility report (Markdown)
 8. List saved projects
 0. Exit
"""


def _ask(prompt: str, default: Optional[str] = None) -> str:
    suffix = f" [{default}]" if default not in (None, "") else ""
    raw = input(f"{prompt}{suffix}: ").strip()
    if raw == "" and default is not None:
        return str(default)
    return raw


def _ask_required(prompt: str) -> str:
    while True:
        raw = _ask(prompt)
        if raw:
            return raw
        print("This value is required.")


def _ask_float(prompt: str, default: float, low: float, high: float) -> float:
    while True:
        raw = _ask(prompt, f"{default}")
        try:
            value = float(raw)
        except ValueError:
            print("Please enter a number.")
            continue
        if math.isnan(value) or not low <= value <= high:
            print(f"Value must be between {low} and {high}.")
            continue
        return value


def _ask_yes_no(prompt: str, default: bool = False) -> bool:
    default_text = "y" if default else "n"
    while True:
        raw = _ask(f"{prompt} (y/n)", default_text).lower()
        if raw in ("y", "yes"):
            return True
        if raw in ("n", "no"):
            return False
        print("Please answer y or n.")


def _ask_categories() -> Dict[str, float]:
    while True:
        raw = _ask(
            "Category composition as name:ratio pairs separated by commas",
            "main_meal:0.6,snack:0.2,drink:0.2",
        )
        try:
            categories = parse_category_text(raw)
        except ValueError as exc:
            print(exc)
            continue
        errors = check_categories(categories)
        if errors:
            for error in errors:
                print(f"- {error}")
            continue
        return categories


def _print_validation(project: Project) -> bool:
    """Show validation results. Returns True when the project may be used."""
    errors, warnings = validate_project(project)
    for error in errors:
        print(f"ERROR: {error}")
    for warning in warnings:
        print(f"WARNING: {warning}")
    if errors:
        return False
    if warnings:
        return _ask_yes_no("Logical or benchmark warnings were found. Continue anyway?", False)
    return True


def _print_kpis(results: Dict[str, Any]) -> None:
    payback = results["payback_period_months"]
    payback_text = "never recovered" if math.isinf(payback) else f"{payback:.1f} months"
    print("\n---- Key performance indicators ----")
    print(f"Average daily orders      : {results['predicted_daily_orders']:.1f}")
    print(f"Customer unit price       : {results['avg_item_price']:.2f}")
    print(f"Monthly revenue           : {results['monthly_revenue']:,.2f}")
    print(f"Gross profit margin       : {results['gross_profit_margin']:.2%}")
    print(f"Monthly net profit        : {results['net_profit']:,.2f}")
    print(f"Payback period            : {payback_text}")
    be = results["break_even_daily_orders"]
    be_text = "not reachable" if math.isinf(be) else f"{be:.1f} orders/day"
    print(f"Break-even                : {be_text}")
    print(f"Weekday / weekend / holiday orders: "
          f"{results['weekday_orders']:.1f} / {results['weekend_orders']:.1f} / "
          f"{results['holiday_orders']:.1f}")


def _print_sensitivity(sensitivity: Dict[str, Any]) -> None:
    print("\n---- Sensitivity ranking (+10% change, net profit impact) ----")
    for rank, (factor, impact) in enumerate(sensitivity["sensitivity_analysis"], start=1):
        print(f"{rank:>2}. {factor:<28} {impact:+.2f}%")
    print("\n---- Suggestions ----")
    for suggestion in sensitivity["suggestions"]:
        print(f"- {suggestion}")


class StoreForecastingCLI:
    """Holds the current project and the latest analysis results."""

    def __init__(self) -> None:
        self.project: Optional[Project] = None
        self.results: Optional[Dict[str, Any]] = None

    # ----- helpers -----
    def _require_project(self) -> Optional[Project]:
        if self.project is None:
            print("No project is loaded. Create, load or import a project first.")
            return None
        return self.project

    def _run_analysis(self) -> Optional[Dict[str, Any]]:
        project = self._require_project()
        if project is None:
            return None
        prediction = predict_daily_orders(project)
        results = analyze_costs_and_profits(project, prediction)
        results.update(perform_sensitivity_analysis(project, results))
        self.results = results
        return results

    # ----- actions -----
    def create_project(self) -> None:
        print("\n-- Create a new project --")
        name = _ask_required("Project name")
        city = _ask("City", "")
        area = _ask("Region / area", "")
        circle = _ask(
            "Business district type (core_commercial, transport_hub, tourist, office, "
            "university, community, suburban)",
            "community",
        )
        longitude = _ask_float("Longitude", 0.0, -180.0, 180.0)
        latitude = _ask_float("Latitude", 0.0, -90.0, 90.0)
        categories = _ask_categories()
        avg_price = _ask_float("Average item price (CNY)", 45.0, 1.0, 2000.0)
        daily_customers = _ask_float("Daily exposed customers", 500.0, 0.0, 100000.0)
        conversion = _ask_float("In-store conversion rate (0-1)", 0.2, 0.0, 1.0)
        ingredient = _ask_float("Ingredient cost ratio (0-1)", 0.30, 0.0, 1.0)
        packaging = _ask_float("Packaging cost ratio (0-1)", 0.04, 0.0, 1.0)
        rent = _ask_float("Monthly rent", 20000.0, 0.0, 10_000_000.0)
        labor = _ask_float("Monthly core labor cost", 30000.0, 0.0, 10_000_000.0)
        marketing = _ask_float("Monthly marketing cost", 3000.0, 0.0, 10_000_000.0)
        commission = _ask_float("Commission rate (0-1)", 0.0, 0.0, 1.0)
        platform_fee = _ask_float("Platform fee rate (0-1)", 0.18, 0.0, 1.0)
        investment = _ask_float("Initial investment", 300000.0, 0.0, 100_000_000.0)
        subsidy = _ask_float(
            "Platform subsidy rate (0-0.5)", DEFAULT_PLATFORM_SUBSIDY_RATE, 0.0, 0.5
        )
        elasticity = _ask_float(
            "Price elasticity coefficient", DEFAULT_PRICE_ELASTICITY, 0.0, 10.0
        )
        influence = _ask_float(
            "Category influence factor", DEFAULT_CATEGORY_INFLUENCE_FACTOR, 0.0, 5.0
        )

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
            platform_subsidy_rate=subsidy,
            price_elasticity=elasticity,
            category_influence_factor=influence,
        )
        if not _print_validation(project):
            print("Project was not created.")
            return
        self.project = project
        self.results = None
        print(f"Project '{name}' created.")

    def load_project(self) -> None:
        names = list_projects()
        if names:
            print("Saved projects: " + ", ".join(names))
        target = _ask_required("Project name or file path")
        try:
            project = load_project(target)
        except (FileNotFoundError, ValueError) as exc:
            print(f"Could not load project: {exc}")
            return
        if not _print_validation(project):
            print("Loaded project has validation errors and was not activated.")
            return
        self.project = project
        self.results = None
        print(f"Project '{project.name}' loaded.")

    def save_project(self) -> None:
        project = self._require_project()
        if project is None:
            return
        path = save_project(project)
        print(f"Project saved to {path}")

    def import_csv(self) -> None:
        path = _ask("CSV file path", str(TEMPLATE_PATH))
        try:
            projects, errors = read_projects_from_csv(path)
        except (FileNotFoundError, ValueError) as exc:
            print(f"Import failed: {exc}")
            return
        for error in errors:
            print(f"Skipped {error}")
        if not projects:
            print("No valid projects were imported.")
            return
        print(f"\n{len(projects)} project(s) imported. Key metrics:")
        for index, project in enumerate(projects, start=1):
            metrics = extract_key_metrics(project)
            payback = metrics["payback_period_months"]
            payback_text = "never" if math.isinf(payback) else f"{payback:.1f}m"
            print(
                f"{index:>3}. {project.name:<20} orders/day={metrics['predicted_daily_orders']:.1f} "
                f"margin={metrics['gross_profit_margin']:.1%} "
                f"net={metrics['net_profit']:,.0f} payback={payback_text}"
            )
        choice = _ask("Enter a number to activate that project (blank to skip)", "")
        if choice.isdigit() and 1 <= int(choice) <= len(projects):
            self.project = projects[int(choice) - 1]
            self.results = None
            print(f"Project '{self.project.name}' activated.")

    def run_analysis(self) -> None:
        results = self._run_analysis()
        if results is None:
            return
        _print_kpis(results)
        _print_sensitivity(results)

    def adjust_variables(self) -> None:
        project = self._require_project()
        if project is None:
            return
        print("\n-- Adjust operating variables --")
        print("1. Platform subsidy rate")
        print("2. Price elasticity coefficient")
        print("3. Category influence factor")
        print("4. Category composition")
        choice = _ask("Select variable", "")
        try:
            if choice == "1":
                low, high = RANGES["platform_subsidy_rate"]
                value = _ask_float("Platform subsidy rate", project.platform_subsidy_rate, low, high)
                self.project = project.with_changes(platform_subsidy_rate=value)
            elif choice == "2":
                low, high = RANGES["price_elasticity"]
                value = _ask_float("Price elasticity", project.price_elasticity, low, high)
                self.project = project.with_changes(price_elasticity=value)
            elif choice == "3":
                low, high = RANGES["category_influence_factor"]
                value = _ask_float("Category influence factor", project.category_influence_factor, low, high)
                self.project = project.with_changes(category_influence_factor=value)
            elif choice == "4":
                categories = _ask_categories()
                self.project = project.with_changes(categories=categories)
            else:
                print("Unknown selection.")
                return
        except ValueError as exc:
            print(f"Invalid change: {exc}")
            return
        self.results = None
        print("Variable updated. Run the analysis again to see the effect.")

    def export_report(self) -> None:
        project = self._require_project()
        if project is None:
            return
        results = self.results if self.results is not None else self._run_analysis()
        if results is None:
            return
        path = generate_md_report(project, results)
        print(f"Feasibility report written to {path}")
        print(f"Break-even chart written to {EVALUATION_DIR / (project.name + '_break_even_chart.png')}")

    def list_saved(self) -> None:
        names = list_projects()
        if not names:
            print(f"No saved projects in {PROJECTS_DIR}")
            return
        for name in names:
            print(f" - {name}")

    def run(self) -> int:
        actions = {
            "1": self.create_project,
            "2": self.load_project,
            "3": self.save_project,
            "4": self.import_csv,
            "5": self.run_analysis,
            "6": self.adjust_variables,
            "7": self.export_report,
            "8": self.list_saved,
        }
        while True:
            print(MENU)
            try:
                choice = _ask("Select an option", "")
            except EOFError:
                print()
                return 0
            if choice == "0":
                print("Goodbye.")
                return 0
            action = actions.get(choice)
            if action is None:
                print("Unknown option.")
                continue
            try:
                action()
            except (ValueError, OSError) as exc:
                print(f"Error: {exc}")


def main(argv: Optional[list] = None) -> int:
    """Entry point: python -m src.store_forecasting_tool.cli.main"""
    del argv
    return StoreForecastingCLI().run()


if __name__ == "__main__":
    sys.exit(main())
