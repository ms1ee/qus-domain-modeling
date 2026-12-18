"""Interactive command-line interface for the forecasting tool."""

from __future__ import annotations

import sys
from dataclasses import replace
from pathlib import Path
from typing import Any, Callable

from ..analysis.cost_analyzer import (
    UNRECOVERABLE,
    analyze_costs_and_profits,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import predict_daily_orders
from ..core.data_importer import extract_key_metrics, import_projects_from_csv
from ..core.project_models import (
    BENCHMARKS,
    BUSINESS_CIRCLE_FACTORS,
    PROJECTS_DIR,
    TEMPLATE_CSV,
    Project,
    list_project_files,
    load_project,
    parse_category_text,
    save_project,
)
from .report_generator import EVALUATION_DIR, generate_md_report

MENU_TEXT = """
---------------- Main Menu ----------------
1. Create new project
2. Load project
3. Save current project
4. Import projects from CSV
5. Adjust operational variables
6. Run forecast & cost analysis
7. Export Markdown feasibility report
8. Show current project
0. Exit
-------------------------------------------"""

ADJUSTABLE = {
    "1": ("platform_subsidy_rate", "Platform subsidy rate (0-1)", 0.0, 1.0),
    "2": ("price_elasticity", "Price elasticity coefficient (>=0)", 0.0, None),
    "3": ("category_influence_factor", "Category influence factor (>0)", 0.01, None),
    "4": ("daily_customers", "Daily customer exposure (>=0)", 0.0, None),
    "5": ("avg_item_price", "Average item price (CNY)", 0.01, None),
    "6": ("conversion_rate", "Order conversion rate (0-1)", 0.0, 1.0),
    "7": ("ingredient_cost_ratio", "Ingredient cost ratio (0-1)", 0.0, 1.0),
    "8": ("monthly_rent", "Monthly rent (CNY)", 0.0, None),
    "9": ("monthly_labor_cost", "Monthly labor cost (CNY)", 0.0, None),
}


def ask_text(prompt: str, default: str | None = None, required: bool = False) -> str:
    suffix = f" [{default}]" if default not in (None, "") else ""
    while True:
        raw = input(f"{prompt}{suffix}: ").strip()
        if raw == "" and default is not None:
            return str(default)
        if raw == "" and required:
            print("This value is required.")
            continue
        return raw


def ask_float(prompt: str, default: float | None = None,
              low: float | None = None, high: float | None = None) -> float:
    while True:
        raw = ask_text(prompt, None if default is None else f"{default:g}")
        try:
            value = float(raw)
        except ValueError:
            print("Please enter a number.")
            continue
        if low is not None and value < low:
            print(f"Value must be >= {low:g}.")
            continue
        if high is not None and value > high:
            print(f"Value must be <= {high:g}.")
            continue
        return value


def ask_int(prompt: str, default: int, low: int, high: int) -> int:
    while True:
        try:
            value = int(ask_text(prompt, str(default)))
        except ValueError:
            print("Please enter an integer.")
            continue
        if low <= value <= high:
            return value
        print(f"Please enter a value between {low} and {high}.")


def ask_yes_no(prompt: str, default: bool = True) -> bool:
    hint = "Y/n" if default else "y/N"
    while True:
        raw = input(f"{prompt} ({hint}): ").strip().lower()
        if raw == "":
            return default
        if raw in ("y", "yes"):
            return True
        if raw in ("n", "no"):
            return False
        print("Please answer y or n.")


def _benchmark_hint(attr: str) -> str:
    if attr in BENCHMARKS:
        low, high = BENCHMARKS[attr]
        return f" (benchmark {low:.0%}-{high:.0%})"
    return ""


def _payback_text(value: float) -> str:
    return "not recoverable" if value < 0 else f"{value:.1f} months"


class ForecastingCLI:
    """Stateful interactive menu controller."""

    def __init__(self) -> None:
        self.project: Project | None = None
        self.results: dict[str, Any] | None = None
        self.prediction: dict[str, Any] | None = None

    # ----- main loop -----
    def run(self) -> int:
        print("=== Satellite Store Business Planning and Forecasting System ===")
        handlers: dict[str, Callable[[], None]] = {
            "1": self.create_project,
            "2": self.load_project,
            "3": self.save_project,
            "4": self.import_csv,
            "5": self.adjust_variables,
            "6": self.run_analysis,
            "7": self.export_report,
            "8": self.show_project,
        }
        while True:
            print(MENU_TEXT)
            try:
                choice = input("Select an option: ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if choice == "0":
                break
            handler = handlers.get(choice)
            if handler is None:
                print("Unknown option, please try again.")
                continue
            try:
                handler()
            except (ValueError, OSError, KeyError, ZeroDivisionError) as exc:
                print(f"Error: {exc}")
        print("Goodbye.")
        return 0

    # ----- helpers -----
    def _require_project(self) -> Project | None:
        if self.project is None:
            print("No project is selected. Create, load or import a project first.")
            return None
        return self.project

    def _check_and_report(self, project: Project) -> bool:
        try:
            warnings = project.validate()
        except ValueError as exc:
            print(f"Validation failed: {exc}")
            return False
        if warnings:
            print("Consistency prompts / benchmark warnings:")
            for item in warnings:
                print(f"  - {item}")
            if not ask_yes_no("Continue with these warnings?", True):
                return False
        return True

    # ----- actions -----
    def create_project(self) -> None:
        print("Enter project data. Press Enter to accept the value in brackets.")
        name = ask_text("Project name", required=True)
        city = ask_text("City", "", required=False)
        area = ask_text("Region / area", "")
        print("Business circle types: " + ", ".join(BUSINESS_CIRCLE_FACTORS))
        circle = ask_text("Business circle type", "core_commercial")
        longitude = ask_float("Longitude", 116.40, -180, 180)
        latitude = ask_float("Latitude", 39.90, -90, 90)
        categories = parse_category_text(
            ask_text("Category proportions (e.g. main:0.5,side:0.3,drink:0.2)",
                     "main:0.5,side:0.3,drink:0.2"))
        price = ask_float("Average item price (CNY)", 35.0, 0.01)
        daily_customers = ask_float("Daily customer exposure (passers-by)", 800.0, 0.0)
        conversion = ask_float("Order conversion rate 0-1" + _benchmark_hint("conversion_rate"),
                               0.35, 0.0, 1.0)
        ingredient = ask_float("Ingredient cost ratio 0-1" + _benchmark_hint("ingredient_cost_ratio"),
                               0.33, 0.0, 1.0)
        packaging = ask_float("Packaging cost ratio 0-1" + _benchmark_hint("packaging_cost_ratio"),
                              0.04, 0.0, 1.0)
        rent = ask_float("Monthly rent (CNY)", 20000.0, 0.0)
        labor = ask_float("Monthly labor cost (CNY)", 30000.0, 0.0)
        marketing = ask_float("Monthly marketing cost (CNY)", 3000.0, 0.0)
        commission = ask_float("Commission rate 0-1" + _benchmark_hint("commission_rate"),
                               0.0, 0.0, 1.0)
        platform_fee = ask_float("Platform fee rate 0-1" + _benchmark_hint("platform_fee_rate"),
                                 0.0, 0.0, 1.0)
        investment = ask_float("Initial investment (CNY)", 300000.0, 0.0)
        subsidy = ask_float("Platform subsidy rate 0-1" + _benchmark_hint("platform_subsidy_rate"),
                            0.05, 0.0, 1.0)
        elasticity = ask_float("Price elasticity coefficient", 1.5, 0.0)
        influence = ask_float("Category influence factor", 1.0, 0.01)

        project = Project(
            name=name, city=city, area=area, business_circle_type=circle,
            longitude=longitude, latitude=latitude, categories=categories,
            avg_item_price=price, daily_customers=daily_customers,
            conversion_rate=conversion, ingredient_cost_ratio=ingredient,
            packaging_cost_ratio=packaging, monthly_rent=rent,
            monthly_labor_cost=labor, monthly_marketing_cost=marketing,
            commission_rate=commission, platform_fee_rate=platform_fee,
            initial_investment=investment, platform_subsidy_rate=subsidy,
            price_elasticity=elasticity, category_influence_factor=influence,
        )
        if not self._check_and_report(project):
            print("Project was not created.")
            return
        self.project = project
        self.results = None
        print(f"Project '{name}' created.")
        if ask_yes_no("Save this project to the projects folder?", True):
            print(f"Saved to {save_project(project)}")

    def load_project(self) -> None:
        files = list_project_files()
        if not files:
            print(f"No project files found in {PROJECTS_DIR}.")
            return
        for idx, path in enumerate(files, start=1):
            print(f"  {idx}. {path.name}")
        index = ask_int("Select project number", 1, 1, len(files))
        project = load_project(files[index - 1])
        if not self._check_and_report(project):
            return
        self.project = project
        self.results = None
        print(f"Loaded project '{project.name}'.")

    def save_project(self) -> None:
        project = self._require_project()
        if project is None:
            return
        print(f"Saved to {save_project(project)}")

    def import_csv(self) -> None:
        path_text = ask_text("CSV file path", str(TEMPLATE_CSV))
        projects, errors = import_projects_from_csv(Path(path_text))
        for item in errors:
            print(f"  - skipped: {item}")
        if not projects:
            print("No valid rows were imported.")
            return
        print(f"Imported {len(projects)} project(s). Key metrics:")
        for idx, project in enumerate(projects, start=1):
            metrics = extract_key_metrics(project)
            print(f"  {idx}. {project.name}: orders {metrics['predicted_daily_orders']:.1f}/day, "
                  f"unit price {metrics['avg_item_price']:.2f}, "
                  f"gross margin {metrics['gross_profit_margin']:.1f}%, "
                  f"net profit {metrics['net_profit']:,.0f}/month, "
                  f"payback {_payback_text(float(metrics['payback_period_months']))}")
        if ask_yes_no("Save all imported projects to the projects folder?", True):
            for project in projects:
                save_project(project)
            print(f"Saved to {PROJECTS_DIR}")
        index = ask_int("Select project number to work with", 1, 1, len(projects))
        self.project = projects[index - 1]
        self.results = None

    def adjust_variables(self) -> None:
        project = self._require_project()
        if project is None:
            return
        for key, (attr, label, _, _) in ADJUSTABLE.items():
            print(f"  {key}. {label} [current: {getattr(project, attr)}]")
        choice = input("Select variable to adjust (Enter to cancel): ").strip()
        if choice == "":
            return
        if choice not in ADJUSTABLE:
            print("Unknown variable.")
            return
        attr, label, low, high = ADJUSTABLE[choice]
        value = ask_float(f"New value for {label}", float(getattr(project, attr)), low, high)
        candidate = replace(project, **{attr: value})
        try:
            warnings = candidate.validate()
        except ValueError as exc:
            print(f"Rejected: {exc}")
            return
        for item in warnings:
            print(f"  - warning: {item}")
        self.project = candidate
        self.results = None
        print(f"{label} updated to {value:g}.")

    def _run_pipeline(self, project: Project) -> dict[str, Any]:
        prediction = predict_daily_orders(project)
        results = analyze_costs_and_profits(project, prediction)
        results.update(perform_sensitivity_analysis(project, results))
        self.prediction = prediction
        self.results = results
        return results

    def run_analysis(self) -> None:
        project = self._require_project()
        if project is None:
            return
        results = self._run_pipeline(project)
        prediction = self.prediction or {}
        print("\n=== Forecast ===")
        print(f"Exposure visits/day: {prediction['exposure_visits']:.1f}")
        print(f"In-store conversion rate: {prediction['in_store_rate']:.2%}")
        print(f"Order conversion rate: {prediction['order_conversion_rate']:.2%}")
        print("Fluctuation factors: " + ", ".join(
            f"{k} {v:.3f}" for k, v in prediction["period_factors"].items()))
        print("\n=== Key Performance Indicators ===")
        print(f"Average daily orders:      {results['predicted_daily_orders']:.1f}")
        print(f"Customer unit price:       {results['avg_item_price']:.2f} CNY")
        print(f"Gross profit margin:       {results['gross_profit_margin']:.1f}%")
        print(f"Net profit:                {results['net_profit']:,.2f} CNY/month")
        print(f"Payback period:            {_payback_text(float(results['payback_period_months']))}")
        be = float(results["break_even_daily_orders"])
        print("Break-even volume:         " + ("not reachable" if be == UNRECOVERABLE
                                              else f"{be:.1f} orders/day"))
        print("\n=== Sensitivity ranking (net profit impact of +10% factor change) ===")
        for rank, (name, value) in enumerate(results["sensitivity_analysis"], start=1):
            print(f"  {rank}. {name}: {value:+.2f}%")
        print("\n=== Optimization suggestions ===")
        for idx, text in enumerate(results["suggestions"], start=1):
            print(f"  {idx}. {text}")

    def export_report(self) -> None:
        project = self._require_project()
        if project is None:
            return
        results = self.results if self.results is not None else self._run_pipeline(project)
        md_path = generate_md_report(project, results)
        print(f"Markdown report written to: {md_path}")
        print(f"Break-even chart written to: {EVALUATION_DIR / f'{project.name}_break_even_chart.png'}")

    def show_project(self) -> None:
        project = self._require_project()
        if project is None:
            return
        for key, value in project.to_dict().items():
            print(f"  {key}: {value}")


def main(argv: list[str] | None = None) -> int:
    """Start the interactive tool."""
    del argv  # no command-line arguments are currently used
    return ForecastingCLI().run()


if __name__ == "__main__":
    sys.exit(main())
