"""Interactive command-line interface for the store planning and forecasting tool."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Callable, Optional

from ..analysis.cost_analyzer import (
    NEVER_PAYS_BACK_MONTHS,
    analyze_costs_and_profits,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import predict_daily_orders
from ..core.csv_importer import import_projects_from_csv
from ..core.project_models import (
    DEFAULT_CATEGORY_INFLUENCE_FACTOR,
    DEFAULT_PLATFORM_SUBSIDY_RATE,
    DEFAULT_PRICE_ELASTICITY,
    PROJECTS_DIR,
    TEMPLATE_CSV_PATH,
    Project,
    parse_category_text,
    parse_number_text,
)
from .report_generator import generate_md_report

MENU = """
==================== Satellite Store Planning & Forecasting ====================
 1. Create new project
 2. Load project (JSON)
 3. Save current project (JSON)
 4. Bulk import projects from CSV
 5. Adjust forecast parameters (subsidy, elasticity, category factor)
 6. Run analysis (forecast, costs, break-even, sensitivity)
 7. Export feasibility report (Markdown + charts)
 8. List saved projects
 0. Exit
================================================================================"""

DISTRICT_HINT = "CBD, office, residential, university, tourist, mall, community, transit hub"


def _ask_text(label: str, default: Optional[str] = None) -> str:
    while True:
        suffix = f" [{default}]" if default else ""
        raw = input(f"{label}{suffix}: ").strip()
        if not raw and default is not None:
            return default
        if raw:
            return raw
        print("Please enter a value.")


def _ask_float(label: str, default: Optional[float] = None,
               low: Optional[float] = None, high: Optional[float] = None) -> float:
    while True:
        suffix = f" [{default:g}]" if default is not None else ""
        raw = input(f"{label}{suffix}: ").strip()
        if not raw and default is not None:
            return float(default)
        try:
            value = parse_number_text(raw, label)
        except ValueError as exc:
            print(f"  {exc}")
            continue
        if low is not None and value < low:
            print(f"  must be >= {low}")
            continue
        if high is not None and value > high:
            print(f"  must be <= {high}")
            continue
        return value


def _ask_categories() -> dict[str, float]:
    while True:
        raw = input("Category proportions, e.g. coffee:0.3,tea:0.2,snacks:0.5 (sum to 1): ").strip()
        try:
            categories = parse_category_text(raw)
        except ValueError as exc:
            print(f"  {exc}")
            continue
        total = sum(categories.values())
        if abs(total - 1.0) > 0.01:
            print(f"  proportions must sum to 1 (current sum {total:.3f})")
            continue
        return categories


class ProjectCLI:
    """Stateful menu-driven application."""

    def __init__(self) -> None:
        self.project: Optional[Project] = None
        self.prediction: Optional[dict] = None
        self.results: Optional[dict] = None

    # ------------------------------------------------------------- helpers
    def _require_project(self) -> Project:
        if self.project is None:
            raise ValueError("no project is loaded; create, load or import a project first")
        return self.project

    def _print_validation_warnings(self, project: Project) -> None:
        try:
            warnings = project.validate()
        except ValueError as exc:
            raise ValueError(f"validation failed: {exc}") from exc
        for warning in warnings:
            print(f"  [warning] {warning}")

    # ------------------------------------------------------------- actions
    def create_project(self) -> None:
        print("\n-- Create a new project --")
        name = _ask_text("Store name (used as file name)")
        city = _ask_text("City")
        area = _ask_text("Region / area")
        circle = _ask_text(f"Business district type ({DISTRICT_HINT})")
        longitude = _ask_float("Longitude", low=-180, high=180)
        latitude = _ask_float("Latitude", low=-90, high=90)
        categories = _ask_categories()
        avg_price = _ask_float("Average item price (CNY)", low=0.01)
        daily_customers = _ask_float("Daily customer exposure (passing traffic)", low=0)
        conversion = _ask_float("In-store conversion rate (0-1 or %)", 0.35, 0, 1)
        ingredient = _ask_float("Ingredient cost ratio", 0.32, 0, 1)
        packaging = _ask_float("Packaging cost ratio", 0.04, 0, 1)
        rent = _ask_float("Monthly rent (CNY)", low=0)
        labor = _ask_float("Monthly core labor cost (CNY)", low=0)
        marketing = _ask_float("Monthly promotional expense (CNY)", low=0)
        commission = _ask_float("Commission rate", 0.15, 0, 1)
        platform_fee = _ask_float("Platform fee rate", 0.06, 0, 1)
        investment = _ask_float("Initial investment (CNY)", low=0)
        subsidy = _ask_float("Platform subsidy rate", DEFAULT_PLATFORM_SUBSIDY_RATE, 0, 0.5)
        elasticity = _ask_float("Price elasticity coefficient", DEFAULT_PRICE_ELASTICITY, 0, 5)
        category_factor = _ask_float("Category influence factor", DEFAULT_CATEGORY_INFLUENCE_FACTOR, 0.1, 5)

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
            price_elasticity_coefficient=elasticity,
            category_influence_factor=category_factor,
        )
        self._print_validation_warnings(project)
        self.project = project
        self.prediction = None
        self.results = None
        print(f"Project '{project.name}' created. Remember to save it (option 3).")

    def load_project(self) -> None:
        print("\n-- Load project --")
        files = Project.list_saved_projects()
        if files:
            print("Saved projects:")
            for path in files:
                print(f"  - {path.stem}")
        target = _ask_text("Project name or JSON file path")
        self.project = Project.load(target)
        self.prediction = None
        self.results = None
        print(f"Loaded '{self.project.name}' from {self.project.file_path}")
        self._print_validation_warnings(self.project)

    def save_project(self) -> None:
        project = self._require_project()
        path = project.save()
        print(f"Project saved to {path}")

    def import_csv(self) -> None:
        print("\n-- Bulk import from CSV --")
        path = _ask_text("CSV file path", str(TEMPLATE_CSV_PATH))
        record = import_projects_from_csv(path)
        print(f"Import status: {record.status} ({len(record.projects)} project(s) imported)")
        for error in record.errors:
            print(f"  [error] {error}")
        if not record.projects:
            return
        for index, project in enumerate(record.projects, start=1):
            print(f"  {index}. {project.name} ({project.city}, {project.area})")
        if _ask_text("Save all imported projects as JSON? (y/n)", "y").lower().startswith("y"):
            for project in record.projects:
                saved = project.save()
                print(f"  saved {saved}")
        selection = _ask_float("Project index to work on", 1, 1, len(record.projects))
        self.project = record.projects[int(selection) - 1]
        self.prediction = None
        self.results = None
        print(f"Current project: {self.project.name}")

    def adjust_parameters(self) -> None:
        project = self._require_project()
        print("\n-- Adjust forecast parameters --")
        new_subsidy = _ask_float("Platform subsidy rate", project.platform_subsidy_rate, 0, 0.5)
        new_elasticity = _ask_float("Price elasticity coefficient", project.price_elasticity_coefficient, 0, 5)
        new_factor = _ask_float("Category influence factor", project.category_influence_factor, 0.1, 5)
        previous = (project.platform_subsidy_rate, project.price_elasticity_coefficient, project.category_influence_factor)
        project.platform_subsidy_rate = new_subsidy
        project.price_elasticity_coefficient = new_elasticity
        project.category_influence_factor = new_factor
        try:
            self._print_validation_warnings(project)
        except ValueError:
            project.platform_subsidy_rate, project.price_elasticity_coefficient, project.category_influence_factor = previous
            raise
        self.prediction = None
        self.results = None
        print("Parameters updated. Run analysis (option 6) to refresh results.")

    def run_analysis(self) -> dict:
        project = self._require_project()
        self._print_validation_warnings(project)
        prediction = predict_daily_orders(project)
        results = analyze_costs_and_profits(project, prediction)
        results.update(perform_sensitivity_analysis(project, results))
        self.prediction = prediction
        self.results = results

        print("\n-- Order volume forecast --")
        print(f"  Exposure prediction:        {prediction['exposure_prediction']:,.1f}")
        print(f"  In-store conversion rate:   {prediction['in_store_conversion_rate']:.2%}")
        print(f"  Order conversion rate:      {prediction['order_conversion_rate']:.2%}")
        print(f"  Average daily orders:       {prediction['average_daily_order_volume']:,.1f}")
        for period, avg in prediction["period_average_orders"].items():
            print(f"    {period:<8} fitted average: {avg:,.1f} orders/day")

        print("\n-- Key performance indicators --")
        print(f"  Customer unit price:        CNY {results['avg_item_price']:.2f}")
        print(f"  Gross profit margin:        {results['gross_profit_margin']:.2%}")
        print(f"  Net profit:                 CNY {results['net_profit']:,.2f} / month")
        payback = results["payback_period_months"]
        if payback >= NEVER_PAYS_BACK_MONTHS:
            print("  Payback period:             not reached")
        else:
            print(f"  Payback period:             {payback:.1f} months")

        print("\n-- Cost structure (monthly, CNY) --")
        for item in results["cost_items"]:
            print(f"  {item['name']:<24} {item['behavior']:<9} {item['monthly_amount']:>14,.2f}")

        print("\n-- Sensitivity ranking --")
        for rank, (name, impact) in enumerate(results["sensitivity_analysis"], start=1):
            print(f"  {rank:>2}. {name:<26} impact CNY {impact:,.2f}")

        print("\n-- Improvement suggestions --")
        for index, suggestion in enumerate(results["suggestions"], start=1):
            print(f"  {index}. {suggestion}")
        return results

    def export_report(self) -> None:
        project = self._require_project()
        results = self.results if self.results is not None else self.run_analysis()
        path = generate_md_report(project, results)
        print(f"Feasibility report written to {path}")

    def list_projects(self) -> None:
        print(f"\nProjects directory: {PROJECTS_DIR}")
        files = Project.list_saved_projects()
        if not files:
            print("  (no saved projects)")
        for path in files:
            modified = datetime.fromtimestamp(path.stat().st_mtime).strftime("%Y-%m-%d %H:%M")
            print(f"  - {path.stem}  (updated {modified})")

    # ------------------------------------------------------------- loop
    def run(self) -> None:
        handlers: dict[str, Callable[[], object]] = {
            "1": self.create_project,
            "2": self.load_project,
            "3": self.save_project,
            "4": self.import_csv,
            "5": self.adjust_parameters,
            "6": self.run_analysis,
            "7": self.export_report,
            "8": self.list_projects,
        }
        while True:
            print(MENU)
            choice = input("Select an option: ").strip()
            if choice == "0":
                print("Goodbye.")
                return
            handler = handlers.get(choice)
            if handler is None:
                print("Unknown option, please try again.")
                continue
            try:
                handler()
            except (ValueError, OSError, FileNotFoundError) as exc:
                print(f"Error: {exc}")


def main(argv: Optional[list[str]] = None) -> int:
    """Program entry point. Returns a process exit code."""
    app = ProjectCLI()
    try:
        app.run()
    except (EOFError, KeyboardInterrupt):
        print("\nExiting.")
    return 0
