"""Interactive command-line interface for the forecasting tool."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable, Dict, Optional

from ..analysis.cost_analyzer import FACTOR_LABELS, analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.csv_importer import TEMPLATE_PATH, import_projects_from_csv
from ..core.project_models import Project
from ..core.project_storage import list_project_files, load_project, save_project
from .input_handler import (
    adjust_simulation_parameters,
    create_project_interactively,
    prompt_yes_no,
)
from .report_generator import EVALUATION_DIR, generate_md_report

MENU = """
==================== Main Menu ====================
1. Create new project
2. Load project
3. Import projects from CSV (template: src/data/template.csv)
4. Save current project
5. Adjust simulation parameters (subsidy, elasticity, category influence)
6. Run evaluation (forecast, cost analysis, sensitivity)
7. Export feasibility report (Markdown)
0. Exit
==================================================="""

State = Dict[str, Any]


def _require_project(state: State) -> Project:
    project = state.get("project")
    if project is None:
        raise ValueError("No project is loaded. Create, load or import a project first.")
    return project


def _create_project(state: State) -> None:
    project = create_project_interactively()
    state["project"] = project
    state["results"] = None
    print(f"Project '{project.name}' created.")
    if prompt_yes_no("Save this project to src/data/projects/?", True):
        path = save_project(project)
        print(f"Saved to {path}")


def _load_project(state: State) -> None:
    files = list_project_files()
    if files:
        print("Available projects:")
        for index, path in enumerate(files, start=1):
            print(f"  {index}. {path.name}")
    else:
        print("No saved projects found in src/data/projects/.")
    choice = input("Enter a number or a file path (blank to cancel): ").strip()
    if not choice:
        return
    if choice.isdigit() and files and 1 <= int(choice) <= len(files):
        path = files[int(choice) - 1]
    else:
        path = Path(choice)
    project = load_project(path)
    state["project"] = project
    state["results"] = None
    print(f"Loaded project '{project.name}' from {path}.")


def _import_csv(state: State) -> None:
    raw = input(f"CSV file path [{TEMPLATE_PATH}]: ").strip()
    path = Path(raw) if raw else TEMPLATE_PATH
    projects = import_projects_from_csv(path)
    print(f"Import job completed: {len(projects)} project(s) read from {path}.")
    saved = []
    for project in projects:
        saved.append(save_project(project))
    for project, file_path in zip(projects, saved):
        print(f"  - {project.name} saved to {file_path}")

    if len(projects) == 1:
        selected = projects[0]
    else:
        raw_index = input(f"Select project to load as current (1-{len(projects)}) [1]: ").strip()
        index = int(raw_index) if raw_index.isdigit() else 1
        index = min(max(index, 1), len(projects))
        selected = projects[index - 1]
    state["project"] = selected
    state["results"] = None
    print(f"Current project: {selected.name}")


def _save_project(state: State) -> None:
    project = _require_project(state)
    path = save_project(project)
    print(f"Project saved to {path}")


def _adjust_parameters(state: State) -> None:
    project = _require_project(state)
    adjust_simulation_parameters(project)
    state["results"] = None
    print("Simulation parameters updated. Run the evaluation again to refresh results.")


def _print_kpis(results: Dict[str, Any]) -> None:
    print("\n--- Key performance indicators ---")
    print(f"Average daily order volume : {results['predicted_daily_orders']:.2f}")
    print(f"Customer unit price        : {results['avg_item_price']:.2f} CNY")
    print(f"Adjusted unit price        : {results['adjusted_unit_price']:.2f} CNY")
    print(f"Gross profit margin        : {results['gross_profit_margin'] * 100:.2f}%")
    print(f"Monthly net profit         : {results['net_profit']:,.2f} CNY")
    payback = results["payback_period_months"]
    payback_text = "Not recoverable" if payback < 0 else f"{payback:.2f} months"
    print(f"Payback period             : {payback_text}")
    daily = results["break_even_daily_orders"]
    be_text = "Not reachable" if daily < 0 else f"{daily:.2f} orders/day"
    print(f"Break-even volume          : {be_text}")


def _print_sensitivity(results: Dict[str, Any]) -> None:
    print("\n--- Sensitivity ranking (impact on monthly net profit) ---")
    for rank, (name, value) in enumerate(results["sensitivity_analysis"], start=1):
        print(f"{rank:>2}. {FACTOR_LABELS.get(name, name):<28} {value:,.2f} CNY")
    print("\n--- Improvement suggestions ---")
    for index, text in enumerate(results["suggestions"], start=1):
        print(f"{index}. {text}")


def _evaluate(state: State) -> Dict[str, Any]:
    project = _require_project(state)
    prediction = predict_daily_orders(project)
    results = analyze_costs_and_profits(project, prediction)
    results.update(perform_sensitivity_analysis(project, results))
    state["results"] = results
    _print_kpis(results)
    print("\n--- Fluctuation curves (average daily orders) ---")
    for period_type, curve in prediction["fluctuation_curves"].items():
        values = curve["values"]
        print(f"{period_type:<8}: {sum(values) / len(values):.2f}")
    _print_sensitivity(results)
    return results


def _export_report(state: State) -> None:
    project = _require_project(state)
    results = state.get("results") or _evaluate(state)
    path = generate_md_report(project, results)
    print(f"Feasibility report written to {path}")
    print(f"Break-even chart written to {EVALUATION_DIR / f'{project.name}_break_even_chart.png'}")


ACTIONS: Dict[str, Callable[[State], Any]] = {
    "1": _create_project,
    "2": _load_project,
    "3": _import_csv,
    "4": _save_project,
    "5": _adjust_parameters,
    "6": _evaluate,
    "7": _export_report,
}


def main() -> None:
    """Run the interactive menu loop."""
    state: State = {"project": None, "results": None}
    print("Satellite Store Business Planning and Forecasting System")
    try:
        while True:
            print(MENU)
            choice = input("Select an option: ").strip()
            if choice in ("0", "q", "quit", "exit"):
                print("Goodbye.")
                break
            action: Optional[Callable[[State], Any]] = ACTIONS.get(choice)
            if action is None:
                print("Unknown option, please try again.")
                continue
            try:
                action(state)
            except (ValueError, OSError, KeyError) as exc:
                print(f"Error: {exc}")
    except (EOFError, KeyboardInterrupt):
        print("\nExiting.")
