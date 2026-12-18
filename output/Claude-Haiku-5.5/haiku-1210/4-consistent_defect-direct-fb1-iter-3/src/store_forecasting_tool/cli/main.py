"""Interactive command-line interface for the store forecasting tool.

Run from the task root with:
    python -m src.store_forecasting_tool.cli.main
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.csv_import import extract_key_metrics, load_projects_from_csv, parse_ratio
from ..core.project_io import list_project_names, load_project, save_project
from ..core.project_models import (
    DEFAULT_CATEGORY_INFLUENCE,
    DEFAULT_PRICE_ELASTICITY,
    DEFAULT_SUBSIDY_RATE,
    PARAMETER_ORDER,
    PAYBACK_NOT_REACHED,
    TEMPLATE_CSV_PATH,
    BREAK_EVEN_UNREACHED,
    Project,
)
from ..core.validation import BENCHMARKS, validate_project
from .report_generator import EVALUATION_DIR, generate_md_report

PROMPTS: dict[str, tuple[str, Any]] = {
    "name": ("Project name", "Store-001"),
    "city": ("City", "Shanghai"),
    "area": ("Region (district)", "Pudong"),
    "business_circle_type": (
        "Business district type (commercial/office/residential/university/tourist/transport)",
        "commercial",
    ),
    "longitude": ("Longitude", 121.5),
    "latitude": ("Latitude", 31.2),
    "avg_item_price": ("Average item price (currency units)", 45.0),
    "daily_customers": ("Daily exposed customers (passing traffic)", 800.0),
    "conversion_rate": ("In-store conversion rate (0-1)", 0.25),
    "ingredient_cost_ratio": ("Ingredient cost ratio (0-1)", 0.32),
    "packaging_cost_ratio": ("Packaging cost ratio (0-1)", 0.04),
    "monthly_rent": ("Monthly rent", 30000.0),
    "monthly_labor_cost": ("Monthly labor cost", 45000.0),
    "monthly_marketing_cost": ("Monthly marketing cost", 5000.0),
    "commission_rate": ("Delivery commission rate (0-1)", 0.08),
    "platform_fee_rate": ("Platform/payment fee rate (0-1)", 0.02),
    "initial_investment": ("Initial investment", 600000.0),
}

MENU = """
==== Satellite Store Business Planning and Forecasting ====
 1. Create a new project
 2. Load a project
 3. Save current project
 4. Import projects from CSV
 5. Adjust operational parameters
 6. Run forecast and cost analysis
 7. Export feasibility report (Markdown)
 8. List saved projects
 0. Exit
