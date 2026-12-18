"""Interactive command-line interface.

Run with:  python -m src.store_forecasting_tool.cli.main
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core import project_store
from ..core.csv_importer import import_projects_from_csv
from ..core.project_models import Project
from ..core.settings import PROJECTS_DIR, TEMPLATE_CSV_PATH
from ..core.validation import RULES_BY_NAME, validate_project
from .report_generator import generate_md_report

TEXT_FIELDS = ("name", "city", "area", "business_circle_type")
FORM_FIELDS = (
    ("name", "Store name"),
    ("city", "City"),
    ("area", "Region / area"),
    ("business_circle_type", "Business district type (commercial/office/residential/university/tourist/transit/mixed)"),
    ("longitude", "Longitude (decimal degrees)"),
    ("latitude", "Latitude (decimal degrees)"),
    ("avg_item_price", "Average item price"),
    ("daily_customers", "Daily passing customers in trade area"),
    ("conversion_rate", "In-store conversion rate (0-1)"),
    ("ingredient_cost_ratio", "Ingredient cost ratio (0-1)"),
    ("packaging_cost_ratio", "Packaging cost ratio (0-1)"),
    ("monthly_rent", "Monthly rent"),
    ("monthly_labor_cost", "Monthly core personnel labor cost"),
    ("monthly_marketing_cost", "Monthly promotional expense"),
    ("commission_rate", "Delivery commission rate (0-1)"),
    ("platform_fee_rate", "Platform fee rate (0-1)"),
    ("initial_investment", "Initial investment"),
)
EDITABLE_FIELDS = (
    "avg_item_price", "daily_customers", "conversion_rate", "ingredient_cost_ratio",
    "packaging_cost_ratio", "monthly_rent", "monthly_labor_cost", "monthly_marketing_cost",
    "commission_rate", "platform_fee_rate", "initial_investment",
    "subsidy_rate", "price_elasticity", "category_influence_factor",
)
MENU = (
    ("1", "Create new project"),
    ("2", "Load project (JSON)"),
    ("3", "Save current project (JSON)"),
    ("4", "Import projects from CSV"),
    ("5", "Adjust forecast / cost variables"),
    ("6", "Run forecast and profitability analysis"),
    ("7", "Export feasibility report (Markdown)"),
    ("8", "Show current project"),
    ("0", "Exit"),
)


def _format_payback(months: float) -> str:
    if months >= 999.0:
        return "not paid back within the modeled horizon"
    return f"{months:.1f} months"


def _parse_categories_input(text: str) -> Dict[str, float]:
    categories: Dict[str, float] = {}
    for part in text.split(","):
        if not part.strip():
            continue
        if ":" not in part:
            raise ValueError(f"expected name:ratio, got '{part.strip()}'")
        name, ratio = part.split(":", 1)
        try:
            categories[name.strip()] = float(ratio)
        except ValueError:
            raise ValueError(f"ratio is not numeric: '{ratio.strip()}'") from None
    if not categories:
        raise ValueError("at least one category is required")
    return categories


def print_results(project: Project, results: Dict[str, Any]) -> None:
    """Print KPIs, forecast, break-even and suggestions."""
    print("\n=== Key performance indicators ===")
    print(f"Average daily order volume : {results['predicted_daily_orders']:.2f}")
    print(f"Customer unit price        : {results['avg_item_price']:.2f}")
    print(f"Gross profit margin        : {results['gross_profit_margin']:.2%}")
    print(f"Net profit (monthly)       : {results['net_profit']:.2f}")
    print(f"Payback period             : {_format_payback(results['payback_period_months'])}")

    print("\n=== Time-period order curves (STL) ===")
    for curve in results.get("time_period_curves", []):
        values = ", ".join(f"{v:.1f}" for v in curve["dailyOrderVolumes"])
        print(f"{curve['periodType']:<8}: avg {curve['averageDailyOrders']:.1f} | {values}")

    print("\n=== Break-even analysis ===")
    print(f"Break-even daily orders    : {results['break_even_daily_orders']:.2f}")
    print(f"Break-even monthly orders  : {results['break_even_monthly_orders']:.2f}")

    sensitivity = results.get("sensitivity_analysis", [])
    if sensitivity:
        print("\n=== Sensitivity ranking (impact on monthly net profit) ===")
        for rank, (name, value) in enumerate(sensitivity, 1):
            print(f"{rank:>2}. {name:<25} {value:,.2f}")

    suggestions = results.get("suggestions", [])
    if suggestions:
        print("\n=== Improvement suggestions ===")
        for index, text in enumerate(suggestions, 1):
            print(f"{index}. {text}")


class ConsoleApp:
    """Menu-driven console application."""

    def __init__(self) -> None:
        self.project: Optional[Project] = None
        self.results: Optional[Dict[str, Any]] = None
        self.actions = {
            "1": self.create_project,
            "2": self.load_project_menu,
            "3": self.save_project_menu,
            "4": self.import_csv_menu,
            "5": self.adjust_parameters,
            "6": self.run_analysis,
            "7": self.export_report,
            "8": self.show_project,
        }

    # ----- input helpers -------------------------------------------------
    def _ask(self, label: str, default: Optional[str] = None) -> str:
        suffix = f" [{default}]" if default not in (None, "") else ""
        raw = input(f"{label}{suffix}: ").strip()
        if not raw and default is not None:
            return str(default)
        return raw

    def _ask_text(self, label: str) -> str:
        while True:
            value = self._ask(label)
            if value:
                return value
            print("  A value is required.")

    def _ask_number(self, label: str, field: Optional[str] = None, default: Optional[float] = None) -> float:
        rule = RULES_BY_NAME.get(field) if field else None
        while True:
            raw = self._ask(label, None if default is None else f"{default:g}")
            try:
                value = float(raw)
            except ValueError:
                print("  Please enter a numeric value.")
                continue
            if rule is not None and not rule.min_value <= value <= rule.max_value:
                print(f"  Value must be within [{rule.min_value}, {rule.max_value}]. {rule.consistency_prompt}")
                continue
            return value

    def _ask_categories(self, default: Optional[str] = None) -> Dict[str, float]:
        while True:
            raw = self._ask("Category proportions (e.g. main:0.5,drink:0.3,dessert:0.2)", default)
            try:
                categories = _parse_categories_input(raw)
            except ValueError as exc:
                print(f"  {exc}")
                continue
            total = sum(categories.values())
            if abs(total - 1.0) > 0.01:
                print(f"  Proportions must sum to 1.00 (current {total:.2f}).")
                continue
            return categories

    def _require_project(self) -> bool:
        if self.project is None:
            print("No active project. Create, load or import a project first.")
            return False
        return True

    def _analyze(self) -> Dict[str, Any]:
        assert self.project is not None
        prediction = predict_daily_orders(self.project)
        results = analyze_costs_and_profits(self.project, prediction)
        results.update(perform_sensitivity_analysis(self.project, results))
        self.results = results
        return results

    # ----- menu actions ----------------------------------------------------
    def create_project(self) -> None:
        values: Dict[str, Any] = {}
        print("\n--- New project ---")
        for field, label in FORM_FIELDS:
            if field in TEXT_FIELDS:
                values[field] = self._ask_text(label)
            else:
                values[field] = self._ask_number(label, field)
        values["categories"] = self._ask_categories()
        project = Project(**values)
        self._activate(project)
        print("Project created.")

    def _activate(self, project: Project) -> None:
        try:
            warnings = validate_project(project)
        except ValueError as exc:
            print(f"Project rejected: {exc}")
            return
        for warning in warnings:
            print(f"Warning: {warning}")
        self.project = project
        self.results = None

    def load_project_menu(self) -> None:
        files = project_store.list_project_files()
        if files:
            print(f"Projects in {PROJECTS_DIR}:")
            for index, file in enumerate(files, 1):
                print(f"  {index}. {file.name}")
        raw = self._ask("Enter a file path or project index")
        if not raw:
            return
        if raw.isdigit():
            index = int(raw)
            if not 1 <= index <= len(files):
                print("Invalid index.")
                return
            path = files[index - 1]
        else:
            path = Path(raw)
        self.project = project_store.load_project(path)
        self.results = None
        print(f"Loaded project '{self.project.name}'.")

    def save_project_menu(self) -> None:
        if not self._require_project():
            return
        assert self.project is not None
        path = project_store.save_project(self.project)
        print(f"Project saved to {path}")

    def import_csv_menu(self) -> None:
        raw = self._ask("CSV file path", str(TEMPLATE_CSV_PATH))
        projects, errors = import_projects_from_csv(raw)
        print(f"Imported {len(projects)} project(s); {len(errors)} row(s) rejected.")
        for error in errors:
            print(f"  - {error}")
        if not projects:
            return

        print("\n--- Key metrics extracted during import ---")
        print(f"{'#':>3} {'Store':<20} {'Orders/day':>12} {'Net profit/mo':>16} {'Payback':>12}")
        for index, project in enumerate(projects, 1):
            prediction = predict_daily_orders(project)
            results = analyze_costs_and_profits(project, prediction)
            print(f"{index:>3} {project.name[:20]:<20} {results['predicted_daily_orders']:>12.2f} "
                  f"{results['net_profit']:>16.2f} {results['payback_period_months']:>12.1f}")
            project_store.save_project(project)

        choice = self._ask("Select an index to activate (blank to skip)", "")
        if choice.isdigit() and 1 <= int(choice) <= len(projects):
            self._activate(projects[int(choice) - 1])
            print(f"Activated '{self.project.name}'." if self.project else "Activation failed.")

    def adjust_parameters(self) -> None:
        if not self._require_project():
            return
        assert self.project is not None
        print("Editable variables: " + ", ".join(EDITABLE_FIELDS))
        print("Enter a variable name to change it; leave blank to finish.")
        while True:
            name = self._ask("Variable")
            if not name:
                break
            if name not in EDITABLE_FIELDS:
                print("  Unknown variable.")
                continue
            current = float(getattr(self.project, name))
            value = self._ask_number(f"New value for {name}", name, current)
            setattr(self.project, name, value)
        if self._ask("Change category proportions? (y/n)", "n").lower() == "y":
            current_text = ",".join(f"{k}:{v:g}" for k, v in self.project.categories.items())
            self.project.categories = self._ask_categories(current_text)
        try:
            warnings = validate_project(self.project)
            for warning in warnings:
                print(f"Warning: {warning}")
        except ValueError as exc:
            print(f"Validation error: {exc}")
        self.results = None
        print("Parameters updated.")

    def run_analysis(self) -> None:
        if not self._require_project():
            return
        assert self.project is not None
        results = self._analyze()
        print_results(self.project, results)

    def export_report(self) -> None:
        if not self._require_project():
            return
        assert self.project is not None
        if self.results is None:
            self._analyze()
        path = generate_md_report(self.project, self.results)
        print(f"Feasibility report written to {path}")

    def show_project(self) -> None:
        if not self._require_project():
            return
        assert self.project is not None
        print(f"\n--- {self.project.name} ---")
        print(f"City / area / type : {self.project.city} / {self.project.area} / "
              f"{self.project.business_circle_type}")
        print(f"Location           : lon {self.project.longitude}, lat {self.project.latitude}")
        print(f"Categories         : {self.project.categories}")
        print(f"Subsidy rate       : {self.project.subsidy_rate}")
        print(f"Price elasticity   : {self.project.price_elasticity}")
        print(f"Category influence : {self.project.category_influence_factor}")
        for field, _ in FORM_FIELDS:
            if field not in TEXT_FIELDS:
                print(f"{field:<25}: {getattr(self.project, field)}")

    # ----- main loop -------------------------------------------------------
    def print_menu(self) -> None:
        print("\n==== Satellite Store Business Planning and Forecasting System ====")
        for key, label in MENU:
            print(f"  {key}. {label}")
        if self.project is not None:
            print(f"  [active project: {self.project.name}]")

    def run(self) -> None:
        print("Store planning tool started.")
        while True:
            self.print_menu()
            try:
                choice = input("Select an option: ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                return
            if choice == "0":
                print("Goodbye.")
                return
            action = self.actions.get(choice)
            if action is None:
                print("Unknown option.")
                continue
            try:
                action()
            except (ValueError, OSError) as exc:
                print(f"Error: {exc}")
            except (EOFError, KeyboardInterrupt):
                print()
                return


def main() -> None:
    """Entry point for the console application."""
    ConsoleApp().run()


if __name__ == "__main__":
    main()
