"""Interactive command-line interface for the store forecasting tool."""

from __future__ import annotations

import math
import re
from typing import Any, Dict, Optional, Tuple

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.project_io import (
    TEMPLATE_PATH,
    import_projects_from_csv,
    list_project_files,
    load_project,
    save_project,
)
from ..core.project_models import NUMERIC_FIELDS, Project
from ..core.validation import FORECAST_SETTING_FIELDS, VALIDATION_RULES, check_value_range, validate_project
from .report_generator import EVALUATION_DIR, generate_md_report

NUMERIC_PROMPTS: Dict[str, str] = {
    "longitude": "Longitude",
    "latitude": "Latitude",
    "avg_item_price": "Average item price (CNY)",
    "daily_customers": "Daily customer flow (exposure base)",
    "conversion_rate": "Base in-store conversion rate (0-1)",
    "ingredient_cost_ratio": "Ingredient cost ratio (0-1)",
    "packaging_cost_ratio": "Packaging cost ratio (0-1)",
    "monthly_rent": "Monthly rent (CNY)",
    "monthly_labor_cost": "Monthly labor cost (CNY)",
    "monthly_marketing_cost": "Monthly marketing cost (CNY)",
    "commission_rate": "Commission rate (0-1)",
    "platform_fee_rate": "Platform fee rate (0-1)",
    "initial_investment": "Initial investment (CNY)",
}

FORECAST_PROMPTS: Dict[str, str] = {
    "platform_subsidy_rate": "Platform subsidy rate (0-1)",
    "price_elasticity_coefficient": "Price elasticity coefficient",
    "category_influence_factor": "Category influence factor",
}

MENU = """
==================== Store Forecasting Tool ====================
 1. Create new project
 2. Load project (JSON)
 3. Save current project (JSON)
 4. Import projects from CSV (template)
 5. Validate current project
 6. Run order forecast and cost analysis
 7. Adjust forecast parameters
 8. Export feasibility report (Markdown)
 0. Exit
================================================================"""


def _prompt_text(label: str, default: str) -> str:
    raw = input(f"{label} [{default}]: ").strip()
    return raw or default


def _prompt_float(label: str, field: str, default: float) -> float:
    while True:
        raw = input(f"{label} [{default:g}]: ").strip()
        if not raw:
            return float(default)
        try:
            value = float(raw)
        except ValueError:
            print("  Please enter a number.")
            continue
        message = check_value_range(field, value)
        if message:
            print(f"  {message}. Please try again.")
            continue
        return value


def _prompt_categories() -> Dict[str, float]:
    print("Enter category proportions as name:ratio separated by commas, e.g. Rice:0.5,Drinks:0.3,Dessert:0.2")
    while True:
        raw = input("Categories (empty to skip): ").strip()
        if not raw:
            return {}
        categories: Dict[str, float] = {}
        try:
            for part in re.split(r"[,;，；]", raw):
                if not part.strip():
                    continue
                name, ratio = re.split(r"[:：=]", part, maxsplit=1)
                categories[name.strip()] = float(ratio)
            if categories and all(0.0 <= v <= 1.0 for v in categories.values()):
                return categories
        except ValueError:
            pass
        print("  Invalid category list. Please try again.")


def _format_payback(value: Any) -> str:
    if isinstance(value, (int, float)) and math.isfinite(value):
        return f"{value:.1f} months"
    return "never pays back"


