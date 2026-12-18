"""Interactive command-line interface for the store planning and forecasting tool."""
from __future__ import annotations

import math
import sys
from typing import Dict, Optional

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.csv_import import TEMPLATE_PATH, extract_key_metrics, import_with_record
from ..core.project_models import Project
from ..core.storage import PROJECTS_DIR, list_projects, load_project, save_project
from ..core.validation import BENCHMARKS, benchmark_status, validate_project
from .report_generator import EVALUATION_DIR, generate_md_report

MENU = """
==== Satellite Store Business Planning and Forecasting ====
 1. Create new project
 2. Load project
 3. Save current project
 4. Import projects from CSV
 5. Adjust forecast parameters
 6. Run forecast and cost analysis
 7. Export feasibility report (Markdown)
 8. Show validation notes
 0. Exit
"""


def _prompt(label: str, default: Optional[str] = None) -> str:
    suffix = f" [{default}]" if default not in (None, "") else ""
    raw = input(f"{label}{suffix}: ").strip()
    if not raw and default is not None:
        return str(default)
    return raw


def _prompt_text(label: str, default: Optional[str] = None) -> str:
    while True:
        value = _prompt(label, default)
        if value:
            return value
        print("This value is required.")


def _prompt_number(label: str, default: Optional[float] = None,
                   minimum: Optional[float] = None, maximum: Optional[float] = None) -> float:
    while True:
        raw = _prompt(label, None if default is None else f"{default}")
        text = raw.strip()
        is_percent = text.endswith("%")
        try:
            value = float(text[:-1] if is_percent else text)
        except ValueError:
            print("Please enter a number (percent values like 5% are accepted).")
            continue
        if is_percent:
            value /= 100.0
        if minimum is not None and value < minimum:
            print(f"Value must be >= {minimum}.")
            continue
        if maximum is not None and value > maximum:
            print(f"Value must be <= {maximum}.")
            continue
        return value


def _prompt_categories(default: Optional[Dict[str, float]] = None) -> Dict[str, float]:
    print("Enter categories as Name:ratio separated by ';' (example: Rice:0.5;Noodles:0.3;Drinks:0.2)")
    default_text = ";".join(f"{k}:{v}" for k, v in default.items()) if default else None
    while True:
        raw = _prompt("Category composition", default_text)
        try:
            categories: Dict[str, float] = {}
            for pair in raw.split(";"):
                if not pair.strip():
                    continue
                name, value = pair.split(":", 1)
                categories[name.strip()] = float(value)
            if not categories:
                raise ValueError("no categories")
        except ValueError:
            print("Could not parse categories; please use the format Name:ratio;Name:ratio")
            continue
        total = sum(categories.values())
        if abs(total - 1.0) > 0.01:
            print(f"Warning: proportions sum to {total:.3f}; expected 1.0.")
        return categories


