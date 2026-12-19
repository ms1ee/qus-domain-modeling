"""Interactive command-line interface for the store forecasting tool."""

from __future__ import annotations

from typing import Callable, Dict, Optional

from ..analysis.cost_analyzer import analyze_costs_and_profits, describe_payback, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.csv_importer import TEMPLATE_PATH, import_projects_from_csv
from ..core.project_models import Project
from ..core.project_storage import PROJECTS_DIR, list_projects, load_project, save_project
from ..core.validation import KNOWN_BUSINESS_CIRCLE_TYPES, check_benchmark, validate_project
from .report_generator import EVALUATION_DIR, generate_md_report

DEFAULT_CATEGORIES = "Rice:0.60,Snacks:0.25,Drinks:0.15"

COST_FIELDS = (
    ("ingredient_cost_ratio", "Ingredient cost ratio (0-1)"),
    ("packaging_cost_ratio", "Packaging cost ratio (0-1)"),
    ("commission_rate", "Commission rate (0-1)"),
    ("platform_fee_rate", "Platform fee rate (0-1)"),
    ("monthly_rent", "Monthly rent"),
    ("monthly_labor_cost", "Monthly labor cost"),
    ("monthly_marketing_cost", "Monthly marketing cost"),
    ("initial_investment", "Initial investment"),
    ("avg_item_price", "Average item price"),
    ("conversion_rate", "In-store conversion rate (0-1)"),
    ("daily_customers", "Daily customer flow"),
)

MENU_TEXT = """
==== Satellite Store Business Planning and Forecasting ====
 1. Create a new project
 2. Load a project
 3. Save the current project
 4. Import projects from CSV
 5. Adjust parameters
 6. Run forecast and profit analysis
 7. Export feasibility report (Markdown)
 8. List saved projects
 0. Exit
"""


