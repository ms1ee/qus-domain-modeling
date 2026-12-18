"""Interactive command-line interface for the store planning and forecasting tool."""
from __future__ import annotations

import json
import math
from typing import Dict, List, Optional

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.constants import TEMPLATE_CSV_PATH
from ..core.csv_importer import import_projects_from_csv
from ..core.project_io import list_projects, load_project, save_project
from ..core.project_models import Project, SIMULATION_FIELDS, parse_category_text
from ..core.validation import check_field_value, validate_project
from .report_generator import EVALUATION_DIR, generate_md_report

MENU = """
========== Satellite Store Business Planning & Forecasting ==========
 1) Create new project
 2) Load project
 3) Save current project
 4) Adjust simulation parameters / edit a field
 5) Import projects from CSV
 6) Run forecast & cost analysis
 7) Export feasibility report (Markdown)
 8) List saved projects
 0) Exit
"""

NUMERIC_INPUTS = [
    ("longitude", "Longitude (-180..180)", "0"),
    ("latitude", "Latitude (-90..90)", "0"),
    ("avg_item_price", "Average item price", "35"),
    ("daily_customers", "Daily customer exposure (passing customers)", "800"),
    ("conversion_rate", "Order conversion rate (0-1)", "0.45"),
    ("ingredient_cost_ratio", "Ingredient cost ratio (0-1 of price)", "0.33"),
    ("packaging_cost_ratio", "Packaging cost ratio (0-1 of price)", "0.04"),
    ("monthly_rent", "Monthly rent", "15000"),
    ("monthly_labor_cost", "Monthly core labor cost", "30000"),
    ("monthly_marketing_cost", "Monthly marketing cost", "5000"),
    ("commission_rate", "Commission rate (0-1)", "0"),
    ("platform_fee_rate", "Platform fee rate (0-1)", "0.18"),
    ("initial_investment", "Initial investment", "300000"),
]

SIMULATION_INPUTS = [
    ("platform_subsidy_rate", "Platform subsidy rate (0-0.5)", "0.05"),
    ("price_elasticity", "Price elasticity coefficient (0-5)", "1.5"),
    ("category_influence_factor", "Category influence factor (0-5)", "1.0"),
]

EDITABLE_FIELDS = NUMERIC_INPUTS + SIMULATION_INPUTS


