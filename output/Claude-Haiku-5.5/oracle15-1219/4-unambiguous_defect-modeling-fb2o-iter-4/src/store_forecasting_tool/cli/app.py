"""Interactive command-line interface for the store forecasting tool."""

from __future__ import annotations

from pathlib import Path

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..config import TEMPLATE_CSV_PATH
from ..core.data_importer import import_projects_from_csv
from ..core.project_models import (
    FORECAST_FIELDS,
    NUMERIC_FIELDS,
    TEXT_FIELDS,
    Project,
    parse_category_text,
)
from ..core.project_storage import list_project_files, load_project, save_project
from ..core.validation import NUMERIC_RANGES
from .report_generator import generate_md_report


# ----- input helpers ---------------------------------------------------------
def ask(prompt: str, default=None) -> str:
    suffix = f" [{default}]" if default is not None and default != "" else ""
    raw = input(f"{prompt}{suffix}: ").strip()
    if raw == "" and default is not None:
        return str(default)
    return raw


def ask_number(prompt: str, default=None, low=None, high=None) -> float:
    while True:
        raw = ask(prompt, default)
        try:
            value = float(raw)
        except ValueError:
            print("  Please enter a number.")
            continue
        if low is not None and value < low:
            print(f"  Value must be at least {low:g}.")
            continue
        if high is not None and value > high:
            print(f"  Value must be at most {high:g}.")
            continue
        return value


def ask_int(prompt: str, default: int, low: int, high: int) -> int:
    while True:
        raw = ask(prompt, default)
        try:
            value = int(raw)
        except ValueError:
            print("  Please enter a whole number.")
            continue
        if low <= value <= high:
            return value
        print(f"  Enter a number between {low} and {high}.")


def ask_yes_no(prompt: str, default: bool = False) -> bool:
    default_text = "Y/n" if default else "y/N"
    while True:
        raw = input(f"{prompt} [{default_text}]: ").strip().lower()
        if raw == "":
            return default
        if raw in ("y", "yes"):
            return True
        if raw in ("n", "no"):
            return False
        print("  Please answer y or n.")


def _format_months(value: float) -> str:
    if value == float("inf"):
        return "Not paid back"
    return f"{value:.1f} months"


def _format_orders(value: float) -> str:
    if value == float("inf"):
        return "Not reachable"
    return f"{value:.1f} orders/day"


