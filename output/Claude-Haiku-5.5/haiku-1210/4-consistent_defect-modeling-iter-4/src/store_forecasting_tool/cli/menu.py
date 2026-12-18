"""Interactive command-line menu for the store forecasting tool."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import (
    DEFAULT_CATEGORY_INFLUENCE,
    DEFAULT_PRICE_ELASTICITY,
    DEFAULT_SUBSIDY_RATE,
    run_forecast,
)
from ..core.benchmarks import get_benchmarks
from ..core.csv_importer import read_projects_from_csv
from ..core.paths import TEMPLATE_PATH
from ..core.project_models import Project
from ..core.project_storage import list_project_files, load_project, save_project
from ..core.validation import validate_project
from .report_generator import EVALUATION_DIR, generate_md_report

MENU = """
==== Satellite Store Business Planning & Forecasting ====
1. Create a new project
2. Load a project (JSON)
3. Save current project (JSON)
4. Import projects from CSV (template: src/data/template.csv)
5. Adjust forecast parameters (subsidy, elasticity, category influence)
6. Run forecast & cost analysis
7. Show industry benchmarks
8. Export Markdown feasibility report
0. Exit
"""


def _ask_text(prompt: str, default: Optional[str] = None) -> str:
    while True:
        suffix = f" [{default}]" if default else ""
        raw = input(f"{prompt}{suffix}: ").strip()
        if not raw and default:
            return default
        if raw:
            return raw
        print("A value is required.")


def _ask_number(
    prompt: str,
    low: float,
    high: float,
    default: Optional[float] = None,
    percent: bool = False,
) -> float:
    """Ask for a number. Bounds and default are in entered units (percent if percent=True)."""
    default_text = None if default is None else f"{default:g}"
    while True:
        raw = _ask_text(prompt, default_text)
        try:
            value = float(raw)
        except ValueError:
            print("Please enter a numeric value.")
            continue
        if not low <= value <= high:
            print(f"Value must be between {low:g} and {high:g}.")
            continue
        return value / 100.0 if percent else value


def _ask_categories() -> Dict[str, float]:
    while True:
        raw = _ask_text("Category shares in % (e.g. Drink:30,Meal:50,Dessert:20)")
        try:
            result: Dict[str, float] = {}
            for part in raw.split(","):
                name, _, share = part.partition(":")
                name = name.strip()
                if not name or not share.strip():
                    raise ValueError("each entry must be Name:percent")
                result[name] = float(share) / 100.0
        except ValueError as exc:
            print(f"Invalid input: {exc}")
            continue
        total = sum(result.values())
        if abs(total - 1.0) > 0.01:
            print(f"Shares sum to {total * 100:.1f}%, they must sum to 100%.")
            continue
        return result


def _print_validation(errors: List[str], warnings: List[str]) -> None:
    for message in errors:
        print(f"  [ERROR] {message}")
    for message in warnings:
        print(f"  [WARNING] {message}")


class MenuApp:
    """Stateful interactive application."""

    def __init__(self) -> None:
        self.project: Optional[Project] = None
        self.settings: Dict[str, float] = {
            "subsidy_rate": DEFAULT_SUBSIDY_RATE,
            "price_elasticity": DEFAULT_PRICE_ELASTICITY,
            "category_influence": DEFAULT_CATEGORY_INFLUENCE,
        }
        self.imported: List[Project] = []

    def run(self) -> None:
        actions = {
            "1": self.create_project,
            "2": self.load_project,
            "3": self.save_project,
            "4": self.import_csv,
            "5": self.adjust_parameters,
            "6": self.run_analysis,
            "7": self.show_benchmarks,
            "8": self.export_report,
        }
        while True:
            print(MENU)
            choice = input("Select an option: ").strip()
            if choice == "0":
                print("Goodbye.")
                return
            action = actions.get(choice)
            if action is None:
                print("Unknown option, please try again.")
                continue
            try:
                action()
            except (ValueError, KeyError, OSError) as exc:
                print(f"Error: {exc}")

    def _require_project(self) -> Optional[Project]:
        if self.project is None:
            print("No project is loaded. Create, load or import a project first.")
        return self.project

    def _evaluate(self, project: Project) -> Dict[str, Any]:
        prediction = run_forecast(project, **self.settings)
        return analyze_costs_and_profits(project, prediction)

    def create_project(self) -> None:
        print("\n--- New project ---")
        name = _ask_text("Store name")
        city = _ask_text("City")
        area = _ask_text("Region / area")
        circle = _ask_text(
            "Business district type (CBD, Office, Mall, Street, Residential, University, Transit, Scenic)"
        )
        longitude = _ask_number("Longitude", -180, 180)
        latitude = _ask_number("Latitude", -90, 90)
        categories = _ask_categories()
        avg_price = _ask_number("Average item price (CNY)", 1, 2000)
        daily_customers = _ask_number("Daily passing customers in the area", 0, 1_000_000)
        conversion = _ask_number("Order conversion rate (%)", 0.01, 100, default=30, percent=True)
        ingredient = _ask_number("Ingredient cost ratio (% of item price)", 0, 100, default=30, percent=True)
        packaging = _ask_number("Packaging cost ratio (% of item price)", 0, 50, default=5, percent=True)
        rent = _ask_number("Monthly rent (CNY)", 0, 10_000_000, default=30000)
        labor = _ask_number("Monthly core labour cost (CNY)", 0, 10_000_000, default=60000)
        marketing = _ask_number("Monthly marketing cost (CNY)", 0, 10_000_000, default=5000)
        commission = _ask_number("Commission rate (%)", 0, 50, default=0, percent=True)
        platform = _ask_number("Delivery platform fee rate (%)", 0, 50, default=18, percent=True)
        investment = _ask_number("Initial investment (CNY)", 0, 100_000_000, default=500000)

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
            platform_fee_rate=platform,
            initial_investment=investment,
        )
        errors, warnings = validate_project(project)
        _print_validation(errors, warnings)
        if errors:
            print("Project was not created. Please re-enter the data.")
            return
        self.project = project
        print(f"Project '{name}' created and set as the current project.")

    def load_project(self) -> None:
        files = list_project_files()
        if files:
            print("Available project files:")
            for path in files:
                print(f"  - {path.stem}")
        name = _ask_text("Project name or JSON path")
        self.project = load_project(name)
        print(f"Project '{self.project.name}' loaded.")

    def save_project(self) -> None:
        project = self._require_project()
        if project is None:
            return
        path = save_project(project)
        print(f"Project saved to {path}")

    def import_csv(self) -> None:
        path = _ask_text("CSV file path", str(TEMPLATE_PATH))
        projects = read_projects_from_csv(path)
        if not projects:
            print("No projects found in the CSV file.")
            return
        print("Extracted key metrics:")
        for index, project in enumerate(projects, 1):
            results = self._evaluate(project)
            print(
                f"  {index}. {project.name}: orders/day {results['predicted_daily_orders']:.1f}, "
                f"net profit {results['net_profit']:,.2f}/month, "
                f"payback {results['payback_period_months']}"
            )
        self.imported = projects
        if _ask_text("Save all imported projects as JSON? (y/n)", "n").lower().startswith("y"):
            for project in projects:
                print(f"  saved {save_project(project)}")
        index = int(_ask_number("Select the project index to work on", 1, len(projects), default=1))
        self.project = projects[index - 1]
        print(f"Project '{self.project.name}' set as the current project.")

    def adjust_parameters(self) -> None:
        print("\n--- Forecast parameters ---")
        self.settings["subsidy_rate"] = _ask_number(
            "Platform subsidy rate (%)", 0, 50, default=self.settings["subsidy_rate"] * 100, percent=True
        )
        self.settings["price_elasticity"] = _ask_number(
            "Price elasticity coefficient", 0.1, 10, default=self.settings["price_elasticity"]
        )
        self.settings["category_influence"] = _ask_number(
            "Category influence factor", 0.1, 3.0, default=self.settings["category_influence"]
        )
        print("Forecast parameters updated.")

    def _print_kpis(self, results: Dict[str, Any]) -> None:
        print("\n--- Key performance indicators ---")
        print(f"Average daily orders      : {results['predicted_daily_orders']:.1f}")
        print(f"Customer unit price (CNY) : {results['avg_item_price']:.2f}")
        print(f"Gross profit margin       : {results['gross_profit_margin'] * 100:.2f}%")
        print(f"Net profit (CNY/month)    : {results['net_profit']:,.2f}")
        payback = results["payback_period_months"]
        payback_text = f"{payback:.1f} months" if payback != float("inf") else "Not paid back"
        print(f"Payback period            : {payback_text}")
        be = results["break_even_daily_orders"]
        be_text = f"{be:.1f} orders/day" if be != float("inf") else "Not reachable"
        print(f"Break-even volume         : {be_text}")
        for note in results.get("tier_notes", []):
            print(f"Cost tier applied         : {note}")

    def run_analysis(self) -> None:
        project = self._require_project()
        if project is None:
            return
        results = self._evaluate(project)
        results.update(perform_sensitivity_analysis(project, results))
        self._print_kpis(results)

        print("\n--- Sensitivity ranking (net profit swing, CNY/month) ---")
        for rank, (name, impact) in enumerate(results["sensitivity_analysis"], 1):
            print(f"{rank:>2}. {name:<24} {impact:,.2f}")

        print("\n--- Improvement suggestions ---")
        for index, suggestion in enumerate(results["suggestions"], 1):
            print(f"{index}. {suggestion}")

    def show_benchmarks(self) -> None:
        print("\n--- Industry benchmarks ---")
        for item in get_benchmarks():
            print(f"{item.metric_name:<24} {item.value}")

    def export_report(self) -> None:
        project = self._require_project()
        if project is None:
            return
        results = self._evaluate(project)
        results.update(perform_sensitivity_analysis(project, results))
        report_path = generate_md_report(project, results)
        print(f"Feasibility report written to: {report_path}")
        print(f"Break-even chart written to: {EVALUATION_DIR / (project.name + '_break_even_chart.png')}")


def main() -> None:
    """Run the interactive command-line application."""
    MenuApp().run()
