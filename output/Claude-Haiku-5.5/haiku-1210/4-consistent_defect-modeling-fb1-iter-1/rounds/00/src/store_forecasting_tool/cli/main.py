"""Interactive command-line interface for the store forecasting tool."""

from __future__ import annotations

import math
from typing import Any, Dict, Optional

from ..analysis.benchmarks import get_benchmark
from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.csv_importer import import_projects_from_csv
from ..core.project_models import (
    BUSINESS_CIRCLE_TYPES,
    FIELD_LABELS,
    FIELD_RULES,
    FORECAST_SETTING_FIELDS,
    NUMERIC_INPUT_FIELDS,
    RATIO_FIELDS,
    Project,
)
from ..core.project_storage import list_project_files, load_project, save_project
from ..paths import PROJECTS_DIR, TEMPLATE_CSV
from .report_generator import generate_md_report

BENCHMARK_LINKS = {
    "conversion_rate": "conversion_rate",
    "ingredient_cost_ratio": "ingredient_cost_ratio",
    "packaging_cost_ratio": "packaging_cost_ratio",
    "commission_rate": "commission_rate",
    "platform_fee_rate": "platform_fee_rate",
}


class CliExit(Exception):
    """Raised when the input stream ends."""


def _ask(prompt: str) -> str:
    try:
        return input(prompt)
    except EOFError as exc:
        raise CliExit() from exc


def _benchmark_hint(field: str) -> str:
    key = BENCHMARK_LINKS.get(field)
    bench = get_benchmark(key) if key else None
    if bench is None:
        return ""
    return f" | benchmark {bench.min_range:.0%}-{bench.max_range:.0%}"


def _ask_number(field: str, default: Optional[float] = None) -> float:
    low, high = FIELD_RULES[field]
    label = FIELD_LABELS[field]
    default_text = f" [current: {default:g}]" if default is not None else ""
    while True:
        raw = _ask(f"{label} ({low:g} ~ {high:g}){_benchmark_hint(field)}{default_text}: ").strip()
        if raw == "" and default is not None:
            return float(default)
        try:
            is_percent = raw.endswith("%")
            value = float(raw.rstrip("%"))
        except ValueError:
            print("  Please enter a valid number.")
            continue
        if field in RATIO_FIELDS and (is_percent or value > 1.0):
            value /= 100.0
        if not math.isfinite(value) or value < low or value > high:
            print(f"  Value must be within [{low:g}, {high:g}].")
            continue
        return value


def _ask_text(label: str, default: Optional[str] = None) -> str:
    suffix = f" [{default}]" if default else ""
    while True:
        raw = _ask(f"{label}{suffix}: ").strip()
        if raw:
            return raw
        if default is not None:
            return default
        print("  This value cannot be empty.")


def _ask_business_type(default: Optional[str] = None) -> str:
    print("  Business district types: " + ", ".join(BUSINESS_CIRCLE_TYPES))
    while True:
        raw = _ask_text("Business district type", default).lower()
        if raw in BUSINESS_CIRCLE_TYPES:
            return raw
        print("  Please choose one of the listed types.")


def _ask_categories(existing: Optional[Dict[str, float]] = None) -> Dict[str, float]:
    print("Enter category proportions (percent). Leave the name blank to finish.")
    if existing:
        keep = _ask("Keep existing categories? (y/n) [y]: ").strip().lower()
        if keep in ("", "y", "yes"):
            return dict(existing)
    categories: Dict[str, float] = {}
    while True:
        name = _ask("Category name (blank to finish): ").strip()
        if not name:
            if categories:
                break
            print("  At least one category is required.")
            continue
        while True:
            raw = _ask(f"Proportion of '{name}' (0-100%): ").strip()
            try:
                value = float(raw.rstrip("%"))
            except ValueError:
                print("  Please enter a number.")
                continue
            if value < 0 or value > 100:
                print("  Proportion must be between 0 and 100.")
                continue
            categories[name] = value / 100.0
            break
    total = sum(categories.values())
    if abs(total - 1.0) > 0.01:
        print(f"  Note: proportions sum to {total:.1%}; they will be normalized.")
    return categories


