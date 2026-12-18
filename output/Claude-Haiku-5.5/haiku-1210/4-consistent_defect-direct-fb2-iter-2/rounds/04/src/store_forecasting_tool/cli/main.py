"""Interactive command-line interface for the forecasting tool."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.csv_importer import TEMPLATE_PATH, extract_key_metrics, import_projects_from_csv
from ..core.defaults import (
    DEFAULT_CATEGORY_INFLUENCE,
    DEFAULT_PRICE_ELASTICITY,
    DEFAULT_SUBSIDY_RATE,
    FIELD_LABELS,
    MAX_BREAK_EVEN_DAILY_ORDERS,
    MAX_PAYBACK_MONTHS,
    RATE_FIELDS,
)
from ..core.project_io import PROJECTS_DIR, list_projects, load_project, save_project
from ..core.project_models import Project
from ..core.validators import benchmark_message, check_consistency, validate_field_range, validate_project
from .report_generator import generate_md_report

MENU = """
==== Satellite Store Business Planning and Forecasting ====
 1. Create new project
 2. Load project (JSON)
 3. Save current project (JSON)
 4. Import projects from CSV
 5. Adjust forecasting parameters
 6. Run forecast and cost analysis
 7. Export feasibility report (Markdown)
 8. Validate current project
 0. Exit
