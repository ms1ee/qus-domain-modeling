"""Interactive command-line interface."""

from __future__ import annotations

import math
from dataclasses import replace
from pathlib import Path

from ..analysis.cost_analyzer import (
    analyze_costs_and_profits,
    break_even_daily_orders,
    contribution_margin_analysis,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import predict_daily_orders
from ..core import project_io
from ..core.project_models import (
    DEFAULT_CATEGORY_INFLUENCE_FACTOR,
    DEFAULT_PLATFORM_SUBSIDY_RATE,
    DEFAULT_PRICE_ELASTICITY,
    Project,
)
from ..core.validators import BUSINESS_CIRCLE_TYPES, validate_project
from .report_generator import generate_md_report

MENU = """
========== Satellite Store Planning & Forecasting ==========
 1. Create a new project (interactive input)
 2. Load a project from JSON
 3. Save current project to JSON
 4. Import projects from CSV (template: src/data/template.csv)
 5. Adjust operational parameters (subsidy / elasticity / category factor)
 6. Order volume forecast (incl. weekday/weekend/holiday curves)
 7. KPIs and cost structure
 8. Break-even analysis and contribution margin
 9. Improvement suggestions and sensitivity ranking
10. Export Markdown feasibility report
 0. Exit
"""


def _ask(text: str, default: str | None = None) -> str:
    suffix = f" [{default}]" if default not in (None, "") else ""
    raw = input(f"{text}{suffix}: ").strip()
    if not raw and default is not None:
        return str(default)
    return raw


def _ask_float(text: str, low: float = -math.inf, high: float = math.inf, default: float | None = None) -> float:
    while True:
        raw = _ask(text, None if default is None else f"{default:g}")
        try:
            value = float(raw.replace("%", "")) if raw else None
        except ValueError:
            print("  Please enter a valid number.")
            continue
        if value is None:
            print("  A value is required.")
            continue
        if raw.endswith("%"):
            value /= 100.0
        if value < low or value > high:
            print(f"  Value must be between {low:g} and {high:g}.")
            continue
        return value


def _ask_choice(text: str, options: tuple[str, ...], default: str) -> str:
    print(f"  Options: {', '.join(options)} (other values are allowed)")
    return _ask(text, default)


def _ask_categories(default: dict[str, float] | None = None) -> dict[str, float]:
    default_text = ",".join(f"{k}:{v:g}" for k, v in (default or {}).items()) or None
    while True:
        raw = _ask("Category mix, e.g. staple:0.4,main:0.35,beverage:0.25", default_text)
        categories: dict[str, float] = {}
        ok = True
        for part in raw.split(","):
            part = part.strip()
            if not part:
                continue
            if ":" not in part:
                ok = False
                break
            key, val = part.split(":", 1)
            try:
                ratio = float(val.strip().replace("%", ""))
            except ValueError:
                ok = False
                break
            if ratio > 1:
                ratio /= 100.0
            if ratio < 0 or ratio > 1:
                ok = False
                break
            categories[key.strip()] = ratio
        if not ok or not categories:
            print("  Format: name:ratio,name:ratio with ratios between 0 and 1.")
            continue
        total = sum(categories.values())
        if abs(total - 1.0) > 0.01:
            print(f"  Ratios sum to {total * 100:.1f}%; they will be normalized to 100%.")
            categories = {k: v / total for k, v in categories.items()}
        return categories


def _print_mapping(title: str, data: dict) -> None:
    print(f"\n--- {title} ---")
    for key, value in data.items():
        if isinstance(value, float):
            if math.isinf(value):
                shown = "Never pays back" if "payback" in key else "Not reachable"
            elif abs(value) < 1 and "rate" in key or "ratio" in key or "margin" in key:
                shown = f"{value * 100:.2f}%"
            else:
                shown = f"{value:,.2f}"
        elif isinstance(value, dict):
            print(f"{key}:")
            for k2, v2 in value.items():
                print(f"    {k2}: {v2:,.2f}" if isinstance(v2, float) else f"    {k2}: {v2}")
            continue
        else:
            shown = str(value)
        print(f"  {key}: {shown}")


class ForecastingCLI:
    """Holds the current project and dispatches menu actions."""

    def __init__(self) -> None:
        self.project: Project | None = None

    # ------------------------------------------------------------ helpers
    def _require_project(self) -> bool:
        if self.project is None:
            print("No project loaded. Create, load or import a project first.")
            return False
        return True

    def _analyze(self) -> tuple[dict, dict]:
        prediction = predict_daily_orders(self.project)
        results = analyze_costs_and_profits(self.project, prediction)
        return prediction, results

    def _show_validation(self, project: Project) -> None:
        report = validate_project(project)
        for err in report["errors"]:
            print(f"  ERROR: {err}")
        for warn in report["warnings"]:
            print(f"  WARNING: {warn}")
        for line in report["benchmarks"]:
            print(f"  BENCHMARK: {line}")

    # ------------------------------------------------------------ actions
    def create_project(self) -> None:
        print("\nEnter project parameters (press Enter to accept defaults):")
        name = _ask("Project name")
        while not name:
            print("  Name is required.")
            name = _ask("Project name")
        city = _ask("City", "")
        area = _ask("Region / area", "")
        circle = _ask_choice("Business circle type", BUSINESS_CIRCLE_TYPES, "commercial")
        longitude = _ask_float("Longitude", -180, 180, 0.0)
        latitude = _ask_float("Latitude", -90, 90, 0.0)
        categories = _ask_categories()
        price = _ask_float("Average item price", 0.01, 1000, 30.0)
        daily_customers = _ask_float("Daily customers (passing exposure)", 0, 1_000_000, 1000)
        conversion = _ask_float("In-store conversion rate (e.g. 35%)", 0.0001, 1, 0.35)
        ingredient = _ask_float("Ingredient cost ratio (e.g. 30%)", 0, 0.99, 0.30)
        packaging = _ask_float("Packaging cost ratio (e.g. 4%)", 0, 0.49, 0.04)
        rent = _ask_float("Monthly rent", 0, math.inf, 20000)
        labor = _ask_float("Monthly core labor cost", 0, math.inf, 40000)
        marketing = _ask_float("Monthly marketing cost", 0, math.inf, 5000)
        commission = _ask_float("Platform commission rate (e.g. 18%)", 0, 0.5, 0.18)
        fee = _ask_float("Platform service fee rate (e.g. 3%)", 0, 0.5, 0.03)
        investment = _ask_float("Initial investment", 0, math.inf, 500000)
        project = Project(
            name=name,
            city=city,
            area=area,
            business_circle_type=circle,
            longitude=longitude,
            latitude=latitude,
            categories=categories,
            avg_item_price=price,
            daily_customers=daily_customers,
            conversion_rate=conversion,
            ingredient_cost_ratio=ingredient,
            packaging_cost_ratio=packaging,
            monthly_rent=rent,
            monthly_labor_cost=labor,
            monthly_marketing_cost=marketing,
            commission_rate=commission,
            platform_fee_rate=fee,
            initial_investment=investment,
            platform_subsidy_rate=DEFAULT_PLATFORM_SUBSIDY_RATE,
            price_elasticity=DEFAULT_PRICE_ELASTICITY,
            category_influence_factor=DEFAULT_CATEGORY_INFLUENCE_FACTOR,
        )
        self.project = project
        print(f"Project '{name}' created.")
        self._show_validation(project)

    def load_project(self) -> None:
        available = project_io.list_projects()
        if available:
            print("Stored projects: " + ", ".join(available))
        target = _ask("Project name or JSON file path")
        try:
            self.project = project_io.load_project(target)
            print(f"Loaded project '{self.project.name}'.")
            self._show_validation(self.project)
        except (FileNotFoundError, ValueError) as exc:
            print(f"Load failed: {exc}")

    def save_project(self) -> None:
        if not self._require_project():
            return
        path = project_io.save_project(self.project)
        print(f"Saved to {path}")

    def import_csv(self) -> None:
        path = _ask("CSV path", str(project_io.TEMPLATE_PATH))
        try:
            projects = project_io.import_projects_from_csv(Path(path))
        except (FileNotFoundError, ValueError) as exc:
            print(f"Import failed: {exc}")
            return
        if not projects:
            print("No project rows found in the CSV file.")
            return
        for i, proj in enumerate(projects, start=1):
            print(f"  {i}. {proj.name} | {proj.city} | price {proj.avg_item_price:g} | "
                  f"customers {proj.daily_customers:g}")
        choice = int(_ask_float("Select row number to use", 1, len(projects), 1))
        self.project = projects[choice - 1]
        print(f"Imported project '{self.project.name}'.")
        self._show_validation(self.project)

    def adjust_parameters(self) -> None:
        if not self._require_project():
            return
        p = self.project
        subsidy = _ask_float("Platform subsidy rate (%)", 0, 0.5, p.platform_subsidy_rate)
        elasticity = _ask_float("Price elasticity coefficient", 0, 5, p.price_elasticity)
        influence = _ask_float("Category influence factor", 0.01, 3, p.category_influence_factor)
        self.project = replace(
            p,
            platform_subsidy_rate=subsidy,
            price_elasticity=elasticity,
            category_influence_factor=influence,
        )
        print("Parameters updated.")

    def show_forecast(self) -> None:
        if not self._require_project():
            return
        prediction = predict_daily_orders(self.project)
        _print_mapping("Order volume forecast", {
            "exposure": prediction["exposure"],
            "category_match": prediction["category_match"],
            "in_store_conversion": prediction["in_store_conversion"],
            "subsidy_demand_multiplier": prediction["subsidy_demand_multiplier"],
            "order_conversion": prediction["order_conversion"],
            "customer_unit_price": prediction["customer_unit_price"],
            "predicted_daily_orders": prediction["predicted_daily_orders"],
            "period_orders": prediction["period_orders"],
            "weekly_order_profile": prediction["weekly_order_profile"],
        })

    def show_kpis(self) -> None:
        if not self._require_project():
            return
        _, results = self._analyze()
        _print_mapping("Key performance indicators", {
            "predicted_daily_orders": results["predicted_daily_orders"],
            "avg_item_price": results["avg_item_price"],
            "customer_unit_price": results["customer_unit_price"],
            "gross_profit_margin": results["gross_profit_margin"],
            "net_profit (monthly)": results["net_profit"],
            "daily_net_profit": results["daily_net_profit"],
            "payback_period_months": results["payback_period_months"],
            "monthly_revenue": results["monthly_revenue"],
            "monthly_fixed_costs": results["monthly_fixed_costs"],
            "monthly_variable_costs": results["monthly_variable_costs"],
        })
        _print_mapping("Cost breakdown (monthly)", results["cost_breakdown"])

    def show_break_even(self) -> None:
        if not self._require_project():
            return
        _, results = self._analyze()
        be = results["break_even_daily_orders"]
        _print_mapping("Break-even analysis", {
            "break_even_daily_orders": be,
            "predicted_daily_orders": results["predicted_daily_orders"],
            "contribution_per_order": results["contribution_per_order"],
        })
        print("\nScenario table (volume vs monthly net profit):")
        from ..analysis.cost_analyzer import monthly_financials
        base = results["predicted_daily_orders"]
        for factor in (0.5, 0.75, 1.0, 1.25, 1.5):
            net = monthly_financials(self.project, base * factor)["monthly_net_profit"]
            print(f"  {base * factor:8.1f} orders/day -> {net:,.2f}")
        cm = contribution_margin_analysis(self.project)
        print("\nContribution margin by category:")
        for row in cm["categories"]:
            print(f"  {row['category']}: share {row['share'] * 100:.1f}%, "
                  f"unit contribution {row['unit_contribution']:,.2f}, "
                  f"weighted {row['weighted_contribution']:,.2f}")

    def show_suggestions(self) -> None:
        if not self._require_project():
            return
        _, results = self._analyze()
        sensitivity = perform_sensitivity_analysis(self.project, results)
        print("\nSensitivity ranking (impact of +10% change on monthly net profit):")
        for i, (name, value) in enumerate(sensitivity["sensitivity_analysis"], start=1):
            print(f"  {i:2d}. {name}: {value:,.2f}")
        print("\nImprovement suggestions:")
        for i, text in enumerate(sensitivity["suggestions"], start=1):
            print(f"  {i}. {text}")

    def export_report(self) -> None:
        if not self._require_project():
            return
        _, results = self._analyze()
        results.update(perform_sensitivity_analysis(self.project, results))
        path = generate_md_report(self.project, results)
        print(f"Markdown report written to: {path}")

    # ------------------------------------------------------------ loop
    def run(self) -> None:
        actions = {
            "1": self.create_project,
            "2": self.load_project,
            "3": self.save_project,
            "4": self.import_csv,
            "5": self.adjust_parameters,
            "6": self.show_forecast,
            "7": self.show_kpis,
            "8": self.show_break_even,
            "9": self.show_suggestions,
            "10": self.export_report,
        }
        while True:
            print(MENU)
            choice = _ask("Select an option", "0")
            if choice == "0":
                print("Goodbye.")
                return
            action = actions.get(choice)
            if action is None:
                print("Unknown option.")
                continue
            try:
                action()
            except (ValueError, ZeroDivisionError) as exc:
                print(f"Operation failed: {exc}")


def main() -> None:
    """Start the interactive command-line interface."""
    try:
        ForecastingCLI().run()
    except (EOFError, KeyboardInterrupt):
        print("\nExiting.")


if __name__ == "__main__":
    main()
