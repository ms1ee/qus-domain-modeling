"""Interactive command-line interface for the store planning tool."""

from __future__ import annotations

import sys
from typing import Any, Callable, Dict, List, Optional, Tuple

from ..analysis.cost_analyzer import (
    NEVER_PAYBACK_MONTHS,
    UNREACHABLE_DAILY_ORDERS,
    analyze_costs_and_profits,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import predict_daily_orders
from ..core.csv_importer import TEMPLATE_PATH, import_projects_from_csv
from ..core.project_models import Project
from ..core.project_storage import PROJECTS_DIR, list_project_files, load_project, save_project
from ..core.validation import FORECAST_RULES, VALIDATION_RULES, ValidationResult, validate_project
from .report_generator import EVALUATION_DIR, generate_md_report

# (attribute, label, kind) for every editable project attribute except the name.
EDITABLE_FIELDS: Tuple[Tuple[str, str, str], ...] = (
    ("city", "City", "str"),
    ("area", "Region (area)", "str"),
    ("business_circle_type", "Business district type (e.g. commercial_center, office, residential)", "str"),
    ("longitude", "Longitude", "num"),
    ("latitude", "Latitude", "num"),
    ("categories", "Category proportions (name:ratio,name:ratio)", "cat"),
    ("avg_item_price", "Average item price", "num"),
    ("daily_customers", "Daily passing customers", "num"),
    ("conversion_rate", "In-store conversion rate (0-1)", "num"),
    ("ingredient_cost_ratio", "Ingredient cost ratio (0-1)", "num"),
    ("packaging_cost_ratio", "Packaging cost ratio (0-1)", "num"),
    ("monthly_rent", "Monthly rent", "num"),
    ("monthly_labor_cost", "Monthly labor cost", "num"),
    ("monthly_marketing_cost", "Monthly marketing cost", "num"),
    ("commission_rate", "Platform commission rate (0-1)", "num"),
    ("platform_fee_rate", "Platform fee rate (0-1)", "num"),
    ("initial_investment", "Initial investment", "num"),
)

DEFAULT_VALUES: Dict[str, Any] = {
    "city": "Shanghai",
    "area": "Pudong",
    "business_circle_type": "commercial_center",
    "longitude": 121.4737,
    "latitude": 31.2304,
    "categories": "Staple:0.45,Beverage:0.30,Snacks:0.25",
    "avg_item_price": 25.0,
    "daily_customers": 400.0,
    "conversion_rate": 0.25,
    "ingredient_cost_ratio": 0.30,
    "packaging_cost_ratio": 0.05,
    "monthly_rent": 30000.0,
    "monthly_labor_cost": 45000.0,
    "monthly_marketing_cost": 8000.0,
    "commission_rate": 0.15,
    "platform_fee_rate": 0.06,
    "initial_investment": 800000.0,
}

MENU_ITEMS = (
    ("1", "Create new project"),
    ("2", "Load project from JSON"),
    ("3", "Save current project to JSON"),
    ("4", "Import projects from CSV (template: src/data/template.csv)"),
    ("5", "Edit project parameters"),
    ("6", "Adjust forecast parameters (subsidy, elasticity, category factor)"),
    ("7", "Validate current project"),
    ("8", "Run order forecast and cost analysis"),
    ("9", "Export feasibility report (Markdown)"),
    ("0", "Exit"),
)


def _bounds(field: str) -> Tuple[float, float]:
    for rule in VALIDATION_RULES:
        if rule.rule_name == field:
            return rule.min_value, rule.max_value
    return 0.0, 1e12


def _ask_raw(label: str, default: Optional[str]) -> str:
    suffix = f" [{default}]" if default not in (None, "") else ""
    while True:
        raw = input(f"{label}{suffix}: ").strip()
        if raw:
            return raw
        if default is not None:
            return default
        print("  A value is required.")


def _ask_number(label: str, default: float, low: float, high: float) -> float:
    while True:
        raw = _ask_raw(label, str(default))
        try:
            value = float(raw)
        except ValueError:
            print("  Please enter a number.")
            continue
        if value < low or value > high:
            print(f"  Value must be between {low:g} and {high:g}.")
            continue
        return value


def _parse_categories(text: str) -> Dict[str, float]:
    result: Dict[str, float] = {}
    for part in text.split(","):
        part = part.strip()
        if not part:
            continue
        if ":" not in part:
            raise ValueError(f"invalid entry '{part}', expected name:ratio")
        name, ratio = part.rsplit(":", 1)
        result[name.strip()] = float(ratio)
    if not result:
        raise ValueError("at least one category is required")
    return result


def _format_categories(categories: Dict[str, float]) -> str:
    return ",".join(f"{name}:{ratio:g}" for name, ratio in categories.items())


def _ask_categories(label: str, default: str) -> Dict[str, float]:
    while True:
        raw = _ask_raw(label, default)
        try:
            categories = _parse_categories(raw)
        except ValueError as exc:
            print(f"  {exc}")
            continue
        total = sum(categories.values())
        if abs(total - 1.0) > 0.01:
            print(f"  Ratios sum to {total:.2%}; they should sum to 100%. Please re-enter.")
            continue
        return categories


def _prompt_value(label: str, kind: str, current: Any, field: str) -> Any:
    if kind == "str":
        return _ask_raw(label, str(current))
    if kind == "cat":
        default = _format_categories(current) if isinstance(current, dict) else str(current)
        return _ask_categories(label, default)
    low, high = _bounds(field)
    return _ask_number(label, float(current), low, high)


def _print_validation(result: ValidationResult) -> None:
    if result.is_valid and not result.warnings:
        print("Validation passed with no issues.")
        return
    for error in result.errors:
        print(f"  [ERROR] {error}")
    for warning in result.warnings:
        print(f"  [WARNING] {warning}")


def _format_payback(payback: float) -> str:
    if payback >= NEVER_PAYBACK_MONTHS:
        return "Not reached"
    return f"{payback:.1f}"


class PlanningCLI:
    """Menu-driven session holding the current project and latest analysis results."""

    def __init__(self) -> None:
        self.project: Optional[Project] = None
        self.results: Optional[Dict[str, Any]] = None
        self.actions: Dict[str, Callable[[], None]] = {
            "1": self.create_project,
            "2": self.load_project_menu,
            "3": self.save_project_menu,
            "4": self.import_csv_menu,
            "5": self.edit_parameters,
            "6": self.adjust_forecast,
            "7": self.validate_current,
            "8": self.run_analysis,
            "9": self.export_report,
        }

    # ----- helpers -----
    def _require_project(self) -> Project:
        if self.project is None:
            raise ValueError("No project loaded. Create, load or import a project first.")
        return self.project

    def _set_project(self, project: Project) -> None:
        self.project = project
        self.results = None

    # ----- menu actions -----
    def create_project(self) -> None:
        print("\n-- Create new project --")
        name = _ask_raw("Project (store) name", None)
        values: Dict[str, Any] = {"name": name}
        for field, label, kind in EDITABLE_FIELDS:
            values[field] = _prompt_value(label, kind, DEFAULT_VALUES[field], field)
        project = Project(**values)
        self._set_project(project)
        print(f"Project '{project.name}' created.")
        _print_validation(validate_project(project))

    def load_project_menu(self) -> None:
        print("\n-- Load project --")
        files = list_project_files()
        if files:
            for index, path in enumerate(files, start=1):
                print(f"  {index}. {path.name}")
        else:
            print(f"  No saved projects in {PROJECTS_DIR}")
        raw = _ask_raw("Enter a number from the list or a JSON file path", None)
        if raw.isdigit() and files and 1 <= int(raw) <= len(files):
            path = files[int(raw) - 1]
        else:
            path = raw
        project = load_project(path)
        self._set_project(project)
        print(f"Loaded project '{project.name}' from {project.file_path}")

    def save_project_menu(self) -> None:
        project = self._require_project()
        path = save_project(project)
        print(f"Project saved to {path}")

    def import_csv_menu(self) -> None:
        print("\n-- Import from CSV --")
        raw = _ask_raw("CSV file path", str(TEMPLATE_PATH))
        projects = import_projects_from_csv(raw)
        print(f"Imported {len(projects)} record(s):")
        for index, project in enumerate(projects, start=1):
            print(f"  {index}. {project.name} ({project.city}, {project.area})")
        choice = 1
        if len(projects) > 1:
            choice = int(_ask_number("Select record to work on", 1, 1, len(projects)))
        self._set_project(projects[choice - 1])
        print(f"Current project: {self.project.name}")
        _print_validation(validate_project(self.project))

    def edit_parameters(self) -> None:
        project = self._require_project()
        print("\n-- Edit project parameters --")
        print("  0. Name")
        for index, (_, label, _) in enumerate(EDITABLE_FIELDS, start=1):
            print(f"  {index}. {label}")
        choice = int(_ask_number("Select parameter number", 1, 0, len(EDITABLE_FIELDS)))
        if choice == 0:
            new_name = _ask_raw("Project (store) name", project.name)
            self._set_project(project.copy_with(name=new_name))
        else:
            field, label, kind = EDITABLE_FIELDS[choice - 1]
            new_value = _prompt_value(label, kind, getattr(project, field), field)
            self._set_project(project.copy_with(**{field: new_value}))
        _print_validation(validate_project(self.project))

    def adjust_forecast(self) -> None:
        project = self._require_project()
        model = project.forecast_model
        print("\n-- Forecast parameters --")
        print(f"  Platform subsidy rate (default 5%): {model.platform_subsidy_rate:.1%}")
        print(f"  Price elasticity coefficient (default 1.5): {model.price_elasticity_coefficient:.2f}")
        print(f"  Category influence factor (default 1.0): {model.category_influence_factor:.2f}")
        rules = {rule.rule_name: rule for rule in FORECAST_RULES}
        subsidy = _ask_number(
            "Platform subsidy rate (0-0.5)", model.platform_subsidy_rate,
            rules["platform_subsidy_rate"].min_value, rules["platform_subsidy_rate"].max_value,
        )
        elasticity = _ask_number(
            "Price elasticity coefficient (0-5)", model.price_elasticity_coefficient,
            rules["price_elasticity_coefficient"].min_value, rules["price_elasticity_coefficient"].max_value,
        )
        category_factor = _ask_number(
            "Category influence factor (0.5-1.5)", model.category_influence_factor,
            rules["category_influence_factor"].min_value, rules["category_influence_factor"].max_value,
        )
        updated = project.copy_with()
        updated.forecast_model.platform_subsidy_rate = subsidy
        updated.forecast_model.price_elasticity_coefficient = elasticity
        updated.forecast_model.category_influence_factor = category_factor
        self._set_project(updated)
        print("Forecast parameters updated.")

    def validate_current(self) -> None:
        project = self._require_project()
        _print_validation(validate_project(project))

    def run_analysis(self) -> None:
        project = self._require_project()
        validation = validate_project(project)
        _print_validation(validation)
        if validation.errors:
            print("Fix the validation errors before running the analysis.")
            return

        prediction = predict_daily_orders(project)
        results: Dict[str, Any] = analyze_costs_and_profits(project, prediction)
        results.update(perform_sensitivity_analysis(project, results))
        results["fluctuation_curves"] = prediction["fluctuation_curves"]
        self.results = results
        self._print_results(results)

    def _print_results(self, results: Dict[str, Any]) -> None:
        print("\n== Key performance indicators ==")
        kpis: List[Tuple[str, str, str]] = [
            ("Average daily order volume", f"{results['predicted_daily_orders']:.1f}", "orders/day"),
            ("Customer unit price (after subsidy)", f"{results['avg_item_price']:.2f}", "currency/order"),
            ("Gross profit margin", f"{results['gross_profit_margin']:.1%}", "of revenue"),
            ("Net profit", f"{results['net_profit']:,.2f}", "currency/month"),
            ("Payback period", _format_payback(results["payback_period_months"]), "months"),
        ]
        for name, value, unit in kpis:
            print(f"  {name:<38} {value:>16}  {unit}")

        print("\n== Break-even ==")
        break_even = results["break_even_daily_orders"]
        if break_even >= UNREACHABLE_DAILY_ORDERS:
            print("  Break-even not reachable (contribution per order <= 0).")
        else:
            print(f"  Break-even volume: {break_even:.1f} orders/day")
            print(f"  Break-even monthly revenue: {results['break_even_monthly_revenue']:,.2f}")

        print("\n== Sensitivity ranking (impact on monthly net profit for +/-10%) ==")
        for rank, (label, impact) in enumerate(results["sensitivity_analysis"], start=1):
            print(f"  {rank:>2}. {label:<32} {impact:>12,.2f}")

        print("\n== Improvement suggestions ==")
        for index, suggestion in enumerate(results["suggestions"], start=1):
            print(f"  {index}. {suggestion}")

    def export_report(self) -> None:
        project = self._require_project()
        if self.results is None:
            self.run_analysis()
            if self.results is None:
                return
        path = generate_md_report(project, self.results)
        print(f"Feasibility report written to {path}")
        print(f"Charts are stored in {EVALUATION_DIR}")

    # ----- loop -----
    def _print_menu(self) -> None:
        print("\n==== Satellite Store Business Planning & Forecasting ====")
        if self.project is not None:
            print(f"Current project: {self.project.name}")
        for key, label in MENU_ITEMS:
            print(f"  {key}. {label}")

    def run(self) -> int:
        print("Welcome to the Satellite Store Business Planning and Forecasting System.")
        while True:
            self._print_menu()
            try:
                choice = input("Select an option: ").strip()
            except (EOFError, KeyboardInterrupt):
                print("\nGoodbye.")
                return 0
            if choice == "0":
                print("Goodbye.")
                return 0
            action = self.actions.get(choice)
            if action is None:
                print("Unknown option, please try again.")
                continue
            try:
                action()
            except (ValueError, OSError, KeyError) as exc:
                print(f"Error: {exc}")
            except (EOFError, KeyboardInterrupt):
                print("\nGoodbye.")
                return 0


def main(argv: Optional[List[str]] = None) -> int:
    """Entry point for the interactive planning CLI."""
    return PlanningCLI().run()


if __name__ == "__main__":
    sys.exit(main())