def _show_warnings(project: Project) -> None:
    errors = project.validate()
    for message in errors:
        print(f"  [error] {message}")
    for message in project.consistency_warnings():
        print(f"  [warning] {message}")


def create_project_interactive() -> Project:
    print("\n=== Create a new project ===")
    name = _ask_text("Project (store) name")
    city = _ask_text("City")
    area = _ask_text("Region (area)")
    business_type = _ask_business_type()
    categories = _ask_categories()
    values: Dict[str, float] = {}
    for field in NUMERIC_INPUT_FIELDS:
        values[field] = _ask_number(field)
    project = Project(
        name=name,
        city=city,
        area=area,
        business_circle_type=business_type,
        categories=categories,
        **values,
    )
    _show_warnings(project)
    return project


def edit_parameters(project: Project) -> None:
    fields = ["name", "city", "area", "business_circle_type", "categories"] + list(NUMERIC_INPUT_FIELDS)
    while True:
        print("\n=== Edit parameters ===")
        for index, field in enumerate(fields, start=1):
            value = getattr(project, field)
            if field == "categories":
                value = ", ".join(f"{k}={v:.1%}" for k, v in project.categories.items())
            print(f"  {index:2d}. {FIELD_LABELS.get(field, field)}: {value}")
        choice = _ask("Parameter number to edit (blank to return): ").strip()
        if not choice:
            return
        if not choice.isdigit() or not 1 <= int(choice) <= len(fields):
            print("  Invalid selection.")
            continue
        field = fields[int(choice) - 1]
        if field == "name":
            project.name = _ask_text("Project name", project.name)
        elif field == "city":
            project.city = _ask_text("City", project.city)
        elif field == "area":
            project.area = _ask_text("Region (area)", project.area)
        elif field == "business_circle_type":
            project.business_circle_type = _ask_business_type(project.business_circle_type)
        elif field == "categories":
            project.categories = _ask_categories(project.categories)
        else:
            setattr(project, field, _ask_number(field, getattr(project, field)))
        _show_warnings(project)


def adjust_forecast_settings(project: Project) -> None:
    print("\n=== Forecast settings ===")
    print("  Default subsidy rate 5%, price elasticity 1.5, category influence 1.0.")
    for field in FORECAST_SETTING_FIELDS:
        setattr(project, field, _ask_number(field, getattr(project, field)))
    _show_warnings(project)


def run_analysis(project: Project) -> Dict[str, Any]:
    errors = project.validate()
    if errors:
        print("Cannot run analysis; please fix these errors first:")
        for message in errors:
            print(f"  - {message}")
        return {}
    prediction = predict_daily_orders(project)
    analysis = analyze_costs_and_profits(project, prediction)
    analysis.update(perform_sensitivity_analysis(project, analysis))

    print("\n=== Key performance indicators ===")
    print(f"  Average daily order volume : {analysis['predicted_daily_orders']:.2f}")
    print(f"  Customer unit price (CNY)  : {analysis['avg_item_price']:.2f}")
    print(f"  Gross profit margin        : {analysis['gross_profit_margin']:.2%}")
    print(f"  Net profit, monthly (CNY)  : {analysis['net_profit']:,.2f}")
    payback = analysis["payback_period_months"]
    payback_text = "Never (no payback)" if not math.isfinite(payback) else f"{payback:.1f} months"
    print(f"  Payback period             : {payback_text}")

    print("\n=== Fluctuation curves (multipliers) ===")
    for period, values in prediction["fluctuation_curves"].items():
        print(f"  {period:<8}: {values}")

    print("\n=== Break-even ===")
    be = analysis["break_even_orders_per_day"]
    be_text = f"{be:.2f} orders/day" if math.isfinite(be) else "Not reachable"
    print(f"  Break-even order volume: {be_text}")

    print("\n=== Sensitivity ranking (impact on net profit) ===")
    ranked = sorted(analysis["sensitivity_analysis"], key=lambda item: item[1], reverse=True)
    for rank, (name, impact) in enumerate(ranked, start=1):
        print(f"  {rank:2d}. {FIELD_LABELS.get(name, name)}: {impact * 100:.2f}%")

    print("\n=== Improvement suggestions ===")
    for index, suggestion in enumerate(analysis["suggestions"], start=1):
        print(f"  {index}. {suggestion}")
    return analysis


