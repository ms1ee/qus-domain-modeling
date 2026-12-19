"""Interactive command-line interface for the store forecasting tool."""
from __future__ import annotations

import dataclasses
from dataclasses import replace

from ..core import project_io
from ..core.csv_importer import TEMPLATE_PATH, import_projects_from_csv
from ..core.project_models import Project
from ..core.validators import is_valid_name, validate_project
from ..analysis.prediction_engine import predict_daily_orders
from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from .report_generator import generate_md_report

INF = float("inf")

# (attribute, label, kind) — kind: str | float | ratio | categories
FIELD_SPECS: list[tuple[str, str, str]] = [
    ("name", "Project name", "str"),
    ("city", "City", "str"),
    ("area", "Region (area)", "str"),
    ("business_circle_type", "Business district type (e.g. core commercial, office, campus, residential)", "str"),
    ("longitude", "Longitude", "float"),
    ("latitude", "Latitude", "float"),
    ("categories", "Category proportions (name:ratio;name:ratio)", "categories"),
    ("avg_item_price", "Average item price", "float"),
    ("daily_customers", "Daily customers (exposure base)", "float"),
    ("conversion_rate", "In-store conversion rate", "ratio"),
    ("ingredient_cost_ratio", "Ingredient cost ratio", "ratio"),
    ("packaging_cost_ratio", "Packaging cost ratio", "ratio"),
    ("monthly_rent", "Monthly rent", "float"),
    ("monthly_labor_cost", "Monthly core labor cost", "float"),
    ("monthly_marketing_cost", "Monthly marketing cost", "float"),
    ("commission_rate", "Platform commission rate", "ratio"),
    ("platform_fee_rate", "Platform fee rate", "ratio"),
    ("initial_investment", "Initial investment", "float"),
    ("platform_subsidy_rate", "Platform subsidy rate", "ratio"),
    ("price_elasticity", "Price elasticity coefficient", "float"),
    ("category_influence", "Category influence factor", "float"),
]

MENU = """
==== Satellite Store Planning & Forecasting ====
Current project: {current}
 1. Create new project (interactive input)
 2. Load project from JSON
 3. Save current project to JSON
 4. Import projects from CSV (template: src/data/template.csv)
 5. Edit project parameters / adjust variables
 6. Validate current project
 7. Run forecast, cost and break-even evaluation
 8. Export Markdown feasibility report
 9. List saved projects
 0. Exit
"""


def _parse_value(kind: str, raw: str):
    text = raw.strip()
    if kind == "str":
        return text
    if kind == "categories":
        result: dict[str, float] = {}
        for part in text.split(";"):
            if not part.strip():
                continue
            name, sep, value = part.partition(":")
            if not sep:
                raise ValueError(f"invalid entry '{part}', expected name:ratio")
            ratio = float(value.strip().replace("%", ""))
            if value.strip().endswith("%") or ratio > 1.0:
                ratio /= 100.0
            result[name.strip()] = ratio
        return result
    if kind == "ratio":
        value = float(text.replace("%", ""))
        if text.endswith("%") or value > 1.0:
            value /= 100.0
        return value
    return float(text)


def _format_value(value) -> str:
    if isinstance(value, dict):
        return ";".join(f"{k}:{v:g}" for k, v in value.items())
    return str(value)


def _read_field(attr: str, label: str, kind: str, current):
    while True:
        shown = _format_value(current) if current not in (None, "", {}) else ""
        raw = input(f"{label} [{shown}]: ").strip()
        if raw == "":
            if current in (None, "") and kind != "str":
                print("  A value is required.")
                continue
            return current
        if attr == "name" and not is_valid_name(raw):
            print("  Invalid name (empty, too long or contains \\ / : * ? \" < > |).")
            continue
        try:
            return _parse_value(kind, raw)
        except ValueError as exc:
            print(f"  Invalid input: {exc}")


def _print_messages(errors: list[str], warnings: list[str]) -> None:
    if not errors and not warnings:
        print("Validation passed with no issues.")
    for err in errors:
        print(f"[ERROR] {err}")
    for warn in warnings:
        print(f"[WARN] {warn}")


def _fmt_payback(value: float) -> str:
    return "Never (no payback)" if value == INF else f"{value:.1f} months"


def create_project_interactive() -> Project:
    print("\n-- Create new project (press Enter to keep default) --")
    project = Project()
    for attr, label, kind in FIELD_SPECS:
        current = getattr(project, attr)
        if attr == "name":
            current = "New Store"
        if attr == "categories":
            current = {"main dishes": 0.5, "drinks": 0.3, "snacks": 0.2}
        if attr in ("platform_subsidy_rate", "price_elasticity", "category_influence"):
            current = getattr(project, attr)
        value = _read_field(attr, label, kind, current)
        setattr(project, attr, value)
    errors, warnings = validate_project(project)
    _print_messages(errors, warnings)
    return project


def edit_parameters(project: Project) -> Project:
    print("\n-- Editable parameters --")
    for idx, (attr, label, _) in enumerate(FIELD_SPECS, start=1):
        print(f"{idx:>2}. {label}: {_format_value(getattr(project, attr))}")
    choice = input("Enter parameter number to change (blank to cancel): ").strip()
    if not choice:
        return project
    if not choice.isdigit() or not (1 <= int(choice) <= len(FIELD_SPECS)):
        print("Invalid selection.")
        return project
    attr, label, kind = FIELD_SPECS[int(choice) - 1]
    new_value = _read_field(attr, label, kind, getattr(project, attr))
    updated = replace(project, **{attr: new_value})
    errors, warnings = validate_project(updated)
    _print_messages(errors, warnings)
    if errors:
        print("Change rejected due to errors; keeping previous value.")
        return project
    return updated


