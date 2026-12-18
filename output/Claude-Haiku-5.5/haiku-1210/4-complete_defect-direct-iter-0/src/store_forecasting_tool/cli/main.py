"""Interactive command-line interface for the store planning tool."""
from __future__ import annotations

import sys
from typing import Callable, Dict, List, Optional, Tuple

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..analysis.scenario import get_scenario
from ..core.csv_importer import import_projects_from_csv, summarize_projects
from ..core.paths import TEMPLATE_CSV
from ..core.project_models import FLOAT_FIELDS, TEXT_FIELDS, Project, parse_category_text
from ..core.project_store import list_projects, load_project, save_project
from ..core.validators import check_range, validate_project
from .report_generator import generate_md_report

FIELD_LABELS: Dict[str, str] = {
    "name": "Store name",
    "city": "City",
    "area": "Region / area",
    "business_circle_type": "Business district type (commercial/office/residential/...)",
    "longitude": "Longitude",
    "latitude": "Latitude",
    "avg_item_price": "Average item price (CNY)",
    "daily_customers": "Daily potential customers",
    "conversion_rate": "Order conversion rate (0-1)",
    "ingredient_cost_ratio": "Ingredient cost ratio (0-1)",
    "packaging_cost_ratio": "Packaging cost ratio (0-1)",
    "monthly_rent": "Monthly rent (CNY)",
    "monthly_labor_cost": "Monthly core labor cost (CNY)",
    "monthly_marketing_cost": "Monthly marketing cost (CNY)",
    "commission_rate": "Delivery commission rate (0-1)",
    "platform_fee_rate": "Platform fee rate (0-1)",
    "initial_investment": "Initial investment (CNY)",
}

EDITABLE_FIELDS: List[str] = list(TEXT_FIELDS) + list(FLOAT_FIELDS) + ["categories"]


def _ask(prompt: str, default: Optional[str] = None) -> str:
    suffix = f" [{default}]" if default is not None and default != "" else ""
    raw = input(f"{prompt}{suffix}: ").strip()
    if raw == "" and default is not None:
        return default
    return raw


def _ask_float(label: str, default: float, field_name: Optional[str] = None) -> float:
    while True:
        raw = _ask(label, f"{default:g}")
        try:
            value = float(raw)
        except ValueError:
            print("  Please enter a number.")
            continue
        if field_name is not None:
            message = check_range(field_name, value)
            if message:
                print(f"  {message}")
                continue
        return value


def _ask_category_mix(default: Dict[str, float]) -> Dict[str, float]:
    default_text = ",".join(f"{k}:{v:g}" for k, v in default.items())
    while True:
        raw = _ask("Category mix as name:ratio pairs (e.g. main_meal:0.5,beverage:0.3,snack:0.2)", default_text)
        try:
            mix = parse_category_text(raw)
        except ValueError as exc:
            print(f"  {exc}")
            continue
        total = sum(mix.values())
        if total <= 0:
            print("  Category ratios must sum to a positive value.")
            continue
        if abs(total - 1.0) > 0.01:
            print(f"  Ratios sum to {total:.2f}; they will be normalised to 100%.")
            mix = {k: v / total for k, v in mix.items()}
        return mix


def _fmt(value: float) -> str:
    if isinstance(value, float) and value == float("inf"):
        return "never / not reachable"
    if isinstance(value, float):
        return f"{value:,.2f}"
    return str(value)


def _print_rows(rows: List[Tuple[str, object]]) -> None:
    width = max((len(label) for label, _ in rows), default=10)
    for label, value in rows:
        print(f"  {label.ljust(width)} : {_fmt(value) if isinstance(value, float) else value}")


