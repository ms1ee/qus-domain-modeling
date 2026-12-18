"""Interactive command-line interface."""

from __future__ import annotations

from pathlib import Path

from ..analysis.assumptions import ASSUMPTIONS, BENCHMARKS, DEFAULT_CATEGORY_FACTOR
from ..analysis.cost_analyzer import (
    analyze_costs_and_profits,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import predict_daily_orders
from ..core.csv_importer import extract_key_metrics, import_projects_from_csv
from ..core.paths import PROJECTS_DIR, TEMPLATE_CSV
from ..core.project_models import Project
from ..core.project_storage import list_projects, load_project, save_project
from ..core.validators import validate_project
from .report_generator import generate_md_report

BANNER = "=" * 64 + "\n Satellite Store Business Planning and Forecasting System\n" + "=" * 64

MENU = """
1. Create new project
2. Load project (JSON)
3. Save current project (JSON)
4. Import projects from CSV template
5. Adjust scenario assumptions
6. Run order forecast and cost analysis
7. Run sensitivity analysis and suggestions
8. Export feasibility report (Markdown + chart)
9. Show current project data
0. Exit"""

NUMERIC_PROMPTS = (
    ("longitude", "Longitude (-180 to 180)"),
    ("latitude", "Latitude (-90 to 90)"),
    ("avg_item_price", "Average item price (currency)"),
    ("daily_customers", "Daily passenger flow around the store"),
    ("conversion_rate", "Conversion rate (0-1)"),
    ("ingredient_cost_ratio", "Ingredient cost ratio (0-1)"),
    ("packaging_cost_ratio", "Packaging cost ratio (0-1)"),
    ("monthly_rent", "Monthly rent"),
    ("monthly_labor_cost", "Monthly labor cost"),
    ("monthly_marketing_cost", "Monthly marketing cost"),
    ("commission_rate", "Platform commission rate (0-1)"),
    ("platform_fee_rate", "Platform service fee rate (0-1)"),
    ("initial_investment", "Initial investment"),
)

BUSINESS_CIRCLE_CHOICES = (
    "commercial / office / university / residential / tourist / transport hub / mixed"
)


def _benchmark_hint(field_name: str) -> str:
    if field_name in BENCHMARKS:
        low, high = BENCHMARKS[field_name]
        return f" [benchmark {low:.0%}-{high:.0%}]"
    return ""


def _parse_category_text(raw: str) -> dict[str, float]:
    result: dict[str, float] = {}
    for part in raw.split(","):
        part = part.strip()
        if not part:
            continue
        if ":" not in part:
            raise ValueError(f"'{part}' must use the form name:ratio")
        name, ratio = part.split(":", 1)
        result[name.strip()] = float(ratio)
    if not result:
        raise ValueError("at least one category is required")
    return result


class ForecastingCLI:
    """Menu-driven session holding the current project and analysis results."""

    def __init__(self) -> None:
        self.project: Project | None = None
        self.prediction: dict | None = None
        self.analysis: dict | None = None

    # ----- input helpers -------------------------------------------------
    @staticmethod
    def _ask_text(label: str, default: str | None = None) -> str:
        suffix = f" [{default}]" if default else ""
        while True:
            raw = input(f"{label}{suffix}: ").strip()
            if raw:
                return raw
            if default is not None:
                return default
            print("A value is required.")

    @staticmethod
    def _ask_float(label: str) -> float:
        while True:
            raw = input(f"{label}: ").strip()
            try:
                return float(raw)
            except ValueError:
                print("Please enter a number.")

    @staticmethod
    def _ask_yes_no(label: str) -> bool:
        return input(f"{label} (y/n): ").strip().lower() in ("y", "yes")

    def _require_project(self) -> Project | None:
        if self.project is None:
            print("No project loaded. Create, load or import a project first.")
            return None
        return self.project

    # ----- menu actions --------------------------------------------------
    def create_project(self) -> None:
        print("\n-- New project --")
        name = self._ask_text("Project name")
        city = self._ask_text("City")
        area = self._ask_text("Region (area)")
        circle = self._ask_text(f"Business district type ({BUSINESS_CIRCLE_CHOICES})", "mixed")
        values: dict[str, float] = {}
        for field_name, label in NUMERIC_PROMPTS:
            values[field_name] = self._ask_float(label + _benchmark_hint(field_name))
        while True:
            try:
                categories = _parse_category_text(
                    self._ask_text("Category proportions, e.g. staple:0.5,drink:0.3,dessert:0.2")
                )
                break
            except ValueError as exc:
                print(f"Invalid categories: {exc}")

        project = Project(
            name=name,
            city=city,
            area=area,
            business_circle_type=circle,
            categories=categories,
            **values,
        )
        if not self._check_and_confirm(project):
            print("Project discarded.")
            return
        self.project = project
        self.prediction = None
        self.analysis = None
        print("Project created.")

    def _check_and_confirm(self, project: Project) -> bool:
        errors, warnings = validate_project(project)
        for error in errors:
            print(f"  [error] {error}")
        if errors:
            return False
        for warning in warnings:
            print(f"  [warning] {warning}")
        if warnings:
            return self._ask_yes_no("Continue despite the warnings above?")
        return True

    def load_project_action(self) -> None:
        available = list_projects()
        if available:
            print("Saved projects: " + ", ".join(available))
        target = self._ask_text("Project name or JSON path")
        self.project = load_project(target)
        self.prediction = None
        self.analysis = None
        print(f"Loaded project '{self.project.name}'.")

    def save_project_action(self) -> None:
        project = self._require_project()
        if project is None:
            return
        errors, _ = validate_project(project)
        if errors:
            for error in errors:
                print(f"  [error] {error}")
            print("Fix the errors before saving.")
            return
        path = save_project(project)
        print(f"Saved to {path} (projects directory: {PROJECTS_DIR}).")

    def import_csv_action(self) -> None:
        path_text = self._ask_text("CSV path", str(TEMPLATE_CSV))
        projects, errors = import_projects_from_csv(Path(path_text))
        for error in errors:
            print(f"  [skipped] {error}")
        if not projects:
            print("No valid rows were imported.")
            return
        for index, project in enumerate(projects, start=1):
            metrics = extract_key_metrics(project)
            print(
                f"{index}. {project.name}: price={metrics['avg_item_price']:.2f}, "
                f"daily_customers={metrics['daily_customers']:.0f}, "
                f"conversion={metrics['conversion_rate']:.1%}, "
                f"fixed_cost={metrics['monthly_fixed_cost']:.0f}, "
                f"investment={metrics['initial_investment']:.0f}"
            )
        choice = self._ask_text("Row number to load", "1")
        try:
            index = int(choice)
            if not 1 <= index <= len(projects):
                raise ValueError
        except ValueError:
            print("Invalid row number; nothing loaded.")
            return
        project = projects[index - 1]
        errors_list, warnings = validate_project(project)
        for error in errors_list:
            print(f"  [error] {error}")
        for warning in warnings:
            print(f"  [warning] {warning}")
        if errors_list:
            print("Selected row has validation errors; not loaded.")
            return
        self.project = project
        self.prediction = None
        self.analysis = None
        print(f"Loaded project '{project.name}' from CSV.")

    def adjust_assumptions(self) -> None:
        print("\n-- Scenario assumptions (Enter keeps the current value) --")
        print(f"Platform subsidy rate: {ASSUMPTIONS.subsidy_rate:.1%}")
        print(f"Price elasticity coefficient: {ASSUMPTIONS.price_elasticity:.2f}")
        print(f"Category influence factor: {ASSUMPTIONS.category_factor:.2f}")
        if self._ask_yes_no("Reset all assumptions to defaults"):
            ASSUMPTIONS.reset()
            print("Assumptions reset to defaults.")
            return

        raw = input("New subsidy rate (0-0.5, e.g. 0.05): ").strip()
        if raw:
            value = float(raw)
            if 0 <= value <= 0.5:
                ASSUMPTIONS.subsidy_rate = value
            else:
                print("Subsidy rate must be within [0, 0.5]; unchanged.")

        raw = input("New price elasticity (>= 0, default 1.5): ").strip()
        if raw:
            value = float(raw)
            if value >= 0:
                ASSUMPTIONS.price_elasticity = value
            else:
                print("Elasticity must be non-negative; unchanged.")

        raw = input(f"New category influence factor (> 0, default {DEFAULT_CATEGORY_FACTOR}): ").strip()
        if raw:
            value = float(raw)
            if value > 0:
                ASSUMPTIONS.category_factor = value
            else:
                print("Category factor must be positive; unchanged.")
        print("Assumptions updated. Re-run the analysis to see the effect.")
        self.prediction = None
        self.analysis = None

    def _ensure_analysis(self) -> dict | None:
        project = self._require_project()
        if project is None:
            return None
        if self.prediction is None or self.analysis is None:
            self.prediction = predict_daily_orders(project)
            self.analysis = analyze_costs_and_profits(project, self.prediction)
        return self.analysis

    def run_prediction(self) -> None:
        project = self._require_project()
        if project is None:
            return
        self.prediction = predict_daily_orders(project)
        self.analysis = analyze_costs_and_profits(project, self.prediction)
        self._print_kpis()

    def _print_kpis(self) -> None:
        pred = self.prediction or {}
        ana = self.analysis or {}
        print("\n-- Order volume forecast --")
        print(f"Exposure (location-adjusted passenger flow): {pred['exposure']:,.1f}")
        print(f"In-store conversion rate: {pred['in_store_conversion_rate']:.2%}")
        print(f"Order conversion rate: {pred['order_conversion_rate']:.2%}")
        print(f"Demand multiplier from subsidy: {pred['demand_multiplier']:.3f}")
        print(f"Average daily orders: {ana['predicted_daily_orders']:.1f}")
        periods = pred["period_orders"]
        print(
            f"Weekday: {periods['weekday']:.1f}  Weekend: {periods['weekend']:.1f}  "
            f"Holiday: {periods['holiday']:.1f} orders/day"
        )
        print("\n-- Key performance indicators --")
        print(f"Customer unit price (after subsidy): {ana['avg_item_price']:.2f}")
        print(f"Gross profit margin: {ana['gross_profit_margin']:.2%}")
        print(f"Monthly net profit: {ana['net_profit']:,.2f}")
        payback = ana["payback_period_months"]
        payback_text = "not reached" if payback == float("inf") else f"{payback:.1f} months"
        print(f"Payback period: {payback_text}")
        be = ana["break_even_daily_orders"]
        be_text = "not reachable" if be == float("inf") else f"{be:.1f} orders/day"
        print(f"Break-even volume: {be_text}")

    def run_sensitivity(self) -> None:
        project = self._require_project()
        if project is None:
            return
        analysis = self._ensure_analysis()
        if analysis is None:
            return
        sensitivity = perform_sensitivity_analysis(project, analysis)
        self.analysis = {**analysis, **sensitivity}
        print("\n-- Sensitivity ranking (+10% change, monthly net profit impact) --")
        for rank, (factor, delta) in enumerate(sensitivity["sensitivity_analysis"], start=1):
            print(f"{rank:2d}. {factor}: {delta:+,.2f}")
        print("\n-- Suggestions --")
        for index, suggestion in enumerate(sensitivity["suggestions"], start=1):
            print(f"{index}. {suggestion}")

    def export_report(self) -> None:
        project = self._require_project()
        if project is None:
            return
        analysis = dict(self._ensure_analysis() or {})
        if "sensitivity_analysis" not in analysis or "suggestions" not in analysis:
            analysis.update(perform_sensitivity_analysis(project, analysis))
        self.analysis = analysis
        path = generate_md_report(project, analysis)
        print(f"Feasibility report written to: {path}")

    def show_project(self) -> None:
        project = self._require_project()
        if project is None:
            return
        print(f"\n-- Project: {project.name} --")
        for key, value in project.to_dict().items():
            if isinstance(value, dict):
                value = ", ".join(f"{k}: {v}" for k, v in value.items())
            print(f"{key}: {value}")

    # ----- main loop -----------------------------------------------------
    def run(self) -> None:
        actions = {
            "1": self.create_project,
            "2": self.load_project_action,
            "3": self.save_project_action,
            "4": self.import_csv_action,
            "5": self.adjust_assumptions,
            "6": self.run_prediction,
            "7": self.run_sensitivity,
            "8": self.export_report,
            "9": self.show_project,
        }
        print(BANNER)
        while True:
            print(MENU)
            try:
                choice = input("Select an option: ").strip()
                if choice == "0":
                    print("Goodbye.")
                    return
                action = actions.get(choice)
                if action is None:
                    print("Unknown option.")
                    continue
                action()
            except (EOFError, KeyboardInterrupt):
                print("\nExiting.")
                return
            except (ValueError, FileNotFoundError, KeyError) as exc:
                print(f"Error: {exc}")


def main(argv: list[str] | None = None) -> int:
    ForecastingCLI().run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
