"""Interactive command-line interface."""

from __future__ import annotations

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..config import TEMPLATE_PATH
from ..core.csv_importer import import_projects_from_csv
from ..core.project_models import SETTABLE_FIELDS, Project, parse_category_text
from ..core.project_store import (
    create_project,
    list_projects,
    load_project,
    project_file_path,
    save_project,
)
from ..core.validation import RULES
from .report_generator import generate_md_report

MENU = (
    ("1", "Create new project"),
    ("2", "Load project"),
    ("3", "Save current project"),
    ("4", "Bulk import projects from CSV"),
    ("5", "Adjust parameters"),
    ("6", "Run order forecast and cost analysis"),
    ("7", "Export feasibility report (Markdown)"),
    ("8", "List saved projects"),
    ("9", "Show CSV import template path"),
    ("0", "Exit"),
)

TEXT_PROMPTS = (
    ("city", "City"),
    ("area", "Region"),
    ("business_circle_type",
     "Business district type (commercial/office/residential/university/tourist/transport hub)"),
)

NUMBER_PROMPTS = (
    ("longitude", "Longitude"),
    ("latitude", "Latitude"),
    ("avg_item_price", "Average item price (CNY)"),
    ("daily_customers", "Daily customers (passing traffic)"),
    ("conversion_rate", "In-store conversion rate (0-1)"),
    ("ingredient_cost_ratio", "Ingredient cost ratio (0-1)"),
    ("packaging_cost_ratio", "Packaging cost ratio (0-1)"),
    ("monthly_rent", "Monthly rent (CNY)"),
    ("monthly_labor_cost", "Monthly labor cost (CNY)"),
    ("monthly_marketing_cost", "Monthly marketing cost (CNY)"),
    ("commission_rate", "Delivery commission rate (0-1)"),
    ("platform_fee_rate", "Platform fee rate (0-1)"),
    ("initial_investment", "Initial investment (CNY)"),
)


