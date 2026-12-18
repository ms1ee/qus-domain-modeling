"""Interactive command-line interface for the store planning and forecasting tool."""

from __future__ import annotations

import json
import math
from pathlib import Path

from ..config import (
    DEFAULT_CATEGORY_INFLUENCE_FACTOR,
    DEFAULT_PLATFORM_SUBSIDY_RATE,
    DEFAULT_PRICE_ELASTICITY,
    PROJECTS_DIR,
    TEMPLATE_PATH,
)
from ..core.benchmarks import BENCHMARKS, benchmark_warnings, format_metric
from ..core.csv_importer import import_projects_from_csv
from ..core.project_models import Project, list_project_files
from ..core.validation import validate_ranges
from ..analysis.cost_analyzer import (
    PARAMETER_LABELS,
    analyze_costs_and_profits,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import predict_daily_orders
from .report_generator import generate_md_report


def parse_ratio(text) -> float:
    """Parse '35%' or '0.35' (values above 1 are treated as percentages)."""
    text = str(text).strip()
    if text.endswith("%"):
        return float(text[:-1]) / 100.0
    value = float(text)
    return value / 100.0 if value > 1.0 else value


def ask(prompt: str, cast=str, default=None):
    """Prompt until a value of the requested type is entered (or the default is accepted)."""
    suffix = f" [{default}]" if default is not None else ""
    while True:
        raw = input(f"{prompt}{suffix}: ").strip()
        if not raw:
            if default is not None:
                return default
            print("  A value is required.")
            continue
        try:
            return cast(raw)
        except ValueError:
            print("  Invalid value, please try again.")


class StoreForecastingCLI:
    """Menu-driven application state and actions."""

    def __init__(self):
        self.project: Project | None = None
        self.results: dict | None = None

    # ------------------------------------------------------------------ menu loop
    def run(self):
        print("=== Satellite Store Business Planning and Forecasting System ===")
        actions = {
            "1": self.create_project,
            "2": self.load_project,
            "3": self.save_project,
            "4": self.import_csv,
            "5": self.adjust_parameters,
            "6": self.run_analysis,
            "7": self.export_report,
            "8": self.show_benchmarks,
        }
        while True:
            self._print_menu()
            try:
                choice = input("Select an option: ").strip()
            except EOFError:
                print("\nGoodbye.")
                break
            if choice == "0":
                print("Goodbye.")
                break
            action = actions.get(choice)
            if action is None:
                print("Unknown option, please try again.")
                continue
            try:
                action()
            except (OSError, ValueError, KeyError) as exc:
                print(f"Error: {exc}")

    def _print_menu(self):
        current = self.project.name if self.project else "none"
        print(f"\n--- Main menu (current project: {current}) ---")
        print("1. Create a new project")
        print("2. Load a saved project")
        print("3. Save the current project")
        print("4. Import stores from CSV")
        print("5. Adjust forecasting parameters")
        print("6. Run analysis")
        print("7. Export feasibility report (Markdown)")
        print("8. Show industry benchmarks")
        print("0. Exit")

    def _set_current(self, project: Project):
        self.project = project
        self.results = None
        print(f"Current project set to '{project.name}'.")
        for warning in project.warnings:
            print(f"  [warning] {warning}")

    # ------------------------------------------------------------------ actions
    def create_project(self):
        print("\nEnter store parameters (percentages may be written as 35% or 0.35).")
        while True:
            try:
                project = Project(
                    name=ask("Store name"),
                    city=ask("City"),
                    area=ask("Region / area"),
                    business_circle_type=ask(
                        "Business district type (e.g. community, office, university, "
                        "core business district, residential)"
                    ),
                    longitude=ask("Longitude", float),
                    latitude=ask("Latitude", float),
                    categories=self._ask_categories(),
                    avg_item_price=ask("Average customer unit price", float),
                    daily_customers=ask("Daily passing customers in catchment", float),
                    conversion_rate=ask("In-store conversion rate", parse_ratio),
                    ingredient_cost_ratio=ask("Ingredient cost ratio (share of price)", parse_ratio),
                    packaging_cost_ratio=ask("Packaging cost ratio (share of price)", parse_ratio),
                    monthly_rent=ask("Monthly rent", float),
                    monthly_labor_cost=ask("Monthly core personnel labor cost", float),
                    monthly_marketing_cost=ask("Monthly promotional expenses", float),
                    commission_rate=ask("Commission rate", parse_ratio),
                    platform_fee_rate=ask("Platform fee rate", parse_ratio),
                    initial_investment=ask("Initial investment", float),
                )
                break
            except ValueError as exc:
                print(f"Input rejected: {exc}\nPlease re-enter the parameters.")
        self._set_current(project)

    def _ask_categories(self) -> dict:
        while True:
            raw = input("Category mix, e.g. 'Main dishes:50%, Drinks:30%, Snacks:20%': ").strip()
            try:
                categories: dict[str, float] = {}
                for part in raw.split(","):
                    label, _, value = part.rpartition(":")
                    if not label.strip():
                        raise ValueError("each entry must look like 'Name:ratio'")
                    categories[label.strip()] = parse_ratio(value)
                if not categories:
                    raise ValueError("no categories given")
                return categories
            except ValueError as exc:
                print(f"  Invalid category mix: {exc}")

    def load_project(self):
        files = list_project_files()
        if not files:
            print(f"No saved projects found in {PROJECTS_DIR}.")
            return
        for number, path in enumerate(files, start=1):
            print(f"  {number}. {path.stem}")
        index = ask("Select project number", int)
        if not 1 <= index <= len(files):
            print("Invalid selection.")
            return
        try:
            project = Project.load(files[index - 1])
        except (json.JSONDecodeError, ValueError, KeyError) as exc:
            print(f"Could not load project: {exc}")
            return
        self._set_current(project)

    def save_project(self):
        if self.project is None:
            print("No project to save. Create or load a project first.")
            return
        path = self.project.save()
        print(f"Project saved to {path}")

    def import_csv(self):
        raw_path = ask("CSV file path", str, default=str(TEMPLATE_PATH))
        projects, errors = import_projects_from_csv(Path(raw_path))
        for error in errors:
            print(f"  [rejected] {error}")
        if not projects:
            print("No valid rows imported.")
            return
        print(f"Imported {len(projects)} store(s):")
        for number, project in enumerate(projects, start=1):
            print(
                f"  {number}. {project.name} ({project.city}, {project.business_circle_type}) "
                f"daily customers={project.daily_customers:g}, price={project.avg_item_price:g}"
            )
        save_answer = ask("Save all imported projects to the projects folder? (y/n)", str, default="n")
        if save_answer.lower().startswith("y"):
            for project in projects:
                print(f"  saved: {project.save()}")
        choice = ask("Select a store number to make current (0 to skip)", int, default=0)
        if 1 <= choice <= len(projects):
            self._set_current(projects[choice - 1])

    def adjust_parameters(self):
        if self.project is None:
            print("Create or load a project first.")
            return
        project = self.project
        print("Forecasting parameters (press Enter to keep the current value):")
        self._adjust("platform_subsidy_rate",
                     f"Platform subsidy rate (default {DEFAULT_PLATFORM_SUBSIDY_RATE:.0%})", parse_ratio)
        self._adjust("price_elasticity_coefficient",
                     f"Price elasticity coefficient (default {DEFAULT_PRICE_ELASTICITY})", float)
        self._adjust("category_influence_factor",
                     f"Category influence factor (default {DEFAULT_CATEGORY_INFLUENCE_FACTOR})", float)
        print("Current parameters:",
              f"subsidy={project.platform_subsidy_rate:.2%},",
              f"elasticity={project.price_elasticity_coefficient:g},",
              f"category factor={project.category_influence_factor:g}")
        self.results = None

    def _adjust(self, attribute: str, prompt: str, cast):
        current = getattr(self.project, attribute)
        new_value = ask(prompt, cast, default=current)
        previous = current
        setattr(self.project, attribute, new_value)
        errors = validate_ranges(self.project)
        if errors:
            setattr(self.project, attribute, previous)
            print("  Rejected: " + " ".join(errors))

    def run_analysis(self) -> bool:
        if self.project is None:
            print("Create or load a project first.")
            return False
        project = self.project
        prediction = predict_daily_orders(project)
        results = analyze_costs_and_profits(project, prediction)
        results.update(perform_sensitivity_analysis(project, results))
        self.results = results
        self._print_results(project, results)
        return True

    def _print_results(self, project: Project, results: dict):
        print("\n=== Key performance indicators ===")
        print(f"Average daily orders:          {results['predicted_daily_orders']:,.2f}")
        print(f"Customer unit price:           {results['avg_item_price']:,.2f}")
        print(f"Gross profit margin:           {results['gross_profit_margin']:.2%}")
        print(f"Net profit (monthly):          {results['net_profit']:,.2f}")
        payback = results["payback_period_months"]
        payback_text = f"{payback:.1f} months" if math.isfinite(payback) else "never pays back"
        print(f"Payback period:                {payback_text}")

        print("\n=== Break-even ===")
        be = results["break_even_order_volume"]
        be_text = f"{be:,.2f} orders/day" if math.isfinite(be) else "not reachable"
        print(f"Break-even order volume:       {be_text}")
        print(f"Monthly fixed costs:           {results['monthly_fixed_costs']:,.2f}")

        print("\n=== Sensitivity ranking (impact on monthly net profit) ===")
        for rank, (name, value) in enumerate(results["sensitivity_analysis"], start=1):
            print(f"  {rank:2d}. {PARAMETER_LABELS.get(name, name):<32} {value:,.2f}")

        print("\n=== Improvement suggestions ===")
        for index, suggestion in enumerate(results["suggestions"], start=1):
            print(f"  {index}. {suggestion}")

        revenue = results["monthly_revenue"]
        metrics = {
            "gross_profit_margin": results["gross_profit_margin"],
            "net_profit_margin": results["net_profit_margin"],
            "conversion_rate": project.conversion_rate,
            "ingredient_cost_ratio": project.ingredient_cost_ratio,
            "packaging_cost_ratio": project.packaging_cost_ratio,
            "commission_rate": project.commission_rate,
            "platform_fee_rate": project.platform_fee_rate,
        }
        if revenue > 0:
            metrics["labor_cost_ratio"] = project.monthly_labor_cost / revenue
            metrics["rent_cost_ratio"] = project.monthly_rent / revenue
        if math.isfinite(payback):
            metrics["payback_period_months"] = payback
        warnings = benchmark_warnings(metrics)
        if warnings:
            print("\n=== Benchmark comparison ===")
            for warning in warnings:
                print(f"  - {warning}")

    def export_report(self):
        if self.project is None:
            print("Create or load a project first.")
            return
        if self.results is None and not self.run_analysis():
            return
        path = generate_md_report(self.project, self.results)
        print(f"Feasibility report written to: {path}")

    def show_benchmarks(self):
        print("\n=== Industry benchmarks ===")
        for bench in BENCHMARKS.values():
            print(
                f"  {bench.metric_name:<24} benchmark {format_metric(bench.metric_name, bench.benchmark_value):<11}"
                f" range {format_metric(bench.metric_name, bench.low)} - "
                f"{format_metric(bench.metric_name, bench.high)}"
            )


def main():
    StoreForecastingCLI().run()


if __name__ == "__main__":
    main()
