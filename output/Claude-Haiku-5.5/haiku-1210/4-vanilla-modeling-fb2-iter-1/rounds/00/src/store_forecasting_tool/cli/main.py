"""Interactive command-line interface."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import List, Optional

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.csv_importer import extract_key_metrics, import_projects_from_csv, parse_number
from ..core.project_models import (
    PROJECTS_DIR,
    TEMPLATE_CSV_PATH,
    Project,
    list_saved_projects,
)
from ..core.validation import validate_project
from .report_generator import generate_md_report

MENU = """
==== Satellite Store Business Planning and Forecasting ====
 1. Create new project
 2. Load project
 3. Save current project
 4. Import projects from CSV (template: src/data/template.csv)
 5. Adjust forecast parameters (subsidy / elasticity / category factor / categories)
 6. Show KPIs, break-even analysis and improvement suggestions
 7. Export feasibility report (Markdown)
 8. Validate current project and show benchmark checks
 0. Exit
"""


def _ask(prompt: str, default: Optional[str] = None) -> str:
    suffix = f" [{default}]" if default not in (None, "") else ""
    value = input(f"{prompt}{suffix}: ").strip()
    if value == "" and default is not None:
        return str(default)
    return value


def _ask_number(prompt: str, default: Optional[float] = None, ratio: bool = False) -> float:
    while True:
        text = _ask(prompt, None if default is None else f"{default:g}")
        try:
            return parse_number(text, prompt, ratio=ratio)
        except ValueError as exc:
            print(f"  Invalid input: {exc}")


def _ask_categories(default: Optional[dict] = None) -> dict:
    default_text = ";".join(f"{k}:{v:g}" for k, v in default.items()) if default else "Rice:0.4;Noodles:0.3;Drinks:0.3"
    while True:
        text = _ask("Categories as 'name:ratio;name:ratio' (sum to 1)", default_text)
        try:
            categories = {}
            for part in text.split(";"):
                if not part.strip():
                    continue
                name, value = part.rsplit(":", 1)
                categories[name.strip()] = parse_number(value, f"Category '{name.strip()}'", ratio=True)
            if not categories:
                raise ValueError("no categories given")
            return categories
        except ValueError as exc:
            print(f"  Invalid input: {exc}")


class ForecastingApp:
    def __init__(self) -> None:
        self.project: Optional[Project] = None

    # ----- helpers ---------------------------------------------------------
    def _require_project(self) -> bool:
        if self.project is None:
            print("No project is loaded. Create, load or import a project first.")
            return False
        return True

    def _print_validation(self, project: Project) -> bool:
        errors, warnings = validate_project(project)
        for message in errors:
            print(f"  [ERROR] {message}")
        for message in warnings:
            print(f"  [WARNING] {message}")
        if not errors and not warnings:
            print("  Validation passed with no warnings.")
        return not errors

    # ----- actions ---------------------------------------------------------
    def create_project(self) -> None:
        print("\n-- New project --")
        name = _ask("Project name", "Demo Store")
        city = _ask("City", "Shanghai")
        area = _ask("Area (region)", "Pudong")
        circle = _ask("Business circle type (e.g. commercial core / residential / university)", "commercial core")
        longitude = _ask_number("Longitude", 121.5)
        latitude = _ask_number("Latitude", 31.2)
        categories = _ask_categories()
        avg_price = _ask_number("Average item price", 35.0)
        daily_customers = _ask_number("Daily customers (exposed traffic)", 800)
        conversion = _ask_number("Order conversion rate (0-1 or %)", 0.30, ratio=True)
        ingredient = _ask_number("Ingredient cost ratio (0-1 or %)", 0.30, ratio=True)
        packaging = _ask_number("Packaging cost ratio (0-1 or %)", 0.04, ratio=True)
        rent = _ask_number("Monthly rent", 45000)
        labor = _ask_number("Monthly core labor cost", 60000)
        marketing = _ask_number("Monthly marketing cost", 8000)
        commission = _ask_number("Commission rate (0-1 or %)", 0.0, ratio=True)
        platform = _ask_number("Platform fee rate (0-1 or %)", 0.06, ratio=True)
        investment = _ask_number("Initial investment", 600000)

        project = Project(
            name=name, city=city, area=area, business_circle_type=circle,
            longitude=longitude, latitude=latitude, categories=categories,
            avg_item_price=avg_price, daily_customers=daily_customers,
            conversion_rate=conversion, ingredient_cost_ratio=ingredient,
            packaging_cost_ratio=packaging, monthly_rent=rent,
            monthly_labor_cost=labor, monthly_marketing_cost=marketing,
            commission_rate=commission, platform_fee_rate=platform,
            initial_investment=investment,
        )
        if self._print_validation(project):
            self.project = project
            print(f"Project '{project.name}' created.")
        else:
            print("Project not created because of validation errors.")

    def load_project(self) -> None:
        files = list_saved_projects()
        if files:
            print("\nSaved projects:")
            for index, path in enumerate(files, start=1):
                print(f"  {index}. {path.name}")
        else:
            print(f"\nNo saved projects in {PROJECTS_DIR}.")
        choice = _ask("Enter a number or a project file path")
        if not choice:
            return
        try:
            if choice.isdigit() and files and 1 <= int(choice) <= len(files):
                path = files[int(choice) - 1]
            else:
                path = Path(choice)
            self.project = Project.load(path)
            print(f"Loaded project '{self.project.name}' from {self.project.file_path}")
        except (OSError, ValueError) as exc:
            print(f"Could not load project: {exc}")

    def save_project(self) -> None:
        if not self._require_project():
            return
        target = _ask("Save path (blank = default under src/data/projects/)", "")
        try:
            path = self.project.save(target or None)
            print(f"Project saved to {path}")
        except OSError as exc:
            print(f"Could not save project: {exc}")

    def import_csv(self) -> None:
        path_text = _ask("CSV path", str(TEMPLATE_CSV_PATH))
        try:
            projects, errors = import_projects_from_csv(path_text)
        except (OSError, ValueError) as exc:
            print(f"Import failed: {exc}")
            return
        for message in errors:
            print(f"  [ROW ERROR] {message}")
        if not projects:
            print("No valid projects were imported.")
            return
        for project in projects:
            metrics = extract_key_metrics(project)
            print(
                f"  {project.name}: orders/day={metrics['average_daily_orders']:.1f}, "
                f"unit price={metrics['customer_unit_price']:.2f}, "
                f"gross margin={metrics['gross_profit_margin']:.1%}, "
                f"net profit={metrics['net_profit']:,.2f}"
            )
            project.save()
        self.project = projects[0]
        print(f"Imported {len(projects)} project(s); '{self.project.name}' is now active.")

    def adjust_parameters(self) -> None:
        if not self._require_project():
            return
        p = self.project
        print("\n-- Adjust forecast parameters --")
        p.platform_subsidy_rate = _ask_number(
            "Platform subsidy rate (default 5%)", p.platform_subsidy_rate, ratio=True
        )
        p.price_elasticity = _ask_number("Price elasticity coefficient (default 1.5)", p.price_elasticity)
        p.category_influence_factor = _ask_number(
            "Category influence factor (default 1.0)", p.category_influence_factor
        )
        if _ask("Change category composition? (y/n)", "n").lower().startswith("y"):
            p.categories = _ask_categories(p.categories)
        print("Parameters updated.")

    def show_results(self) -> None:
        if not self._require_project():
            return
        prediction = predict_daily_orders(self.project)
        results = analyze_costs_and_profits(self.project, prediction)
        sensitivity = perform_sensitivity_analysis(self.project, results)
        results.update(sensitivity)

        def fmt_months(value: float) -> str:
            return "never" if value == float("inf") else f"{value:.1f} months"

        print("\n-- Key performance indicators --")
        print(f"  Average daily orders      : {results['predicted_daily_orders']:.1f}")
        print(f"  Customer unit price       : {results['avg_item_price']:.2f}")
        print(f"  Gross profit margin       : {results['gross_profit_margin']:.1%}")
        print(f"  Monthly net profit        : {results['net_profit']:,.2f}")
        print(f"  Payback period            : {fmt_months(results['payback_period_months'])}")
        print("\n-- Break-even analysis --")
        be = results["break_even_daily_orders"]
        print(f"  Break-even volume         : {'n/a' if be == float('inf') else f'{be:.1f} orders/day'}")
        print("\n-- Order volume fluctuation (STL) --")
        for period in ("weekday", "weekend", "holiday"):
            points = prediction["fluctuation_curves"][period]["points"]
            text = ", ".join(f"{pt['label']}={pt['orders']:.1f}" for pt in points)
            print(f"  {period:<8}: {text}")
        print("\n-- Key profitability factors (sensitivity ranking) --")
        for rank, (factor, impact) in enumerate(sensitivity["sensitivity_analysis"], start=1):
            print(f"  {rank:>2}. {factor:<28} impact {impact:,.2f}")
        print("\n-- Improvement suggestions --")
        for index, text in enumerate(sensitivity["suggestions"], start=1):
            print(f"  {index}. {text}")

    def export_report(self) -> None:
        if not self._require_project():
            return
        results = analyze_costs_and_profits(self.project, predict_daily_orders(self.project))
        try:
            path = generate_md_report(self.project, results)
            print(f"Feasibility report written to {path}")
        except OSError as exc:
            print(f"Could not write report: {exc}")

    def validate(self) -> None:
        if not self._require_project():
            return
        print("\n-- Validation and benchmark checks --")
        self._print_validation(self.project)

    # ----- loop ------------------------------------------------------------
    def run(self) -> int:
        actions = {
            "1": self.create_project,
            "2": self.load_project,
            "3": self.save_project,
            "4": self.import_csv,
            "5": self.adjust_parameters,
            "6": self.show_results,
            "7": self.export_report,
            "8": self.validate,
        }
        while True:
            print(MENU)
            if self.project is not None:
                print(f"Active project: {self.project.name}")
            choice = input("Select an option: ").strip()
            if choice == "0":
                print("Goodbye.")
                return 0
            action = actions.get(choice)
            if action is None:
                print("Unknown option, please try again.")
                continue
            try:
                action()
            except KeyboardInterrupt:
                print("\nOperation cancelled.")
            except Exception as exc:  # keep the interactive session alive
                print(f"Error: {exc}")


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Satellite Store Business Planning and Forecasting System")
    parser.add_argument("--project", help="Path to a project JSON file to load at startup", default=None)
    args = parser.parse_args(argv)

    app = ForecastingApp()
    if args.project:
        try:
            app.project = Project.load(args.project)
            print(f"Loaded project '{app.project.name}'.")
        except (OSError, ValueError) as exc:
            print(f"Could not load project: {exc}")
    return app.run()
