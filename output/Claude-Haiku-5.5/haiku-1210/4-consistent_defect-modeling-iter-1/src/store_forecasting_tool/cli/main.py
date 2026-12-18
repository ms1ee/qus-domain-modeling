"""Interactive command-line interface for the store planning and forecasting system."""

from __future__ import annotations

from typing import Dict, List, Optional

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.csv_importer import TEMPLATE_PATH, import_projects_from_csv
from ..core.project_models import PROJECTS_DIR, Project, list_projects, load_project, save_project
from ..core.validation import check_value, validate_project
from .report_generator import EVALUATION_DIR, generate_md_report

MENU = """
========== Satellite Store Business Planning and Forecasting ==========
 1. Create a new store project
 2. Load a project from JSON
 3. Save the current project to JSON
 4. Import projects from CSV (template: src/data/template.csv)
 5. Adjust forecast parameters (subsidy, elasticity, category factor)
 6. Run forecast, cost and break-even analysis
 7. Export feasibility report (Markdown)
 0. Exit
"""


def _ask(prompt: str, default=None) -> str:
    suffix = f" [{default}]" if default is not None else ""
    raw = input(f"{prompt}{suffix}: ").strip()
    if not raw and default is not None:
        return str(default)
    return raw


def _ask_required(prompt: str) -> str:
    while True:
        value = _ask(prompt)
        if value:
            return value
        print("  This field is required.")


def _ask_float(prompt: str, attribute: Optional[str] = None, default=None,
               low: Optional[float] = None, high: Optional[float] = None) -> float:
    while True:
        raw = _ask(prompt, default)
        try:
            value = float(raw)
        except ValueError:
            print("  Please enter a numeric value.")
            continue
        problems: List[str] = check_value(attribute, value) if attribute else []
        if low is not None and value < low:
            problems.append(f"Value must be at least {low:g}.")
        if high is not None and value > high:
            problems.append(f"Value must be at most {high:g}.")
        if problems:
            print("  " + problems[0])
            continue
        return value


def _ask_index(count: int, prompt: str) -> int:
    while True:
        raw = _ask(prompt, "1")
        if raw.isdigit() and 1 <= int(raw) <= count:
            return int(raw) - 1
        print(f"  Enter a number between 1 and {count}.")


def _ask_yes_no(prompt: str, default: bool = True) -> bool:
    default_text = "y" if default else "n"
    while True:
        raw = _ask(prompt + " (y/n)", default_text).lower()
        if raw in ("y", "yes"):
            return True
        if raw in ("n", "no"):
            return False
        print("  Please answer y or n.")


def _fmt_money(value: float) -> str:
    import math
    return f"{value:,.2f}" if math.isfinite(value) else "N/A"


def _fmt_months(value: float) -> str:
    import math
    return f"{value:.1f} months" if math.isfinite(value) else "Not paid back"


