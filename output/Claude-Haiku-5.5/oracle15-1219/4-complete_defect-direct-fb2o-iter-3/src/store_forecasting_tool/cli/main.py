"""Interactive command-line interface."""

from __future__ import annotations

import math
from typing import Callable, Dict, Optional

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.csv_importer import import_projects_from_csv
from ..core.project_io import TEMPLATE_CSV, list_projects, load_project, save_project
from ..core.project_models import Project, parse_category_text, parse_user_number
from ..core.settings import get_settings, update_settings
from ..core.validators import BENCHMARKS, validate_project
from .report_generator import generate_md_report

MENU = """
==== Satellite Store Business Planning and Forecasting System ====
 1. Create new project
 2. Load project
 3. Save current project
 4. Bulk import projects from CSV
 5. Adjust scenario parameters
 6. Run evaluation (KPIs, break-even, sensitivity)
 7. Export feasibility report (Markdown)
 8. Show saved projects and benchmarks
 0. Exit
"""


def _format_payback(months: float) -> str:
    return "Never (no payback)" if not math.isfinite(months) else f"{months:.1f} months"


class ForecastingCLI:
    """Menu-driven controller; input/output functions are injectable for testing."""

    def __init__(self, input_func: Callable[[str], str] = input,
                 output_func: Callable[[str], None] = print) -> None:
        self._input = input_func
        self._output = output_func
        self.project: Optional[Project] = None
        self.results: Optional[Dict] = None

    # ----- helpers -------------------------------------------------------
    def say(self, text: str = "") -> None:
        self._output(text)

    def ask(self, prompt: str, default: object = None) -> str:
        suffix = f" [{default}]" if default not in (None, "") else ""
        answer = self._input(f"{prompt}{suffix}: ").strip()
        if answer == "" and default is not None:
            return str(default)
        return answer

    def ask_float(self, prompt: str, default: Optional[float] = None,
                  low: Optional[float] = None, high: Optional[float] = None) -> float:
        while True:
            raw = self.ask(prompt, default)
            try:
                value = parse_user_number(raw)
            except ValueError:
                self.say("  Please enter a number (decimal or percentage such as 30%).")
                continue
            if (low is not None and value < low) or (high is not None and value > high):
                self.say(f"  Value must be between {low} and {high}.")
                continue
            return value

    def ask_yes_no(self, prompt: str, default: bool = False) -> bool:
        raw = self.ask(f"{prompt} (y/n)", "y" if default else "n").lower()
        return raw in ("y", "yes")

    def ask_categories(self) -> Dict[str, float]:
        while True:
            raw = self.ask("Category mix, e.g. main:0.6,drink:0.2,dessert:0.2")
            try:
                categories = parse_category_text(raw)
            except ValueError as exc:
                self.say(f"  {exc}")
                continue
            total = sum(categories.values())
            if abs(total - 1.0) > 0.02:
                self.say(f"  Warning: category ratios sum to {total:.1%}, expected 100%.")
            return categories

    def _require_project(self) -> Project:
        if self.project is None:
            raise RuntimeError("no project loaded; create, load or import a project first")
        return self.project

    # ----- main loop -----------------------------------------------------
    def run(self) -> None:
        handlers: Dict[str, Callable[[], None]] = {
            "1": self.create_project,
            "2": self.load_project_menu,
            "3": self.save_current,
            "4": self.import_csv,
            "5": self.adjust_settings,
            "6": self.evaluate,
            "7": self.export_report,
            "8": self.show_overview,
        }
        self.say(MENU)
        try:
            while True:
                choice = self.ask("Select option").strip()
                if choice == "0":
                    self.say("Goodbye.")
                    break
                handler = handlers.get(choice)
                if handler is None:
                    self.say(MENU)
                    continue
                try:
                    handler()
                except RuntimeError as exc:
                    self.say(f"Error: {exc}")
                except (ValueError, KeyError, FileNotFoundError, OSError) as exc:
                    self.say(f"Error: {exc}")
        except (EOFError, KeyboardInterrupt):
            self.say("\nExiting.")

    # ----- actions -------------------------------------------------------
    def create_project(self) -> None:
        self.say("\n== Create new project ==")
        name = self.ask("Project (store) name")
        if not name:
            self.say("A project name is required.")
            return
        city = self.ask("City")
        area = self.ask("Region / district")
        circle = self.ask(
            "Business circle type (commercial/office/residential/campus/tourist/"
            "transport_hub/community/suburban/other)", "commercial")
        longitude = self.ask_float("Longitude", 0.0, -180, 180)
        latitude = self.ask_float("Latitude", 0.0, -90, 90)
        categories = self.ask_categories()
        price = self.ask_float("Average item price", 30.0, 0.01)
        customers = self.ask_float("Daily customers passing the store", 800.0, 0)
        conversion = self.ask_float("Order conversion rate (0-1 or %)", 0.5, 0, 1)
        ingredient = self.ask_float("Ingredient cost ratio (0-1 or %)", 0.33, 0, 1)
        packaging = self.ask_float("Packaging cost ratio (0-1 or %)", 0.04, 0, 1)
        rent = self.ask_float("Monthly rent", 30000.0, 0)
        labor = self.ask_float("Monthly labor cost", 60000.0, 0)
        marketing = self.ask_float("Monthly marketing cost", 8000.0, 0)
        commission = self.ask_float("Delivery commission rate (0-1 or %)", 0.08, 0, 1)
        platform = self.ask_float("Platform fee rate (0-1 or %)", 0.06, 0, 1)
        investment = self.ask_float("Initial investment", 800000.0, 0)

        project = Project(
            name=name, city=city, area=area, business_circle_type=circle,
            longitude=longitude, latitude=latitude, categories=categories,
            avg_item_price=price, daily_customers=customers, conversion_rate=conversion,
            ingredient_cost_ratio=ingredient, packaging_cost_ratio=packaging,
            monthly_rent=rent, monthly_labor_cost=labor, monthly_marketing_cost=marketing,
            commission_rate=commission, platform_fee_rate=platform, initial_investment=investment,
        )
        errors, warnings = validate_project(project)
        for warning in warnings:
            self.say(f"  [warning] {warning}")
        if errors:
            for error in errors:
                self.say(f"  [error] {error}")
            self.say("Project not created.")
            return
        if warnings and not self.ask_yes_no("Continue with these warnings?", True):
            self.say("Project discarded.")
            return
        path = save_project(project)
        self.project = project
        self.results = None
        self.say(f"Project saved to {path}")

    def load_project_menu(self) -> None:
        names = list_projects()
        if names:
            self.say("Saved projects: " + ", ".join(names))
        name = self.ask("Project name or JSON path")
        if not name:
            self.say("No project selected.")
            return
        self.project = load_project(name)
        self.results = None
        self.say(f"Loaded project '{self.project.name}'.")

    def save_current(self) -> None:
        project = self._require_project()
        path = save_project(project)
        self.say(f"Project saved to {path}")

    def import_csv(self) -> None:
        path = self.ask("CSV file path", str(TEMPLATE_CSV))
        projects, messages = import_projects_from_csv(path)
        for message in messages:
            self.say(f"  {message}")
        if not projects:
            self.say("No valid projects were imported.")
            return
        for project in projects:
            save_project(project)
        self.project = projects[0]
        self.results = None
        self.say(f"Imported and saved {len(projects)} project(s); '{projects[0].name}' is now active.")

    def adjust_settings(self) -> None:
        settings = get_settings()
        self.say("\n== Scenario parameters ==")
        self.say(f"  Platform subsidy rate: {settings.subsidy_rate:.1%}")
        self.say(f"  Price elasticity: {settings.price_elasticity:.2f}")
        self.say(f"  Category influence factor: {settings.category_influence:.2f}")
        changes: Dict[str, float] = {}
        subsidy = self.ask("New subsidy rate (blank keeps current, e.g. 5%)")
        if subsidy:
            changes["subsidy_rate"] = parse_user_number(subsidy)
        elasticity = self.ask("New price elasticity (blank keeps current)")
        if elasticity:
            changes["price_elasticity"] = float(elasticity)
        influence = self.ask("New category influence factor (blank keeps current)")
        if influence:
            changes["category_influence"] = float(influence)
        if changes:
            update_settings(**changes)
            self.say("Scenario parameters updated.")
            self.results = None

    def _run_analysis(self) -> Dict:
        project = self._require_project()
        prediction = predict_daily_orders(project)
        results = analyze_costs_and_profits(project, prediction)
        sensitivity = perform_sensitivity_analysis(project, results)
        merged = {**results, **sensitivity}
        self.results = merged
        return merged

    def evaluate(self) -> None:
        project = self._require_project()
        results = self._run_analysis()
        self.say(f"\n== Evaluation: {project.name} ==")
        self.say(f"  Average daily orders:       {results['predicted_daily_orders']:.1f}")
        self.say(f"  Customer unit price:        {results['avg_item_price']:.2f}")
        self.say(f"  Gross profit margin:        {results['gross_profit_margin']:.2%}")
        self.say(f"  Net profit (monthly):       {results['net_profit']:,.2f}")
        self.say(f"  Payback period:             {_format_payback(results['payback_period_months'])}")
        be = results["break_even_daily_orders"]
        self.say(f"  Break-even daily orders:    {'n/a' if not math.isfinite(be) else f'{be:.1f}'}")
        self.say("\n  Sensitivity ranking (+10% change -> net profit impact):")
        for rank, (factor, impact) in enumerate(results["sensitivity_analysis"], start=1):
            self.say(f"    {rank:>2}. {factor:<26} {impact:+.2%}")
        self.say("\n  Suggestions:")
        for suggestion in results["suggestions"]:
            self.say(f"    - {suggestion}")

    def export_report(self) -> None:
        project = self._require_project()
        results = self._run_analysis()
        path = generate_md_report(project, results)
        self.say(f"Feasibility report written to {path}")

    def show_overview(self) -> None:
        self.say("\n== Saved projects ==")
        names = list_projects()
        self.say("  " + (", ".join(names) if names else "(none)"))
        self.say("\n== Industry benchmarks ==")
        for field_name, (low, high) in BENCHMARKS.items():
            self.say(f"  {field_name:<24} {low:.0%} - {high:.0%}")


def main() -> None:
    """Start the interactive command-line interface."""
    ForecastingCLI().run()
