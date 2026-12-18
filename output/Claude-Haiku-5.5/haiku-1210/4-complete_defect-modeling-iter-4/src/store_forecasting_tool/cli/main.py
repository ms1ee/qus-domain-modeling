"""Interactive command-line interface."""

from __future__ import annotations

from typing import Dict, List, Optional

from ..analysis.cost_analyzer import (
    BREAK_EVEN_CAP_ORDERS,
    analyze_costs_and_profits,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import predict_daily_orders
from ..core.project_io import (
    TEMPLATE_CSV_PATH,
    list_saved_projects,
    load_project,
    load_projects_from_csv,
    save_project,
)
from ..core.project_models import RATIO_FIELDS, Project
from ..core.validation import INDUSTRY_BENCHMARKS, VALIDATION_RULES, validate_project
from .report_generator import (
    build_break_even_scenarios,
    generate_md_report,
    save_break_even_chart,
)

ADJUSTABLE_PARAMETERS = (
    "subsidy_rate",
    "price_elasticity_coefficient",
    "category_influence_factor",
    "daily_customers",
    "conversion_rate",
    "avg_item_price",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "monthly_rent",
    "monthly_labor_cost",
    "monthly_marketing_cost",
    "commission_rate",
    "platform_fee_rate",
    "initial_investment",
)

CREATE_ORDER = (
    "longitude",
    "latitude",
    "avg_item_price",
    "daily_customers",
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "monthly_rent",
    "monthly_labor_cost",
    "monthly_marketing_cost",
    "commission_rate",
    "platform_fee_rate",
    "initial_investment",
    "subsidy_rate",
    "price_elasticity_coefficient",
    "category_influence_factor",
)

CREATE_DEFAULTS: Dict[str, float] = {
    "conversion_rate": INDUSTRY_BENCHMARKS["conversion_rate"],
    "ingredient_cost_ratio": INDUSTRY_BENCHMARKS["ingredient_cost_ratio"],
    "packaging_cost_ratio": INDUSTRY_BENCHMARKS["packaging_cost_ratio"],
    "subsidy_rate": 0.05,
    "price_elasticity_coefficient": 1.5,
    "category_influence_factor": 1.0,
}

MENU = (
    "1. Create new project",
    "2. Load project from JSON",
    "3. Import projects from CSV",
    "4. Save current project",
    "5. List saved projects",
    "6. Adjust parameters",
    "7. Run forecast and cost analysis",
    "8. Show break-even scenarios (saves chart)",
    "9. Export feasibility report (Markdown)",
    "0. Exit",
)


def prompt_text(label: str, default: Optional[str] = None) -> str:
    """Prompt for a non-empty text value."""
    while True:
        hint = f" [{default}]" if default else ""
        raw = input(f"{label}{hint}: ").strip()
        if not raw and default:
            return default
        if raw:
            return raw
        print("A value is required.")


def prompt_number(
    label: str,
    low: float,
    high: float,
    default: Optional[float] = None,
    ratio: bool = False,
) -> float:
    """Prompt for a number within [low, high]. Percentages and whole-number ratios are normalised."""
    while True:
        hint = f" [{default:g}]" if default is not None else ""
        raw = input(f"{label}{hint} ({low:g} to {high:g}): ").strip()
        if not raw:
            if default is not None:
                return float(default)
            print("A value is required.")
            continue
        is_percent = raw.endswith("%")
        try:
            value = float(raw.rstrip("%").strip().replace(",", ""))
        except ValueError:
            print("Please enter a number.")
            continue
        if is_percent:
            value /= 100.0
        elif ratio and value > 1.0:
            value /= 100.0
        if low <= value <= high:
            return value
        print(f"Value must be between {low:g} and {high:g}.")


def _label(field_name: str) -> str:
    return field_name.replace("_", " ").capitalize()


class ForecastingCLI:
    """Stateful interactive session around a single active project."""

    def __init__(self) -> None:
        self.project: Optional[Project] = None
        self.analysis: Optional[Dict[str, object]] = None

    # ------------------------------------------------------------ helpers
    def _require_project(self) -> Project:
        if self.project is None:
            raise ValueError("No active project. Create, load or import a project first.")
        return self.project

    def _print_validation(self) -> None:
        if self.project is None:
            return
        errors, warnings = validate_project(self.project)
        for text in errors:
            print(f"  [ERROR] {text}")
        for text in warnings:
            print(f"  [WARNING] {text}")
        if not errors and not warnings:
            print("  Parameters passed validation.")

    def _run_analysis(self) -> Dict[str, object]:
        project = self._require_project()
        prediction = predict_daily_orders(project)
        analysis: Dict[str, object] = {**prediction, **analyze_costs_and_profits(project, prediction)}
        analysis.update(perform_sensitivity_analysis(project, analysis))
        self.analysis = analysis
        return analysis

    def _ensure_analysis(self) -> Dict[str, object]:
        if self.analysis is None:
            return self._run_analysis()
        return self.analysis

    # ------------------------------------------------------------ actions
    def create_project(self) -> None:
        values: Dict[str, object] = {
            "name": prompt_text("Store name"),
            "city": prompt_text("City"),
            "area": prompt_text("Region / area"),
            "business_circle_type": prompt_text(
                "Business district type (e.g. office, residential, commercial, campus, transport hub)"
            ),
        }
        for field_name in CREATE_ORDER:
            low, high = VALIDATION_RULES[field_name]
            values[field_name] = prompt_number(
                _label(field_name),
                low,
                high,
                default=CREATE_DEFAULTS.get(field_name),
                ratio=field_name in RATIO_FIELDS,
            )
        categories = self._prompt_categories()
        self.project = Project(categories=categories, **values)
        self.analysis = None
        print("Project created.")
        self._print_validation()
        if input("Save project now? [y/N]: ").strip().lower() == "y":
            print(f"Saved to {save_project(self.project)}")

    def _prompt_categories(self) -> Dict[str, float]:
        categories: Dict[str, float] = {}
        print("Enter product categories and their revenue proportions (blank name to finish).")
        while True:
            name = input("Category name: ").strip()
            if not name:
                break
            categories[name] = prompt_number(f"Proportion of {name}", 0.0, 1.0, ratio=True)
        if not categories:
            print("Warning: no categories were entered.")
        return categories

    def load_project(self) -> None:
        name = prompt_text("Project name or JSON file path")
        self.project = load_project(name)
        self.analysis = None
        print(f"Loaded project '{self.project.name}'.")
        self._print_validation()

    def import_csv(self) -> None:
        path = input(f"CSV path [{TEMPLATE_CSV_PATH}]: ").strip() or str(TEMPLATE_CSV_PATH)
        projects = load_projects_from_csv(path)
        if not projects:
            print("No project rows found in the CSV file.")
            return
        for project in projects:
            saved = save_project(project)
            errors, warnings = validate_project(project)
            status = "OK" if not errors else f"{len(errors)} error(s)"
            print(f"  Imported '{project.name}' -> {saved} [{status}, {len(warnings)} warning(s)]")
        self.project = projects[0]
        self.analysis = None
        print(f"Imported {len(projects)} project(s). '{self.project.name}' is now active.")

    def save_current(self) -> None:
        project = self._require_project()
        print(f"Saved to {save_project(project)}")

    def list_projects(self) -> None:
        names = list_saved_projects()
        if not names:
            print("No saved projects.")
            return
        for index, name in enumerate(names, start=1):
            print(f"  {index}. {name}")

    def adjust_parameters(self) -> None:
        project = self._require_project()
        options: List[str] = list(ADJUSTABLE_PARAMETERS) + ["categories"]
        for index, option in enumerate(options, start=1):
            current = (
                ", ".join(f"{k}={v:.2%}" for k, v in project.categories.items())
                if option == "categories"
                else f"{getattr(project, option):g}"
            )
            print(f"  {index:2d}. {option} (current: {current})")
        raw = input("Select parameter number (blank to cancel): ").strip()
        if not raw:
            return
        try:
            choice = int(raw)
            option = options[choice - 1]
        except (ValueError, IndexError):
            print("Invalid selection.")
            return

        if option == "categories":
            self._edit_categories(project)
        else:
            low, high = VALIDATION_RULES[option]
            value = prompt_number(
                _label(option),
                low,
                high,
                default=getattr(project, option),
                ratio=option in RATIO_FIELDS,
            )
            setattr(project, option, float(value))
        self.analysis = None
        print("Parameter updated.")
        self._print_validation()

    def _edit_categories(self, project: Project) -> None:
        print("Enter a category name and its new proportion (blank name to finish; 0 removes it).")
        while True:
            name = input("Category name: ").strip()
            if not name:
                break
            ratio = prompt_number(f"Proportion of {name}", 0.0, 1.0, default=project.categories.get(name), ratio=True)
            if ratio == 0:
                project.categories.pop(name, None)
            else:
                project.categories[name] = ratio

    def run_analysis(self) -> None:
        analysis = self._run_analysis()
        print("\nKey performance indicators")
        print(f"  Average daily order volume : {analysis['predicted_daily_orders']:.1f}")
        print(f"  Customer unit price        : {analysis['customer_unit_price']:.2f}")
        print(f"  Gross profit margin        : {analysis['gross_profit_margin']:.2%}")
        print(f"  Net profit (monthly)       : {analysis['net_profit']:,.2f}")
        payback = analysis["payback_period_months"]
        payback_text = "not within horizon" if payback >= 999.0 else f"{payback:.1f} months"
        print(f"  Payback period             : {payback_text}")
        print("\nWeekly fluctuation (orders/day)")
        for day, value in analysis["fluctuation_curve"].items():
            print(f"  {day}: {value:.1f}")
        print("\nSensitivity ranking (net profit swing, +/-10%)")
        for rank, (name, impact) in enumerate(analysis["sensitivity_analysis"], start=1):
            print(f"  {rank:2d}. {name:<30} {impact:,.2f}")
        print("\nSuggestions")
        for text in analysis["suggestions"]:
            print(f"  - {text}")

    def break_even(self) -> None:
        project = self._require_project()
        analysis = self._ensure_analysis()
        be = float(analysis["break_even_daily_orders"])
        be_text = "not reached" if be >= BREAK_EVEN_CAP_ORDERS else f"{be:.1f} orders/day"
        print(f"Break-even average daily orders: {be_text}")
        print(f"{'Scenario':<22}{'Orders/day':>12}{'Revenue':>16}{'Total cost':>16}{'Net profit':>16}")
        for scenario in build_break_even_scenarios(project, analysis):
            net = scenario["totalRevenue"] - scenario["totalCost"]
            print(
                f"{scenario['scenarioName']:<22}{scenario['orderVolume']:>12.1f}"
                f"{scenario['totalRevenue']:>16,.2f}{scenario['totalCost']:>16,.2f}{net:>16,.2f}"
            )
        chart = save_break_even_chart(project, analysis)
        print(f"Break-even chart saved to {chart}")

    def export_report(self) -> None:
        project = self._require_project()
        analysis = self._ensure_analysis()
        path = generate_md_report(project, analysis)
        print(f"Feasibility report written to {path}")

    # ------------------------------------------------------------ loop
    def run(self) -> int:
        print("Satellite Store Business Planning and Forecasting System")
        actions = {
            "1": self.create_project,
            "2": self.load_project,
            "3": self.import_csv,
            "4": self.save_current,
            "5": self.list_projects,
            "6": self.adjust_parameters,
            "7": self.run_analysis,
            "8": self.break_even,
            "9": self.export_report,
        }
        while True:
            print()
            for line in MENU:
                print(line)
            if self.project is not None:
                print(f"[Active project: {self.project.name}]")
            try:
                choice = input("Select an option: ").strip()
            except EOFError:
                print()
                return 0
            except KeyboardInterrupt:
                print()
                return 130

            if choice == "0":
                print("Goodbye.")
                return 0
            action = actions.get(choice)
            if action is None:
                print("Unknown option.")
                continue
            try:
                action()
            except KeyboardInterrupt:
                print()
                return 130
            except EOFError:
                print()
                return 0
            except (ValueError, FileNotFoundError, OSError, KeyError, IndexError) as exc:
                print(f"Error: {exc}")


def main(argv: Optional[List[str]] = None) -> int:
    """Start the interactive command-line session."""
    return ForecastingCLI().run()