# ----- application -------------------------------------------------------------
class App:
    """Menu-driven application holding the currently loaded project."""

    def __init__(self) -> None:
        self.project: Project | None = None
        self.last_results: dict | None = None

    # helpers
    def _require_project(self) -> Project:
        if self.project is None:
            raise ValueError("no project loaded; create, load or import a project first")
        return self.project

    def _compute(self, project: Project) -> tuple[dict, dict]:
        prediction = predict_daily_orders(project)
        results = analyze_costs_and_profits(project, prediction)
        return results, prediction

    def _full_results(self, project: Project) -> tuple[dict, dict]:
        results, prediction = self._compute(project)
        results.update(perform_sensitivity_analysis(project, results))
        return results, prediction

    def _print_warnings(self, project: Project) -> None:
        warnings = project.input_warnings()
        if warnings:
            print("Consistency and benchmark prompts:")
            for text in warnings:
                print(f"  ! {text}")
        else:
            print("No consistency or benchmark warnings.")

    def _print_kpis(self, project: Project, results: dict, prediction: dict) -> None:
        print(f"\n=== Key performance indicators: {project.name} ===")
        print(f"Average daily orders : {results['predicted_daily_orders']:.1f}")
        print(f"Customer unit price  : {results['customer_unit_price']:.2f}")
        print(f"Gross profit margin  : {results['gross_profit_margin']:.1%}")
        print(f"Monthly net profit   : {results['net_profit']:,.2f}")
        print(f"Payback period       : {_format_months(results['payback_period_months'])}")
        print(f"Break-even volume    : {_format_orders(results['break_even_daily_orders'])}")
        print(f"Margin of safety     : {results['margin_of_safety']:.1%}")
        levels = prediction["period_levels"]
        print(f"Period indices       : weekday {levels['weekday']:.2f}, "
              f"weekend {levels['weekend']:.2f}, holiday {levels['holiday']:.2f}")

    # menu actions
    def create_project(self) -> None:
        print("\n--- Create a new project (defaults in brackets) ---")
        name = ask("Store name", "Demo Store")
        city = ask("City", "Shanghai")
        area = ask("Region / area", "Pudong")
        business_type = ask(
            "Business district type (commercial, mall, tourist, office, school, "
            "transport hub, community, residential)",
            "commercial",
        )
        longitude = ask_number("Longitude", 121.5, -180, 180)
        latitude = ask_number("Latitude", 31.2, -90, 90)
        while True:
            try:
                categories = parse_category_text(
                    ask("Category proportions name:ratio,...", "Main dishes:0.5,Drinks:0.3,Snacks:0.2")
                )
                break
            except ValueError as exc:
                print(f"  {exc}")
        avg_price = ask_number("Average item price", 35, 0.01, 10000)
        daily_customers = ask_number("Daily customer flow (exposure)", 400, 0, 1_000_000)
        conversion = ask_number("Conversion rate (0-1)", 0.3, 0, 1)
        ingredient = ask_number("Ingredient cost ratio (0-1)", 0.3, 0, 1)
        packaging = ask_number("Packaging cost ratio (0-1)", 0.04, 0, 1)
        rent = ask_number("Monthly rent", 30000, 0)
        labor = ask_number("Monthly labor cost", 45000, 0)
        marketing = ask_number("Monthly marketing cost", 5000, 0)
        commission = ask_number("Commission rate (0-1)", 0.10, 0, 1)
        platform_fee = ask_number("Platform fee rate (0-1)", 0.05, 0, 1)
        investment = ask_number("Initial investment", 600000, 0)

        try:
            project = Project(
                name=name,
                city=city,
                area=area,
                business_circle_type=business_type,
                longitude=longitude,
                latitude=latitude,
                categories=categories,
                avg_item_price=avg_price,
                daily_customers=daily_customers,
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
        except ValueError as exc:
            print(f"Invalid input: {exc}")
            return

        self._print_warnings(project)
        if project.input_warnings() and not ask_yes_no("Keep these inputs despite the warnings?", True):
            print("Project discarded.")
            return
        self.project = project
        self.last_results = None
        print(f"Project '{project.name}' created.")
        if ask_yes_no("Save the project now?", True):
            path = save_project(project)
            print(f"Saved to {path}")

    def load_project_file(self) -> None:
        files = list_project_files()
        if not files:
            print("No saved projects found.")
            return
        for index, path in enumerate(files, start=1):
            print(f"  {index}. {path.stem}")
        choice = ask_int("Select project number", 1, 1, len(files))
        self.project = load_project(files[choice - 1])
        self.last_results = None
        print(f"Loaded '{self.project.name}'.")

    def save_current_project(self) -> None:
        project = self._require_project()
        path = save_project(project)
        print(f"Saved '{project.name}' to {path}")

    def import_csv(self) -> None:
        path_text = ask("CSV file path", str(TEMPLATE_CSV_PATH))
        projects, errors = import_projects_from_csv(Path(path_text))
        for error in errors:
            print(f"  skipped: {error}")
        if not projects:
            print("No valid rows imported.")
            return
        for project in projects:
            save_project(project)
            results, _ = self._compute(project)
            print(f"Imported '{project.name}': orders/day {results['predicted_daily_orders']:.1f}, "
                  f"gross margin {results['gross_profit_margin']:.1%}, "
                  f"net profit {results['net_profit']:,.2f}/month")
        self.project = projects[0]
        self.last_results = None
        print(f"{len(projects)} project(s) imported and saved. Active project: '{self.project.name}'.")

    def show_project(self) -> None:
        project = self._require_project()
        print(f"\n=== Project: {project.name} ===")
        for field in TEXT_FIELDS + NUMERIC_FIELDS + FORECAST_FIELDS:
            print(f"  {field:<26}: {getattr(project, field)}")
        print("  categories:")
        for name, ratio in project.categories.items():
            print(f"    {name}: {ratio:.1%}")

    def _choose_field(self, fields: tuple[str, ...]) -> str | None:
        project = self._require_project()
        for index, field in enumerate(fields, start=1):
            print(f"  {index}. {field} (current: {getattr(project, field)})")
        choice = ask_int("Select field number (0 to cancel)", 0, 0, len(fields))
        return None if choice == 0 else fields[choice - 1]

    def _set_field(self, field: str) -> None:
        project = self._require_project()
        if field in TEXT_FIELDS:
            value = ask(f"New value for {field}", getattr(project, field))
        else:
            low, high = NUMERIC_RANGES[field]
            value = ask_number(f"New value for {field} ({low:g} to {high:g})",
                               getattr(project, field), low, high)
        project.update_field(field, value)
        self.last_results = None
        print(f"Updated {field}.")
        self._print_warnings(project)

    def edit_field(self) -> None:
        field = self._choose_field(TEXT_FIELDS + NUMERIC_FIELDS)
        if field is not None:
            self._set_field(field)

    def adjust_forecast_parameters(self) -> None:
        print("Forecast parameters (platform subsidy, price elasticity, category influence):")
        field = self._choose_field(FORECAST_FIELDS)
        if field is not None:
            self._set_field(field)

    def adjust_categories(self) -> None:
        project = self._require_project()
        current = ",".join(f"{name}:{ratio:g}" for name, ratio in project.categories.items())
        while True:
            try:
                categories = parse_category_text(ask("Category proportions name:ratio,...", current))
                project.update_field("categories", categories)
                break
            except ValueError as exc:
                print(f"  {exc}")
        self.last_results = None
        print("Category structure updated.")
        self._print_warnings(project)

    def run_analysis(self) -> None:
        project = self._require_project()
        results, prediction = self._full_results(project)
        self.last_results = results
        self._print_kpis(project, results, prediction)
        print("\nSensitivity ranking (profit swing % for a 10% change):")
        for factor, impact in results["sensitivity_analysis"][:8]:
            print(f"  {factor:<26} {impact:+.2f}%")
        print("\nImprovement suggestions:")
        for index, text in enumerate(results["suggestions"], start=1):
            print(f"  {index}. {text}")

    def export_report(self) -> None:
        project = self._require_project()
        results, _ = self._full_results(project)
        self.last_results = results
        path = generate_md_report(project, results)
        print(f"Feasibility report written to {path}")

    # main loop
    def run(self) -> None:
        actions = {
            "1": ("Create new project", self.create_project),
            "2": ("Load project", self.load_project_file),
            "3": ("Save current project", self.save_current_project),
            "4": ("Import projects from CSV (template)", self.import_csv),
            "5": ("Show current project", self.show_project),
            "6": ("Edit project field", self.edit_field),
            "7": ("Adjust forecast parameters", self.adjust_forecast_parameters),
            "8": ("Adjust category structure", self.adjust_categories),
            "9": ("Run forecast and cost analysis", self.run_analysis),
            "10": ("Export feasibility report (Markdown)", self.export_report),
            "0": ("Exit", None),
        }
        try:
            while True:
                loaded = self.project.name if self.project else "none"
                print(f"\n==== Satellite Store Business Planning and Forecasting System ====")
                print(f"Active project: {loaded}")
                for key, (label, _) in actions.items():
                    print(f"  {key:>2}. {label}")
                choice = input("Select an option: ").strip()
                if choice == "0":
                    print("Goodbye.")
                    return
                entry = actions.get(choice)
                if entry is None:
                    print("Unknown option.")
                    continue
                try:
                    entry[1]()
                except (ValueError, KeyError, OSError) as exc:
                    print(f"Error: {exc}")
        except (EOFError, KeyboardInterrupt):
            print("\nGoodbye.")


def main() -> None:
    print("Satellite Store Business Planning and Forecasting System")
    App().run()
