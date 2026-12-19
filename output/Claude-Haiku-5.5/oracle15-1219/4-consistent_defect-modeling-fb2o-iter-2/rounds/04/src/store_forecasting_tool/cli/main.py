"""Interactive command-line interface for the forecasting system."""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import (
    DEFAULT_CATEGORY_INFLUENCE,
    DEFAULT_PRICE_ELASTICITY,
    DEFAULT_SUBSIDY_RATE,
    predict_daily_orders,
)
from ..core.csv_importer import TEMPLATE_PATH, extract_key_metrics, import_projects_from_csv
from ..core.project_io import PROJECTS_DIR, list_project_files, load_project, save_project
from ..core.project_models import Project
from ..core.validation import FIELD_RULES, consistency_warnings, validate_project
from .report_generator import generate_md_report

PROMPT_FIELDS = [
    ("name", "Store name", None, "str"),
    ("city", "City", None, "str"),
    ("area", "Region / area", None, "str"),
    ("business_circle_type",
     "Business district type (e.g. commercial, office, residential, transit, university, tourist)",
     None, "str"),
    ("longitude", "Longitude (degrees)", None, "float"),
    ("latitude", "Latitude (degrees)", None, "float"),
    ("categories", "Category composition (e.g. Rice:0.5,Noodles:0.3,Drinks:0.2)", None, "categories"),
    ("avg_item_price", "Average item price", 35.0, "float"),
    ("daily_customers", "Daily customer flow nearby", 400.0, "float"),
    ("conversion_rate", "Order conversion rate (0-1)", 0.30, "float"),
    ("ingredient_cost_ratio", "Ingredient cost ratio (0-1)", 0.32, "float"),
    ("packaging_cost_ratio", "Packaging cost ratio (0-1)", 0.04, "float"),
    ("monthly_rent", "Monthly rent", 30000.0, "float"),
    ("monthly_labor_cost", "Monthly labor cost", 60000.0, "float"),
    ("monthly_marketing_cost", "Monthly marketing cost", 5000.0, "float"),
    ("commission_rate", "Commission rate (0-1)", 0.03, "float"),
    ("platform_fee_rate", "Platform fee rate (0-1)", 0.18, "float"),
    ("initial_investment", "Initial investment", 300000.0, "float"),
]


class CliSession:
    """Holds the current project, forecast parameters and last analysis."""

    def __init__(self) -> None:
        self.project: Optional[Project] = None
        self.params: Dict[str, float] = {
            "subsidy_rate": DEFAULT_SUBSIDY_RATE,
            "price_elasticity": DEFAULT_PRICE_ELASTICITY,
            "category_influence": DEFAULT_CATEGORY_INFLUENCE,
        }
        self.results: Optional[Dict[str, Any]] = None


def _input(prompt: str) -> str:
    return input(prompt)


def _confirm(prompt: str) -> bool:
    return _input(f"{prompt} (y/n): ").strip().lower() in ("y", "yes")


def _read_text(label: str) -> str:
    while True:
        raw = _input(f"{label}: ").strip()
        if raw:
            return raw
        print("A value is required.")


def _read_float(label: str, field_name: str, default: Optional[float]) -> float:
    suffix = f" [{default}]" if default is not None else ""
    while True:
        raw = _input(f"{label}{suffix}: ").strip()
        if not raw:
            if default is not None:
                return float(default)
            print("A value is required.")
            continue
        try:
            value = float(raw.replace(",", "").replace("%", ""))
            if "%" in raw:
                value /= 100.0
        except ValueError:
            print("Please enter a number.")
            continue
        if not math.isfinite(value):
            print("Please enter a finite number.")
            continue
        rule = FIELD_RULES.get(field_name)
        if rule is not None:
            message = rule.check(value)
            if message:
                print(message)
                continue
        return value


