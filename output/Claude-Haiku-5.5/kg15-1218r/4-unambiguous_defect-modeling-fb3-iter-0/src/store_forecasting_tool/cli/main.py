"""Interactive command-line interface for the store forecasting tool."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.csv_import import TEMPLATE_PATH, import_projects_from_csv, read_template_columns
from ..core.persistence import list_projects, load_project, save_project
from ..core.project_models import Project, parse_category_text
from ..core.validation import validate_project
from .report_generator import EVALUATION_DIR, format_break_even, format_payback, generate_md_report

# (field name, prompt label, kind, default). kind: "str", "float" or "cat".
FIELD_SPECS: List[Tuple[str, str, str, Any]] = [
    ("name", "Store name", "str", "New Store"),
    ("city", "City", "str", "Shanghai"),
    ("area", "Region / area", "str", "Pudong"),
    ("business_circle_type", "Business district type", "str", "commercial"),
    ("longitude", "Longitude", "float", 121.47),
    ("latitude", "Latitude", "float", 31.23),
    ("categories", "Category proportions (name:ratio,...)", "cat", "main:0.5,drink:0.2,snack:0.3"),
    ("avg_item_price", "Average item price", "float", 35.0),
    ("daily_customers", "Daily passing customer traffic", "float", 500.0),
    ("conversion_rate", "In-store conversion rate (0-1)", "float", 0.3),
    ("ingredient_cost_ratio", "Ingredient cost ratio (0-1)", "float", 0.32),
    ("packaging_cost_ratio", "Packaging cost ratio (0-1)", "float", 0.05),
    ("monthly_rent", "Monthly rent", "float", 30000.0),
    ("monthly_labor_cost", "Monthly labor cost", "float", 45000.0),
    ("monthly_marketing_cost", "Monthly marketing cost", "float", 8000.0),
    ("commission_rate", "Delivery commission rate (0-1)", "float", 0.15),
    ("platform_fee_rate", "Platform fee rate (0-1)", "float", 0.006),
    ("initial_investment", "Initial investment", "float", 400000.0),
    ("platform_subsidy_rate", "Platform subsidy rate (0-1)", "float", 0.05),
    ("price_elasticity", "Price elasticity coefficient", "float", 1.5),
    ("category_influence", "Category influence factor", "float", 1.0),
]

MENU = (
    ("1", "Create new project"),
    ("2", "Load project"),
    ("3", "Save project"),
    ("4", "Import projects from CSV"),
    ("5", "Show CSV template columns"),
    ("6", "Edit parameter"),
    ("7", "Validate current project"),
    ("8", "Run forecast and cost analysis"),
    ("9", "Export feasibility report (Markdown)"),
    ("10", "List saved projects"),
    ("0", "Exit"),
)


@dataclass
class Session:
    """Mutable state of the interactive session."""

    project: Optional[Project] = None
    prediction: Optional[Dict[str, Any]] = None
    analysis: Optional[Dict[str, Any]] = None


def _ask(prompt: str, default: Optional[Any] = None) -> str:
    suffix = "" if default is None else f" [{default}]"
    raw = input(f"{prompt}{suffix}: ").strip()
    if raw == "" and default is not None:
        return str(default)
    return raw


def _ask_value(label: str, kind: str, default: Any) -> Any:
    while True:
        raw = _ask(label, default)
        try:
            if kind == "float":
                return float(raw)
            if kind == "cat":
                return parse_category_text(raw)
            return raw
        except ValueError as exc:
            print(f"Invalid input: {exc}")


def _current_text(value: Any) -> str:
    if isinstance(value, dict):
        return ",".join(f"{k}:{v}" for k, v in value.items())
    return str(value)


def _print_validation(project: Project) -> bool:
    errors, warnings = validate_project(project)
    if not errors and not warnings:
        print("Validation passed.")
        return True
    for message in errors:
        print(f"[ERROR] {message}")
    for message in warnings:
        print(f"[WARNING] {message}")
    return not errors


def _require_project(session: Session) -> Optional[Project]:
    if session.project is None:
        print("No project is loaded. Create, load or import a project first.")
    return session.project


def _create_project(session: Session) -> None:
    values: Dict[str, Any] = {}
    for field_name, label, kind, default in FIELD_SPECS:
        values[field_name] = _ask_value(label, kind, default)
    session.project = Project(**values)
    session.prediction = None
    session.analysis = None
    print(f"Project '{session.project.name}' created.")
    _print_validation(session.project)


def _load_project(session: Session) -> None:
    saved = list_projects()
    if saved:
        print("Saved projects:")
        for path in saved:
            print(f"  {path}")
    path = _ask("Project file path")
    if not path:
        print("No path given.")
        return
    try:
        session.project = load_project(path)
    except (OSError, ValueError) as exc:
        print(f"Failed to load project: {exc}")
        return
    session.prediction = None
    session.analysis = None
    print(f"Project '{session.project.name}' loaded.")
    _print_validation(session.project)


def _save_project(session: Session) -> None:
    project = _require_project(session)
    if project is None:
        return
    path = save_project(project)
    print(f"Project saved to: {path}")


def _show_template() -> None:
    try:
        columns = read_template_columns()
    except OSError as exc:
        print(f"Cannot read template {TEMPLATE_PATH}: {exc}")
        return
    print(f"Template: {TEMPLATE_PATH}")
    for column in columns:
        print(f"  - {column}")


def _summary_row(project: Project) -> Dict[str, Any]:
    prediction = predict_daily_orders(project)
    return analyze_costs_and_profits(project, prediction)


def _import_csv(session: Session) -> None:
    path = _ask("CSV file path", str(TEMPLATE_PATH))
    try:
        projects, errors = import_projects_from_csv(path)
    except (OSError, ValueError) as exc:
        print(f"Import failed: {exc}")
        return
    for message in errors:
        print(f"[SKIPPED] {message}")
    if not projects:
        print("No projects imported.")
        return

    print(f"\n{'Store':<20}{'Orders/day':>12}{'Unit price':>12}{'Margin %':>10}{'Net profit':>14}  Payback")
    for project in projects:
        analysis = _summary_row(project)
        save_project(project)
        print(
            f"{project.name[:19]:<20}{analysis['predicted_daily_orders']:>12.1f}"
            f"{analysis['avg_item_price']:>12.2f}{analysis['gross_profit_margin']:>10.2f}"
            f"{analysis['net_profit']:>14,.2f}  {format_payback(analysis['payback_period_months'])}"
        )
    print(f"Imported and saved {len(projects)} project(s).")
    session.project = projects[0]
    session.prediction = None
    session.analysis = None


def _edit_parameter(session: Session) -> None:
    project = _require_project(session)
    if project is None:
        return
    names = [spec[0] for spec in FIELD_SPECS]
    field_name = _ask("Parameter name (" + ", ".join(names) + ")")
    spec = next((s for s in FIELD_SPECS if s[0] == field_name), None)
    if spec is None:
        print(f"Unknown parameter '{field_name}'.")
        return
    current = getattr(project, field_name)
    value = _ask_value(spec[1], spec[2], _current_text(current))
    setattr(project, field_name, value)
    project.last_modified_at = datetime.now()
    session.prediction = None
    session.analysis = None
    print(f"'{field_name}' updated.")
    _print_validation(project)


def _fmt_break_even(value: float) -> str:
    return f"{value:.1f}" if math.isfinite(value) else "Not reachable"


def _print_results(analysis: Dict[str, Any]) -> None:
    print("\n=== Key performance indicators (monthly where applicable) ===")
    print(f"Average daily orders      : {analysis['predicted_daily_orders']:.1f}")
    print(f"Customer unit price       : {analysis['avg_item_price']:.2f}")
    print(f"Gross profit margin       : {analysis['gross_profit_margin']:.2f} %")
    print(f"Monthly net profit        : {analysis['net_profit']:,.2f}")
    print(f"Payback period            : {format_payback(analysis['payback_period_months'])}")
    print(f"Break-even daily orders   : {format_break_even(analysis['break_even_daily_orders'])}")

    print("\n=== Break-even scenarios ===")
    for s in analysis.get("break_even_scenarios", []):
        print(
            f"orders/day {s['order_volume']:>8.1f} | revenue {s['total_revenue']:>12,.2f} | "
            f"cost {s['total_cost']:>12,.2f} | profit {s['profit']:>12,.2f}"
        )

    print("\n=== Sensitivity ranking (net profit swing for +/-10%) ===")
    for rank, (name, swing) in enumerate(analysis.get("sensitivity_analysis", []), start=1):
        print(f"{rank:>2}. {name:<32} {float(swing):>12,.2f}")

    print("\n=== Improvement suggestions ===")
    for i, text in enumerate(analysis.get("suggestions", []), start=1):
        print(f"{i}. {text}")


def _run_analysis(session: Session) -> bool:
    project = _require_project(session)
    if project is None:
        return False
    if not _print_validation(project):
        print("Fix the errors above before running the analysis.")
        return False
    prediction = predict_daily_orders(project)
    analysis = analyze_costs_and_profits(project, prediction)
    sensitivity = perform_sensitivity_analysis(project, analysis)
    session.prediction = prediction
    session.analysis = {**analysis, **sensitivity}
    _print_results(session.analysis)
    return True


def _export_report(session: Session) -> None:
    project = _require_project(session)
    if project is None:
        return
    if session.analysis is None and not _run_analysis(session):
        return
    report_path = generate_md_report(project, session.analysis or {})
    print(f"Report written to: {report_path}")
    print(f"Break-even chart written to: {EVALUATION_DIR / f'{project.name}_break_even_chart.png'}")


def _list_saved() -> None:
    paths = list_projects()
    if not paths:
        print("No saved projects.")
        return
    for path in paths:
        print(path)


def main() -> None:
    """Run the interactive menu loop."""
    session = Session()
    print("Satellite Store Business Planning and Forecasting System")
    try:
        while True:
            print("\n--- Main menu ---")
            for key, label in MENU:
                print(f"{key:>3}. {label}")
            choice = _ask("Select an option")
            if choice == "0":
                break
            if choice == "1":
                _create_project(session)
            elif choice == "2":
                _load_project(session)
            elif choice == "3":
                _save_project(session)
            elif choice == "4":
                _import_csv(session)
            elif choice == "5":
                _show_template()
            elif choice == "6":
                _edit_parameter(session)
            elif choice == "7":
                project = _require_project(session)
                if project is not None:
                    _print_validation(project)
            elif choice == "8":
                _run_analysis(session)
            elif choice == "9":
                _export_report(session)
            elif choice == "10":
                _list_saved()
            else:
                print("Unknown option.")
    except (EOFError, KeyboardInterrupt):
        print("\nExiting.")
    print("Goodbye.")
