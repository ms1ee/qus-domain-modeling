"""Interactive command-line interface for the store planning and forecasting tool."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Callable

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.csv_importer import TEMPLATE_PATH, import_projects_from_csv
from ..core.project_io import list_projects, load_project, save_project
from ..core.project_models import Project, parse_category_string, parse_number
from .report_generator import generate_md_report

MENU = """
==== Satellite Store Business Planning and Forecasting ====
 1. Create new project
 2. Load project (JSON)
 3. Save current project (JSON)
 4. Import projects from CSV
 5. Run order forecast and cost/profit analysis
 6. Adjust forecasting parameters
 7. Export Markdown feasibility report
 8. Show current project
 0. Exit
"""

CIRCLE_TYPES = "core, mature, residential, office, campus, scenic, transport, other"


class CommandLineApp:
    """Menu-driven application. Input and output functions are injectable for scripting."""

    def __init__(
        self,
        input_func: Callable[[str], str] = input,
        output_func: Callable[..., None] = print,
    ) -> None:
        self._input = input_func
        self._print = output_func
        self.project: Project | None = None
        self.prediction: dict | None = None
        self.results: dict | None = None

    # ----------------------------------------------------------- input helpers
    def _ask(self, prompt: str, default: object | None = None) -> str:
        suffix = f" [{default}]" if default is not None and default != "" else ""
        answer = self._input(f"{prompt}{suffix}: ").strip()
        if answer == "" and default is not None:
            return str(default)
        return answer

    def _ask_number(
        self,
        prompt: str,
        default: float | None = None,
        low: float | None = None,
        high: float | None = None,
        integer: bool = False,
    ) -> float:
        while True:
            raw = self._ask(prompt, default)
            try:
                value = parse_number(raw)
            except ValueError:
                self._print("  Please enter a number (decimal or percent, e.g. 0.3 or 30%).")
                continue
            if integer:
                if not float(value).is_integer():
                    self._print("  Please enter a whole number.")
                    continue
                value = int(value)
            if low is not None and value < low:
                self._print(f"  Value must be >= {low}.")
                continue
            if high is not None and value > high:
                self._print(f"  Value must be <= {high}.")
                continue
            return value

    def _ask_categories(self) -> dict[str, float]:
        while True:
            raw = self._ask("Category composition (e.g. Rice:0.5,Noodles:0.3,Drinks:0.2)")
            try:
                return parse_category_string(raw)
            except ValueError as exc:
                self._print(f"  {exc}")

    def _print_warnings(self, project: Project) -> None:
        warnings = project.consistency_warnings()
        if warnings:
            self._print("Consistency / benchmark prompts:")
            for warning in warnings:
                self._print(f"  - {warning}")
        else:
            self._print("All inputs are within benchmark ranges.")

    def _require_project(self) -> bool:
        if self.project is None:
            self._print("No active project. Create, load or import a project first.")
            return False
        return True

    # ------------------------------------------------------------- actions
    def create_project(self) -> None:
        self._print("\n== Create new project ==")
        name = self._ask("Project name")
        city = self._ask("City")
        area = self._ask("Region / area")
        self._print(f"Business circle types: {CIRCLE_TYPES}")
        circle = self._ask("Business circle type", "mature")
        longitude = self._ask_number("Longitude", 116.4, -180, 180)
        latitude = self._ask_number("Latitude", 39.9, -90, 90)
        categories = self._ask_categories()
        avg_price = self._ask_number("Average item price (CNY)", 35, 0.01, 1000)
        daily_customers = self._ask_number("Daily exposed customers", 800, 0)
        conversion = self._ask_number("In-store conversion rate (0-1 or %)", 0.3, 0, 1)
        ingredient = self._ask_number("Ingredient cost ratio (0-1 or %)", 0.3, 0, 0.99)
        packaging = self._ask_number("Packaging cost ratio (0-1 or %)", 0.04, 0, 0.99)
        rent = self._ask_number("Monthly rent (CNY)", 25000, 0)
        labor = self._ask_number("Monthly labor cost (CNY)", 45000, 0)
        marketing = self._ask_number("Monthly marketing cost (CNY)", 5000, 0)
        commission = self._ask_number("Commission rate (0-1 or %)", 0.10, 0, 0.99)
        platform_fee = self._ask_number("Platform fee rate (0-1 or %)", 0.01, 0, 0.99)
        investment = self._ask_number("Initial investment (CNY)", 300000, 0)
        try:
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
            )
        except ValueError as exc:
            self._print(f"Invalid project: {exc}")
            return
        self.project = project
        self.prediction = None
        self.results = None
        self._print(f"Project '{project.name}' created.")
        self._print_warnings(project)

    def load_project_action(self) -> None:
        names = list_projects()
        if names:
            self._print("Saved projects: " + ", ".join(names))
        else:
            self._print("No saved projects found in src/data/projects/.")
        name = self._ask("Project name or JSON path")
        if not name:
            return
        self.project = load_project(name)
        self.prediction = None
        self.results = None
        self._print(f"Loaded project '{self.project.name}'.")
        self._print_warnings(self.project)

    def save_project_action(self) -> None:
        if not self._require_project():
            return
        path = save_project(self.project)
        self._print(f"Project saved to {path}")

    def import_csv_action(self) -> None:
        path_text = self._ask("CSV file path", str(TEMPLATE_PATH))
        projects, errors = import_projects_from_csv(Path(path_text))
        for error in errors:
            self._print(f"  skipped {error}")
        if not projects:
            self._print("No valid rows were imported.")
            return
        self._print(f"Imported {len(projects)} project(s):")
        for index, project in enumerate(projects, start=1):
            self._print(f"  {index}. {project.name} ({project.city}, {project.area})")
        choice = int(self._ask_number("Select the project number to activate", 1, 1, len(projects), integer=True))
        self.project = projects[choice - 1]
        self.prediction = None
        self.results = None
        self._print(f"Active project: '{self.project.name}'")
        self._print_warnings(self.project)
        if self._ask("Save all imported projects as JSON? (y/n)", "n").lower().startswith("y"):
            for project in projects:
                save_project(project)
            self._print("All imported projects saved.")

    def run_analysis(self) -> None:
        if not self._require_project():
            return
        prediction = predict_daily_orders(self.project)
        analysis = analyze_costs_and_profits(self.project, prediction)
        sensitivity = perform_sensitivity_analysis(self.project, analysis)
        self.prediction = prediction
        self.results = {**analysis, **sensitivity}
        self._print_kpis(self.results)

    def _print_kpis(self, results: dict) -> None:
        payback = results["payback_period_months"]
        payback_text = "not paid back" if math.isinf(payback) else f"{payback:.1f} months"
        self._print("\n-- Key performance indicators --")
        self._print(f"  Average daily orders     : {results['predicted_daily_orders']:.1f}")
        self._print(f"  Customer unit price      : {results['avg_item_price']:.2f} CNY")
        self._print(f"  Gross profit margin      : {results['gross_profit_margin']:.1%}")
        self._print(f"  Monthly net profit       : {results['net_profit']:,.2f} CNY")
        self._print(f"  Payback period           : {payback_text}")
        self._print(f"  Break-even daily orders  : "
                    f"{'n/a' if math.isinf(results['break_even_daily_orders']) else format(results['break_even_daily_orders'], '.1f')}")
        self._print("-- Sensitivity ranking (+10% change in driver) --")
        for factor, impact in results["sensitivity_analysis"]:
            self._print(f"  {factor:<25}: {impact:+.2f}%")
        self._print("-- Suggestions --")
        for suggestion in results["suggestions"]:
            self._print(f"  - {suggestion}")

    def adjust_parameters(self) -> None:
        if not self._require_project():
            return
        project = self.project
        previous = (
            project.platform_subsidy_rate,
            project.price_elasticity,
            project.category_influence_factor,
        )
        project.platform_subsidy_rate = self._ask_number(
            "Platform subsidy rate (0-0.5 or %)", project.platform_subsidy_rate, 0, 0.5
        )
        project.price_elasticity = self._ask_number("Price elasticity coefficient", project.price_elasticity, 0, 5)
        project.category_influence_factor = self._ask_number(
            "Category influence factor", project.category_influence_factor, 0.01, 3
        )
        try:
            project.validate()
        except ValueError as exc:
            self._print(f"Parameters rejected: {exc}")
            (project.platform_subsidy_rate, project.price_elasticity, project.category_influence_factor) = previous
            return
        self.results = None
        self.prediction = None
        self._print("Parameters updated. Run the analysis again to refresh the results.")

    def export_report(self) -> None:
        if not self._require_project():
            return
        if self.results is None:
            self.run_analysis()
        path = generate_md_report(self.project, self.results)
        self._print(f"Feasibility report written to {path}")

    def show_project(self) -> None:
        if not self._require_project():
            return
        for field_name in Project.FIELDS:
            self._print(f"  {field_name:<28}: {getattr(self.project, field_name)}")

    # ----------------------------------------------------------- main loop
    def run(self) -> None:
        actions: dict[str, Callable[[], None]] = {
            "1": self.create_project,
            "2": self.load_project_action,
            "3": self.save_project_action,
            "4": self.import_csv_action,
            "5": self.run_analysis,
            "6": self.adjust_parameters,
            "7": self.export_report,
            "8": self.show_project,
        }
        while True:
            self._print(MENU)
            try:
                choice = self._ask("Select an option")
            except EOFError:
                self._print("\nExiting.")
                break
            if choice == "0":
                self._print("Goodbye.")
                break
            action = actions.get(choice)
            if action is None:
                self._print("Unknown option.")
                continue
            try:
                action()
            except (OSError, ValueError, KeyError) as exc:
                self._print(f"Error: {exc}")
            except EOFError:
                self._print("\nExiting.")
                break


def main() -> None:
    """Entry point for the interactive command-line tool."""
    CommandLineApp().run()


if __name__ == "__main__":
    main()