"""


def _ask(prompt: str, default: str | None = None) -> str:
    suffix = f" [{default}]" if default not in (None, "") else ""
    answer = input(f"{prompt}{suffix}: ").strip()
    if not answer and default is not None:
        return str(default)
    return answer


def _ask_float(prompt: str, default: float, low: float | None = None, high: float | None = None) -> float:
    while True:
        text = _ask(prompt, str(default))
        try:
            value = float(text)
        except ValueError:
            print("  Please enter a number.")
            continue
        if low is not None and value < low:
            print(f"  Value must be >= {low}.")
            continue
        if high is not None and value > high:
            print(f"  Value must be <= {high}.")
            continue
        return value


def _ask_categories(default: dict | None = None) -> dict[str, float]:
    print("Enter category composition, one per line as 'name share' (e.g. 'Rice bowls 35%').")
    print("Leave the line empty to finish.")
    if default:
        print("  Current: " + ", ".join(f"{k} {v:.0%}" for k, v in default.items()))
        if _ask("Keep current composition? (y/n)", "y").lower().startswith("y"):
            return dict(default)
    categories: dict[str, float] = {}
    while True:
        line = input("  category: ").strip()
        if not line:
            break
        parts = line.rsplit(" ", 1)
        if len(parts) != 2:
            print("  Format: name share")
            continue
        name, share = parts[0].strip(), parse_ratio(parts[1])
        if share <= 0:
            print("  Share must be greater than 0.")
            continue
        categories[name] = share
    total = sum(categories.values())
    if total > 0 and abs(total - 1.0) > 0.01:
        print(f"  Shares sum to {total:.2%}; normalising to 100%.")
        categories = {k: v / total for k, v in categories.items()}
    return categories


def create_project_interactive() -> Project:
    """Prompt the user for all project parameters in the fixed PARAMETER_ORDER."""
    values: dict[str, Any] = {}
    for field in PARAMETER_ORDER:
        if field == "categories":
            values[field] = _ask_categories()
        elif field in ("name", "city", "area", "business_circle_type"):
            label, default = PROMPTS[field]
            values[field] = _ask(label, str(default))
        else:
            label, default = PROMPTS[field]
            low = 0.0 if field not in ("longitude", "latitude") else None
            high = 1.0 if field in (
                "conversion_rate", "ingredient_cost_ratio", "packaging_cost_ratio",
                "commission_rate", "platform_fee_rate",
            ) else None
            if field == "longitude":
                low, high = -180.0, 180.0
            if field == "latitude":
                low, high = -90.0, 90.0
            values[field] = _ask_float(label, float(default), low, high)
    return Project(**values)


def _print_validation(project: Project) -> None:
    errors, warnings = validate_project(project)
    if not errors and not warnings:
        print("Validation passed with no issues.")
        return
    for message in errors:
        print(f"  [ERROR] {message}")
    for message in warnings:
        print(f"  [WARN]  {message}")


def _run_pipeline(project: Project) -> tuple[dict, dict]:
    prediction = predict_daily_orders(project)
    analysis = analyze_costs_and_profits(project, prediction)
    analysis.update(perform_sensitivity_analysis(project, analysis))
    return prediction, analysis


def _print_kpis(prediction: dict, analysis: dict) -> None:
    payback = analysis["payback_period_months"]
    payback_text = "not paid back" if payback >= PAYBACK_NOT_REACHED else f"{payback:.1f} months"
    breakeven = analysis["break_even_daily_orders"]
    breakeven_text = "unreachable" if breakeven >= BREAK_EVEN_UNREACHED else f"{breakeven:.1f}"
    print("\n--- Key performance indicators ---")
    print(f"Average daily orders      : {analysis['predicted_daily_orders']:.1f}")
    print(f"Average item price        : {analysis['avg_item_price']:.2f}")
    print(f"Customer unit price       : {analysis['customer_unit_price']:.2f}")
    print(f"Gross profit margin       : {analysis['gross_profit_margin']:.2%}")
    print(f"Monthly net profit        : {analysis['net_profit']:,.2f}")
    print(f"Payback period            : {payback_text}")
    print(f"Break-even daily orders   : {breakeven_text}")
    print("--- Forecast curves ---")
    print(f"Weekday / weekend / holiday orders: "
          f"{prediction['period_orders']['weekday']:.1f} / "
          f"{prediction['period_orders']['weekend']:.1f} / "
          f"{prediction['period_orders']['holiday']:.1f}")
    print("--- Suggestions ---")
    for index, item in enumerate(analysis["suggestions"], start=1):
        print(f"{index}. {item}")
    print("--- Sensitivity ranking (net profit impact of +10% change) ---")
    for rank, (name, value) in enumerate(analysis["sensitivity_analysis"], start=1):
        print(f"{rank:>2}. {name:<24} {value:,.2f}")


def _show_benchmarks(project: Project) -> None:
    print("--- Industry benchmarks ---")
    for field, (low, high, description) in BENCHMARKS.items():
        value = float(getattr(project, field))
        status = "within range" if low <= value <= high else "outside range"
        print(f"{field:<24} {value:<10g} benchmark {low:g}-{high:g} ({status})")


def _require_project(state: dict) -> Project | None:
    if state["project"] is None:
        print("No project selected. Create, load or import a project first.")
        return None
    return state["project"]


def _adjust_parameters(project: Project) -> None:
    print("Current operational variables:")
    print(f"  platform subsidy rate      : {project.platform_subsidy_rate:.2%}")
    print(f"  price elasticity           : {project.price_elasticity:.2f}")
    print(f"  category influence factor  : {project.category_influence_factor:.2f}")
    project.platform_subsidy_rate = _ask_float(
        "Platform subsidy rate (0-0.5)", project.platform_subsidy_rate, 0.0, 0.5
    )
    project.price_elasticity = _ask_float(
        "Price elasticity coefficient (>=0)", project.price_elasticity, 0.0
    )
    project.category_influence_factor = _ask_float(
        "Category influence factor (>0)", project.category_influence_factor, 0.0001
    )
    if _ask("Edit category composition? (y/n)", "n").lower().startswith("y"):
        project.categories = _ask_categories(project.categories)
    print("Operational variables updated.")


def _import_csv(state: dict) -> None:
    path_text = _ask("CSV path", str(TEMPLATE_CSV_PATH))
    try:
        projects = load_projects_from_csv(Path(path_text))
    except (OSError, ValueError) as exc:
        print(f"Import failed: {exc}")
        return
    if not projects:
        print("No project rows found in the CSV file.")
        return
    print(f"Imported {len(projects)} project(s):")
    for project in projects:
        metrics = extract_key_metrics(project)
        print(f"  - {metrics['name']} | {metrics['city']} / {metrics['area']} | "
              f"price {metrics['avg_item_price']:.2f} | customers {metrics['daily_customers']:.0f} | "
              f"errors {metrics['error_count']} warnings {metrics['warning_count']}")
    state["project"] = projects[0]
    print(f"Current project set to {projects[0].name}.")
    if _ask("Save all imported projects? (y/n)", "y").lower().startswith("y"):
        for project in projects:
            path = save_project(project)
            print(f"  saved {path}")


def main(argv: list[str] | None = None) -> int:
    """Run the interactive menu loop. Returns the process exit code."""
    state: dict[str, Any] = {"project": None, "analysis": None, "prediction": None}
    while True:
        print(MENU)
        choice = input("Select an option: ").strip()
        try:
            if choice == "1":
                project = create_project_interactive()
                state["project"] = project
                state["analysis"] = None
                print("Validation:")
                _print_validation(project)
                _show_benchmarks(project)
                print(f"Project '{project.name}' created.")
            elif choice == "2":
                names = list_project_names()
                if names:
                    print("Saved projects: " + ", ".join(names))
                target = _ask("Project name or JSON path")
                state["project"] = load_project(target)
                state["analysis"] = None
                print(f"Loaded project '{state['project'].name}'.")
            elif choice == "3":
                project = _require_project(state)
                if project:
                    path = save_project(project)
                    print(f"Saved to {path}")
            elif choice == "4":
                _import_csv(state)
            elif choice == "5":
                project = _require_project(state)
                if project:
                    _adjust_parameters(project)
                    state["analysis"] = None
            elif choice == "6":
                project = _require_project(state)
                if project:
                    _print_validation(project)
                    prediction, analysis = _run_pipeline(project)
                    state["prediction"], state["analysis"] = prediction, analysis
                    _print_kpis(prediction, analysis)
            elif choice == "7":
                project = _require_project(state)
                if project:
                    prediction, analysis = _run_pipeline(project)
                    state["analysis"] = analysis
                    report_path = generate_md_report(project, analysis)
                    print(f"Report written to {report_path}")
                    print(f"Break-even chart written to {EVALUATION_DIR / (project.name + '_break_even_chart.png')}")
            elif choice == "8":
                names = list_project_names()
                print("Saved projects: " + (", ".join(names) if names else "(none)"))
            elif choice == "0":
                print("Goodbye.")
                return 0
            else:
                print("Unknown option.")
        except (FileNotFoundError, ValueError, KeyError) as exc:
            print(f"Error: {exc}")
        except KeyboardInterrupt:
            print("\nInterrupted.")
            return 130


if __name__ == "__main__":
    sys.exit(main())
