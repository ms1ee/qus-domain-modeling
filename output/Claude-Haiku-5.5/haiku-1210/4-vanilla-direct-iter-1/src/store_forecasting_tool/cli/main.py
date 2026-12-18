"""Interactive command-line interface for the store forecasting tool."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Callable, Optional

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import get_settings, predict_daily_orders, reset_settings, update_settings
from ..core.csv_importer import extract_key_metrics, import_projects_from_csv
from ..core.project_models import (
    NUMERIC_FIELDS,
    TEXT_FIELDS,
    Project,
    list_projects,
    load_project,
    parse_category_text,
    save_project,
)
from ..core.validators import validate_project
from .report_generator import EVALUATION_DIR, generate_md_report

TEMPLATE_CSV = Path(__file__).resolve().parents[2] / "data" / "template.csv"

MENU = """
==== Satellite Store Business Planning and Forecasting ====
 1. Create new project
 2. Load project
 3. Save current project
 4. Import projects from CSV
 5. Edit project parameter
 6. Forecast settings (subsidy / elasticity / category factor)
 7. Run forecast and cost analysis
 8. Export feasibility report (Markdown)
 9. List saved projects
 0. Exit
"""

DEFAULT_VALUES = {
    "name": "Demo Store",
    "city": "Shanghai",
    "area": "Pudong",
    "business_circle_type": "residential",
    "longitude": 121.5,
    "latitude": 31.2,
    "categories": "main:0.5,side:0.3,drink:0.2",
    "avg_item_price": 35.0,
    "daily_customers": 800,
    "conversion_rate": 0.25,
    "ingredient_cost_ratio": 0.32,
    "packaging_cost_ratio": 0.04,
    "monthly_rent": 45000,
    "monthly_labor_cost": 60000,
    "monthly_marketing_cost": 10000,
    "commission_rate": 0.06,
    "platform_fee_rate": 0.06,
    "initial_investment": 600000,
}

PROMPTS = {
    "name": "Store name",
    "city": "City",
    "area": "Region / district",
    "business_circle_type": "Business district type (e.g. CBD, residential, university, tourist)",
    "longitude": "Longitude",
    "latitude": "Latitude",
    "avg_item_price": "Average item price",
    "daily_customers": "Daily customer flow (exposure base)",
    "conversion_rate": "In-store conversion rate (0-1)",
    "ingredient_cost_ratio": "Ingredient cost ratio (0-1)",
    "packaging_cost_ratio": "Packaging cost ratio (0-1)",
    "monthly_rent": "Monthly rent",
    "monthly_labor_cost": "Monthly labor cost",
    "monthly_marketing_cost": "Monthly marketing cost",
    "commission_rate": "Commission rate (0-1)",
    "platform_fee_rate": "Platform fee rate (0-1)",
    "initial_investment": "Initial investment",
}


class App:
    """Stateful interactive application."""

    def __init__(self, input_func: Callable[[str], str] = input, output_func: Callable[..., None] = print):
        self._input = input_func
        self._print = output_func
        self.project: Optional[Project] = None
        self.analysis: Optional[dict] = None

    # ----- prompt helpers -------------------------------------------------
    def _ask(self, prompt: str, default=None) -> str:
        suffix = f" [{default}]" if default not in (None, "") else ""
        answer = self._input(f"{prompt}{suffix}: ").strip()
        if answer == "" and default is not None:
            return str(default)
        return answer

    def _ask_number(self, prompt: str, default, lo: float = None, hi: float = None) -> float:
        while True:
            raw = self._ask(prompt, default).replace(",", "")
            try:
                value = float(raw)
            except ValueError:
                self._print("Please enter a valid number.")
                continue
            if lo is not None and value < lo or hi is not None and value > hi:
                self._print(f"Value must be within [{lo}, {hi}].")
                continue
            return value

    def _show_messages(self, errors, warnings) -> None:
        for msg in errors:
            self._print(f"[ERROR] {msg}")
        for msg in warnings:
            self._print(f"[WARNING] {msg}")

    def _require_project(self) -> bool:
        if self.project is None:
            self._print("No project loaded. Create, load or import a project first.")
            return False
        return True

    # ----- actions ---------------------------------------------------------
    def create_project(self) -> None:
        values = {}
        for field in TEXT_FIELDS:
            values[field] = self._ask(PROMPTS[field], DEFAULT_VALUES[field])
        for field in NUMERIC_FIELDS:
            values[field] = self._ask_number(PROMPTS[field], DEFAULT_VALUES[field])
        while True:
            try:
                categories = parse_category_text(self._ask(
                    "Categories as name:ratio, comma separated", DEFAULT_VALUES["categories"]))
                break
            except ValueError as exc:
                self._print(str(exc))
        project = Project(categories=categories, **values)
        errors, warnings = validate_project(project)
        self._show_messages(errors, warnings)
        if errors:
            self._print("Project not created because of input errors.")
            return
        self.project = project
        self.analysis = None
        if self._ask("Save project now? (y/n)", "y").lower().startswith("y"):
            self._print(f"Saved to {save_project(project)}")
        self._print(f"Project '{project.name}' is ready.")

    def load_project_action(self) -> None:
        names = list_projects()
        if not names:
            self._print("No saved projects found.")
            return
        self._print("Saved projects: " + ", ".join(names))
        name = self._ask("Project name to load")
        try:
            self.project = load_project(name)
        except (FileNotFoundError, ValueError) as exc:
            self._print(f"Load failed: {exc}")
            return
        self.analysis = None
        self._print(f"Loaded project '{self.project.name}'.")

    def save_project_action(self) -> None:
        if not self._require_project():
            return
        path = save_project(self.project)
        self._print(f"Saved to {path}")

    def import_csv_action(self) -> None:
        path = self._ask("CSV file path", str(TEMPLATE_CSV))
        try:
            projects = import_projects_from_csv(path)
        except (FileNotFoundError, ValueError) as exc:
            self._print(f"Import failed: {exc}")
            return
        if not projects:
            self._print("No data rows found in the CSV file.")
            return
        for project in projects:
            self._print("-- Imported: " + ", ".join(
                f"{k}={v}" for k, v in extract_key_metrics(project).items()))
            errors, warnings = validate_project(project)
            self._show_messages(errors, warnings)
        if self._ask(f"Save {len(projects)} project(s)? (y/n)", "y").lower().startswith("y"):
            for project in projects:
                save_project(project)
            self._print("Projects saved.")
        self.project = projects[0]
        self.analysis = None
        self._print(f"Current project set to '{self.project.name}'.")

    def edit_parameter_action(self) -> None:
        if not self._require_project():
            return
        editable = list(NUMERIC_FIELDS) + ["avg_item_price"]
        editable = list(dict.fromkeys(editable))
        editable = [f for f in editable] + ["business_circle_type", "city", "area", "categories"]
        for idx, field in enumerate(editable, start=1):
            self._print(f"{idx:2d}. {field}")
        choice = self._ask("Parameter number", "")
        try:
            field = editable[int(choice) - 1]
        except (ValueError, IndexError):
            self._print("Invalid selection.")
            return
        if field == "categories":
            current = ",".join(f"{k}:{v}" for k, v in self.project.categories.items())
            try:
                self.project.categories = parse_category_text(self._ask("New categories", current))
            except ValueError as exc:
                self._print(str(exc))
                return
        elif field in NUMERIC_FIELDS:
            value = self._ask_number(PROMPTS.get(field, field), getattr(self.project, field))
            setattr(self.project, field, value)
        else:
            setattr(self.project, field, self._ask(PROMPTS.get(field, field), getattr(self.project, field)))
        errors, warnings = validate_project(self.project)
        self._show_messages(errors, warnings)
        self.analysis = None

    def settings_action(self) -> None:
        settings = get_settings()
        self._print(f"Current settings: {settings}")
        try:
            subsidy = self._ask("Platform subsidy rate (0-0.5)", settings["subsidy_rate"])
            elasticity = self._ask("Price elasticity coefficient (0-5)", settings["price_elasticity"])
            factor = self._ask("Category influence factor (0.1-3.0)", settings["category_influence_factor"])
            update_settings(
                subsidy_rate=float(subsidy),
                price_elasticity=float(elasticity),
                category_influence_factor=float(factor),
            )
        except ValueError as exc:
            self._print(f"Settings not changed: {exc}")
            return
        self.analysis = None
        self._print(f"Updated settings: {get_settings()}")
        if self._ask("Restore defaults instead? (y/n)", "n").lower().startswith("y"):
            reset_settings()
            self._print("Defaults restored.")

    def run_analysis_action(self) -> None:
        if not self._require_project():
            return
        prediction = predict_daily_orders(self.project)
        analysis = analyze_costs_and_profits(self.project, prediction)
        analysis.update(perform_sensitivity_analysis(self.project, analysis))
        self.analysis = analysis

        self._print("\n-- Key performance indicators --")
        self._print(f"Average daily orders : {analysis['predicted_daily_orders']:.1f}")
        self._print(f"Customer unit price  : {analysis['avg_item_price']:.2f}")
        self._print(f"Gross profit margin  : {analysis['gross_profit_margin']:.1%}")
        self._print(f"Monthly net profit   : {analysis['net_profit']:,.2f}")
        payback = analysis["payback_period_months"]
        payback_text = f"{payback:.1f} months" if payback != float("inf") else "never pays back"
        self._print(f"Payback period       : {payback_text}")
        be = analysis["break_even_daily_orders"]
        be_text = f"{be:.1f} orders/day" if be != float("inf") else "n/a"
        self._print(f"Break-even orders    : {be_text}")
        self._print("\n-- Weekly order curve --")
        for label, value in prediction["weekly_curve"].items():
            self._print(f"  {label}: {value:.1f}")
        self._print("\n-- Sensitivity ranking (+10% change in monthly net profit) --")
        for rank, (name, impact) in enumerate(analysis["sensitivity_analysis"], start=1):
            self._print(f"  {rank}. {name}: {impact:+,.2f}")
        self._print("\n-- Optimization suggestions --")
        for idx, text in enumerate(analysis["suggestions"], start=1):
            self._print(f"  {idx}. {text}")

    def export_report_action(self) -> None:
        if not self._require_project():
            return
        if self.analysis is None:
            self.run_analysis_action()
        path = generate_md_report(self.project, self.analysis)
        self._print(f"Report written to {path}")
        self._print(f"Charts saved in {EVALUATION_DIR}")

    def list_projects_action(self) -> None:
        names = list_projects()
        self._print("Saved projects: " + (", ".join(names) if names else "(none)"))

    # ----- main loop -------------------------------------------------------
    def run(self) -> None:
        actions = {
            "1": self.create_project,
            "2": self.load_project_action,
            "3": self.save_project_action,
            "4": self.import_csv_action,
            "5": self.edit_parameter_action,
            "6": self.settings_action,
            "7": self.run_analysis_action,
            "8": self.export_report_action,
            "9": self.list_projects_action,
        }
        while True:
            self._print(MENU)
            if self.project is not None:
                self._print(f"Current project: {self.project.name}")
            choice = self._ask("Select an option", "")
            if choice == "0":
                self._print("Goodbye.")
                return
            action = actions.get(choice)
            if action is None:
                self._print("Unknown option.")
                continue
            action()


def main(argv=None) -> int:
    """Entry point for the command-line interface."""
    app = App()
    try:
        app.run()
    except (EOFError, KeyboardInterrupt):
        print()
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
