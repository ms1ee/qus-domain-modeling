"""Interactive command-line interface for the store forecasting tool."""

from __future__ import annotations

import dataclasses
from typing import Callable, Dict, List, Optional, Tuple

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.csv_importer import import_projects_from_csv
from ..core.project_models import (
    BENCHMARKS,
    DEFAULT_CATEGORY_INFLUENCE_FACTOR,
    DEFAULT_PLATFORM_SUBSIDY_RATE,
    DEFAULT_PRICE_ELASTICITY,
    TEMPLATE_CSV_PATH,
    Project,
    list_projects,
    load_project,
    save_project,
)
from .report_generator import EVALUATION_DIR, generate_md_report

PROMPT_FIELDS: List[Tuple[str, str, Callable]] = [
    ("name", "Store name", str),
    ("city", "City", str),
    ("area", "Region / district", str),
    ("business_circle_type", "Business district type (core commercial, office, residential, campus, transport hub, tourist, other)", str),
    ("longitude", "Longitude", float),
    ("latitude", "Latitude", float),
    ("avg_item_price", "Average item list price", float),
    ("daily_customers", "Daily potential customers (exposure base)", float),
    ("conversion_rate", "Base in-store conversion rate (0-1, benchmark 0.10-0.40)", float),
    ("ingredient_cost_ratio", "Ingredient cost ratio (0-1, benchmark 0.28-0.36)", float),
    ("packaging_cost_ratio", "Packaging cost ratio (0-1, benchmark 0.02-0.06)", float),
    ("monthly_rent", "Monthly rent", float),
    ("monthly_labor_cost", "Monthly core labor cost", float),
    ("monthly_marketing_cost", "Monthly marketing cost", float),
    ("commission_rate", "Commission rate (0-1, benchmark 0.03-0.10)", float),
    ("platform_fee_rate", "Platform fee rate (0-1, benchmark 0-0.08)", float),
    ("initial_investment", "Initial investment", float),
    ("platform_subsidy_rate", "Platform subsidy rate (0-1)", float),
    ("price_elasticity", "Price elasticity coefficient", float),
    ("category_influence_factor", "Category influence factor", float),
]

OPTIONAL_DEFAULTS: Dict[str, float] = {
    "longitude": 0.0,
    "latitude": 0.0,
    "monthly_marketing_cost": 0.0,
    "platform_subsidy_rate": DEFAULT_PLATFORM_SUBSIDY_RATE,
    "price_elasticity": DEFAULT_PRICE_ELASTICITY,
    "category_influence_factor": DEFAULT_CATEGORY_INFLUENCE_FACTOR,
}


def _ask(label: str, default=None, cast: Callable = float):
    while True:
        suffix = f" [{default}]" if default is not None else ""
        raw = input(f"{label}{suffix}: ").strip()
        if raw == "":
            if default is not None:
                return default
            print("A value is required.")
            continue
        try:
            return cast(raw)
        except ValueError:
            print(f"Invalid value for '{label}': {raw!r}")


def parse_categories(text: str) -> Dict[str, float]:
    """Parse 'name:ratio, name:ratio' into a dict; ratios may be given as percentages."""
    result: Dict[str, float] = {}
    for part in text.replace(";", ",").split(","):
        part = part.strip()
        if not part:
            continue
        if ":" not in part:
            raise ValueError(f"invalid entry {part!r}; use name:ratio")
        name, value = part.split(":", 1)
        value = value.strip()
        ratio = float(value[:-1]) / 100.0 if value.endswith("%") else float(value)
        result[name.strip()] = ratio
    if not result:
        raise ValueError("at least one category is required")
    total = sum(result.values())
    if 1.0 < total <= 100.0:
        result = {k: v / 100.0 for k, v in result.items()}
    return result


