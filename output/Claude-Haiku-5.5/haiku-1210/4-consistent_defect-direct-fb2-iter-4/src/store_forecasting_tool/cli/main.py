"""Interactive command-line interface for the store planning tool."""

from __future__ import annotations

import dataclasses
import sys
from typing import Dict, Optional

from ..core.csv_importer import TEMPLATE_PATH, import_projects_from_csv
from ..core.project_models import BENCHMARKS, NUMERIC_FIELDS, Project, validate_project
from ..core.project_store import (
    PROJECTS_DIR,
    list_project_files,
    load_project,
    save_project,
)
from ..analysis.prediction_engine import predict_daily_orders
from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from .report_generator import generate_md_report

MENU = """
==== Satellite Store Business Planning & Forecasting ====
 1. Create a new project
 2. Load a project file
 3. Save current project
 4. Import projects from CSV
 5. Adjust parameters
 6. Run forecast and cost analysis
 7. Export Markdown feasibility report
 8. Show industry benchmarks
 0. Exit
"""

BUSINESS_TYPES = (
    "commercial, office, transport hub, tourist, university, mixed, residential"
)


def ask(prompt: str, default: Optional[str] = None) -> str:
    suffix = f" [{default}]" if default not in (None, "") else ""
    text = input(f"{prompt}{suffix}: ").strip()
    if not text and default is not None:
        return default
    return text


def ask_number(
    prompt: str,
    default: Optional[float] = None,
    low: Optional[float] = None,
    high: Optional[float] = None,
) -> float:
    while True:
        raw = ask(prompt, None if default is None else str(default))
        try:
            value = float(raw)
        except ValueError:
            print("  Please enter a number.")
            continue
        if low is not None and value < low:
            print(f"  Value must be >= {low}.")
            continue
        if high is not None and value > high:
            print(f"  Value must be <= {high}.")
            continue
        return value


def ask_categories(default: Optional[Dict[str, float]] = None) -> Dict[str, float]:
    default_text = None
    if default:
        default_text = ",".join(f"{k}:{v}" for k, v in default.items())
    while True:
        raw = ask("Category shares (e.g. staple:0.5,snack:0.3,drink:0.2)", default_text)
        try:
            categories: Dict[str, float] = {}
            for part in raw.split(","):
                name, ratio = part.split(":")
                if not name.strip():
                    raise ValueError
                categories[name.strip()] = float(ratio)
            if categories:
                return categories
        except ValueError:
            pass
        print("  Invalid format. Use name:ratio pairs separated by commas.")


def ask_yes_no(prompt: str, default: bool = False) -> bool:
    suffix = "Y/n" if default else "y/N"
    raw = input(f"{prompt} ({suffix}): ").strip().lower()
    if not raw:
        return default
    return raw in ("y", "yes")


def create_project_interactive() -> Optional[Project]:
    print("Enter project parameters in order.")
    name = ask("Project name")
    city = ask("City")
    area = ask("Region (area)")
    business_type = ask(f"Business district type ({BUSINESS_TYPES})", "mixed")
    longitude = ask_number("Longitude", 0.0, -180, 180)
    latitude = ask_number("Latitude", 0.0, -90, 90)
    categories = ask_categories()
    avg_price = ask_number("Average item price", None, 0.01)
    daily_customers = ask_number("Daily customers (exposure)", None, 0)
    conversion = ask_number("In-store conversion rate (0-1)", 0.10, 0, 1)
    ingredient = ask_number("Ingredient cost ratio (0-1)", 0.30, 0, 1)
    packaging = ask_number("Packaging cost ratio (0-1)", 0.05, 0, 1)
    rent = ask_number("Monthly rent", None, 0)
    labor = ask_number("Monthly core labor cost", None, 0)
    marketing = ask_number("Monthly marketing cost", 0.0, 0)
    commission = ask_number("Commission rate (0-1)", 0.10, 0, 1)
    platform_fee = ask_number("Platform fee rate (0-1)", 0.05, 0, 1)
    investment = ask_number("Initial investment", None, 0)
    subsidy = ask_number("Platform subsidy rate (0-1)", 0.05, 0, 1)
    elasticity = ask_number("Price elasticity coefficient", 1.5, 0)
    influence = ask_number("Category influence factor", 1.0, 0)

    return Project(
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
        subsidy_rate=subsidy,
        price_elasticity=elasticity,
        category_influence=influence,
    )


def print_messages(project: Project) -> bool:
    """Print validation results. Returns False when there are blocking errors."""
    errors, warnings = validate_project(project)
    for msg in errors:
        print(f"  ERROR: {msg}")
    for msg in warnings:
        print(f"  WARNING: {msg}")
    if not errors and not warnings:
        print("  Inputs look consistent and within benchmarks.")
    return not errors


