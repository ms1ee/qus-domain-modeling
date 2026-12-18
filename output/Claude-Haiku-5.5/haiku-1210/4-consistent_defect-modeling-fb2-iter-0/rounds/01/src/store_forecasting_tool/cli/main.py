"""Interactive command-line interface for the store planning system."""

from __future__ import annotations

from typing import Any, Callable, Optional

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.bulk_import import import_projects_from_csv
from ..core.project_models import (
    BUSINESS_CIRCLE_TYPES,
    PARAMETER_ORDER,
    PROJECTS_DIR,
    RULES_BY_NAME,
    TEMPLATE_CSV_PATH,
    Project,
    get_benchmark,
    list_project_files,
    parse_category_text,
)
from .report_generator import EVALUATION_DIR, generate_md_report

MENU = """
========== Satellite Store Planning ==========
 1. Create a new project
 2. Load a project (JSON)
 3. Save the current project (JSON)
 4. Import projects from CSV
 5. Adjust forecast parameters
 6. Run forecast and show KPIs
 7. Show break-even analysis and sensitivity ranking
 8. Export feasibility report (Markdown)
 9. Show validation results
 0. Exit
==============================================="""

EXAMPLE_DEFAULTS: dict[str, float] = {
    "longitude": 121.47,
    "latitude": 31.23,
    "avg_item_price": 35.0,
    "daily_customers": 800.0,
    "conversion_rate": 0.30,
    "ingredient_cost_ratio": 0.32,
    "packaging_cost_ratio": 0.04,
    "monthly_rent": 40000.0,
    "monthly_labor_cost": 60000.0,
    "monthly_marketing_cost": 8000.0,
    "commission_rate": 0.06,
    "platform_fee_rate": 0.02,
    "initial_investment": 600000.0,
}

PROMPT_LABELS: dict[str, str] = {
    "longitude": "Longitude",
    "latitude": "Latitude",
    "avg_item_price": "Average item price (currency units)",
    "daily_customers": "Daily customer traffic (passers-by)",
    "conversion_rate": "In-store conversion rate (0-1)",
    "ingredient_cost_ratio": "Ingredient cost ratio (0-1)",
    "packaging_cost_ratio": "Packaging cost ratio (0-1)",
    "monthly_rent": "Monthly rent",
    "monthly_labor_cost": "Monthly core personnel salaries",
    "monthly_marketing_cost": "Monthly promotion expenses",
    "commission_rate": "Platform commission rate (0-1)",
    "platform_fee_rate": "Platform service fee rate (0-1)",
    "initial_investment": "Initial investment",
    "platform_subsidy_rate": "Platform subsidy rate (0-1)",
    "price_elasticity": "Price elasticity coefficient",
    "category_influence_factor": "Category influence factor",
}


