"""Interactive command-line interface for the forecasting tool."""

from __future__ import annotations

import math
from dataclasses import replace

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.csv_import import TEMPLATE_PATH, import_projects_from_csv, parse_category_text
from ..core.project_io import PROJECTS_DIR, list_projects, load_project, save_project
from ..core.project_models import (
    DEFAULT_CATEGORY_INFLUENCE,
    DEFAULT_PRICE_ELASTICITY,
    DEFAULT_SUBSIDY_RATE,
    Project,
)
from ..core.validators import BUSINESS_CIRCLE_TYPES, check_project
from .report_generator import generate_md_report

MENU = """
==== Satellite Store Business Planning and Forecasting ====
 1. Create a new project
 2. Load a project (JSON)
 3. Save current project
 4. Import projects from CSV
 5. Adjust operational parameters
 6. Run forecast and cost analysis
 7. Export feasibility report (Markdown)
 8. Validate current project
 9. List saved projects
 0. Exit
"""


def _ask(prompt: str, default=None) -> str:
    suffix = f" [{default}]" if default is not None and default != "" else ""
    raw = input(f"{prompt}{suffix}: ").strip()
    if not raw and default is not None:
        return str(default)
    return raw


def _ask_number(prompt, default=None, minimum=None, maximum=None, ratio=False) -> float:
    while True:
        text = _ask(prompt, default).replace(",", "")
        is_percent = text.endswith("%")
        if is_percent:
            text = text[:-1].strip()
        try:
            value = float(text)
        except ValueError:
            print("Please enter a number.")
            continue
        if is_percent:
            value /= 100.0
        elif ratio and 1.0 < value <= 100.0:
            print(f"Interpreting {value} as {value}%.")
            value /= 100.0
        if minimum is not None and value < minimum:
            print(f"Value must be at least {minimum}.")
            continue
        if maximum is not None and value > maximum:
            print(f"Value must be at most {maximum}.")
            continue
        return value


def _ask_categories() -> dict:
    while True:
        raw = _ask("Category ratios as name:ratio, e.g. staple:0.5,side:0.3,beverage:0.2")
        try:
            return parse_category_text(raw)
        except ValueError as exc:
            print(f"Invalid input: {exc}")


def _fmt_payback(value: float) -> str:
    return "Never (no payback)" if not math.isfinite(value) else f"{value:.1f} months"


def _fmt_breakeven(value: float) -> str:
    return "Not reachable" if not math.isfinite(value) else f"{value:,.1f} orders/day"