class ConsoleApp:
    """Holds the current project and analysis state for the interactive session."""

    def __init__(self) -> None:
        self.project: Optional[Project] = None
        self.results: Optional[dict] = None
        self.prediction: Optional[dict] = None

    def require_project(self) -> bool:
        if self.project is None:
            print("No project is loaded. Create, load or import a project first.")
            return False
        return True

    def create(self) -> None:
        candidate = create_project_interactive()
        if candidate is None:
            return
        if not print_messages(candidate):
            print("Project was not created because of invalid values. Please try again.")
            return
        if not ask_yes_no("Use this project?", True):
            return
        self.project = candidate
        self.results = None
        print(f"Project '{candidate.name}' created (not yet saved).")

    def load(self) -> None:
        files = list_project_files()
        if not files:
            print(f"No project files found in {PROJECTS_DIR}.")
            return
        for idx, path in enumerate(files, start=1):
            print(f"  {idx}. {path.name}")
        choice = ask_number("Select project number", None, 1, len(files))
        path = files[int(choice) - 1]
        try:
            self.project = load_project(path)
        except (OSError, ValueError, TypeError) as exc:
            print(f"Failed to load project: {exc}")
            return
        self.results = None
        print(f"Loaded '{self.project.name}' from {path}.")
        print_messages(self.project)

    def save(self) -> None:
        if not self.require_project():
            return
        path = save_project(self.project)
        print(f"Project saved to {path}.")

    def import_csv(self) -> None:
        path_text = ask("CSV file path", str(TEMPLATE_PATH))
        try:
            projects = import_projects_from_csv(path_text)
        except (OSError, ValueError) as exc:
            print(f"Import failed: {exc}")
            return
        if not projects:
            print("No project rows found in the CSV file.")
            return
        print(f"Imported {len(projects)} project(s):")
        for idx, proj in enumerate(projects, start=1):
            errors, _ = validate_project(proj)
            status = "OK" if not errors else f"{len(errors)} error(s)"
            print(f"  {idx}. {proj.name} ({proj.city} / {proj.area}) - {status}")
        if ask_yes_no("Save all valid imported projects to the projects directory?", True):
            for proj in projects:
                if validate_project(proj)[0]:
                    print(f"  Skipped '{proj.name}' because of errors.")
                    continue
                save_project(proj)
            print("Saving finished.")
        choice = ask_number("Select the project to work on", 1, 1, len(projects))
        self.project = projects[int(choice) - 1]
        self.results = None
        print(f"Current project: '{self.project.name}'.")

    def adjust(self) -> None:
        if not self.require_project():
            return
        print("Editable fields:")
        print("  " + ", ".join(NUMERIC_FIELDS) + ", categories")
        field_name = ask("Field to adjust (Enter to cancel)")
        if not field_name:
            return
        if field_name == "categories":
            new_value = ask_categories(self.project.categories)
        elif field_name in NUMERIC_FIELDS:
            new_value = ask_number(f"New value for {field_name}", float(getattr(self.project, field_name)))
        else:
            print("Unknown field.")
            return
        candidate = self.project.copy_with(**{field_name: new_value})
        errors, warnings = validate_project(candidate)
        for msg in errors:
            print(f"  ERROR: {msg}")
        for msg in warnings:
            print(f"  WARNING: {msg}")
        if errors:
            print("Change rejected.")
            return
        self.project = candidate
        self.results = None
        print(f"{field_name} updated.")

    def _ensure_results(self) -> bool:
        if not self.require_project():
            return False
        if self.results is None:
            self.prediction = predict_daily_orders(self.project)
            analysis = analyze_costs_and_profits(self.project, self.prediction)
            sensitivity = perform_sensitivity_analysis(self.project, analysis)
            self.results = {**analysis, **sensitivity}
        return True

    def run_analysis(self) -> None:
        if not self._ensure_results():
            return
        p = self.prediction
        r = self.results
        print("\n--- Key performance indicators ---")
        print(f"Average daily orders : {r['predicted_daily_orders']:.1f}")
        print(f"Customer unit price  : {r['avg_item_price']:.2f}")
        print(f"Gross profit margin  : {r['gross_profit_margin']:.1%}")
        print(f"Net profit (monthly) : {r['net_profit']:,.2f}")
        payback = r["payback_period_months"]
        if payback != float("inf"):
            print(f"Payback period       : {payback:.1f} months")
        else:
            print("Payback period       : never pays back")

        print("\n--- Weekly order fluctuation ---")
        for day, value in p["weekly_curve"].items():
            print(f"  {day}: {value:.1f}")
        for period, value in p["period_orders"].items():
            print(f"  {period.capitalize()} average: {value:.1f}")

        print("\n--- Break-even ---")
        print(f"Contribution per order : {r['contribution_per_order']:.2f}")
        print(f"Monthly fixed costs    : {r['monthly_fixed_costs']:,.2f}")
        be = r["break_even_daily_orders"]
        be_text = f"{be:.1f}" if be != float("inf") else "not reachable"
        print(f"Break-even daily orders: {be_text}")

        print("\n--- Sensitivity ranking (+10% change) ---")
        for factor, impact in r["sensitivity_analysis"]:
            print(f"  {factor:<24} {impact * 100:+.2f}%")

        print("\n--- Optimization suggestions ---")
        for idx, text in enumerate(r["suggestions"], start=1):
            print(f"  {idx}. {text}")

    def export_report(self) -> None:
        if not self._ensure_results():
            return
        path = generate_md_report(self.project, self.results)
        print(f"Feasibility report written to {path}")

    def show_benchmarks(self) -> None:
        print("Industry benchmarks:")
        for key, (low, high) in BENCHMARKS.items():
            print(f"  {key:<24} {low:.0%} - {high:.0%}")

    def run(self) -> None:
        actions = {
            "1": self.create,
            "2": self.load,
            "3": self.save,
            "4": self.import_csv,
            "5": self.adjust,
            "6": self.run_analysis,
            "7": self.export_report,
            "8": self.show_benchmarks,
        }
        while True:
            print(MENU)
            choice = input("Select an option: ").strip()
            if choice == "0":
                print("Goodbye.")
                return
            action = actions.get(choice)
            if action is None:
                print("Invalid option.")
                continue
            try:
                action()
            except (KeyboardInterrupt, EOFError):
                print("\nInterrupted.")
                return


def main(argv=None) -> int:
    ConsoleApp().run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
