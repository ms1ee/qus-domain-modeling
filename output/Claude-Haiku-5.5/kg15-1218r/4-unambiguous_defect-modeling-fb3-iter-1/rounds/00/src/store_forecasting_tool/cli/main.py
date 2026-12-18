"""Interactive command-line interface for the forecasting system."""

from __future__ import annotations

from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.csv_importer import TEMPLATE_PATH, import_projects_from_csv
from ..core.project_io import list_project_files, load_project, save_project
from ..core.project_models import Project
from ..core.validation import (
    benchmark_hint,
    check_categories,
    check_range,
    parse_categories,
    validate_project,
)
from .report_generator import format_payback, generate_md_report

MENU_LINES = (
    "1) Create new project",
    "2) Load project from JSON",
    "3) Save current project",
    "4) Import projects from CSV template",
    "5) Adjust forecast parameters",
    "6) Show KPI dashboard and break-even analysis",
    "7) Export feasibility report (Markdown)",
    "8) List saved projects",
    "0) Exit",
)

# (attribute, label) for numeric project inputs
NUMERIC_INPUTS: Tuple[Tuple[str, str], ...] = (
    ("longitude", "Longitude (degrees)"),
    ("latitude", "Latitude (degrees)"),
    ("avg_item_price", "Average item price (CNY)"),
    ("daily_customers", "Daily customer traffic in catchment (people/day)"),
    ("conversion_rate", "In-store conversion rate (fraction, e.g. 0.15)"),
    ("ingredient_cost_ratio", "Ingredient cost ratio (fraction of price)"),
    ("packaging_cost_ratio", "Packaging cost ratio (fraction of price)"),
    ("monthly_rent", "Monthly rent (CNY)"),
    ("monthly_labor_cost", "Monthly core labor cost (CNY)"),
    ("monthly_marketing_cost", "Monthly marketing cost (CNY)"),
    ("commission_rate", "Platform commission rate (fraction)"),
    ("platform_fee_rate", "Payment/service fee rate (fraction)"),
    ("initial_investment", "Initial investment (CNY)"),
)


