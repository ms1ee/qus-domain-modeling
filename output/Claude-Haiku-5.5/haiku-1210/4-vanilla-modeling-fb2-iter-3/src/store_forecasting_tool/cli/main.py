"""Interactive command-line interface."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.csv_import import TEMPLATE_PATH, import_csv
from ..core.project_models import PROJECTS_DIR, Project, list_saved_projects
from ..core.validation import KNOWN_BUSINESS_CIRCLE_TYPES, validate_project
from .report_generator import EVALUATION_DIR, generate_md_report

MENU = """
==== Satellite Store Business Planning and Forecasting System ====
 1. Create a new project
 2. Load a project (JSON)
 3. Import projects from CSV
 4. Adjust forecast parameters (subsidy, elasticity, category influence)
 5. Run forecast and cost analysis
 6. Export feasibility report (Markdown)
 7. Save current project
 8. List saved projects
 0. Exit
"""

# (attribute, label, default, min, max, is_ratio)
NUMERIC_SPECS = [
    ("avg_item_price", "Average item price", 30.0, 1.0, 1000.0, False),
    ("daily_customers", "Daily passing customers (exposure base)", 500.0, 0.0, 20000.0, False),
    ("conversion_rate", "In-store conversion rate (0-1 or %)", 0.25, 0.0, 1.0, True),
    ("ingredient_cost_ratio", "Ingredient cost ratio (0-1 or %)", 0.30, 0.0, 1.0, True),
    ("packaging_cost_ratio", "Packaging cost ratio (0-1 or %)", 0.04, 0.0, 0.5, True),
    ("monthly_rent", "Monthly rent", 8000.0, 0.0, 10_000_000.0, False),
    ("monthly_labor_cost", "Monthly core personnel labor cost", 25000.0, 0.0, 10_000_000.0, False),
    ("monthly_marketing_cost", "Monthly marketing cost", 3000.0, 0.0, 10_000_000.0, False),
    ("commission_rate", "Platform commission rate (0-1 or %)", 0.15, 0.0, 0.5, True),
    ("platform_fee_rate", "Platform fee rate (0-1 or %)", 0.05, 0.0, 0.5, True),
    ("initial_investment", "Initial investment", 300000.0, 0.0, 1_000_000_000.0, False),
    ("longitude", "Longitude", 116.40, -180.0, 180.0, False),
    ("latitude", "Latitude", 39.90, -90.0, 90.0, False),
]


def _ask(prompt: str, default: Any = None) -> str:
    suffix = f" [{default}]" if default is not None and default != "" else ""
    raw = input(f"{prompt}{suffix}: ").strip()
    if raw == "" and default is not None:
        return str(default)
    return raw


def _parse_number(text: str) -> float:
    cleaned = text.strip().replace(",", "")
    percent = cleaned.endswith("%")
    if percent:
        cleaned = cleaned[:-1].strip()
    value = float(cleaned)
    return value / 100.0 if percent else value


def _ask_number(label: str, default: float, low: float, high: float, ratio: bool = False) -> float:
    while True:
        raw = _ask(label, default)
        try:
            value = _parse_number(raw)
        except ValueError:
            print("  Please enter a number.")
            continue
        if ratio and 1.0 < value <= 100.0 and not raw.strip().endswith("%"):
            value = value / 100.0
        if value < low or value > high:
            print(f"  Value must be between {low:g} and {high:g}.")
            continue
        return value


def _ask_text(label: str, default: Optional[str] = None) -> str:
    while True:
        value = _ask(label, default)
        if value:
            return value
        print("  This field cannot be empty.")


def _ask_circle_type() -> str:
    options = ", ".join(KNOWN_BUSINESS_CIRCLE_TYPES)
    while True:
        value = _ask_text(f"Business district type ({options})", "mixed").lower()
        if value in KNOWN_BUSINESS_CIRCLE_TYPES:
            return value
        print("  Unknown type; choose one of the listed options.")


def _ask_categories() -> Dict[str, float]:
    print("Enter category proportions, e.g. 'Beverage:0.2, Staple:0.5, Snack:0.3'.")
    while True:
        raw = _ask_text("Categories")
        categories: Dict[str, float] = {}
        try:
            for part in raw.split(","):
                name, value = part.split(":")
                categories[name.strip()] = _parse_number(value)
        except ValueError:
            print("  Invalid format. Use Name:proportion pairs separated by commas.")
            continue
        if not categories or any(v < 0 for v in categories.values()) or sum(categories.values()) <= 0:
            print("  Proportions must be non-negative and sum to a positive value.")
            continue
        total = sum(categories.values())
        return {name: value / total for name, value in categories.items()}


def _print_messages(errors: List[str], warnings: List[str]) -> None:
    for message in errors:
        print(f"  [ERROR] {message}")
    for message in warnings:
        print(f"  [WARNING] {message}")
    if not errors and not warnings:
        print("  Validation passed with no issues.")


def _format_payback(value: float) -> str:
    return f"{value:.1f} months" if value != float("inf") else "Never pays back"


class ForecastingCLI:
    """Interactive menu controller holding the current project and analysis."""

    def __init__(self) -> None:
        self.project: Optional[Project] = None
        self.analysis: Optional[Dict[str, Any]] = None

    def _set_project(self, project: Project) -> None:
        self.project = project
        self.analysis = None

    def _require_project(self) -> bool:
        if self.project is None:
            print("No project loaded. Create, load or import a project first.")
            return False
        return True

    def create_project(self) -> None:
        name = _ask_text("Store name")
        city = _ask_text("City")
        area = _ask_text("Region / area")
        circle = _ask_circle_type()
        values: Dict[str, Any] = {}
        for attr, label, default, low, high, ratio in NUMERIC_SPECS:
            values[attr] = _ask_number(label, default, low, high, ratio)
        categories = _ask_categories()
        project = Project(
            name=name,
            city=city,
            area=area,
            business_circle_type=circle,
            categories=categories,
            **values,
        )
        errors, warnings = validate_project(project)
        print("Validation results:")
        _print_messages(errors, warnings)
        if errors and _ask("Keep this project despite errors? (y/n)", "n").lower() != "y":
            print("Project discarded.")
            return
        self._set_project(project)
        print(f"Project '{name}' created. Save it with option 7.")

    def load_project(self) -> None:
        saved = list_saved_projects()
        if saved:
            print("Saved projects:")
            for index, path in enumerate(saved, start=1):
                print(f"  {index}. {path.name}")
        raw = _ask_text("Enter a project number or JSON file path")
        path = None
        if raw.isdigit() and saved and 1 <= int(raw) <= len(saved):
            path = saved[int(raw) - 1]
        else:
            path = raw
        try:
            project = Project.load(str(path))
        except (OSError, ValueError, KeyError) as exc:
            print(f"Failed to load project: {exc}")
            return
        self._set_project(project)
        print(f"Loaded project '{project.name}' from {project.file_path}")

    def import_csv(self) -> None:
        raw = _ask("CSV file path", str(TEMPLATE_PATH))
        try:
            projects, record = import_csv(raw)
        except (OSError, ValueError) as exc:
            print(f"Import failed: {exc}")
            return
        print(f"Imported {record.record_count} record(s) from {record.file_path} at {record.imported_at:%Y-%m-%d %H:%M:%S}.")
        if not projects:
            return
        for index, project in enumerate(projects, start=1):
            print(f"  {index}. {project.name} ({project.city}, {project.area})")
        choice = _ask("Select a record to work on", "1")
        if choice.isdigit() and 1 <= int(choice) <= len(projects):
            self._set_project(projects[int(choice) - 1])
            print(f"Selected '{self.project.name}'.")
        if _ask("Save all imported projects to the projects folder? (y/n)", "n").lower() == "y":
            for project in projects:
                path = project.save()
                print(f"  Saved {path}")

    def adjust_parameters(self) -> None:
        if not self._require_project():
            return
        project = self.project
        project.platform_subsidy_rate = _ask_number(
            "Platform subsidy rate (0-1 or %)", project.platform_subsidy_rate * 100, 0.0, 95.0
        ) if False else _ask_number("Platform subsidy rate (0-1 or %)", project.platform_subsidy_rate, 0.0, 0.95, True)
        project.price_elasticity = _ask_number("Price elasticity coefficient", project.price_elasticity, 0.0, 10.0)
        project.category_influence_factor = _ask_number(
            "Category influence factor", project.category_influence_factor, 0.1, 5.0
        )
        self.analysis = None
        print("Parameters updated. Run the analysis again to apply them.")

    def run_analysis(self) -> None:
        if not self._require_project():
            return
        prediction = predict_daily_orders(self.project)
        analysis = analyze_costs_and_profits(self.project, prediction)
        analysis.update(perform_sensitivity_analysis(self.project, analysis))
        self.analysis = analysis
        self._print_results(analysis)

    def _print_results(self, analysis: Dict[str, Any]) -> None:
        print("\n--- Key performance indicators ---")
        print(f"Average daily order volume : {analysis['predicted_daily_orders']:.2f} orders/day")
        print(f"Customer unit price        : {analysis['avg_item_price']:.2f}")
        print(f"Gross profit margin        : {analysis['gross_profit_margin']:.2f}%")
        print(f"Monthly net profit         : {analysis['net_profit']:,.2f}")
        print(f"Payback period             : {_format_payback(analysis['payback_period_months'])}")
        print("\n--- Break-even analysis ---")
        be = analysis["break_even_daily_orders"]
        print(f"Break-even volume          : {be:.2f} orders/day" if be != float("inf") else
              "Break-even volume          : not reachable")
        print("\n--- Sensitivity ranking (impact on monthly net profit) ---")
        for rank, (factor, impact) in enumerate(analysis["sensitivity_analysis"], start=1):
            print(f"  {rank:>2}. {factor:<35} {impact:,.2f}")
        print("\n--- Improvement suggestions ---")
        for index, suggestion in enumerate(analysis["suggestions"], start=1):
            print(f"  {index}. {suggestion}")

    def export_report(self) -> None:
        if not self._require_project():
            return
        if self.analysis is None:
            self.run_analysis()
        path = generate_md_report(self.project, self.analysis)
        print(f"Feasibility report written to: {path}")
        print(f"Charts written to: {EVALUATION_DIR}")

    def save_project(self) -> None:
        if not self._require_project():
            return
        raw = _ask("Save path (blank for default location)", "")
        path = self.project.save(raw or None)
        print(f"Project saved to {path}")

    def list_projects(self) -> None:
        saved = list_saved_projects()
        if not saved:
            print(f"No saved projects in {PROJECTS_DIR}")
            return
        for path in saved:
            print(f"  {path.name}")

    def run(self) -> int:
        actions = {
            "1": self.create_project,
            "2": self.load_project,
            "3": self.import_csv,
            "4": self.adjust_parameters,
            "5": self.run_analysis,
            "6": self.export_report,
            "7": self.save_project,
            "8": self.list_projects,
        }
        while True:
            print(MENU)
            if self.project is not None:
                print(f"Current project: {self.project.name}")
            choice = _ask("Select an option", "0")
            if choice == "0":
                print("Goodbye.")
                return 0
            action = actions.get(choice)
            if action is None:
                print("Unknown option.")
                continue
            action()


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Run the interactive CLI. Returns the process exit code."""
    try:
        return ForecastingCLI().run()
    except (EOFError, KeyboardInterrupt):
        print("\nExiting.")
        return 0
