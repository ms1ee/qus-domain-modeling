"""Interactive command-line interface."""

from __future__ import annotations

import dataclasses
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Optional

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core import project_storage
from ..core.csv_import import TEMPLATE_PATH, import_projects_from_csv
from ..core.project_models import Project
from ..core.validation import validate_project
from .input_handler import (
    InputCancelled,
    ask_number,
    ask_text,
    create_project_interactively,
    read_line,
)
from .report_generator import EVALUATION_DIR, generate_md_report

MENU = """
==== Satellite Store Business Planning and Forecasting ====
 1. Create a new project
 2. Load a project (JSON)
 3. Save current project (JSON)
 4. Import projects from CSV (template: src/data/template.csv)
 5. Adjust operational variables
 6. Validate current project
 7. Run forecast, cost analysis and break-even report
 8. Export feasibility report (Markdown)
 0. Exit
"""


@dataclass
class AppState:
    project: Optional[Project] = None


def _ask_yes_no(prompt: str, default: bool = True) -> bool:
    suffix = "[Y/n]" if default else "[y/N]"
    raw = read_line(f"{prompt} {suffix}: ").strip().lower()
    if not raw:
        return default
    return raw in ("y", "yes")


def _print_validation(project: Project) -> bool:
    errors, warnings = validate_project(project)
    if not errors and not warnings:
        print("  Validation passed with no issues.")
    for message in errors:
        print(f"  [ERROR] {message}")
    for message in warnings:
        print(f"  [WARNING] {message}")
    return not errors


def _analyze(project: Project) -> Dict[str, Any]:
    prediction = predict_daily_orders(project)
    results = analyze_costs_and_profits(project, prediction)
    sensitivity = perform_sensitivity_analysis(project, results)
    return {"prediction": prediction, "analysis": results, "sensitivity": sensitivity}


def _fmt_payback(value: float) -> str:
    return f"{value:.1f} months" if math.isfinite(value) else "Never pays back"


def _fmt_orders(value: float) -> str:
    return f"{value:.1f}" if math.isfinite(value) else "Not reachable"


def _print_kpis(bundle: Dict[str, Any]) -> None:
    a = bundle["analysis"]
    print("\n--- Key performance indicators ---")
    print(f"  Average daily order volume : {a['predicted_daily_orders']:.1f}")
    print(f"  Customer unit price        : {a['avg_item_price']:.2f}")
    print(f"  Gross profit margin        : {a['gross_profit_margin']:.2%}")
    print(f"  Net profit (monthly)       : {a['net_profit']:,.2f}")
    print(f"  Payback period             : {_fmt_payback(a['payback_period_months'])}")


def _print_cost_structure(bundle: Dict[str, Any]) -> None:
    a = bundle["analysis"]
    print("\n--- Cost structure (monthly) ---")
    print(f"  Monthly revenue       : {a['monthly_revenue']:,.2f}")
    print(f"  Variable cost         : {a['monthly_variable_cost']:,.2f}")
    print(f"  Fixed cost (incl. dep): {a['monthly_fixed_cost']:,.2f}")
    print(f"  Variable cost / order : {a['variable_cost_per_order']:.2f}")
    print(f"  Contribution / order  : {a['contribution_per_order']:.2f} ({a['contribution_margin']:.1%})")


def _print_break_even(bundle: Dict[str, Any]) -> None:
    a = bundle["analysis"]
    print("\n--- Break-even analysis ---")
    print(f"  Break-even daily orders : {_fmt_orders(a['break_even_daily_orders'])}")
    print(f"  Forecast daily orders   : {a['predicted_daily_orders']:.1f}")
    print(f"  Margin of safety        : {a['margin_of_safety']:.1%}")


def _print_fluctuation(bundle: Dict[str, Any]) -> None:
    p = bundle["prediction"]
    print("\n--- Order fluctuation curve (STL-style decomposition) ---")
    print(f"  Weekday orders/day : {p['weekday_orders']:.1f} (factor {p['fluctuation_curves']['weekday']:.3f})")
    print(f"  Weekend orders/day : {p['weekend_orders']:.1f} (factor {p['fluctuation_curves']['weekend']:.3f})")
    print(f"  Holiday orders/day : {p['holiday_orders']:.1f} (factor {p['fluctuation_curves']['holiday']:.3f})")


def _print_sensitivity(bundle: Dict[str, Any]) -> None:
    pairs = bundle["sensitivity"]["sensitivity_analysis"]
    ranking = sorted(pairs, key=lambda pair: abs(pair[1]), reverse=True)
    print("\n--- Sensitivity ranking (net profit change for +10% input) ---")
    for rank, (name, value) in enumerate(ranking, start=1):
        print(f"  {rank:>2}. {name:<26} {value:+.2f}%")