def _ask_categories(default: Optional[Dict[str, float]]) -> Dict[str, float]:
    default_text = ",".join(f"{k}:{v}" for k, v in default.items()) if default else None
    while True:
        raw = _ask("Category ratios (name:ratio, comma separated, should sum to 1)", default_text, str)
        try:
            return parse_categories(raw)
        except ValueError as exc:
            print(f"Invalid categories: {exc}")


def _collect_project(defaults: Optional[Dict[str, object]] = None) -> Optional[Project]:
    defaults = dict(defaults or {})
    while True:
        values: Dict[str, object] = {}
        for key, label, cast in PROMPT_FIELDS:
            default = defaults.get(key, OPTIONAL_DEFAULTS.get(key))
            values[key] = _ask(label, default, cast)
        values["categories"] = _ask_categories(defaults.get("categories"))  # type: ignore[arg-type]
        try:
            project = Project(**values)  # type: ignore[arg-type]
        except ValueError as exc:
            print(f"Validation failed: {exc}")
            defaults = values
            if input("Re-enter the parameters? (y/n): ").strip().lower() != "y":
                return None
            continue
        for note in project.consistency_warnings():
            print(f"  [note] {note}")
        return project


def compute_all(project: Project) -> Tuple[dict, dict]:
    prediction = predict_daily_orders(project)
    analysis = analyze_costs_and_profits(project, prediction)
    analysis.update(perform_sensitivity_analysis(project, analysis))
    return prediction, analysis


def extract_key_metrics(project: Project) -> Dict[str, object]:
    """Key performance metrics used for quick review and import summaries."""
    _, analysis = compute_all(project)
    return {
        "store": project.name,
        "avg_daily_orders": analysis["predicted_daily_orders"],
        "customer_unit_price": analysis["avg_item_price"],
        "gross_profit_margin": analysis["gross_profit_margin"],
        "monthly_net_profit": analysis["net_profit"],
        "payback_period_months": analysis["payback_period_months"],
    }


def _print_metrics(metrics: Dict[str, object]) -> None:
    payback = float(metrics["payback_period_months"])  # type: ignore[arg-type]
    payback_text = "never" if payback == float("inf") else f"{payback:.1f} months"
    print(f"  Store:                 {metrics['store']}")
    print(f"  Avg daily orders:      {float(metrics['avg_daily_orders']):,.1f}")  # type: ignore[arg-type]
    print(f"  Customer unit price:   {float(metrics['customer_unit_price']):,.2f}")  # type: ignore[arg-type]
    print(f"  Gross profit margin:   {float(metrics['gross_profit_margin']):.1%}")  # type: ignore[arg-type]
    print(f"  Net profit (monthly):  {float(metrics['monthly_net_profit']):,.2f}")  # type: ignore[arg-type]
    print(f"  Payback period:        {payback_text}")


def _show_benchmarks() -> None:
    print("\nIndustry benchmark values:")
    for key, (low, high) in BENCHMARKS.items():
        print(f"  {key:<24} {low:g} - {high:g}")


def _run_and_show(project: Project) -> Tuple[dict, dict]:
    prediction, analysis = compute_all(project)
    print("\n=== Key Performance Indicators ===")
    _print_metrics(extract_key_metrics(project))
    print("\nFluctuation curves (orders/day):")
    print(f"  Weekday: {float(prediction['period_orders']['weekday']):,.1f}")  # type: ignore[index]
    print(f"  Weekend: {float(prediction['period_orders']['weekend']):,.1f}")  # type: ignore[index]
    print(f"  Holiday: {float(prediction['period_orders']['holiday']):,.1f}")  # type: ignore[index]
    print(f"\nBreak-even: {float(analysis['break_even_monthly_orders']):,.0f} orders/month")  # type: ignore[arg-type]
    print("\nSuggestions:")
    for i, text in enumerate(analysis["suggestions"]):  # type: ignore[index]
        print(f"  {i + 1}. {text}")
    return prediction, analysis


