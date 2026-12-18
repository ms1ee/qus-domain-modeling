"""Interactive command-line entry point.

Run from the task root with:  python -m src.store_forecasting_tool
"""

from __future__ import annotations

import json
from pathlib import Path

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.config import (
    BENCHMARKS,
    DISTRICT_EXPOSURE,
    PROJECTS_DIR,
    RATE_FIELDS,
    TEMPLATE_CSV_PATH,
)
from ..core.csv_importer import import_projects_from_csv
from ..core.project_models import NUMERIC_FIELDS, Project
from ..core.project_storage import list_project_files, load_project, save_project
from ..core.validation import validate_project
from .input_handler import ask, ask_choice, ask_float, ask_nonempty, ask_yes_no
from .project_wizard import ask_metric, ask_percent, collect_categories, collect_project
from .report_generator import generate_md_report

MENU = """
==== Satellite Store Business Planning and Forecasting ====
 1. Create new project
 2. Load project from JSON
 3. Save current project
 4. Import projects from CSV
 5. Adjust parameters
 6. Validate current project
 7. Run forecast and cost analysis
 8. Export feasibility report (Markdown)
 0. Exit
"""


class ConsoleApp:
    """Holds the session state and dispatches menu actions."""

    def __init__(self) -> None:
        self.project: Project | None = None
        self.prediction: dict | None = None
        self.results: dict | None = None

    # ------------------------------------------------------------------ loop
    def run(self) -> None:
        PROJECTS_DIR.mkdir(parents=True, exist_ok=True)
        while True:
            print(MENU)
            choice = ask("Select an option")
            try:
                if choice == "1":
                    self._create_project()
                elif choice == "2":
                    self._load_project()
                elif choice == "3":
                    self._save_project()
                elif choice == "4":
                    self._import_csv()
                elif choice == "5":
                    self._adjust_parameters()
                elif choice == "6":
                    self._validate_current()
                elif choice == "7":
                    self._run_analysis(show=True)
                elif choice == "8":
                    self._export_report()
                elif choice == "0":
                    print("Goodbye.")
                    return
                else:
                    print("Unknown option, please try again.")
            except (ValueError, OSError, json.JSONDecodeError, KeyError) as exc:
                print(f"Error: {exc}")

    # --------------------------------------------------------------- helpers
    def _require_project(self) -> bool:
        if self.project is None:
            print("No project is loaded. Create, load or import a project first.")
            return False
        return True

    def _show_validation(self, project: Project) -> list[str]:
        errors, warnings = validate_project(project)
        if not errors and not warnings:
            print("Validation passed: all parameters are within range and benchmarks.")
        for message in errors:
            print(f"  [ERROR] {message}")
        for message in warnings:
            print(f"  [WARNING] {message}")
        return errors

    def _run_analysis(self, show: bool) -> dict:
        assert self.project is not None
        prediction = predict_daily_orders(self.project)
        results = analyze_costs_and_profits(self.project, prediction)
        results.update(perform_sensitivity_analysis(self.project, results))
        self.prediction = prediction
        self.results = results
        if show:
            self._print_summary(prediction, results)
        return results

    @staticmethod
    def _print_summary(prediction: dict, results: dict) -> None:
        print("\n---------- Key performance indicators ----------")
        print(f"Average daily order volume : {results['predicted_daily_orders']:,.2f}")
        print(f"Customer unit price        : {results['avg_item_price']:,.2f}")
        print(f"Gross profit margin        : {results['gross_profit_margin']:.2%}")
        print(f"Net profit (monthly)       : {results['net_profit']:,.2f}")
        payback = results["payback_period_months"]
        payback_text = "never pays back" if payback == float("inf") else f"{payback:.1f} months"
        print(f"Payback period             : {payback_text}")

        print("\n---------- Forecast chain ----------")
        print(f"Exposure rate              : {prediction['exposure_rate']:.2%}")
        print(f"In-store conversion rate   : {prediction['in_store_conversion_rate']:.2%}")
        print(f"Order conversion rate      : {prediction['order_conversion_rate']:.2%}")
        print("Demand fluctuation curves  :")
        for period, values in prediction["demand_curves"].items():
            print(f"  {period:<8}: {values}")

        print("\n---------- Break-even analysis ----------")
        be = results["break_even_daily_orders"]
        be_text = "not reachable" if be == float("inf") else f"{be:,.2f} orders/day"
        print(f"Break-even daily orders    : {be_text}")
        print("Sensitivity ranking (net profit impact of +10% change):")
        for rank, (name, impact) in enumerate(results["sensitivity_analysis"], start=1):
            print(f"  {rank:>2}. {name:<26} {impact:,.2f}")

        print("\n---------- Suggestions ----------")
        for suggestion in results["suggestions"]:
            print(f"  - {suggestion}")
        print()

    # --------------------------------------------------------------- actions
    def _create_project(self) -> None:
        project = collect_project()
        self._show_validation(project)
        self.project = project
        self.results = None
        self.prediction = None
        if ask_yes_no("Save this project now?", True):
            path = save_project(project)
            print(f"Saved to {path}")

    def _load_project(self) -> None:
        files = list_project_files()
        if not files:
            print(f"No project files found in {PROJECTS_DIR}.")
            return
        index = ask_choice("Select a project file", [f.name for f in files])
        self.project = load_project(files[index])
        self.results = None
        self.prediction = None
        print(f"Loaded {self.project.name} from {files[index]}")
        self._show_validation(self.project)

    def _save_project(self) -> None:
        if not self._require_project():
            return
        assert self.project is not None
        path = save_project(self.project)
        print(f"Saved to {path}")

    def _import_csv(self) -> None:
        path_text = ask("CSV file path", str(TEMPLATE_CSV_PATH))
        projects, errors = import_projects_from_csv(Path(path_text))
        print(f"Imported {len(projects)} record(s).")
        for message in errors:
            print(f"  [SKIPPED] {message}")
        if not projects:
            return
        if ask_yes_no("Save all imported projects to the projects directory?", True):
            for project in projects:
                path = save_project(project)
                print(f"  Saved {path}")
        if ask_yes_no("Load one of the imported projects as the current project?", True):
            index = ask_choice("Select a project", [f"{p.name} ({p.city}, {p.area})" for p in projects])
            self.project = projects[index]
            self.results = None
            self.prediction = None
            self._show_validation(self.project)

    def _adjust_parameters(self) -> None:
        if not self._require_project():
            return
        assert self.project is not None
        project = self.project
        while True:
            print("\nAdjust parameters:")
            print("  1. Platform subsidy rate")
            print("  2. Price elasticity coefficient")
            print("  3. Category influence factor")
            print("  4. Category proportions")
            print("  5. Cost / location metric")
            print("  0. Back")
            choice = ask("Select an option")
            if choice == "1":
                project.subsidy_rate = ask_percent("Platform subsidy rate", 0.0, 0.5, project.subsidy_rate)
            elif choice == "2":
                project.price_elasticity = ask_float("Price elasticity coefficient", 0.0, 5.0,
                                                     project.price_elasticity)
            elif choice == "3":
                project.category_factor = ask_float("Category influence factor", 0.1, 3.0,
                                                    project.category_factor)
            elif choice == "4":
                project.categories = collect_categories(project.categories)
            elif choice == "5":
                metrics = list(NUMERIC_FIELDS)
                index = ask_choice("Select metric", metrics)
                metric = metrics[index]
                setattr(project, metric, ask_metric(metric, getattr(project, metric)))
            elif choice == "0":
                break
            else:
                print("Unknown option.")
                continue
            self.results = None
            self.prediction = None
        self._show_validation(project)

    def _validate_current(self) -> None:
        if not self._require_project():
            return
        assert self.project is not None
        self._show_validation(self.project)

    def _export_report(self) -> None:
        if not self._require_project():
            return
        assert self.project is not None
        results = self.results if self.results is not None else self._run_analysis(show=False)
        path = generate_md_report(self.project, results)
        print(f"Feasibility report written to {path}")


def main() -> None:
    try:
        ConsoleApp().run()
    except (KeyboardInterrupt, SystemExit):
        print("\nExiting.")