def _print_suggestions(bundle: Dict[str, Any]) -> None:
    print("\n--- Improvement suggestions ---")
    for i, text in enumerate(bundle["sensitivity"]["suggestions"], start=1):
        print(f"  {i}. {text}")


def _require_project(state: AppState) -> Optional[Project]:
    if state.project is None:
        print("No project is loaded. Create, load or import a project first.")
        return None
    return state.project


def _create(state: AppState) -> None:
    project = create_project_interactively()
    state.project = project
    _print_validation(project)
    if _ask_yes_no("Save this project to src/data/projects/?", default=True):
        path = project_storage.save_project(project)
        print(f"  Saved to {path}")


def _load(state: AppState) -> None:
    names = project_storage.list_project_names()
    if names:
        print("Saved projects: " + ", ".join(names))
    else:
        print("No saved projects found in src/data/projects/.")
    name = ask_text("Project name or JSON file path")
    project = project_storage.load_project(name)
    state.project = project
    print(f"  Loaded project '{project.name}'.")
    _print_validation(project)


def _save(state: AppState) -> None:
    project = _require_project(state)
    if project is None:
        return
    path = project_storage.save_project(project)
    print(f"  Saved to {path}")


def _import(state: AppState) -> None:
    raw = read_line(f"CSV file path [{TEMPLATE_PATH}]: ").strip()
    path = Path(raw) if raw else TEMPLATE_PATH
    projects = import_projects_from_csv(path)
    print(f"  Imported {len(projects)} project(s) from {path}.")
    for project in projects:
        print(f"\n## Project: {project.name}")
        _print_validation(project)
        bundle = _analyze(project)
        a = bundle["analysis"]
        print(
            f"  Key metrics -> daily orders: {a['predicted_daily_orders']:.1f}, "
            f"unit price: {a['avg_item_price']:.2f}, gross margin: {a['gross_profit_margin']:.1%}, "
            f"net profit: {a['net_profit']:,.2f}, payback: {_fmt_payback(a['payback_period_months'])}"
        )
    if projects:
        state.project = projects[0]
        print(f"  Current project set to '{projects[0].name}'.")
        if _ask_yes_no("Save all imported projects to src/data/projects/?", default=True):
            for project in projects:
                project_storage.save_project(project)
            print("  Projects saved.")


def _adjust(state: AppState) -> None:
    project = _require_project(state)
    if project is None:
        return
    print("\n--- Adjust operational variables (press Enter to keep current value) ---")
    subsidy = ask_number(
        "Platform subsidy rate", default=project.platform_subsidy_rate, lo=0.0, hi=0.5
    )
    elasticity = ask_number(
        "Price elasticity coefficient", default=project.price_elasticity, lo=0.1, hi=5.0
    )
    influence = ask_number(
        "Category influence factor", default=project.category_influence_factor, lo=0.5, hi=1.5
    )
    state.project = dataclasses.replace(
        project,
        platform_subsidy_rate=subsidy,
        price_elasticity=elasticity,
        category_influence_factor=influence,
    )
    print("  Variables updated.")
    _print_validation(state.project)


def _validate(state: AppState) -> None:
    project = _require_project(state)
    if project is not None:
        _print_validation(project)


def _analysis(state: AppState) -> None:
    project = _require_project(state)
    if project is None:
        return
    bundle = _analyze(project)
    _print_kpis(bundle)
    _print_cost_structure(bundle)
    _print_fluctuation(bundle)
    _print_break_even(bundle)
    _print_sensitivity(bundle)
    _print_suggestions(bundle)


def _export(state: AppState) -> None:
    project = _require_project(state)
    if project is None:
        return
    bundle = _analyze(project)
    results = {**bundle["analysis"], **bundle["sensitivity"]}
    md_path = generate_md_report(project, results)
    print(f"  Feasibility report written to {md_path}")
    print(f"  Break-even chart written to {EVALUATION_DIR / (project.name + '_break_even_chart.png')}")


def main(argv: Optional[list] = None) -> int:
    """Run the interactive menu loop. Returns a process exit code."""
    state = AppState()
    print("Satellite Store Business Planning and Forecasting System")
    actions = {
        "1": _create,
        "2": _load,
        "3": _save,
        "4": _import,
        "5": _adjust,
        "6": _validate,
        "7": _analysis,
        "8": _export,
    }
    while True:
        print(MENU)
        try:
            choice = read_line("Select an option: ").strip()
            if choice == "0":
                print("Goodbye.")
                return 0
            action = actions.get(choice)
            if action is None:
                print("Unknown option, please try again.")
                continue
            action(state)
        except InputCancelled:
            print("\nInput closed. Exiting.")
            return 0
        except (OSError, ValueError, KeyError, TypeError) as exc:
            print(f"  Error: {exc}")
