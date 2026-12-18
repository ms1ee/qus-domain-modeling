"""Interactive command-line interface for the store planning and forecasting tool."""

from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.csv_importer import TEMPLATE_PATH, import_csv, parse_categories
from ..core.project_io import list_projects, load_project, save_project
from ..core.project_models import Project
from ..core.validation import NUMERIC_FIELD_RANGES, validate_field, validate_project
from .report_generator import generate_md_report

MENU_TEXT = """
1. Create new project
2. Load project
3. Save current project
4. Edit parameters
5. Import projects from CSV
6. Run forecast and cost analysis
7. Export feasibility report (Markdown)
8. Show current project
0. Exit
"""

PROMPTED_NUMERIC_FIELDS = (
    ("avg_item_price", "Average item price (CNY)", 35.0),
    ("daily_customers", "Daily customer flow (exposure base)", 600.0),
    ("conversion_rate", "In-store conversion rate (0-1)", 0.35),
    ("ingredient_cost_ratio", "Ingredient cost ratio (0-1)", 0.30),
    ("packaging_cost_ratio", "Packaging cost ratio (0-1)", 0.05),
    ("monthly_rent", "Monthly rent (CNY)", 30000.0),
    ("monthly_labor_cost", "Monthly labor cost (CNY)", 60000.0),
    ("monthly_marketing_cost", "Monthly marketing cost (CNY)", 8000.0),
    ("commission_rate", "Platform commission rate (0-1)", 0.18),
    ("platform_fee_rate", "Payment platform fee rate (0-1)", 0.006),
    ("initial_investment", "Initial investment (CNY)", 600000.0),
)

BUSINESS_TYPE_HINT = (
    "Business district type (commercial_core, transport_hub, university, office, "
    "tourist, community, residential, suburban)"
)


