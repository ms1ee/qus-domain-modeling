"""Interactive command-line interface for the store planning and forecasting tool."""
from __future__ import annotations

import json
from typing import Any, Callable, Dict, List, Optional, Tuple

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.csv_importer import extract_key_metrics, import_projects_from_csv, parse_category_text
from ..core.project_models import (
    KNOWN_BUSINESS_CIRCLE_TYPES,
    TEMPLATE_CSV,
    Project,
    list_project_files,
)
from .report_generator import generate_md_report

FIELD_SPECS: List[Tuple[str, str, Any, Callable[[Any], Any]]] = [
    ("name", "Store name", "Demo Store", str),
    ("city", "City", "Shanghai", str),
    ("area", "Region / district", "Pudong", str),
    ("business_circle_type", f"Business circle type {list(KNOWN_BUSINESS_CIRCLE_TYPES)}", "commercial", str),
    ("longitude", "Longitude", 121.5, float),
    ("latitude", "Latitude", 31.2, float),
    ("categories", "Category proportions", "Staple:0.4,Drink:0.3,Dessert:0.3", parse_category_text),
    ("avg_item_price", "Average item price", 35.0, float),
    ("daily_customers", "Daily passing customers", 800.0, float),
    ("conversion_rate", "Order conversion rate (0-1)", 0.35, float),
    ("ingredient_cost_ratio", "Ingredient cost ratio (0-1)", 0.32, float),
    ("packaging_cost_ratio", "Packaging cost ratio (0-1)", 0.04, float),
    ("monthly_rent", "Monthly rent", 30000.0, float),
    ("monthly_labor_cost", "Monthly labor cost", 45000.0, float),
    ("monthly_marketing_cost", "Monthly marketing cost", 8000.0, float),
    ("commission_rate", "Platform commission rate (0-1)", 0.12, float),
    ("platform_fee_rate", "Platform fee rate (0-1)", 0.04, float),
    ("initial_investment", "Initial investment", 600000.0, float),
    ("subsidy_rate", "Platform subsidy rate (default 0.05)", 0.05, float),
    ("price_elasticity", "Price elasticity coefficient (default 1.5)", 1.5, float),
    ("category_influence", "Category influence factor (default 1.0)", 1.0, float),
]

NON_ADJUSTABLE = {"name", "city", "area", "business_circle_type"}


def _ask(label: str, default: Any, caster: Callable[[Any], Any]) -> Any:
    """Prompt until the input can be converted by caster."""
    while True:
        suffix = f" [{default}]" if default is not None else ""
        raw = input(f"{label}{suffix}: ").strip()
        if raw == "" and default is not None:
            raw = str(default)
        try:
            return caster(raw)
        except (ValueError, json.JSONDecodeError) as exc:
            print(f"  Invalid input: {exc}. Please try again.")


def _format_value(value: Any) -> str:
    if isinstance(value, dict):
        return ",".join(f"{k}:{v}" for k, v in value.items())
    return str(value)


