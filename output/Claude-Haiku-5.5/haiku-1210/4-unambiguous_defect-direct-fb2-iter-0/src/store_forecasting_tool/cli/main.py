"""Interactive command-line interface for the store forecasting tool."""

from __future__ import annotations

import math

from ..analysis.cost_analyzer import run_full_analysis
from ..core.csv_importer import extract_key_metrics, import_projects_from_csv
from ..core.project_models import (
    INDUSTRY_BENCHMARKS,
    PROJECTS_DIR,
    TEMPLATE_PATH,
    Project,
    validate_project,
)
from ..core.project_storage import list_projects, load_project, save_project
from .report_generator import EVALUATION_DIR, generate_md_report

MENU = (
    ("1", "Create a new project"),
    ("2", "Load a project from JSON"),
    ("3", "Save the current project to JSON"),
    ("4", "Import projects from CSV (template)"),
    ("5", "Show validation and industry benchmarks"),
    ("6", "Adjust forecasting parameters"),
    ("7", "Run analysis and show KPIs"),
    ("8", "Export Markdown feasibility report"),
    ("0", "Exit"),
)


def ask_text(label: str, default: str | None = None) -> str:
    while True:
        suffix = f" [{default}]" if default else ""
        raw = input(f"{label}{suffix}: ").strip()
        if not raw and default:
            return default
        if raw:
            return raw
        print("A value is required.")


def ask_float(label: str, low: float, high: float, default: float | None = None) -> float:
    while True:
        suffix = f" [{default:g}]" if default is not None else ""
        raw = input(f"{label} ({low:g} to {high:g}){suffix}: ").strip()
        if not raw and default is not None:
            return float(default)
        try:
            value = float(raw)
        except ValueError:
            print("Please enter a number.")
            continue
        if low <= value <= high:
            return value
        print(f"Value must be between {low:g} and {high:g}.")


def ask_categories() -> dict:
    print("Enter the category composition as name:share pairs separated by commas.")
    print("Example: Drinks:0.20,Staple:0.50,Snack:0.30 (shares must sum to 1)")
    while True:
        raw = input("Categories: ").strip()
        try:
            categories: dict[str, float] = {}
            for part in raw.split(","):
                name, share = part.rsplit(":", 1)
                value = float(share)
                if not 0.0 <= value <= 1.0:
                    raise ValueError(f"share {value} must be between 0 and 1")
                categories[name.strip()] = value
            total = sum(categories.values())
            if abs(total - 1.0) > 0.01:
                raise ValueError(f"shares sum to {total:.2f}, expected 1.00")
            return categories
        except ValueError as exc:
            print(f"Invalid input: {exc}")


def format_payback(value: float) -> str:
    return f"{value:.1f} months" if math.isfinite(value) else "Not paid back"


