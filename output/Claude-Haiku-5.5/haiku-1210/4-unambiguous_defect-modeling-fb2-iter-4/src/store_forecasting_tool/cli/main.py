"""Interactive command-line interface for the store planning tool."""

from __future__ import annotations

from typing import Dict, List, Optional

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.csv_importer import TEMPLATE_PATH, import_projects_from_csv
from ..core.project_io import PROJECTS_DIR, list_project_files, load_project, sanitize_filename, save_project
from ..core.project_models import Project
from ..core.validation import validate_project
from .report_generator import EVALUATION_DIR, generate_md_report

MENU = """
==== Satellite Store Business Planning and Forecasting ====
Current project: {current}
 1. Create a new project
 2. Load a project (JSON)
 3. Save current project (JSON)
 4. Import projects from CSV
 5. Adjust forecast parameters
 6. Run order forecast and cost analysis
 7. Export feasibility report (Markdown)
 8. Validate current project
 0. Exit
"""


def _ask_text(prompt: str, default: Optional[str] = None) -> str:
    while True:
        suffix = f" [{default}]" if default else ""
        raw = input(f"{prompt}{suffix}: ").strip()
        if raw:
            return raw
        if default is not None:
            return default
        print("A value is required.")


def _ask_float(prompt: str, default: Optional[float] = None, low: Optional[float] = None, high: Optional[float] = None) -> float:
    while True:
        suffix = f" [{default:g}]" if default is not None else ""
        raw = input(f"{prompt}{suffix}: ").strip()
        if not raw and default is not None:
            return float(default)
        try:
            value = float(raw)
        except ValueError:
            print("Please enter a number.")
            continue
        if low is not None and value < low:
            print(f"Value must be >= {low:g}.")
            continue
        if high is not None and value > high:
            print(f"Value must be <= {high:g}.")
            continue
        return value


def _ask_ratio(prompt: str, default: float, low: float, high: float) -> float:
    """Ask for a ratio; values above 1 are interpreted as percentages."""
    while True:
        value = _ask_float(prompt + " (fraction or %)", default, None, None)
        if value > 1.0:
            value /= 100.0
        if low <= value <= high:
            return value
        print(f"Ratio must be between {low:.0%} and {high:.0%}.")


def _confirm(prompt: str) -> bool:
    return input(f"{prompt} (y/n): ").strip().lower() in ("y", "yes")


def parse_categories(text: str) -> Dict[str, float]:
    """Parse ``"Name:0.5, Other:0.5"`` into a category dictionary."""
    result: Dict[str, float] = {}
    for part in text.split(","):
        part = part.strip()
        if not part:
            continue
        if ":" not in part:
            raise ValueError(f"'{part}' must look like Name:ratio")
        name, ratio_text = part.split(":", 1)
        ratio = float(ratio_text.strip().replace("%", ""))
        if ratio > 1.0:
            ratio /= 100.0
        result[name.strip()] = ratio
    if not result:
        raise ValueError("at least one category is required")
    return result


def _ask_categories() -> Dict[str, float]:
    while True:
        text = _ask_text("Category proportions (e.g. Rice:0.5, Noodles:0.3, Drinks:0.2)")
        try:
            return parse_categories(text)
        except ValueError as exc:
            print(f"Invalid categories: {exc}")


def print_summary(results: Dict[str, object]) -> None:
    print("\n--- Key performance indicators ---")
    print(f"Average daily orders : {float(results['predicted_daily_orders']):,.1f}")
    print(f"Customer unit price  : {float(results['avg_item_price']):,.2f}")
    print(f"Gross profit margin  : {float(results['gross_profit_margin']):.1f}%")
    print(f"Monthly net profit   : {float(results['net_profit']):,.2f}")
    payback = float(results["payback_period_months"])
    if payback >= 999.0:
        print("Payback period       : not within horizon (loss-making)")
    else:
        print(f"Payback period       : {payback:.1f} months")
    print("\n--- Order volume fluctuation ---")
    for curve in results.get("demand_curves", []):
        print(f"{curve['period_type']:<8}: x{curve['volume_fluctuation']:.3f} -> {curve['daily_orders']:,.1f} orders/day")
    print("\n--- Break-even ---")
    be = float(results["break_even_orders_per_day"])
    print(f"Break-even orders/day: {be:,.1f}" if be != float("inf") else "Break-even orders/day: not reachable")
    print(f"Safety margin        : {float(results['safety_margin_ratio']):.1%}")
    if "sensitivity_analysis" in results:
        print("\n--- Sensitivity ranking (impact, % of revenue) ---")
        for rank, (name, impact) in enumerate(results["sensitivity_analysis"], start=1):
            print(f"{rank:>2}. {name:<30} {impact:.2f}")
    if "suggestions" in results:
        print("\n--- Suggestions ---")
        for index, text in enumerate(results["suggestions"], start=1):
            print(f"{index}. {text}")


