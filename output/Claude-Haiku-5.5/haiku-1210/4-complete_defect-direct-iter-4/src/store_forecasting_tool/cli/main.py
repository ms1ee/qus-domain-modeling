"""Interactive command-line interface for the forecasting tool."""
from __future__ import annotations

import re
from dataclasses import fields
from typing import Any, Dict, List, Optional, Tuple

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.constants import BUSINESS_CIRCLE_EXPOSURE
from ..core.csv_importer import import_projects_from_csv
from ..core.project_io import list_projects, load_project, save_project
from ..core.project_models import PROJECTS_DIR, TEMPLATE_CSV, Project
from ..core.validators import validate_project
from .report_generator import EVALUATION_DIR, generate_md_report

MENU = """
==== Satellite Store Business Planning and Forecasting ====
 1. Create a new project
 2. Load a project
 3. Save current project
 4. Import projects from CSV (template: src/data/template.csv)
 5. Adjust key parameters (subsidy, elasticity, category influence, categories)
 6. Run forecast and cost analysis
 7. Export feasibility report (Markdown)
 8. List saved projects
 0. Exit
"""


def _ask(prompt: str, default: Any = None) -> str:
    suffix = f" [{default}]" if default is not None and default != "" else ""
    value = input(f"{prompt}{suffix}: ").strip()
    if value == "" and default is not None:
        return str(default)
    return value


def _ask_text(prompt: str, default: str = "", required: bool = False) -> str:
    while True:
        value = _ask(prompt, default if default != "" else None)
        if value or not required:
            return value
        print("This value is required.")


def _ask_float(prompt: str, default: float, low: Optional[float] = None,
               high: Optional[float] = None) -> float:
    while True:
        raw = _ask(prompt, default)
        try:
            value = float(raw)
        except ValueError:
            print("Please enter a number.")
            continue
        if (low is not None and value < low) or (high is not None and value > high):
            print(f"Value must be within [{low}, {high}].")
            continue
        return value


def _parse_categories(text: str) -> Dict[str, float]:
    result: Dict[str, float] = {}
    for part in re.split(r"[,;]", text):
        if not part.strip():
            continue
        if ":" not in part:
            raise ValueError(f"Invalid category entry '{part.strip()}'; use name:ratio.")
        name, _, value = part.partition(":")
        ratio = float(value)
        if ratio < 0:
            raise ValueError("Category ratios must not be negative.")
        result[name.strip()] = ratio
    if not result or sum(result.values()) <= 0:
        raise ValueError("At least one category with a positive ratio is required.")
    return result


def _ask_categories(default_text: str = "main:0.6,drink:0.2,snack:0.2") -> Dict[str, float]:
    print("Enter categories as name:ratio pairs separated by commas, e.g. main:0.6,drink:0.2,snack:0.2")
    while True:
        raw = _ask("Categories", default_text)
        try:
            categories = _parse_categories(raw)
        except ValueError as exc:
            print(f"Invalid input: {exc}")
            continue
        total = sum(categories.values())
        return {k: v / total for k, v in categories.items()}


def _payback_text(value: float) -> str:
    if value == float("inf"):
        return "Never (no payback)"
    return f"{value:.1f} months"


def _fmt_be(value: float) -> str:
    return f"{value:.1f}" if value != float("inf") else "not reachable"


def run_full_analysis(project: Project) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    prediction = predict_daily_orders(project)
    results = analyze_costs_and_profits(project, prediction)
    results.update(perform_sensitivity_analysis(project, results))
    return prediction, results


def print_kpis(project: Project, results: Dict[str, Any]) -> None:
    print("\n---------- Key Performance Indicators ----------")
    print(f"Project                 : {project.name}")
    print(f"Average daily orders    : {results['predicted_daily_orders']:.1f}")
    print(f"Customer unit price     : {results['avg_item_price']:.2f}")
    print(f"Gross profit margin     : {results['gross_profit_margin']:.1%}")
    print(f"Monthly net profit      : {results['net_profit']:,.2f}")
    print(f"Payback period          : {_payback_text(results['payback_period_months'])}")
    print(f"Break-even orders/day   : {_fmt_be(results['break_even_daily_orders'])}")
    print("Top sensitivity factors :")
    for name, value in results.get("sensitivity_analysis", [])[:5]:
        print(f"  - {name:<24} {value:+.2f}%")
    print("Suggestions:")
    for tip in results.get("suggestions", []):
        print(f"  * {tip}")
    print("------------------------------------------------\n")