class ForecastingCLI:
    """Menu-driven CLI session."""

    def __init__(self, input_func: Optional[Callable[[str], str]] = None,
                 output_func: Optional[Callable[..., None]] = None) -> None:
        self._input = input_func or input
        self._output = output_func or print
        self.project: Optional[Project] = None
        self.prediction: Optional[Dict] = None
        self.analysis: Optional[Dict] = None

    # ---- helpers -------------------------------------------------------
    def _say(self, text: str = "") -> None:
        self._output(text)

    def _ask(self, prompt: str, default=None) -> str:
        suffix = f" [{default}]" if default not in (None, "") else ""
        raw = self._input(f"{prompt}{suffix}: ").strip()
        if raw == "" and default is not None:
            return str(default)
        return raw

    def _ask_float(self, prompt: str, default=None, low: Optional[float] = None,
                   high: Optional[float] = None) -> float:
        while True:
            raw = self._ask(prompt, default)
            try:
                value = float(raw)
            except ValueError:
                self._say("Please enter a number.")
                continue
            if low is not None and value < low:
                self._say(f"Value must be at least {low:g}.")
                continue
            if high is not None and value > high:
                self._say(f"Value must be at most {high:g}.")
                continue
            return value

    def _ask_categories(self, default: str = DEFAULT_CATEGORIES) -> Dict[str, float]:
        while True:
            raw = self._ask("Category proportions (name:ratio, comma separated)", default)
            try:
                categories = {}
                for item in raw.split(","):
                    name, ratio = item.split(":")
                    categories[name.strip()] = float(ratio)
                if not categories:
                    raise ValueError("no categories")
                return categories
            except ValueError:
                self._say("Format example: Rice:0.6,Snacks:0.25,Drinks:0.15")

    def _require_project(self) -> Project:
        if self.project is None:
            raise ValueError("No active project. Create, load or import a project first.")
        return self.project

    def _print_validation(self, project: Project) -> bool:
        errors, warnings = validate_project(project)
        for message in errors:
            self._say(f"[ERROR] {message}")
        for message in warnings:
            self._say(f"[WARNING] {message}")
        return not errors

    def _analyze(self) -> Dict:
        project = self._require_project()
        self.prediction = predict_daily_orders(project)
        results = analyze_costs_and_profits(project, self.prediction)
        results.update(perform_sensitivity_analysis(project, results))
        self.analysis = results
        return results

    def _print_kpis(self, results: Dict) -> None:
        payback = float(results["payback_period_months"])
        be = float(results["break_even_daily_orders"])
        self._say("")
        self._say("---- Key performance indicators ----")
        self._say(f"Average daily orders : {results['predicted_daily_orders']:.1f} orders/day")
        self._say(f"Customer unit price  : {results['customer_unit_price']:.2f}")
        self._say(f"Gross profit margin  : {results['gross_profit_margin']:.1%}")
        self._say(f"Net profit (monthly) : {results['net_profit']:,.2f}")
        self._say(f"Payback period       : {describe_payback(payback)}")
        self._say(f"Break-even volume    : {'not reachable' if be == float('inf') else f'{be:.1f} orders/day'}")
        if self.prediction:
            self._say("")
            self._say("---- Demand fluctuation curves ----")
            for period, curve in self.prediction["demand_curves"].items():
                self._say(f"{period:<8}: expected {curve['expectedDailyOrders']:.1f} orders/day")
        self._say("")
        self._say("---- Top sensitivity factors ----")
        for factor, impact in results["sensitivity_analysis"][:3]:
            self._say(f"{factor:<26} {impact:,.2f}")
        self._say("")
        self._say("---- Suggestions ----")
        for suggestion in results["suggestions"]:
            self._say(f"- {suggestion}")

    # ---- menu actions --------------------------------------------------
    def _create_project(self) -> None:
        self._say("Enter the store information (press Enter to accept defaults).")
        name = self._ask("Store name")
        if not name:
            raise ValueError("Store name is required.")
        city = self._ask("City", "Shanghai")
        area = self._ask("Region / area", "Downtown")
        self._say("Business district types: " + ", ".join(KNOWN_BUSINESS_CIRCLE_TYPES))
        business_type = self._ask("Business district type", "commercial district")
        longitude = self._ask_float("Longitude", 121.47, -180, 180)
        latitude = self._ask_float("Latitude", 31.23, -90, 90)
        categories = self._ask_categories()
        avg_price = self._ask_float("Average item price", 35.0, 0.01)
        daily_customers = self._ask_float("Daily customer flow (passers-by)", 800.0, 0)
        conversion = self._ask_float("In-store conversion rate (0-1)", 0.25, 0, 1)
        ingredient = self._ask_float("Ingredient cost ratio (0-1)", 0.30, 0, 1)
        packaging = self._ask_float("Packaging cost ratio (0-1)", 0.04, 0, 1)
        rent = self._ask_float("Monthly rent", 30000.0, 0)
        labor = self._ask_float("Monthly labor cost", 60000.0, 0)
        marketing = self._ask_float("Monthly marketing cost", 3000.0, 0)
        commission = self._ask_float("Commission rate (0-1)", 0.05, 0, 1)
        platform = self._ask_float("Platform fee rate (0-1)", 0.06, 0, 1)
        investment = self._ask_float("Initial investment", 800000.0, 0)

        project = Project(
            name=name, city=city, area=area, business_circle_type=business_type,
            longitude=longitude, latitude=latitude, categories=categories,
            avg_item_price=avg_price, daily_customers=daily_customers,
            conversion_rate=conversion, ingredient_cost_ratio=ingredient,
            packaging_cost_ratio=packaging, monthly_rent=rent,
            monthly_labor_cost=labor, monthly_marketing_cost=marketing,
            commission_rate=commission, platform_fee_rate=platform,
            initial_investment=investment,
        )
        if not self._print_validation(project):
            self._say("Project was not created because of validation errors.")
            return
        self.project = project
        self.analysis = None
        self.prediction = None
        self._say(f"Project '{name}' created.")
        if self._ask("Save the project now? (y/n)", "y").lower().startswith("y"):
            self._say(f"Saved to {save_project(project)}")

    def _load_project(self) -> None:
        names = list_projects()
        if names:
            self._say("Saved projects: " + ", ".join(names))
        target = self._ask("Project name or file path")
        self.project = load_project(target)
        self.analysis = None
        self.prediction = None
        self._say(f"Loaded project '{self.project.name}'.")
        self._print_validation(self.project)

    def _save_project(self) -> None:
        project = self._require_project()
        path = save_project(project)
        self._say(f"Project saved to {path}")

    def _import_csv(self) -> None:
        path = self._ask("CSV file path", str(TEMPLATE_PATH))
        projects = import_projects_from_csv(path)
        if not projects:
            raise ValueError("No project rows found in the CSV file.")
        for index, project in enumerate(projects, start=1):
            self._say(
                f"{index}. {project.name} | {project.city} {project.area} | "
                f"price {project.avg_item_price:g} | customers {project.daily_customers:g} | "
                f"conversion {project.conversion_rate:g}"
            )
        choice = 1
        if len(projects) > 1:
            choice = int(self._ask_float("Select the project to activate", 1, 1, len(projects)))
        self.project = projects[choice - 1]
        self.analysis = None
        self.prediction = None
        self._say(f"Imported {len(projects)} project(s). Active project: {self.project.name}")
        self._print_validation(self.project)

    def _adjust_parameters(self) -> None:
        project = self._require_project()
        while True:
            self._say("")
            self._say("1. Platform subsidy rate")
            self._say("2. Price elasticity coefficient")
            self._say("3. Category influence factor")
            self._say("4. Category proportions")
            self._say("5. Cost and operating parameter")
            self._say("0. Back")
            choice = self._ask("Select")
            if choice == "0":
                return
            if choice == "1":
                project.subsidy_rate = self._ask_float("Platform subsidy rate (0-1)", project.subsidy_rate, 0, 1)
                message = check_benchmark("subsidy_rate", project.subsidy_rate)
            elif choice == "2":
                project.price_elasticity_coefficient = self._ask_float(
                    "Price elasticity coefficient", project.price_elasticity_coefficient, 0, 5)
                message = check_benchmark("price_elasticity_coefficient", project.price_elasticity_coefficient)
            elif choice == "3":
                project.category_influence_factor = self._ask_float(
                    "Category influence factor", project.category_influence_factor, 0, 3)
                message = None
            elif choice == "4":
                project.categories = self._ask_categories(
                    ",".join(f"{k}:{v:g}" for k, v in project.categories.items()) or DEFAULT_CATEGORIES)
                message = None
            elif choice == "5":
                for index, (attribute, label) in enumerate(COST_FIELDS, start=1):
                    self._say(f"{index}. {label}")
                idx = int(self._ask_float("Select parameter", 1, 1, len(COST_FIELDS)))
                attribute, label = COST_FIELDS[idx - 1]
                current = float(getattr(project, attribute))
                value = self._ask_float(label, current, 0)
                setattr(project, attribute, value)
                message = check_benchmark(attribute, value)
            else:
                self._say("Invalid choice.")
                continue
            if message:
                self._say(f"[WARNING] {message}")
            project.touch()
            self.analysis = None
            self.prediction = None

    def _run_analysis(self) -> None:
        results = self._analyze()
        self._print_kpis(results)

    def _export_report(self) -> None:
        project = self._require_project()
        results = self.analysis if self.analysis is not None else self._analyze()
        path = generate_md_report(project, results)
        self._say(f"Feasibility report written to {path}")
        self._say(f"Break-even chart written to {EVALUATION_DIR / (project.name + '_break_even_chart.png')}")

    def _list_projects(self) -> None:
        names = list_projects()
        if not names:
            self._say(f"No saved projects in {PROJECTS_DIR}")
        for name in names:
            self._say(f"- {name}")

    # ---- main loop -----------------------------------------------------
    def run(self) -> None:
        handlers: Dict[str, Callable[[], None]] = {
            "1": self._create_project,
            "2": self._load_project,
            "3": self._save_project,
            "4": self._import_csv,
            "5": self._adjust_parameters,
            "6": self._run_analysis,
            "7": self._export_report,
            "8": self._list_projects,
        }
        while True:
            self._say(MENU_TEXT)
            try:
                choice = self._ask("Select an option")
                if choice == "0":
                    break
                handler = handlers.get(choice)
                if handler is None:
                    self._say("Invalid option, please try again.")
                    continue
                handler()
            except (ValueError, FileNotFoundError, KeyError, OSError) as exc:
                self._say(f"Error: {exc}")
            except (EOFError, KeyboardInterrupt):
                break
        self._say("Goodbye.")


def main(argv=None) -> int:
    """Start the interactive command-line session."""
    ForecastingCLI().run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
