"""Interactive command-line interface for the store planning tool."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from ..analysis import prediction_engine as pe
from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..core import project_io
from ..core.csv_importer import extract_key_metrics, import_csv_projects
from ..core.paths import TEMPLATE_PATH
from ..core.project_models import NUMERIC_FIELDS, RATIO_FIELDS, Project
from ..core.validation import (
    BENCHMARKS,
    benchmark_comparison,
    check_parameter,
    validate_project,
)
from .report_generator import generate_md_report

FIELD_PROMPTS = [
    ("name", "Store name", "text", ""),
    ("city", "City", "text", ""),
    ("area", "Region / area", "text", ""),
    ("business_circle_type", "Business district type (commercial/office/university/"
                             "residential/tourist/community/transport hub)", "text", ""),
    ("longitude", "Longitude (degrees)", "float", ""),
    ("latitude", "Latitude (degrees)", "float", ""),
    ("categories", "Category proportions (name:ratio, e.g. Rice:0.4,Noodles:0.3,Drinks:0.3)", "categories", ""),
    ("avg_item_price", "Average item price (CNY)", "float", "industry typical 25-45 CNY"),
    ("daily_customers", "Daily exposure (passing) customers", "float", ""),
    ("conversion_rate", "Order conversion rate (0-1)", "float",
     f"benchmark {BENCHMARKS['conversion_rate'].industryValue:g}"),
    ("ingredient_cost_ratio", "Ingredient cost ratio (0-1)", "float",
     f"benchmark {BENCHMARKS['ingredient_cost_ratio'].industryValue:g}"),
    ("packaging_cost_ratio", "Packaging cost ratio (0-1)", "float",
     f"benchmark {BENCHMARKS['packaging_cost_ratio'].industryValue:g}"),
    ("monthly_rent", "Monthly rent (CNY)", "float", ""),
    ("monthly_labor_cost", "Monthly core personnel labor cost (CNY)", "float", ""),
    ("monthly_marketing_cost", "Monthly promotion expense (CNY)", "float", ""),
    ("commission_rate", "Sales commission rate (0-1)", "float", ""),
    ("platform_fee_rate", "Delivery platform fee rate (0-1)", "float", ""),
    ("initial_investment", "Initial investment (CNY)", "float", ""),
]

MENU = """
==== Satellite Store Business Planning and Forecasting ====
 1. Create new project
 2. Load project (JSON)
 3. Save current project (JSON)
 4. Import projects from CSV (template by default)
 5. Validate project and benchmark check
 6. Run forecast and cost analysis
 7. Export feasibility report (Markdown)
 8. Forecast settings (subsidy rate, elasticity, category influence)
 9. Quit