def _select_project_file() -> Optional[Project]:
    files = list_project_files()
    if not files:
        print(f"No project files found in {PROJECTS_DIR}.")
        return None
    for index, path in enumerate(files, start=1):
        print(f"  {index}. {path.name}")
    raw = _ask("Choose a project number (blank to cancel): ").strip()
    if not raw.isdigit() or not 1 <= int(raw) <= len(files):
        return None
    return load_project(files[int(raw) - 1])


def import_csv_flow() -> list:
    raw = _ask(f"CSV path (blank for template {TEMPLATE_CSV}): ").strip()
    path = raw or str(TEMPLATE_CSV)
    try:
        projects, warnings = import_projects_from_csv(path)
    except (FileNotFoundError, ValueError) as exc:
        print(f"Import failed: {exc}")
        return []
    for message in warnings:
        print(f"  [warning] {message}")
    print(f"Imported {len(projects)} project(s).")
    for index, project in enumerate(projects, start=1):
        print(f"  {index}. {project.name}")
    return projects


def main(argv=None) -> int:
    current: Optional[Project] = None
    last_analysis: Dict[str, Any] = {}
    menu = (
        "\n==== Satellite Store Business Planning and Forecasting ====\n"
        "  1. Create new project\n"
        "  2. Load project (JSON)\n"
        "  3. Save current project\n"
        "  4. Import projects from CSV\n"
        "  5. Edit project parameters\n"
        "  6. Adjust forecast settings\n"
        "  7. Run analysis and show results\n"
        "  8. Export feasibility report (Markdown)\n"
        "  0. Exit\n"
    )
    try:
        while True:
            print(menu)
            if current is not None:
                print(f"Current project: {current.name}")
            choice = _ask("Select an option: ").strip()
            if choice == "1":
                current = create_project_interactive()
                last_analysis = {}
            elif choice == "2":
                loaded = _select_project_file()
                if loaded is not None:
                    current = loaded
                    last_analysis = {}
                    print(f"Loaded project '{current.name}'.")
                else:
                    print("No project loaded.")
            elif choice == "3":
                if current is None:
                    print("No project to save.")
                else:
                    path = save_project(current)
                    print(f"Saved to {path}")
            elif choice == "4":
                projects = import_csv_flow()
                if projects:
                    if _ask("Load one of the imported projects? (y/n) [n]: ").strip().lower() in ("y", "yes"):
                        idx = _ask("Index: ").strip()
                        if idx.isdigit() and 1 <= int(idx) <= len(projects):
                            current = projects[int(idx) - 1]
                            last_analysis = {}
                            print(f"Working on '{current.name}'.")
            elif choice == "5":
                if current is None:
                    print("Create or load a project first.")
                else:
                    edit_parameters(current)
            elif choice == "6":
                if current is None:
                    print("Create or load a project first.")
                else:
                    adjust_forecast_settings(current)
            elif choice == "7":
                if current is None:
                    print("Create or load a project first.")
                else:
                    last_analysis = run_analysis(current)
            elif choice == "8":
                if current is None:
                    print("Create or load a project first.")
                else:
                    if not last_analysis:
                        last_analysis = run_analysis(current)
                    if last_analysis:
                        report = generate_md_report(current, last_analysis)
                        print(f"Feasibility report written to {report}")
            elif choice == "0":
                print("Goodbye.")
                return 0
            else:
                print("Invalid option.")
    except CliExit:
        print("\nInput closed. Exiting.")
        return 0