def _read_categories() -> Dict[str, float]:
    while True:
        raw = _input("Category composition (e.g. Rice:0.5,Noodles:0.3,Drinks:0.2): ").strip()
        if not raw:
            print("At least one category is required.")
            continue
        categories: Dict[str, float] = {}
        ok = True
        for part in raw.split(","):
            if ":" not in part:
                print(f"Invalid entry '{part.strip()}'. Use name:ratio.")
                ok = False
                break
            name, ratio_text = part.split(":", 1)
            try:
                ratio = float(ratio_text.strip().replace("%", ""))
            except ValueError:
                print(f"Invalid ratio for '{name.strip()}'.")
                ok = False
                break
            if ratio > 1:
                ratio /= 100.0
            categories[name.strip()] = ratio
        if ok and categories:
            return categories


def create_project_interactively() -> Optional[Project]:
    """Collect project inputs, validate them and return a Project (or None)."""
    values: Dict[str, Any] = {}
    for field_name, label, default, kind in PROMPT_FIELDS:
        if kind == "str":
            values[field_name] = _read_text(label)
        elif kind == "categories":
            values[field_name] = _read_categories()
        else:
            values[field_name] = _read_float(label, field_name, default)

    project = Project(**values)
    errors = validate_project(project)
    if errors:
        print("Input validation failed:")
        for message in errors:
            print(f"  - {message}")
        return None

    warnings_list = consistency_warnings(project)
    if warnings_list:
        print("Consistency warnings:")
        for message in warnings_list:
            print(f"  - {message}")
        if not _confirm("Continue with these inputs?"):
            return None
    return project


def _fmt(value: float, digits: int = 2) -> str:
    if not math.isfinite(value):
        return "Not reached"
    return f"{value:,.{digits}f}"


def run_analysis(session: CliSession) -> Dict[str, Any]:
    """Run forecasting, cost analysis and sensitivity analysis for the session project."""
    if session.project is None:
        raise ValueError("No project loaded.")
    prediction = predict_daily_orders(
        session.project,
        subsidy_rate=session.params["subsidy_rate"],
        price_elasticity=session.params["price_elasticity"],
        category_influence=session.params["category_influence"],
    )
    results = analyze_costs_and_profits(session.project, prediction)
    results.update(perform_sensitivity_analysis(session.project, results))
    session.results = results
    return results


def print_kpis(results: Dict[str, Any]) -> None:
    """Print key performance indicators, break-even and sensitivity summaries."""
    print("\n=== Key Performance Indicators ===")
    print(f"Average daily order volume : {_fmt(results['predicted_daily_orders'], 1)}")
    print(f"Customer unit price        : {_fmt(results['avg_item_price'])}")
    print(f"Gross profit margin        : {results['gross_profit_margin'] * 100:.2f}%")
    print(f"Net profit (monthly)       : {_fmt(results['net_profit'])}")
    print(f"Payback period (months)    : {_fmt(results['payback_period_months'], 1)}")

    print("\n=== Break-even ===")
    print(f"Break-even orders per day  : {_fmt(results['break_even_orders_per_day'], 1)}")
    print(f"Break-even monthly revenue : {_fmt(results['break_even_revenue_monthly'])}")

    print("\n=== Sensitivity ranking (impact on monthly net profit) ===")
    ranked = sorted(results.get("sensitivity_analysis", []),
                    key=lambda item: item[1], reverse=True)
    for rank, (name, impact) in enumerate(ranked, start=1):
        print(f"{rank}. {name}: {_fmt(impact)}")

    print("\n=== Improvement suggestions ===")
    for index, text in enumerate(results.get("suggestions", []), start=1):
        print(f"{index}. {text}")


def _require_project(session: CliSession) -> bool:
    if session.project is None:
        print("No project loaded. Create, load or import a project first.")
        return False
    return True


def _menu_create(session: CliSession) -> None:
    project = create_project_interactively()
    if project is None:
        print("Project was not created.")
        return
    session.project = project
    session.results = None
    path = save_project(project)
    print(f"Project created and saved to {path}")


def _menu_load(session: CliSession) -> None:
    files = list_project_files()
    if files:
        print("Available project files:")
        for index, path in enumerate(files, start=1):
            print(f"  {index}. {path.name}")
    else:
        print(f"No project files found in {PROJECTS_DIR}.")
    raw = _input("Enter a number, a file name or a path (blank to cancel): ").strip()
    if not raw:
        return
    try:
        if raw.isdigit() and files and 1 <= int(raw) <= len(files):
            target: str = str(files[int(raw) - 1])
        else:
            target = raw
        session.project = load_project(target)
        session.results = None
        print(f"Loaded project '{session.project.name}'.")
    except (OSError, ValueError, KeyError) as exc:
        print(f"Could not load project: {exc}")