class ForecastingCLI:
    """Menu-driven session holding the current project and analysis results."""

    def __init__(self) -> None:
        self.project: Project | None = None
        self.prediction: dict | None = None
        self.results: dict | None = None

    def run(self) -> int:
        actions = {
            "1": self.create_project,
            "2": self.load_project,
            "3": self.save_project,
            "4": self.import_csv,
            "5": self.adjust_parameters,
            "6": self.run_analysis,
            "7": self.export_report,
            "8": self.validate_project,
            "9": self.show_projects,
        }
        print("Satellite Store Business Planning and Forecasting System")
        while True:
            print(MENU)
            choice = _ask("Select an option")
            if choice == "0":
                print("Goodbye.")
                return 0
            action = actions.get(choice)
            if action is None:
                print("Unknown option, please try again.")
                continue
            try:
                action()
            except (ValueError, OSError) as exc:
                print(f"Error: {exc}")

    def _require_project(self) -> Project | None:
        if self.project is None:
            print("No project is loaded. Create, load or import a project first.")
            return None
        return self.project

    def _set_project(self, project: Project) -> None:
        self.project = project
        self.prediction = None
        self.results = None

    def _prompt_project(self) -> Project | None:
        name = _ask("Project (store) name")
        if not name:
            print("Name is required.")
            return None
        city = _ask("City")
        area = _ask("Region / district")
        print("Business district types: " + ", ".join(BUSINESS_CIRCLE_TYPES))
        circle = _ask("Business district type", "commercial")
        longitude = _ask_number("Longitude", minimum=-180, maximum=180)
        latitude = _ask_number("Latitude", minimum=-90, maximum=90)
        categories = _ask_categories()
        avg_price = _ask_number("Average item price", minimum=0.01)
        daily_customers = _ask_number("Daily passing customers (exposure)", minimum=0)
        conversion = _ask_number("In-store conversion rate (e.g. 15%)", ratio=True, minimum=0, maximum=1)
        ingredient = _ask_number("Ingredient cost ratio (e.g. 30%)", ratio=True, minimum=0, maximum=1)
        packaging = _ask_number("Packaging cost ratio (e.g. 4%)", ratio=True, minimum=0, maximum=1)
        rent = _ask_number("Monthly rent", minimum=0)
        labor = _ask_number("Monthly labor cost", minimum=0)
        marketing = _ask_number("Monthly marketing cost", minimum=0)
        commission = _ask_number("Delivery commission rate (e.g. 15%)", ratio=True, minimum=0, maximum=1)
        platform_fee = _ask_number("Platform / payment fee rate (e.g. 2%)", ratio=True, minimum=0, maximum=1)
        investment = _ask_number("Initial investment", minimum=0)
        subsidy = _ask_number("Platform subsidy rate", DEFAULT_SUBSIDY_RATE, ratio=True, minimum=0, maximum=1)
        elasticity = _ask_number("Price elasticity coefficient", DEFAULT_PRICE_ELASTICITY, minimum=0)
        influence = _ask_number("Category influence factor", DEFAULT_CATEGORY_INFLUENCE, minimum=0.01)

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
            subsidy_rate=subsidy,
            price_elasticity=elasticity,
            category_influence=influence,
        )
        errors, warnings = check_project(project)
        for warning in warnings:
            print(f"WARNING: {warning}")
        if errors:
            for error in errors:
                print(f"ERROR: {error}")
            return None
        return project

    def create_project(self) -> None:
        project = self._prompt_project()
        if project is None:
            return
        self._set_project(project)
        print(f"Project '{project.name}' created.")

    def load_project(self) -> None:
        print("Saved projects: " + (", ".join(list_projects()) or "(none)"))
        name = _ask("Project name or JSON file path")
        if not name:
            print("Nothing entered.")
            return
        project = load_project(name)
        self._set_project(project)
        print(f"Project '{project.name}' loaded.")

    def save_project(self) -> None:
        project = self._require_project()
        if project is None:
            return
        path = save_project(project)
        print(f"Project saved to {path}")

    def import_csv(self) -> None:
        path = _ask("CSV file path", str(TEMPLATE_PATH))
        projects = import_projects_from_csv(path)
        print(f"Imported {len(projects)} project(s) from {path}")
        for project in projects:
            print(
                f"  - {project.name}: city={project.city}, area={project.area}, "
                f"price={project.avg_item_price:,.2f}, traffic={project.daily_customers:,.0f}, "
                f"conversion={project.conversion_rate:.1%}, "
                f"investment={project.initial_investment:,.2f}"
            )
        if not projects:
            return
        if _ask("Save imported projects to the projects folder? (y/n)", "y").lower().startswith("y"):
            for project in projects:
                save_project(project)
            print(f"Saved to {PROJECTS_DIR}")
        self._set_project(projects[0])
        print(f"Current project set to '{projects[0].name}'.")

    def adjust_parameters(self) -> None:
        project = self._require_project()
        if project is None:
            return
        print("1. Platform subsidy rate")
        print("2. Price elasticity coefficient")
        print("3. Category influence factor")
        print("4. Category structure")
        choice = _ask("Select a parameter")
        if choice == "1":
            value = _ask_number("New platform subsidy rate", project.subsidy_rate, minimum=0, maximum=1, ratio=True)
            self._set_project(replace(project, subsidy_rate=value))
        elif choice == "2":
            value = _ask_number("New price elasticity", project.price_elasticity, minimum=0)
            self._set_project(replace(project, price_elasticity=value))
        elif choice == "3":
            value = _ask_number("New category influence factor", project.category_influence, minimum=0.01)
            self._set_project(replace(project, category_influence=value))
        elif choice == "4":
            value = _ask_categories()
            self._set_project(replace(project, categories=value))
        else:
            print("Unknown parameter.")
            return
        _, warnings = check_project(self.project)
        for warning in warnings:
            print(f"WARNING: {warning}")
        print("Parameter updated. Re-run the analysis to refresh the results.")

    def _compute(self) -> bool:
        project = self._require_project()
        if project is None:
            return False
        self.prediction = predict_daily_orders(project)
        results = analyze_costs_and_profits(project, self.prediction)
        results.update(perform_sensitivity_analysis(project, results))
        self.results = results
        return True

    def run_analysis(self) -> None:
        if not self._compute():
            return
        r = self.results
        print("\n--- Key performance indicators ---")
        print(f"Average daily orders     : {r['predicted_daily_orders']:,.1f}")
        print(f"Customer unit price      : {r['avg_item_price']:,.2f}")
        print(f"Gross profit margin      : {r['gross_profit_margin']:.1%}")
        print(f"Net profit (monthly)     : {r['net_profit']:,.2f}")
        print(f"Payback period           : {_fmt_payback(r['payback_period_months'])}")
        print(f"Break-even daily orders  : {_fmt_breakeven(r['break_even_daily_orders'])}")
        print("\n--- Sensitivity ranking (net profit change for +10%) ---")
        for rank, (name, impact) in enumerate(r["sensitivity_analysis"], start=1):
            print(f"{rank:>2}. {name:<24} {impact:+,.2f}")
        print("\n--- Suggestions ---")
        for tip in r["suggestions"]:
            print(f"- {tip}")

    def export_report(self) -> None:
        project = self._require_project()
        if project is None:
            return
        if self.results is None and not self._compute():
            return
        path = generate_md_report(project, self.results)
        print(f"Feasibility report written to {path}")

    def validate_project(self) -> None:
        project = self._require_project()
        if project is None:
            return
        errors, warnings = check_project(project)
        if not errors and not warnings:
            print("Project passed all checks.")
        for error in errors:
            print(f"ERROR: {error}")
        for warning in warnings:
            print(f"WARNING: {warning}")

    def show_projects(self) -> None:
        names = list_projects()
        print("Saved projects: " + (", ".join(names) if names else "(none)"))


def main() -> int:
    try:
        return ForecastingCLI().run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting.")
        return 0
