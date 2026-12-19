"""Interactive command-line interface for the forecasting system."""

from __future__ import annotations

import re
from dataclasses import replace

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.csv_import import TEMPLATE_PATH, import_projects_from_csv
from ..core.project_io import list_projects, load_project, save_project
from ..core.project_models import Project
from ..core.validation import validate_project
from .report_generator import generate_md_report

MENU = """
========== Satellite Store Planning & Forecasting ==========
1. Create a new project
2. Load a project (JSON)
3. Save current project
4. Import projects from CSV (template)
5. Adjust simulation parameters (subsidy, elasticity, category factor)
6. Run forecast, cost analysis and sensitivity analysis
7. Export Markdown feasibility report
8. List stored projects
0. Exit
"""


def _parse_number(text: str) -> float:
    raw = text.strip().replace(",", "")
    is_percent = raw.endswith("%")
    value = float(raw.rstrip("%"))
    if is_percent:
        value /= 100.0
    return value


def _prompt(text: str, default=None) -> str:
    suffix = f" [{default}]" if default not in (None, "") else ""
    raw = input(f"{text}{suffix}: ").strip()
    if raw == "" and default is not None:
        return str(default)
    return raw


def _prompt_float(text: str, default=None, ratio: bool = False) -> float:
    while True:
        raw = _prompt(text, default)
        try:
            value = _parse_number(raw)
        except ValueError:
            print("Please enter a valid number.")
            continue
        if ratio and value > 1:
            value /= 100.0
        return value


def _parse_categories(raw: str) -> dict[str, float]:
    categories: dict[str, float] = {}
    for part in re.split(r"[;,]", raw):
        part = part.strip()
        if not part:
            continue
        if ":" in part:
            name, value = part.rsplit(":", 1)
        elif "=" in part:
            name, value = part.rsplit("=", 1)
        else:
            raise ValueError(f"Category entry '{part}' must look like name:ratio")
        ratio = _parse_number(value)
        if ratio > 1:
            ratio /= 100.0
        categories[name.strip()] = ratio
    if not categories:
        raise ValueError("At least one category is required.")
    return categories


def _prompt_categories() -> dict[str, float]:
    while True:
        raw = _prompt("Category composition (e.g. main:0.5,side:0.3,drink:0.2)")
        try:
            return _parse_categories(raw)
        except ValueError as exc:
            print(exc)