class ForecastingCLI:
    def __init__(self) -> None:
        self.project: Project | None = None
        self.results: dict | None = None

    # ----------------------------------------------------------- input helpers
    @staticmethod
    def _ask_text(label: str, default: str = "", required: bool = False) -> str:
        while True:
            suffix = f" [{default}]" if default else ""
            raw = input(f"{label}{suffix}: ").strip()
            if not raw:
                raw = default
            if raw or not required:
                return raw
            print("This field is required.")

    @staticmethod
    def _ask_number(label: str, key: str | None = None, default: float | None = None) -> float:
        rule = RULES.get(key) if key else None
        while True:
            suffix = f" [{default:g}]" if default is not None else ""
            raw = input(f"{label}{suffix}: ").strip()
            if raw == "" and default is not None:
                return float(default)
            try:
                value = float(raw)
            except ValueError:
                print("Please enter a valid number.")
                continue
            if rule and not (rule.minRange <= value <= rule.maxRange):
                print(f"Value must be within [{rule.minRange:g}, {rule.maxRange:g}].")
                continue
            return value

    # ----------------------------------------------------------------- display
    def _print_project_status(self) -> None:
        if self.project is None:
            print("No project is currently loaded.")
        else:
            print(f"Current project: {self.project.name} ({self.project.city})")

    def _print_warnings(self, project: Project) -> None:
        warnings = project.get_warnings()
        if warnings:
            print("\nConsistency prompts and benchmark notes:")
            for message in warnings:
                print(f"  - {message}")

    # -------------------------------------------------------------- actions
    def _create_project(self) -> None:
        name = self._ask_text("Project (store) name", required=True)
        values: dict[str, object] = {"name": name}
        for key, label in TEXT_PROMPTS:
            values[key] = self._ask_text(label, required=(key == "city"))
        for key, label in NUMBER_PROMPTS:
            values[key] = self._ask_number(label, key=key, default=0.0)
        while True:
            raw = self._ask_text("Category composition (e.g. rice:0.5,noodles:0.3,drinks:0.2)")
            try:
                categories = parse_category_text(raw)
                break
            except ValueError as exc:
                print(f"Invalid categories: {exc}")
        try:
            project = Project(categories=categories, **values)  # type: ignore[arg-type]
        except ValueError as exc:
            print(f"Project rejected: {exc}")
            return
        self.project = project
        self.results = None
        self._print_warnings(project)
        if project_file_path(name).exists():
            answer = self._ask_text("A project with this name exists. Overwrite? (y/N)", default="n")
            if answer.lower() != "y":
                print("Project created in memory but not saved.")
                return
            create_project(project, overwrite=True)
        else:
            create_project(project)
        print(f"Project saved to {project.file_path}")

    def _load_project(self) -> None:
        names = list_projects()
        if not names:
            print("No saved projects found.")
            return
        for idx, name in enumerate(names, start=1):
            print(f"  {idx}. {name}")
        choice = self._ask_text("Enter project number or name", required=True)
        target = names[int(choice) - 1] if choice.isdigit() and 0 < int(choice) <= len(names) else choice
        try:
            self.project = load_project(target)
        except (FileNotFoundError, ValueError) as exc:
            print(f"Load failed: {exc}")
            return
        self.results = None
        print(f"Loaded project '{self.project.name}'.")
        self._print_warnings(self.project)

    def _save_project(self) -> None:
        if self.project is None:
            print("No project to save.")
            return
        path = save_project(self.project)
        print(f"Saved to {path}")

    def _import_csv(self) -> None:
        path = self._ask_text("CSV file path", default=str(TEMPLATE_PATH), required=True)
        job = import_projects_from_csv(path, TEMPLATE_PATH)
        print(f"Import status: {job.status}; projects read: {len(job.projects)}")
        for warning in job.warnings:
            print(f"  warning: {warning}")
        for error in job.errors:
            print(f"  error: {error}")
        if not job.projects:
            return
        for project in job.projects:
            save_project(project)
        self.project = job.projects[0]
        self.results = None
        print(f"Saved {len(job.projects)} project(s). Current project: {self.project.name}")

    def _adjust_parameters(self) -> None:
        if self.project is None:
            print("Load or create a project first.")
            return
        print("Adjustable parameters:")
        fields = sorted(SETTABLE_FIELDS)
        for idx, field_name in enumerate(fields, start=1):
            print(f"  {idx}. {field_name} = {getattr(self.project, field_name)}")
        print(f"  {len(fields) + 1}. Category proportions")
        print(f"  {len(fields) + 2}. Category influence factor")
        choice = self._ask_text("Select parameter number", required=True)
        if not choice.isdigit():
            print("Invalid selection.")
            return
        index = int(choice)
        try:
            if 1 <= index <= len(fields):
                field_name = fields[index - 1]
                value = self._ask_number(f"New value for {field_name}", key=field_name)
                self.project.set_parameter(field_name, value)
            elif index == len(fields) + 1:
                raw = self._ask_text("New category composition (e.g. rice:0.6,noodles:0.4)", required=True)
                self.project.set_categories(parse_category_text(raw))
            elif index == len(fields) + 2:
                category = self._ask_text("Category name", required=True)
                factor = self._ask_number(f"Influence factor for {category}", key="category_influence",
                                          default=1.0)
                self.project.set_category_influence(category, factor)
            else:
                print("Invalid selection.")
                return
        except (KeyError, ValueError) as exc:
            print(f"Update rejected: {exc}")
            return
        self.results = None
        print("Parameter updated.")
        self._print_warnings(self.project)

    def _run_analysis(self) -> dict | None:
        if self.project is None:
            print("Load or create a project first.")
            return None
        prediction = predict_daily_orders(self.project)
        analysis = analyze_costs_and_profits(self.project, prediction)
        sensitivity = perform_sensitivity_analysis(self.project, analysis)
        merged = {**analysis, **sensitivity}
        self.results = merged

        print("\n=== Key performance indicators ===")
        print(f"Average daily orders : {merged['predicted_daily_orders']:.1f}")
        print(f"Customer unit price  : {merged['avg_item_price']:.2f}")
        print(f"Gross profit margin  : {merged['gross_profit_margin']:.2%}")
        print(f"Monthly net profit   : {merged['net_profit']:,.2f}")
        payback = merged["payback_period_months"]
        payback_text = "Never" if payback == float("inf") else f"{payback:.1f} months"
        print(f"Payback period       : {payback_text}")
        be = merged["break_even_orders_per_day"]
        be_text = "N/A" if be == float("inf") else f"{be:.1f} orders/day"
        print(f"Break-even volume    : {be_text}")
        print("\nSensitivity ranking (net profit change per 10% move):")
        for rank, (name, score) in enumerate(merged["sensitivity_analysis"], start=1):
            print(f"  {rank}. {name}: {score:,.2f}")
        print("\nImprovement suggestions:")
        for idx, text in enumerate(merged["suggestions"], start=1):
            print(f"  {idx}. {text}")
        return merged

    def _export_report(self) -> None:
        if self.project is None:
            print("Load or create a project first.")
            return
        results = self.results or self._run_analysis()
        if results is None:
            return
        path = generate_md_report(self.project, results)
        print(f"Feasibility report written to {path}")

    def _list_projects(self) -> None:
        names = list_projects()
        if not names:
            print("No saved projects found.")
        for name in names:
            print(f"  - {name}")

    def _show_template(self) -> None:
        print(f"CSV import template: {TEMPLATE_PATH}")

    # ----------------------------------------------------------------- loop
    def run(self) -> None:
        actions = {
            "1": self._create_project,
            "2": self._load_project,
            "3": self._save_project,
            "4": self._import_csv,
            "5": self._adjust_parameters,
            "6": self._run_analysis,
            "7": self._export_report,
            "8": self._list_projects,
            "9": self._show_template,
        }
        print("Satellite Store Business Planning and Forecasting System")
        while True:
            print()
            self._print_project_status()
            for key, label in MENU:
                print(f"  {key}. {label}")
            choice = input("Select an option: ").strip()
            if choice == "0":
                print("Goodbye.")
                return
            action = actions.get(choice)
            if action is None:
                print("Unknown option.")
                continue
            action()


def main() -> None:
    try:
        ForecastingCLI().run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting.")
