"""Interactive command-line interface for the store planning tool."""

from __future__ import annotations

from ..analysis.cost_analyzer import (
    analyze_costs_and_profits,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import predict_daily_orders
from ..core.project_io import (
    DEFAULTS,
    PROJECTS_DIR,
    TEMPLATE_CSV,
    import_projects_from_csv,
    list_project_files,
    load_project,
    parse_categories,
    save_project,
)
from ..core.project_models import Project, simulation_settings
from ..core.validation import BENCHMARKS, BUSINESS_CIRCLE_TYPES, FIELD_RANGES, validate_project
from .report_generator import (
    build_break_even_chart,
    format_break_even,
    format_payback,
    generate_md_report,
)

MENU = """
===== Satellite Store Business Planning & Forecasting =====
1. Create a new project
2. Load a project (JSON)
3. Save current project (JSON)
4. Bulk import projects from CSV
5. Adjust simulation parameters
6. Forecast order volume & view KPIs
7. Cost structure & break-even analysis
8. Sensitivity analysis & suggestions
9. Export Markdown feasibility report
0. Exit
"""

NUMERIC_PROMPTS = (
    ("avg_item_price", "Average item price (customer unit price)"),
    ("daily_customers", "Daily exposure / potential customers"),
    ("conversion_rate", "Conversion rate (0-1)"),
    ("ingredient_cost_ratio", "Ingredient cost ratio (0-1)"),
    ("packaging_cost_ratio", "Packaging cost ratio (0-1)"),
    ("monthly_rent", "Monthly rent"),
    ("monthly_labor_cost", "Monthly labor cost"),
    ("monthly_marketing_cost", "Monthly marketing cost"),
    ("commission_rate", "Platform commission rate (0-1)"),
    ("platform_fee_rate", "Platform fee rate (0-1)"),
    ("initial_investment", "Initial investment"),
)


def _input(prompt: str, default: str | None = None) -> str:
    suffix = f" (default: {default})" if default is not None else ""
    raw = input(f"{prompt}{suffix}: ").strip()
    if raw == "" and default is not None:
        return str(default)
    return raw


def _ask_float(label: str, bounds: tuple[float, float], default: float) -> float:
    low, high = bounds
    while True:
        raw = _input(f"{label} [{low:g} to {high:g}]", f"{default:g}")
        try:
            value = float(raw)
        except ValueError:
            print("  Please enter a number.")
            continue
        if not low <= value <= high:
            print(f"  Value must be between {low:g} and {high:g}.")
            continue
        return value


def _ask_yes_no(prompt: str, default: bool = False) -> bool:
    hint = "Y/n" if default else "y/N"
    raw = _input(f"{prompt} ({hint})").lower()
    if raw == "":
        return default
    return raw in ("y", "yes")


def _print_kpis(prediction: dict, analysis: dict) -> None:
    print("\n--- Order Volume Forecast ---")
    print(f"Exposure (location-adjusted) : {prediction['exposure']:,.1f}")
    print(f"Category match factor        : {prediction['category_match']:.3f}")
    print(f"In-store conversion          : {prediction['in_store_conversion']:.3f}")
    print(f"Order conversion             : {prediction['order_conversion']:.3f}")
    print(f"Platform subsidy rate        : {prediction['platform_subsidy_rate']:.1%}")
    print(f"Price elasticity             : {prediction['price_elasticity']:.2f}")
    print(f"Category influence factor    : {prediction['category_influence_factor']:.2f}")
    print("\n--- Fluctuation Curves (orders/day) ---")
    print(f"Weekday : {prediction['weekday_orders']:,.1f}")
    print(f"Weekend : {prediction['weekend_orders']:,.1f}")
    print(f"Holiday : {prediction['holiday_orders']:,.1f}")
    print("\n--- Key Performance Indicators ---")
    print(f"Average daily orders : {analysis['predicted_daily_orders']:,.1f}")
    print(f"Customer unit price  : {analysis['avg_item_price']:,.2f}")
    print(f"Gross profit margin  : {analysis['gross_profit_margin']:.1f}%")
    print(f"Monthly net profit   : {analysis['net_profit']:,.0f}")
    print(f"Payback period       : {format_payback(analysis['payback_period_months'])}")


class StoreForecastingCLI:
    """Menu-driven application holding the current project and its results."""

    def __init__(self) -> None:
        self.project: Project | None = None

    # ------------------------------------------------------------------ helpers
    def _require_project(self) -> Project:
        if self.project is None:
            raise ValueError("No project is loaded. Create, load or import a project first.")
        return self.project

    def _refresh(self) -> tuple[dict, dict]:
        project = self._require_project()
        prediction = predict_daily_orders(project)
        analysis = analyze_costs_and_profits(project, prediction)
        return prediction, analysis

    # ------------------------------------------------------------------ actions
    def create_project(self) -> None:
        print("\n=== Create a new store project ===")
        name = _input("Store name")
        if not name:
            raise ValueError("Store name is required.")
        city = _input("City")
        area = _input("Region / area")
        circle = _input("Business circle type", "commercial").lower()
        if circle not in BUSINESS_CIRCLE_TYPES:
            print(f"  Note: '{circle}' is not a standard type ({', '.join(BUSINESS_CIRCLE_TYPES)}).")
        longitude = _ask_float("Longitude", FIELD_RANGES["longitude"], float(DEFAULTS["longitude"]))
        latitude = _ask_float("Latitude", FIELD_RANGES["latitude"], float(DEFAULTS["latitude"]))
        categories = parse_categories(
            _input("Category composition, e.g. Rice Bowls:0.5,Noodles:0.3,Drinks:0.2", "Main Dishes:1")
        )

        values: dict[str, float] = {}
        for field, label in NUMERIC_PROMPTS:
            hint = ""
            if field in BENCHMARKS:
                low, high = BENCHMARKS[field]
                hint = f" | benchmark {low:g}-{high:g}"
            values[field] = _ask_float(label + hint, FIELD_RANGES[field], float(DEFAULTS[field]))

        project = Project(
            name=name,
            city=city,
            area=area,
            business_circle_type=circle,
            longitude=longitude,
            latitude=latitude,
            categories=categories,
            **values,
        )
        errors, warnings = validate_project(project)
        for warning in warnings:
            print(f"  Warning: {warning}")
        if errors:
            raise ValueError("Invalid project: " + "; ".join(errors))

        self.project = project
        print(f"Project '{name}' created.")
        if _ask_yes_no("Save this project as JSON now?", True):
            print(f"Saved to {save_project(project)}")

    def load_project_action(self) -> None:
        files = list_project_files()
        if files:
            print(f"Saved projects in {PROJECTS_DIR}:")
            for index, path in enumerate(files, 1):
                print(f"  {index}. {path.stem}")
        else:
            print(f"No saved projects found in {PROJECTS_DIR}")
        choice = _input("Enter a project number, a name, or a JSON path")
        if not choice:
            return
        if choice.isdigit() and files:
            index = int(choice)
            if not 1 <= index <= len(files):
                raise ValueError("Project number out of range.")
            target: str = str(files[index - 1])
        else:
            target = choice
        self.project = load_project(target)
        print(f"Loaded project '{self.project.name}'.")

    def save_project_action(self) -> None:
        project = self._require_project()
        errors, warnings = validate_project(project)
        for warning in warnings:
            print(f"  Warning: {warning}")
        if errors:
            raise ValueError("Cannot save invalid project: " + "; ".join(errors))
        print(f"Saved to {save_project(project)}")

    def import_csv_action(self) -> None:
        raw_path = _input("CSV file path", str(TEMPLATE_CSV))
        projects, messages = import_projects_from_csv(raw_path)
        for message in messages:
            print(f"  {message}")
        if not projects:
            print("No valid projects were imported.")
            return

        print(f"\nImported {len(projects)} project(s). Key metrics:")
        header = (
            f"{'Store':<20}{'City':<12}{'Orders/day':>12}{'Unit price':>12}"
            f"{'Net profit/mo':>16}  Payback"
        )
        print(header)
        print("-" * len(header))
        for project in projects:
            prediction = predict_daily_orders(project)
            analysis = analyze_costs_and_profits(project, prediction)
            print(
                f"{project.name[:19]:<20}{project.city[:11]:<12}"
                f"{analysis['predicted_daily_orders']:>12,.1f}"
                f"{analysis['avg_item_price']:>12,.2f}"
                f"{analysis['net_profit']:>16,.0f}  "
                f"{format_payback(analysis['payback_period_months'])}"
            )

        if _ask_yes_no("Save imported projects as JSON files?", True):
            for project in projects:
                print(f"  Saved {save_project(project)}")
        if _ask_yes_no("Set the first imported project as the current project?", True):
            self.project = projects[0]
            print(f"Current project: '{self.project.name}'")

    def adjust_simulation(self) -> None:
        settings = simulation_settings
        print("\nCurrent simulation parameters:")
        print(f"  Platform subsidy rate      : {settings.platform_subsidy_rate:.2%}")
        print(f"  Price elasticity           : {settings.price_elasticity:.2f}")
        print(f"  Category influence factor  : {settings.category_influence_factor:.2f}")
        settings.platform_subsidy_rate = _ask_float(
            "Platform subsidy rate", (0.0, 0.5), settings.platform_subsidy_rate
        )
        settings.price_elasticity = _ask_float(
            "Price elasticity coefficient", (0.0, 5.0), settings.price_elasticity
        )
        settings.category_influence_factor = _ask_float(
            "Category influence factor", (0.5, 1.5), settings.category_influence_factor
        )
        print("Simulation parameters updated.")

    def show_forecast(self) -> None:
        prediction, analysis = self._refresh()
        _print_kpis(prediction, analysis)

    def show_cost_analysis(self) -> None:
        project = self._require_project()
        prediction, analysis = self._refresh()
        print("\n--- Cost Structure (monthly) ---")
        classification = analysis["cost_classification"]
        for item, amount in analysis["cost_breakdown"].items():
            if item in classification["fixed"]:
                kind = "fixed"
            elif item in classification["variable"]:
                kind = "variable"
            else:
                kind = "income"
            print(f"{item.replace('_', ' '):<26}{kind:<10}{amount:>14,.0f}")
        print(f"\nVariable cost per order : {analysis['variable_cost_per_order']:,.2f}")
        print(f"Contribution per order  : {analysis['contribution_per_order']:,.2f}")
        print(f"Break-even volume       : {format_break_even(analysis['break_even_daily_orders'])}")
        print("\n--- Category contribution (monthly) ---")
        for name, value in analysis["category_contribution"].items():
            print(f"{name:<24}{value:>14,.0f}")
        print("\n--- Tier notes ---")
        for note in analysis["tier_notes"]:
            print(f"- {note}")
        chart = build_break_even_chart(project, analysis)
        print(f"\nBreak-even chart saved to: {chart}")

    def show_sensitivity(self) -> None:
        project = self._require_project()
        _, analysis = self._refresh()
        result = perform_sensitivity_analysis(project, analysis)
        print("\n--- Sensitivity ranking (net profit impact per +10% change) ---")
        for rank, (name, value) in enumerate(result["sensitivity_analysis"], 1):
            print(f"{rank:>2}. {name:<26}{value:>+10.2f}%")
        print("\n--- Suggestions ---")
        for index, text in enumerate(result["suggestions"], 1):
            print(f"{index}. {text}")

    def export_report(self) -> None:
        project = self._require_project()
        _, analysis = self._refresh()
        path = generate_md_report(project, analysis)
        print(f"Feasibility report written to: {path}")

    # ------------------------------------------------------------------ loop
    def run(self) -> int:
        handlers = {
            "1": self.create_project,
            "2": self.load_project_action,
            "3": self.save_project_action,
            "4": self.import_csv_action,
            "5": self.adjust_simulation,
            "6": self.show_forecast,
            "7": self.show_cost_analysis,
            "8": self.show_sensitivity,
            "9": self.export_report,
        }
        while True:
            print(MENU)
            if self.project is not None:
                print(f"Current project: {self.project.name}")
            choice = _input("Select an option")
            if choice == "0":
                print("Goodbye.")
                return 0
            handler = handlers.get(choice)
            if handler is None:
                print("Unknown option, please try again.")
                continue
            try:
                handler()
            except (ValueError, FileNotFoundError, OSError, KeyError) as exc:
                print(f"Error: {exc}")


def main() -> int:
    """Run the interactive application and return an exit code."""
    try:
        return StoreForecastingCLI().run()
    except (EOFError, KeyboardInterrupt):
        print("\nExiting.")
        return 0
