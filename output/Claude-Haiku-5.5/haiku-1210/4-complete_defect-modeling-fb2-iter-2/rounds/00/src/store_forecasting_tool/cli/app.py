"""Interactive command-line application."""

from __future__ import annotations

from typing import Any, Dict, Optional

from ..analysis.cost_analyzer import (
    analyze_costs_and_profits,
    build_break_even_scenarios,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import predict_daily_orders
from ..core.benchmarks import compare_with_benchmarks
from ..core.csv_importer import TEMPLATE_PATH, get_import_template, import_projects_from_csv
from ..core.project_models import Project
from ..core.project_store import list_project_files, load_project, save_project
from ..core.validation import validate_project
from .report_generator import EVALUATION_DIR, generate_md_report

EDITABLE_PARAMETERS = [
    ("platform_subsidy_rate", "Platform subsidy rate", "ratio"),
    ("price_elasticity_coefficient", "Price elasticity coefficient", "float"),
    ("category_influence_factor", "Category influence factor", "float"),
    ("categories", "Category proportions", "categories"),
    ("city", "City", "text"),
    ("area", "Region", "text"),
    ("business_circle_type", "Business district type", "text"),
    ("longitude", "Longitude", "float"),
    ("latitude", "Latitude", "float"),
    ("avg_item_price", "Average item price", "float"),
    ("daily_customers", "Daily customers", "float"),
    ("conversion_rate", "Order conversion rate", "ratio"),
    ("ingredient_cost_ratio", "Ingredient cost ratio", "ratio"),
    ("packaging_cost_ratio", "Packaging cost ratio", "ratio"),
    ("monthly_rent", "Monthly rent", "float"),
    ("monthly_labor_cost", "Monthly labor cost", "float"),
    ("monthly_marketing_cost", "Monthly marketing cost", "float"),
    ("commission_rate", "Commission rate", "ratio"),
    ("platform_fee_rate", "Platform fee rate", "ratio"),
    ("initial_investment", "Initial investment", "float"),
]

MENU_TEXT = """
==== Satellite Store Business Planning and Forecasting ====
 1. Create a new project
 2. Load a project (JSON)
 3. Save current project (JSON)
 4. Adjust parameters
 5. Import projects from CSV
 6. Run analysis (KPIs)
 7. Break-even and sensitivity report
 8. Export feasibility report (Markdown)
 9. List saved projects
 0. Exit
"""


def _ask(prompt: str, default: Optional[str] = None) -> str:
    suffix = f" [{default}]" if default not in (None, "") else ""
    answer = input(f"{prompt}{suffix}: ").strip()
    if answer == "" and default is not None:
        return default
    return answer


def _parse_ratio_text(text: str) -> float:
    cleaned = text.strip()
    is_percent = cleaned.endswith("%")
    value = float(cleaned.rstrip("%"))
    if is_percent or value > 1.0:
        value /= 100.0
    if value < 0:
        raise ValueError("Rate must not be negative")
    return value


def _ask_float(prompt: str, default: float) -> float:
    while True:
        text = _ask(prompt, f"{default:g}")
        try:
            return float(text.replace(",", ""))
        except ValueError:
            print("Please enter a number.")


def _ask_ratio(prompt: str, default: float) -> float:
    while True:
        text = _ask(prompt, f"{default * 100:g}%")
        try:
            return _parse_ratio_text(text)
        except ValueError:
            print("Please enter a rate such as 30% or 0.3.")


def _ask_name() -> str:
    while True:
        name = _ask("Store name")
        if not name:
            print("Store name must not be empty.")
        elif any(ch in name for ch in '\\/:*?"<>|'):
            print("Store name must not contain path characters such as / \\ : * ? \" < > |.")
        else:
            return name


def _parse_categories(text: str) -> Dict[str, float]:
    categories: Dict[str, float] = {}
    normalised = text.replace("\uff1a", ":").replace("\uff0c", ",")
    for part in normalised.split(","):
        part = part.strip()
        if not part:
            continue
        if ":" not in part:
            raise ValueError(f"Invalid category entry '{part}', expected name:proportion")
        name, value = part.split(":", 1)
        categories[name.strip()] = _parse_ratio_text(value)
    if not categories:
        raise ValueError("At least one category is required")
    return categories


def _ask_categories(current: Optional[Dict[str, float]] = None) -> Dict[str, float]:
    default = ",".join(f"{k}:{v:g}" for k, v in (current or {}).items()) or None
    while True:
        try:
            return _parse_categories(_ask("Category proportions (e.g. Rice:0.5,Noodles:0.3,Drinks:0.2)", default))
        except ValueError as exc:
            print(f"Invalid input: {exc}")


def create_project_interactive() -> Project:
    print("\n-- New project --")
    name = _ask_name()
    city = _ask("City", "")
    area = _ask("Region", "")
    business = _ask(
        "Business district type (commercial/residential/office/university/tourist/transport/mixed)",
        "mixed",
    )
    longitude = _ask_float("Longitude", 0.0)
    latitude = _ask_float("Latitude", 0.0)
    categories = _ask_categories()
    avg_price = _ask_float("Average item price (customer ticket)", 35.0)
    daily_customers = _ask_float("Daily customers (passing/visiting)", 300.0)
    conversion = _ask_ratio("Order conversion rate", 0.5)
    ingredient = _ask_ratio("Ingredient cost ratio", 0.30)
    packaging = _ask_ratio("Packaging cost ratio", 0.04)
    rent = _ask_float("Monthly rent", 15000.0)
    labor = _ask_float("Monthly labor cost", 30000.0)
    marketing = _ask_float("Monthly marketing cost", 3000.0)
    commission = _ask_ratio("Delivery commission rate", 0.10)
    platform_fee = _ask_ratio("Platform fee rate", 0.05)
    investment = _ask_float("Initial investment", 300000.0)

    project = Project(
        name=name,
        city=city,
        area=area,
        business_circle_type=business,
        longitude=longitude,
        latitude=latitude,
        categories=categories,
        avg_item_price=avg_price,
        daily_customers=daily_customers,
        conversion_rate=conversion,
        ingredient_cost_ratio=ingredient,
        packaging_cost_ratio=packaging,
        monthly_rent=rent,
        monthly_labor_cost=labor,
        monthly_marketing_cost=marketing,
        commission_rate=commission,
        platform_fee_rate=platform_fee,
        initial_investment=investment,
    )
    print_messages(validate_project(project))
    return project


def print_messages(messages: list) -> None:
    if not messages:
        print("Validation: no issues found.")
        return
    for message in messages:
        print(message)


def _compute_full(project: Project) -> Dict[str, Any]:
    prediction = predict_daily_orders(project)
    results = analyze_costs_and_profits(project, prediction)
    results["prediction"] = prediction
    results.update(perform_sensitivity_analysis(project, results))
    return results


def _require_project(state: Dict[str, Any]) -> Optional[Project]:
    if state["project"] is None:
        print("No project loaded. Create (1), load (2) or import (5) a project first.")
        return None
    return state["project"]


def _ensure_results(state: Dict[str, Any]) -> Dict[str, Any]:
    if state["results"] is None:
        state["results"] = _compute_full(state["project"])
    return state["results"]


def _print_kpis(project: Project, results: Dict[str, Any]) -> None:
    print(f"\n-- KPIs for {project.name} --")
    print(f"Average daily order volume : {results['predicted_daily_orders']:.2f}")
    print(f"Customer unit price        : {results['avg_item_price']:.2f}")
    print(f"Gross profit margin        : {results['gross_profit_margin']:.2%}")
    print(f"Monthly net profit         : {results['net_profit']:,.2f}")
    payback = results["payback_period_months"]
    payback_text = "not paid back" if payback < 0 else f"{payback:.1f} months"
    print(f"Payback period             : {payback_text}")
    print("\nBenchmark comparison:")
    for line in compare_with_benchmarks(project, results):
        print(f"  {line}")


def run_analysis_flow(state: Dict[str, Any]) -> None:
    project = _require_project(state)
    if project is None:
        return
    print_messages(validate_project(project))
    results = _ensure_results(state)
    _print_kpis(project, results)


def break_even_flow(state: Dict[str, Any]) -> None:
    project = _require_project(state)
    if project is None:
        return
    results = _ensure_results(state)
    print("\n-- Break-even scenarios --")
    print(f"{'Daily orders':>14} {'Revenue':>16} {'Cost':>16} {'Profit':>16}")
    for scenario in build_break_even_scenarios(results)[::3]:
        print(
            f"{scenario['orderVolume']:>14.2f} {scenario['totalRevenue']:>16,.2f} "
            f"{scenario['totalCost']:>16,.2f} {scenario['profit']:>16,.2f}"
        )
    be_daily = results["break_even_daily_orders"]
    print(f"\nBreak-even daily orders: {be_daily:.2f}" if be_daily >= 0 else "\nBreak-even not reachable.")
    print("\n-- Sensitivity ranking (impact on monthly net profit) --")
    for rank, (name, impact) in enumerate(results["sensitivity_analysis"], start=1):
        print(f"{rank:>2}. {name:<28} {impact:,.2f}")
    print("\n-- Suggestions --")
    for suggestion in results["suggestions"]:
        print(f"- {suggestion}")


def edit_parameters_flow(state: Dict[str, Any]) -> None:
    project = _require_project(state)
    if project is None:
        return
    print("\n-- Adjustable parameters --")
    for index, (_, label, _) in enumerate(EDITABLE_PARAMETERS, start=1):
        print(f"{index:>2}. {label}")
    choice = _ask("Parameter number (blank to cancel)", "")
    if not choice:
        return
    try:
        attribute, label, kind = EDITABLE_PARAMETERS[int(choice) - 1]
    except (ValueError, IndexError):
        print("Invalid parameter number.")
        return

    current = getattr(project, attribute)
    if kind == "ratio":
        value: Any = _ask_ratio(label, float(current))
    elif kind == "float":
        value = _ask_float(label, float(current))
    elif kind == "categories":
        value = _ask_categories(current)
    else:
        value = _ask(label, str(current))
    setattr(project, attribute, value)
    project.touch()
    state["results"] = None
    print(f"{label} updated. Re-run the analysis to see the effect.")
    print_messages(validate_project(project))


def save_flow(state: Dict[str, Any]) -> None:
    project = _require_project(state)
    if project is None:
        return
    path = save_project(project)
    print(f"Project saved to {path}")


def load_flow(state: Dict[str, Any]) -> None:
    files = list_project_files()
    if files:
        print("Saved projects:")
        for path in files:
            print(f"  {path.name}")
    target = _ask("Project name or JSON path", "")
    if not target:
        return
    project = load_project(target)
    state["project"] = project
    state["results"] = None
    print(f"Loaded project '{project.name}'.")
    print_messages(validate_project(project))


def import_flow(state: Dict[str, Any]) -> None:
    template = get_import_template()
    print(f"Import template: {template.template_path}")
    if template.column_definitions:
        print(f"Columns: {template.column_definitions}")
    path = _ask("CSV file path", str(TEMPLATE_PATH))
    projects, record = import_projects_from_csv(path)
    print(f"Extracted {record.extracted_record_count} record(s) from {record.file_path}")
    if not projects:
        return
    for project in projects:
        saved = save_project(project)
        print(f"  saved '{project.name}' -> {saved.name}")
    state["project"] = projects[0]
    state["results"] = None
    print(f"Current project set to '{projects[0].name}'.")


def list_flow() -> None:
    files = list_project_files()
    if not files:
        print("No saved projects.")
        return
    for path in files:
        print(f"  {path.name}")


def export_flow(state: Dict[str, Any]) -> None:
    project = _require_project(state)
    if project is None:
        return
    results = _ensure_results(state)
    md_path = generate_md_report(project, results)
    print(f"Feasibility report written to: {md_path}")
    print(f"Break-even chart written to: {EVALUATION_DIR / (project.name + '_break_even_chart.png')}")


def main(argv: Optional[list] = None) -> int:
    state: Dict[str, Any] = {"project": None, "results": None}
    print("Satellite Store Business Planning and Forecasting System")
    while True:
        print(MENU_TEXT)
        if state["project"] is not None:
            print(f"Current project: {state['project'].name}")
        try:
            choice = _ask("Select an option", "")
            if choice == "1":
                state["project"] = create_project_interactive()
                state["results"] = None
            elif choice == "2":
                load_flow(state)
            elif choice == "3":
                save_flow(state)
            elif choice == "4":
                edit_parameters_flow(state)
            elif choice == "5":
                import_flow(state)
            elif choice == "6":
                run_analysis_flow(state)
            elif choice == "7":
                break_even_flow(state)
            elif choice == "8":
                export_flow(state)
            elif choice == "9":
                list_flow()
            elif choice == "0":
                print("Goodbye.")
                return 0
            else:
                print("Unknown option.")
        except (KeyboardInterrupt, EOFError):
            print()
            return 0
        except (ValueError, FileNotFoundError, OSError, KeyError) as exc:
            print(f"Error: {exc}")