class StoreToolCLI:
    """Holds the current project and analysis state for the console session."""

    def __init__(self) -> None:
        self.project: Optional[Project] = None
        self.results: Optional[Dict[str, object]] = None

    # -------------------------------------------------------------- helpers
    def _require_project(self) -> Optional[Project]:
        if self.project is None:
            print("No project is loaded. Create, load or import a project first.")
        return self.project

    def _ensure_results(self) -> Optional[Dict[str, object]]:
        if self.results is None:
            if not self._run_analysis():
                return None
        return self.results

    # -------------------------------------------------------------- actions
    def create_project(self) -> None:
        print("\n-- Create a new project --")
        name = sanitize_filename(_ask_text("Project name"))
        city = _ask_text("City")
        area = _ask_text("Region / area")
        circle = _ask_text("Business district type (commercial, office, residential, university, tourist, transport hub, community)", "commercial")
        latitude = _ask_float("Latitude", 31.23, -90, 90)
        longitude = _ask_float("Longitude", 121.47, -180, 180)
        categories = _ask_categories()
        avg_price = _ask_float("Average item price (currency)", 25.0, 1, 500)
        customers = _ask_float("Daily customers passing the store (exposure base)", 300.0, 1, 50000)
        conversion = _ask_ratio("In-store conversion rate", 0.25, 0.01, 0.9)
        ingredient = _ask_ratio("Ingredient cost ratio", 0.30, 0.05, 0.8)
        packaging = _ask_ratio("Packaging cost ratio", 0.04, 0.0, 0.2)
        rent = _ask_float("Monthly rent", 15000.0, 0, 1000000)
        labor = _ask_float("Monthly core labor cost", 25000.0, 0, 1000000)
        marketing = _ask_float("Monthly marketing cost", 3000.0, 0, 1000000)
        commission = _ask_ratio("Platform commission rate", 0.18, 0.0, 0.4)
        platform_fee = _ask_ratio("Platform fee rate", 0.006, 0.0, 0.1)
        investment = _ask_float("Initial investment", 300000.0, 0, 100000000)

        project = Project(
            name=name,
            city=city,
            area=area,
            business_circle_type=circle,
            longitude=longitude,
            latitude=latitude,
            categories=categories,
            avg_item_price=avg_price,
            daily_customers=customers,
            conversion_rate=conversion,
            ingredient_cost_ratio=ingredient,
            packaging_cost_ratio=packaging,
            monthly_rent=rent,
            monthly_labor_cost=labor,
            monthly_marketing_cost=marketing,
            commission_rate=commission,
            platform_fee_rate=platform_fee,
            initial_investment=investment,
        )
        errors, warnings = validate_project(project)
        self._print_validation(errors, warnings)
        if errors and not _confirm("Errors were found. Keep this project anyway"):
            print("Project discarded.")
            return
        self.project = project
        self.results = None
        print(f"Project '{project.name}' created.")
        if _confirm("Save the project now"):
            path = save_project(project)
            print(f"Saved to {path}")

    def load_project(self) -> None:
        files = list_project_files()
        if not files:
            print(f"No project files found in {PROJECTS_DIR}.")
            path_text = _ask_text("Enter a project JSON path (blank to cancel)", "")
            if not path_text:
                return
            path = path_text
        else:
            print("\nAvailable projects:")
            for index, file_path in enumerate(files, start=1):
                print(f"{index}. {file_path.name}")
            choice = _ask_float("Select project number", 1, 1, len(files))
            path = files[int(choice) - 1]
        self.project = load_project(path)
        self.results = None
        print(f"Loaded project '{self.project.name}' from {self.project.file_path}.")

    def save_current(self) -> None:
        project = self._require_project()
        if project is None:
            return
        path = save_project(project)
        print(f"Project saved to {path}")

    def import_csv(self) -> None:
        path = _ask_text("CSV file path", str(TEMPLATE_PATH))
        result = import_projects_from_csv(path)
        for message in result.warnings:
            print(f"WARNING: {message}")
        if not result.projects:
            print("No valid rows were imported.")
            return
        print(f"\nImported {len(result.projects)} project(s):")
        for index, metrics in enumerate(result.metrics, start=1):
            print(
                f"{index}. {metrics['name']} | city={metrics['city']} | price={metrics['avg_item_price']:.2f} "
                f"| customers={metrics['daily_customers']:.0f} | conversion={metrics['conversion_rate']:.1%} "
                f"| fixed cost={metrics['monthly_fixed_cost']:,.0f} | investment={metrics['initial_investment']:,.0f}"
            )
        choice = int(_ask_float("Select the project to work on", 1, 1, len(result.projects))) - 1
        self.project = result.projects[choice]
        self.results = None
        if _confirm("Save all imported projects to the project library"):
            for project in result.projects:
                save_project(project)
            print(f"Saved to {PROJECTS_DIR}")

    def adjust_parameters(self) -> None:
        project = self._require_project()
        if project is None:
            return
        print("\n-- Adjust forecast parameters (press Enter to keep the current value) --")
        project.platform_subsidy_rate = _ask_ratio(
            f"Platform subsidy rate (current {project.platform_subsidy_rate:.1%})",
            project.platform_subsidy_rate, 0.0, 0.5,
        )
        project.price_elasticity_coefficient = _ask_float(
            "Price elasticity coefficient", project.price_elasticity_coefficient, 0.0, 5.0
        )
        project.category_influence_factor = _ask_float(
            "Overall category influence factor", project.category_influence_factor, 0.5, 1.5
        )
        if project.categories and _confirm("Adjust influence factors per category"):
            for category in project.categories:
                current = project.category_influence_factors.get(category, 1.0)
                project.category_influence_factors[category] = _ask_float(
                    f"Influence factor for {category}", current, 0.5, 1.5
                )
        self.results = None
        print("Parameters updated.")

    def _print_validation(self, errors: List[str], warnings: List[str]) -> None:
        if not errors and not warnings:
            print("Validation passed with no issues.")
        for message in errors:
            print(f"ERROR: {message}")
        for message in warnings:
            print(f"WARNING: {message}")

    def validate_current(self) -> None:
        project = self._require_project()
        if project is None:
            return
        errors, warnings = validate_project(project)
        self._print_validation(errors, warnings)

    def _run_analysis(self) -> bool:
        project = self._require_project()
        if project is None:
            return False
        errors, warnings = validate_project(project)
        self._print_validation(errors, warnings)
        prediction = predict_daily_orders(project)
        analysis = analyze_costs_and_profits(project, prediction)
        sensitivity = perform_sensitivity_analysis(project, analysis)
        self.results = {**analysis, **sensitivity}
        return True

    def run_analysis(self) -> None:
        if self._run_analysis():
            print_summary(self.results or {})

    def export_report(self) -> None:
        project = self._require_project()
        if project is None:
            return
        results = self._ensure_results()
        if results is None:
            return
        path = generate_md_report(project, results)
        print(f"Feasibility report written to {path}")
        print(f"Break-even chart written to {EVALUATION_DIR / (project.name + '_break_even_chart.png')}")


def main(argv: Optional[List[str]] = None) -> int:
    app = StoreToolCLI()
    actions = {
        "1": app.create_project,
        "2": app.load_project,
        "3": app.save_current,
        "4": app.import_csv,
        "5": app.adjust_parameters,
        "6": app.run_analysis,
        "7": app.export_report,
        "8": app.validate_current,
    }
    while True:
        current = app.project.name if app.project else "(none)"
        print(MENU.format(current=current))
        try:
            choice = input("Select an option: ").strip()
            if choice == "0":
                print("Goodbye.")
                return 0
            action = actions.get(choice)
            if action is None:
                print("Unknown option, please try again.")
                continue
            action()
        except (ValueError, OSError, KeyError) as exc:
            print(f"Error: {exc}")
        except (EOFError, KeyboardInterrupt):
            print("\nGoodbye.")
            return 0