class StoreForecastingCLI:
    """Menu-driven application controller."""

    def __init__(self) -> None:
        self.project: Project | None = None

    def run(self) -> None:
        print("Satellite Store Business Planning and Forecasting System")
        while True:
            print(MENU)
            choice = input("Select an option: ").strip()
            try:
                if choice == "1":
                    self.create_project()
                elif choice == "2":
                    self.load_project()
                elif choice == "3":
                    self.save_project()
                elif choice == "4":
                    self.import_csv()
                elif choice == "5":
                    self.adjust_parameters()
                elif choice == "6":
                    self.run_analysis()
                elif choice == "7":
                    self.export_report()
                elif choice == "8":
                    self.show_projects()
                elif choice == "0":
                    print("Goodbye.")
                    return
                else:
                    print("Unknown option.")
            except (ValueError, FileNotFoundError, KeyError, TypeError) as exc:
                print(f"Error: {exc}")

    def _require_project(self) -> Project:
        if self.project is None:
            raise ValueError("No project is loaded. Create, load or import a project first.")
        return self.project

    def create_project(self) -> None:
        print("\n-- New project (benchmarks: conversion 20-45%, ingredient 28-38%, commission 10-25%) --")
        name = _prompt("Project name")
        city = _prompt("City")
        area = _prompt("Region (area)")
        circle = _prompt("Business district type (commercial/office/residential/transport hub/university/tourist)")
        longitude = _prompt_float("Longitude", 0.0)
        latitude = _prompt_float("Latitude", 0.0)
        categories = _prompt_categories()
        price = _prompt_float("Average item price per order", 40.0)
        daily_customers = _prompt_float("Daily customer traffic (exposure base)", 300)
        conversion = _prompt_float("In-store conversion rate (e.g. 0.30 or 30%)", 0.30, ratio=True)
        ingredient = _prompt_float("Ingredient cost ratio", 0.32, ratio=True)
        packaging = _prompt_float("Packaging cost ratio", 0.05, ratio=True)
        rent = _prompt_float("Monthly rent", 20000)
        labor = _prompt_float("Monthly labor cost", 30000)
        marketing = _prompt_float("Monthly marketing cost", 5000)
        commission = _prompt_float("Commission rate", 0.18, ratio=True)
        platform_fee = _prompt_float("Platform fee rate", 0.02, ratio=True)
        investment = _prompt_float("Initial investment", 300000)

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
            platform_fee_rate=platform_fee,
            initial_investment=investment,
        )
        if not self._check(project):
            return
        self.project = project
        print(f"Project '{name}' created.")

    def _check(self, project: Project) -> bool:
        try:
            warnings = validate_project(project)
        except ValueError as exc:
            print(exc)
            return False
        for warning in warnings:
            print(f"Warning: {warning}")
        return True

    def load_project(self) -> None:
        name = _prompt("Project name or JSON path")
        project = load_project(name)
        self.project = project
        print(f"Loaded project '{project.name}'.")

    def save_project(self) -> None:
        project = self._require_project()
        path = save_project(project)
        print(f"Saved to {path}")

    def import_csv(self) -> None:
        path = _prompt("CSV file path", str(TEMPLATE_PATH))
        projects = import_projects_from_csv(path)
        if not projects:
            print("No projects found in the CSV file.")
            return
        for project in projects:
            saved = save_project(project)
            print(f"Imported '{project.name}' -> {saved}")
        self.project = projects[0]
        print(f"{len(projects)} project(s) imported; '{projects[0].name}' is now active.")

    def adjust_parameters(self) -> None:
        project = self._require_project()
        subsidy = _prompt_float("Platform subsidy rate", project.platform_subsidy_rate, ratio=True)
        elasticity = _prompt_float("Price elasticity coefficient", project.price_elasticity)
        influence = _prompt_float("Category influence factor", project.category_influence_factor)
        updated = replace(
            project,
            platform_subsidy_rate=subsidy,
            price_elasticity=elasticity,
            category_influence_factor=influence,
        )
        if self._check(updated):
            self.project = updated
            print("Simulation parameters updated.")

    def _analyze(self, project: Project) -> dict:
        prediction = predict_daily_orders(project)
        results = analyze_costs_and_profits(project, prediction)
        results.update(perform_sensitivity_analysis(project, results))
        return results

    def run_analysis(self) -> dict:
        project = self._require_project()
        results = self._analyze(project)
        print("\n-- Key performance indicators --")
        print(f"Average daily orders : {results['predicted_daily_orders']:.1f} "
              f"(range {results['orders_low']:.1f} - {results['orders_high']:.1f})")
        print(f"Customer unit price  : {results['avg_item_price']:.2f}")
        print(f"Gross profit margin  : {results['gross_profit_margin']:.1%}")
        print(f"Monthly net profit   : {results['net_profit']:,.2f}")
        payback = results["payback_period_months"]
        print("Payback period       : "
              + (f"{payback:.1f} months" if payback != float("inf") else "Not paid back"))
        be = results["break_even_daily_orders"]
        print("Break-even orders/day: "
              + (f"{be:.1f}" if be != float("inf") else "Not reachable"))
        print("\n-- Sensitivity ranking (net profit swing for ±10% change) --")
        for rank, (factor, value) in enumerate(results["sensitivity_analysis"], start=1):
            print(f"{rank:>2}. {factor:<26} {value:,.2f}")
        print("\n-- Improvement suggestions --")
        for index, suggestion in enumerate(results["suggestions"], start=1):
            print(f"{index}. {suggestion}")
        return results

    def export_report(self) -> None:
        project = self._require_project()
        results = self._analyze(project)
        path = generate_md_report(project, results)
        print(f"Feasibility report written to {path}")

    def show_projects(self) -> None:
        names = list_projects()
        if not names:
            print("No stored projects.")
        for name in names:
            print(f"- {name}")


def main() -> None:
    StoreForecastingCLI().run()


if __name__ == "__main__":
    main()