class ForecastingCLI:
    """Menu-driven session holding the current project and analysis results."""

    def __init__(self) -> None:
        self.project: Optional[Project] = None
        self.prediction: Optional[Dict[str, Any]] = None
        self.results: Optional[Dict[str, Any]] = None

    # ------------------------------------------------------------------ menu
    def run(self) -> None:
        actions = {
            "1": self._create_project,
            "2": self._load_project,
            "3": self._save_project,
            "4": self._import_csv,
            "5": self._adjust_parameters,
            "6": self._run_analysis,
            "7": self._export_report,
        }
        print("=== Satellite Store Business Planning and Forecasting System ===")
        while True:
            self._print_menu()
            try:
                choice = input("Select an option: ").strip()
            except EOFError:
                print()
                break
            if choice == "0":
                print("Goodbye.")
                break
            action = actions.get(choice)
            if action is None:
                print("Unknown option, please try again.")
                continue
            try:
                action()
            except (ValueError, FileNotFoundError, OSError) as exc:
                print(f"Error: {exc}")

    def _print_menu(self) -> None:
        current = self.project.name if self.project else "none"
        print("\n--- Main menu ---")
        print(f"Current project: {current}")
        print("1. Create new project")
        print("2. Load project (JSON)")
        print("3. Save current project (JSON)")
        print("4. Bulk import projects (CSV)")
        print("5. Adjust parameters")
        print("6. Run forecast and cost analysis")
        print("7. Export feasibility report (Markdown)")
        print("0. Exit")

    def _ensure_project(self) -> bool:
        if self.project is None:
            print("No project loaded. Create, load or import a project first.")
            return False
        return True

    # ------------------------------------------------------------------ project actions
    def _create_project(self) -> None:
        values: Dict[str, Any] = {}
        for key, label, default, caster in FIELD_SPECS:
            values[key] = _ask(label, default, caster)
        categories = values.pop("categories")
        project = Project(categories=categories, **values)
        self._accept_project(project)

    def _accept_project(self, project: Project) -> None:
        try:
            warnings = project.validate()
        except ValueError as exc:
            print(f"Project rejected: {exc}")
            return
        self.project = project
        self.prediction = None
        self.results = None
        print(f"Project '{project.name}' is active.")
        for warning in warnings:
            print(f"  Warning: {warning}")

    def _load_project(self) -> None:
        files = list_project_files()
        if files:
            print("Available project files:")
            for index, path in enumerate(files, start=1):
                print(f"  {index}. {path.name}")
        else:
            print("No project files found in the projects directory.")
        raw = input("Enter number or file path: ").strip()
        if not raw:
            return
        if raw.isdigit() and files and 1 <= int(raw) <= len(files):
            path = files[int(raw) - 1]
        else:
            path = raw
        project = Project.load(path)
        self._accept_project(project)

    def _save_project(self) -> None:
        if not self._ensure_project():
            return
        path = self.project.save()
        print(f"Project saved to {path}")

    def _import_csv(self) -> None:
        path = _ask("CSV file path", str(TEMPLATE_CSV), str)
        projects = import_projects_from_csv(path)
        if not projects:
            print("No project rows found in the CSV file.")
            return
        print(f"Imported {len(projects)} project(s):")
        for index, project in enumerate(projects, start=1):
            metrics = extract_key_metrics(project)
            print(
                f"  {index}. {metrics['name']} | {metrics['city']} {metrics['area']} | "
                f"price {metrics['avg_item_price']} | customers {metrics['daily_customers']} | "
                f"conversion {metrics['conversion_rate']}"
            )
        choice = _ask("Select project to activate", 1, int)
        if not 1 <= choice <= len(projects):
            print("Selection out of range.")
            return
        self._accept_project(projects[choice - 1])

    # ------------------------------------------------------------------ parameters
    def _adjust_parameters(self) -> None:
        if not self._ensure_project():
            return
        adjustable = [spec for spec in FIELD_SPECS if spec[0] not in NON_ADJUSTABLE]
        for index, (key, label, _default, _caster) in enumerate(adjustable, start=1):
            current = getattr(self.project, key)
            if key == "categories":
                current = self.project.categories
            print(f"  {index}. {label}: {_format_value(current)}")
        raw = input("Select parameter number to change (Enter to cancel): ").strip()
        if not raw:
            return
        if not raw.isdigit() or not 1 <= int(raw) <= len(adjustable):
            print("Invalid selection.")
            return
        key, label, _default, caster = adjustable[int(raw) - 1]
        current = getattr(self.project, key)
        if key == "categories":
            current = self.project.categories
        new_value = _ask(label, _format_value(current), caster)
        previous = getattr(self.project, key)
        setattr(self.project, key, new_value)
        try:
            warnings = self.project.validate()
        except ValueError as exc:
            setattr(self.project, key, previous)
            print(f"Change rejected: {exc}")
            return
        self.prediction = None
        self.results = None
        print(f"{label} updated.")
        for warning in warnings:
            print(f"  Warning: {warning}")

    # ------------------------------------------------------------------ analysis
    def _run_analysis(self) -> None:
        if not self._ensure_project():
            return
        self.project.validate()
        prediction = predict_daily_orders(self.project)
        results = analyze_costs_and_profits(self.project, prediction)
        results.update(perform_sensitivity_analysis(self.project, results))
        self.prediction = prediction
        self.results = results
        self._print_results()

    def _print_results(self) -> None:
        results = self.results
        prediction = self.prediction
        print("\n=== Key performance indicators ===")
        print(f"Average daily order volume : {results['predicted_daily_orders']:.2f}")
        print(f"Customer unit price        : {results['avg_item_price']:.2f}")
        print(f"Gross profit margin        : {results['gross_profit_margin']:.2%}")
        print(f"Monthly net profit         : {results['net_profit']:,.2f}")
        payback = results["payback_period_months"]
        print(f"Payback period             : {'not recovered' if payback < 0 else f'{payback:.2f} months'}")
        print(f"Break-even daily orders    : {results['break_even_daily_orders']:.2f}")

        print("\n=== Order volume fluctuation curves ===")
        for curve in prediction["volume_curves"]:
            print(f"{curve['periodType']:>8}: {curve['volumeValues']}")

        print("\n=== Sensitivity ranking (net profit swing for +/-10%) ===")
        for rank, (factor, swing) in enumerate(results["sensitivity_analysis"], start=1):
            print(f"{rank:>2}. {factor:<26} {swing:>14,.2f}")

        print("\n=== Suggestions ===")
        for suggestion in results["suggestions"]:
            print(f"- {suggestion}")

    def _export_report(self) -> None:
        if not self._ensure_project():
            return
        if self.results is None:
            self._run_analysis()
        report_path = generate_md_report(self.project, self.results)
        print(f"Feasibility report written to {report_path}")


def main(argv: Optional[List[str]] = None) -> int:
    """Entry point for the command-line interface."""
    ForecastingCLI().run()
    return 0