def create_project_interactive() -> Optional[Project]:
    """Collect all project parameters from the user and validate them."""
    print("\n-- Basic information --")
    name = _prompt_text("Store name")
    city = _prompt_text("City")
    area = _prompt_text("Region / area")
    business = _prompt_text("Business district type", "residential area")
    longitude = _prompt_number("Longitude", minimum=-180, maximum=180)
    latitude = _prompt_number("Latitude", minimum=-90, maximum=90)
    categories = _prompt_categories()

    print("\n-- Revenue and volume --")
    avg_item_price = _prompt_number("Average item price (CNY)", minimum=0.01)
    daily_customers = _prompt_number("Daily customers in catchment", minimum=0)
    conversion_rate = _prompt_number("In-store conversion rate (e.g. 0.3 or 30%)", minimum=0, maximum=1)

    print("\n-- Cost parameters --")
    ingredient_ratio = _prompt_number("Ingredient cost ratio (share of price)", 0.30, 0, 1)
    packaging_ratio = _prompt_number("Packaging cost ratio (share of price)", 0.05, 0, 1)
    monthly_rent = _prompt_number("Monthly rent (CNY)", minimum=0)
    monthly_labor = _prompt_number("Monthly labor cost (CNY)", minimum=0)
    monthly_marketing = _prompt_number("Monthly marketing cost (CNY)", 0, 0)
    commission_rate = _prompt_number("Delivery commission rate (share of price)", 0.10, 0, 1)
    platform_fee_rate = _prompt_number("Platform fee rate (share of price)", 0.05, 0, 1)
    initial_investment = _prompt_number("Initial investment (CNY)", minimum=0.01)

    print("\n-- Forecast parameters --")
    subsidy = _prompt_number("Platform subsidy rate", 0.05, 0, 0.5)
    elasticity = _prompt_number("Price elasticity coefficient", 1.5, 0, 10)
    influence = _prompt_number("Category influence factor", 1.0, 0.5, 2.0)

    project = Project(
        name=name,
        city=city,
        area=area,
        business_circle_type=business,
        longitude=longitude,
        latitude=latitude,
        categories=categories,
        avg_item_price=avg_item_price,
        daily_customers=daily_customers,
        conversion_rate=conversion_rate,
        ingredient_cost_ratio=ingredient_ratio,
        packaging_cost_ratio=packaging_ratio,
        monthly_rent=monthly_rent,
        monthly_labor_cost=monthly_labor,
        monthly_marketing_cost=monthly_marketing,
        commission_rate=commission_rate,
        platform_fee_rate=platform_fee_rate,
        initial_investment=initial_investment,
        platform_subsidy_rate=subsidy,
        price_elasticity_coefficient=elasticity,
        category_influence_factor=influence,
    )
    errors, warnings = validate_project(project)
    _print_notes(errors, warnings)
    if errors:
        print("Project was not created because of the errors above.")
        return None
    return project


def _print_notes(errors, warnings) -> None:
    for message in errors:
        print(f"[ERROR] {message}")
    for message in warnings:
        print(f"[WARNING] {message}")


def _fmt(value: float, digits: int = 2) -> str:
    if math.isinf(value) or math.isnan(value):
        return "Not reached"
    return f"{value:,.{digits}f}"


def _pct(value: float) -> str:
    if math.isinf(value) or math.isnan(value):
        return "Not reached"
    return f"{value * 100:.2f}%"


def run_full_analysis(project: Project) -> dict:
    """Run forecasting, cost analysis and sensitivity analysis; return merged results."""
    prediction = predict_daily_orders(project)
    results = analyze_costs_and_profits(project, prediction)
    results.update(perform_sensitivity_analysis(project, results))
    return results


def show_results(project: Project, results: dict) -> None:
    print("\n==== Key performance indicators ====")
    print(f"Average daily orders : {_fmt(results['predicted_daily_orders'])}")
    print(f"Customer unit price  : {_fmt(results['customer_unit_price'])} CNY")
    print(f"Gross profit margin  : {_pct(results['gross_profit_margin'])}")
    print(f"Net profit (monthly) : {_fmt(results['net_profit'])} CNY")
    print(f"Payback period       : {_fmt(results['payback_period_months'], 1)} months")

    print("\n==== Break-even ====")
    print(f"Break-even daily orders : {_fmt(results['break_even_daily_orders'])}")
    print(f"Break-even monthly rev. : {_fmt(results['break_even_revenue_monthly'])} CNY")

    print("\n==== Benchmark comparison ====")
    for metric, benchmark in BENCHMARKS.items():
        if metric not in results:
            continue
        value = results[metric]
        print(f"{metric:<28} {value:>12.4f}  industry {benchmark.industry_value:<8} -> {benchmark_status(metric, value)}")

    print("\n==== Sensitivity ranking (impact degree) ====")
    ranked = sorted(results.get("sensitivity_analysis", []), key=lambda item: item[1], reverse=True)
    for rank, (name, value) in enumerate(ranked, start=1):
        print(f"{rank:>2}. {name:<30} {value:.4f}")

    print("\n==== Improvement suggestions ====")
    for index, text in enumerate(results.get("suggestions", []), start=1):
        print(f"{index}. {text}")


def flow_create(state: dict) -> None:
    project = create_project_interactive()
    if project is not None:
        state["project"] = project
        print(f"Project '{project.name}' created and set as current.")