class ForecastingCLI:
    """Stateful interactive session holding the current project and latest results."""

    def __init__(self) -> None:
        self.project: Optional[Project] = None
        self.results: Optional[Dict[str, Any]] = None

    # ------------------------------------------------------------ helpers ---
    def _require_project(self) -> Project:
        if self.project is None:
            raise ValueError("No project is loaded. Create, load or import a project first.")
        return self.project

    def _show_warnings(self, project: Project) -> None:
        try:
            warnings = validate_project(project)
        except ValueError as exc:
            print(f"Validation error: {exc}")
            raise
        for warning in warnings:
            print(f"Warning: {warning}")

    def _prompt_project(self) -> Project:
        name = _ask_text("Project name", required=True)
        city = _ask_text("City", "")
        area = _ask_text("Area / region", "")
        circle_options = "/".join(BUSINESS_CIRCLE_EXPOSURE.keys())
        circle = _ask_text(f"Business district type ({circle_options})", "mixed")
        longitude = _ask_float("Longitude", 0.0, -180, 180)
        latitude = _ask_float("Latitude", 0.0, -90, 90)
        categories = _ask_categories()
        price = _ask_float("Average item price", 30.0, 0.01, 1000)
        traffic = _ask_float("Daily customer traffic (exposure)", 300.0, 0)
        conversion = _ask_float("In-store conversion rate (0-1)", 0.30, 0, 1)
        ingredient = _ask_float("Ingredient cost ratio (0-1)", 0.32, 0, 1)
        packaging = _ask_float("Packaging cost ratio (0-1)", 0.05, 0, 1)
        rent = _ask_float("Monthly rent", 15000.0, 0)
        labor = _ask_float("Monthly core labor cost", 30000.0, 0)
        marketing = _ask_float("Monthly marketing cost", 2000.0, 0)
        commission = _ask_float("Delivery commission rate (0-1)", 0.0, 0, 1)
        platform_fee = _ask_float("Platform fee rate (0-1)", 0.0, 0, 1)
        investment = _ask_float("Initial investment", 300000.0, 0)
        return Project(
            name=name, city=city, area=area, business_circle_type=circle,
            longitude=longitude, latitude=latitude, categories=categories,
            avg_item_price=price, daily_customers=traffic, conversion_rate=conversion,
            ingredient_cost_ratio=ingredient, packaging_cost_ratio=packaging,
            monthly_rent=rent, monthly_labor_cost=labor, monthly_marketing_cost=marketing,
            commission_rate=commission, platform_fee_rate=platform_fee,
            initial_investment=investment,
        )

    # ------------------------------------------------------------ actions ---
    def create_project(self) -> None:
        project = self._prompt_project()
        try:
            self._show_warnings(project)
        except ValueError:
            print("Project was not created. Please correct the values and try again.")
            return
        self.project = project
        self.results = None
        print(f"Project '{project.name}' created (not yet saved).")

    def load_project_action(self) -> None:
        available = list_projects()
        if available:
            print("Saved projects: " + ", ".join(available))
        name = _ask_text("Project name or JSON path", required=True)
        self.project = load_project(name)
        self.results = None
        print(f"Loaded project '{self.project.name}'.")
        self._show_warnings(self.project)

    def save_project_action(self) -> None:
        project = self._require_project()
        self._show_warnings(project)
        path = save_project(project)
        print(f"Saved to {path}")

    def import_csv_action(self) -> None:
        path = _ask("CSV file path", str(TEMPLATE_CSV))
        projects = import_projects_from_csv(path)
        print(f"Imported {len(projects)} project(s).")
        for project in projects:
            try:
                warnings = validate_project(project)
            except ValueError as exc:
                print(f"Skipping '{project.name}': {exc}")
                continue
            for warning in warnings:
                print(f"[{project.name}] Warning: {warning}")
            save_project(project)
            _, results = run_full_analysis(project)
            print(f"  {project.name}: orders/day={results['predicted_daily_orders']:.1f}, "
                  f"unit price={results['avg_item_price']:.2f}, "
                  f"gross margin={results['gross_profit_margin']:.1%}, "
                  f"net profit={results['net_profit']:,.2f}, "
                  f"payback={_payback_text(results['payback_period_months'])}")
        if projects and self.project is None:
            self.project = projects[0]
            self.results = None
            print(f"Current project set to '{self.project.name}'.")

    def adjust_parameters(self) -> None:
        project = self._require_project()
        print("1. Platform subsidy rate\n2. Price elasticity\n3. Category influence factor\n4. Category ratios")
        choice = _ask("Select parameter", "1")
        if choice == "1":
            project.subsidy_rate = _ask_float("Platform subsidy rate (0-0.5)", project.subsidy_rate, 0, 0.5)
        elif choice == "2":
            project.price_elasticity = _ask_float("Price elasticity (0-5)", project.price_elasticity, 0, 5)
        elif choice == "3":
            project.category_influence = _ask_float("Category influence factor (0.01-5)",
                                                    project.category_influence, 0.01, 5)
        elif choice == "4":
            project.categories = _ask_categories(
                ",".join(f"{k}:{v:.2f}" for k, v in project.categories.items()))
        else:
            print("Unknown parameter.")
            return
        self.results = None
        print("Parameter updated.")

    def run_analysis(self) -> None:
        project = self._require_project()
        self._show_warnings(project)
        _, self.results = run_full_analysis(project)
        print_kpis(project, self.results)

    def export_report(self) -> None:
        project = self._require_project()
        if self.results is None or "suggestions" not in self.results:
            _, self.results = run_full_analysis(project)
        path = generate_md_report(project, self.results)
        print(f"Feasibility report written to {path}")
        print(f"Chart directory: {EVALUATION_DIR}")

    def list_action(self) -> None:
        names = list_projects()
        print("Saved projects in " + str(PROJECTS_DIR) + ":")
        for name in names:
            print(f"  - {name}")
        if not names:
            print("  (none)")

    # --------------------------------------------------------------- loop ---
    def run(self) -> int:
        handlers = {
            "1": self.create_project,
            "2": self.load_project_action,
            "3": self.save_project_action,
            "4": self.import_csv_action,
            "5": self.adjust_parameters,
            "6": self.run_analysis,
            "7": self.export_report,
            "8": self.list_action,
        }
        while True:
            print(MENU)
            try:
                choice = input("Select an option: ").strip()
            except EOFError:
                print()
                return 0
            if choice == "0":
                print("Goodbye.")
                return 0
            handler = handlers.get(choice)
            if handler is None:
                print("Unknown option, please try again.")
                continue
            try:
                handler()
            except (ValueError, OSError, FileNotFoundError) as exc:
                print(f"Error: {exc}")


def main(argv: Optional[List[str]] = None) -> int:
    return ForecastingCLI().run()


if __name__ == "__main__":
    raise SystemExit(main())