class ConsoleApp:
    """Menu-driven application state machine."""

    def __init__(
        self,
        input_func: Callable[[str], str] = input,
        output_func: Callable[..., None] = print,
    ) -> None:
        self._input = input_func
        self._output = output_func
        self.project: Optional[Project] = None
        self.results: Optional[Dict[str, Any]] = None
        self.prediction: Optional[Dict[str, Any]] = None

    # ------------------------------------------------------------------ helpers
    def say(self, message: str = "") -> None:
        self._output(message)

    def ask_text(self, prompt: str) -> str:
        return self._input(prompt)

    def ask_value(
        self,
        label: str,
        cast: Callable[[str], Any] = str,
        default: Any = None,
        field: Optional[str] = None,
    ) -> Any:
        """Prompt until a valid value is entered."""
        while True:
            hint = f" [{default}]" if default is not None else ""
            raw = self._input(f"{label}{hint}: ").strip()
            if raw == "" and default is not None:
                raw = str(default)
            if raw == "":
                self.say("A value is required.")
                continue
            try:
                value = cast(raw)
            except ValueError:
                self.say(f"Invalid input '{raw}'.")
                continue
            if field is not None:
                problem = validate_field(field, value)
                if problem:
                    self.say(f"  {problem}")
                    continue
            return value

    def confirm(self, prompt: str) -> bool:
        answer = self._input(f"{prompt} [y/N]: ").strip().lower()
        return answer in ("y", "yes")

    def show_messages(self, errors: List[str], warnings: List[str]) -> None:
        for error in errors:
            self.say(f"ERROR: {error}")
        for warning in warnings:
            self.say(f"WARNING: {warning}")

    def _require_project(self) -> Project:
        if self.project is None:
            raise ValueError("no project loaded; create or load a project first")
        return self.project

    def _set_project(self, project: Project) -> None:
        self.project = project
        self.results = None
        self.prediction = None

    # ------------------------------------------------------------------ main loop
    def run(self) -> None:
        self.say("=== Satellite Store Business Planning and Forecasting System ===")
        actions: Dict[str, Callable[[], None]] = {
            "1": self.create_project,
            "2": self.load_project_menu,
            "3": self.save_current_project,
            "4": self.edit_parameters,
            "5": self.import_csv_menu,
            "6": self.run_forecast_and_analysis,
            "7": self.export_report,
            "8": self.show_project,
        }
        while True:
            self.say(MENU_TEXT)
            try:
                choice = self._input("Select an option: ").strip()
            except EOFError:
                self.say()
                break
            if choice == "0":
                self.say("Goodbye.")
                break
            action = actions.get(choice)
            if action is None:
                self.say("Unknown option.")
                continue
            try:
                action()
            except EOFError:
                self.say("Input closed.")
                break
            except (ValueError, KeyError, OSError) as exc:
                self.say(f"Error: {exc}")

    # ------------------------------------------------------------------ actions
    def _ask_categories(self) -> Dict[str, float]:
        while True:
            raw = self.ask_value("Category proportions (e.g. Rice:0.5;Noodles:0.3;Drinks:0.2)")
            try:
                categories = parse_categories(raw)
            except ValueError as exc:
                self.say(f"  {exc}")
                continue
            if not categories:
                self.say("  At least one category is required.")
                continue
            return categories

    def create_project(self) -> None:
        self.say("Enter the store information:")
        name = self.ask_value("Store name")
        city = self.ask_value("City")
        area = self.ask_value("Region (area)")
        circle_type = self.ask_value(BUSINESS_TYPE_HINT)
        longitude = self.ask_value("Longitude", cast=float, field="longitude")
        latitude = self.ask_value("Latitude", cast=float, field="latitude")
        categories = self._ask_categories()

        values: Dict[str, float] = {}
        for field, label, default in PROMPTED_NUMERIC_FIELDS:
            values[field] = self.ask_value(label, cast=float, default=default, field=field)

        project = Project(
            name=name,
            city=city,
            area=area,
            business_circle_type=circle_type,
            longitude=longitude,
            latitude=latitude,
            categories=categories,
            **values,
        )
        errors, warnings = validate_project(project)
        self.show_messages(errors, warnings)
        if errors:
            self.say("Project not created; please correct the inputs and try again.")
            return
        self._set_project(project)
        self.say(f"Project '{name}' created.")
        if self.confirm("Save the project now?"):
            self.save_current_project()

    def load_project_menu(self) -> None:
        files = list_projects()
        if files:
            self.say("Saved projects:")
            for index, path in enumerate(files, start=1):
                self.say(f"  {index}. {path.name}")
        else:
            self.say("No saved projects found.")
        raw = self.ask_value("Enter a project number or file path")
        if raw.isdigit() and files and 1 <= int(raw) <= len(files):
            target = files[int(raw) - 1]
        else:
            target = raw
        project = load_project(target)
        self._set_project(project)
        self.say(f"Loaded project '{project.name}' from {project.file_path}.")
        errors, warnings = validate_project(project)
        self.show_messages(errors, warnings)

    def save_current_project(self) -> None:
        project = self._require_project()
        path = save_project(project)
        self.say(f"Project saved to {path}")

    def edit_parameters(self) -> None:
        project = self._require_project()
        self.say("Edit parameters:")
        self.say(f"  1. Platform subsidy rate (current {project.subsidy_rate:.1%})")
        self.say(f"  2. Price elasticity coefficient (current {project.price_elasticity:.2f})")
        self.say("  3. Category influence factor")
        self.say("  4. Other numeric parameter")
        self.say("  0. Back")
        choice = self._input("Select: ").strip()

        if choice == "0":
            return
        if choice == "1":
            project.subsidy_rate = self.ask_value(
                "Platform subsidy rate (0-0.5)", cast=float,
                default=project.subsidy_rate, field="subsidy_rate",
            )
        elif choice == "2":
            project.price_elasticity = self.ask_value(
                "Price elasticity coefficient (0-5)", cast=float,
                default=project.price_elasticity, field="price_elasticity",
            )
        elif choice == "3":
            names = list(project.categories.keys())
            for index, name in enumerate(names, start=1):
                self.say(f"  {index}. {name} (current {project.category_influence.get(name, 1.0):.2f})")
            selection = self.ask_value("Category number or name")
            if selection.isdigit() and 1 <= int(selection) <= len(names):
                category = names[int(selection) - 1]
            elif selection in project.categories:
                category = selection
            else:
                raise ValueError(f"unknown category '{selection}'")
            factor = self.ask_value(
                f"Influence factor for '{category}' (0-3)", cast=float,
                default=project.category_influence.get(category, 1.0), field="category_influence",
            )
            project.set_category_influence(category, factor)
        elif choice == "4":
            editable = {field: label for field, label, _ in PROMPTED_NUMERIC_FIELDS}
            for field, label in editable.items():
                self.say(f"  {field}: {label} (current {getattr(project, field):g})")
            field = self.ask_value("Parameter name")
            if field not in editable:
                raise ValueError(f"'{field}' is not an editable parameter")
            value = self.ask_value(
                editable[field], cast=float, default=getattr(project, field), field=field,
            )
            setattr(project, field, value)
        else:
            self.say("Unknown option.")
            return

        project.touch()
        self.results = None
        self.prediction = None
        errors, warnings = validate_project(project)
        self.show_messages(errors, warnings)
        self.say("Parameters updated.")

    def import_csv_menu(self) -> None:
        raw = self.ask_text(f"CSV file path [{TEMPLATE_PATH}]: ").strip() or str(TEMPLATE_PATH)
        result = import_csv(raw)
        for error in result["errors"]:
            self.say(f"  skipped - {error}")
        for warning in result["warnings"]:
            self.say(f"  warning - {warning}")
        projects: List[Project] = result["projects"]
        record = result["import_record"]
        self.say(f"Imported {record['importedRowCount']} project(s) from {record['sourceFile']}.")
        if not projects:
            return
        for index, project in enumerate(projects, start=1):
            self.say(f"  {index}. {project.name} ({project.city})")
        if self.confirm("Save all imported projects to the projects directory?"):
            for project in projects:
                self.say(f"  saved: {save_project(project)}")
        choice = self.ask_text("Open which project number? (Enter to skip): ").strip()
        if choice.isdigit() and 1 <= int(choice) <= len(projects):
            self._set_project(projects[int(choice) - 1])
            self.say(f"Opened project '{self.project.name}'.")

    def _run_analysis(self) -> Dict[str, Any]:
        project = self._require_project()
        errors, warnings = validate_project(project)
        self.show_messages(errors, warnings)
        if errors:
            raise ValueError("fix the errors above before running the analysis")
        prediction = predict_daily_orders(project)
        analysis = analyze_costs_and_profits(project, prediction)
        analysis.update(perform_sensitivity_analysis(project, analysis))
        self.prediction = prediction
        self.results = analysis
        return analysis

    def run_forecast_and_analysis(self) -> None:
        results = self._run_analysis()
        prediction = self.prediction or {}

        self.say("")
        self.say("Order volume forecast (conversion chain):")
        for stage in prediction.get("conversion_stages", []):
            self.say(f"  {stage['stageName']:<20} {stage['conversionRate']:.4f}  ({stage['basis']})")
        self.say("")
        self.say("Volume curves (orders/day):")
        for curve in prediction.get("volume_curves", []):
            labels = curve.get("labels", [])
            pairs = ", ".join(f"{lab}={val:.1f}" for lab, val in zip(labels, curve["values"]))
            self.say(f"  {curve['periodType']:<8} {pairs}")
        self.say("")
        self._print_kpis(results)
        self.say("")
        self.say("Sensitivity ranking (net profit impact per 10% change):")
        for rank, (name, value) in enumerate(results["sensitivity_analysis"][:8], start=1):
            self.say(f"  {rank}. {name:<24} {value:,.2f} CNY/month")
        self.say("")
        self.say("Suggestions:")
        for suggestion in results["suggestions"]:
            self.say(f"  - {suggestion}")

    def _print_kpis(self, results: Dict[str, Any]) -> None:
        payback = results["payback_period_months"]
        payback_text = "not recoverable under current assumptions" if payback < 0 else f"{payback:.1f} months"
        break_even = results["break_even_daily_orders"]
        break_even_text = f"{break_even:.1f} orders/day" if break_even > 0 else "not reachable"
        self.say("Key performance indicators:")
        self.say(f"  Average daily orders : {results['predicted_daily_orders']:.1f} orders/day")
        self.say(f"  Customer unit price  : {results['avg_item_price']:.2f} CNY")
        self.say(f"  Gross profit margin  : {results['gross_profit_margin']:.1%}")
        self.say(f"  Monthly net profit   : {results['net_profit']:,.2f} CNY")
        self.say(f"  Payback period       : {payback_text}")
        self.say(f"  Break-even volume    : {break_even_text}")

    def export_report(self) -> None:
        project = self._require_project()
        results = self.results if self.results is not None else self._run_analysis()
        path = generate_md_report(project, results)
        self.say(f"Feasibility report written to {path}")

    def show_project(self) -> None:
        project = self._require_project()
        self.say(f"Project: {project.name}")
        self.say(f"  City / region        : {project.city} / {project.area}")
        self.say(f"  District type        : {project.business_circle_type}")
        self.say(f"  Coordinates (lon,lat): {project.longitude}, {project.latitude}")
        self.say(f"  Categories           : {project.categories}")
        self.say(f"  Category influence   : {project.category_influence}")
        self.say(f"  Subsidy / elasticity : {project.subsidy_rate:.1%} / {project.price_elasticity:.2f}")
        for field in NUMERIC_FIELD_RANGES:
            if field in ("category_influence", "subsidy_rate", "price_elasticity", "longitude", "latitude"):
                continue
            if hasattr(project, field):
                self.say(f"  {field:<22}: {getattr(project, field):g}")
        self.say(f"  File                 : {project.file_path or 'not saved'}")


def main() -> None:
    """Start the interactive console application."""
    ConsoleApp().run()
