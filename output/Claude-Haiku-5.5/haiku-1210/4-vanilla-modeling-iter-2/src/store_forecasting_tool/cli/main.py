"""Interactive command-line interface."""

from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.benchmarks import BENCHMARKS
from ..core.csv_importer import (
    TEMPLATE_PATH,
    extract_key_metrics,
    import_projects_from_csv,
    template_columns,
)
from ..core.project_models import Project
from ..core.project_storage import PROJECTS_DIR, list_project_files, load_project, save_project
from ..core.validation import validate_project
from .report_generator import EVALUATION_DIR, generate_md_report

MENU = """
========== Satellite Store Planning & Forecasting ==========
 1. Create a new project
 2. Load a project (JSON)
 3. Import projects from CSV (template by default)
 4. Adjust forecasting parameters
 5. Validate current project
 6. Run forecast and show KPIs
 7. Export feasibility report (Markdown)
 8. Save current project
 9. Show CSV template columns
 0. Exit
"""


class ForecastingCLI:
    """Menu-driven controller for projects, forecasts and reports."""

    def __init__(self) -> None:
        self.project: Optional[Project] = None
        self.analysis: Optional[Dict[str, Any]] = None

    # ----- input helpers -------------------------------------------------
    @staticmethod
    def _ask(label: str, default: Optional[str] = None) -> str:
        prompt = f"{label} [{default}]: " if default is not None else f"{label}: "
        raw = input(prompt).strip()
        if raw == "" and default is not None:
            return default
        return raw

    def _ask_float(self, label: str, default: float, low: Optional[float] = None,
                   high: Optional[float] = None, benchmark_key: Optional[str] = None) -> float:
        hint = ""
        if benchmark_key and benchmark_key in BENCHMARKS:
            bench = BENCHMARKS[benchmark_key]
            hint = f" (benchmark {bench.low:g}-{bench.high:g})"
        while True:
            raw = self._ask(f"{label}{hint}", str(default))
            try:
                value = float(raw)
            except ValueError:
                print("  Please enter a number.")
                continue
            if low is not None and value < low:
                print(f"  Value must be >= {low}.")
                continue
            if high is not None and value > high:
                print(f"  Value must be <= {high}.")
                continue
            return value

    def _require_project(self) -> Project:
        if self.project is None:
            raise ValueError("No project is loaded. Create, load or import a project first.")
        return self.project

    # ----- actions -------------------------------------------------------
    def create_project(self) -> None:
        print("\n-- Create a new project --")
        name = self._ask("Store name", "Store-001")
        city = self._ask("City", "Shanghai")
        area = self._ask("Region / area", "Downtown")
        btype = self._ask(
            "Business district type (core commercial / transport hub / commercial / office / "
            "campus / residential / community / tourist)",
            "core commercial",
        )
        longitude = self._ask_float("Longitude", 121.47, -180, 180)
        latitude = self._ask_float("Latitude", 31.23, -90, 90)
        categories = self._input_categories()
        avg_price = self._ask_float("Average item price (CNY)", 28.0, 0.01)
        daily_customers = self._ask_float("Daily customer exposure (passers-by)", 1200.0, 0)
        conversion = self._ask_float("In-store conversion rate (0-1)", 0.15, 0, 1, "conversion_rate")
        ingredient = self._ask_float("Ingredient cost ratio (0-1)", 0.32, 0, 1, "ingredient_cost_ratio")
        packaging = self._ask_float("Packaging cost ratio (0-1)", 0.05, 0, 1, "packaging_cost_ratio")
        rent = self._ask_float("Monthly rent (CNY)", 30000.0, 0)
        labor = self._ask_float("Monthly core labor cost (CNY)", 60000.0, 0)
        marketing = self._ask_float("Monthly promotion cost (CNY)", 8000.0, 0)
        commission = self._ask_float("Commission rate (0-1)", 0.02, 0, 1, "commission_rate")
        platform_fee = self._ask_float("Platform fee rate (0-1)", 0.05, 0, 1, "platform_fee_rate")
        investment = self._ask_float("Initial investment (CNY)", 800000.0, 0)

        project = Project(
            name=name, city=city, area=area, business_circle_type=btype,
            longitude=longitude, latitude=latitude, categories=categories,
            avg_item_price=avg_price, daily_customers=daily_customers,
            conversion_rate=conversion, ingredient_cost_ratio=ingredient,
            packaging_cost_ratio=packaging, monthly_rent=rent,
            monthly_labor_cost=labor, monthly_marketing_cost=marketing,
            commission_rate=commission, platform_fee_rate=platform_fee,
            initial_investment=investment,
        )
        self.project = project
        self.analysis = None
        self._print_validation(project)
        path = save_project(project)
        print(f"Project created and saved to {path}")

    def _input_categories(self) -> Dict[str, float]:
        print("Enter three category levels and their proportions.")
        names: List[str] = []
        ratios: List[float] = []
        defaults = [("Main dishes", 0.5), ("Sides", 0.3), ("Beverages", 0.2)]
        for i, (dname, dratio) in enumerate(defaults, start=1):
            names.append(self._ask(f"Category {i} name", dname))
            ratios.append(self._ask_float(f"Category {i} proportion", dratio, 0, 1))
        total = sum(ratios)
        if total <= 0:
            raise ValueError("Category proportions must sum to a positive value.")
        if abs(total - 1.0) > 0.01:
            print(f"  Proportions sum to {total:.3f}; normalising to 1.0.")
        return {n: r / total for n, r in zip(names, ratios)}

    def load_project(self) -> None:
        files = list_project_files()
        if files:
            print("Available project files:")
            for i, path in enumerate(files, start=1):
                print(f"  {i}. {path.name}")
        else:
            print(f"No project files found in {PROJECTS_DIR}.")
        choice = self._ask("Enter a number from the list or a JSON file path", "")
        if not choice:
            return
        if choice.isdigit() and files and 1 <= int(choice) <= len(files):
            target: Any = files[int(choice) - 1]
        else:
            target = choice
        self.project = load_project(target)
        self.analysis = None
        print(f"Loaded project '{self.project.name}'.")

    def import_csv(self) -> None:
        path = self._ask("CSV file path", str(TEMPLATE_PATH))
        projects = import_projects_from_csv(path)
        print(f"Imported {len(projects)} project(s).")
        for i, project in enumerate(projects, start=1):
            metrics = extract_key_metrics(project)
            print(f"  {i}. {metrics['name']} | {metrics['city']} / {metrics['area']} | "
                  f"price {metrics['avg_item_price']:.2f} | customers {metrics['daily_customers']:.0f} | "
                  f"conversion {metrics['conversion_rate']:.1%}")
        if not projects:
            return
        if self._ask("Save all imported projects to the projects directory? (y/n)", "n").lower() == "y":
            for project in projects:
                save_project(project)
            print(f"Saved {len(projects)} project(s) to {PROJECTS_DIR}.")
        choice = self._ask("Select a project number to work on", "1")
        index = int(choice) - 1 if choice.isdigit() else 0
        index = min(max(index, 0), len(projects) - 1)
        self.project = projects[index]
        self.analysis = None
        print(f"Current project: {self.project.name}")

    def adjust_parameters(self) -> None:
        project = self._require_project()
        project.subsidy_rate = self._ask_float(
            "Platform subsidy rate (0-1)", project.subsidy_rate, 0, 1)
        project.price_elasticity = self._ask_float(
            "Price elasticity coefficient", project.price_elasticity, 0)
        for category in list(project.categories):
            current = float(project.category_influence.get(category, 1.0))
            factor = self._ask_float(f"Influence factor for '{category}'", current, 0.0001)
            project.set_category_influence(category, factor)
        self.analysis = None
        print("Parameters updated.")

    def validate_current(self) -> None:
        self._print_validation(self._require_project())

    def _print_validation(self, project: Project) -> None:
        report = validate_project(project)
        if not report["errors"] and not report["warnings"]:
            print("Validation passed with no issues.")
        for error in report["errors"]:
            print(f"  ERROR: {error}")
        for warning in report["warnings"]:
            print(f"  WARNING: {warning}")

    def _compute_analysis(self, project: Project) -> Dict[str, Any]:
        prediction = predict_daily_orders(project)
        analysis = analyze_costs_and_profits(project, prediction)
        sensitivity = perform_sensitivity_analysis(project, analysis)
        return {**analysis, **sensitivity}

    def run_forecast(self) -> None:
        project = self._require_project()
        report = validate_project(project)
        self._print_validation(project)
        if report["errors"]:
            print("Fix the errors above before forecasting.")
            return
        self.analysis = self._compute_analysis(project)
        self._print_results(self.analysis)

    def _print_results(self, results: Dict[str, Any]) -> None:
        print("\n-- Key performance indicators --")
        for kpi in results["kpis"]:
            value = kpi["value"]
            text = "Never" if kpi["name"] == "Payback period" and value == float("inf") else (
                "Not reachable" if value == float("inf") else f"{value:,.2f}")
            print(f"  {kpi['name']:<26} {text} {kpi['unit']}")
        print("\n-- Demand curves --")
        for curve in results["demand_curves"]:
            print(f"  {curve['period_type']:<8} multiplier {curve['multiplier']:.3f} "
                  f"-> {curve['daily_orders']:.1f} orders/day")
        print("\n-- Break-even scenarios --")
        for scenario in results["break_even_scenarios"]:
            be = scenario["break_even_daily_orders"]
            text = "Not reachable" if be == float("inf") else f"{be:.1f} orders/day"
            print(f"  {scenario['scenario_name']:<12} {text}")
        print("\n-- Sensitivity ranking (monthly net profit swing) --")
        for rank, (name, swing) in enumerate(results["sensitivity_analysis"], start=1):
            print(f"  {rank:>2}. {name:<26} {swing:,.2f} CNY")
        print("\n-- Improvement suggestions --")
        for i, text in enumerate(results["suggestions"], start=1):
            print(f"  {i}. {text}")

    def export_report(self) -> None:
        project = self._require_project()
        if self.analysis is None:
            self.analysis = self._compute_analysis(project)
        path = generate_md_report(project, self.analysis)
        print(f"Feasibility report written to {path}")
        print(f"Charts are stored in {EVALUATION_DIR}")

    def save_current(self) -> None:
        project = self._require_project()
        path = save_project(project)
        print(f"Project saved to {path}")

    def show_template(self) -> None:
        print(f"Template: {TEMPLATE_PATH}")
        for column in template_columns(TEMPLATE_PATH):
            print(f"  - {column}")

    # ----- main loop -----------------------------------------------------
    def _actions(self) -> Dict[str, Callable[[], None]]:
        return {
            "1": self.create_project,
            "2": self.load_project,
            "3": self.import_csv,
            "4": self.adjust_parameters,
            "5": self.validate_current,
            "6": self.run_forecast,
            "7": self.export_report,
            "8": self.save_current,
            "9": self.show_template,
        }

    def run(self) -> None:
        print("Satellite Store Business Planning and Forecasting System")
        actions = self._actions()
        while True:
            print(MENU)
            try:
                choice = self._ask("Select an option", "0")
                if choice == "0":
                    break
                action = actions.get(choice)
                if action is None:
                    print("Unknown option.")
                    continue
                action()
            except (EOFError, KeyboardInterrupt):
                print()
                break
            except (ValueError, OSError) as exc:
                print(f"Error: {exc}")
        print("Goodbye.")


def main() -> int:
    """Entry point of the command-line interface."""
    ForecastingCLI().run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