class StoreForecastingCLI:
    """Menu-driven session holding the current project and its latest analysis."""

    def __init__(self) -> None:
        self.project: Optional[Project] = None
        self.analysis: Optional[Dict] = None

    # ------------------------------------------------------------- main loop
    def run(self) -> None:
        print(MENU)
        while True:
            print(MENU)
            if self.project is not None:
                print(f"Current project: {self.project.name} ({self.project.city})")
            choice = _ask("Select an option")
            try:
                if choice == "1":
                    self.create_project()
                elif choice == "2":
                    self.load_project_dialog()
                elif choice == "3":
                    self.save_current_project()
                elif choice == "4":
                    self.import_csv_dialog()
                elif choice == "5":
                    self.adjust_parameters()
                elif choice == "6":
                    if self._require_project():
                        self._print_analysis(self._compute_analysis())
                elif choice == "7":
                    self.export_report()
                elif choice == "0":
                    print("Goodbye.")
                    break
                else:
                    print("Unknown option.")
            except (OSError, ValueError, KeyError) as exc:
                print(f"Error: {exc}")

    # ------------------------------------------------------------- helpers
    def _require_project(self) -> bool:
        if self.project is None:
            print("No project is loaded. Create, load or import a project first.")
            return False
        return True

    def _ask_categories(self) -> Dict[str, float]:
        print("Enter product category proportions (e.g. 'Rice bowls 0.5', 'Sides 0.3', 'Drinks 0.2').")
        while True:
            categories: Dict[str, float] = {}
            while True:
                name = _ask("Category name (blank to finish)")
                if not name:
                    break
                if name in categories:
                    print("  Category already entered.")
                    continue
                categories[name] = _ask_float(f"  Proportion of '{name}' (0-1)", low=0.0, high=1.0)
            if not categories:
                print("  At least one category is required.")
                continue
            total = sum(categories.values())
            if abs(total - 1.0) > 0.01:
                print(f"  Proportions sum to {total:.2f}; they must sum to 1.00. Please re-enter.")
                continue
            return categories

    # ------------------------------------------------------------- actions
    def create_project(self) -> None:
        print("\n-- New store project --")
        while True:
            name = _ask_required("Store name")
            city = _ask_required("City")
            area = _ask("Region / area", "")
            circle = _ask("Business district type (e.g. CBD, university, residential, commercial street)",
                          "commercial street")
            longitude = _ask_float("Longitude (degrees)", "longitude", default=0.0)
            latitude = _ask_float("Latitude (degrees)", "latitude", default=0.0)
            categories = self._ask_categories()
            avg_item_price = _ask_float("Average item price (CNY)", "avg_item_price", default=35)
            daily_customers = _ask_float("Daily passing customers in catchment", "daily_customers",
                                         default=2000)
            conversion_rate = _ask_float("In-store conversion rate (0-1)", "conversion_rate", default=0.35)
            ingredient = _ask_float("Ingredient cost ratio (0-1, share of price)",
                                    "ingredient_cost_ratio", default=0.30)
            packaging = _ask_float("Packaging cost ratio (0-1, share of price)",
                                   "packaging_cost_ratio", default=0.05)
            rent = _ask_float("Monthly rent (CNY)", "monthly_rent", default=15000)
            labor = _ask_float("Monthly core labor cost (CNY)", "monthly_labor_cost", default=30000)
            marketing = _ask_float("Monthly marketing cost (CNY)", "monthly_marketing_cost", default=5000)
            commission = _ask_float("Platform commission rate (0-1)", "commission_rate", default=0.18)
            platform_fee = _ask_float("Platform fee rate (0-1)", "platform_fee_rate", default=0.06)
            investment = _ask_float("Initial investment (CNY)", "initial_investment", default=300000)

            project = Project(
                name=name, city=city, area=area, business_circle_type=circle,
                longitude=longitude, latitude=latitude, categories=categories,
                avg_item_price=avg_item_price, daily_customers=daily_customers,
                conversion_rate=conversion_rate, ingredient_cost_ratio=ingredient,
                packaging_cost_ratio=packaging, monthly_rent=rent,
                monthly_labor_cost=labor, monthly_marketing_cost=marketing,
                commission_rate=commission, platform_fee_rate=platform_fee,
                initial_investment=investment,
            )
            errors, warnings = validate_project(project)
            for warning in warnings:
                print(f"  [warning] {warning}")
            if errors:
                for error in errors:
                    print(f"  [error] {error}")
                print("The project has errors. Please enter the data again.")
                continue
            self.project = project
            self.analysis = None
            print(f"Project '{name}' created.")
            return

    def load_project_dialog(self) -> None:
        files = list_projects()
        if not files:
            print(f"No project files found in {PROJECTS_DIR}.")
            return
        for i, path in enumerate(files, start=1):
            print(f"  {i}. {path.name}")
        index = _ask_index(len(files), "Select a project")
        self.project = load_project(files[index])
        self.analysis = None
        print(f"Loaded project '{self.project.name}'.")

    def save_current_project(self) -> None:
        if not self._require_project():
            return
        path = save_project(self.project)
        print(f"Project saved to {path}")

    def import_csv_dialog(self) -> None:
        path_text = _ask("CSV file path", str(TEMPLATE_PATH))
        projects = import_projects_from_csv(path_text)
        print(f"Imported {len(projects)} store record(s):")
        for i, project in enumerate(projects, start=1):
            print(f"  {i}. {project.name} ({project.city}) price {project.avg_item_price:g}, "
                  f"daily customers {project.daily_customers:g}")
        index = _ask_index(len(projects), "Select the store to work on")
        chosen = projects[index]
        errors, warnings = validate_project(chosen)
        for warning in warnings:
            print(f"  [warning] {warning}")
        for error in errors:
            print(f"  [error] {error}")
        self.project = chosen
        self.analysis = None
        print(f"Working on '{chosen.name}'.")
        if _ask_yes_no("Save all imported stores as JSON projects?", True):
            for project in projects:
                save_project(project)
            print(f"Saved {len(projects)} project file(s) to {PROJECTS_DIR}.")

    def adjust_parameters(self) -> None:
        if not self._require_project():
            return
        project = self.project
        project.platform_subsidy_rate = _ask_float(
            "Platform subsidy rate (0-0.5)", "platform_subsidy_rate",
            default=project.platform_subsidy_rate)
        project.price_elasticity = _ask_float(
            "Price elasticity coefficient (0-5)", "price_elasticity",
            default=project.price_elasticity)
        project.category_influence_factor = _ask_float(
            "Category influence factor (0.5-1.5)", "category_influence_factor",
            default=project.category_influence_factor)
        self.analysis = None
        print("Forecast parameters updated.")

    def _compute_analysis(self) -> Dict:
        prediction = predict_daily_orders(self.project)
        analysis = analyze_costs_and_profits(self.project, prediction)
        analysis.update(perform_sensitivity_analysis(self.project, analysis))
        self.analysis = analysis
        return analysis

    def _print_analysis(self, analysis: Dict) -> None:
        print("\n== Key performance indicators ==")
        print(f"  Average daily orders : {analysis['predicted_daily_orders']:,.1f}")
        print(f"  Customer unit price  : {_fmt_money(analysis['avg_item_price'])} CNY")
        print(f"  Gross profit margin  : {analysis['gross_profit_margin']:.2%}")
        print(f"  Net profit (monthly) : {_fmt_money(analysis['net_profit'])} CNY")
        print(f"  Payback period       : {_fmt_months(analysis['payback_period_months'])}")

        print("\n== Forecast volume curves (orders/day) ==")
        for label, value in analysis.get("order_volume_curves", {}).items():
            print(f"  {label:<8}: {value:,.1f}")

        print("\n== Break-even analysis ==")
        print(f"  Contribution per order : {_fmt_money(analysis['contribution_per_order'])} CNY")
        print(f"  Break-even orders/day  : {analysis['break_even_daily_orders']:,.1f}"
              if analysis['break_even_daily_orders'] != float('inf') else "  Break-even orders/day  : not reachable")
        print("  Scenarios (daily orders -> monthly net profit):")
        for volume, profit in analysis.get("break_even_scenarios", []):
            print(f"    {volume:>8,.1f} -> {_fmt_money(profit)}")

        print("\n== Sensitivity ranking (impact on monthly net profit) ==")
        ranking = sorted(analysis.get("sensitivity_analysis", []), key=lambda item: item[1], reverse=True)
        for rank, (name, impact) in enumerate(ranking, start=1):
            print(f"  {rank:>2}. {name:<28} {_fmt_money(impact)} CNY")

        print("\n== Improvement suggestions ==")
        for i, suggestion in enumerate(analysis.get("suggestions", []), start=1):
            print(f"  {i}. {suggestion}")

    def export_report(self) -> None:
        if not self._require_project():
            return
        analysis = self.analysis if self.analysis is not None else self._compute_analysis()
        path = generate_md_report(self.project, analysis)
        print(f"Feasibility report written to: {path}")
        print(f"Break-even chart written to: {EVALUATION_DIR / f'{self.project.name}_break_even_chart.png'}")


def main() -> None:
    """Start the interactive command-line session."""
    cli = StoreForecastingCLI()
    try:
        cli.run()
    except (EOFError, KeyboardInterrupt):
        print("\nExiting.")