class ForecastCLI:
    """Menu-driven session holding the active project."""

    def __init__(
        self,
        input_func: Callable[[str], str] = input,
        output_func: Callable[..., None] = print,
    ) -> None:
        self._input = input_func
        self._print = output_func
        self.project: Optional[Project] = None

    # ----- input helpers -------------------------------------------------
    def _ask(self, label: str, default: Optional[object] = None) -> str:
        suffix = f" [{default}]" if default is not None else ""
        raw = self._input(f"{label}{suffix}: ").strip()
        if not raw and default is not None:
            return str(default)
        return raw

    def _ask_text(self, label: str, default: Optional[str] = None) -> str:
        while True:
            value = self._ask(label, default)
            if value:
                return value
            self._print("  A value is required.")

    def _ask_number(self, label: str, metric: Optional[str] = None,
                    default: Optional[float] = None) -> float:
        hint = f" ({benchmark_hint(metric)})" if metric else ""
        while True:
            raw = self._ask(f"{label}{hint}", default)
            try:
                value = float(raw)
            except ValueError:
                self._print("  Please enter a numeric value.")
                continue
            if metric is not None:
                message = check_range(metric, value)
                if message:
                    self._print(f"  {message}")
                    continue
            return value

    def _ask_yes_no(self, question: str) -> bool:
        return self._ask(f"{question} (y/n)", "n").lower() in ("y", "yes")

    def _ask_categories(self, default: Optional[Dict[str, float]] = None) -> Dict[str, float]:
        default_text = None
        if default:
            default_text = ", ".join(f"{name}:{ratio}" for name, ratio in default.items())
        while True:
            text = self._ask_text(
                "Category structure as name:ratio pairs (e.g. Rice:0.4, Noodles:0.3, Drinks:0.3)",
                default_text,
            )
            try:
                categories = parse_categories(text)
            except ValueError as exc:
                self._print(f"  Invalid input: {exc}")
                continue
            problems = check_categories(categories)
            if problems:
                for problem in problems:
                    self._print(f"  {problem}")
                continue
            return categories

    def _require_project(self) -> Optional[Project]:
        if self.project is None:
            self._print("No active project. Create, load or import a project first.")
        return self.project

    # ----- main loop -----------------------------------------------------
    def run(self) -> int:
        self._print("=== Satellite Store Business Planning and Forecasting System ===")
        handlers: Dict[str, Callable[[], None]] = {
            "1": self.create_project,
            "2": self.load_project_file,
            "3": self.save_current_project,
            "4": self.import_csv,
            "5": self.adjust_parameters,
            "6": self.show_dashboard,
            "7": self.export_report,
            "8": self.list_projects,
        }
        while True:
            self._print("")
            for line in MENU_LINES:
                self._print(line)
            if self.project is not None:
                self._print(f"[Active project: {self.project.name}]")
            try:
                choice = self._ask("Select an option")
                if choice == "0":
                    self._print("Goodbye.")
                    return 0
                handler = handlers.get(choice)
                if handler is None:
                    self._print("Invalid option.")
                    continue
                handler()
            except (KeyboardInterrupt, EOFError):
                self._print("\nExiting.")
                return 0
            except Exception as exc:  # keep the session alive on user errors
                self._print(f"Error: {exc}")

    # ----- actions -------------------------------------------------------
    def create_project(self) -> None:
        self._print("\n-- New project --")
        name = self._ask_text("Project (store) name")
        city = self._ask_text("City")
        area = self._ask_text("Region")
        circle = self._ask_text(
            "Business district type (e.g. commercial street, office, mall, campus, residential)"
        )
        categories = self._ask_categories()

        numbers: Dict[str, float] = {}
        for attribute, label in NUMERIC_INPUTS:
            numbers[attribute] = self._ask_number(label, attribute)

        project = Project(
            name=name,
            city=city,
            area=area,
            business_circle_type=circle,
            categories=categories,
            **numbers,
        )
        if not self._report_validation(project):
            if not self._ask_yes_no("Keep this project despite the errors above?"):
                self._print("Project discarded.")
                return
        self.project = project
        self._print(f"Project '{name}' created. Use option 3 to save it.")

    def _report_validation(self, project: Project) -> bool:
        """Print validation results. Returns True when there are no errors."""
        errors, warnings = validate_project(project)
        for error in errors:
            self._print(f"  ERROR: {error}")
        for warning in warnings:
            self._print(f"  WARNING: {warning}")
        if not errors and not warnings:
            self._print("  Validation passed with no warnings.")
        return not errors

    def load_project_file(self) -> None:
        files = list_project_files()
        if not files:
            self._print("No saved projects found.")
            return
        for index, path in enumerate(files, start=1):
            self._print(f"  {index}. {path.name}")
        raw = self._ask("Select project number", "1")
        try:
            selected = files[int(raw) - 1]
        except (ValueError, IndexError):
            self._print("Invalid selection.")
            return
        self.project = load_project(selected)
        self._print(f"Loaded project '{self.project.name}'.")

    def save_current_project(self) -> None:
        project = self._require_project()
        if project is None:
            return
        path = save_project(project)
        self._print(f"Project saved to: {path}")

    def list_projects(self) -> None:
        files = list_project_files()
        if not files:
            self._print("No saved projects found.")
            return
        for path in files:
            self._print(f"  {path.name}")

    def import_csv(self) -> None:
        raw = self._ask("CSV file path", str(TEMPLATE_PATH))
        projects, messages = import_projects_from_csv(Path(raw))
        for message in messages:
            self._print(f"  {message}")
        if not projects:
            self._print("No valid projects were imported.")
            return
        for project in projects:
            path = save_project(project)
            self._print(f"  Saved '{project.name}' -> {path}")
        self.project = projects[0]
        self._print(f"Imported {len(projects)} project(s); '{self.project.name}' is now active.")

    def adjust_parameters(self) -> None:
        project = self._require_project()
        if project is None:
            return
        self._print("  1) Platform subsidy rate")
        self._print("  2) Price elasticity coefficient")
        self._print("  3) Category influence factor")
        self._print("  4) Category structure")
        self._print("  0) Back")
        choice = self._ask("Select parameter")
        if choice == "1":
            project.subsidy_rate = self._ask_number(
                "Platform subsidy rate (0.05 = 5%)", "subsidy_rate", project.subsidy_rate)
        elif choice == "2":
            project.price_elasticity = self._ask_number(
                "Price elasticity coefficient", "price_elasticity", project.price_elasticity)
        elif choice == "3":
            project.category_influence_factor = self._ask_number(
                "Category influence factor", "category_influence_factor",
                project.category_influence_factor)
        elif choice == "4":
            project.categories = self._ask_categories(project.categories)
        elif choice == "0":
            return
        else:
            self._print("Invalid option.")
            return
        self._print("Parameter updated. Run the dashboard (option 6) to see the effect.")

    def _analyze(self, project: Project) -> Tuple[dict, dict]:
        prediction = predict_daily_orders(project)
        results = analyze_costs_and_profits(project, prediction)
        results.update(perform_sensitivity_analysis(project, results))
        return prediction, results

    def show_dashboard(self) -> None:
        project = self._require_project()
        if project is None:
            return
        _, results = self._analyze(project)
        self._print("\n-- Key performance indicators --")
        kpis: List[Tuple[str, str]] = [
            ("Average daily orders", f"{results['predicted_daily_orders']:.1f} orders/day"),
            ("Customer unit price (after subsidy)", f"{results['avg_item_price']:.2f} CNY"),
            ("Gross profit margin", f"{results['gross_profit_margin']:.1f}%"),
            ("Net profit (monthly)", f"{results['net_profit']:,.0f} CNY"),
            ("Payback period", format_payback(results["payback_period_months"])),
        ]
        for label, value in kpis:
            self._print(f"  {label:<38}{value}")

        self._print("\n-- Break-even analysis --")
        break_even = results["break_even_daily_orders"]
        if break_even == float("inf"):
            self._print("  Break-even is not reachable (contribution per order not positive).")
        else:
            predicted = results["predicted_daily_orders"]
            margin = (predicted / break_even - 1.0) * 100.0 if break_even > 0 else 0.0
            self._print(f"  Break-even daily orders: {break_even:.1f}")
            self._print(f"  Safety margin over break-even: {margin:.1f}%")

        self._print("\n-- Top sensitivity factors (net profit impact of +10%) --")
        for name, impact in results["sensitivity_analysis"][:5]:
            self._print(f"  {name:<30}{impact:+.2f}%")

        self._print("\n-- Improvement suggestions --")
        for index, text in enumerate(results["suggestions"], start=1):
            self._print(f"  {index}. {text}")

    def export_report(self) -> None:
        project = self._require_project()
        if project is None:
            return
        _, results = self._analyze(project)
        path = generate_md_report(project, results)
        self._print(f"Feasibility report written to: {path}")


def main(argv: Optional[List[str]] = None) -> int:
    """Start the interactive command-line session."""
    return ForecastCLI().run()