def _menu_save(session: CliSession) -> None:
    if not _require_project(session):
        return
    path = save_project(session.project)
    print(f"Project saved to {path}")


def _menu_import(session: CliSession) -> None:
    raw = _input(f"CSV path [{TEMPLATE_PATH}]: ").strip() or str(TEMPLATE_PATH)
    try:
        projects = import_projects_from_csv(raw)
    except (OSError, ValueError) as exc:
        print(f"CSV import failed: {exc}")
        return
    if not projects:
        print("No valid rows were imported.")
        return
    print("Imported stores:")
    for index, project in enumerate(projects, start=1):
        metrics = extract_key_metrics(project)
        print(f"  {index}. {project.name} | price {_fmt(metrics['avg_item_price'])} | "
              f"customers {_fmt(metrics['daily_customers'], 0)} | "
              f"conversion {metrics['conversion_rate'] * 100:.1f}% | "
              f"rent {_fmt(metrics['monthly_rent'], 0)}")

    choice = _input("Select a store number to load (blank to skip): ").strip()
    if choice.isdigit() and 1 <= int(choice) <= len(projects):
        session.project = projects[int(choice) - 1]
        session.results = None
        print(f"Loaded '{session.project.name}'.")
    if _confirm("Save all imported stores as project files?"):
        for project in projects:
            path = save_project(project)
            print(f"Saved {path}")


def _menu_params(session: CliSession) -> None:
    print("Current forecast parameters:")
    print(f"  subsidy rate: {session.params['subsidy_rate']:.3f}")
    print(f"  price elasticity: {session.params['price_elasticity']:.2f}")
    print(f"  category influence factor: {session.params['category_influence']:.2f}")
    session.params["subsidy_rate"] = _read_float(
        "Platform subsidy rate (0-0.5)", "subsidy_rate", session.params["subsidy_rate"])
    session.params["price_elasticity"] = _read_float(
        "Price elasticity coefficient (0-5)", "price_elasticity", session.params["price_elasticity"])
    session.params["category_influence"] = _read_float(
        "Category influence factor (0-3)", "category_influence", session.params["category_influence"])
    session.results = None
    print("Forecast parameters updated.")


def _menu_analysis(session: CliSession) -> None:
    if not _require_project(session):
        return
    results = run_analysis(session)
    print_kpis(results)


def _menu_export(session: CliSession) -> None:
    if not _require_project(session):
        return
    if session.results is None:
        run_analysis(session)
    path = generate_md_report(session.project, session.results)
    print(f"Feasibility report written to {path}")


def _print_menu() -> None:
    print("\n==== Satellite Store Business Planning & Forecasting ====")
    print("1. Create new project")
    print("2. Load project")
    print("3. Save current project")
    print("4. Import projects from CSV")
    print("5. Adjust forecast parameters")
    print("6. Run analysis and show KPIs")
    print("7. Export feasibility report (Markdown)")
    print("8. Exit")


def main(argv: Optional[List[str]] = None) -> int:
    """Run the interactive command-line loop. Returns an exit code."""
    session = CliSession()
    handlers = {
        "1": _menu_create,
        "2": _menu_load,
        "3": _menu_save,
        "4": _menu_import,
        "5": _menu_params,
        "6": _menu_analysis,
        "7": _menu_export,
    }
    try:
        while True:
            _print_menu()
            choice = _input("Select an option: ").strip()
            if choice == "8":
                print("Goodbye.")
                return 0
            handler = handlers.get(choice)
            if handler is None:
                print("Invalid option.")
                continue
            try:
                handler(session)
            except (OSError, ValueError, KeyError) as exc:
                print(f"Operation failed: {exc}")
    except (EOFError, KeyboardInterrupt):
        print("\nExiting.")
        return 0
