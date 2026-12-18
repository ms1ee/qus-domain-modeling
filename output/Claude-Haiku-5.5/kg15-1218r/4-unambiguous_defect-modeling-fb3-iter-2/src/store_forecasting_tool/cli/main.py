"""Interactive command-line interface for the store planning tool."""
from __future__ import annotations

import sys
from dataclasses import replace

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.csv_importer import TEMPLATE_PATH, extract_key_metrics, import_projects_from_csv
from ..core.project_models import Project, parse_categories
from ..core.project_storage import list_project_files, load_project, save_project
from ..core.validation import BENCHMARKS, get_rule, validate_project
from .report_generator import EVALUATION_DIR, generate_md_report

MENU = """
========= Satellite Store Business Planning & Forecasting =========
1. Create new project
2. Load project
3. Save current project
4. Import projects from CSV
5. Adjust parameters
6. Validate current project
7. Run forecast and cost analysis
8. Export feasibility report (Markdown)
0. Exit
"""

CREATE_FIELDS = (
    ("avg_item_price", "Average item price (CNY)", 30.0),
    ("daily_customers", "Daily passing customers", 800.0),
    ("conversion_rate", "In-store conversion rate (0-1)", 0.15),
    ("ingredient_cost_ratio", "Ingredient cost ratio (0-1)", 0.30),
    ("packaging_cost_ratio", "Packaging cost ratio (0-1)", 0.05),
    ("monthly_rent", "Monthly rent (CNY)", 30000.0),
    ("monthly_labor_cost", "Monthly core labor cost (CNY)", 40000.0),
    ("monthly_marketing_cost", "Monthly marketing cost (CNY)", 5000.0),
    ("commission_rate", "Commission rate (0-1)", 0.0),
    ("platform_fee_rate", "Platform fee rate (0-1)", 0.06),
    ("initial_investment", "Initial investment (CNY)", 600000.0),
)

EDITABLE_FIELDS = (
    ("categories", "Category proportions (name:ratio, ...)"),
    ("avg_item_price", "Average item price (CNY)"),
    ("daily_customers", "Daily passing customers"),
    ("conversion_rate", "In-store conversion rate (0-1)"),
    ("ingredient_cost_ratio", "Ingredient cost ratio (0-1)"),
    ("packaging_cost_ratio", "Packaging cost ratio (0-1)"),
    ("commission_rate", "Commission rate (0-1)"),
    ("platform_fee_rate", "Platform fee rate (0-1)"),
    ("monthly_rent", "Monthly rent (CNY)"),
    ("monthly_labor_cost", "Monthly core labor cost (CNY)"),
    ("monthly_marketing_cost", "Monthly marketing cost (CNY)"),
    ("initial_investment", "Initial investment (CNY)"),
    ("platform_subsidy_rate", "Platform subsidy rate (default 0.05)"),
    ("price_elasticity", "Price elasticity coefficient (default 1.5)"),
    ("category_influence_factor", "Category influence factor (default 1.0)"),
)