def flow_load(state: dict) -> None:
    files = list_projects()
    if files:
        print("Saved projects:")
        for index, path in enumerate(files, start=1):
            print(f"  {index}. {path.name}")
    path_text = _prompt("Project file path (or number from the list)", str(files[0]) if files else None)
    if path_text.isdigit() and files:
        index = int(path_text) - 1
        if not 0 <= index < len(files):
            print("Invalid selection.")
            return
        path_text = str(files[index])
    try:
        state["project"] = load_project(path_text)
        print(f"Loaded project '{state['project'].name}'.")
    except (OSError, ValueError) as exc:
        print(f"Failed to load project: {exc}")


def flow_save(state: dict) -> None:
    project = state.get("project")
    if project is None:
        print("No current project to save.")
        return
    path = save_project(project)
    print(f"Project saved to {path}")


def flow_import_csv(state: dict) -> None:
    path_text = _prompt("CSV file path", str(TEMPLATE_PATH))
    try:
        projects, record = import_with_record(path_text)
    except (OSError, ValueError) as exc:
        print(f"Import failed: {exc}")
        return
    print(f"Imported {record.imported_count} project(s) at {record.imported_at} (status: {record.status}).")
    for project in projects:
        metrics = extract_key_metrics(project)
        print(
            f"- {project.name}: orders/day {_fmt(metrics['average_daily_orders'])}, "
            f"gross margin {_pct(metrics['gross_profit_margin'])}, "
            f"net profit {_fmt(metrics['net_profit'])} CNY, "
            f"payback {_fmt(metrics['payback_period_months'], 1)} months"
        )
    if projects:
        if _prompt("Save imported projects to the project store? (y/n)", "y").lower().startswith("y"):
            for project in projects:
                save_project(project)
            print(f"Saved to {PROJECTS_DIR}")
        state["project"] = projects[0]
        print(f"Current project set to '{projects[0].name}'.")


def flow_adjust(state: dict) -> None:
    project = state.get("project")
    if project is None:
        print("No current project.")
        return
    project.platform_subsidy_rate = _prompt_number(
        "Platform subsidy rate", project.platform_subsidy_rate, 0, 0.5)
    project.price_elasticity_coefficient = _prompt_number(
        "Price elasticity coefficient", project.price_elasticity_coefficient, 0, 10)
    project.category_influence_factor = _prompt_number(
        "Category influence factor", project.category_influence_factor, 0.5, 2.0)
    if _prompt("Edit category composition? (y/n)", "n").lower().startswith("y"):
        project.categories = _prompt_categories(project.categories)
    print("Forecast parameters updated.")


def flow_analyze(state: dict) -> None:
    project = state.get("project")
    if project is None:
        print("No current project.")
        return
    errors, warnings = validate_project(project)
    _print_notes(errors, warnings)
    if errors:
        print("Analysis skipped because of validation errors.")
        return
    results = run_full_analysis(project)
    state["results"] = results
    show_results(project, results)


def flow_export(state: dict) -> None:
    project = state.get("project")
    if project is None:
        print("No current project.")
        return
    errors, warnings = validate_project(project)
    _print_notes(errors, warnings)
    if errors:
        print("Export skipped because of validation errors.")
        return
    results = run_full_analysis(project)
    state["results"] = results
    path = generate_md_report(project, results)
    print(f"Feasibility report written to {path}")
    print(f"Break-even chart written to {EVALUATION_DIR / (project.name + '_break_even_chart.png')}")


def flow_validation(state: dict) -> None:
    project = state.get("project")
    if project is None:
        print("No current project.")
        return
    errors, warnings = validate_project(project)
    if not errors and not warnings:
        print("No validation issues found.")
    _print_notes(errors, warnings)


def main(argv: Optional[list] = None) -> int:
    state: dict = {"project": None, "results": None}
    handlers = {
        "1": flow_create,
        "2": flow_load,
        "3": flow_save,
        "4": flow_import_csv,
        "5": flow_adjust,
        "6": flow_analyze,
        "7": flow_export,
        "8": flow_validation,
    }
    while True:
        print(MENU)
        if state["project"] is not None:
            print(f"Current project: {state['project'].name}")
        try:
            choice = input("Select an option: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        if choice == "0":
            print("Goodbye.")
            return 0
        handler = handlers.get(choice)
        if handler is None:
            print("Unknown option.")
            continue
        try:
            handler(state)
        except (ValueError, OSError) as exc:
            print(f"Error: {exc}")


if __name__ == "__main__":
    sys.exit(main())
