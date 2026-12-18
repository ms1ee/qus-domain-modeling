"""Interactive command-line interface of the Satellite Store Business Planning and Forecasting System."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.csv_importer import TEMPLATE_PATH, import_projects_from_csv
from ..core.project_models import RULES, Project
from ..core.project_storage import PROJECTS_DIR, list_project_files, load_project, save_project
from .report_generator import EVALUATION_DIR, generate_md_report

MENU = """
==== Satellite Store Business Planning and Forecasting System ====
Current project: {current}
  1. Create a new project
  2. Load a project (JSON)
  3. Save current project (JSON)
  4. Import projects from CSV
  5. Adjust forecast parameters
  6. Run forecast and cost analysis
  7. Export feasibility report (Markdown)
  0. Exit
"""

BUSINESS_TYPE_HINT = "commercial/office/residential/university/tourist/transit/mixed"


def _ask(prompt: str, default: str | None = None) -> str:
    suffix = f" [{default}]" if default else ""
    answer = input(f"{prompt}{suffix}: ").strip()
    if not answer and default is not None:
        return default
    return answer


def _ask_float(label: str, default: float, low: float, high: float) -> float:
    while True:
        raw = _ask(f"{label} ({low:g} to {high:g})", f"{default:g}")
        try:
            value = float(raw)
        except ValueError:
            print("Please enter a number.")
            continue
        if low <= value <= high:
            return value
        print(f"Value must be between {low:g} and {high:g}.")


def parse_categories(text: str) -> dict[str, float]:
    """Parse 'name:ratio, name:ratio' into a dictionary."""
    result: dict[str, float] = {}
    for part in text.replace(";", ",").split(","):
        part = part.strip()
        if not part:
            continue
        if ":" in part:
            name, value = part.split(":", 1)
        elif "=" in part:
            name, value = part.split("=", 1)
        else:
            raise ValueError(f"invalid category entry '{part}', use name:ratio")
        result[name.strip()] = float(value)
    if not result:
        raise ValueError("at least one category is required")
    return result


def _ask_categories(default: dict[str, float]) -> dict[str, float]:
    default_text = ",".join(f"{k}:{v:g}" for k, v in default.items()) or "main:0.6,drink:0.2,dessert:0.2"
    while True:
        text = _ask("Category proportions (name:ratio, comma separated, summing to 1)", default_text)
        try:
            categories = parse_categories(text)
        except ValueError as exc:
            print(f"Invalid input: {exc}")
            continue
        total = sum(categories.values())
        if abs(total - 1.0) > 0.01:
            print(f"Proportions sum to {total:.2f}; they must sum to 1. Please re-enter.")
            continue
        return categories


def _print_messages(errors: list[str], warnings: list[str]) -> None:
    for message in errors:
        print(f"[ERROR] {message}")
    for message in warnings:
        print(f"[WARNING] {message}")


def create_project_interactively() -> Project | None:
    """Prompt for all input parameters and build a validated project."""
    name = _ask("Store name")
    while not name:
        name = _ask("Store name is required")
    city = _ask("City", "")
    area = _ask("Region", "")
    circle = _ask(f"Business district type ({BUSINESS_TYPE_HINT})", "commercial")

    defaults = Project(name=name)
    values: dict[str, float] = {}
    for rule in RULES:
        label = rule.attribute_name.replace("_", " ")
        values[rule.attribute_name] = _ask_float(
            label, float(getattr(defaults, rule.attribute_name)), rule.min_value, rule.max_value)

    categories = _ask_categories(defaults.categories)
    project = Project(name=name, city=city, area=area, business_circle_type=circle,
                      categories=categories, **values)
    errors, warnings = project.validate()
    _print_messages(errors, warnings)
    if errors:
        print("Project not created. Please re-enter the parameters.")
        return None
    return project


class ForecastCLI:
    """Stateful menu-driven session."""

    def __init__(self) -> None:
        self.project: Project | None = None
        self.results: dict[str, Any] | None = None

    def _require_project(self) -> Project:
        if self.project is None:
            raise ValueError("no project loaded; create, load or import a project first")
        return self.project

    def run(self) -> None:
        actions = {
            "1": self.create_project,
            "2": self.load_project,
            "3": self.save_project,
            "4": self.import_csv,
            "5": self.adjust_parameters,
            "6": self.run_analysis,
            "7": self.export_report,
        }
        while True:
            print(MENU.format(current=self.project.name if self.project else "(none)"))
            choice = input("Select an option: ").strip()
            if choice == "0":
                print("Goodbye.")
                return
            action = actions.get(choice)
            if action is None:
                print("Unknown option.")
                continue
            try:
                action()
            except (ValueError, OSError, KeyError, TypeError) as exc:
                print(f"Error: {exc}")

    def create_project(self) -> None:
        project = create_project_interactively()
        if project is None:
            return
        self.project = project
        self.results = None
        if _ask("Save the project now? (y/n)", "y").lower().startswith("y"):
            print(f"Saved to {save_project(project)}")
        print(f"Project '{project.name}' is ready.")

    def load_project(self) -> None:
        files = list_project_files()
        if not files:
            print(f"No project files found in {PROJECTS_DIR}.")
            return
        for index, path in enumerate(files, start=1):
            print(f"  {index}. {path.name}")
        index = int(_ask("Select a project number", "1"))
        if not 1 <= index <= len(files):
            raise ValueError("project number out of range")
        self.project = load_project(files[index - 1])
        self.results = None
        print(f"Loaded project '{self.project.name}'.")

    def save_project(self) -> None:
        project = self._require_project()
        path = save_project(project)
        print(f"Saved to {path}")

    def import_csv(self) -> None:
        path = _ask("CSV file path", str(TEMPLATE_PATH))
        projects = import_projects_from_csv(Path(path))
        if not projects:
            print("No valid rows found in the CSV file.")
            return
        for index, project in enumerate(projects, start=1):
            print(f"  {index}. {project.name} | city={project.city or '-'} | "
                  f"price={project.avg_item_price:g} | daily customers={project.daily_customers:g}")
        index = int(_ask("Select the project to work on", "1"))
        if not 1 <= index <= len(projects):
            raise ValueError("row number out of range")
        self.project = projects[index - 1]
        self.results = None
        print(f"Working on imported project '{self.project.name}'.")
        if _ask("Save all imported projects as JSON? (y/n)", "n").lower().startswith("y"):
            for project in projects:
                print(f"Saved to {save_project(project)}")

    def adjust_parameters(self) -> None:
        project = self._require_project()
        print("  1. Platform subsidy rate")
        print("  2. Price elasticity coefficient")
        print("  3. Category influence factor")
        print("  4. Category proportions")
        choice = input("Select: ").strip()
        if choice == "1":
            project.subsidy_rate = _ask_float("Platform subsidy rate", project.subsidy_rate, 0.0, 0.5)
        elif choice == "2":
            project.price_elasticity = _ask_float("Price elasticity", project.price_elasticity, 0.0, 5.0)
        elif choice == "3":
            project.category_influence = _ask_float("Category influence factor",
                                                    project.category_influence, 0.0, 3.0)
        elif choice == "4":
            project.categories = _ask_categories(project.categories)
        else:
            print("Unknown option.")
            return
        self.results = None
        errors, warnings = project.validate()
        _print_messages(errors, warnings)
        print("Parameter updated.")

    def _compute_results(self) -> dict[str, Any]:
        project = self._require_project()
        prediction = predict_daily_orders(project)
        results = analyze_costs_and_profits(project, prediction)
        results.update(perform_sensitivity_analysis(project, results))
        self.results = results
        return results

    def run_analysis(self) -> None:
        project = self._require_project()
        prediction = predict_daily_orders(project)
        results = analyze_costs_and_profits(project, prediction)
        results.update(perform_sensitivity_analysis(project, results))
        self.results = results

        payback = float(results["payback_period_months"])
        payback_text = f"{payback:.2f} months" if payback >= 0 else "not paid back"
        print("\n--- Key Performance Indicators ---")
        print(f"Average daily orders : {results['predicted_daily_orders']:.2f}")
        print(f"Customer unit price  : {results['avg_item_price']:.2f}")
        print(f"Gross profit margin  : {results['gross_profit_margin']:.2f}%")
        print(f"Monthly net profit   : {results['net_profit']:,.2f}")
        print(f"Payback period       : {payback_text}")
        print(f"Break-even orders/day: {results['break_even_daily_orders']:.2f}")

        print("\n--- Order volume fluctuation (STL) ---")
        for period, curve in prediction["fluctuation_curves"].items():
            print(f"{period:8s}: {', '.join(f'{v:.1f}' for v in curve['values'])}")

        print("\n--- Sensitivity ranking (+10% change, impact on net profit) ---")
        for rank, (name, impact) in enumerate(results["sensitivity_analysis"], start=1):
            print(f"{rank:2d}. {name:<30s} {impact:+.2f}%")

        print("\n--- Improvement suggestions ---")
        for index, suggestion in enumerate(results["suggestions"], start=1):
            print(f"{index}. {suggestion}")

    def export_report(self) -> None:
        project = self._require_project()
        results = self.results if self.results is not None else self._compute_results()
        path = generate_md_report(project, results)
        print(f"Feasibility report written to {path}")
        print(f"Break-even chart written to {EVALUATION_DIR / f'{project.name}_break_even_chart.png'}")


def main(argv: list[str] | None = None) -> int:
    """Run the interactive command-line interface."""
    ForecastCLI().run()
    return 0


if __name__ == "__main__":
    import sys

    sys.exit(main(sys.argv[1:]))
