"""Interactive command-line interface for the store planning tool."""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Tuple

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.csv_importer import import_projects_from_csv
from ..core.paths import PROJECTS_DIR, TEMPLATE_CSV_PATH
from ..core.project_models import Project, list_saved_projects
from ..core.validation import RANGE_RULES, check_range, is_valid_project_name, validate_project
from .report_generator import generate_md_report

MENU = """
==== Satellite Store Business Planning & Forecasting ====
Current project: {current}
 1. Create new project
 2. Load project (JSON)
 3. Save current project
 4. Import projects from CSV (template: {template})
 5. Adjust forecast parameters
 6. Run forecast & cost analysis (KPIs)
 7. Break-even & sensitivity report
 8. Export feasibility report (Markdown)
 9. List saved projects
 0. Exit
"""

# (attribute, prompt label, kind)
PROMPTED_FIELDS: List[Tuple[str, str, str]] = [
    ("city", "City", "text"),
    ("area", "Region (area)", "text"),
    ("business_circle_type",
     "Business district type (commercial/residential/office/university/tourist/mixed/suburban)", "text"),
    ("longitude", "Longitude", "number"),
    ("latitude", "Latitude", "number"),
    ("categories", "Category proportions, e.g. Rice:0.5,Noodles:0.3,Drinks:0.2", "categories"),
    ("avg_item_price", "Average item price", "number"),
    ("daily_customers", "Daily customer flow (exposure)", "number"),
    ("conversion_rate", "In-store conversion rate (0-1)", "number"),
    ("ingredient_cost_ratio", "Ingredient cost ratio (0-1)", "number"),
    ("packaging_cost_ratio", "Packaging cost ratio (0-1)", "number"),
    ("monthly_rent", "Monthly rent", "number"),
    ("monthly_labor_cost", "Monthly labor cost", "number"),
    ("monthly_marketing_cost", "Monthly marketing cost", "number"),
    ("commission_rate", "Delivery commission rate (0-1)", "number"),
    ("platform_fee_rate", "Platform fee rate (0-1)", "number"),
    ("initial_investment", "Initial investment", "number"),
]


def ask_text(prompt: str, default: Optional[str] = None) -> str:
    raw = input(prompt).strip()
    if not raw and default is not None:
        return default
    return raw


def ask_number(prompt: str, field: Optional[str] = None, default: Optional[float] = None) -> float:
    """Prompt until a numeric value inside the allowed range is entered."""
    while True:
        suffix = f" (default {default})" if default is not None else ""
        raw = ask_text(f"{prompt}{suffix}: ", None if default is None else str(default))
        try:
            value = float(raw)
        except ValueError:
            print("  Please enter a number.")
            continue
        message = check_range(field, value) if field else None
        if message:
            print(f"  Invalid: {message}.")
            continue
        return value


def ask_yes_no(prompt: str, default: bool = False) -> bool:
    suffix = "[Y/n]" if default else "[y/N]"
    raw = ask_text(f"{prompt} {suffix}: ").lower()
    if not raw:
        return default
    return raw in ("y", "yes")


def parse_categories(text: str) -> Dict[str, float]:
    """Parse 'Name:ratio,Name:ratio' into a dict. Ratios above 1 are treated as percentages."""
    result: Dict[str, float] = {}
    for part in text.replace(";", ",").replace("|", ",").split(","):
        part = part.strip()
        if not part:
            continue
        if ":" not in part:
            raise ValueError(f"expected 'Name:ratio' but got '{part}'")
        name, value = part.split(":", 1)
        ratio = float(value.strip().rstrip("%"))
        if ratio > 1.0:
            ratio /= 100.0
        if ratio < 0 or ratio > 1:
            raise ValueError(f"ratio for '{name.strip()}' must be within 0..1")
        result[name.strip()] = ratio
    if not result:
        raise ValueError("at least one category is required")
    return result


