"""Interactive command-line interface."""

from __future__ import annotations

from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.csv_importer import TEMPLATE_PATH, extract_key_metrics, import_projects_from_csv
from ..core.project_io import PROJECTS_DIR, list_project_files, load_project, save_project
from ..core.project_models import Project, parse_category_text
from ..core.validation import BENCHMARKS, RANGE_RULES, check_benchmarks, validate_project
from .report_generator import benchmark_metrics, generate_md_report

FIELD_HINTS = {
    "avg_item_price": "Average item price (CNY)",
    "daily_customers": "Daily customer flow (people)",
    "conversion_rate": "Base in-store conversion rate (0-1)",
    "ingredient_cost_ratio": "Ingredient cost ratio (0-1), benchmark ~0.35",
    "packaging_cost_ratio": "Packaging cost ratio (0-0.5)",
    "monthly_rent": "Monthly rent (CNY)",
    "monthly_labor_cost": "Monthly core labor cost (CNY)",
    "monthly_marketing_cost": "Monthly promotion cost (CNY)",
    "commission_rate": "Delivery platform commission rate (0-0.5)",
    "platform_fee_rate": "Platform service fee rate (0-0.5)",
    "initial_investment": "Initial investment (CNY)",
    "latitude": "Latitude",
    "longitude": "Longitude",
}


def ask(text: str, default: Optional[str] = None) -> str:
    suffix = f" [{default}]" if default not in (None, "") else ""
    raw = input(f"{text}{suffix}: ").strip()
    if raw == "" and default is not None:
        return str(default)
    return raw


def ask_float(label: str, low: float, high: float, default: Optional[float] = None) -> float:
    default_text = None if default is None else f"{default}"
    while True:
        raw = ask(f"{label} ({low} to {high})", default_text)
        try:
            value = float(raw)
        except ValueError:
            print("Please enter a number.")
            continue
        if not low <= value <= high:
            print(f"Value must be between {low} and {high}.")
            continue
        return value


def ask_field(field_name: str, default: Optional[float] = None) -> float:
    low, high = RANGE_RULES[field_name]
    return ask_float(FIELD_HINTS.get(field_name, field_name), low, high, default)


