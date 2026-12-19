"""Interactive command-line interface for the forecasting system."""

from __future__ import annotations

from ..analysis.cost_analyzer import (
    analyze_costs_and_profits,
    describe_payback,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import predict_daily_orders
from ..core.csv_importer import TEMPLATE_PATH, import_projects_from_csv
from ..core.project_io import list_saved_projects, load_project, save_project
from ..core.project_models import DEFAULT_SCENARIO, Project, parse_category_text
from ..core.validators import SCENARIO_RANGES, has_errors, validate_project
from .report_generator import EVALUATION_DIR, generate_md_report

MENU = """
========== Satellite Store Planning & Forecasting ==========
 1. Create new project
 2. Load project (JSON)
 3. Save current project (JSON)
 4. Import projects from CSV
 5. Adjust scenario parameters (subsidy, elasticity, category factor)
 6. Edit category structure
 7. Run forecast and cost/profit analysis
 8. Show validation checks
 9. Export feasibility report (Markdown)
 0. Exit
============================================================"""

TEXT_PROMPTS = [
    ("name", "Store name"),
    ("city", "City"),
    ("area", "Region / area"),
    ("business_circle_type", "Business district type (e.g. commercial, office, residential, university, transport hub)"),
]
NUMBER_PROMPTS = [
    ("longitude", "Longitude", -180.0, 180.0),
    ("latitude", "Latitude", -90.0, 90.0),
    ("avg_item_price", "Average item price", 0.0, None),
    ("daily_customers", "Daily passing customers", 0.0, None),
    ("conversion_rate", "Order conversion rate (0-1)", 0.0, 1.0),
    ("ingredient_cost_ratio", "Ingredient cost ratio (0-1)", 0.0, 1.0),
    ("packaging_cost_ratio", "Packaging cost ratio (0-1)", 0.0, 1.0),
    ("monthly_rent", "Monthly rent", 0.0, None),
    ("monthly_labor_cost", "Monthly labor cost", 0.0, None),
    ("monthly_marketing_cost", "Monthly marketing cost", 0.0, None),
    ("commission_rate", "Platform commission rate (0-1)", 0.0, 1.0),
    ("platform_fee_rate", "Platform service fee rate (0-1)", 0.0, 1.0),
    ("initial_investment", "Initial investment", 0.0, None),
]


def _print_table(headers: list[str], rows: list[list[object]]) -> None:
    texts = [[str(c) for c in row] for row in rows]
    widths = [len(h) for h in headers]
    for row in texts:
        for i, cell in enumerate(row):
            widths[i] = max(widths[i], len(cell))
    print("  " + "  ".join(h.ljust(widths[i]) for i, h in enumerate(headers)))
    print("  " + "  ".join("-" * widths[i] for i in range(len(headers))))
    for row in texts:
        print("  " + "  ".join(cell.ljust(widths[i]) for i, cell in enumerate(row)))


def _compute_base(project: Project) -> dict:
    prediction = predict_daily_orders(project)
    result = analyze_costs_and_profits(project, prediction)
    result["forecast_details"] = prediction
    return result


def _compute_full(project: Project) -> dict:
    result = _compute_base(project)
    result.update(perform_sensitivity_analysis(project, result))
    return result


class ForecastingCLI:
    """Menu-driven session holding the current project and its latest analysis."""

    def __init__(self) -> None:
        self.project: Project | None = None
        self.results: dict | None = None

    # ----- input helpers -------------------------------------------------
    @staticmethod
    def _ask(prompt: str, default: str | None = None) -> str:
        suffix = f" [{default}]" if default not in (None, "") else ""
        value = input(f"{prompt}{suffix}: ").strip()
        if not value and default is not None:
            return default
        return value

    @classmethod
    def _ask_float(
        cls,
        prompt: str,
        default: float | None = None,
        minimum: float | None = None,
        maximum: float | None = None,
    ) -> float:
        while True:
            raw = cls._ask(prompt, None if default is None else f"{default:g}")
            try:
                value = float(raw)
            except ValueError:
                print("  Please enter a number.")
                continue
            if (minimum is not None and value < minimum) or (maximum is not None and value > maximum):
                print(f"  Value must be within [{minimum}, {maximum}].")
                continue
            return value

    @classmethod
    def _confirm(cls, prompt: str) -> bool:
        return cls._ask(f"{prompt} (y/n)", "n").lower() in ("y", "yes")

    def _require_project(self) -> bool:
        if self.project is None:
            print("No project is loaded. Create, load or import a project first.")
            return False
        return True

    def _ask_categories(self, default: dict[str, float] | None) -> dict[str, float]:
        default_text = ",".join(f"{k}:{v:g}" for k, v in default.items()) if default else ""
        while True:
            raw = self._ask("Category ratios (name:ratio, comma separated, e.g. staple:0.5,drink:0.2)", default_text)
            try:
                return parse_category_text(raw)
            except ValueError as exc:
                print(f"  {exc}")

    # ----- actions -------------------------------------------------------
    def create_project(self) -> None:
        print("\n-- Create new project --")
        values: dict[str, object] = {}
        for field, label in TEXT_PROMPTS:
            values[field] = self._ask(label, "")
        for field, label, low, high in NUMBER_PROMPTS:
            values[field] = self._ask_float(label, minimum=low, maximum=high)
        values["categories"] = self._ask_categories(None)

        project = Project(**values)
        messages = validate_project(project)
        for message in messages:
            print(f"  {message}")
        if has_errors(messages):
            print("Project not created because of blocking errors.")
            return
        self.project = project
        self.results = None
        print(f"Project '{project.name}' created.")
        if self._confirm("Save this project to JSON now?"):
            print(f"Saved to {save_project(project)}")

    def load_project(self) -> None:
        names = list_saved_projects()
        if names:
            print("Saved projects: " + ", ".join(names))
        target = self._ask("Project name or JSON file path")
        if not target:
            print("Cancelled.")
            return
        self.project = load_project(target)
        self.results = None
        print(f"Loaded project '{self.project.name}'.")

    def save_project(self) -> None:
        if not self._require_project():
            return
        path = save_project(self.project)
        print(f"Project saved to {path}")

    def import_csv(self) -> None:
        path = self._ask("CSV file path", str(TEMPLATE_PATH))
        projects = import_projects_from_csv(path)
        if not projects:
            print("No rows were imported.")
            return
        print(f"Imported {len(projects)} project(s). Key metrics:")
        rows = []
        for index, project in enumerate(projects, start=1):
            res = _compute_base(project)
            rows.append(
                [
                    index,
                    project.name,
                    project.city,
                    f"{res['predicted_daily_orders']:.1f}",
                    f"{res['avg_item_price']:.2f}",
                    f"{res['gross_profit_margin']:.1%}",
                    f"{res['net_profit']:,.0f}",
                    describe_payback(res["payback_period_months"]),
                ]
            )
        _print_table(["#", "Name", "City", "Orders/day", "Unit price", "Gross margin", "Net profit/month", "Payback"], rows)

        choice = self._ask("Select a project number to make it current (blank to skip)", "")
        if choice:
            try:
                index = int(choice)
                if not 1 <= index <= len(projects):
                    raise ValueError
            except ValueError:
                print("Invalid selection; no project made current.")
            else:
                self.project = projects[index - 1]
                self.results = None
                print(f"Current project: '{self.project.name}'.")
        if self._confirm("Save all imported projects to src/data/projects/?"):
            for project in projects:
                save_project(project)
            print("Imported projects saved.")

    def adjust_scenario(self) -> None:
        if not self._require_project():
            return
        print("Scenario parameters (press Enter to keep the current value):")
        for key, (low, high) in SCENARIO_RANGES.items():
            current = self.project.scenario.get(key, DEFAULT_SCENARIO[key])
            value = self._ask_float(f"  {key} [{low}-{high}]", default=current, minimum=low, maximum=high)
            self.project.scenario[key] = value
        self.results = None
        print("Scenario updated.")

    def edit_categories(self) -> None:
        if not self._require_project():
            return
        self.project.categories = self._ask_categories(self.project.categories)
        self.results = None
        print("Category structure updated.")

    def run_analysis(self) -> None:
        if not self._require_project():
            return
        self.results = _compute_full(self.project)
        self.show_kpis()

    def show_kpis(self) -> None:
        if self.results is None:
            print("Run the analysis first.")
            return
        r = self.results
        be = r["break_even_daily_orders"]
        print("\n-- Key performance indicators --")
        _print_table(
            ["Indicator", "Value"],
            [
                ["Average daily orders", f"{r['predicted_daily_orders']:.1f}"],
                ["Customer unit price", f"{r['avg_item_price']:.2f}"],
                ["Monthly revenue", f"{r['monthly_revenue']:,.2f}"],
                ["Gross profit margin", f"{r['gross_profit_margin']:.1%}"],
                ["Net profit (monthly)", f"{r['net_profit']:,.2f}"],
                ["Net profit margin", f"{r['net_profit_margin']:.1%}"],
                ["Payback period", describe_payback(r["payback_period_months"])],
                ["Break-even daily orders", f"{be:.1f}" if be < 99999 else "Not reachable"],
                ["Margin of safety", f"{r['margin_of_safety']:.1%}"],
            ],
        )
        if r.get("tiers_applied"):
            print("Cost tiers applied: " + "; ".join(r["tiers_applied"]))
        if r.get("sensitivity_analysis"):
            print("\n-- Profit sensitivity ranking (monthly net profit swing) --")
            _print_table(
                ["Rank", "Factor", "Swing"],
                [[i, n, f"{v:,.0f}"] for i, (n, v) in enumerate(r["sensitivity_analysis"], start=1)],
            )
        if r.get("suggestions"):
            print("\n-- Recommendations --")
            for i, text in enumerate(r["suggestions"], start=1):
                print(f"  {i}. {text}")

    def show_validation(self) -> None:
        if not self._require_project():
            return
        messages = validate_project(self.project)
        if not messages:
            print("No validation issues found.")
        for message in messages:
            print(f"  {message}")

    def export_report(self) -> None:
        if not self._require_project():
            return
        if self.results is None or "sensitivity_analysis" not in self.results:
            self.results = _compute_full(self.project)
        report_path = generate_md_report(self.project, self.results)
        print(f"Feasibility report written to {report_path}")
        print(f"Break-even chart written to {EVALUATION_DIR / (self.project.name + '_break_even_chart.png')}")

    # ----- loop ----------------------------------------------------------
    def run(self) -> int:
        actions = {
            "1": self.create_project,
            "2": self.load_project,
            "3": self.save_project,
            "4": self.import_csv,
            "5": self.adjust_scenario,
            "6": self.edit_categories,
            "7": self.run_analysis,
            "8": self.show_validation,
            "9": self.export_report,
        }
        print("Satellite Store Business Planning and Forecasting System")
        while True:
            print(MENU)
            choice = input("Select an option: ").strip()
            if choice == "0":
                print("Goodbye.")
                return 0
            action = actions.get(choice)
            if action is None:
                print("Unknown option, please try again.")
                continue
            try:
                action()
            except Exception as exc:  # keep the interactive session alive
                print(f"Error: {exc}")


def main(argv: list[str] | None = None) -> int:
    cli = ForecastingCLI()
    try:
        return cli.run()
    except (EOFError, KeyboardInterrupt):
        print("\nSession ended.")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