class ConsoleApp:
    """Menu-driven application holding the current project."""

    MENU = (
        "1. Create new project",
        "2. Load project",
        "3. Save current project",
        "4. Edit project parameters",
        "5. Validate current project",
        "6. Order volume forecast",
        "7. Cost & profit analysis (KPIs, break-even, sensitivity)",
        "8. Scenario settings (subsidy, elasticity, category factor)",
        "9. Bulk import from CSV",
        "10. Export Markdown feasibility report",
        "0. Exit",
    )

    def __init__(self) -> None:
        self.project: Optional[Project] = None
        self.actions: Dict[str, Callable[[], None]] = {
            "1": self.create_project,
            "2": self.load_project,
            "3": self.save_project,
            "4": self.edit_project,
            "5": self.validate_current,
            "6": self.show_forecast,
            "7": self.show_analysis,
            "8": self.scenario_settings,
            "9": self.bulk_import,
            "10": self.export_report,
        }

    def run(self) -> int:
        print("Satellite Store Business Planning and Forecasting System")
        try:
            while True:
                print()
                for line in self.MENU:
                    print(line)
                if self.project is not None:
                    print(f"[Current project: {self.project.name}]")
                choice = _ask("Select an option", "0")
                if choice in ("0", "q", "quit", "exit"):
                    print("Goodbye.")
                    return 0
                action = self.actions.get(choice)
                if action is None:
                    print("Unknown option.")
                    continue
                try:
                    action()
                except (OSError, ValueError) as exc:
                    print(f"Error: {exc}")
        except (EOFError, KeyboardInterrupt):
            print("\nExiting.")
            return 0

    def _require_project(self) -> Optional[Project]:
        if self.project is None:
            print("No project is loaded. Create, load or import a project first.")
        return self.project

    def create_project(self) -> None:
        defaults = Project()
        print("Enter store parameters (press Enter to accept defaults).")
        values: Dict[str, object] = {"name": _ask(FIELD_LABELS["name"], defaults.name)}
        for field_name in ("city", "area", "business_circle_type"):
            values[field_name] = _ask(FIELD_LABELS[field_name], str(getattr(defaults, field_name)))
        for field_name in FLOAT_FIELDS:
            values[field_name] = _ask_float(FIELD_LABELS[field_name],
                                            float(getattr(defaults, field_name)), field_name)
        values["categories"] = _ask_category_mix(defaults.categories)
        self.project = Project(**values)  # type: ignore[arg-type]
        print(f"Project '{self.project.name}' created (not yet saved).")

    def load_project(self) -> None:
        names = list_projects()
        if not names:
            print("No saved projects found in src/data/projects/.")
            return
        for index, name in enumerate(names, start=1):
            print(f"  {index}. {name}")
        choice = _ask("Project number or name", "1")
        target = names[int(choice) - 1] if choice.isdigit() and 1 <= int(choice) <= len(names) else choice
        self.project = load_project(target)
        print(f"Loaded project '{self.project.name}'.")

    def save_project(self) -> None:
        project = self._require_project()
        if project is None:
            return
        path = save_project(project)
        print(f"Saved to {path}")

    def edit_project(self) -> None:
        project = self._require_project()
        if project is None:
            return
        for index, field_name in enumerate(EDITABLE_FIELDS, start=1):
            current = project.categories if field_name == "categories" else getattr(project, field_name)
            print(f"  {index:2d}. {FIELD_LABELS.get(field_name, 'Categories (name:ratio)')}: {current}")
        choice = _ask("Parameter number to edit (Enter to cancel)", "")
        if not choice.isdigit() or not 1 <= int(choice) <= len(EDITABLE_FIELDS):
            return
        field_name = EDITABLE_FIELDS[int(choice) - 1]
        if field_name == "categories":
            project.categories = _ask_category_mix(project.categories)
        elif field_name in TEXT_FIELDS:
            setattr(project, field_name, _ask(FIELD_LABELS[field_name], str(getattr(project, field_name))))
        else:
            setattr(project, field_name,
                    _ask_float(FIELD_LABELS[field_name], float(getattr(project, field_name)), field_name))
        print("Parameter updated.")

    def validate_current(self) -> None:
        project = self._require_project()
        if project is None:
            return
        result = validate_project(project)
        print("Errors:" if result.errors else "Errors: none")
        for message in result.errors:
            print(f"  - {message}")
        print("Warnings:" if result.warnings else "Warnings: none")
        for message in result.warnings:
            print(f"  - {message}")
        print("Industry benchmarks:")
        for note in result.benchmark_notes:
            print(f"  - {note}")

    def _analyze(self, project: Project) -> Tuple[dict, dict]:
        prediction = predict_daily_orders(project)
        results = analyze_costs_and_profits(project, prediction)
        results.update(perform_sensitivity_analysis(project, results))
        return prediction, results

    def show_forecast(self) -> None:
        project = self._require_project()
        if project is None:
            return
        prediction = predict_daily_orders(project)
        print("Order volume forecast:")
        _print_rows([
            ("Exposure rate", f"{prediction['exposure_rate']:.2%}"),
            ("Exposed customers / day", prediction["exposed_customers"]),
            ("Category match index", prediction["category_match_index"]),
            ("In-store conversion rate", f"{prediction['in_store_conversion_rate']:.2%}"),
            ("Order conversion rate", f"{prediction['order_conversion_rate']:.2%}"),
            ("Subsidy demand uplift", f"{prediction['subsidy_order_uplift']:.3f}x"),
            ("Predicted daily orders", prediction["predicted_daily_orders"]),
            ("Weekday orders / day", prediction["weekday_orders"]),
            ("Weekend orders / day", prediction["weekend_orders"]),
            ("Holiday orders / day", prediction["holiday_orders"]),
        ])
        print("Daily fluctuation curve:")
        for day, value in prediction["daily_fluctuation_curve"].items():
            print(f"  {day}: {value:,.1f}")

    def show_analysis(self) -> None:
        project = self._require_project()
        if project is None:
            return
        _, results = self._analyze(project)
        print("Key performance indicators:")
        _print_rows([
            ("Average daily orders", results["predicted_daily_orders"]),
            ("Customer unit price (CNY)", results["avg_item_price"]),
            ("Gross profit margin", f"{results['gross_profit_margin']:.2%}"),
            ("Monthly revenue (CNY)", results["monthly_revenue"]),
            ("Monthly net profit (CNY)", results["net_profit"]),
            ("Payback period (months)", results["payback_period_months"]),
            ("Break-even daily orders", results["break_even_daily_orders"]),
            ("Safety margin", f"{results['safety_margin']:.2%}"),
        ])
        print("Sensitivity ranking (change in net profit for +10% factor change):")
        for rank, (name, value) in enumerate(results["sensitivity_analysis"], start=1):
            print(f"  {rank}. {name}: {value:+.2%}")
        print("Suggestions:")
        for suggestion in results["suggestions"]:
            print(f"  - {suggestion}")

    def scenario_settings(self) -> None:
        scenario = get_scenario()
        print("Current scenario settings:")
        _print_rows([
            ("Platform subsidy rate", f"{scenario.subsidy_rate:.2%}"),
            ("Price elasticity", scenario.price_elasticity),
            ("Category influence factor", scenario.category_influence_factor),
        ])
        subsidy = _ask_float("Platform subsidy rate (0-0.5)", scenario.subsidy_rate * 100) / 100.0
        elasticity = _ask_float("Price elasticity coefficient (0.1-5)", scenario.price_elasticity)
        factor = _ask_float("Category influence factor (0.1-3)", scenario.category_influence_factor)
        previous = (scenario.subsidy_rate, scenario.price_elasticity, scenario.category_influence_factor)
        scenario.subsidy_rate = subsidy
        scenario.price_elasticity = elasticity
        scenario.category_influence_factor = factor
        try:
            scenario.validate()
        except ValueError as exc:
            scenario.subsidy_rate, scenario.price_elasticity, scenario.category_influence_factor = previous
            print(f"Settings rejected: {exc}")
            return
        print("Scenario settings updated.")

    def bulk_import(self) -> None:
        path = _ask("CSV file path", str(TEMPLATE_CSV))
        projects, messages = import_projects_from_csv(path)
        for message in messages:
            print(message)
        if not projects:
            print("No stores were imported.")
            return
        summary = summarize_projects(projects)
        print("Key metrics extracted from import:")
        _print_rows([(key, value) for key, value in summary.items()])
        if _ask("Save imported stores as project files? (y/n)", "y").lower().startswith("y"):
            for project in projects:
                print(f"Saved {save_project(project)}")
        for index, project in enumerate(projects, start=1):
            print(f"  {index}. {project.name}")
        choice = _ask("Store number to set as current project (0 to skip)", "1")
        if choice.isdigit() and 1 <= int(choice) <= len(projects):
            self.project = projects[int(choice) - 1]
            print(f"Current project: {self.project.name}")

    def export_report(self) -> None:
        project = self._require_project()
        if project is None:
            return
        _, results = self._analyze(project)
        path = generate_md_report(project, results)
        print(f"Report written to {path}")


def main(argv: Optional[List[str]] = None) -> int:
    """Entry point for the command-line application."""
    return ConsoleApp().run()


if __name__ == "__main__":
    sys.exit(main())
