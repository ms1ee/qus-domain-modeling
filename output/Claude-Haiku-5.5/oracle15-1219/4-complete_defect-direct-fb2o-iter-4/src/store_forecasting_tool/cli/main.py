"""Interactive command-line interface for the forecasting tool."""

from __future__ import annotations

from dataclasses import replace

from ..analysis.cost_analyzer import (
    FACTOR_LABELS,
    analyze_costs_and_profits,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import predict_daily_orders
from ..core import project_io
from ..core.constants import (
    BUSINESS_CIRCLE_TYPES,
    DEFAULT_CATEGORIES,
    DEFAULT_INPUTS,
    PAYBACK_NEVER_MONTHS,
    VALID_RANGES,
)
from ..core.csv_importer import TEMPLATE_PATH, import_projects_from_csv
from ..core.project_models import Project
from ..core.validation import validate_project
from .report_generator import generate_md_report

BANNER = "=" * 64 + "\n Satellite Store Business Planning and Forecasting System\n" + "=" * 64

MENU = """
 1. Create new project
 2. Load project
 3. Save current project
 4. Import projects from CSV
 5. Edit operational parameters
 6. Show KPIs (forecast and profitability)
 7. Break-even and sensitivity analysis
 8. Export Markdown feasibility report
 9. List saved projects
 10. Validate current project
 0. Exit"""

TEXT_PROMPTS = (
    ("city", "City"),
    ("area", "Region / area"),
    ("business_circle_type", "Business district type"),
)

NUMERIC_PROMPTS = (
    "longitude",
    "latitude",
    "avg_item_price",
    "daily_customers",
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "monthly_rent",
    "monthly_labor_cost",
    "monthly_marketing_cost",
    "commission_rate",
    "platform_fee_rate",
    "initial_investment",
    "platform_subsidy_rate",
    "price_elasticity",
    "category_influence_factor",
)


class ForecastingCLI:
    """Menu-driven session holding the currently active project."""

    def __init__(self) -> None:
        self.project: Project | None = None

    # ------------------------------------------------------------------ helpers
    @staticmethod
    def _ask_text(label: str, default: str) -> str:
        raw = input(f"{label} [{default}]: ").strip()
        return raw or default

    @staticmethod
    def _ask_number(label: str, default: float, low: float, high: float) -> float:
        while True:
            raw = input(f"{label} [{default}] (range {low}-{high}): ").strip()
            if raw == "":
                return float(default)
            try:
                value = float(raw)
            except ValueError:
                print("  Please enter a number.")
                continue
            if low <= value <= high:
                return value
            print(f"  Value must be between {low} and {high}.")

    @staticmethod
    def _ask_categories(default: dict) -> dict:
        default_text = ",".join(f"{k}:{v}" for k, v in default.items())
        while True:
            raw = input(f"Categories as name:ratio pairs [{default_text}]: ").strip()
            text = raw or default_text
            try:
                categories = {}
                for item in text.split(","):
                    name, ratio = item.split(":")
                    categories[name.strip()] = float(ratio)
                if not categories:
                    raise ValueError("no categories given")
                if any(r < 0 or r > 1 for r in categories.values()):
                    raise ValueError("ratios must be within [0, 1]")
            except ValueError as exc:
                print(f"  Invalid categories: {exc}. Use the form main:0.5,beverage:0.5")
                continue
            total = sum(categories.values())
            if total > 0 and abs(total - 1.0) > 1e-9:
                print(f"  Ratios sum to {total:.3f}; normalising to 1.0.")
                categories = {k: v / total for k, v in categories.items()}
            return categories

    @staticmethod
    def _print_messages(errors: list[str], warnings: list[str]) -> None:
        for message in errors:
            print(f"  [ERROR] {message}")
        for message in warnings:
            print(f"  [WARNING] {message}")
        if not errors and not warnings:
            print("  Validation passed with no warnings.")

    def _require_project(self) -> Project:
        if self.project is None:
            raise ValueError("no active project; create or load one first")
        return self.project

    @staticmethod
    def _print_table(title: str, rows: list[tuple[str, str]]) -> None:
        print(f"\n{title}")
        width = max(len(label) for label, _ in rows) if rows else 0
        for label, value in rows:
            print(f"  {label.ljust(width)} : {value}")

    # ------------------------------------------------------------------ actions
    def create_project(self) -> None:
        values = dict(DEFAULT_INPUTS)
        values["name"] = self._ask_text("Project name", "new_store")
        for key, label in TEXT_PROMPTS:
            values[key] = self._ask_text(label, str(values[key]))
        if values["business_circle_type"].strip().lower() not in BUSINESS_CIRCLE_TYPES:
            print(f"  Known types: {', '.join(BUSINESS_CIRCLE_TYPES)}")
        for key in NUMERIC_PROMPTS:
            low, high = VALID_RANGES[key]
            values[key] = self._ask_number(key.replace("_", " ").capitalize(), float(values[key]), low, high)
        categories = self._ask_categories(DEFAULT_CATEGORIES)

        project = Project(categories=categories, **values)
        errors, warnings = validate_project(project)
        print("\nValidation result:")
        self._print_messages(errors, warnings)
        if errors:
            keep = input("Keep project despite errors? (y/n) [n]: ").strip().lower()
            if keep != "y":
                print("Project discarded.")
                return
        self.project = project
        print(f"Project '{project.name}' created.")

    def load_project(self) -> None:
        names = project_io.list_projects()
        if names:
            print("Saved projects: " + ", ".join(names))
        name = input("Project name or JSON path: ").strip()
        if not name:
            print("No project selected.")
            return
        self.project = project_io.load_project(name)
        print(f"Loaded project '{self.project.name}'.")

    def save_project(self) -> None:
        project = self._require_project()
        path = project_io.save_project(project)
        print(f"Project saved to {path}")

    def import_csv(self) -> None:
        raw = input(f"CSV path [{TEMPLATE_PATH}]: ").strip()
        path = raw or str(TEMPLATE_PATH)
        projects, errors = import_projects_from_csv(path)
        for message in errors:
            print(f"  [ERROR] {message}")
        if not projects:
            print("No valid projects were imported.")
            return
        for project in projects:
            saved = project_io.save_project(project)
            print(f"  Imported and saved '{project.name}' -> {saved}")
        self.project = projects[0]
        print(f"{len(projects)} project(s) imported; '{self.project.name}' is now active.")

    def edit_parameters(self) -> None:
        project = self._require_project()
        print("\nEditable parameters:")
        editable = list(VALID_RANGES.keys()) + ["categories"]
        for index, key in enumerate(editable, start=1):
            current = project.categories if key == "categories" else getattr(project, key)
            print(f"  {index:>2}. {key} = {current}")
        raw = input("Select parameter number (blank to cancel): ").strip()
        if not raw:
            return
        try:
            key = editable[int(raw) - 1]
        except (ValueError, IndexError):
            print("Invalid selection.")
            return

        if key == "categories":
            categories = self._ask_categories(project.categories)
            self.project = replace(project, categories=categories)
        else:
            low, high = VALID_RANGES[key]
            value = self._ask_number(key, float(getattr(project, key)), low, high)
            self.project = replace(project, **{key: value})

        errors, warnings = validate_project(self.project)
        self._print_messages(errors, warnings)

    def show_kpis(self) -> None:
        project = self._require_project()
        prediction = predict_daily_orders(project)
        results = analyze_costs_and_profits(project, prediction)
        self._print_table(
            "Forecast",
            [
                ("Exposure", f"{prediction['exposure']:,.1f}"),
                ("In-store conversion", f"{prediction['in_store_conversion']:.1%}"),
                ("Order conversion", f"{prediction['order_conversion']:.1%}"),
                ("Weekday orders/day", f"{prediction['period_orders']['weekday']:,.1f}"),
                ("Weekend orders/day", f"{prediction['period_orders']['weekend']:,.1f}"),
                ("Holiday orders/day", f"{prediction['period_orders']['holiday']:,.1f}"),
            ],
        )
        payback = results["payback_period_months"]
        payback_text = "never pays back" if payback >= PAYBACK_NEVER_MONTHS else f"{payback:.1f} months"
        self._print_table(
            "Key performance indicators",
            [
                ("Average daily orders", f"{results['predicted_daily_orders']:,.1f}"),
                ("Customer unit price", f"{results['avg_item_price']:,.2f}"),
                ("Gross profit margin", f"{results['gross_profit_margin']:.1f}%"),
                ("Net profit (monthly)", f"{results['net_profit']:,.2f}"),
                ("Payback period", payback_text),
            ],
        )

    def show_break_even(self) -> None:
        project = self._require_project()
        results = analyze_costs_and_profits(project, predict_daily_orders(project))
        sensitivity = perform_sensitivity_analysis(project, results)
        be = results["break_even_daily_orders"]
        self._print_table(
            "Break-even analysis",
            [
                ("Monthly fixed costs", f"{results['monthly_fixed_costs']:,.2f}"),
                ("Contribution per order", f"{results['contribution_per_order']:,.2f}"),
                ("Break-even orders/day", "unreachable" if be == float("inf") else f"{be:,.1f}"),
                ("Margin of safety", f"{results['margin_of_safety']:.1%}"),
            ],
        )
        print("\nSensitivity ranking (impact of +10% on monthly net profit):")
        for rank, (factor, impact) in enumerate(sensitivity["sensitivity_analysis"], start=1):
            label = FACTOR_LABELS.get(factor, factor)
            print(f"  {rank:>2}. {label:<30} {impact:>14,.2f}")
        print("\nSuggestions:")
        for suggestion in sensitivity["suggestions"]:
            print(f"  - {suggestion}")

    def export_report(self) -> None:
        project = self._require_project()
        results = analyze_costs_and_profits(project, predict_daily_orders(project))
        path = generate_md_report(project, results)
        print(f"Feasibility report written to {path}")

    def list_projects(self) -> None:
        names = project_io.list_projects()
        if not names:
            print("No saved projects.")
        for name in names:
            print(f"  - {name}")

    def validate(self) -> None:
        project = self._require_project()
        errors, warnings = validate_project(project)
        self._print_messages(errors, warnings)

    # ------------------------------------------------------------------ loop
    def run(self) -> int:
        print(BANNER)
        actions = {
            "1": self.create_project,
            "2": self.load_project,
            "3": self.save_project,
            "4": self.import_csv,
            "5": self.edit_parameters,
            "6": self.show_kpis,
            "7": self.show_break_even,
            "8": self.export_report,
            "9": self.list_projects,
            "10": self.validate,
        }
        while True:
            print(MENU)
            if self.project is not None:
                print(f"\nActive project: {self.project.name}")
            try:
                choice = input("\nSelect an option: ").strip()
            except EOFError:
                print()
                return 0
            if choice == "0":
                print("Goodbye.")
                return 0
            action = actions.get(choice)
            if action is None:
                print("Unknown option.")
                continue
            try:
                action()
            except (ValueError, OSError, KeyError) as exc:
                print(f"Error: {exc}")


def main() -> int:
    """Start the interactive session and return the process exit code."""
    try:
        return ForecastingCLI().run()
    except KeyboardInterrupt:
        print("\nInterrupted.")
        return 130