class StorePlanningCLI:
    """Menu-driven application state holder."""

    def __init__(self) -> None:
        self.project: Optional[Project] = None
        self.analysis: Optional[Dict[str, Any]] = None

    # ------------------------------------------------------------------ #
    def run(self) -> None:
        print(f"Projects directory: {PROJECTS_DIR}")
        try:
            while True:
                current = self.project.name if self.project else "(none)"
                print(MENU.format(current=current, template=TEMPLATE_CSV_PATH))
                choice = ask_text("Select option: ")
                if choice == "0":
                    print("Goodbye.")
                    break
                handlers = {
                    "1": self.create_project,
                    "2": self.load_project,
                    "3": self.save_project,
                    "4": self.import_csv,
                    "5": self.adjust_parameters,
                    "6": self.run_analysis,
                    "7": self.break_even_report,
                    "8": self.export_report,
                    "9": self.list_projects,
                }
                handler = handlers.get(choice)
                if handler is None:
                    print("Unknown option.")
                    continue
                try:
                    handler()
                except (ValueError, FileNotFoundError, KeyError) as exc:
                    print(f"Error: {exc}")
        except (EOFError, KeyboardInterrupt):
            print("\nExiting.")

    # ------------------------------------------------------------------ #
    def _require_project(self) -> bool:
        if self.project is None:
            print("No project loaded. Create, load or import a project first.")
            return False
        return True

    def _ensure_analysis(self) -> Dict[str, Any]:
        prediction = predict_daily_orders(self.project)
        analysis = analyze_costs_and_profits(self.project, prediction)
        sensitivity = perform_sensitivity_analysis(self.project, analysis)
        self.analysis = {**analysis, **sensitivity}
        return self.analysis

    def create_project(self) -> None:
        print("\n-- New project --")
        name = ask_text("Project name: ")
        while not is_valid_project_name(name):
            print("  Name must be non-empty and must not contain \\ / : * ? \" < > |")
            name = ask_text("Project name: ")

        values: Dict[str, Any] = {"name": name}
        for attr, label, kind in PROMPTED_FIELDS:
            if kind == "text":
                values[attr] = ask_text(f"{label}: ")
            elif kind == "categories":
                while True:
                    try:
                        values[attr] = parse_categories(ask_text(f"{label}: "))
                        break
                    except ValueError as exc:
                        print(f"  Invalid categories: {exc}")
            else:
                values[attr] = ask_number(label, field=attr)

        project = Project(**values)
        errors, warnings = validate_project(project)
        self._print_validation(errors, warnings)
        if errors and not ask_yes_no("Keep this project despite the errors?", default=False):
            print("Project discarded.")
            return
        self.project = project
        self.analysis = None
        path = project.save()
        print(f"Project saved to {path}")

    def load_project(self) -> None:
        saved = list_saved_projects()
        if saved:
            print("Saved projects:")
            for index, path in enumerate(saved, start=1):
                print(f"  {index}. {path.name}")
        raw = ask_text("Project file name or path: ")
        if not raw:
            return
        self.project = Project.load(raw)
        self.analysis = None
        print(f"Loaded project '{self.project.name}'.")
        errors, warnings = validate_project(self.project)
        self._print_validation(errors, warnings)

    def save_project(self) -> None:
        if not self._require_project():
            return
        path = self.project.save()
        print(f"Saved to {path}")

    def import_csv(self) -> None:
        raw = ask_text(f"CSV path [{TEMPLATE_CSV_PATH}]: ", str(TEMPLATE_CSV_PATH))
        projects, job = import_projects_from_csv(raw)
        print(f"Imported {job.imported_record_count} record(s) from {job.csv_file_path}")
        for message in job.errors:
            print(f"  Skipped - {message}")
        if not projects:
            return
        if ask_yes_no("Save all imported projects to the projects directory?", default=True):
            for project in projects:
                project.save()
            print(f"Saved {len(projects)} project(s).")
        self.project = projects[0]
        self.analysis = None
        print(f"Current project set to '{self.project.name}'.")

    def adjust_parameters(self) -> None:
        if not self._require_project():
            return
        project = self.project
        while True:
            print(
                f"\nForecast parameters for '{project.name}':\n"
                f"  1. Platform subsidy rate        = {project.subsidy_rate:.4f}\n"
                f"  2. Price elasticity coefficient = {project.price_elasticity:.2f}\n"
                f"  3. Category influence factor    = {project.category_influence_factor:.2f}\n"
                f"  4. Influence factor for one category\n"
                f"  0. Back"
            )
            choice = ask_text("Select: ")
            if choice == "0":
                break
            if choice == "1":
                project.subsidy_rate = ask_number("Platform subsidy rate (0-0.9)", None, project.subsidy_rate)
                if not 0 <= project.subsidy_rate <= 0.9:
                    project.subsidy_rate = 0.05
                    print("  Must be within 0..0.9; reset to 0.05.")
            elif choice == "2":
                project.price_elasticity = ask_number("Price elasticity coefficient (0-5)", None, project.price_elasticity)
            elif choice == "3":
                project.category_influence_factor = ask_number(
                    "Category influence factor (0-3)", None, project.category_influence_factor)
            elif choice == "4":
                name = ask_text("Category name: ")
                if name not in project.categories:
                    print("  Unknown category.")
                    continue
                current = project.category_influences.get(name, 1.0)
                project.category_influences[name] = ask_number(f"Influence factor for {name} (0-3)", None, current)
            else:
                print("Unknown option.")
                continue
            self.analysis = None
        project.touch()

    def run_analysis(self) -> None:
        if not self._require_project():
            return
        analysis = self._ensure_analysis()
        print("\n-- Key performance indicators --")
        print(f"Average daily order volume : {analysis['predicted_daily_orders']:.1f} orders/day")
        print(f"Customer unit price        : {analysis['avg_item_price']:,.2f}")
        print(f"Gross profit margin        : {analysis['gross_profit_margin']:.2f}%")
        print(f"Net profit (monthly)       : {analysis['net_profit']:,.2f}")
        payback = analysis["payback_period_months"]
        print(f"Payback period             : {'never pays back' if math.isinf(payback) else f'{payback:.1f} months'}")
        print("\n-- Suggestions --")
        for text in analysis["suggestions"]:
            print(f"  * {text}")

    def break_even_report(self) -> None:
        if not self._require_project():
            return
        analysis = self._ensure_analysis()
        print("\n-- Break-even scenarios (daily orders -> monthly net profit) --")
        for volume, profit in analysis["break_even_scenarios"]:
            print(f"  {volume:10.1f} -> {profit:14,.2f}")
        be = analysis["break_even_daily_orders"]
        print(f"Break-even daily orders: {'not reachable' if math.isinf(be) else f'{be:.1f}'}")
        print("\n-- Sensitivity ranking (impact of +10% change on monthly net profit) --")
        for rank, (name, impact) in enumerate(analysis["sensitivity_analysis"], start=1):
            print(f"  {rank:2d}. {name:<30} {impact:14,.2f}")

    def export_report(self) -> None:
        if not self._require_project():
            return
        analysis = self.analysis or self._ensure_analysis()
        path = generate_md_report(self.project, analysis)
        print(f"Feasibility report written to {path}")

    def list_projects(self) -> None:
        saved = list_saved_projects()
        if not saved:
            print(f"No saved projects in {PROJECTS_DIR}")
            return
        for path in saved:
            print(f"  {path.name}")

    @staticmethod
    def _print_validation(errors: List[str], warnings: List[str]) -> None:
        for message in errors:
            print(f"  ERROR: {message}")
        for message in warnings:
            print(f"  WARNING: {message}")
        if not errors and not warnings:
            print("  Input validation passed.")


def main() -> None:
    StorePlanningCLI().run()
