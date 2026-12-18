"""Interactive command-line interface for the store forecasting tool."""
from __future__ import annotations

import argparse
import sys
from typing import Callable, Optional

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.csv_importer import run_csv_import
from ..core.paths import TEMPLATE_CSV_PATH
from ..core.project_models import Project, parse_categories_text
from ..core.project_store import list_project_files, load_project, save_project
from ..core.validation import (
    BENCHMARKS,
    RULES_BY_FIELD,
    consistency_warnings,
    validate_project,
)
from .report_generator import generate_md_report

CREATE_NUMERIC_FIELDS: tuple[str, ...] = (
    "longitude",
    "latitude",
    "avg_item_price",
    "daily_customers",
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "monthly_rent",
    "monthly_labor_cost",
    "monthly_marketing_cost",
    "commission_rate",
    "platform_fee_rate",
    "initial_investment",
)

BENCHMARK_HINT_FIELDS: dict[str, str] = {
    "conversion_rate": "conversion_rate",
    "ingredient_cost_ratio": "ingredient_cost_ratio",
    "monthly_rent": "rent_cost_ratio",
    "monthly_labor_cost": "labor_cost_ratio",
    "monthly_marketing_cost": "marketing_cost_ratio",
}

MENU_TEXT = """
==================================================
 Satellite Store Business Planning & Forecasting
==================================================
 1. Create new project
 2. Load project
 3. Save current project
 4. Edit parameters
 5. Import projects from CSV
 6. Run order forecast and cost analysis
 7. Show break-even and sensitivity analysis
 8. Validate current project
 9. Export feasibility report (Markdown)
 0. Exit
"""


def _prompt_number(label: str, minimum: float, maximum: float, default: Optional[float] = None) -> float:
    while True:
        suffix = f" [default {default}]" if default is not None else ""
        raw = input(f"{label} ({minimum:g} ~ {maximum:g}){suffix}: ").strip()
        if not raw and default is not None:
            return float(default)
        try:
            value = float(raw)
        except ValueError:
            print("  Please enter a number.")
            continue
        if minimum <= value <= maximum:
            return value
        print(f"  Value must be between {minimum:g} and {maximum:g}.")


def _prompt_text(label: str, default: Optional[str] = None) -> str:
    suffix = f" [default {default}]" if default else ""
    while True:
        raw = input(f"{label}{suffix}: ").strip()
        if raw:
            return raw
        if default is not None:
            return default
        print("  This value is required.")


def _prompt_categories() -> dict[str, float]:
    print("Enter category proportions as name:ratio, separated by commas (e.g. Hot Pot:0.6,Snacks:0.4).")
    while True:
        raw = input("Categories (leave empty for none): ").strip()
        if not raw:
            return {}
        try:
            return parse_categories_text(raw)
        except ValueError as exc:
            print(f"  Invalid categories: {exc}")


def _print_messages(title: str, messages: list[str]) -> None:
    if not messages:
        return
    print(title)
    for message in messages:
        print(f"  - {message}")