class StoreForecastingCLI:
    """Menu-driven controller for the store forecasting tool."""

    def __init__(self) -> None:
        self.project: Optional[Project] = None
        self.results: Optional[dict] = None

    # ----- main loop -------------------------------------------------------
    def run(self) -> int:
        actions: Dict[str, Tuple[str, Callable[[], None]]] = {
            "1": ("Create a new project", self.create_project),
            "2": ("Load a project file", self.load_project_action),
            "3": ("Save the current project", self.save_project_action),
            "4": ("Import projects from CSV", self.import_csv_action),
            "5": ("Adjust forecast parameters", self.adjust_parameters),
            "6": ("Run forecast and cost analysis", self.run_analysis),
            "7": ("Export feasibility report (Markdown)", self.export_report),
            "8": ("Show industry benchmarks", self.show_benchmarks),
        }
        print("=== Satellite Store Business Planning and Forecasting System ===")
        while True:
            print("\nMain menu")
            for key, (label, _) in actions.items():
                print(f"  {key}. {label}")
            print("  0. Exit")
            try:
                choice = input("Select an option: ").strip()
            except EOFError:
                print()
                return 0
            if choice == "0":
                print("Goodbye.")
                return 0
            if choice not in actions:
                print("Unknown option, please try again.")
                continue
            try:
                actions[choice][1]()
            except EOFError:
                print()
                return 0
            except (ValueError, OSError) as exc:
                print(f"Error: {exc}")

    # ----- project creation and persistence --------------------------------
    def create_project(self) -> None:
        print("\n-- New project --")
        name = ask("Store name")
        while not name:
            name = ask("Store name")
        city = ask("City")
        area = ask("Region / area")
        business = ask("Business district type (commercial, residential, office, "
                       "transport hub, school, tourist, mixed)", "mixed")
        longitude = ask_field("longitude")
        latitude = ask_field("latitude")
        categories = self._ask_categories()
        avg_price = ask_field("avg_item_price")
        daily_customers = ask_field("daily_customers")
        conversion = ask_field("conversion_rate")
        ingredient = ask_field("ingredient_cost_ratio")
        packaging = ask_field("packaging_cost_ratio")
        rent = ask_field("monthly_rent")
        labor = ask_field("monthly_labor_cost")
        marketing = ask_field("monthly_marketing_cost")
        commission = ask_field("commission_rate")
        platform_fee = ask_field("platform_fee_rate")
        investment = ask_field("initial_investment")

        project = Project(
            name=name, city=city, area=area, business_circle_type=business,
            longitude=longitude, latitude=latitude, categories=categories,
            avg_item_price=avg_price, daily_customers=daily_customers,
            conversion_rate=conversion, ingredient_cost_ratio=ingredient,
            packaging_cost_ratio=packaging, monthly_rent=rent,
            monthly_labor_cost=labor, monthly_marketing_cost=marketing,
            commission_rate=commission, platform_fee_rate=platform_fee,
            initial_investment=investment,
        )
        errors, warnings = validate_project(project)
        if errors:
            print("The project was not stored because of the following errors:")
            for message in errors:
                print(f"  - {message}")
            return
        self._show_warnings(warnings)
        self.project = project
        self.results = None
        print(f"Project '{name}' created. Use option 3 to save it.")

    def _ask_categories(self) -> Dict[str, float]:
        print("Enter category proportions as name:ratio pairs separated by commas.")
        print("Example: Rice:0.5,Noodles:0.3,Drinks:0.2")
        while True:
            try:
                categories = parse_category_text(ask("Category proportions"))
            except ValueError as exc:
                print(f"Invalid input: {exc}")
                continue
            total = sum(categories.values())
            if abs(total - 1.0) > 0.01:
                print(f"Proportions sum to {total:.2f}; they will be normalised for reporting.")
            return categories

    def load_project_action(self) -> None:
        files = list_project_files()
        if files:
            print(f"Project files in {PROJECTS_DIR}:")
            for index, path in enumerate(files, start=1):
                print(f"  {index}. {path.name}")
            selection = ask("Enter a number or a file path")
        else:
            print(f"No project files found in {PROJECTS_DIR}.")
            selection = ask("Enter a project file path")
        if selection.isdigit() and files and 1 <= int(selection) <= len(files):
            path = files[int(selection) - 1]
        else:
            path = Path(selection)
        self.project = load_project(path)
        self.results = None
        print(f"Loaded project '{self.project.name}' from {path}.")
        self._show_warnings(validate_project(self.project)[1])

    def save_project_action(self) -> None:
        if self.project is None:
            print("No project is loaded.")
            return
        path = save_project(self.project)
        print(f"Project saved to {path}.")

    def import_csv_action(self) -> None:
        path_text = ask("CSV file path", str(TEMPLATE_PATH))
        projects = import_projects_from_csv(Path(path_text))
        print(f"Imported {len(projects)} record(s).")
        valid: List[Project] = []
        for index, project in enumerate(projects, start=1):
            metrics = extract_key_metrics(project)
            print(f"\n[{index}] {project.name}")
            for key, value in metrics.items():
                print(f"    {key}: {value}")
            errors, warnings = validate_project(project)
            if errors:
                print("    Rejected:")
                for message in errors:
                    print(f"      - {message}")
                continue
            self._show_warnings(warnings, indent="    ")
            valid.append(project)
        if not valid:
            print("No valid records were imported.")
            return
        if ask(f"Save {len(valid)} valid project(s) to {PROJECTS_DIR}? (y/n)", "y").lower().startswith("y"):
            for project in valid:
                save_project(project)
            print("Projects saved.")
        self.project = valid[0]
        self.results = None
        print(f"Current project set to '{self.project.name}'.")

    # ----- parameters and analysis -----------------------------------------
    def adjust_parameters(self) -> None:
        if self.project is None:
            print("Create or load a project first.")
            return
        model = self.project.forecast_model
        print("\n-- Forecast parameters --")
        percent = ask_float("Platform subsidy rate in percent", 0.0, 50.0,
                            round(model.platform_subsidy_rate * 100, 4))
        elasticity = ask_float("Price elasticity coefficient", 0.0, 10.0,
                               model.price_elasticity_coefficient)
        category_factor = ask_float("Category influence factor", 0.1, 5.0,
                                    model.category_influence_factor)
        model.platform_subsidy_rate = percent / 100.0
        model.price_elasticity_coefficient = elasticity
        model.category_influence_factor = category_factor
        self.results = None
        print("Parameters updated.")

    def _compute_results(self) -> dict:
        assert self.project is not None
        prediction = predict_daily_orders(self.project)
        analysis = analyze_costs_and_profits(self.project, prediction)
        sensitivity = perform_sensitivity_analysis(self.project, analysis)
        merged = {**analysis, **sensitivity, "fluctuation_curves": prediction["fluctuation_curves"]}
        return merged

    def run_analysis(self) -> None:
        if self.project is None:
            print("Create or load a project first.")
            return
        errors, warnings = validate_project(self.project)
        if errors:
            print("Analysis aborted; please correct the following inputs:")
            for message in errors:
                print(f"  - {message}")
            return
        self._show_warnings(warnings)
        merged = self._compute_results()
        self.results = merged

        print("\n-- Key performance indicators --")
        print(f"  Average daily orders : {merged['predicted_daily_orders']:.2f}")
        print(f"  Customer unit price  : {merged['avg_item_price']:.2f} CNY")
        print(f"  Gross profit margin  : {merged['gross_profit_margin']:.2%}")
        print(f"  Net profit           : {merged['net_profit']:,.2f} CNY/month")
        payback = merged["payback_period_months"]
        payback_text = "Never" if payback == float("inf") else f"{payback:.1f} months"
        print(f"  Payback period       : {payback_text}")
        print(f"  Break-even orders    : {merged['break_even_daily_orders']} orders/day")

        print("\n-- Fluctuation curves (orders/day) --")
        for period, values in merged["fluctuation_curves"].items():
            print(f"  {period}: {values}")

        print("\n-- Sensitivity ranking --")
        for rank, (factor, impact) in enumerate(merged["sensitivity_analysis"], start=1):
            print(f"  {rank:>2}. {factor:<24} impact {impact:,.2f} CNY/month")

        print("\n-- Suggestions --")
        for suggestion in merged["suggestions"]:
            print(f"  - {suggestion}")

        bench_messages = check_benchmarks(benchmark_metrics(self.project, merged))
        if bench_messages:
            print("\n-- Benchmark comparison --")
            for message in bench_messages:
                print(f"  - {message}")

    def export_report(self) -> None:
        if self.project is None:
            print("Create or load a project first.")
            return
        if self.results is None:
            errors, _ = validate_project(self.project)
            if errors:
                print("Report aborted; please correct the inputs first.")
                for message in errors:
                    print(f"  - {message}")
                return
            self.results = self._compute_results()
        path = generate_md_report(self.project, self.results)
        print(f"Feasibility report written to {path}")

    def show_benchmarks(self) -> None:
        print("\n-- Industry benchmarks --")
        for bench in BENCHMARKS.values():
            direction = "higher is better" if bench.higher_is_better else "lower is better"
            print(f"  {bench.metric_name}: {bench.benchmark_value} ({direction}) - {bench.source}")

    @staticmethod
    def _show_warnings(warnings: List[str], indent: str = "") -> None:
        for message in warnings:
            print(f"{indent}Warning: {message}")


def main(argv: Optional[List[str]] = None) -> int:
    """Start the interactive command-line tool."""
    return StoreForecastingCLI().run()