def _edit_project(project: Project) -> Project:
    editable = [(k, l, c) for k, l, c in PROMPT_FIELDS if k != "name"]
    editable.append(("categories", "Category ratios", None))
    print("\nEditable parameters:")
    for i, (key, label, _) in enumerate(editable):
        print(f"  {i + 1:>2}. {label}")
    choice = _ask("Parameter number", None, int)
    if not 1 <= choice <= len(editable):
        print("Invalid parameter number.")
        return project
    key, label, cast = editable[choice - 1]
    if key == "categories":
        new_value = _ask_categories(project.categories)
    else:
        new_value = _ask(label, getattr(project, key), cast)
    try:
        return dataclasses.replace(project, **{key: new_value})
    except ValueError as exc:
        print(f"Change rejected: {exc}")
        return project


class _Session:
    def __init__(self) -> None:
        self.project: Optional[Project] = None


def _import_flow(session: _Session) -> None:
    raw = input(f"CSV path [{TEMPLATE_CSV_PATH}]: ").strip()
    path = raw or str(TEMPLATE_CSV_PATH)
    projects, errors = import_projects_from_csv(path)
    for error in errors:
        print(f"  [skipped] {error}")
    if not projects:
        print("No valid projects imported.")
        return
    print(f"\nImported {len(projects)} project(s). Key metrics:")
    for project in projects:
        print("-" * 40)
        _print_metrics(extract_key_metrics(project))
    if input("Save imported projects to the projects directory? (y/n): ").strip().lower() == "y":
        for project in projects:
            print(f"  saved {save_project(project)}")
    session.project = projects[0]
    print(f"Current project set to '{session.project.name}'.")


def print_menu(session: _Session) -> None:
    current = session.project.name if session.project else "(none)"
    print("\n==== Satellite Store Planning & Forecasting ====")
    print(f"Current project: {current}")
    print("1. Create new project")
    print("2. Load project")
    print("3. Edit current project parameters")
    print("4. Show industry benchmarks")
    print("5. Run forecast and cost analysis")
    print("6. Export feasibility report (Markdown)")
    print("7. Save current project")
    print("8. Bulk import from CSV")
    print("9. List saved projects")
    print("0. Exit")


def main(argv: Optional[List[str]] = None) -> int:
    session = _Session()
    while True:
        print_menu(session)
        choice = input("Select an option: ").strip()
        try:
            if choice == "0":
                print("Goodbye.")
                return 0
            elif choice == "1":
                project = _collect_project()
                if project:
                    session.project = project
                    print(f"Project '{project.name}' created.")
            elif choice == "2":
                names = list_projects()
                if names:
                    print("Saved projects: " + ", ".join(names))
                target = _ask("Project name or JSON path", None, str)
                session.project = load_project(target)
                print(f"Loaded '{session.project.name}'.")
            elif choice == "3":
                if session.project is None:
                    print("No project loaded.")
                else:
                    session.project = _edit_project(session.project)
            elif choice == "4":
                _show_benchmarks()
            elif choice == "5":
                if session.project is None:
                    print("No project loaded.")
                else:
                    _run_and_show(session.project)
            elif choice == "6":
                if session.project is None:
                    print("No project loaded.")
                else:
                    _, analysis = compute_all(session.project)
                    report_path = generate_md_report(session.project, analysis)
                    print(f"Report written to {report_path}")
                    print(f"Charts directory: {EVALUATION_DIR}")
            elif choice == "7":
                if session.project is None:
                    print("No project loaded.")
                else:
                    print(f"Saved to {save_project(session.project)}")
            elif choice == "8":
                _import_flow(session)
            elif choice == "9":
                names = list_projects()
                print("No saved projects." if not names else "\n".join(f"- {n}" for n in names))
            else:
                print("Unknown option.")
        except (ValueError, FileNotFoundError, OSError) as exc:
            print(f"Error: {exc}")
        except KeyboardInterrupt:
            print("\nInterrupted.")
            return 130