class ConsoleApp:
    """Holds the current project and analysis results across menu actions."""

    def __init__(self) -> None:
        self.project: Optional[Project] = None
        self.results: Optional[dict] = None

    # ----- prompt helpers -------------------------------------------------
    @staticmethod
    def _ask(label: str, default: Optional[str] = None) -> str:
        suffix = f" [{default}]" if default not in (None, "") else ""
        raw = input(f"{label}{suffix}: ").strip()
        if raw == "" and default is not None:
            return str(default)
        return raw

    def _ask_nonempty(self, label: str, default: Optional[str] = None) -> str:
        while True:
            raw = self._ask(label, default)
            if raw:
                return raw
            print("  Value must not be empty.")

    def _ask_number(self, field: str, label: str, default: Optional[str] = None) -> float:
        while True:
            raw = self._ask(label, default)
            error = check_field_value(field, raw)
            if error is None:
                return float(raw)
            print(f"  Invalid: {error}")

    def _ask_categories(self, default: Optional[str] = None) -> Dict[str, float]:
        while True:
            raw = self._ask("Category mix (name:ratio, e.g. main:0.5,side:0.3,drink:0.2)", default)
            try:
                categories = parse_category_text(raw)
            except ValueError as exc:
                print(f"  Invalid: {exc}")
                continue
            for name, ratio in categories.items():
                error = check_field_value("ingredient_cost_ratio", min(ratio, 1.0))
                if error is not None:
                    print("  Invalid ratio.")
                    break
            else:
                total = sum(categories.values())
                if abs(total - 1.0) > 0.01:
                    print(f"  Note: ratios sum to {total:.2f}; they are normalized in the forecast.")
                return categories

    # ----- actions ----------------------------------------------------------
    def create_project(self) -> None:
        name = self._ask_nonempty("Store name")
        city = self._ask_nonempty("City", "Shanghai")
        area = self._ask_nonempty("Region / area", "Pudong")
        circle = self._ask_nonempty(
            "Business district type (core commercial / transport hub / office / campus / tourist / residential / community)",
            "core commercial",
        )
        categories = self._ask_categories("main:0.5,side:0.3,drink:0.2")
        values = {}
        for field, label, default in NUMERIC_INPUTS:
            values[field] = self._ask_number(field, label, default)
        project = Project(
            name=name,
            city=city,
            area=area,
            business_circle_type=circle,
            categories=categories,
            **values,
        )
        self._check_and_report(project)
        self.project = project
        self.results = None
        print(f"Project '{name}' created (not saved yet; use option 3 to save).")

    def load(self) -> None:
        names = list_projects()
        if names:
            print("Saved projects: " + ", ".join(names))
        else:
            print("No saved projects found.")
        target = self._ask_nonempty("Project name or JSON file path")
        self.project = load_project(target)
        self.results = None
        print(f"Loaded project '{self.project.name}'.")
        self._check_and_report(self.project)

    def save(self) -> None:
        if self.project is None:
            print("No project in memory.")
            return
        path = save_project(self.project)
        print(f"Saved to {path}")

    def adjust(self) -> None:
        if self.project is None:
            print("No project in memory.")
            return
        print("\nEditable parameters:")
        for idx, (field, label, _) in enumerate(EDITABLE_FIELDS, start=1):
            current = getattr(self.project, field)
            print(f" {idx:2d}) {label} (current: {current})")
        choice = self._ask("Select parameter number", "")
        try:
            index = int(choice) - 1
            field, label, _ = EDITABLE_FIELDS[index]
        except (ValueError, IndexError):
            print("Unknown parameter.")
            return
        value = self._ask_number(field, label, str(getattr(self.project, field)))
        setattr(self.project, field, value)
        self.results = None
        note = " (simulation parameter)" if field in SIMULATION_FIELDS else ""
        print(f"{field} set to {value}{note}.")
        self._check_and_report(self.project)

    def import_csv(self) -> None:
        path = self._ask("CSV file path", str(TEMPLATE_CSV_PATH))
        projects = import_projects_from_csv(path)
        if not projects:
            print("No rows found in CSV.")
            return
        for project in projects:
            save_project(project)
            print(f"Imported and saved project '{project.name}'")
        self.project = projects[0]
        self.results = None
        print(f"Current project set to '{self.project.name}'.")

    def run_analysis(self) -> Optional[dict]:
        if self.project is None:
            print("No project in memory.")
            return None
        errors, _ = self._check_and_report(self.project)
        if errors:
            print("Analysis aborted: fix the errors above first.")
            return None
        prediction = predict_daily_orders(self.project)
        results = analyze_costs_and_profits(self.project, prediction)
        results.update(perform_sensitivity_analysis(self.project, results))
        self.results = results
        print_kpis(results)
        print("\nSensitivity ranking (impact on monthly net profit for +10%):")
        for rank, (label, impact) in enumerate(results["sensitivity_analysis"], start=1):
            print(f"  {rank:2d}. {label:<34} {impact:,.2f}")
        print("\nOptimization suggestions:")
        for idx, text in enumerate(results["suggestions"], start=1):
            print(f"  {idx}. {text}")
        return results

    def export_report(self) -> None:
        if self.project is None:
            print("No project in memory.")
            return
        results = self.results or self.run_analysis()
        if results is None:
            return
        md_path = generate_md_report(self.project, results)
        print(f"Report written to {md_path}")
        print(f"Charts are stored in {EVALUATION_DIR}")

    def list_saved(self) -> None:
        names = list_projects()
        if not names:
            print("No saved projects.")
        for name in names:
            print(f"  - {name}")

    def _check_and_report(self, project: Project):
        errors, warnings = validate_project(project)
        for err in errors:
            print(f"  ERROR: {err}")
        for warn in warnings:
            print(f"  WARNING: {warn}")
        return errors, warnings

    # ----- main loop --------------------------------------------------------
    def run(self) -> int:
        actions = {
            "1": self.create_project,
            "2": self.load,
            "3": self.save,
            "4": self.adjust,
            "5": self.import_csv,
            "6": self.run_analysis,
            "7": self.export_report,
            "8": self.list_saved,
        }
        while True:
            print(MENU)
            choice = self._ask("Select an option", "")
            if choice == "0":
                print("Goodbye.")
                return 0
            action = actions.get(choice)
            if action is None:
                print("Unknown option.")
                continue
            try:
                action()
            except (ValueError, FileNotFoundError, OSError, json.JSONDecodeError) as exc:
                print(f"Error: {exc}")
            except (KeyboardInterrupt, EOFError):
                print("\nGoodbye.")
                return 0


def _payback_text(value: float) -> str:
    if not math.isfinite(value):
        return "Never (no payback at current parameters)"
    return f"{value:.1f} months"


def print_kpis(results: dict) -> None:
    be = results["break_even_daily_orders"]
    be_text = f"{be:.1f} orders/day" if math.isfinite(be) else "not reachable"
    print("\n--- Key performance indicators ---")
    print(f"Average daily orders     : {results['predicted_daily_orders']:.1f}")
    print(f"Customer unit price      : {results['avg_item_price']:.2f}")
    print(f"Gross profit margin      : {results['gross_profit_margin']:.1%}")
    print(f"Net profit (monthly)     : {results['net_profit']:,.2f}")
    print(f"Payback period           : {_payback_text(results['payback_period_months'])}")
    print(f"Break-even daily orders  : {be_text}")
    print(f"Safety margin            : {results['safety_margin']:.1%}")


def main(argv: Optional[List[str]] = None) -> int:
    """Entry point for the interactive CLI."""
    return ConsoleApp().run()


if __name__ == "__main__":
    raise SystemExit(main())
