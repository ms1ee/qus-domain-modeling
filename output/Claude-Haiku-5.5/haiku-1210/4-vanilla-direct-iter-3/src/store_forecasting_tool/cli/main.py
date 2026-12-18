"""Interactive command-line interface for the store forecasting tool."""
from __future__ import annotations

import math
from typing import Dict, List, Optional, Tuple

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.project_io import (
    PROJECTS_DIR,
    TEMPLATE_CSV,
    import_projects_from_csv,
    list_projects,
    load_project,
    parse_categories_text,
    save_project,
)
from ..core.project_models import Project
from ..core.validators import NUMERIC_RANGES, VALID_CIRCLE_TYPES, validate_project
from .report_generator import EVALUATION_DIR, generate_md_report

NUMERIC_PROMPTS: Dict[str, Tuple[str, float]] = {
    "longitude": ("Longitude", 0.0),
    "latitude": ("Latitude", 0.0),
    "avg_item_price": ("Average menu price (CNY)", 30.0),
    "daily_customers": ("Daily passing customers (exposure base)", 800.0),
    "conversion_rate": ("Order conversion rate (0-1)", 0.30),
    "ingredient_cost_ratio": ("Ingredient cost ratio (0-1)", 0.32),
    "packaging_cost_ratio": ("Packaging cost ratio (0-1)", 0.04),
    "monthly_rent": ("Monthly rent (CNY)", 30000.0),
    "monthly_labor_cost": ("Monthly core labor cost (CNY)", 60000.0),
    "monthly_marketing_cost": ("Monthly marketing cost (CNY)", 8000.0),
    "commission_rate": ("Delivery commission rate (0-1)", 0.06),
    "platform_fee_rate": ("Platform service fee rate (0-1)", 0.06),
    "initial_investment": ("Initial investment (CNY)", 800000.0),
    "platform_subsidy_rate": ("Platform subsidy rate (0-1)", 0.05),
    "price_elasticity": ("Price elasticity coefficient", 1.5),
    "category_influence_factor": ("Category influence factor", 1.0),
}


