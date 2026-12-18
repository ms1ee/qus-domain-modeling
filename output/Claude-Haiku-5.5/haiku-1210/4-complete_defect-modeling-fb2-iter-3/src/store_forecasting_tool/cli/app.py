"""Interactive command-line application."""

from __future__ import annotations

import dataclasses
from typing import Dict, List, Optional

from ..analysis.cost_analyzer import (
    FACTOR_LABELS,
    analyze_costs_and_profits,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import predict_daily_orders
from ..config import DEFAULT_CATEGORY_INFLUENCE_FACTOR, DEFAULT_PLATFORM_SUBSIDY_RATE, DEFAULT_PRICE_ELASTICITY, TEMPLATE_PATH
from ..core.csv_importer import extract_key_metrics, import_projects_from_csv
from ..core.project_io import ProjectRecord, list_project_files, load_project, save_project
from ..core.project_models import Project, parse_categories_text
from ..core.validation import (
    VALIDATION_RULES,
    benchmark_metrics_for_project,
    check_consistency,
    compare_with_benchmarks,
    validate_project,
)
from .report_generator import EVALUATION_DIR, generate_md_report

RULES = {rule.metric_name: rule for rule in VALIDATION_RULES}

REQUIRED_NUMERIC_FIELDS = (
    ("avg_item_price", "Average item price (CNY)"),
    ("daily_customers", "Daily customer traffic (people/day)"),
    ("conversion_rate", "In-store conversion rate (0-1)"),
    ("ingredient_cost_ratio", "Ingredient cost ratio (0-1)"),
    ("packaging_cost_ratio", "Packaging cost ratio (0-1)"),
    ("monthly_rent", "Monthly rent (CNY)"),
    ("monthly_labor_cost", "Monthly core personnel salaries (CNY)"),
    ("monthly_marketing_cost", "Monthly promotion expenses (CNY)"),
    ("commission_rate", "Commission rate (0-1)"),
    ("platform_fee_rate", "Platform fee rate (0-1)"),
    ("initial_investment", "Initial investment (CNY)"),
)

ADVANCED_FIELDS = (
    ("platform_subsidy_rate", "Platform subsidy rate", DEFAULT_PLATFORM_SUBSIDY_RATE),
    ("price_elasticity", "Price elasticity coefficient", DEFAULT_PRICE_ELASTICITY),
    ("category_influence_factor", "Category influence factor", DEFAULT_CATEGORY_INFLUENCE_FACTOR),
)

ADJUSTABLE_FIELDS = tuple(
    [name for name, _ in REQUIRED_NUMERIC_FIELDS]
    + [name for name, _, _ in ADVANCED_FIELDS]
)

MENU = """
==== Satellite Store Business Planning & Forecasting ====
 1. Create new project
 2. Load project (JSON)
 3. Save current project
 4. Import projects from CSV (template: src/data/template.csv)
 5. Adjust parameters (subsidy, elasticity, category influence, costs ...)
 6. Run analysis (orders, costs, break-even, sensitivity)
 7. Export feasibility report (Markdown)
 8. Show current project
 0. Exit
"""


class CLI:
    """Stateful interactive session."""

    def __init__(self) -> None:
        self.record: Optional[ProjectRecord] = None
        self.project: Optional[Project] = None
        self.prediction: Optional[Dict[str, object]] = None
        self.analysis: Optional[Dict[str, object]] = None

    # ----- input helpers -------------------------------------------------
    @staticmethod
    def _input(prompt: str) -> str:
        try:
            return input(prompt).strip()
        except EOFError:
            print()
            raise SystemExit(0)

    def _ask_text(self, label: str, default: Optional[str] = None) -> str:
        suffix = f" [{default}]" if default else ""
        while True:
            value = self._input(f"{label}{suffix}: ")
            if value:
                return value
            if default is not None:
                return default
            print("A value is required.")

    def _ask_float(self, label: str, field: Optional[str] = None, default: Optional[float] = None) -> float:
        rule = RULES.get(field) if field else None
        hint = f" ({rule.min_value:g} to {rule.max_value:g})" if rule else ""
        suffix = f" [default {default:g}]" if default is not None else ""
        while True:
            raw = self._input(f"{label}{hint}{suffix}: ")
            if raw == "" and default is not None:
                return float(default)
            try:
                value = float(raw.replace(",", ""))
            except ValueError:
                print("Please enter a number.")
                continue
            if rule and not (rule.min_value <= value <= rule.max_value):
                print(f"Invalid value: {rule.message}.")
                continue
            return value

    def _ask_categories(self, default: Optional[Dict[str, float]] = None) -> Dict[str, float]:
        print("Enter category proportions, e.g. 'Rice bowls:0.5, Drinks:0.3, Snacks:0.2'.")
        while True:
            raw = self._input("Categories (name:ratio, ...): ")
            if raw == "" and default:
                return dict(default)
            try:
                categories = parse_categories_text(raw)
            except ValueError as exc:
                print(f"Invalid input: {exc}")
                continue
            if not categories:
                print("At least one category is required.")
                continue
            return categories

    def _choose(self, title: str, options: List[str]) -> Optional[int]:
        print(title)
        for index, option in enumerate(options, start=1):
            print(f"  {index}. {option}")
        raw = self._input("Select number (0 to cancel): ")
        if not raw.isdigit() or int(raw) == 0 or int(raw) > len(options):
            return None
        return int(raw) - 1

    def _require_project(self) -> bool:
        if self.project is None:
            print("No project loaded. Create, load or import a project first.")
            return False
        return True

    # ----- actions -------------------------------------------------------
    def create_project(self) -> None:
        print("\n-- New project --")
        name = self._ask_text("Store / project name")
        city = self._ask_text("City")
        area = self._ask_text("Region")
        business_type = self._ask_text("Business district type (e.g. commercial, residential, office, tourist)")
        longitude = self._ask_float("Longitude", "longitude")
        latitude = self._ask_float("Latitude", "latitude")
        categories = self._ask_categories()
        values: Dict[str, float] = {}
        for field, label in REQUIRED_NUMERIC_FIELDS:
            values[field] = self._ask_float(label, field)
        for field, label, default in ADVANCED_FIELDS:
            values[field] = self._ask_float(label, field, default)
        project = Project(
            name=name,
            city=city,
            area=area,
            business_circle_type=business_type,
            longitude=longitude,
            latitude=latitude,
            categories=categories,
            **values,
        )
        self._set_project(project, None)

    def _set_project(self, project: Project, record: Optional[ProjectRecord]) -> None:
        errors = validate_project(project)
        for message in errors:
            print(f"ERROR: {message}")
        for message in check_consistency(project):
            print(f"WARNING: {message}")
        if errors and self._input("Keep this project despite errors? (y/n): ").lower() != "y":
            print("Project discarded.")
            return
        self.project = project
        self.record = record
        self.prediction = None
        self.analysis = None
        print(f"Project '{project.name}' is now active.")

    def save(self) -> None:
        if not self._require_project():
            return
        self.record = save_project(self.project, self.record)
        print(f"Saved to {self.record.file_path}")

    def load(self) -> None:
        files = list_project_files()
        if not files:
            print("No project files found in src/data/projects/.")
            return
        index = self._choose("Available projects:", [f.name for f in files])
        if index is None:
            return
        record = load_project(files[index])
        self.project = record.project
        self.record = record
        self.prediction = None
        self.analysis = None
        print(f"Loaded project '{record.name}'.")

    def import_csv(self) -> None:
        raw = self._input(f"CSV path [{TEMPLATE_PATH}]: ")
        path = raw or str(TEMPLATE_PATH)
        try:
            projects = import_projects_from_csv(path)
        except (OSError, ValueError) as exc:
            print(f"Import failed: {exc}")
            return
        if not projects:
            print("No rows found in CSV.")
            return
        labels = [f"{p.name} ({p.city} {p.area})" for p in projects]
        index = self._choose(f"Imported {len(projects)} project(s):", labels)
        if index is None:
            return
        project = projects[index]
        print("Key metrics:")
        for key, value in extract_key_metrics(project).items():
            print(f"  {key}: {value:g}")
        self._set_project(project, None)

    def adjust_parameters(self) -> None:
        if not self._require_project():
            return
        index = self._choose("Parameter to adjust:", [FACTOR_LABELS.get(f, f) for f in ADJUSTABLE_FIELDS] + ["Category mix"])
        if index is None:
            return
        if index == len(ADJUSTABLE_FIELDS):
            categories = self._ask_categories(self.project.categories)
            self.project = dataclasses.replace(self.project, categories=categories)
        else:
            field = ADJUSTABLE_FIELDS[index]
            current = float(getattr(self.project, field))
            value = self._ask_float(f"New value for {FACTOR_LABELS.get(field, field)} (current {current:g})", field)
            self.project = dataclasses.replace(self.project, **{field: value})
        self.prediction = None
        self.analysis = None
        print("Parameter updated. Run analysis again to refresh results.")

    def run_analysis(self) -> None:
        if not self._require_project():
            return
        prediction = predict_daily_orders(self.project)
        results = analyze_costs_and_profits(self.project, prediction)
        sensitivity = perform_sensitivity_analysis(self.project, results)
        self.prediction = prediction
        self.analysis = {**results, **sensitivity}

        print("\n-- Key performance indicators --")
        print(f"Average daily orders : {results['predicted_daily_orders']:.1f}")
        print(f"Customer unit price  : {results['avg_item_price']:.2f} CNY")
        print(f"Gross profit margin  : {results['gross_profit_margin']:.1%}")
        print(f"Net profit           : {results['net_profit']:,.0f} CNY/month")
        payback = float(results["payback_period_months"])
        print("Payback period       : " + ("never pays back" if payback < 0 else f"{payback:.1f} months"))
        be = float(results["break_even_daily_orders"])
        print("Break-even orders    : " + (f"{be:.1f}/day" if be >= 0 else "not reachable"))

        print("\n-- Fluctuation curves (daily orders) --")
        for period, values in prediction["fluctuation_curves"].items():
            print(f"  {period}: " + ", ".join(f"{v:.1f}" for v in values))

        print("\n-- Sensitivity ranking --")
        for rank, (factor, score) in enumerate(sensitivity["sensitivity_analysis"], start=1):
            print(f"  {rank}. {FACTOR_LABELS.get(factor, factor)}: {float(score):,.2f}")

        print("\n-- Suggestions --")
        for suggestion in sensitivity["suggestions"]:
            print(f"  - {suggestion}")

        print("\n-- Benchmarks --")
        metrics = {**benchmark_metrics_for_project(self.project),
                   "gross_profit_margin": float(results["gross_profit_margin"]),
                   "contribution_margin_rate": float(results["contribution_margin_rate"]),
                   "payback_period_months": payback}
        for note in compare_with_benchmarks(metrics):
            print(f"  - {note}")
        for warning in check_consistency(self.project):
            print(f"  WARNING: {warning}")

    def export_report(self) -> None:
        if not self._require_project():
            return
        if self.analysis is None:
            self.run_analysis()
        path = generate_md_report(self.project, self.analysis)
        print(f"Report written to {path}")
        print(f"Chart written to {EVALUATION_DIR / (self.project.name + '_break_even_chart.png')}")

    def show_project(self) -> None:
        if not self._require_project():
            return
        for key, value in self.project.to_dict().items():
            print(f"  {key}: {value}")

    # ----- main loop -----------------------------------------------------
    def run(self) -> None:
        actions = {
            "1": self.create_project,
            "2": self.load,
            "3": self.save,
            "4": self.import_csv,
            "5": self.adjust_parameters,
            "6": self.run_analysis,
            "7": self.export_report,
            "8": self.show_project,
        }
        while True:
            print(MENU)
            choice = self._input("Choose an option: ")
            if choice == "0":
                print("Goodbye.")
                return
            action = actions.get(choice)
            if action is None:
                print("Unknown option.")
                continue
            try:
                action()
            except (OSError, ValueError, KeyError) as exc:
                print(f"Operation failed: {exc}")


def main() -> None:
    CLI().run()
