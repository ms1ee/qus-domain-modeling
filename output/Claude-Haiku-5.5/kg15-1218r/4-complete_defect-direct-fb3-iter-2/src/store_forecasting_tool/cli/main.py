"""Interactive command-line interface for the forecasting tool."""

from __future__ import annotations

from dataclasses import fields
from pathlib import Path
from typing import Any, Dict, Optional, Sequence, Tuple

from ..analysis.cost_analyzer import (
    analyze_costs_and_profits,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import predict_daily_orders
from ..core.csv_import import import_projects_from_csv, parse_categories_text
from ..core.paths import TEMPLATE_PATH
from ..core.project_io import list_projects, load_project, save_project
from ..core.project_models import (
    DEFAULT_CATEGORY_INFLUENCE,
    DEFAULT_PRICE_ELASTICITY,
    DEFAULT_SUBSIDY_RATE,
    Project,
)
from ..core.validators import BENCHMARKS, validate_project
from .report_generator import EVALUATION_DIR, generate_md_report

MENU_TEXT = """
==== Satellite Store Business Planning & Forecasting ====
 1. Create new project
 2. Load project
 3. Save current project
 4. Import projects from CSV template
 5. Adjust operating parameters
 6. Run forecast and show KPIs
 7. Export feasibility report (Markdown)
 8. List saved projects
 0. Exit
"""


def _ask(prompt: str, default: Optional[str] = None) -> str:
    suffix = f" [{default}]" if default not in (None, "") else ""
    answer = input(f"{prompt}{suffix}: ").strip()
    if answer == "" and default is not None:
        return str(default)
    return answer


def _ask_text(prompt: str, default: str = "", required: bool = False) -> str:
    while True:
        value = _ask(prompt, default if default else None)
        if value or not required:
            return value
        print("  This field is required.")


def _ask_float(prompt: str, default: Optional[float] = None,
               lo: Optional[float] = None, hi: Optional[float] = None) -> float:
    default_text = None if default is None else f"{default:g}"
    while True:
        raw = _ask(prompt, default_text)
        try:
            value = float(raw)
        except ValueError:
            print("  Please enter a valid number.")
            continue
        if (lo is not None and value < lo) or (hi is not None and value > hi):
            print(f"  Value must be within [{lo}, {hi}].")
            continue
        return value


def _ask_yes_no(prompt: str, default: bool = False) -> bool:
    answer = _ask(f"{prompt} (y/n)", "y" if default else "n").lower()
    return answer.startswith("y")


def _ask_categories() -> Dict[str, float]:
    while True:
        raw = _ask("Category proportions (e.g. main:0.5,side:0.3,beverage:0.2)")
        try:
            return parse_categories_text(raw)
        except ValueError as exc:
            print(f"  Invalid categories: {exc}")


def _collect_project() -> Project:
    name = _ask_text("Project name", required=True)
    city = _ask_text("City")
    area = _ask_text("Region / area")
    business_circle_type = _ask_text("Business district type (e.g. commercial, office, residential)")
    longitude = _ask_float("Longitude", lo=-180, hi=180)
    latitude = _ask_float("Latitude", lo=-90, hi=90)
    categories = _ask_categories()
    avg_item_price = _ask_float("Average item price", default=35.0, lo=0.01)
    daily_customers = _ask_float("Daily passing customers (exposure base)", lo=0)
    conversion_rate = _ask_float("In-store conversion rate (0-1)", default=0.25, lo=0, hi=1)
    ingredient = _ask_float("Ingredient cost ratio (0-1)", default=0.30, lo=0, hi=1)
    packaging = _ask_float("Packaging cost ratio (0-1)", default=0.04, lo=0, hi=1)
    rent = _ask_float("Monthly rent", lo=0)
    labor = _ask_float("Monthly labor cost", lo=0)
    marketing = _ask_float("Monthly marketing cost", lo=0)
    commission = _ask_float("Commission rate (0-1)", default=0.10, lo=0, hi=1)
    platform_fee = _ask_float("Platform fee rate (0-1)", default=0.03, lo=0, hi=1)
    investment = _ask_float("Initial investment", lo=0)
    subsidy = _ask_float("Platform subsidy rate (0-0.5)", default=DEFAULT_SUBSIDY_RATE, lo=0, hi=0.5)
    elasticity = _ask_float("Price elasticity coefficient", default=DEFAULT_PRICE_ELASTICITY, lo=0)
    category_influence = _ask_float(
        "Category influence factor", default=DEFAULT_CATEGORY_INFLUENCE, lo=0
    )
    return Project(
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
        ingredient_cost_ratio=ingredient,
        packaging_cost_ratio=packaging,
        monthly_rent=rent,
        monthly_labor_cost=labor,
        monthly_marketing_cost=marketing,
        commission_rate=commission,
        platform_fee_rate=platform_fee,
        initial_investment=investment,
        subsidy_rate=subsidy,
        price_elasticity=elasticity,
        category_influence=category_influence,
    )


def _print_validation(report: Dict[str, list]) -> None:
    for message in report["errors"]:
        print(f"  [ERROR] {message}")
    for message in report["warnings"]:
        print(f"  [WARNING] {message}")
    if not report["errors"] and not report["warnings"]:
        print("  Validation passed with no issues.")


def prompt_project() -> Project:
    """Collect project details interactively, validating before acceptance."""
    while True:
        project = _collect_project()
        report = validate_project(project)
        _print_validation(report)
        if not report["errors"]:
            return project
        if not _ask_yes_no("Re-enter the project details?", default=True):
            return project


def _analyze(project: Project) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    prediction = predict_daily_orders(project)
    results = analyze_costs_and_profits(project, prediction)
    results.update(perform_sensitivity_analysis(project, results))
    return prediction, results


def _print_kpis(project: Project, prediction: Dict[str, Any], results: Dict[str, Any]) -> None:
    print(f"\n--- KPIs for '{project.name}' ---")
    print(f"Average daily orders      : {results['predicted_daily_orders']:.1f}")
    print(f"Customer unit price       : {results['avg_item_price']:.2f}")
    margin_low, margin_high = BENCHMARKS["gross_margin"]
    print(f"Gross profit margin       : {results['gross_profit_margin']:.1%} "
          f"(benchmark {margin_low:.0%}-{margin_high:.0%})")
    print(f"Monthly net profit        : {results['net_profit']:,.2f}")
    payback = results["payback_period_months"]
    print(f"Payback period            : "
          f"{'never' if payback == float('inf') else f'{payback:.1f} months'}")
    be = results["break_even_daily_orders"]
    print(f"Break-even daily orders   : {'not reachable' if be == float('inf') else f'{be:.1f}'}")
    print(f"Weekday / weekend / holiday orders: {prediction['weekday_orders']:.1f} / "
          f"{prediction['weekend_orders']:.1f} / {prediction['holiday_orders']:.1f}")
    print("\nSensitivity ranking (net profit impact of +10% change):")
    for rank, (factor, impact) in enumerate(results["sensitivity_analysis"], 1):
        print(f"  {rank:>2}. {factor:<24} {impact:+.2%}")
    print("\nRecommendations:")
    for suggestion in results["suggestions"]:
        print(f"  - {suggestion}")


class ForecastingCLI:
    """Menu-driven controller holding the currently active project."""

    def __init__(self) -> None:
        self.project: Optional[Project] = None

    def _require_project(self) -> Project:
        if self.project is None:
            raise ValueError("No project is loaded. Create, load or import a project first.")
        return self.project

    def run(self) -> int:
        print("Welcome to the Satellite Store Business Planning and Forecasting System.")
        handlers = {
            "1": self.create_project,
            "2": self.load_project,
            "3": self.save_project,
            "4": self.import_csv,
            "5": self.adjust_parameters,
            "6": self.show_forecast,
            "7": self.export_report,
            "8": self.show_saved_projects,
        }
        try:
            while True:
                print(MENU_TEXT)
                choice = _ask("Select an option").strip()
                if choice == "0":
                    print("Goodbye.")
                    return 0
                handler = handlers.get(choice)
                if handler is None:
                    print("Unknown option, please try again.")
                    continue
                try:
                    handler()
                except (ValueError, OSError) as exc:
                    print(f"Error: {exc}")
        except (EOFError, KeyboardInterrupt):
            print("\nExiting.")
            return 0

    def create_project(self) -> None:
        self.project = prompt_project()
        print(f"Project '{self.project.name}' created.")
        if _ask_yes_no("Save this project now?", default=True):
            path = save_project(self.project)
            print(f"Saved to {path}")

    def load_project(self) -> None:
        names = list_projects()
        if names:
            print("Saved projects: " + ", ".join(names))
        target = _ask_text("Project name or JSON file path", required=True)
        self.project = load_project(target)
        print(f"Loaded project '{self.project.name}'.")

    def save_project(self) -> None:
        path = save_project(self._require_project())
        print(f"Project saved to {path}")

    def import_csv(self) -> None:
        path_text = _ask("CSV file path", str(TEMPLATE_PATH))
        projects, errors = import_projects_from_csv(Path(path_text))
        print(f"Imported {len(projects)} project(s).")
        for error in errors:
            print(f"  Skipped - {error}")
        if not projects:
            return
        for index, project in enumerate(projects, 1):
            print(f"  {index}. {project.name} ({project.city} / {project.area}), "
                  f"daily customers {project.daily_customers:g}, unit price {project.avg_item_price:g}")
        if _ask_yes_no("Save all imported projects to the projects folder?", default=True):
            for project in projects:
                save_project(project)
            print("All imported projects saved.")
        choice = _ask("Select a project number to work on (Enter to skip)")
        if choice:
            index = int(choice)
            if not 1 <= index <= len(projects):
                raise ValueError(f"Project number must be between 1 and {len(projects)}.")
            self.project = projects[index - 1]
            print(f"Working on '{self.project.name}'.")

    def adjust_parameters(self) -> None:
        project = self._require_project()
        subsidy = _ask_float("Platform subsidy rate (0-0.5)", default=project.subsidy_rate, lo=0, hi=0.5)
        elasticity = _ask_float("Price elasticity coefficient", default=project.price_elasticity, lo=0)
        influence = _ask_float("Category influence factor", default=project.category_influence, lo=0)
        self.project = project.with_changes(
            subsidy_rate=subsidy,
            price_elasticity=elasticity,
            category_influence=influence,
        )
        _print_validation(validate_project(self.project))
        print("Parameters updated.")

    def show_forecast(self) -> None:
        project = self._require_project()
        prediction, results = _analyze(project)
        _print_validation(validate_project(project))
        _print_kpis(project, prediction, results)

    def export_report(self) -> None:
        project = self._require_project()
        _, results = _analyze(project)
        md_path = generate_md_report(project, results)
        print(f"Feasibility report written to: {md_path}")
        print(f"Break-even chart written to: {EVALUATION_DIR / f'{project.name}_break_even_chart.png'}")

    def show_saved_projects(self) -> None:
        names = list_projects()
        if not names:
            print("No saved projects.")
        for name in names:
            print(f"  - {name}")


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Run the interactive command-line interface."""
    return ForecastingCLI().run()
