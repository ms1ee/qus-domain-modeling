"""Interactive command-line interface for the store forecasting tool."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable, Dict, Optional, Tuple

from ..analysis.cost_analyzer import (
    analyze_costs_and_profits,
    build_break_even_scenarios,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import predict_daily_orders
from ..core import project_io
from ..core.project_models import Project
from ..core.validation import VALIDATION_RULES, benchmark_warning, check_value, validate_project
from .report_generator import EVALUATION_DIR, generate_md_report

MENU_TEXT = """
==== Satellite Store Business Planning & Forecasting ====
 1. Create a new project
 2. Load a project (JSON)
 3. Save current project (JSON)
 4. Import projects from CSV (template: src/data/template.csv)
 5. Adjust parameters (subsidy, elasticity, category influence, costs, ...)
 6. Run order forecast & profit analysis
 7. Break-even & sensitivity analysis
 8. Export feasibility report (Markdown)
 0. Exit
"""

NUMERIC_PROMPTS = (
    ("avg_item_price", "Average item price", 45.0),
    ("daily_customers", "Daily passing customers", 3000.0),
    ("conversion_rate", "In-store conversion rate (0-1)", 0.15),
    ("ingredient_cost_ratio", "Ingredient cost ratio (0-1)", 0.32),
    ("packaging_cost_ratio", "Packaging cost ratio (0-1)", 0.05),
    ("monthly_rent", "Monthly rent", 30000.0),
    ("monthly_labor_cost", "Monthly core labor cost", 60000.0),
    ("monthly_marketing_cost", "Monthly promotional cost", 8000.0),
    ("commission_rate", "Commission rate (0-1)", 0.01),
    ("platform_fee_rate", "Delivery platform fee rate (0-1)", 0.18),
    ("initial_investment", "Initial investment", 800000.0),
    ("platform_subsidy_rate", "Platform subsidy rate (0-1)", 0.05),
    ("price_elasticity", "Price elasticity coefficient", 1.5),
    ("category_influence_factor", "Category influence factor", 1.0),
)


def _input(prompt: str, default: Any = None) -> str:
    suffix = f" [{default}]" if default not in (None, "") else ""
    raw = input(f"{prompt}{suffix}: ").strip()
    if raw == "" and default not in (None, ""):
        return str(default)
    return raw


def _ask_text(label: str, default: Optional[str] = None) -> str:
    while True:
        value = _input(label, default)
        if value:
            return value
        print("A value is required.")


def _ask_number(label: str, parameter: Optional[str], default: Any) -> float:
    while True:
        raw = _input(label, default)
        try:
            value = float(raw)
        except ValueError:
            print("Please enter a number.")
            continue
        error = check_value(parameter, value) if parameter else None
        if error:
            print(f"Invalid input: {error}")
            continue
        if parameter:
            notice = benchmark_warning(parameter, value)
            if notice:
                print(f"Notice: {notice}")
        return value


def _ask_yes(label: str, default: bool = False) -> bool:
    default_text = "y" if default else "n"
    raw = _input(f"{label} (y/n)", default_text).lower()
    return raw.startswith("y")


def _ask_categories(default: Optional[Dict[str, float]] = None) -> Dict[str, float]:
    default_text = ",".join(f"{k}:{v}" for k, v in (default or {}).items()) or None
    while True:
        raw = _input("Category proportions as name:ratio pairs separated by commas", default_text)
        try:
            categories: Dict[str, float] = {}
            for part in raw.split(","):
                if not part.strip():
                    continue
                name, _, value = part.partition(":")
                categories[name.strip()] = float(value)
            if not categories:
                raise ValueError("at least one category is required")
            if any(v < 0 for v in categories.values()):
                raise ValueError("category ratios must be non-negative")
            return categories
        except ValueError as exc:
            print(f"Invalid categories: {exc}")


def analyze_project(project: Project) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """Run the forecast and cost analysis; returns (prediction, results)."""
    prediction = predict_daily_orders(project)
    results = analyze_costs_and_profits(project, prediction)
    return prediction, results


def _format_payback(value: Any) -> str:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return "N/A"
    if number == float("inf"):
        return "never pays back"
    return f"{number:.2f} months"


class StoreForecastingCLI:
    """Menu-driven command-line application."""

    def __init__(self) -> None:
        self.project: Optional[Project] = None

    def _require_project(self) -> Project:
        if self.project is None:
            raise ValueError("No project loaded. Create, load or import a project first.")
        return self.project

    def run(self) -> int:
        actions: Dict[str, Callable[[], None]] = {
            "1": self.create_project,
            "2": self.load_project,
            "3": self.save_project,
            "4": self.import_csv,
            "5": self.edit_parameters,
            "6": self.run_forecast,
            "7": self.break_even_and_sensitivity,
            "8": self.export_report,
        }
        print("Satellite Store Business Planning and Forecasting System")
        while True:
            print(MENU_TEXT)
            choice = _input("Choose an option")
            if choice == "0":
                print("Goodbye.")
                return 0
            action = actions.get(choice)
            if action is None:
                print("Unknown option, please try again.")
                continue
            try:
                action()
            except (ValueError, OSError, KeyError) as exc:
                print(f"Error: {exc}")

    def create_project(self) -> None:
        print("\n-- New project --")
        name = _ask_text("Store name")
        city = _ask_text("City")
        area = _ask_text("Region / area")
        circle = _ask_text("Business district type (office, commercial, residential, tourist, campus, transport)")
        longitude = _ask_number("Longitude", "longitude", 104.07)
        latitude = _ask_number("Latitude", "latitude", 30.67)
        categories = _ask_categories({"coffee": 0.4, "snacks": 0.3, "meals": 0.3})

        values: Dict[str, float] = {}
        for field_name, label, default in NUMERIC_PROMPTS:
            values[field_name] = _ask_number(label, field_name, default)

        self.project = Project(
            name=name,
            city=city,
            area=area,
            business_circle_type=circle,
            longitude=longitude,
            latitude=latitude,
            categories=categories,
            **values,
        )
        print(f"Project '{name}' created.")
        self._print_validation(self.project)

    def load_project(self) -> None:
        files = project_io.list_project_files()
        if files:
            print("Available project files:")
            for index, path in enumerate(files, start=1):
                print(f"  {index}. {path.name}")
            choice = _input("Enter a number or a file path")
        else:
            print(f"No project files found in {project_io.PROJECTS_DIR}.")
            choice = _input("Enter a project file path")
        if not choice:
            raise ValueError("no project selected")
        if choice.isdigit() and files:
            index = int(choice)
            if not 1 <= index <= len(files):
                raise ValueError("selection out of range")
            path = files[index - 1]
        else:
            path = Path(choice)
        self.project = project_io.load_project(path)
        print(f"Loaded project '{self.project.name}' from {path}.")

    def save_project(self) -> None:
        project = self._require_project()
        path = project_io.save_project(project)
        print(f"Project saved to {path}.")

    def import_csv(self) -> None:
        path_text = _ask_text("CSV file path", str(project_io.TEMPLATE_PATH))
        projects, errors = project_io.import_projects_from_csv(Path(path_text))
        for error in errors:
            print(f"Import warning: {error}")
        print(f"Imported {len(projects)} project(s).")
        if not projects:
            return

        for index, project in enumerate(projects, start=1):
            _, results = analyze_project(project)
            print(
                f"  {index}. {project.name} | orders/day {results['predicted_daily_orders']:.2f} | "
                f"unit price {results['avg_item_price']:.2f} | gross margin "
                f"{results['gross_profit_margin']:.1%} | net profit {results['net_profit']:.2f} | "
                f"payback {_format_payback(results['payback_period_months'])}"
            )

        if len(projects) == 1:
            selected = projects[0]
        else:
            choice = _input("Select a project to work with", "1")
            if not choice.isdigit() or not 1 <= int(choice) <= len(projects):
                raise ValueError("selection out of range")
            selected = projects[int(choice) - 1]
        self.project = selected
        print(f"Working project: '{selected.name}'.")

        if _ask_yes("Save imported project(s) to the projects folder?", default=True):
            for project in projects:
                saved = project_io.save_project(project)
                print(f"Saved {project.name} -> {saved}")

    def edit_parameters(self) -> None:
        project = self._require_project()
        editable = list(VALIDATION_RULES.keys()) + ["categories"]
        print("Adjustable parameters:")
        for index, name in enumerate(editable, start=1):
            current = getattr(project, name)
            print(f"  {index:2d}. {name} = {current}")
        choice = _input("Select a parameter number")
        if not choice.isdigit() or not 1 <= int(choice) <= len(editable):
            raise ValueError("selection out of range")
        parameter = editable[int(choice) - 1]

        if parameter == "categories":
            project.categories = _ask_categories(project.categories)
        else:
            current = getattr(project, parameter)
            value = _ask_number(f"New value for {parameter}", parameter, current)
            setattr(project, parameter, value)
        project.updated_at = project_io._now()
        print(f"Updated {parameter}.")
        self._print_validation(project)

    def run_forecast(self) -> None:
        project = self._require_project()
        prediction, results = analyze_project(project)

        print("\n-- Order volume forecast --")
        for stage in prediction["conversion_stages"]:
            print(f"  {stage['stage_name']:<10} conversion: {stage['conversion_rate']:.4f}")
        for period in ("weekday", "weekend", "holiday"):
            print(
                f"  {period:<10} average daily orders: {prediction['period_daily_orders'][period]:.2f} "
                f"(factor {prediction['period_fluctuation_factors'][period]:.3f})"
            )

        print("\n-- Key performance indicators --")
        print(f"  Average daily orders : {results['predicted_daily_orders']:.2f}")
        print(f"  Customer unit price  : {results['avg_item_price']:.2f}")
        print(f"  Gross profit margin  : {results['gross_profit_margin']:.2%}")
        print(f"  Monthly net profit   : {results['net_profit']:.2f}")
        print(f"  Payback period       : {_format_payback(results['payback_period_months'])}")
        for tier in results.get("applied_tiers", []):
            print(f"  Tiered rule applied  : {tier}")
        self._print_validation(project)

    def break_even_and_sensitivity(self) -> None:
        project = self._require_project()
        _, results = analyze_project(project)
        sensitivity = perform_sensitivity_analysis(project, results)
        scenarios = build_break_even_scenarios(project, results)

        be = scenarios["break_even_daily_orders"]
        print("\n-- Break-even analysis --")
        print(f"  Monthly fixed costs      : {scenarios['monthly_fixed_costs']:.2f}")
        if be == float("inf"):
            print("  Break-even daily orders  : not reachable")
        else:
            print(f"  Break-even daily orders  : {be:.2f}")
        print(f"  {'Daily orders':>14} {'Revenue':>14} {'Total cost':>14} {'Profit':>14}")
        for row in scenarios["scenarios"]:
            print(
                f"  {row['order_volume']:>14.2f} {row['total_revenue']:>14.2f} "
                f"{row['total_cost']:>14.2f} {row['profit']:>14.2f}"
            )

        print("\n-- Sensitivity ranking (net profit impact of +/-10%) --")
        for rank, (name, score) in enumerate(sensitivity["sensitivity_analysis"], start=1):
            print(f"  {rank:2d}. {name:<28} {score:,.2f}")

        print("\n-- Suggestions --")
        for item in sensitivity["suggestions"]:
            print(f"  - {item}")

    def export_report(self) -> None:
        project = self._require_project()
        _, results = analyze_project(project)
        sensitivity = perform_sensitivity_analysis(project, results)
        report_path = generate_md_report(project, {**results, **sensitivity})
        chart_path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
        print(f"Feasibility report written to: {report_path}")
        print(f"Break-even chart written to : {chart_path}")

    @staticmethod
    def _print_validation(project: Project) -> None:
        messages = validate_project(project)
        if not messages:
            print("Input validation: all checks passed.")
            return
        print("Input validation messages:")
        for message in messages:
            print(f"  {message}")


def main(argv=None) -> int:
    """Run the interactive application. Returns a process exit code."""
    cli = StoreForecastingCLI()
    try:
        return cli.run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting.")
        return 0
