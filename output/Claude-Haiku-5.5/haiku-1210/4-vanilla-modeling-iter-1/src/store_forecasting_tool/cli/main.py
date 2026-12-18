"""Interactive command-line interface for the store forecasting tool."""

from __future__ import annotations

from typing import Any, Callable, Dict, Optional

from ..analysis.cost_analyzer import (
    NOT_APPLICABLE,
    analyze_costs_and_profits,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import predict_daily_orders
from ..core.benchmarks import compare_with_benchmark, describe_benchmark
from ..core.csv_importer import TEMPLATE_PATH, import_projects_from_csv
from ..core.project_models import Project
from ..core.project_storage import PROJECTS_DIR, list_project_files, load_project, save_project
from ..core.validation import validate_project, validate_range
from .report_generator import EVALUATION_DIR, generate_md_report

MENU = """
==== Satellite Store Business Planning and Forecasting ====
1. Create a new store project
2. Load a project (JSON)
3. Import projects from CSV (template: src/data/template.csv)
4. Adjust key variables
5. Run forecast, KPIs, break-even and suggestions
6. Save current project
7. Export feasibility report (Markdown)
8. List saved projects
0. Exit
"""

BUSINESS_TYPES = "commercial/office/university/residential/tourist/transport_hub/community"


class CLISession:
    """Holds the current project and drives the interactive menu."""

    def __init__(
        self,
        input_fn: Callable[[str], str] = input,
        output_fn: Callable[..., None] = print,
    ) -> None:
        self.input_fn = input_fn
        self.output_fn = output_fn
        self.project: Optional[Project] = None
        self.last_results: Optional[Dict[str, Any]] = None

    # ----- prompt helpers -------------------------------------------------
    def _ask(self, label: str, default: Optional[str] = None) -> str:
        suffix = f" [{default}]" if default not in (None, "") else ""
        answer = self.input_fn(f"{label}{suffix}: ").strip()
        if not answer and default is not None:
            return str(default)
        return answer

    def _ask_nonempty(self, label: str, default: Optional[str] = None) -> str:
        while True:
            answer = self._ask(label, default)
            if answer:
                return answer
            self.output_fn("A value is required.")

    def _ask_number(self, label: str, low: float, high: float, default: Optional[float] = None) -> float:
        while True:
            raw = self._ask(f"{label} ({low:g} to {high:g})", None if default is None else f"{default:g}")
            try:
                return validate_range(label, float(raw), low, high)
            except ValueError as exc:
                self.output_fn(f"Invalid input: {exc}")

    def _ask_categories(self, default: str = "main:0.55,drink:0.25,snack:0.20") -> Dict[str, float]:
        while True:
            raw = self._ask("Category proportions (name:ratio, comma separated)", default)
            try:
                categories: Dict[str, float] = {}
                for part in raw.split(","):
                    name, ratio = part.split(":", 1)
                    value = validate_range(f"ratio for {name.strip()}", float(ratio), 0.0, 1.0)
                    if not name.strip():
                        raise ValueError("category name must not be empty")
                    categories[name.strip()] = value
                if not categories:
                    raise ValueError("at least one category is required")
                return categories
            except ValueError as exc:
                self.output_fn(f"Invalid categories: {exc}")

    def _require_project(self) -> bool:
        if self.project is None:
            self.output_fn("No project loaded. Create, load or import a project first.")
            return False
        return True

    def _check_and_report(self, project: Project) -> bool:
        try:
            warnings = validate_project(project)
        except ValueError as exc:
            self.output_fn(f"Validation failed: {exc}")
            return False
        for warning in warnings:
            self.output_fn(f"Warning: {warning}")
        return True

    # ----- actions --------------------------------------------------------
    def create_project(self) -> None:
        self.output_fn("\n-- New store project --")
        name = self._ask_nonempty("Store name")
        city = self._ask_nonempty("City", "Unknown")
        area = self._ask_nonempty("Area / region", "Unknown")
        business_type = self._ask(f"Business district type ({BUSINESS_TYPES})", "commercial")
        longitude = self._ask_number("Longitude", -180.0, 180.0, 0.0)
        latitude = self._ask_number("Latitude", -90.0, 90.0, 0.0)
        categories = self._ask_categories()
        avg_price = self._ask_number("Average item price", 1.0, 1000.0, 35.0)
        daily_customers = self._ask_number("Daily customer flow (exposed people)", 0.0, 100000.0, 1200.0)
        conversion = self._ask_number("Base in-store conversion rate", 0.0, 1.0, 0.35)
        ingredient = self._ask_number("Ingredient cost ratio", 0.0, 1.0, 0.32)
        packaging = self._ask_number("Packaging cost ratio", 0.0, 1.0, 0.05)
        rent = self._ask_number("Monthly rent", 0.0, 10000000.0, 30000.0)
        labor = self._ask_number("Monthly core labour cost", 0.0, 10000000.0, 60000.0)
        marketing = self._ask_number("Monthly marketing cost", 0.0, 10000000.0, 8000.0)
        commission = self._ask_number("Platform commission rate", 0.0, 1.0, 0.12)
        platform_fee = self._ask_number("Platform fee rate", 0.0, 1.0, 0.05)
        investment = self._ask_number("Initial investment", 0.0, 100000000.0, 300000.0)

        project = Project(
            name=name,
            city=city,
            area=area,
            business_circle_type=business_type,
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
        if self._check_and_report(project):
            self.project = project
            self.last_results = None
            self.output_fn(f"Project '{name}' created.")
            if self._ask("Save project now? (y/n)", "y").lower().startswith("y"):
                self.save_current()

    def load_project_file(self) -> None:
        files = list_project_files()
        if files:
            self.output_fn("Saved projects:")
            for index, path in enumerate(files, start=1):
                self.output_fn(f"  {index}. {path.name}")
        path_text = self._ask_nonempty("Path to project JSON (or index from the list above)")
        if path_text.isdigit() and files and 1 <= int(path_text) <= len(files):
            path = files[int(path_text) - 1]
        else:
            path = path_text
        try:
            self.project = load_project(path)
            self.last_results = None
            self.output_fn(f"Loaded project '{self.project.name}'.")
        except (OSError, ValueError, KeyError) as exc:
            self.output_fn(f"Could not load project: {exc}")

    def import_csv(self) -> None:
        path = self._ask("CSV file path", str(TEMPLATE_PATH))
        try:
            projects = import_projects_from_csv(path)
        except (OSError, ValueError) as exc:
            self.output_fn(f"Import failed: {exc}")
            return
        self.output_fn(f"Imported {len(projects)} record(s).")
        if not projects:
            return
        for project in projects:
            save_project(project)
        self.project = projects[0]
        self.last_results = None
        self.output_fn(f"Saved imported projects to {PROJECTS_DIR}. Current project: '{self.project.name}'.")

    def adjust_variables(self) -> None:
        if not self._require_project():
            return
        project = self.project
        assert project is not None
        options = {
            "1": "Platform subsidy rate",
            "2": "Price elasticity coefficient",
            "3": "Category influence factor",
            "4": "Equipment cost",
            "5": "Depreciation period (months)",
            "6": "Monthly rent",
            "7": "Monthly core labour cost",
            "8": "Monthly marketing cost",
            "9": "Category proportions",
        }
        for key, label in options.items():
            self.output_fn(f"  {key}. {label}")
        choice = self._ask("Select variable (blank to cancel)", "")
        if not choice or choice not in options:
            return
        if choice == "1":
            project.subsidy_rate = self._ask_number("Platform subsidy rate", 0.0, 0.5, project.subsidy_rate)
        elif choice == "2":
            project.price_elasticity = self._ask_number("Price elasticity", 0.0, 5.0, project.price_elasticity)
        elif choice == "3":
            project.category_influence_factor = self._ask_number(
                "Category influence factor", 0.1, 3.0, project.category_influence_factor
            )
        elif choice == "4":
            project.equipment_cost = self._ask_number("Equipment cost", 0.0, 100000000.0, project.equipment_cost)
        elif choice == "5":
            project.depreciation_period_months = int(
                self._ask_number("Depreciation period (months)", 1, 120, project.depreciation_period_months)
            )
        elif choice == "6":
            project.monthly_rent = self._ask_number("Monthly rent", 0.0, 10000000.0, project.monthly_rent)
        elif choice == "7":
            project.monthly_labor_cost = self._ask_number(
                "Monthly core labour cost", 0.0, 10000000.0, project.monthly_labor_cost
            )
        elif choice == "8":
            project.monthly_marketing_cost = self._ask_number(
                "Monthly marketing cost", 0.0, 10000000.0, project.monthly_marketing_cost
            )
        elif choice == "9":
            current = ",".join(f"{k}:{v:g}" for k, v in project.categories.items())
            project.categories = self._ask_categories(current)
        self.last_results = None
        self._check_and_report(project)
        self.output_fn("Variable updated.")

    def _compute_results(self) -> Dict[str, Any]:
        project = self.project
        assert project is not None
        prediction = predict_daily_orders(project)
        results = analyze_costs_and_profits(project, prediction)
        results.update(perform_sensitivity_analysis(project, results))
        results["prediction"] = prediction
        return results

    def show_results(self) -> None:
        if not self._require_project():
            return
        project = self.project
        assert project is not None
        results = self._compute_results()
        self.last_results = results
        prediction = results["prediction"]
        payback = float(results["payback_period_months"])
        break_even = float(results["break_even_daily_orders"])
        margin = float(results["gross_profit_margin"])

        self.output_fn("\n== Key performance indicators ==")
        self.output_fn(f"Average daily orders      : {results['predicted_daily_orders']:.1f}")
        self.output_fn(f"Customer unit price       : {results['avg_item_price']:.2f}")
        self.output_fn(
            f"Gross profit margin       : {margin:.1%} ({compare_with_benchmark('gross_profit_margin', margin)})"
        )
        self.output_fn(f"Monthly net profit       : {results['net_profit']:,.2f}")
        self.output_fn(
            "Payback period           : "
            + ("not recovered" if payback < 0 else f"{payback:.1f} months")
        )
        self.output_fn("\n== Volume curves (average daily orders) ==")
        for period, value in prediction["period_average_orders"].items():
            self.output_fn(f"  {period:<8}: {value:.1f}")
        self.output_fn("\n== Break-even analysis ==")
        self.output_fn(
            "Break-even daily orders  : "
            + ("not reachable" if break_even < 0 else f"{break_even:.1f}")
        )
        self.output_fn(f"Contribution margin ratio : {results['contribution_margin_ratio']:.1%}")
        self.output_fn("\n== Sensitivity ranking (impact on net profit) ==")
        for rank, (name, impact) in enumerate(results["sensitivity_analysis"], start=1):
            self.output_fn(f"  {rank:>2}. {name:<28} {impact:.2%}")
        self.output_fn("\n== Improvement suggestions ==")
        for index, suggestion in enumerate(results["suggestions"], start=1):
            self.output_fn(f"  {index}. {suggestion}")
        self.output_fn(f"\nBenchmark reference - gross margin: {describe_benchmark('gross_profit_margin')}")

    def save_current(self) -> None:
        if not self._require_project():
            return
        assert self.project is not None
        path = save_project(self.project)
        self.output_fn(f"Project saved to {path}")

    def export_report(self) -> None:
        if not self._require_project():
            return
        project = self.project
        assert project is not None
        results = self.last_results or self._compute_results()
        clean = {k: v for k, v in results.items() if k != "prediction"}
        report_path = generate_md_report(project, clean)
        self.output_fn(f"Feasibility report written to {report_path}")
        self.output_fn(f"Charts are stored in {EVALUATION_DIR}")

    def list_projects(self) -> None:
        files = list_project_files()
        if not files:
            self.output_fn(f"No saved projects in {PROJECTS_DIR}")
            return
        for path in files:
            self.output_fn(f"  {path.name}")

    # ----- main loop ------------------------------------------------------
    def run(self) -> None:
        self.output_fn(MENU)
        while True:
            choice = self._ask("Select option", "0")
            if choice == "1":
                self.create_project()
            elif choice == "2":
                self.load_project_file()
            elif choice == "3":
                self.import_csv()
            elif choice == "4":
                self.adjust_variables()
            elif choice == "5":
                self.show_results()
            elif choice == "6":
                self.save_current()
            elif choice == "7":
                self.export_report()
            elif choice == "8":
                self.list_projects()
            elif choice == "0":
                self.output_fn("Goodbye.")
                break
            else:
                self.output_fn("Unknown option, please try again.")


def main() -> None:
    """Entry point for the command-line tool."""
    session = CLISession()
    try:
        session.run()
    except (EOFError, KeyboardInterrupt):
        print("\nExiting.")


if __name__ == "__main__":
    main()