def _evaluate(project: Project) -> tuple[dict, dict]:
    prediction = predict_daily_orders(project)
    results = analyze_costs_and_profits(project, prediction)
    results.update(perform_sensitivity_analysis(project, results))
    return prediction, results


def run_evaluation(project: Project) -> dict:
    prediction, results = _evaluate(project)
    fluct = prediction["fluctuation"]
    print("\n-- Key performance indicators --")
    print(f"Average daily orders      : {results['predicted_daily_orders']:.1f}")
    print(f"Customer unit price       : {results['avg_item_price']:.2f}")
    print(f"Gross profit margin       : {results['gross_profit_margin']:.1%}")
    print(f"Net profit (monthly)      : {results['net_profit']:,.2f}")
    print(f"Payback period            : {_fmt_payback(results['payback_period_months'])}")
    print(f"Break-even daily orders   : "
          f"{'N/A' if results['break_even_daily_orders'] == INF else f'{results[chr(98)+chr(114)+chr(101)+chr(97)+chr(107)+chr(45)+chr(101)+chr(118)+chr(101)+chr(110)+chr(95)+chr(100)+chr(97)+chr(105)+chr(108)+chr(121)+chr(95)+chr(111)+chr(114)+chr(100)+chr(101)+chr(114)+chr(115)]:.1f}'}")
    print("\n-- Period order volumes --")
    print(f"Weekday : {fluct['weekday']:.1f}")
    print(f"Weekend : {fluct['weekend']:.1f}")
    print(f"Holiday : {fluct['holiday']:.1f}")
    print("\n-- Sensitivity ranking (net profit swing for +/-10%) --")
    for rank, (name, value) in enumerate(results["sensitivity_analysis"], start=1):
        print(f"{rank:>2}. {name}: {value:,.2f}")
    print("\n-- Suggestions --")
    for idx, text in enumerate(results["suggestions"], start=1):
        print(f"{idx}. {text}")
    return results


def _ensure_project(project: Project | None) -> Project | None:
    if project is None:
        print("No project is loaded. Create, load or import a project first.")
    return project


def _import_csv_flow() -> Project | None:
    path = input(f"CSV path [{TEMPLATE_PATH}]: ").strip() or str(TEMPLATE_PATH)
    projects, errors = import_projects_from_csv(path)
    for err in errors:
        print(f"[ERROR] {err}")
    if not projects:
        print("No projects imported.")
        return None
    print(f"Imported {len(projects)} project(s):")
    for p in projects:
        saved = project_io.save_project(p)
        print(f"  - {p.name} -> {saved}")
    return projects[0]


def main(argv: list[str] | None = None) -> None:
    project: Project | None = None
    while True:
        current = project.name if project else "(none)"
        print(MENU.format(current=current))
        choice = input("Select an option: ").strip()
        try:
            if choice == "1":
                project = create_project_interactive()
                saved = input("Save project now? (y/N): ").strip().lower()
                if saved == "y":
                    errors, _ = validate_project(project)
                    if errors:
                        print("Cannot save: fix the errors first.")
                    else:
                        print(f"Saved to {project_io.save_project(project)}")
            elif choice == "2":
                names = project_io.list_projects()
                if names:
                    print("Saved projects: " + ", ".join(names))
                name = input("Project name or JSON path: ").strip()
                project = project_io.load_project(name)
                print(f"Loaded project '{project.name}'.")
            elif choice == "3":
                if (project := _ensure_project(project)) is not None:
                    errors, warnings = validate_project(project)
                    _print_messages(errors, warnings)
                    if errors:
                        print("Save aborted due to validation errors.")
                    else:
                        print(f"Saved to {project_io.save_project(project)}")
            elif choice == "4":
                imported = _import_csv_flow()
                if imported is not None:
                    project = imported
                    print(f"Current project set to '{project.name}'.")
            elif choice == "5":
                if (project := _ensure_project(project)) is not None:
                    project = edit_parameters(project)
            elif choice == "6":
                if (project := _ensure_project(project)) is not None:
                    errors, warnings = validate_project(project)
                    _print_messages(errors, warnings)
            elif choice == "7":
                if (project := _ensure_project(project)) is not None:
                    errors, _ = validate_project(project)
                    if errors:
                        _print_messages(errors, [])
                        print("Evaluation aborted: fix the errors first.")
                    else:
                        run_evaluation(project)
            elif choice == "8":
                if (project := _ensure_project(project)) is not None:
                    errors, _ = validate_project(project)
                    if errors:
                        _print_messages(errors, [])
                        print("Export aborted: fix the errors first.")
                    else:
                        _, results = _evaluate(project)
                        path = generate_md_report(project, results)
                        print(f"Report written to {path}")
            elif choice == "9":
                names = project_io.list_projects()
                print("Saved projects: " + (", ".join(names) if names else "(none)"))
            elif choice == "0":
                print("Goodbye.")
                return
            else:
                print("Unknown option.")
        except (ValueError, OSError, KeyError) as exc:
            print(f"Error: {exc}")


if __name__ == "__main__":
    main()