"""


def _fmt_number(value: float) -> str:
    return f"{value:g}"


class ForecastingCLI:
    """Menu-driven interface holding the current project and last results."""

    def __init__(self) -> None:
        self.project: Optional[Project] = None
        self.results: Optional[Dict[str, Any]] = None

    # ----- input helpers -------------------------------------------------
    @staticmethod
    def _ask(prompt: str, default: Optional[str] = None) -> str:
        suffix = f" [{default}]" if default not in (None, "") else ""
        raw = input(f"{prompt}{suffix}: ").strip()
        if raw == "" and default is not None:
            return default
        return raw

    def _ask_text(self, label: str, default: Optional[str] = None) -> str:
        while True:
            value = self._ask(label, default)
            if value:
                return value
            print("  A value is required.")

    def _ask_number(self, field_name: str, default: Optional[float] = None) -> float:
        label = FIELD_LABELS.get(field_name, field_name)
        while True:
            raw = self._ask(label, None if default is None else _fmt_number(default))
            try:
                value = float(raw.replace(",", ""))
            except ValueError:
                print("  Invalid number, please try again.")
                continue
            if field_name in RATE_FIELDS and 1.0 < value <= 100.0:
                print(f"  Interpreting {value:g} as {value:g}% -> {value / 100:g}")
                value /= 100.0
            error = validate_field_range(field_name, value)
            if error:
                print(f"  {error}")
                continue
            warning = benchmark_message(field_name, value)
            if warning:
                print(f"  {warning}")
            return value

    def _ask_categories(self, default: Optional[Dict[str, float]] = None) -> Dict[str, float]:
        default_text = ",".join(f"{k}:{v:g}" for k, v in default.items()) if default else None
        print("  Enter three-level category shares as name:ratio separated by commas.")
        print("  Example: Rice:0.4,Noodles:0.3,Drinks:0.3")
        while True:
            raw = self._ask("Category composition", default_text)
            categories: Dict[str, float] = {}
            try:
                for item in raw.split(","):
                    if not item.strip():
                        continue
                    name, ratio = item.rsplit(":", 1)
                    value = float(ratio.strip().rstrip("%"))
                    if ratio.strip().endswith("%") or 1.0 < value <= 100.0:
                        value /= 100.0
                    if value < 0 or value > 1:
                        raise ValueError("ratio out of range")
                    categories[name.strip()] = value
            except ValueError:
                print("  Invalid format or ratio, please try again.")
                continue
            if not categories:
                print("  At least one category is required.")
                continue
            total = sum(categories.values())
            if abs(total - 1.0) > 0.01:
                print(f"  Warning: proportions sum to {total:.2f}, expected 1.00.")
            return categories

    # ----- actions -------------------------------------------------------
    def create_project(self) -> None:
        print("\n-- New project: parameters are entered in the fixed order --")
        name = self._ask_text("Project (store) name")
        city = self._ask_text(FIELD_LABELS["city"])
        area = self._ask_text(FIELD_LABELS["area"])
        business_circle_type = self._ask_text(FIELD_LABELS["business_circle_type"])
        longitude = self._ask_number("longitude")
        latitude = self._ask_number("latitude")
        categories = self._ask_categories()
        avg_item_price = self._ask_number("avg_item_price")
        daily_customers = self._ask_number("daily_customers")
        conversion_rate = self._ask_number("conversion_rate")
        ingredient_cost_ratio = self._ask_number("ingredient_cost_ratio")
        packaging_cost_ratio = self._ask_number("packaging_cost_ratio")
        monthly_rent = self._ask_number("monthly_rent")
        monthly_labor_cost = self._ask_number("monthly_labor_cost")
        monthly_marketing_cost = self._ask_number("monthly_marketing_cost")
        commission_rate = self._ask_number("commission_rate")
        platform_fee_rate = self._ask_number("platform_fee_rate")
        initial_investment = self._ask_number("initial_investment")
        subsidy_rate = self._ask_number("subsidy_rate", DEFAULT_SUBSIDY_RATE)
        price_elasticity = self._ask_number("price_elasticity", DEFAULT_PRICE_ELASTICITY)
        category_influence = self._ask_number("category_influence_factor",
                                              DEFAULT_CATEGORY_INFLUENCE)

        self.project = Project(
            name=name,
            city=city,
            area=area,
            business_circle_type=business_circle_type,
            longitude=longitude,
            latitude=latitude,
            categories=categories,
            avg_item_price=avg_item_price,
            daily_customers=daily_customers,
            conversion_rate=conversion_rate,
            ingredient_cost_ratio=ingredient_cost_ratio,
            packaging_cost_ratio=packaging_cost_ratio,
            monthly_rent=monthly_rent,
            monthly_labor_cost=monthly_labor_cost,
            monthly_marketing_cost=monthly_marketing_cost,
            commission_rate=commission_rate,
            platform_fee_rate=platform_fee_rate,
            initial_investment=initial_investment,
            subsidy_rate=subsidy_rate,
            price_elasticity=price_elasticity,
            category_influence_factor=category_influence,
        )
        self.results = None
        print(f"Project '{name}' created.")
        self.show_validation()

    def load_project_file(self) -> None:
        names = list_projects()
        if names:
            print("Saved projects: " + ", ".join(names))
        else:
            print(f"No saved projects found in {PROJECTS_DIR}.")
        target = self._ask_text("Project name or JSON file path")
        try:
            self.project = load_project(target)
        except (FileNotFoundError, ValueError, TypeError, KeyError) as exc:
            print(f"  Failed to load project: {exc}")
            return
        self.results = None
        print(f"Loaded project '{self.project.name}'.")

    def save_current(self) -> None:
        if self.project is None:
            print("No project to save. Create or import one first.")
            return
        path = save_project(self.project)
        print(f"Saved to {path}")

    def import_csv(self) -> None:
        path = self._ask("CSV file path", str(TEMPLATE_PATH))
        try:
            projects = import_projects_from_csv(path)
        except (FileNotFoundError, ValueError) as exc:
            print(f"  Import failed: {exc}")
            return
        if not projects:
            print("No project rows found in the CSV file.")
            return
        print(f"Imported {len(projects)} project(s):")
        for index, project in enumerate(projects, start=1):
            metrics = extract_key_metrics(project)
            print(f"  {index}. {project.name} | categories={metrics['category_count']} "
                  f"| variable cost ratio={metrics['variable_cost_ratio']:.1%} "
                  f"| fixed cost input={metrics['monthly_fixed_cost_input']:,.0f} "
                  f"| subsidized price={metrics['subsidized_unit_price']:.2f}")
        choice = self._ask("Select project number to work on", "1")
        try:
            index = int(choice) - 1
            if not 0 <= index < len(projects):
                raise ValueError
        except ValueError:
            print("  Invalid selection; keeping current project.")
        else:
            self.project = projects[index]
            self.results = None
            print(f"Working project: {self.project.name}")
        if self._ask("Save all imported projects as JSON? (y/N)", "N").lower().startswith("y"):
            for project in projects:
                print(f"  Saved {save_project(project)}")

    def adjust_parameters(self) -> None:
        if self.project is None:
            print("No project loaded.")
            return
        project = self.project
        print("-- Adjust forecasting parameters (press Enter to keep current value) --")
        project.subsidy_rate = self._ask_number("subsidy_rate", project.subsidy_rate)
        project.price_elasticity = self._ask_number("price_elasticity", project.price_elasticity)
        project.category_influence_factor = self._ask_number(
            "category_influence_factor", project.category_influence_factor)
        if self._ask("Edit category composition? (y/N)", "N").lower().startswith("y"):
            project.categories = self._ask_categories(project.categories)
        self.results = None
        print("Parameters updated.")

    def show_validation(self) -> None:
        if self.project is None:
            print("No project loaded.")
            return
        report = validate_project(self.project)
        if not report["errors"] and not report["warnings"]:
            print("Validation passed with no warnings.")
        for message in report["errors"]:
            print(f"  ERROR: {message}")
        for message in report["warnings"]:
            print(f"  {message}")

    def run_analysis(self) -> Optional[Dict[str, Any]]:
        if self.project is None:
            print("No project loaded.")
            return None
        project = self.project
        prediction = predict_daily_orders(project)
        results = analyze_costs_and_profits(project, prediction)
        sensitivity = perform_sensitivity_analysis(project, results)
        self.results = {**results, **sensitivity}
        self._print_results(prediction, self.results)
        return self.results

    def _print_results(self, prediction: Dict[str, Any], results: Dict[str, Any]) -> None:
        curves = prediction["fluctuation_curve"]
        print("\n-- Key performance indicators --")
        print(f"  Average daily orders      : {results['predicted_daily_orders']:.1f}")
        print(f"  Customer unit price       : {results['avg_item_price']:.2f}")
        print(f"  Gross profit margin       : {results['gross_profit_margin']:.2%}")
        print(f"  Net profit (monthly)      : {results['net_profit']:,.2f}")
        payback = results["payback_period_months"]
        payback_text = "never (capped)" if payback >= MAX_PAYBACK_MONTHS else f"{payback:.1f} months"
        print(f"  Payback period            : {payback_text}")
        print("-- Order fluctuation (STL) --")
        print(f"  Weekday x{curves['weekday']:.3f} | Weekend x{curves['weekend']:.3f} "
              f"| Holiday x{curves['holiday']:.3f}")
        print("-- Break-even --")
        be = results["break_even_daily_orders"]
        be_text = "unreachable" if be >= MAX_BREAK_EVEN_DAILY_ORDERS else f"{be:.1f} orders/day"
        print(f"  Break-even volume         : {be_text}")
        print(f"  Unit contribution         : {results['unit_contribution']:.2f}")
        print("-- Sensitivity ranking (net profit impact of +/-10%) --")
        for index, (name, impact) in enumerate(results["sensitivity_analysis"][:6], start=1):
            print(f"  {index}. {FIELD_LABELS.get(name, name)}: {impact:,.2f}")
        print("-- Optimization suggestions --")
        for index, text in enumerate(results["suggestions"], start=1):
            print(f"  {index}. {text}")

    def export_report(self) -> None:
        if self.project is None:
            print("No project loaded.")
            return
        results = self.run_analysis()
        if results is None:
            return
        path = generate_md_report(self.project, results)
        print(f"Report written to {path}")

    # ----- main loop -----------------------------------------------------
    def run(self) -> None:
        actions = {
            "1": self.create_project,
            "2": self.load_project_file,
            "3": self.save_current,
            "4": self.import_csv,
            "5": self.adjust_parameters,
            "6": self.run_analysis,
            "7": self.export_report,
            "8": self.show_validation,
        }
        while True:
            print(MENU)
            choice = input("Select option: ").strip()
            if choice == "0":
                print("Goodbye.")
                return
            action = actions.get(choice)
            if action is None:
                print("Unknown option.")
                continue
            try:
                action()
            except KeyboardInterrupt:
                print("\nOperation cancelled.")
            except Exception as exc:  # keep the menu alive on unexpected errors
                print(f"Error: {exc}")


def main() -> int:
    """Entry point for the command-line interface."""
    ForecastingCLI().run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
