"""Interactive command-line interface."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable, Dict, Optional

from ..analysis.cost_analyzer import (
    NO_PAYBACK_MONTHS,
    analyze_costs_and_profits,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import predict_daily_orders
from ..core.csv_importer import TEMPLATE_PATH, import_projects_from_csv
from ..core.project_models import (
    PROJECTS_DIR,
    Project,
    list_project_files,
    load_project,
    save_project,
)
from ..core.validation import validate_project
from .report_generator import generate_md_report

MENU = """
1. Create new project
2. Load project from JSON
3. Save current project
4. Import projects from CSV
5. Adjust subsidy / price elasticity / category influence
6. Run order forecast and cost analysis
7. Export feasibility report (Markdown)
0. Exit
"""


class CLISession:
    """Holds the interactive session state and dispatches menu actions."""

    def __init__(self, input_func: Callable[[str], str] = input,
                 output_func: Callable[..., None] = print) -> None:
        self.ask = input_func
        self.out = output_func
        self.project: Optional[Project] = None
        self.forecast: Optional[Dict[str, Any]] = None
        self.analysis: Optional[Dict[str, Any]] = None

    # ----- prompt helpers -------------------------------------------------
    def _prompt_text(self, label: str, required: bool = True, default: str = "") -> str:
        while True:
            raw = self.ask(f"{label}: ").strip()
            if raw:
                return raw
            if not required:
                return default
            self.out("  This field is required.")

    def _prompt_number(self, label: str, default: Optional[float] = None,
                       low: Optional[float] = None, high: Optional[float] = None) -> float:
        while True:
            suffix = f" [{default}]" if default is not None else ""
            raw = self.ask(f"{label}{suffix}: ").strip()
            if raw == "" and default is not None:
                return float(default)
            try:
                value = float(raw)
            except ValueError:
                self.out("  Please enter a number.")
                continue
            if (low is not None and value < low) or (high is not None and value > high):
                self.out(f"  Value must be between {low} and {high}.")
                continue
            return value

    def _prompt_categories(self) -> Dict[str, float]:
        while True:
            raw = self.ask("Category proportions (e.g. Rice bowls:0.5, Drinks:0.3, Snacks:0.2): ").strip()
            try:
                categories: Dict[str, float] = {}
                for part in raw.split(","):
                    if not part.strip():
                        continue
                    name, _, value = part.rpartition(":")
                    if not name.strip() or not value.strip():
                        raise ValueError("bad pair")
                    categories[name.strip()] = float(value)
                if not categories:
                    raise ValueError("no categories")
                return categories
            except ValueError:
                self.out("  Invalid format. Use name:ratio pairs separated by commas.")

    def _show_validation(self, errors: list, warnings: list) -> None:
        for message in errors:
            self.out(f"  ERROR: {message}")
        for message in warnings:
            self.out(f"  WARNING: {message}")

    def _require_project(self) -> bool:
        if self.project is None:
            self.out("No project loaded. Create, load or import a project first.")
            return False
        return True

    # ----- menu actions ---------------------------------------------------
    def create_project(self) -> None:
        self.out("Enter project parameters (defaults are shown in brackets).")
        name = self._prompt_text("Project name")
        city = self._prompt_text("City")
        area = self._prompt_text("Region (area)", required=False)
        business_circle_type = self._prompt_text(
            "Business district type (e.g. core commercial, office, community, "
            "university, transport hub, residential)"
        )
        longitude = self._prompt_number("Longitude", low=-180, high=180)
        latitude = self._prompt_number("Latitude", low=-90, high=90)
        categories = self._prompt_categories()
        avg_item_price = self._prompt_number("Average item price", low=1, high=1000)
        daily_customers = self._prompt_number("Daily customer traffic", low=1, high=100000)
        conversion_rate = self._prompt_number("In-store conversion rate (0-1)", default=0.25,
                                              low=0.01, high=1.0)
        ingredient_cost_ratio = self._prompt_number("Ingredient cost ratio (0-1)", default=0.32,
                                                    low=0.05, high=0.8)
        packaging_cost_ratio = self._prompt_number("Packaging cost ratio (0-1)", default=0.04,
                                                   low=0.0, high=0.25)
        monthly_rent = self._prompt_number("Monthly rent", low=0)
        monthly_labor_cost = self._prompt_number("Monthly labor cost", low=0)
        monthly_marketing_cost = self._prompt_number("Monthly marketing cost", low=0)
        commission_rate = self._prompt_number("Commission rate (0-1)", default=0.18,
                                              low=0.0, high=0.4)
        platform_fee_rate = self._prompt_number("Platform fee rate (0-1)", default=0.06,
                                                low=0.0, high=0.3)
        initial_investment = self._prompt_number("Initial investment", low=0)

        project = Project(
            name=name,
            city=city,
            area=area,
            business_circle_type=business_circle_type,
            longitude=longitude,
            latitude=latitude,
            categories=categories,
            avg_item_price=avg_item_price,
            daily_customers=daily_customers,
            conversion_rate=conversion_rate,
            ingredient_cost_ratio=ingredient_cost_ratio,
            packaging_cost_ratio=packaging_cost_ratio,
            monthly_rent=monthly_rent,
            monthly_labor_cost=monthly_labor_cost,
            monthly_marketing_cost=monthly_marketing_cost,
            commission_rate=commission_rate,
            platform_fee_rate=platform_fee_rate,
            initial_investment=initial_investment,
        )
        errors, warnings = validate_project(project)
        self._show_validation(errors, warnings)
        if errors:
            self.out("Project not created. Please correct the errors and try again.")
            return
        self.project = project
        self.forecast = None
        self.analysis = None
        self.out(f"Project '{name}' created.")

    def load_project_menu(self) -> None:
        files = list_project_files()
        if not files:
            self.out(f"No project files found in {PROJECTS_DIR}.")
            choice = self._prompt_text("Enter a project file path", required=False)
            if not choice:
                return
        else:
            for index, path in enumerate(files, start=1):
                self.out(f"  {index}. {path.name}")
            choice = self.ask("Select a file number or enter a path: ").strip()
        if choice.isdigit() and files and 1 <= int(choice) <= len(files):
            path: Path = files[int(choice) - 1]
        else:
            path = Path(choice)
        self.project = load_project(path)
        self.forecast = None
        self.analysis = None
        self.out(f"Loaded project '{self.project.name}' from {self.project.file_path}.")

    def save_project_menu(self) -> None:
        if not self._require_project():
            return
        path = save_project(self.project)
        self.out(f"Project saved to {path}.")

    def import_csv_menu(self) -> None:
        path = self._prompt_text(f"CSV file path (template: {TEMPLATE_PATH})")
        projects, record = import_projects_from_csv(path)
        valid = []
        for project in projects:
            errors, warnings = validate_project(project)
            if errors:
                self.out(f"Skipped '{project.name}':")
                self._show_validation(errors, [])
                continue
            self._show_validation([], warnings)
            valid.append(project)
        self.out(f"Imported {record.imported_record_count} record(s); {len(valid)} valid.")
        if not valid:
            return
        for project in valid:
            save_project(project)
        self.project = valid[0]
        self.forecast = None
        self.analysis = None
        self.out(f"Saved {len(valid)} project(s) to {PROJECTS_DIR}; '{valid[0].name}' is now active.")

    def adjust_parameters_menu(self) -> None:
        if not self._require_project():
            return
        while True:
            self.out("1. Platform subsidy rate (current: "
                     f"{self.project.subsidy_rate:.2%})")
            self.out("2. Price elasticity coefficient (current: "
                     f"{self.project.price_elasticity:.2f})")
            self.out("3. Category influence factor (current: "
                     f"{self.project.category_influence_factor:.2f})")
            self.out("4. Influence factor for a single category")
            self.out("0. Back")
            choice = self.ask("Select an option: ").strip()
            if choice == "1":
                self.project.subsidy_rate = self._prompt_number(
                    "Platform subsidy rate (0-0.5)", default=self.project.subsidy_rate,
                    low=0.0, high=0.5)
            elif choice == "2":
                self.project.price_elasticity = self._prompt_number(
                    "Price elasticity coefficient (0-5)",
                    default=self.project.price_elasticity, low=0.0, high=5.0)
            elif choice == "3":
                self.project.category_influence_factor = self._prompt_number(
                    "Category influence factor (0.1-3)",
                    default=self.project.category_influence_factor, low=0.1, high=3.0)
            elif choice == "4":
                name = self._prompt_text("Category name")
                if name not in self.project.categories:
                    self.out("  Category not found in the project.")
                    continue
                value = self._prompt_number(f"Influence factor for '{name}' (0.1-3)",
                                            default=self.project.category_influences.get(name, 1.0),
                                            low=0.1, high=3.0)
                self.project.category_influences[name] = value
            elif choice == "0":
                return
            else:
                self.out("Unknown option.")
                continue
            self.forecast = None
            self.analysis = None

    def _ensure_analysis(self) -> Dict[str, Any]:
        if self.forecast is None:
            self.forecast = predict_daily_orders(self.project)
        if self.analysis is None:
            analysis = analyze_costs_and_profits(self.project, self.forecast)
            analysis.update(perform_sensitivity_analysis(self.project, analysis))
            self.analysis = analysis
        return self.analysis

    def run_analysis(self) -> None:
        if not self._require_project():
            return
        self.forecast = predict_daily_orders(self.project)
        self.analysis = None
        analysis = self._ensure_analysis()
        self._print_kpis(analysis)
        self._print_periods(self.forecast)
        self._print_sensitivity(analysis)
        self.out("Improvement suggestions:")
        for index, text in enumerate(analysis["suggestions"], start=1):
            self.out(f"  {index}. {text}")

    def export_report(self) -> None:
        if not self._require_project():
            return
        analysis = self._ensure_analysis()
        path = generate_md_report(self.project, analysis)
        self.out(f"Feasibility report written to {path}")

    def _print_kpis(self, analysis: Dict[str, Any]) -> None:
        payback = analysis["payback_period_months"]
        payback_text = "not reached" if payback >= NO_PAYBACK_MONTHS else f"{payback:.1f}"
        self.out("")
        self.out("Key performance indicators")
        self.out(f"  Average daily order volume : {analysis['predicted_daily_orders']:.1f} orders/day")
        self.out(f"  Customer unit price        : {analysis['avg_item_price']:.2f}")
        self.out(f"  Gross profit margin        : {analysis['gross_profit_margin'] * 100:.2f}%")
        self.out(f"  Net profit (monthly)       : {analysis['net_profit']:,.2f}")
        self.out(f"  Payback period             : {payback_text} months")

    def _print_periods(self, forecast: Dict[str, Any]) -> None:
        self.out("Order volume by time period")
        for period, values in forecast["time_periods"].items():
            self.out(f"  {period:<8}: fluctuation {values['volume_fluctuation']:.3f}, "
                     f"{values['daily_orders']:.1f} orders/day")

    def _print_sensitivity(self, analysis: Dict[str, Any]) -> None:
        self.out("Sensitivity ranking (impact on net profit for a +10% change)")
        for index, (label, value) in enumerate(analysis["sensitivity_analysis"], start=1):
            self.out(f"  {index:>2}. {label:<26} {value:.2f}%")

    # ----- main loop ------------------------------------------------------
    def run(self) -> None:
        self.out("=== Satellite Store Business Planning and Forecasting System ===")
        while True:
            self.out(MENU)
            try:
                choice = self.ask("Select an option: ").strip()
                if choice == "1":
                    self.create_project()
                elif choice == "2":
                    self.load_project_menu()
                elif choice == "3":
                    self.save_project_menu()
                elif choice == "4":
                    self.import_csv_menu()
                elif choice == "5":
                    self.adjust_parameters_menu()
                elif choice == "6":
                    self.run_analysis()
                elif choice == "7":
                    self.export_report()
                elif choice == "0":
                    self.out("Goodbye.")
                    return
                else:
                    self.out("Unknown option.")
            except EOFError:
                self.out("")
                return
            except (ValueError, OSError, KeyError) as exc:
                self.out(f"Error: {exc}")


def main(argv: Optional[list] = None) -> int:
    """Start the interactive command-line interface."""
    session = CLISession()
    session.run()
    return 0