class ConsoleApp:
    """Menu-driven console application holding the current project and results."""

    def __init__(self) -> None:
        self.project: Project | None = None
        self.prediction: dict | None = None
        self.results: dict | None = None

    # ----- input helpers -------------------------------------------------
    @staticmethod
    def _ask_text(label: str, default: str | None = None) -> str:
        suffix = f" [{default}]" if default else ""
        value = input(f"{label}{suffix}: ").strip()
        return value or (default or "")

    @staticmethod
    def _ask_number(label: str, default: float | None = None, field: str | None = None) -> float:
        rule = get_rule(field) if field else None
        while True:
            suffix = f" [{default}]" if default is not None else ""
            raw = input(f"{label}{suffix}: ").strip()
            if not raw and default is not None:
                return float(default)
            try:
                value = float(raw)
            except ValueError:
                print("Please enter a number.")
                continue
            if rule and not rule.min_value <= value <= rule.max_value:
                print(f"Value must be within [{rule.min_value}, {rule.max_value}].")
                continue
            return value

    def _require_project(self) -> bool:
        if self.project is None:
            print("No project loaded. Create, load or import a project first.")
            return False
        return True

    def _show_validation(self) -> None:
        if self.project is None:
            return
        errors, warnings = validate_project(self.project)
        for message in errors:
            print(f"[ERROR] {message}")
        for message in warnings:
            print(f"[WARN] {message}")
        if not errors and not warnings:
            print("Validation passed with no warnings.")

    # ----- actions -------------------------------------------------------
    def _create_project(self) -> None:
        name = self._ask_text("Project name")
        city = self._ask_text("City")
        area = self._ask_text("Region (area)")
        business_type = self._ask_text("Business district type (e.g. commercial, office, residential, campus)")
        longitude = self._ask_number("Longitude", 116.4, "longitude")
        latitude = self._ask_number("Latitude", 39.9, "latitude")
        categories = parse_categories(self._ask_text("Category proportions (name:ratio, ...)", "main:0.6,side:0.25,drink:0.15"))
        values = {}
        for field, label, default in CREATE_FIELDS:
            values[field] = self._ask_number(label, default, field)
        self.project = Project(
            name=name or "new_project",
            city=city,
            area=area,
            business_circle_type=business_type,
            longitude=longitude,
            latitude=latitude,
            categories=categories,
            **values,
        )
        self.prediction = None
        self.results = None
        print(f"Project '{self.project.name}' created.")
        self._show_validation()

    def _load_project(self) -> None:
        files = list_project_files()
        if not files:
            print("No saved projects found.")
            return
        for index, path in enumerate(files, start=1):
            print(f"{index}. {path.name}")
        choice = int(self._ask_number("Select project number", 1))
        if not 1 <= choice <= len(files):
            print("Invalid selection.")
            return
        self.project = load_project(files[choice - 1])
        self.prediction = None
        self.results = None
        print(f"Loaded project '{self.project.name}' from {files[choice - 1]}")

    def _save_project(self) -> None:
        if not self._require_project():
            return
        path = save_project(self.project)
        print(f"Project saved to {path}")

    def _import_csv(self) -> None:
        path = self._ask_text("CSV file path", str(TEMPLATE_PATH))
        try:
            projects = import_projects_from_csv(path)
        except (OSError, ValueError) as exc:
            print(f"Import failed: {exc}")
            return
        if not projects:
            print("The CSV file contains no records.")
            return
        for index, project in enumerate(projects, start=1):
            metrics = extract_key_metrics(project)
            print(f"{index}. {project.name} | price={metrics['avg_item_price']} | "
                  f"customers={metrics['daily_customers']} | conversion={metrics['conversion_rate']}")
        choice = int(self._ask_number("Select record to load (0 to skip)", 0))
        if 1 <= choice <= len(projects):
            self.project = projects[choice - 1]
            self.prediction = None
            self.results = None
            print(f"Loaded '{self.project.name}' from CSV.")
            self._show_validation()

    def _adjust_parameters(self) -> None:
        if not self._require_project():
            return
        for index, (field, label) in enumerate(EDITABLE_FIELDS, start=1):
            print(f"{index}. {label} = {getattr(self.project, field) if field != 'categories' else self.project.categories}")
        choice = int(self._ask_number("Select parameter number", 0))
        if not 1 <= choice <= len(EDITABLE_FIELDS):
            print("Invalid selection.")
            return
        field, label = EDITABLE_FIELDS[choice - 1]
        if field == "categories":
            new_value = parse_categories(self._ask_text(label))
        else:
            new_value = self._ask_number(label, getattr(self.project, field), field)
        self.project = replace(self.project, **{field: new_value})
        self.prediction = None
        self.results = None
        print(f"{field} updated.")
        self._show_validation()

    def _run_analysis(self) -> None:
        if not self._require_project():
            return
        errors, _ = validate_project(self.project)
        if errors:
            print("Cannot run analysis; fix validation errors first.")
            self._show_validation()
            return
        self.prediction = predict_daily_orders(self.project)
        analysis = analyze_costs_and_profits(self.project, self.prediction)
        sensitivity = perform_sensitivity_analysis(self.project, analysis)
        self.results = {**analysis, **sensitivity}
        self._print_kpis()

    def _print_kpis(self) -> None:
        if self.results is None or self.prediction is None:
            return
        r = self.results
        payback = r["payback_period_months"]
        payback_text = "never pays back" if payback == -1.0 else f"{payback:.1f} months"
        print("\n--- Key performance indicators ---")
        print(f"Average daily orders      : {r['predicted_daily_orders']:.1f}")
        print(f"Customer unit price (CNY) : {r['avg_item_price']:.2f}")
        print(f"Gross profit margin       : {r['gross_profit_margin']:.2%}")
        print(f"Monthly net profit (CNY)  : {r['net_profit']:,.2f}")
        print(f"Payback period            : {payback_text}")
        be = r["break_even_daily_orders"]
        print(f"Break-even daily orders   : {'n/a' if be == -1.0 else f'{be:.1f}'}")
        print("\n--- Hourly order curves (weekday, first 12 hours) ---")
        curve = self.prediction["fluctuation_curves"]["weekday"]
        for hour in range(12):
            print(f"{hour:02d}:00  {curve[hour]:.2f}")
        print("\n--- Sensitivity ranking ---")
        for rank, (name, impact) in enumerate(r["sensitivity_analysis"], start=1):
            print(f"{rank:2d}. {name:<26} {impact:>14,.2f}")
        print("\n--- Improvement suggestions ---")
        for index, text in enumerate(r["suggestions"], start=1):
            print(f"{index}. {text}")

    def _validate(self) -> None:
        if self._require_project():
            self._show_validation()

    def _export_report(self) -> None:
        if not self._require_project():
            return
        if self.results is None:
            self._run_analysis()
            if self.results is None:
                return
        path = generate_md_report(self.project, self.results)
        print(f"Feasibility report written to {path}")
        print(f"Charts directory: {EVALUATION_DIR}")

    # ----- loop ----------------------------------------------------------
    def run(self) -> None:
        actions = {
            "1": self._create_project,
            "2": self._load_project,
            "3": self._save_project,
            "4": self._import_csv,
            "5": self._adjust_parameters,
            "6": self._validate,
            "7": self._run_analysis,
            "8": self._export_report,
        }
        while True:
            print(MENU)
            try:
                choice = input("Select option: ").strip()
                if choice in ("0", "q", "exit"):
                    print("Goodbye.")
                    return
                action = actions.get(choice)
                if action is None:
                    print("Unknown option.")
                    continue
                action()
            except (ValueError, OSError) as exc:
                print(f"Error: {exc}")
            except (EOFError, KeyboardInterrupt):
                print("\nGoodbye.")
                return


def main(argv: list[str] | None = None) -> int:
    """Entry point: python -m src.store_forecasting_tool.cli.main"""
    ConsoleApp().run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