class ConsoleApp:
    """Menu-driven console application holding the current project and analysis."""

    def __init__(self) -> None:
        self.project: Optional[Project] = None
        self.analysis: Optional[dict] = None

    # ----- input helpers -------------------------------------------------
    @staticmethod
    def _ask(prompt: str, default: str = "") -> str:
        suffix = f" [{default}]" if default != "" else ""
        text = input(f"{prompt}{suffix}: ").strip()
        return text if text else default

    def _ask_number(
        self, label: str, default: float, low: Optional[float] = None, high: Optional[float] = None
    ) -> float:
        while True:
            raw = self._ask(label, str(default))
            try:
                value = float(raw)
            except ValueError:
                print("  Please enter a number.")
                continue
            if not math.isfinite(value):
                print("  Value must be finite.")
                continue
            if (low is not None and value < low) or (high is not None and value > high):
                print(f"  Value must be between {low} and {high}.")
                continue
            return value

    def _require_project(self) -> bool:
        if self.project is None:
            print("No project loaded. Create, load or import a project first.")
            return False
        return True

    # ----- menu ----------------------------------------------------------
    @staticmethod
    def _print_menu() -> None:
        print("\n=== Satellite Store Business Planning and Forecasting ===")
        print("1. Create new project")
        print("2. Load project")
        print("3. Save current project")
        print("4. Import projects from CSV (template: src/data/template.csv)")
        print("5. Edit a parameter of current project")
        print("6. Run order forecast and cost/profit analysis")
        print("7. Export Markdown feasibility report")
        print("8. List saved projects")
        print("0. Exit")

    def run(self) -> int:
        while True:
            self._print_menu()
            try:
                choice = self._ask("Select an option", "")
            except EOFError:
                print()
                return 0
            try:
                if choice == "1":
                    self.create_project()
                elif choice == "2":
                    self.load()
                elif choice == "3":
                    self.save()
                elif choice == "4":
                    self.import_csv()
                elif choice == "5":
                    self.edit_parameter()
                elif choice == "6":
                    self.run_analysis()
                elif choice == "7":
                    self.export_report()
                elif choice == "8":
                    self.list_all()
                elif choice == "0":
                    print("Goodbye.")
                    return 0
                else:
                    print("Unknown option.")
            except EOFError:
                print()
                return 0
            except (ValueError, OSError) as exc:
                print(f"Error: {exc}")

    # ----- actions -------------------------------------------------------
    def create_project(self) -> None:
        name = self._ask("Project name", "new_store")
        city = self._ask("City", "")
        area = self._ask("Region / district", "")
        print(f"  District types: {', '.join(VALID_CIRCLE_TYPES)}")
        circle = self._ask("Business district type", "residential")
        values: Dict[str, object] = {}
        for field_name, (label, default) in NUMERIC_PROMPTS.items():
            low, high = NUMERIC_RANGES[field_name]
            values[field_name] = self._ask_number(label, default, low, high)
        categories_text = self._ask(
            "Category ratios (e.g. main_dish:0.5;side_dish:0.3;beverage:0.2)",
            "main_dish:0.5;side_dish:0.3;beverage:0.2",
        )
        categories = parse_categories_text(categories_text)
        project = Project(
            name=name,
            city=city,
            area=area,
            business_circle_type=circle,
            categories=categories,
            **values,
        )
        self._set_project(project)
        self._check(project)
        if self._ask("Save project now? (y/n)", "y").lower().startswith("y"):
            path = save_project(project)
            print(f"Saved to {path}")

    def load(self) -> None:
        names = list_projects()
        if names:
            print("Saved projects: " + ", ".join(names))
        name = self._ask("Project name or JSON path", "")
        if not name:
            print("Nothing selected.")
            return
        self._set_project(load_project(name))
        print(f"Loaded project '{self.project.name}'.")
        self._check(self.project)

    def save(self) -> None:
        if not self._require_project():
            return
        path = save_project(self.project)
        print(f"Saved to {path}")

    def import_csv(self) -> None:
        path = self._ask("CSV file path", str(TEMPLATE_CSV))
        projects = import_projects_from_csv(path)
        if not projects:
            print("No projects found in CSV.")
            return
        for project in projects:
            saved = save_project(project)
            print(f"Imported '{project.name}' -> {saved}")
            errors, _ = validate_project(project)
            if errors:
                print(f"  Warning: {len(errors)} validation error(s) in '{project.name}'.")
        self._set_project(projects[0])
        print(f"Current project set to '{projects[0].name}'.")

    def edit_parameter(self) -> None:
        if not self._require_project():
            return
        print("Editable parameters: " + ", ".join(NUMERIC_RANGES.keys()) + ", categories")
        key = self._ask("Parameter name", "platform_subsidy_rate")
        if key == "categories":
            text = self._ask(
                "New category ratios", ";".join(f"{k}:{v}" for k, v in self.project.categories.items())
            )
            self.project.categories = parse_categories_text(text)
        elif key in NUMERIC_RANGES:
            low, high = NUMERIC_RANGES[key]
            current = float(getattr(self.project, key))
            self.project.__setattr__(key, self._ask_number(key, current, low, high))
        else:
            print("Unknown parameter.")
            return
        self.analysis = None
        self._check(self.project)
        print("Parameter updated. Re-run the analysis to refresh results.")

    def run_analysis(self) -> None:
        if not self._require_project():
            return
        self._check(self.project)
        prediction = predict_daily_orders(self.project)
        analysis = analyze_costs_and_profits(self.project, prediction)
        analysis.update(perform_sensitivity_analysis(self.project, analysis))
        self.analysis = analysis
        self.prediction = prediction
        self._print_results(prediction, analysis)

    def export_report(self) -> None:
        if not self._require_project():
            return
        if self.analysis is None:
            self.run_analysis()
        path = generate_md_report(self.project, self.analysis)
        print(f"Feasibility report written to {path}")
        print(f"Charts written to {EVALUATION_DIR}")

    def list_all(self) -> None:
        names = list_projects()
        if not names:
            print(f"No saved projects in {PROJECTS_DIR}.")
        for name in names:
            print(f"- {name}")

    # ----- helpers -------------------------------------------------------
    def _set_project(self, project: Project) -> None:
        self.project = project
        self.analysis = None

    @staticmethod
    def _check(project: Project) -> None:
        errors, warnings = validate_project(project)
        for message in errors:
            print(f"  ERROR: {message}")
        for message in warnings:
            print(f"  WARNING: {message}")
        if not errors and not warnings:
            print("  Validation passed with no warnings.")

    @staticmethod
    def _print_results(prediction: dict, analysis: dict) -> None:
        print("\n--- Demand forecast ---")
        print(f"Exposure: {prediction['exposure']}")
        print(f"In-store conversion: {prediction['in_store_conversion']:.2%}")
        print(f"Order conversion: {prediction['order_conversion']:.2%}")
        print(f"Customer unit price after subsidy: {prediction['customer_unit_price']} CNY")
        print("Order fluctuation (orders/day):")
        print(f"  Weekday: {prediction['weekday_orders']}")
        print(f"  Weekend: {prediction['weekend_orders']}")
        print(f"  Holiday: {prediction['holiday_orders']}")
        print("\n--- Key performance indicators ---")
        print(f"Average daily orders: {analysis['predicted_daily_orders']}")
        print(f"Customer unit price: {analysis['avg_item_price']} CNY")
        print(f"Gross profit margin: {analysis['gross_profit_margin']:.2%}")
        print(f"Net profit (monthly): {analysis['net_profit']} CNY")
        print(f"Payback period: {analysis['payback_period_months']} months")
        print(f"Break-even volume: {analysis['break_even_orders_per_day']} orders/day")
        print("\n--- Sensitivity ranking (net profit swing for +/-10%) ---")
        for rank, (name, value) in enumerate(analysis["sensitivity_analysis"], start=1):
            print(f"{rank}. {name}: {value}")
        print("\n--- Suggestions ---")
        for index, suggestion in enumerate(analysis["suggestions"], start=1):
            print(f"{index}. {suggestion}")


def main(argv: Optional[List[str]] = None) -> int:
    """Entry point for the command-line interface."""
    print("Satellite Store Business Planning and Forecasting System")
    return ConsoleApp().run()


if __name__ == "__main__":
    raise SystemExit(main())
