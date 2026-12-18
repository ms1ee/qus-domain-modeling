"""Interactive command-line interface for the store forecasting tool."""
from __future__ import annotations

from typing import Optional

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.csv_importer import import_projects_from_csv
from ..core.project_models import (
    PROJECTS_DIR,
    TEMPLATE_CSV,
    Project,
    list_projects,
    load_project,
    parse_categories_text,
    save_project,
)
from .report_generator import generate_md_report

MENU = """
==== Satellite Store Business Planning and Forecasting ====
 1. Create new project
 2. Load project
 3. Save current project
 4. Import projects from CSV (template: src/data/template.csv)
 5. Adjust forecast parameters (subsidy, elasticity, category factor)
 6. Show performance evaluation (KPIs, break-even, sensitivity)
 7. Export feasibility report (Markdown + charts)
 8. List saved projects
 9. Validate current project (ranges, consistency, benchmarks)
 0. Exit
"""


def _ask(prompt: str, default: Optional[str] = None) -> str:
    suffix = " [%s]" % default if default not in (None, "") else ""
    raw = input("%s%s: " % (prompt, suffix)).strip()
    if raw:
        return raw
    return default if default is not None else ""


def _ask_float(prompt: str, default: Optional[float] = None,
               lo: Optional[float] = None, hi: Optional[float] = None) -> float:
    default_text = None if default is None else str(default)
    while True:
        raw = _ask(prompt, default_text)
        try:
            value = float(raw)
        except ValueError:
            print("Please enter a number.")
            continue
        if lo is not None and value < lo:
            print("Value must be >= %s." % lo)
            continue
        if hi is not None and value > hi:
            print("Value must be <= %s." % hi)
            continue
        return value


