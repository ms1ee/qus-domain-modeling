"""Interactive command-line interface."""

from __future__ import annotations

from pathlib import Path

from ..analysis.cost_analyzer import (
    FACTOR_LABELS,
    analyze_costs_and_profits,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import (
    DEFAULT_CATEGORY_INFLUENCE,
    DEFAULT_PRICE_ELASTICITY,
    DEFAULT_SUBSIDY_RATE,
    simulate_orders,
)
from ..core.csv_importer import TEMPLATE_PATH, extract_key_metrics, import_projects_from_csv
from ..core.project_io import list_projects, load_project, save_project
from ..core.project_models import CATEGORY_FIELD, PARAMETER_ORDER, STRING_FIELDS, Project
from ..core.validators import RANGE_RULES, validate_project
from .report_generator import EVALUATION_DIR, generate_md_report


FIELD_PROMPTS: dict[str, str] = {
    "name": "Project name",
    "city": "City",
    "area": "Region / area",
    "business_circle_type": "Business district type (e.g. commercial, office, residential, university, transit)",
    "longitude": "Longitude (-180 to 180)",
    "latitude": "Latitude (-90 to 90)",
    "avg_item_price": "Average item price (customer unit price)",
    "daily_customers": "Daily passing customers",
    "conversion_rate": "In-store conversion rate (0-1, e.g. 0.3)",
    "ingredient_cost_ratio": "Ingredient cost ratio (0-1, e.g. 0.32)",
    "packaging_cost_ratio": "Packaging cost ratio (0-1, e.g. 0.03)",
    "monthly_rent": "Monthly rent",
    "monthly_labor_cost": "Monthly labor cost",
    "monthly_marketing_cost": "Monthly marketing cost",
    "commission_rate": "Commission rate (0-1, e.g. 0.02)",
    "platform_fee_rate": "Platform fee rate (0-1, e.g. 0.15)",
    "initial_investment": "Initial investment",
}

MENU = """
==== Satellite Store Business Planning and Forecasting ====
 1. Create a new project
 2. Load a project
 3. Save the current project
 4. Import projects from CSV
 5. Adjust prediction parameters (subsidy, elasticity, category influence)
 6. Run forecast and show KPIs
 7. Show break-even and sensitivity analysis
 8. Export Markdown feasibility report
 0. Exit
"""


def _ask(prompt: str, default: str | None = None) -> str:
    suffix = f" [{default}]" if default else ""
    raw = input(f"{prompt}{suffix}: ").strip()
    return raw if raw else (default or "")


def _ask_required(prompt: str) -> str:
    while True:
        value = _ask(prompt)
        if value:
            return value
        print("  A value is required.")


def _ask_float(prompt: str, lo: float | None = None, hi: float | None = None,
               default: float | None = None) -> float:
    default_text = None if default is None else f"{default:g}"
    while True:
        raw = _ask(prompt, default_text)
        try:
            value = float(raw)
        except ValueError:
            print("  Please enter a number.")
            continue
        if (lo is not None and value < lo) or (hi is not None and value > hi):
            print(f"  Value must be between {lo} and {hi}.")
            continue
        return value


def _ask_yes_no(prompt: str, default: bool = True) -> bool:
    hint = "Y/n" if default else "y/N"
    while True:
        raw = input(f"{prompt} ({hint}): ").strip().lower()
        if not raw:
            return default
        if raw in ("y", "yes"):
            return True
        if raw in ("n", "no"):
            return False
        print("  Please answer y or n.")


def _ask_categories() -> dict[str, float]:
    categories: dict[str, float] = {}
    print("Enter category proportions (blank name to finish; ratios 0-1).")
    while True:
        name = _ask("Category name")
        if not name:
            if categories:
                break
            print("  At least one category is required.")
            continue
        if name in categories:
            print("  This category has already been entered.")
            continue
        categories[name] = _ask_float("  Proportion of sales", 0.0, 1.0)
    total = sum(categories.values())
    if abs(total - 1.0) > 0.01:
        print(f"  Warning: proportions sum to {total:.1%}, expected 100%.")
    return categories


def _print_messages(errors: list[str], warnings: list[str]) -> None:
    for message in errors:
        print(f"  [ERROR] {message}")
    for message in warnings:
        print(f"  [WARNING] {message}")
    if not errors and not warnings:
        print("  All inputs passed validation.")


def create_project_interactive() -> Project:
    """Prompt for all parameters in input order and validate them."""
    while True:
        values: dict[str, object] = {}
        for field_name in PARAMETER_ORDER:
            if field_name == CATEGORY_FIELD:
                values[field_name] = _ask_categories()
            elif field_name in STRING_FIELDS:
                values[field_name] = _ask_required(FIELD_PROMPTS[field_name])
            else:
                low, high = RANGE_RULES[field_name]
                values[field_name] = _ask_float(FIELD_PROMPTS[field_name], low, high)
        project = Project(**values)  # type: ignore[arg-type]
        errors, warnings = validate_project(project)
        _print_messages(errors, warnings)
        if not errors:
            return project
        if not _ask_yes_no("Re-enter the project parameters?", default=True):
            return project


class ForecastingCLI:
    """Stateful interactive session."""

    def __init__(self) -> None:
        self.project: Project | None = None
        self.settings: dict[str, float] = {
            "subsidy_rate": DEFAULT_SUBSIDY_RATE,
            "price_elasticity": DEFAULT_PRICE_ELASTICITY,
            "category_influence": DEFAULT_CATEGORY_INFLUENCE,
        }
        self.prediction: dict | None = None
        self.results: dict | None = None

    # ----- helpers -----
    def _require_project(self) -> bool:
        if self.project is None:
            print("No project is loaded. Create, load or import a project first.")
            return False
        return True

    def _require_results(self) -> bool:
        if not self._require_project():
            return False
        if self.results is None:
            self.run_analysis()
        return self.results is not None

    def _set_project(self, project: Project) -> None:
        self.project = project
        self.prediction = None
        self.results = None

    # ----- actions -----
    def new_project(self) -> None:
        print("Enter the project parameters:")
        self._set_project(create_project_interactive())
        print(f"Project '{self.project.name}' is now the current project.")

    def load_project(self) -> None:
        names = list_projects()
        if names:
            print("Saved projects: " + ", ".join(names))
        else:
            print("No saved projects found.")
        name = _ask_required("Project name or file path")
        self._set_project(load_project(name))
        print(f"Loaded project '{self.project.name}'.")

    def save_current(self) -> None:
        if not self._require_project():
            return
        path = save_project(self.project)
        print(f"Project saved to {path}")

    def import_csv(self) -> None:
        path = _ask("CSV file path", str(TEMPLATE_PATH))
        projects, errors = import_projects_from_csv(path)
        for message in errors:
            print(f"  [ERROR] {message}")
        if not projects:
            print("No valid rows were imported.")
            return

        print(f"Imported {len(projects)} valid project(s). Key metrics:")
        for index, project in enumerate(projects, start=1):
            metrics = extract_key_metrics(project)
            print(
                f"  {index}. {metrics['name']} | {metrics['city']} / {metrics['area']} | "
                f"price {metrics['avg_item_price']:.2f} | "
                f"est. monthly orders {metrics['estimated_monthly_orders']:,.0f} | "
                f"est. monthly revenue {metrics['estimated_monthly_revenue']:,.2f}"
            )

        choice = _ask("Row number to use as the current project (blank to skip)")
        if choice.isdigit() and 1 <= int(choice) <= len(projects):
            self._set_project(projects[int(choice) - 1])
            print(f"Current project set to '{self.project.name}'.")

        if _ask_yes_no("Save all imported projects to the projects folder?", default=False):
            for project in projects:
                path = save_project(project)
                print(f"  Saved {path}")

    def adjust_parameters(self) -> None:
        self.settings["subsidy_rate"] = _ask_float(
            "Platform subsidy rate (0-0.5)", 0.0, 0.5, self.settings["subsidy_rate"]
        )
        self.settings["price_elasticity"] = _ask_float(
            "Price elasticity coefficient (>= 0)", 0.0, None, self.settings["price_elasticity"]
        )
        self.settings["category_influence"] = _ask_float(
            "Category influence factor (> 0)", 0.01, None, self.settings["category_influence"]
        )
        self.prediction = None
        self.results = None
        print("Parameters updated. Run the forecast again to apply them.")

    def run_analysis(self) -> None:
        if not self._require_project():
            return
        self.prediction = simulate_orders(self.project, **self.settings)
        results = analyze_costs_and_profits(self.project, self.prediction)
        results.update(perform_sensitivity_analysis(self.project, results))
        self.results = results
        self._print_kpis()

    def _print_kpis(self) -> None:
        r = self.results
        payback = r["payback_period_months"]
        payback_text = f"{payback:.1f} months" if r["payback_within_horizon"] else "not paid back"
        print("\n--- Key performance indicators ---")
        print(f"Average daily orders      : {r['predicted_daily_orders']:,.1f}")
        print(f"Customer unit price       : {r['avg_item_price']:,.2f}")
        print(f"Monthly revenue           : {r['monthly_revenue']:,.2f}")
        print(f"Gross profit margin       : {r['gross_profit_margin']:.1%}")
        print(f"Monthly net profit        : {r['net_profit']:,.2f}")
        print(f"Payback period            : {payback_text}")
        print(f"Break-even daily orders   : {r['break_even_daily_orders']:,.1f}")

    def show_break_even_and_sensitivity(self) -> None:
        if not self._require_results():
            return
        r = self.results
        print("\n--- Break-even analysis ---")
        print(f"Break-even daily orders   : {r['break_even_daily_orders']:,.1f}")
        print(f"Predicted daily orders    : {r['predicted_daily_orders']:,.1f}")
        print(f"Safety margin             : {r['safety_margin']:.1%}")
        print("\n--- Sensitivity ranking (10% change impact on monthly net profit) ---")
        for rank, (name, impact) in enumerate(r["sensitivity_analysis"], start=1):
            print(f"{rank:>2}. {FACTOR_LABELS.get(name, name):<35} {float(impact):>14,.2f}")
        print("\n--- Improvement suggestions ---")
        for number, text in enumerate(r["suggestions"], start=1):
            print(f"{number}. {text}")

    def export_report(self) -> None:
        if not self._require_results():
            return
        path = generate_md_report(self.project, self.results)
        print(f"Feasibility report written to: {path}")
        chart = EVALUATION_DIR / f"{self.project.name}_break_even_chart.png"
        print(f"Break-even chart written to : {chart}")

    # ----- loop -----
    def run(self) -> int:
        actions = {
            "1": self.new_project,
            "2": self.load_project,
            "3": self.save_current,
            "4": self.import_csv,
            "5": self.adjust_parameters,
            "6": self.run_analysis,
            "7": self.show_break_even_and_sensitivity,
            "8": self.export_report,
        }
        while True:
            print(MENU)
            choice = input("Select an option: ").strip()
            if choice == "0":
                print("Goodbye.")
                return 0
            handler = actions.get(choice)
            if handler is None:
                print("Unknown option, please try again.")
                continue
            try:
                handler()
            except (ValueError, KeyError, FileNotFoundError, OSError) as exc:
                print(f"Error: {exc}")


def main(argv: list[str] | None = None) -> int:
    """Run the interactive program and return an exit code."""
    app = ForecastingCLI()
    try:
        return app.run()
    except (KeyboardInterrupt, EOFError):
        print()
        return 0
