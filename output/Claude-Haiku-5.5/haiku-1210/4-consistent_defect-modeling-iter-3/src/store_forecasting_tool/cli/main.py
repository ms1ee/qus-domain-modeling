"""Interactive command-line interface for the store forecasting system."""
from __future__ import annotations

from typing import Dict, List, Optional

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.csv_importer import extract_key_metrics, import_projects_from_csv
from ..core.project_models import PARAMETER_ORDER, Project, parse_categories, parse_cost_tiers
from ..core.project_storage import list_project_files, load_project, save_project
from ..core.validation import VALUE_RANGES, check_value_range, validate_project
from ..paths import PROJECTS_DIR, TEMPLATE_PATH
from .report_generator import generate_md_report, save_break_even_chart

BUSINESS_CIRCLE_TYPES = [
    "commercial",
    "office",
    "residential",
    "campus",
    "tourist",
    "transport_hub",
    "mixed",
]

MAIN_MENU = """
==== Satellite Store Business Planning & Forecasting ====
 1. Create new project
 2. Load project from JSON
 3. Save current project
 4. Import projects from CSV (template: src/data/template.csv)
 5. Run order forecast and cost analysis
 6. Adjust operational variables
 7. Export feasibility report (Markdown)
 8. List saved projects
 0. Exit
"""


def _read(prompt: str) -> str:
    return input(prompt).strip()


def _confirm(prompt: str) -> bool:
    return _read(f"{prompt} [y/N]: ").lower() in ("y", "yes")


def _ask_text(label: str, default: Optional[str] = None) -> str:
    while True:
        suffix = f" [{default}]" if default else ""
        raw = _read(f"{label}{suffix}: ")
        if raw:
            return raw
        if default:
            return default
        print("  A value is required.")


def _ask_choice(label: str, choices: List[str], default: str) -> str:
    print(f"  {label} options: " + ", ".join(f"{i}={c}" for i, c in enumerate(choices, start=1)))
    while True:
        raw = _ask_text(label, default).lower()
        if raw in choices:
            return raw
        if raw.isdigit() and 1 <= int(raw) <= len(choices):
            return choices[int(raw) - 1]
        print("  Invalid choice.")


def _ask_number(label: str, name: str, default: float) -> float:
    while True:
        raw = _read(f"{label} [{default:g}]: ")
        if raw == "":
            value = float(default)
        else:
            try:
                value = float(raw)
            except ValueError:
                print("  Please enter a number.")
                continue
        problem = check_value_range(name, value)
        if problem:
            print(f"  {problem}")
            continue
        return value


def _ask_categories(default: Dict[str, float]) -> Dict[str, float]:
    default_text = ", ".join(f"{k}:{v:.2f}" for k, v in default.items())
    print("  Enter category proportions as name:ratio, comma separated (normalised to 1).")
    while True:
        raw = _read(f"Category proportions [{default_text}]: ")
        if not raw:
            return dict(default)
        try:
            return parse_categories(raw)
        except ValueError as exc:
            print(f"  {exc}")


def _format_months(value: float) -> str:
    if value == float("inf"):
        return "never pays back"
    return f"{value:.1f} months"


def _format_orders(value: float) -> str:
    if value == float("inf"):
        return "not achievable"
    return f"{value:.1f} orders/day"


def _new_project_from_prompts() -> Project:
    print("\n== New store project ==")
    name = _ask_text("Store / project name", "Demo Store")
    city = _ask_text("City", "Shanghai")
    area = _ask_text("Region / area", "Pudong")
    circle = _ask_choice("Business district type", BUSINESS_CIRCLE_TYPES, "commercial")
    longitude = _ask_number("Longitude", "longitude", 121.47)
    latitude = _ask_number("Latitude", "latitude", 31.23)
    categories = _ask_categories({"Staple": 0.5, "Snacks": 0.3, "Drinks": 0.2})
    avg_item_price = _ask_number("Average item price", "avg_item_price", 35.0)
    daily_customers = _ask_number("Daily passing customers (traffic)", "daily_customers", 6000)
    conversion_rate = _ask_number("In-store conversion rate (0-1)", "conversion_rate", 0.25)
    ingredient = _ask_number("Ingredient cost ratio (0-1)", "ingredient_cost_ratio", 0.30)
    packaging = _ask_number("Packaging cost ratio (0-1)", "packaging_cost_ratio", 0.03)
    rent = _ask_number("Monthly rent", "monthly_rent", 20000)
    labor = _ask_number("Monthly core personnel salaries", "monthly_labor_cost", 30000)
    marketing = _ask_number("Monthly promotion expenses", "monthly_marketing_cost", 4000)
    commission = _ask_number("Platform commission rate (0-1)", "commission_rate", 0.15)
    platform_fee = _ask_number("Platform service fee rate (0-1)", "platform_fee_rate", 0.05)
    investment = _ask_number("Initial investment", "initial_investment", 500000)
    return Project(
        name=name,
        city=city,
        area=area,
        business_circle_type=circle,
        longitude=longitude,
        latitude=latitude,
        categories=categories,
        avg_item_price=avg_item_price,
        daily_customers=daily_customers,
        conversion_rate=conversion_rate,
        ingredient_cost_ratio=ingredient,
        packaging_cost_ratio=packaging,
        monthly_rent=rent,
        monthly_labor_cost=labor,
        monthly_marketing_cost=marketing,
        commission_rate=commission,
        platform_fee_rate=platform_fee,
        initial_investment=investment,
    )


