"""Interactive command-line interface."""
from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any, Callable, Dict, Optional, Tuple

from ..analysis.cost_analyzer import (
    analyze_costs_and_profits,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import predict_daily_orders
from ..core import storage
from ..core.project_models import (
    ALL_PARAMETER_ORDER,
    NUMERIC_FIELDS,
    PARAMETER_ORDER,
    Project,
)
from ..core.validation import (
    BUSINESS_CIRCLE_TYPES,
    HARD_RANGES,
    check_categories,
    validate_project,
)
from .report_generator import EVALUATION_DIR, generate_md_report

FIELD_PROMPTS: Dict[str, str] = {
    "name": "Project name",
    "city": "City",
    "area": "Region / area",
    "business_circle_type": "Business district type",
    "longitude": "Longitude",
    "latitude": "Latitude",
    "categories": "Category ratios (e.g. staple:0.5,side:0.3,drink:0.2)",
    "avg_item_price": "Average item price",
    "daily_customers": "Daily passing customers (exposure base)",
    "conversion_rate": "Order conversion rate",
    "ingredient_cost_ratio": "Ingredient cost ratio",
    "packaging_cost_ratio": "Packaging cost ratio",
    "monthly_rent": "Monthly rent",
    "monthly_labor_cost": "Monthly labor cost",
    "monthly_marketing_cost": "Monthly marketing cost",
    "commission_rate": "Commission rate",
    "platform_fee_rate": "Platform fee rate",
    "initial_investment": "Initial investment",
    "platform_subsidy_rate": "Platform subsidy rate",
    "price_elasticity": "Price elasticity coefficient",
    "category_influence_factor": "Category influence factor",
}


def _ask(prompt: str) -> str:
    return input(prompt).strip()


class ForecastingCLI:
    """Menu-driven front end for the forecasting tool."""

    MENU: Tuple[Tuple[str, str], ...] = (
        ("1", "Create a new project"),
        ("2", "Load a project"),
        ("3", "Save the current project"),
        ("4", "Import projects from CSV"),
        ("5", "Adjust operational variables"),
        ("6", "Run order volume forecast"),
        ("7", "Run cost, break-even and sensitivity analysis"),
        ("8", "Export feasibility report (Markdown)"),
        ("9", "List stored projects"),
        ("0", "Exit"),
    )

    def __init__(self) -> None:
        self.project: Optional[Project] = None

    # ------------------------------------------------------------------ utils
    def _handlers(self) -> Dict[str, Callable[[], None]]:
        return {
            "1": self.create_project,
            "2": self.load_project,
            "3": self.save_current_project,
            "4": self.import_csv,
            "5": self.adjust_variables,
            "6": self.show_forecast,
            "7": self.show_cost_analysis,
            "8": self.export_report,
            "9": self.list_projects,
        }

    def _print_menu(self) -> None:
        print()
        print("-" * 60)
        current = self.project.name if self.project else "(none)"
        print(f"Current project: {current}")
        for key, label in self.MENU:
            print(f"  {key}. {label}")

    def run(self) -> None:
        print("=" * 60)
        print("Satellite Store Business Planning and Forecasting System")
        print("=" * 60)
        handlers = self._handlers()
        while True:
            self._print_menu()
            try:
                choice = _ask("Select an option: ")
                if choice == "0":
                    print("Goodbye.")
                    return
                handler = handlers.get(choice)
                if handler is None:
                    print("Unknown option, please try again.")
                    continue
                handler()
            except (ValueError, OSError) as exc:
                print(f"Error: {exc}")
            except (EOFError, KeyboardInterrupt):
                print()
                print("Exiting.")
                return

    def _require_project(self) -> Project:
        if self.project is None:
            raise ValueError("No project is loaded. Create, load or import a project first.")
        return self.project

    @staticmethod
    def _confirm(question: str) -> bool:
        return _ask(f"{question} [y/N]: ").lower() in ("y", "yes")

    def _ask_float(self, label: str, low: float, high: float, default: Optional[float] = None) -> float:
        suffix = f" [{default}]" if default is not None else ""
        while True:
            raw = _ask(f"{label} ({low}..{high}){suffix}: ")
            if not raw and default is not None:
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
    def _ask_text(label: str, default: Optional[str] = None) -> str:
        while True:
            suffix = f" [{default}]" if default else ""
            raw = _ask(f"{label}{suffix}: ")
            if not raw and default:
                return default
            if raw:
                return raw
            print("  This value is required.")

    @staticmethod
    def _ask_categories() -> Dict[str, float]:
        while True:
            raw = _ask("Category ratios, e.g. staple:0.5,side:0.3,drink:0.2: ")
            try:
                categories: Dict[str, float] = {}
                for part in raw.split(","):
                    if not part.strip():
                        continue
                    name, sep, value = part.partition(":")
                    if not sep:
                        raise ValueError(f"'{part.strip()}' must look like name:ratio")
                    categories[name.strip()] = float(value)
                errors = check_categories(categories)
                if errors:
                    raise ValueError("; ".join(errors))
                return categories
            except ValueError as exc:
                print(f"  {exc}")

    def _review_project(self, project: Project, ask_confirm: bool) -> bool:
        try:
            warnings = validate_project(project)
        except ValueError as exc:
            print("Validation failed:")
            for line in str(exc).splitlines():
                print(f"  - {line}")
            return False
        if warnings:
            print("Consistency prompts and benchmark notes:")
            for warning in warnings:
                print(f"  ! {warning}")
            if ask_confirm and not self._confirm("Keep this project despite the warnings?"):
                return False
        return True

    def _set_project(self, project: Project) -> None:
        self.project = project
        print(f"Current project set to '{project.name}'.")

    # --------------------------------------------------------------- handlers
    def create_project(self) -> None:
        print("Enter the project parameters (Ctrl+C to cancel).")
        values: Dict[str, Any] = {}
        for field in PARAMETER_ORDER:
            label = FIELD_PROMPTS[field]
            if field == "categories":
                values[field] = self._ask_categories()
            elif field in HARD_RANGES:
                low, high = HARD_RANGES[field]
                values[field] = self._ask_float(label, low, high)
            elif field == "business_circle_type":
                print("  Options: " + ", ".join(BUSINESS_CIRCLE_TYPES))
                values[field] = self._ask_text(label)
            else:
                values[field] = self._ask_text(label)
        project = Project(**values)
        if not self._review_project(project, ask_confirm=True):
            print("Project was not created.")
            return
        self._set_project(project)
        if self._confirm("Save this project to src/data/projects now?"):
            path = storage.save_project(project)
            print(f"Saved to {path}")

    def load_project(self) -> None:
        files = storage.list_project_files()
        if files:
            print("Stored projects: " + ", ".join(p.stem for p in files))
        identifier = _ask("Project name or JSON file path: ")
        if not identifier:
            print("No project specified.")
            return
        project = storage.load_project(identifier)
        if not self._review_project(project, ask_confirm=False):
            print("Loaded project failed validation and was not set as current.")
            return
        self._set_project(project)

    def save_current_project(self) -> None:
        project = self._require_project()
        path = storage.save_project(project)
        print(f"Project saved to {path}")

    def import_csv(self) -> None:
        raw = _ask(f"CSV path (blank = template {storage.TEMPLATE_PATH}): ")
        path = Path(raw) if raw else storage.TEMPLATE_PATH
        projects = storage.import_projects_from_csv(path)
        print(f"Read {len(projects)} record(s) from {path}.")
        valid = []
        for index, project in enumerate(projects, start=1):
            try:
                warnings = validate_project(project)
            except ValueError as exc:
                print(f"  [{index}] {project.name} rejected: {str(exc).splitlines()[0]}")
                continue
            valid.append(project)
            print(
                f"  [{len(valid)}] {project.name}: {project.city} / {project.area} / "
                f"{project.business_circle_type}; price={project.avg_item_price:.2f}, "
                f"daily customers={project.daily_customers:.0f}, "
                f"conversion={project.conversion_rate:.1%}, "
                f"ingredient ratio={project.ingredient_cost_ratio:.1%}, "
                f"rent={project.monthly_rent:,.0f}, "
                f"initial investment={project.initial_investment:,.0f}"
            )
            for warning in warnings:
                print(f"      ! {warning}")
        for project in valid:
            storage.save_project(project)
        print(f"Saved {len(valid)} project(s) to {storage.PROJECTS_DIR}")
        if not valid:
            return
        choice = _ask(f"Select a record number to make current [1-{len(valid)}, blank to skip]: ")
        if choice:
            try:
                index = int(choice)
            except ValueError as exc:
                raise ValueError("Record number must be an integer.") from exc
            if not 1 <= index <= len(valid):
                raise ValueError("Record number out of range.")
            self._set_project(valid[index - 1])

    def adjust_variables(self) -> None:
        project = self._require_project()
        editable = [f for f in ALL_PARAMETER_ORDER if f in HARD_RANGES]
        while True:
            print()
            print("Adjust variables:")
            print(f"  1. Platform subsidy rate (current {project.platform_subsidy_rate})")
            print(f"  2. Price elasticity (current {project.price_elasticity})")
            print(f"  3. Category influence factor (current {project.category_influence_factor})")
            print("  4. Category structure")
            print("  5. Any numeric parameter")
            print("  0. Back")
            choice = _ask("Select: ")
            if choice == "0":
                return
            candidate: Optional[Project] = None
            if choice == "1":
                low, high = HARD_RANGES["platform_subsidy_rate"]
                value = self._ask_float("Platform subsidy rate", low, high, project.platform_subsidy_rate)
                candidate = replace(project, platform_subsidy_rate=value)
            elif choice == "2":
                low, high = HARD_RANGES["price_elasticity"]
                value = self._ask_float("Price elasticity", low, high, project.price_elasticity)
                candidate = replace(project, price_elasticity=value)
            elif choice == "3":
                low, high = HARD_RANGES["category_influence_factor"]
                value = self._ask_float("Category influence factor", low, high, project.category_influence_factor)
                candidate = replace(project, category_influence_factor=value)
            elif choice == "4":
                candidate = replace(project, categories=self._ask_categories())
            elif choice == "5":
                for idx, field in enumerate(editable, start=1):
                    print(f"  {idx:2d}. {field} (current {getattr(project, field)})")
                pick = _ask("Parameter number: ")
                try:
                    field = editable[int(pick) - 1]
                except (ValueError, IndexError) as exc:
                    raise ValueError("Invalid parameter number.") from exc
                low, high = HARD_RANGES[field]
                value = self._ask_float(FIELD_PROMPTS.get(field, field), low, high, float(getattr(project, field)))
                candidate = replace(project, **{field: value})
            else:
                print("Unknown option.")
                continue
            try:
                warnings = validate_project(candidate)
            except ValueError as exc:
                print(f"Change rejected: {exc}")
                continue
            for warning in warnings:
                print(f"  ! {warning}")
            project = candidate
            self.project = project
            print("Variable updated.")

    def _run_models(self) -> Tuple[Project, Dict[str, Any], Dict[str, Any]]:
        project = self._require_project()
        prediction = predict_daily_orders(project)
        analysis = analyze_costs_and_profits(project, prediction)
        return project, prediction, analysis

    def show_forecast(self) -> None:
        project, prediction, analysis = self._run_models()
        print()
        print(f"Order volume forecast for '{project.name}'")
        print(
            f"  Exposure (traffic x location factor): {prediction['exposure']:.1f} "
            f"(location factor {prediction['location_factor']:.2f})"
        )
        print(f"  Category match factor: {prediction['category_match_factor']:.3f}")
        print(f"  In-store conversion: {prediction['in_store_conversion']:.2%}")
        print(
            f"  Subsidized unit price: {prediction['subsidized_unit_price']:.2f} "
            f"(subsidy {prediction['platform_subsidy_rate']:.1%}, elasticity "
            f"{prediction['price_elasticity']:.2f}, uplift x{prediction['price_uplift']:.3f})"
        )
        print(f"  Order conversion: {prediction['order_conversion']:.2%}")
        print(f"  Average daily orders: {prediction['daily_orders']:.1f}")
        print()
        print("  Fluctuation curve (STL-derived weekly profile):")
        for label, value in zip(prediction["weekly_labels"], prediction["weekly_fluctuation_curve"]):
            print(f"    {label}: {value:.1f}")
        periods = prediction["period_orders"]
        print(
            f"  Weekday avg: {periods['weekday']:.1f} | Weekend avg: {periods['weekend']:.1f} "
            f"| Holiday: {periods['holiday']:.1f}"
        )
        self._print_kpis(analysis)

    @staticmethod
    def _print_kpis(analysis: Dict[str, Any]) -> None:
        payback = analysis["payback_period_months"]
        payback_text = (
            "not recovered within horizon" if payback >= 999.0 else f"{payback:.1f} months"
        )
        print()
        print("Key performance indicators")
        print(f"  Average daily orders:   {analysis['predicted_daily_orders']:.1f}")
        print(f"  Customer unit price:    {analysis['avg_item_price']:.2f}")
        print(f"  Gross profit margin:    {analysis['gross_profit_margin']:.2%}")
        print(f"  Monthly net profit:     {analysis['net_profit']:,.2f}")
        print(f"  Payback period:         {payback_text}")

    def show_cost_analysis(self) -> None:
        project, _prediction, analysis = self._run_models()
        sensitivity = perform_sensitivity_analysis(project, analysis)
        print()
        print(f"Cost structure for '{project.name}'")
        for name, value in analysis["fixed_cost_breakdown"].items():
            print(f"  Monthly {name:<12}: {value:,.2f}")
        print(f"  Monthly fixed total  : {analysis['monthly_fixed_costs']:,.2f}")
        print(f"  Ingredient discount  : {analysis['ingredient_discount_rate']:.1%}")
        print(f"  Gross profit / order : {analysis['gross_profit_per_order']:.2f}")
        print(f"  Contribution / order : {analysis['contribution_per_order']:.2f}")
        print("  Unit contribution by category (per order, weighted):")
        for name, value in analysis["category_contributions"].items():
            print(f"    {name}: {value:.2f}")
        print()
        print("Break-even analysis")
        be = analysis["break_even_daily_orders"]
        be_text = "not reachable" if be >= 999999.0 else f"{be:.1f} orders/day"
        print(f"  Break-even volume: {be_text}")
        print(f"  Break-even monthly revenue: {analysis['break_even_monthly_revenue']:,.2f}")
        print(f"  Margin of safety: {analysis['margin_of_safety']:.2%}")
        print()
        print("Sensitivity ranking (relative profit swing for a 10% change)")
        for rank, (name, impact) in enumerate(sensitivity["sensitivity_analysis"], start=1):
            print(f"  {rank:2d}. {name:<26} {impact:.2%}")
        print()
        print("Optimization suggestions")
        for suggestion in sensitivity["suggestions"]:
            print(f"  - {suggestion}")
        self._print_kpis(analysis)

    def export_report(self) -> None:
        project, _prediction, analysis = self._run_models()
        merged = dict(analysis)
        merged.update(perform_sensitivity_analysis(project, analysis))
        report_path = generate_md_report(project, merged)
        chart_path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
        print(f"Feasibility report written to: {report_path}")
        print(f"Break-even chart written to: {chart_path}")

    def list_projects(self) -> None:
        files = storage.list_project_files()
        if not files:
            print(f"No stored projects in {storage.PROJECTS_DIR}.")
            return
        print(f"Stored projects in {storage.PROJECTS_DIR}:")
        for path in files:
            marker = " (current)" if self.project and path.stem == self.project.name else ""
            print(f"  - {path.stem}{marker}")


def main() -> int:
    """Start the interactive command-line interface."""
    ForecastingCLI().run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