class ConsoleApp:
    """Holds the current project and dispatches menu actions."""

    def __init__(self) -> None:
        self.project: Optional[Project] = None
        self.results: Optional[Dict[str, Any]] = None

    # ----- helpers -------------------------------------------------------
    def _require_project(self) -> bool:
        if self.project is None:
            print("No project loaded. Create, load or import a project first.")
            return False
        return True

    def _run_analysis(self, project: Project) -> Tuple[Dict[str, Any], Dict[str, Any]]:
        prediction = predict_daily_orders(project)
        analysis = analyze_costs_and_profits(project, prediction)
        return prediction, analysis

    def _run_full_analysis(self) -> Tuple[Dict[str, Any], Dict[str, Any]]:
        prediction, analysis = self._run_analysis(self.project)
        analysis.update(perform_sensitivity_analysis(self.project, analysis))
        self.results = analysis
        return prediction, analysis

    @staticmethod
    def _print_kpis(project: Project, prediction: Dict[str, Any], analysis: Dict[str, Any]) -> None:
        print(f"\n--- Key performance indicators: {project.name} ---")
        print(f"Average daily orders : {analysis['predicted_daily_orders']:.2f} orders/day")
        print(f"Customer unit price  : {analysis['avg_item_price']:.2f} CNY")
        print(f"Gross profit margin  : {analysis['gross_profit_margin'] * 100:.2f}%")
        print(f"Net profit           : {analysis['net_profit']:,.2f} CNY/month")
        print(f"Payback period       : {_format_payback(analysis['payback_period_months'])}")
        be = analysis.get("break_even_daily_orders")
        if isinstance(be, (int, float)) and math.isfinite(be):
            print(f"Break-even orders    : {be:.1f} orders/day")
        else:
            print("Break-even orders    : n/a")

    # ----- actions -------------------------------------------------------
    def create_project(self) -> None:
        name = _prompt_text("Store name", "New Store")
        city = _prompt_text("City", "")
        area = _prompt_text("Region", "")
        business_type = _prompt_text("Business district type (e.g. 核心商圈/社区/写字楼)", "社区")
        categories = _prompt_categories()
        values = {
            field: _prompt_float(label, field, VALIDATION_RULES[field].benchmark_value)
            for field, label in NUMERIC_PROMPTS.items()
        }
        self.project = Project(
            name=name,
            city=city,
            area=area,
            business_circle_type=business_type,
            categories=categories,
            **values,
        )
        self.results = None
        print(f"Project '{name}' created.")

    def load_project_action(self) -> None:
        files = list_project_files()
        if files:
            for index, path in enumerate(files, start=1):
                print(f"  {index}. {path.name}")
        else:
            print("No project files found under src/data/projects/.")
        raw = input("Enter a number, file name or path: ").strip()
        if not raw:
            return
        if raw.isdigit() and files and 1 <= int(raw) <= len(files):
            target: str = str(files[int(raw) - 1])
        else:
            target = raw
        self.project = load_project(target)
        self.results = None
        print(f"Loaded project '{self.project.name}' from {self.project.file_path}")

    def save_project_action(self) -> None:
        if not self._require_project():
            return
        path = save_project(self.project)
        print(f"Project saved to {path}")

    def import_csv_action(self) -> None:
        raw = input(f"CSV path [{TEMPLATE_PATH}]: ").strip()
        path = raw or str(TEMPLATE_PATH)
        projects = import_projects_from_csv(path)
        if not projects:
            print("No projects found in the CSV file.")
            return
        print(f"Imported {len(projects)} project(s). Key metrics:")
        for index, project in enumerate(projects, start=1):
            prediction, analysis = self._run_analysis(project)
            print(
                f"  {index}. {project.name}: orders={analysis['predicted_daily_orders']:.2f}/day, "
                f"price={analysis['avg_item_price']:.2f}, "
                f"gross margin={analysis['gross_profit_margin'] * 100:.2f}%, "
                f"net profit={analysis['net_profit']:,.2f}/month, "
                f"payback={_format_payback(analysis['payback_period_months'])}"
            )
        choice = input(f"Select project to work with [1]: ").strip()
        index = int(choice) if choice.isdigit() and 1 <= int(choice) <= len(projects) else 1
        self.project = projects[index - 1]
        self.results = None
        print(f"Working project: '{self.project.name}'")

    def validate_action(self) -> None:
        if not self._require_project():
            return
        report = validate_project(self.project)
        for section, title in (("errors", "Errors"), ("warnings", "Consistency prompts"), ("benchmarks", "Benchmark comparison")):
            items = report[section]
            print(f"\n{title}:")
            if not items:
                print("  none")
            for item in items:
                print(f"  - {item}")

    def analyze_action(self) -> None:
        if not self._require_project():
            return
        prediction, analysis = self._run_full_analysis()
        self._print_kpis(self.project, prediction, analysis)
        print("\nOrder fluctuation curves (hourly orders):")
        for curve in prediction["fluctuation_curves"]:
            values = curve["values"]
            print(f"  {curve['period_type']:8s}: total={sum(values):.1f}, peak={max(values):.1f}")
            print(f"    trend: {curve['trend_component']}; seasonal: {curve['seasonal_component']}")
        print("\nSensitivity ranking (net profit change for +10%):")
        for rank, (name, impact) in enumerate(analysis["sensitivity_analysis"], start=1):
            print(f"  {rank:2d}. {name}: {impact:,.2f} CNY/month")
        print("\nImprovement suggestions:")
        for index, text in enumerate(analysis["suggestions"], start=1):
            print(f"  {index}. {text}")

    def adjust_forecast_action(self) -> None:
        if not self._require_project():
            return
        settings = self.project.forecast_settings
        for field in FORECAST_SETTING_FIELDS:
            settings[field] = _prompt_float(
                FORECAST_PROMPTS[field], field, settings.get(field, VALIDATION_RULES[field].benchmark_value)
            )
        self.results = None
        print("Forecast parameters updated.")

    def export_report_action(self) -> None:
        if not self._require_project():
            return
        _, analysis = self._run_full_analysis()
        path = generate_md_report(self.project, analysis)
        print(f"Feasibility report written to {path}")
        print(f"Chart written to {EVALUATION_DIR / (self.project.name + '_break_even_chart.png')}")

    # ----- loop ----------------------------------------------------------
    def run(self) -> int:
        actions = {
            "1": self.create_project,
            "2": self.load_project_action,
            "3": self.save_project_action,
            "4": self.import_csv_action,
            "5": self.validate_action,
            "6": self.analyze_action,
            "7": self.adjust_forecast_action,
            "8": self.export_report_action,
        }
        while True:
            print(MENU)
            choice = input("Select an option: ").strip()
            if choice == "0":
                print("Goodbye.")
                return 0
            action = actions.get(choice)
            if action is None:
                print("Unknown option.")
                continue
            try:
                action()
            except (ValueError, FileNotFoundError, OSError, KeyError) as exc:
                print(f"Error: {exc}")


def main(argv: Optional[list] = None) -> int:
    """Run the interactive command-line interface."""
    try:
        return ConsoleApp().run()
    except (KeyboardInterrupt, EOFError):
        print("\nExited.")
        return 0