class ForecastCLI:
    """Stateful interactive session holding the current project and results."""

    def __init__(self) -> None:
        self.project: Optional[Project] = None
        self.prediction: Optional[Dict] = None
        self.results: Optional[Dict] = None

    # ----- main loop -------------------------------------------------------
    def run(self) -> int:
        print("Satellite Store Business Planning and Forecasting System")
        while True:
            print(MAIN_MENU)
            try:
                choice = _read("Select an option: ")
                if choice == "0":
                    print("Goodbye.")
                    return 0
                handler = {
                    "1": self.create_project,
                    "2": self.load_project,
                    "3": self.save_project,
                    "4": self.import_csv,
                    "5": self.run_analysis,
                    "6": self.adjust_variables,
                    "7": self.export_report,
                    "8": self.list_projects,
                }.get(choice)
                if handler is None:
                    print("Unknown option.")
                else:
                    handler()
            except (EOFError, KeyboardInterrupt):
                print()
                return 0

    def _require_project(self) -> bool:
        if self.project is None:
            print("No project is loaded. Create, load or import a project first.")
            return False
        return True

    def _set_project(self, project: Project) -> None:
        self.project = project
        self.prediction = None
        self.results = None

    # ----- project management ---------------------------------------------
    def create_project(self) -> None:
        while True:
            project = _new_project_from_prompts()
            errors, warnings = validate_project(project)
            if errors:
                print("Input errors:")
                for error in errors:
                    print(f"  - {error}")
                if _confirm("Re-enter the project values?"):
                    continue
                return
            self._print_messages("Warnings", warnings)
            self._set_project(project)
            print(f"Project '{project.name}' created.")
            if _confirm("Save the project to src/data/projects now?"):
                path = save_project(project)
                print(f"Saved to {path}")
            return

    def load_project(self) -> None:
        files = list_project_files()
        if files:
            print("Saved projects:")
            for index, path in enumerate(files, start=1):
                print(f"  {index}. {path.name}")
        raw = _read("Enter a project number or JSON file path: ")
        if not raw:
            return
        try:
            if raw.isdigit() and files:
                path = files[int(raw) - 1]
            else:
                path = raw
            project = load_project(path)
        except (OSError, ValueError, KeyError, IndexError) as exc:
            print(f"Could not load project: {exc}")
            return
        self._set_project(project)
        print(f"Loaded project '{project.name}' from {project.file_path}")

    def save_project(self) -> None:
        if not self._require_project():
            return
        path = save_project(self.project)  # type: ignore[arg-type]
        print(f"Project saved to {path}")

    def list_projects(self) -> None:
        files = list_project_files()
        if not files:
            print(f"No saved projects in {PROJECTS_DIR}.")
            return
        for path in files:
            print(f"  - {path.name}")

    def import_csv(self) -> None:
        raw = _read(f"CSV file path [{TEMPLATE_PATH}]: ")
        path = raw or str(TEMPLATE_PATH)
        try:
            projects, errors = import_projects_from_csv(path)
        except Exception as exc:  # noqa: BLE001 - report any file/parse problem to the user
            print(f"CSV import failed: {exc}")
            return
        self._print_messages("Row errors (skipped)", errors)
        if not projects:
            print("No valid projects were imported.")
            return
        for index, project in enumerate(projects, start=1):
            metrics = extract_key_metrics(project)
            print(f"\n[{index}] {metrics['name']} | {metrics['city']} / {metrics['area']} | "
                  f"{metrics['business_circle_type']}")
            print(f"    traffic={metrics['daily_customers']:.0f}, price={metrics['avg_item_price']:.2f}, "
                  f"conversion={metrics['conversion_rate']:.2%}, categories={metrics['category_count']}")
        if _confirm("Save all imported projects to src/data/projects?"):
            for project in projects:
                save_project(project)
            print(f"Saved {len(projects)} project(s).")
        choice = _read(f"Select project to work on [1-{len(projects)}, default 1]: ") or "1"
        if choice.isdigit() and 1 <= int(choice) <= len(projects):
            self._set_project(projects[int(choice) - 1])
            print(f"Current project: {self.project.name}")  # type: ignore[union-attr]

    # ----- analysis --------------------------------------------------------
    def run_analysis(self) -> None:
        if not self._require_project():
            return
        project = self.project  
        self.prediction = predict_daily_orders(project)  
        results = analyze_costs_and_profits(project, self.prediction)  
        results.update(perform_sensitivity_analysis(project, results))  
        self.results = results
        self._print_results()

    def _print_results(self) -> None:
        r = self.results
        if r is None:
            return
        print("\n--- Key performance indicators ---")
        print(f"Average daily order volume : {r['predicted_daily_orders']:.1f} orders")
        print(f"Customer unit price        : {r['avg_item_price']:.2f}")
        print(f"Gross profit margin        : {r['gross_profit_margin'] * 100:.2f}%")
        print(f"Net profit (monthly)       : {r['net_profit']:,.2f}")
        print(f"Payback period             : {_format_months(r['payback_period_months'])}")

        print("\n--- Break-even analysis ---")
        print(f"Break-even average daily orders : {_format_orders(r['break_even_daily_orders'])}")
        be_revenue = r["break_even_monthly_revenue"]
        print(f"Break-even monthly revenue      : "
              f"{'not achievable' if be_revenue == float('inf') else f'{be_revenue:,.2f}'}")
        print(f"Fixed costs per month           : {r['fixed_costs_monthly']:,.2f}")
        print(f"Contribution per order          : {r['contribution_per_order']:,.2f}")

        print("\n--- Sensitivity ranking (impact degree) ---")
        for rank, (name, impact) in enumerate(r["sensitivity_analysis"], start=1):
            print(f"  {rank:2d}. {name:<28} {impact * 100:6.2f}%")

        print("\n--- Improvement suggestions ---")
        for index, suggestion in enumerate(r["suggestions"], start=1):
            print(f"  {index}. {suggestion}")

    # ----- variable adjustment --------------------------------------------
    def adjust_variables(self) -> None:
        if not self._require_project():
            return
        while True:
            print("\n== Adjust operational variables ==")
            print("  1. Edit a numeric parameter")
            print("  2. Edit category proportions")
            print("  3. Edit bulk-purchase cost tiers")
            print("  0. Back")
            choice = _read("Select: ")
            if choice == "0":
                return
            if choice == "1":
                self._edit_numeric_parameter()
            elif choice == "2":
                self._edit_categories()
            elif choice == "3":
                self._edit_cost_tiers()
            else:
                print("Unknown option.")

    def _edit_numeric_parameter(self) -> None:
        project = self.project
        for index, parameter in enumerate(PARAMETER_ORDER, start=1):
            print(f"  {index:2d}. {parameter:<28} current: {float(getattr(project, parameter)):g}")  # type: ignore[arg-type]
        raw = _read("Parameter number: ")
        if not raw.isdigit() or not 1 <= int(raw) <= len(PARAMETER_ORDER):
            print("Invalid parameter number.")
            return
        parameter = PARAMETER_ORDER[int(raw) - 1]
        current = float(getattr(project, parameter))  # type: ignore[arg-type]
        new_value = _ask_number(f"New value for {parameter}", parameter, current)
        setattr(project, parameter, new_value)  # type: ignore[arg-type]
        self._after_edit()

    def _edit_categories(self) -> None:
        project = self.project
        new_categories = _ask_categories(dict(project.categories))  # type: ignore[union-attr]
        project.categories = new_categories  # type: ignore[union-attr]
        self._after_edit()

    def _edit_cost_tiers(self) -> None:
        project = self.project
        current = ", ".join(f"{t:g}:{r:g}" for t, r in project.cost_tiers)  # type: ignore[union-attr]
        print("  Format: monthly_orders:discount, e.g. 6000:0.03, 12000:0.06 (blank to clear)")
        raw = _read(f"Cost tiers [{current}]: ")
        if raw == "" and current == "":
            return
        if raw == "":
            project.cost_tiers = []  # type: ignore[union-attr]
        else:
            try:
                project.cost_tiers = parse_cost_tiers(raw)  # type: ignore[union-attr]
            except ValueError as exc:
                print(f"  {exc}")
                return
        self._after_edit()

    def _after_edit(self) -> None:
        project = self.project
        project.touch()  # type: ignore[union-attr]
        errors, warnings = validate_project(project)  # type: ignore[arg-type]
        self._print_messages("Input errors", errors)
        self._print_messages("Warnings", warnings)
        self.prediction = None
        self.results = None
        print("Variable updated. Run the analysis again to refresh results.")

    # ----- reporting -------------------------------------------------------
    def export_report(self) -> None:
        if not self._require_project():
            return
        if self.results is None:
            self.run_analysis()
            if self.results is None:
                return
        report_path = generate_md_report(self.project, self.results)  # type: ignore[arg-type]
        print(f"Markdown feasibility report written to: {report_path}")
        print(f"Break-even chart written to: {save_break_even_chart_path(self.project)}")  # type: ignore[arg-type]

    @staticmethod
    def _print_messages(title: str, messages: List[str]) -> None:
        if not messages:
            return
        print(f"{title}:")
        for message in messages:
            print(f"  - {message}")


def save_break_even_chart_path(project: Project) -> str:
    """Path of the break-even chart written by the report generator."""
    from ..paths import EVALUATION_DIR

    return str(EVALUATION_DIR / f"{project.name}_break_even_chart.png")


def main() -> int:
    """Run the interactive command-line session."""
    return ForecastCLI().run()


if __name__ == "__main__":
    raise SystemExit(main())