class ConsoleApp:
    """Holds the current project and dispatches menu actions."""

    def __init__(self) -> None:
        self.project: Optional[Project] = None
        self.handlers: dict[str, Callable[[], None]] = {
            "1": self.create_project,
            "2": self.load_project_menu,
            "3": self.save_project_menu,
            "4": self.edit_parameters,
            "5": self.import_csv_menu,
            "6": self.show_forecast,
            "7": self.show_break_even,
            "8": self.show_validation,
            "9": self.export_report,
        }

    # ------------------------------------------------------------- utilities
    def _require_project(self) -> Optional[Project]:
        if self.project is None:
            print("No project is loaded. Create or load a project first.")
            return None
        return self.project

    def load(self, path_or_name: str) -> None:
        try:
            self.project = load_project(path_or_name)
            print(f"Loaded project '{self.project.name}' from {self.project.file_path}")
        except (OSError, ValueError, KeyError) as exc:
            print(f"Could not load project: {exc}")

    # --------------------------------------------------------------- actions
    def create_project(self) -> None:
        print("Enter the store profile. Benchmark values are shown as hints.")
        name = _prompt_text("Project name")
        city = _prompt_text("City")
        area = _prompt_text("Region / area")
        business_type = _prompt_text("Business district type (e.g. core commercial, residential, office)")
        categories = _prompt_categories()
        values: dict[str, float] = {}
        for field in CREATE_NUMERIC_FIELDS:
            rule = RULES_BY_FIELD[field]
            label = rule.field_name.replace("_", " ").capitalize()
            metric = BENCHMARK_HINT_FIELDS.get(field)
            if metric and metric in BENCHMARKS:
                bench = BENCHMARKS[metric]
                label += f" (benchmark ~{bench.benchmark_value:g})"
            values[field] = _prompt_number(label, rule.min_value, rule.max_value)
        project = Project(
            name=name,
            city=city,
            area=area,
            business_circle_type=business_type,
            categories=categories,
            **values,
        )
        self.project = project
        print(f"Project '{project.name}' created. Use option 3 to save it.")

    def load_project_menu(self) -> None:
        files = list_project_files()
        if files:
            print("Available project files:")
            for index, path in enumerate(files, start=1):
                print(f"  {index}. {path.name}")
        else:
            print("No project files found in the projects directory.")
        raw = input("Enter a number, a project name or a file path (empty to cancel): ").strip()
        if not raw:
            return
        if raw.isdigit() and files and 1 <= int(raw) <= len(files):
            self.load(str(files[int(raw) - 1]))
        else:
            self.load(raw)

    def save_project_menu(self) -> None:
        project = self._require_project()
        if project is None:
            return
        path = save_project(project)
        print(f"Project saved to {path.resolve()}")

    def edit_parameters(self) -> None:
        project = self._require_project()
        if project is None:
            return
        editable = list(RULES_BY_FIELD.keys())
        print("Editable parameters:")
        for index, field in enumerate(editable, start=1):
            current = getattr(project, field)
            print(f"  {index}. {field} = {current}")
        print(f"  {len(editable) + 1}. categories = {project.categories}")
        print(f"  {len(editable) + 2}. name = {project.name}")
        print("  0. Cancel")
        raw = input("Select a parameter: ").strip()
        if not raw or raw == "0":
            return
        if not raw.isdigit():
            print("Invalid selection.")
            return
        choice = int(raw)
        if 1 <= choice <= len(editable):
            field = editable[choice - 1]
            rule = RULES_BY_FIELD[field]
            value = _prompt_number(field, rule.min_value, rule.max_value, getattr(project, field))
            setattr(project, field, value)
        elif choice == len(editable) + 1:
            project.categories = _prompt_categories()
        elif choice == len(editable) + 2:
            project.name = _prompt_text("New project name", project.name)
        else:
            print("Invalid selection.")
            return
        project.touch()
        print("Parameter updated.")

    def import_csv_menu(self) -> None:
        raw = input(f"CSV file path [default {TEMPLATE_CSV_PATH}]: ").strip()
        path = raw or str(TEMPLATE_CSV_PATH)
        job = run_csv_import(path)
        print(f"Import status: {job.status}; records imported: {job.imported_record_count}")
        _print_messages("Import problems:", job.errors)
        if not job.projects:
            return
        for index, project in enumerate(job.projects, start=1):
            print(f"  {index}. {project.name} ({project.city}, {project.business_circle_type})")
        choice = input("Enter the number of the project to work on (empty to skip): ").strip()
        if choice.isdigit() and 1 <= int(choice) <= len(job.projects):
            self.project = job.projects[int(choice) - 1]
            print(f"Working project set to '{self.project.name}'. Use option 3 to save it.")

    def show_forecast(self) -> None:
        project = self._require_project()
        if project is None:
            return
        prediction = predict_daily_orders(project)
        results = analyze_costs_and_profits(project, prediction)
        print("\n--- Order volume forecast ---")
        print(f"Exposure (location-adjusted): {results['exposure_volume']:.1f} customers/day")
        print(f"Category match factor:        {results['category_match']:.3f}")
        print(f"In-store conversion rate:     {results['in_store_conversion_rate']:.2%}")
        print(f"Platform subsidy rate:        {results['platform_subsidy_rate']:.2%}")
        print(f"Customer unit price:          {results['customer_unit_price']:.2f} yuan")
        print(f"Order conversion rate:        {results['order_conversion_rate']:.2%}")
        print(f"Average daily orders:         {results['predicted_daily_orders']:.1f}")
        curves = results["period_order_curves"]
        print("Fluctuation curves (orders/day): "
              f"weekday {curves['weekday']:.1f}, weekend {curves['weekend']:.1f}, "
              f"holiday {curves['holiday']:.1f}")
        print("\n--- Cost and profit analysis ---")
        print(f"Monthly revenue:        {results['monthly_revenue']:,.2f} yuan")
        print(f"Gross profit margin:    {results['gross_profit_margin']:.2%}")
        print(f"Monthly net profit:     {results['net_profit']:,.2f} yuan")
        payback = results["payback_period_months"]
        payback_text = "never pays back" if payback == float("inf") else f"{payback:.1f} months"
        print(f"Payback period:         {payback_text}")
        _print_messages("Tier adjustments:", results["tier_notes"])

    def show_break_even(self) -> None:
        project = self._require_project()
        if project is None:
            return
        results = analyze_costs_and_profits(project, predict_daily_orders(project))
        results.update(perform_sensitivity_analysis(project, results))
        breakeven = results["break_even_daily_orders"]
        predicted = results["predicted_daily_orders"]
        print("\n--- Break-even analysis ---")
        if breakeven == float("inf"):
            print("Break-even volume: not reachable (non-positive unit contribution).")
        else:
            print(f"Break-even volume: {breakeven:.1f} orders/day (forecast {predicted:.1f})")
        print("\n--- Sensitivity ranking (net profit swing for +/-10% change) ---")
        for rank, (factor, swing) in enumerate(results["sensitivity_analysis"], start=1):
            print(f"  {rank:>2}. {factor:<30} {swing:>12,.2f} yuan/month")
        print("\n--- Improvement suggestions ---")
        for index, text in enumerate(results["suggestions"], start=1):
            print(f"  {index}. {text}")

    def show_validation(self) -> None:
        project = self._require_project()
        if project is None:
            return
        errors = validate_project(project)
        warnings = consistency_warnings(project)
        if not errors and not warnings:
            print("The project passed all validation checks.")
        _print_messages("Errors:", errors)
        _print_messages("Consistency prompts:", warnings)

    def export_report(self) -> None:
        project = self._require_project()
        if project is None:
            return
        results = analyze_costs_and_profits(project, predict_daily_orders(project))
        results.update(perform_sensitivity_analysis(project, results))
        path = generate_md_report(project, results)
        print(f"Feasibility report written to: {path}")

    # ------------------------------------------------------------------ loop
    def run(self) -> None:
        while True:
            print(MENU_TEXT)
            choice = input("Select an option: ").strip()
            if choice == "0":
                print("Goodbye.")
                return
            handler = self.handlers.get(choice)
            if handler is None:
                print("Unknown option, please try again.")
                continue
            try:
                handler()
            except (ValueError, OSError, KeyError) as exc:
                print(f"Operation failed: {exc}")


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="store_forecasting_tool",
        description="Satellite store business planning and forecasting tool.",
    )
    parser.add_argument("--project", help="project name or JSON file path to load at start")
    parser.add_argument("--import-csv", metavar="CSV", help="import projects from a CSV file at start")
    parser.add_argument(
        "--report",
        action="store_true",
        help="generate the Markdown feasibility report for the loaded project and exit",
    )
    return parser


def main(argv: Optional[list[str]] = None) -> int:
    """Program entry point. Returns a process exit code."""
    args = build_arg_parser().parse_args(argv)
    app = ConsoleApp()
    if args.import_csv:
        job = run_csv_import(args.import_csv)
        print(f"Import status: {job.status}; records imported: {job.imported_record_count}")
        _print_messages("Import problems:", job.errors)
        if job.projects:
            app.project = job.projects[0]
            print(f"Working project set to '{app.project.name}'.")
    if args.project:
        app.load(args.project)
    if args.report:
        if app.project is None:
            print("No project loaded; cannot generate a report.")
            return 1
        app.export_report()
        return 0
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
