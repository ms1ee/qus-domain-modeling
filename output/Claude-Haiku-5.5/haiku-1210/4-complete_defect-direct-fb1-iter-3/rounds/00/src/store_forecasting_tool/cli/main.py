"""Interactive command-line interface for the forecasting tool."""

from __future__ import annotations

from typing import Callable, Dict, Optional, Sequence

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.csv_importer import TEMPLATE_PATH, import_projects_from_csv
from ..core.project_io import create_project, list_projects, load_project, save_project
from ..core.project_models import Project, parse_category_text, to_float
from ..core.validation import validate_project
from .report_generator import generate_md_report

MENU = """
==== Satellite Store Business Planning and Forecasting System ====
 1. Create new project
 2. Load project
 3. Import projects from CSV
 4. Adjust forecasting parameters
 5. Show current project
 6. Run analysis (forecast, costs, sensitivity)
 7. Export feasibility report (Markdown)
 8. Save current project
 0. Exit
"""


class ForecastingConsole:
    """Stateful console session holding the current project."""

    def __init__(self, input_func: Callable[[str], str] = input) -> None:
        self._input = input_func
        self.project: Optional[Project] = None

    # ----- input helpers -------------------------------------------------
    def ask(self, prompt: str, default: str = "") -> str:
        suffix = f" [{default}]" if default else ""
        raw = self._input(f"{prompt}{suffix}: ").strip()
        return raw if raw else default

    def ask_float(self, prompt: str, default: float) -> float:
        while True:
            raw = self.ask(prompt, f"{default:g}")
            try:
                return to_float(raw)
            except ValueError:
                print("  Please enter a valid number.")

    # ----- main loop -----------------------------------------------------
    def run(self) -> int:
        actions: Dict[str, Callable[[], None]] = {
            "1": self.create_project_interactive,
            "2": self.load_project_interactive,
            "3": self.import_csv_interactive,
            "4": self.adjust_parameters,
            "5": self.show_project,
            "6": self.run_analysis,
            "7": self.export_report,
            "8": self.save_current,
        }
        while True:
            print(MENU)
            try:
                choice = self.ask("Select an option", "0")
                if choice == "0":
                    print("Goodbye.")
                    return 0
                action = actions.get(choice)
                if action is None:
                    print("Unknown option.")
                    continue
                action()
            except (ValueError, FileNotFoundError, FileExistsError, KeyError) as exc:
                print(f"Error: {exc}")
            except (EOFError, KeyboardInterrupt):
                print("\nExiting.")
                return 0

    # ----- actions -------------------------------------------------------
    def _require_project(self) -> Project:
        if self.project is None:
            raise ValueError("no project loaded; create, load or import a project first")
        return self.project

    def _print_validation(self, project: Project) -> bool:
        errors, warnings = validate_project(project)
        for message in errors:
            print(f"  [ERROR] {message}")
        for message in warnings:
            print(f"  [WARNING] {message}")
        return not errors

    def create_project_interactive(self) -> None:
        print("\n-- New project --")
        name = self.ask("Store name", "New Store")
        city = self.ask("City", "")
        area = self.ask("Region", "")
        circle = self.ask("Business district type (commercial/office/residential/tourist/campus/community)", "commercial")
        longitude = self.ask_float("Longitude", 0.0)
        latitude = self.ask_float("Latitude", 0.0)
        cats_text = self.ask("Category mix (e.g. main:0.5,side:0.3,drink:0.2)", "main:0.5,side:0.3,drink:0.2")
        categories = parse_category_text(cats_text)
        avg_price = self.ask_float("Average item price", 45.0)
        daily_customers = self.ask_float("Daily customer flow", 300.0)
        conversion = self.ask_float("In-store conversion rate (0-1)", 0.30)
        ingredient = self.ask_float("Ingredient cost ratio (0-1)", 0.32)
        packaging = self.ask_float("Packaging cost ratio (0-1)", 0.04)
        rent = self.ask_float("Monthly rent", 30000.0)
        labor = self.ask_float("Monthly labour cost", 45000.0)
        marketing = self.ask_float("Monthly marketing cost", 8000.0)
        commission = self.ask_float("Delivery commission rate", 0.18)
        platform_fee = self.ask_float("Platform payment fee rate", 0.006)
        investment = self.ask_float("Initial investment", 800000.0)

        project = Project(
            name=name, city=city, area=area, business_circle_type=circle,
            longitude=longitude, latitude=latitude, categories=categories,
            avg_item_price=avg_price, daily_customers=daily_customers,
            conversion_rate=conversion, ingredient_cost_ratio=ingredient,
            packaging_cost_ratio=packaging, monthly_rent=rent,
            monthly_labor_cost=labor, monthly_marketing_cost=marketing,
            commission_rate=commission, platform_fee_rate=platform_fee,
            initial_investment=investment,
        )
        if not self._print_validation(project):
            print("Project not created because of validation errors.")
            return
        self.project = project
        if self.ask("Save project file? (y/n)", "y").lower().startswith("y"):
            path = save_project(project)
            print(f"Saved to {path}")
        print(f"Project '{project.name}' is now the current project.")

    def load_project_interactive(self) -> None:
        names = list_projects()
        if not names:
            print("No saved projects found.")
            return
        for idx, name in enumerate(names, start=1):
            print(f"  {idx}. {name}")
        choice = self.ask("Enter number or project name", names[0])
        target = names[int(choice) - 1] if choice.isdigit() and 0 < int(choice) <= len(names) else choice
        self.project = load_project(target)
        print(f"Loaded project '{self.project.name}'.")

    def import_csv_interactive(self) -> None:
        path = self.ask("CSV file path", str(TEMPLATE_PATH))
        projects = import_projects_from_csv(path)
        print(f"Imported {len(projects)} project(s).")
        for project in projects:
            print(f"-- {project.name}")
            self._print_validation(project)
            save_project(project)
        if projects:
            self.project = projects[0]
            print(f"Current project set to '{self.project.name}'. Other projects were saved.")

    def adjust_parameters(self) -> None:
        project = self._require_project()
        print("\n-- Adjust forecasting parameters (press Enter to keep current value) --")
        project.subsidy_rate = self.ask_float("Platform subsidy rate", project.subsidy_rate)
        project.price_elasticity = self.ask_float("Price elasticity coefficient", project.price_elasticity)
        project.category_influence_factor = self.ask_float(
            "Category influence factor", project.category_influence_factor
        )
        project.avg_item_price = self.ask_float("Average item price", project.avg_item_price)
        project.daily_customers = self.ask_float("Daily customer flow", project.daily_customers)
        cats = self.ask("Category mix", ",".join(f"{k}:{v}" for k, v in project.categories.items()))
        project.categories = parse_category_text(cats)
        self._print_validation(project)

    def show_project(self) -> None:
        project = self._require_project()
        for key, value in project.to_dict().items():
            print(f"  {key}: {value}")

    def run_analysis(self) -> Dict[str, object]:
        project = self._require_project()
        if not self._print_validation(project):
            print("Analysis skipped because of validation errors.")
            return {}
        prediction = predict_daily_orders(project)
        results = analyze_costs_and_profits(project, prediction)
        results.update(perform_sensitivity_analysis(project, results))

        print("\n== Order volume forecast ==")
        print(f"  Average daily orders: {prediction['predicted_daily_orders']:.1f}")
        for period, value in prediction["period_order_volumes"].items():
            print(f"  {period.capitalize()} orders/day: {value:.1f}")
        curve = ", ".join(f"{v:.1f}" for v in prediction["daily_fluctuation_curve"])
        print(f"  Mon..Sun fluctuation curve: {curve}")

        print("\n== Key performance indicators ==")
        print(f"  Customer unit price (after subsidy): {results['avg_item_price']:.2f}")
        print(f"  Gross profit margin: {results['gross_profit_margin']:.2f}%")
        print(f"  Monthly net profit: {results['net_profit']:,.2f}")
        payback = results["payback_period_months"]
        print(f"  Payback period: {payback:.1f} months" if payback < 999 else "  Payback period: not reached")
        print(f"  Break-even daily orders: {results['break_even_daily_orders']:.1f}")

        print("\n== Sensitivity ranking (net profit change for +10%) ==")
        for rank, (factor, impact) in enumerate(results["sensitivity_analysis"], start=1):
            print(f"  {rank}. {factor}: {impact:+.2f}%")

        print("\n== Suggestions ==")
        for suggestion in results["suggestions"]:
            print(f"  - {suggestion}")
        return results

    def export_report(self) -> None:
        project = self._require_project()
        if not self._print_validation(project):
            print("Report skipped because of validation errors.")
            return
        prediction = predict_daily_orders(project)
        results = analyze_costs_and_profits(project, prediction)
        path = generate_md_report(project, results)
        print(f"Report written to {path}")

    def save_current(self) -> None:
        project = self._require_project()
        path = save_project(project)
        print(f"Saved to {path}")


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Start the interactive console."""
    console = ForecastingConsole()
    print("Welcome to the Satellite Store Business Planning and Forecasting System.")
    return console.run()


if __name__ == "__main__":
    raise SystemExit(main())