class ConsoleApp:
    """Holds the session state and dispatches menu actions."""

    def __init__(self) -> None:
        self.project: Optional[Project] = None
        self.analysis: Optional[dict[str, Any]] = None

    # ------------------------------------------------------------- input helpers
    @staticmethod
    def _ask(prompt: str, default: Any = None) -> str:
        suffix = f" [{default}]" if default not in (None, "") else ""
        raw = input(f"{prompt}{suffix}: ").strip()
        if raw == "" and default is not None:
            return str(default)
        return raw

    def _ask_float(self, name: str, default: Optional[float] = None) -> float:
        label = PROMPT_LABELS.get(name, name)
        rule = RULES_BY_NAME.get(name)
        while True:
            raw = self._ask(label, default)
            try:
                value = float(raw)
            except ValueError:
                print("Please enter a number.")
                continue
            if rule and not (rule.minValue <= value <= rule.maxValue):
                print(f"Value must be between {rule.minValue} and {rule.maxValue}.")
                continue
            return value

    # ------------------------------------------------------------------- actions
    def create_project(self) -> None:
        name = self._ask("Project (store) name")
        if not name:
            print("A name is required.")
            return
        city = self._ask("City")
        area = self._ask("Region (area)")
        print("Business district types: " + ", ".join(BUSINESS_CIRCLE_TYPES))
        circle = self._ask("Business district type", "core_commercial")

        categories: dict[str, float] = {}
        while True:
            try:
                categories = parse_category_text(self._ask("Category proportions (e.g. Rice:0.5,Noodles:0.3,Drinks:0.2)"))
                break
            except ValueError as exc:
                print(f"Invalid categories: {exc}")

        values = {n: self._ask_float(n, EXAMPLE_DEFAULTS[n]) for n in EXAMPLE_DEFAULTS}
        project = Project(
            name=name,
            city=city,
            area=area,
            business_circle_type=circle,
            categories=categories,
            **values,
        )
        self._report_validation(project)
        errors, _ = project.validate()
        if errors and self._ask("Keep this project despite errors? (y/n)", "n").lower() != "y":
            print("Project discarded.")
            return
        self.project = project
        self.analysis = None
        print(f"Project '{name}' created.")

    def load_project(self) -> None:
        files = list_project_files()
        if not files:
            print(f"No project files found in {PROJECTS_DIR}.")
            return
        for i, path in enumerate(files, start=1):
            print(f"{i}. {path.name}")
        choice = self._ask("Select project number")
        try:
            path = files[int(choice) - 1]
        except (ValueError, IndexError):
            print("Invalid selection.")
            return
        self.project = Project.load(path)
        self.analysis = None
        print(f"Loaded '{self.project.name}' from {path}.")

    def save_project(self) -> None:
        project = self._require_project()
        if project is None:
            return
        path = project.save()
        print(f"Saved to {path}.")

    def import_csv(self) -> None:
        path = self._ask("CSV file path", str(TEMPLATE_CSV_PATH))
        try:
            projects, record = import_projects_from_csv(path)
        except (OSError, ValueError) as exc:
            print(f"Import failed: {exc}")
            return
        print(f"Import status: {record.status}; imported {record.importedCount} project(s).")
        for message in record.messages:
            print(f"  - {message}")
        if not projects:
            return
        for i, project in enumerate(projects, start=1):
            print(f"{i}. {project.name} ({project.city})")
        choice = self._ask("Select a project to work on (blank to skip)", "")
        if choice:
            try:
                self.project = projects[int(choice) - 1]
                self.analysis = None
                print(f"Working on '{self.project.name}'. Remember to save it if needed.")
            except (ValueError, IndexError):
                print("Invalid selection.")

    def adjust_parameters(self) -> None:
        project = self._require_project()
        if project is None:
            return
        project.platform_subsidy_rate = self._ask_float("platform_subsidy_rate", project.platform_subsidy_rate)
        project.price_elasticity = self._ask_float("price_elasticity", project.price_elasticity)
        project.category_influence_factor = self._ask_float(
            "category_influence_factor", project.category_influence_factor
        )
        self.analysis = None
        print("Forecast parameters updated.")

    def _run(self) -> Optional[dict[str, Any]]:
        project = self._require_project()
        if project is None:
            return None
        errors, _ = project.validate()
        if errors:
            print("Cannot run analysis until these errors are fixed:")
            for e in errors:
                print(f"  - {e}")
            return None
        prediction = predict_daily_orders(project)
        results = analyze_costs_and_profits(project, prediction)
        results.update(perform_sensitivity_analysis(project, results))
        self.analysis = results
        return results

    def show_kpis(self) -> None:
        results = self._run()
        if results is None:
            return
        print("\n--- Key Performance Indicators ---")
        print(f"Average daily order volume : {results['predicted_daily_orders']:.2f}")
        print(f"Customer unit price        : {results['avg_item_price']:.2f}")
        print(f"Gross profit margin        : {results['gross_profit_margin'] * 100:.2f}%"
              f" (benchmark {get_benchmark('gross_profit_margin') * 100:.0f}%)")
        print(f"Monthly net profit         : {results['net_profit']:,.2f}")
        payback = results["payback_period_months"]
        print(f"Payback period             : {payback:.1f} months"
              f" (benchmark {get_benchmark('payback_period_months'):.0f})")
        print("\n--- Improvement Suggestions ---")
        for s in results["suggestions"]:
            print(f"  * {s}")

    def show_breakeven(self) -> None:
        results = self.analysis or self._run()
        if results is None:
            return
        print("\n--- Break-even Analysis ---")
        print(f"Break-even daily orders : {results['break_even_daily_orders']:.2f}")
        print(f"Break-even monthly revenue: {results['break_even_monthly_revenue']:,.2f}")
        print("\nScenarios (daily orders | monthly revenue | monthly total cost):")
        for s in results["break_even_scenarios"]:
            print(f"  {s['order_volume']:10.2f} | {s['total_revenue']:14,.2f} | {s['total_cost']:14,.2f}")
        print("\n--- Sensitivity Ranking (by impact on net profit) ---")
        for rank, (name, impact) in enumerate(results["sensitivity_analysis"], start=1):
            print(f"  {rank:2d}. {name:28s} {impact:14,.2f}")

    def export_report(self) -> None:
        project = self._require_project()
        if project is None:
            return
        results = self.analysis or self._run()
        if results is None:
            return
        report_path = generate_md_report(project, results)
        print(f"Feasibility report written to {report_path}")
        print(f"Break-even chart written to {EVALUATION_DIR / f'{project.name}_break_even_chart.png'}")

    def show_validation(self) -> None:
        project = self._require_project()
        if project is None:
            return
        self._report_validation(project)

    # ------------------------------------------------------------------ helpers
    def _require_project(self) -> Optional[Project]:
        if self.project is None:
            print("No project is loaded. Create, load or import a project first.")
        return self.project

    @staticmethod
    def _report_validation(project: Project) -> None:
        errors, warnings = project.validate()
        if not errors and not warnings:
            print("Validation passed with no issues.")
        for e in errors:
            print(f"  ERROR: {e}")
        for w in warnings:
            print(f"  WARNING: {w}")

    def run(self) -> None:
        actions: dict[str, Callable[[], None]] = {
            "1": self.create_project,
            "2": self.load_project,
            "3": self.save_project,
            "4": self.import_csv,
            "5": self.adjust_parameters,
            "6": self.show_kpis,
            "7": self.show_breakeven,
            "8": self.export_report,
            "9": self.show_validation,
        }
        print("Satellite Store Business Planning and Forecasting System")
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
            except (ValueError, OSError, KeyError) as exc:
                print(f"Error: {exc}")


def main() -> None:
    ConsoleApp().run()