"""


@dataclass
class AppState:
    project: Optional[Project] = None
    results: Optional[Dict[str, Any]] = None
    curves: Optional[Dict[str, Any]] = None


class _Exit(Exception):
    pass


def _input(prompt: str) -> str:
    try:
        return input(prompt)
    except EOFError as exc:
        raise _Exit() from exc


def _ask_text(label: str, default: str = "") -> str:
    suffix = f" [{default}]" if default else ""
    value = _input(f"{label}{suffix}: ").strip()
    return value or default


def _ask_float(field_name: str, label: str, hint: str, default: float) -> float:
    while True:
        extra = f", {hint}" if hint else ""
        raw = _input(f"{label} [default {default:g}{extra}]: ").strip()
        if raw == "":
            return float(default)
        try:
            value = float(raw.replace(",", ""))
        except ValueError:
            print("  Please enter a number.")
            continue
        if field_name in RATIO_FIELDS and 1.0 < value <= 100.0:
            print("  Interpreted as a percentage.")
            value /= 100.0
        message = check_parameter(field_name, value)
        if message:
            print(f"  {message}")
            continue
        return value


def _ask_categories(default: Dict[str, float]) -> Dict[str, float]:
    default_text = ",".join(f"{k}:{v:g}" for k, v in default.items())
    while True:
        raw = _input(f"Category proportions (name:ratio,...) [{default_text}]: ").strip()
        if not raw:
            return dict(default)
        categories: Dict[str, float] = {}
        try:
            for part in raw.split(","):
                name, ratio = part.split(":", 1)
                value = float(ratio)
                if value > 1.0:
                    value /= 100.0
                categories[name.strip()] = value
        except ValueError:
            print("  Invalid format. Use name:ratio pairs separated by commas.")
            continue
        total = sum(categories.values())
        if any(v < 0 or v > 1 for v in categories.values()):
            print("  Each proportion must be within 0 and 1.")
            continue
        if abs(total - 1.0) > 0.01:
            print(f"  Warning: proportions sum to {total:.3f} (expected 1.0). Accepted.")
        return categories


def create_project_interactive(existing: Optional[Project] = None) -> Project:
    """Prompt the user for every project parameter."""
    base = existing or Project()
    print("\nEnter project parameters (press Enter to keep the default).")
    values: Dict[str, Any] = {}
    for field_name, label, kind, hint in FIELD_PROMPTS:
        current = getattr(base, field_name)
        if kind == "text":
            values[field_name] = _ask_text(label, str(current))
        elif kind == "categories":
            values[field_name] = _ask_categories(current or {})
        else:
            values[field_name] = _ask_float(field_name, label, hint, float(current))
    project = Project(**values)
    issues = validate_project(project)
    if issues:
        print("\nConsistency checks:")
        for issue in issues:
            print("  " + issue)
    return project


def print_kpis(results: Dict[str, Any]) -> None:
    print("\n--- Key performance indicators ---")
    print(f"Average daily orders : {results['predicted_daily_orders']:.2f}")
    print(f"Customer unit price  : {results['avg_item_price']:.2f} CNY")
    print(f"Gross profit margin  : {results['gross_profit_margin']:.2f} %")
    print(f"Monthly net profit   : {results['net_profit']:,.2f} CNY")
    payback = results["payback_period_months"]
    print(f"Payback period       : {payback:.2f} months" if payback >= 0
          else "Payback period       : never pays back")


def run_analysis(project: Project) -> Dict[str, Any]:
    prediction = pe.predict_daily_orders(project)
    results = analyze_costs_and_profits(project, prediction)
    sensitivity = perform_sensitivity_analysis(project, results)
    merged = {**results, **sensitivity}
    print_kpis(merged)

    print("\n--- Order volume curves (mean level per period) ---")
    for period, curve in prediction["order_volume_curves"].items():
        trend = curve["trend"]
        print(f"{period:<8}: {sum(trend) / len(trend):.2f} orders/day")

    print("\n--- Sensitivity ranking (degree of impact) ---")
    for rank, (name, impact) in enumerate(
            sorted(merged["sensitivity_analysis"], key=lambda p: p[1], reverse=True), start=1):
        print(f"{rank:>2}. {name:<25} {impact * 100:6.2f} %")

    print("\n--- Improvement suggestions ---")
    for i, text in enumerate(merged["suggestions"], start=1):
        print(f"{i}. {text}")
    return merged


def show_validation(project: Project, results: Optional[Dict[str, Any]]) -> None:
    issues = validate_project(project)
    print("\n--- Validation ---")
    if not issues:
        print("No issues found.")
    for issue in issues:
        print(issue)
    if results is None:
        results = analyze_costs_and_profits(project, pe.predict_daily_orders(project))
    print("\n--- Benchmark comparison ---")
    for line in benchmark_comparison(project, results):
        print(line)


def _choose_project_file() -> Optional[str]:
    files = project_io.list_projects()
    if files:
        print("Saved projects:")
        for i, path in enumerate(files, start=1):
            print(f"  {i}. {path.name}")
    raw = _input("Enter project number or file path (blank to cancel): ").strip()
    if not raw:
        return None
    if raw.isdigit() and files and 1 <= int(raw) <= len(files):
        return str(files[int(raw) - 1])
    return raw


def _import_csv(state: AppState) -> None:
    raw = _input(f"CSV file path [{TEMPLATE_PATH}]: ").strip()
    path = raw or str(TEMPLATE_PATH)
    try:
        projects, warnings = import_csv_projects(path)
    except (FileNotFoundError, ValueError) as exc:
        print(f"Import failed: {exc}")
        return
    for warning in warnings:
        print("Warning: " + warning)
    if not projects:
        print("No projects were imported.")
        return
    print(f"Imported {len(projects)} project(s).")
    for i, project in enumerate(projects, start=1):
        metrics = extract_key_metrics(project)
        print(f"  {i}. {metrics['name']} | price {metrics['avg_item_price']:.2f} | "
              f"daily customers {metrics['daily_customers']:.0f} | "
              f"conversion {metrics['conversion_rate']:.2f} | "
              f"fixed base {metrics['monthly_fixed_cost_base']:,.0f}")
    choice = _input("Select project number to make current (blank to skip): ").strip()
    if choice.isdigit() and 1 <= int(choice) <= len(projects):
        state.project = projects[int(choice) - 1]
        state.results = None
        print(f"Current project: {state.project.name}")
    save_all = _input("Save all imported projects to src/data/projects/? (y/N): ").strip().lower()
    if save_all == "y":
        for project in projects:
            print(f"Saved: {project_io.save_project(project)}")


def _forecast_settings() -> None:
    rate = _ask_float("subsidy_rate", "Platform subsidy rate (0-1)", "default 0.05",
                      pe.PLATFORM_SUBSIDY_RATE)
    elasticity = _ask_float("price_elasticity", "Price elasticity coefficient", "default 1.5",
                            pe.PRICE_ELASTICITY_COEFFICIENT)
    pe.set_subsidy_parameters(rate, elasticity)
    raw = _input("Category influence factors (name:factor, blank keeps current): ").strip()
    if raw:
        for part in raw.split(","):
            try:
                name, factor = part.split(":", 1)
                pe.CATEGORY_INFLUENCE_FACTORS[name.strip()] = float(factor)
            except ValueError:
                print(f"  Ignored invalid entry: {part}")
    print("Forecast settings updated.")


def main() -> int:
    """Run the interactive menu loop. Returns the process exit code."""
    state = AppState()
    try:
        while True:
            print(MENU)
            choice = _input("Select option: ").strip()
            if choice == "1":
                state.project = create_project_interactive(state.project)
                state.results = None
                print("Project created.")
            elif choice == "2":
                target = _choose_project_file()
                if target:
                    try:
                        state.project = project_io.load_project(target)
                        state.results = None
                        print(f"Loaded project: {state.project.name}")
                    except (OSError, ValueError) as exc:
                        print(f"Load failed: {exc}")
            elif choice == "3":
                if state.project is None:
                    print("No project to save. Create or load one first.")
                else:
                    path = project_io.save_project(state.project)
                    print(f"Saved to {path}")
            elif choice == "4":
                _import_csv(state)
            elif choice == "5":
                if state.project is None:
                    print("No project loaded.")
                else:
                    show_validation(state.project, state.results)
            elif choice == "6":
                if state.project is None:
                    print("No project loaded.")
                else:
                    state.results = run_analysis(state.project)
            elif choice == "7":
                if state.project is None:
                    print("No project loaded.")
                else:
                    if state.results is None:
                        state.results = run_analysis(state.project)
                    path = generate_md_report(state.project, state.results)
                    print(f"Feasibility report written to: {path}")
            elif choice == "8":
                _forecast_settings()
            elif choice == "9":
                print("Goodbye.")
                return 0
            else:
                print("Unknown option.")
    except _Exit:
        print("\nInput closed. Exiting.")
        return 0
    except KeyboardInterrupt:
        print("\nInterrupted. Exiting.")
        return 130


if __name__ == "__main__":
    main()