class ForecastingCLI:
    """Menu-driven session holding the currently selected project."""

    def __init__(self) -> None:
        self.project: Project | None = None

    # ----- menu -------------------------------------------------------------
    def print_menu(self) -> None:
        print("\n==== Satellite Store Business Planning and Forecasting ====")
        current = self.project.name if self.project else "none"
        print(f"Current project: {current}")
        for key, label in MENU:
            print(f"  {key}. {label}")

    def run(self) -> int:
        handlers = {
            "1": self.new_project,
            "2": self.load_project,
            "3": self.save_project,
            "4": self.import_csv,
            "5": self.show_validation,
            "6": self.adjust_parameters,
            "7": self.show_kpis,
            "8": self.export_report,
        }
        try:
            while True:
                self.print_menu()
                choice = input("Select an option: ").strip()
                if choice == "0":
                    print("Goodbye.")
                    return 0
                handler = handlers.get(choice)
                if handler is None:
                    print("Unknown option.")
                    continue
                try:
                    handler()
                except (OSError, ValueError, KeyError) as exc:
                    print(f"Error: {exc}")
        except EOFError:
            print("\nInput closed. Exiting.")
            return 0

    def _require_project(self) -> bool:
        if self.project is None:
            print("No project selected. Create, load or import a project first.")
            return False
        return True

    # ----- actions ----------------------------------------------------------
    def new_project(self) -> None:
        print("\n-- New store project --")
        name = ask_text("Store name")
        city = ask_text("City")
        area = ask_text("Region / district")
        circle = ask_text(
            "Business district type (e.g. CBD, commercial street, residential, university, transport hub)"
        )
        longitude = ask_float("Longitude", -180, 180)
        latitude = ask_float("Latitude", -90, 90)
        categories = ask_categories()
        price = ask_float("Average item price (CNY)", 1, 500)
        daily = ask_float("Daily customers (passing exposure)", 0, 100000)
        conversion = ask_float("Conversion rate", 0, 1)
        ingredient = ask_float("Ingredient cost ratio", 0, 1)
        packaging = ask_float("Packaging cost ratio", 0, 1)
        rent = ask_float("Monthly rent (CNY)", 0, 1000000000)
        labor = ask_float("Monthly labor cost (CNY)", 0, 1000000000)
        marketing = ask_float("Monthly marketing cost (CNY)", 0, 1000000000)
        commission = ask_float("Commission rate", 0, 0.5)
        platform = ask_float("Platform fee rate", 0, 0.5)
        investment = ask_float("Initial investment (CNY)", 0, 1000000000)

        self.project = Project(
            name=name,
            city=city,
            area=area,
            business_circle_type=circle,
            longitude=longitude,
            latitude=latitude,
            categories=categories,
            avg_item_price=price,
            daily_customers=daily,
            conversion_rate=conversion,
            ingredient_cost_ratio=ingredient,
            packaging_cost_ratio=packaging,
            monthly_rent=rent,
            monthly_labor_cost=labor,
            monthly_marketing_cost=marketing,
            commission_rate=commission,
            platform_fee_rate=platform,
            initial_investment=investment,
        )
        self.show_validation()
        print(f"Project '{name}' created. Save it with option 3 if needed.")

    def load_project(self) -> None:
        files = list_projects()
        if files:
            print(f"Projects in {PROJECTS_DIR}:")
            for index, path in enumerate(files, start=1):
                print(f"  {index}. {path.name}")
        else:
            print(f"No project files found in {PROJECTS_DIR}.")
        raw = input("Enter a list number or a file name: ").strip()
        if not raw:
            return
        if raw.isdigit() and files and 1 <= int(raw) <= len(files):
            target = files[int(raw) - 1]
        else:
            target = raw
        self.project = load_project(target)
        print(f"Loaded project '{self.project.name}'.")

    def save_project(self) -> None:
        if not self._require_project():
            return
        path = save_project(self.project)
        print(f"Project saved to {path}")

    def import_csv(self) -> None:
        raw = input(f"CSV path [{TEMPLATE_PATH}]: ").strip() or str(TEMPLATE_PATH)
        projects, messages = import_projects_from_csv(raw)
        for message in messages:
            print(message)
        if not projects:
            print("No valid rows were imported.")
            return
        print(f"\nImported {len(projects)} project(s):")
        for index, project in enumerate(projects, start=1):
            print(f"  {index}. {project.name} ({project.city}, {project.business_circle_type})")
        if input("Save all imported projects as JSON files? (y/N): ").strip().lower() == "y":
            for project in projects:
                path = save_project(project)
                print(f"  saved {path}")
        choice = ask_float("Select the project to work on", 1, len(projects), default=1)
        self.project = projects[int(choice) - 1]
        print("\nKey metrics:")
        for key, value in extract_key_metrics(self.project).items():
            print(f"  {key}: {value}")

    def show_validation(self) -> None:
        if not self._require_project():
            return
        errors, warnings = validate_project(self.project)
        if errors:
            print("Errors:")
            for error in errors:
                print(f"  - {error}")
        else:
            print("No validation errors.")
        if warnings:
            print("Warnings / consistency prompts:")
            for warning in warnings:
                print(f"  - {warning}")
        print("Industry benchmarks:")
        for key, (low, high) in INDUSTRY_BENCHMARKS.items():
            print(f"  {key}: {low:g} to {high:g}")

    def adjust_parameters(self) -> None:
        if not self._require_project():
            return
        project = self.project
        print("\n a. Platform subsidy rate (current {:.1%})".format(project.platform_subsidy_rate))
        print(" b. Price elasticity coefficient (current {:.2f})".format(project.price_elasticity))
        print(" c. Category influence factor (current {:.2f})".format(project.category_influence_factor))
        print(" d. Category composition")
        choice = input("Select a parameter: ").strip().lower()
        if choice == "a":
            project.platform_subsidy_rate = ask_float(
                "Platform subsidy rate", 0, 0.5, default=project.platform_subsidy_rate
            )
        elif choice == "b":
            project.price_elasticity = ask_float(
                "Price elasticity", 0, 5, default=project.price_elasticity
            )
        elif choice == "c":
            project.category_influence_factor = ask_float(
                "Category influence factor", 0.5, 2.0, default=project.category_influence_factor
            )
        elif choice == "d":
            project.categories = ask_categories()
        else:
            print("Unknown parameter.")
            return
        print("Parameter updated.")

    def show_kpis(self) -> None:
        if not self._require_project():
            return
        results = run_full_analysis(self.project)
        print("\n-- Key performance indicators --")
        rows = [
            ("Average daily orders", f"{results['predicted_daily_orders']:.1f}"),
            ("Customer unit price (after subsidy)", f"{results['avg_item_price']:.2f} CNY"),
            ("Gross profit margin", f"{results['gross_profit_margin']:.1%}"),
            ("Monthly net profit", f"{results['net_profit']:,.0f} CNY"),
            ("Payback period", format_payback(results["payback_period_months"])),
            ("Break-even daily orders", (
                f"{results['break_even_daily_orders']:.1f}"
                if math.isfinite(results["break_even_daily_orders"]) else "Not reachable"
            )),
            ("Margin of safety", f"{results['safety_margin']:.1%}"),
            ("Active cost tier", results["tier_name"]),
        ]
        width = max(len(label) for label, _ in rows)
        for label, value in rows:
            print(f"  {label.ljust(width)} : {value}")

        print("\nTop profit sensitivity factors (monthly net profit swing):")
        for factor, swing in results["sensitivity_analysis"][:5]:
            print(f"  {factor}: {swing:,.0f} CNY")
        print("\nSuggestions:")
        for index, text in enumerate(results["suggestions"], start=1):
            print(f"  {index}. {text}")

    def export_report(self) -> None:
        if not self._require_project():
            return
        results = run_full_analysis(self.project)
        md_path = generate_md_report(self.project, results)
        chart_path = EVALUATION_DIR / f"{self.project.name}_break_even_chart.png"
        print(f"Feasibility report written to: {md_path}")
        print(f"Break-even chart written to: {chart_path}")


def main() -> int:
    """Start the interactive session."""
    return ForecastingCLI().run()
