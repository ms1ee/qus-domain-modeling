"""Interactive command-line interface for the store planning and forecasting system."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Callable

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.csv_importer import DEFAULT_VALUES, import_projects_from_csv
from ..core.project_models import (
    BUSINESS_CIRCLE_TYPES,
    PROJECTS_DIR,
    TEMPLATE_CSV_PATH,
    Project,
    list_project_files,
    load_project,
    parse_category_text,
    parse_ratio,
    save_project,
    validate_project,
)
from .report_generator import EVALUATION_DIR, generate_md_report

MENU = """
==== Satellite Store Business Planning and Forecasting ====
 1. Create new project
 2. Load project
 3. Save current project
 4. Edit project parameters
 5. Edit category structure
 6. Forecast settings (subsidy / elasticity / category influence)
 7. Import projects from CSV (template: src/data/template.csv)
 8. Show forecast and KPIs
 9. Export Markdown feasibility report
10. List saved projects
 0. Exit
"""

# (attribute, label, kind) where kind is "text", "number" or "rate"
FIELD_SPECS: tuple[tuple[str, str, str], ...] = (
    ("city", "City", "text"),
    ("area", "Region / area", "text"),
    ("business_circle_type", f"Business district type ({'/'.join(BUSINESS_CIRCLE_TYPES)})", "text"),
    ("longitude", "Longitude", "number"),
    ("latitude", "Latitude", "number"),
    ("avg_item_price", "Average item price (CNY)", "number"),
    ("daily_customers", "Daily passing customers (exposure base)", "number"),
    ("conversion_rate", "In-store conversion rate (0-1 or %)", "rate"),
    ("ingredient_cost_ratio", "Ingredient cost ratio (0-1 or %)", "rate"),
    ("packaging_cost_ratio", "Packaging cost ratio (0-1 or %)", "rate"),
    ("monthly_rent", "Monthly rent (CNY)", "number"),
    ("monthly_labor_cost", "Monthly core personnel cost (CNY)", "number"),
    ("monthly_marketing_cost", "Monthly promotion cost (CNY)", "number"),
    ("commission_rate", "Platform commission rate (0-1 or %)", "rate"),
    ("platform_fee_rate", "Platform service fee rate (0-1 or %)", "rate"),
    ("initial_investment", "Initial investment (CNY)", "number"),
)

DEFAULT_CATEGORIES = {"main meals": 0.5, "drinks": 0.2, "snacks": 0.15, "desserts": 0.15}


class ForecastingConsole:
    """Menu-driven console application."""

    def __init__(
        self,
        input_func: Callable[[str], str] = input,
        output_func: Callable[..., None] = print,
    ) -> None:
        self.project: Project | None = None
        self._input = input_func
        self._print = output_func

    # ----- input helpers -------------------------------------------------
    def _ask_text(self, label: str, default: str | None) -> str:
        while True:
            suffix = f" [{default}]" if default not in (None, "") else ""
            raw = self._input(f"{label}{suffix}: ").strip()
            if raw:
                return raw
            if default is not None:
                return default
            self._print("A value is required.")

    def _ask_number(self, label: str, default: float, is_rate: bool = False) -> float:
        while True:
            raw = self._input(f"{label} [{default:g}]: ").strip()
            if raw == "":
                return float(default)
            try:
                if raw.endswith("%"):
                    return float(raw[:-1]) / 100.0
                value = float(raw.replace(",", ""))
            except ValueError:
                self._print("Please enter a number.")
                continue
            if is_rate and value > 1:
                self._print("Rates must be between 0 and 1 (e.g. 0.3 or 30%).")
                continue
            return value

    def _ask_categories(self, current: dict[str, float]) -> dict[str, float]:
        default_text = ", ".join(f"{name}:{share:g}" for name, share in current.items())
        while True:
            raw = self._input(
                f"Categories as name:ratio pairs, comma separated [{default_text}]: "
            ).strip()
            text = raw or default_text
            try:
                return parse_category_text(text)
            except ValueError as exc:
                self._print(f"Invalid categories: {exc}")

    def _collect_fields(self, current: dict[str, object]) -> dict[str, object]:
        values: dict[str, object] = {}
        for attribute, label, kind in FIELD_SPECS:
            if kind == "text":
                values[attribute] = self._ask_text(label, str(current[attribute]))
            else:
                values[attribute] = self._ask_number(
                    label, float(current[attribute]), is_rate=(kind == "rate")  # type: ignore[arg-type]
                )
        return values

    def _ask_name(self, default: str | None = None) -> str:
        while True:
            name = self._ask_text("Project (store) name", default)
            if any(char in name for char in '\\/:*?"<>|'):
                self._print('Name must not contain any of \\ / : * ? " < > |')
                continue
            return name

    def _require_project(self) -> Project | None:
        if self.project is None:
            self._print("No project is loaded. Create or load a project first.")
            return None
        return self.project

    def _print_messages(self, errors: list[str], warnings: list[str]) -> None:
        for error in errors:
            self._print(f"ERROR: {error}")
        for warning in warnings:
            self._print(f"WARNING: {warning}")
        if not errors and not warnings:
            self._print("Validation passed with no warnings.")

    def _compute(self, project: Project) -> tuple[dict, dict]:
        forecast = predict_daily_orders(project)
        results = analyze_costs_and_profits(project, forecast)
        results.update(perform_sensitivity_analysis(project, results))
        return forecast, results

    # ----- actions -------------------------------------------------------
    def _create_project(self) -> None:
        name = self._ask_name()
        values = self._collect_fields(dict(DEFAULT_VALUES))
        categories = self._ask_categories(DEFAULT_CATEGORIES)
        project = Project(name=name, categories=categories, **values)  # type: ignore[arg-type]
        errors, warnings = validate_project(project)
        self._print_messages(errors, warnings)
        if errors:
            self._print("Project not created; please correct the errors and try again.")
            return
        self.project = project
        path = save_project(project)
        self._print(f"Project created and saved to {path}")

    def _load_project(self) -> None:
        files = list_project_files()
        if files:
            for index, path in enumerate(files, start=1):
                self._print(f"  {index}. {path.name}")
        else:
            self._print(f"No saved projects found in {PROJECTS_DIR}.")
        raw = self._input("Enter a number from the list or a JSON file path: ").strip()
        if not raw:
            return
        if raw.isdigit() and files and 1 <= int(raw) <= len(files):
            path = files[int(raw) - 1]
        else:
            path = Path(raw)
        if not path.exists():
            self._print(f"File not found: {path}")
            return
        self.project = load_project(path)
        errors, warnings = validate_project(self.project)
        self._print(f"Loaded project '{self.project.name}' from {path}")
        self._print_messages(errors, warnings)

    def _save_project(self) -> None:
        project = self._require_project()
        if project is None:
            return
        path = save_project(project)
        self._print(f"Project saved to {path}")

    def _edit_parameters(self) -> None:
        project = self._require_project()
        if project is None:
            return
        self._print("Press Enter to keep the current value.")
        current = {attribute: getattr(project, attribute) for attribute, _, _ in FIELD_SPECS}
        values = self._collect_fields(current)
        for attribute, value in values.items():
            setattr(project, attribute, value)
        project.touch()
        errors, warnings = validate_project(project)
        self._print_messages(errors, warnings)

    def _edit_categories(self) -> None:
        project = self._require_project()
        if project is None:
            return
        project.categories = self._ask_categories(project.categories)
        errors, warnings = validate_project(project)
        self._print_messages(errors, warnings)

    def _forecast_settings(self) -> None:
        project = self._require_project()
        if project is None:
            return
        project.platform_subsidy_rate = self._ask_number(
            "Platform subsidy rate (0-1 or %)", project.platform_subsidy_rate, is_rate=True
        )
        project.price_elasticity = self._ask_number("Price elasticity coefficient", project.price_elasticity)
        project.category_influence_factor = self._ask_number(
            "Category influence factor", project.category_influence_factor
        )
        errors, warnings = validate_project(project)
        self._print_messages(errors, warnings)

    def _import_csv(self) -> None:
        raw = self._input(f"CSV file path [{TEMPLATE_CSV_PATH}]: ").strip()
        path = Path(raw) if raw else TEMPLATE_CSV_PATH
        if not path.exists():
            self._print(f"File not found: {path}")
            return
        projects, messages = import_projects_from_csv(path)
        for message in messages:
            self._print(message)
        if not projects:
            self._print("No valid projects were imported.")
            return
        for project in projects:
            save_project(project)
        self.project = projects[0]
        self._print(f"Imported {len(projects)} project(s); '{projects[0].name}' is now active.")

    def _show_results(self) -> None:
        project = self._require_project()
        if project is None:
            return
        forecast, results = self._compute(project)
        self._print("")
        self._print(f"---- KPIs for {project.name} ----")
        self._print(f"Average daily orders      : {results['predicted_daily_orders']:.2f}")
        self._print(f"Customer unit price (CNY) : {results['avg_item_price']:.2f}")
        self._print(f"Gross profit margin       : {results['gross_profit_margin']:.1%}")
        self._print(f"Net profit (CNY/month)    : {results['net_profit']:,.2f}")
        payback = results["payback_period_months"]
        payback_text = "never within horizon" if payback >= 999.0 else f"{payback:.1f} months"
        self._print(f"Payback period            : {payback_text}")
        self._print(f"Break-even daily orders   : {results['break_even_daily_orders']:.2f}")
        self._print("")
        self._print("Fluctuation curve (orders/day):")
        self._print(f"  Weekday : {forecast['weekday_orders']:.2f}")
        self._print(f"  Weekend : {forecast['weekend_orders']:.2f}")
        self._print(f"  Holiday : {forecast['holiday_orders']:.2f}")
        self._print("")
        self._print("Sensitivity ranking (monthly profit swing, CNY):")
        for rank, (factor, swing) in enumerate(results["sensitivity_analysis"], start=1):
            self._print(f"  {rank:>2}. {factor:<26} {swing:,.2f}")
        self._print("")
        self._print("Improvement suggestions:")
        for index, suggestion in enumerate(results["suggestions"], start=1):
            self._print(f"  {index}. {suggestion}")

    def _export_report(self) -> None:
        project = self._require_project()
        if project is None:
            return
        _, results = self._compute(project)
        path = generate_md_report(project, results)
        self._print(f"Feasibility report written to {path}")
        self._print(f"Chart directory: {EVALUATION_DIR}")

    def _list_projects(self) -> None:
        files = list_project_files()
        if not files:
            self._print(f"No saved projects in {PROJECTS_DIR}.")
            return
        for path in files:
            self._print(f"  {path.name}")

    # ----- main loop -----------------------------------------------------
    def run(self) -> int:
        actions: dict[str, Callable[[], None]] = {
            "1": self._create_project,
            "2": self._load_project,
            "3": self._save_project,
            "4": self._edit_parameters,
            "5": self._edit_categories,
            "6": self._forecast_settings,
            "7": self._import_csv,
            "8": self._show_results,
            "9": self._export_report,
            "10": self._list_projects,
        }
        while True:
            self._print(MENU)
            if self.project is not None:
                self._print(f"Active project: {self.project.name}")
            try:
                choice = self._input("Select an option: ").strip()
                if choice == "0":
                    self._print("Goodbye.")
                    return 0
                action = actions.get(choice)
                if action is None:
                    self._print("Unknown option.")
                    continue
                action()
            except (EOFError, KeyboardInterrupt):
                self._print("\nExiting.")
                return 0
            except Exception as exc:  # keep the console alive on unexpected errors
                self._print(f"Error: {exc}")


def main() -> int:
    """Run the interactive console."""
    return ForecastingConsole().run()


if __name__ == "__main__":
    sys.exit(main())