class ForecastingCLI:
    """Menu-driven session holding the currently loaded project."""

    def __init__(self) -> None:
        self.project: Optional[Project] = None

    # ------------------------------------------------------------------ helpers
    def _require_project(self) -> Optional[Project]:
        if self.project is None:
            print("No project loaded. Create, load or import a project first.")
        return self.project

    @staticmethod
    def _print_validation(project: Project) -> bool:
        errors, warnings = project.validate()
        for message in errors:
            print("[ERROR] " + message)
        for message in warnings:
            print("[WARNING] " + message)
        if not errors and not warnings:
            print("Validation passed with no warnings.")
        return not errors

    # ------------------------------------------------------------------ actions
    def create_project(self) -> None:
        print("\n-- Create new project --")
        name = _ask("Project name")
        city = _ask("City", "")
        area = _ask("Region / area", "")
        circle = _ask("Business district type (commercial/office/university/residential/"
                      "tourist/transport hub/mixed)", "commercial")
        longitude = _ask_float("Longitude", 116.40, -180, 180)
        latitude = _ask_float("Latitude", 39.90, -90, 90)
        cats_text = _ask("Category mix (e.g. meal:0.6,drink:0.2,snack:0.2)",
                         "meal:0.6,drink:0.2,snack:0.2")
        try:
            categories = parse_categories_text(cats_text)
        except ValueError as exc:
            print(exc)
            return
        avg_price = _ask_float("Average item price", 35.0, 0.01, 10000)
        daily_customers = _ask_float("Daily exposure (passing customers)", 800, 0)
        conversion = _ask_float("Order conversion rate (0-1)", 0.45, 0, 1)
        ingredient = _ask_float("Ingredient cost ratio (0-1)", 0.32, 0, 1)
        packaging = _ask_float("Packaging cost ratio (0-1)", 0.03, 0, 1)
        rent = _ask_float("Monthly rent", 30000, 0)
        labor = _ask_float("Monthly labor cost", 45000, 0)
        marketing = _ask_float("Monthly marketing cost", 8000, 0)
        commission = _ask_float("Commission rate (0-1)", 0.10, 0, 1)
        platform_fee = _ask_float("Platform fee rate (0-1)", 0.03, 0, 1)
        investment = _ask_float("Initial investment", 600000, 0)
        subsidy = _ask_float("Platform subsidy rate (0-0.5)", 0.05, 0, 0.5)
        elasticity = _ask_float("Price elasticity coefficient", 1.5, 0, 10)
        cat_factor = _ask_float("Category influence factor", 1.0, 0.1, 5.0)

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
            category_influence_factor=cat_factor,
        )
        if not self._print_validation(project):
            print("Project not accepted. Please create it again with valid values.")
            return
        self.project = project
        print("Project '%s' created. Save it with option 3." % name)

    def load_project_action(self) -> None:
        names = list_projects()
        if names:
            print("Saved projects: " + ", ".join(names))
        else:
            print("No saved projects found in %s" % PROJECTS_DIR)
        name = _ask("Project name or JSON file path")
        if not name:
            return
        try:
            self.project = load_project(name)
        except (FileNotFoundError, ValueError, KeyError) as exc:
            print("Failed to load project: %s" % exc)
            return
        print("Loaded project '%s'." % self.project.name)
        self._print_validation(self.project)

    def save_project_action(self) -> None:
        project = self._require_project()
        if project is None:
            return
        try:
            path = save_project(project)
        except ValueError as exc:
            print("Save failed: %s" % exc)
            return
        print("Saved to %s" % path)

    def import_csv_action(self) -> None:
        path_text = _ask("CSV file path", str(TEMPLATE_CSV))
        try:
            projects = import_projects_from_csv(path_text and __import__("pathlib").Path(path_text))
        except (OSError, ValueError) as exc:
            print("Import failed: %s" % exc)
            return
        imported = 0
        for project in projects:
            print("\nProject: %s" % project.name)
            if not self._print_validation(project):
                print("Skipped due to validation errors.")
                continue
            try:
                save_project(project)
                imported += 1
                if self.project is None:
                    self.project = project
            except ValueError as exc:
                print("Skipped: %s" % exc)
        print("Imported %d of %d project(s)." % (imported, len(projects)))

    def adjust_parameters_action(self) -> None:
        project = self._require_project()
        if project is None:
            return
        project.platform_subsidy_rate = _ask_float(
            "Platform subsidy rate (0-0.5)", project.platform_subsidy_rate, 0, 0.5)
        project.price_elasticity = _ask_float(
            "Price elasticity coefficient", project.price_elasticity, 0, 10)
        project.category_influence_factor = _ask_float(
            "Category influence factor", project.category_influence_factor, 0.1, 5.0)
        change = _ask("Edit category mix? (y/n)", "n")
        if change.lower().startswith("y"):
            try:
                new_cats = parse_categories_text(_ask("Category mix", ",".join(
                    "%s:%s" % (k, v) for k, v in project.categories.items())))
                if new_cats:
                    project.categories = new_cats
            except ValueError as exc:
                print(exc)
        self._print_validation(project)

    def show_evaluation_action(self) -> None:
        project = self._require_project()
        if project is None:
            return
        prediction = predict_daily_orders(project)
        results = analyze_costs_and_profits(project, prediction)
        sensitivity = perform_sensitivity_analysis(project, results)

        print("\n-- Key performance indicators --")
        print("Average daily orders   : %.1f" % results["predicted_daily_orders"])
        print("Customer unit price    : %.2f" % results["avg_item_price"])
        print("Gross profit margin    : %.1f%%" % results["gross_profit_margin"])
        print("Net profit (monthly)   : %.2f" % results["net_profit"])
        payback = results["payback_period_months"]
        print("Payback period         : %s" % (
            "not reached under current assumptions" if payback < 0 else "%.1f months" % payback))
        be = results["break_even_daily_orders"]
        print("Break-even orders/day  : %s" % (
            "not reachable" if be < 0 else "%.1f" % be))

        print("\n-- Time-period order curve (orders/day) --")
        for label, value in prediction["weekly_curve"].items():
            print("  %s: %.1f" % (label, value))
        print("  Weekday avg: %.1f | Weekend avg: %.1f | Holiday: %.1f" % (
            prediction["weekday_orders"], prediction["weekend_orders"],
            prediction["holiday_orders"]))

        print("\n-- Sensitivity ranking (net profit swing for +/-10%) --")
        for rank, (factor, swing) in enumerate(sensitivity["sensitivity_analysis"], start=1):
            print("  %d. %s: %.2f" % (rank, factor, swing))

        print("\n-- Optimization suggestions --")
        for index, text in enumerate(sensitivity["suggestions"], start=1):
            print("  %d. %s" % (index, text))

    def export_report_action(self) -> None:
        project = self._require_project()
        if project is None:
            return
        prediction = predict_daily_orders(project)
        results = analyze_costs_and_profits(project, prediction)
        merged = dict(results)
        merged.update(perform_sensitivity_analysis(project, results))
        path = generate_md_report(project, merged)
        print("Feasibility report written to: %s" % path)

    def list_projects_action(self) -> None:
        names = list_projects()
        if not names:
            print("No saved projects in %s" % PROJECTS_DIR)
        for name in names:
            print(" - " + name)

    def validate_action(self) -> None:
        project = self._require_project()
        if project is None:
            return
        self._print_validation(project)

    # ------------------------------------------------------------------ loop
    def run(self) -> None:
        actions = {
            "1": self.create_project,
            "2": self.load_project_action,
            "3": self.save_project_action,
            "4": self.import_csv_action,
            "5": self.adjust_parameters_action,
            "6": self.show_evaluation_action,
            "7": self.export_report_action,
            "8": self.list_projects_action,
            "9": self.validate_action,
        }
        while True:
            print(MENU)
            choice = input("Select an option: ").strip()
            if choice == "0":
                print("Goodbye.")
                return
            action = actions.get(choice)
            if action is None:
                print("Unknown option.")
                continue
            try:
                action()
            except (ValueError, OSError) as exc:
                print("Error: %s" % exc)


def main(argv: Optional[list] = None) -> int:
    ForecastingCLI().run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
