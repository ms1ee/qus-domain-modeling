"""Interactive command-line interface for the store forecasting tool."""

from __future__ import annotations

import sys
from typing import Any, Dict, Optional, Tuple

from ..analysis.cost_analyzer import (
    NEVER_PAYBACK_MONTHS,
    UNREACHABLE_BREAK_EVEN,
    analyze_costs_and_profits,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import predict_daily_orders
from ..core.csv_importer import extract_key_metrics, import_projects_from_csv
from ..core.project_models import (
    SIMULATION_ATTRIBUTES,
    SIMULATION_DEFAULTS,
    TEMPLATE_CSV,
    Project,
    list_projects,
    load_project,
    save_project,
)
from ..core.validators import FIELD_RANGES, SIMULATION_RANGES, check_project, check_value
from .report_generator import EVALUATION_DIR, generate_md_report

TEXT_FIELDS = ("name", "city", "area", "business_circle_type")
NUMERIC_FIELDS = (
    "longitude",
    "latitude",
    "avg_item_price",
    "daily_customers",
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "monthly_rent",
    "monthly_labor_cost",
    "monthly_marketing_cost",
    "commission_rate",
    "platform_fee_rate",
    "initial_investment",
)
DEFAULT_VALUES: Dict[str, float] = {
    "longitude": 121.47,
    "latitude": 31.23,
    "avg_item_price": 28.0,
    "daily_customers": 800.0,
    "conversion_rate": 0.15,
    "ingredient_cost_ratio": 0.30,
    "packaging_cost_ratio": 0.04,
    "monthly_rent": 30000.0,
    "monthly_labor_cost": 60000.0,
    "monthly_marketing_cost": 8000.0,
    "commission_rate": 0.05,
    "platform_fee_rate": 0.03,
    "initial_investment": 600000.0,
}

MENU = """
==================== Store Forecasting Tool ====================
 1. Create new project (interactive input)
 2. Load project from JSON
 3. Save current project
 4. Import projects from CSV template
 5. Edit project parameter
 6. Set simulation parameters (subsidy, elasticity, category influence)
 7. Run forecast and show KPIs
 8. Export feasibility report (Markdown + charts)
 9. List saved projects
 0. Exit
================================================================"""


def _ask(prompt: str, default: Optional[str] = None) -> str:
    suffix = f" [{default}]" if default is not None else ""
    value = input(f"{prompt}{suffix}: ").strip()
    if not value and default is not None:
        return default
    return value


def _ask_number(field_name: str, default: float) -> float:
    label = FIELD_RANGES.get(field_name, (0, 0, field_name))[2]
    while True:
        raw = _ask(label, str(default))
        error = check_value(field_name, raw)
        if error is None:
            return float(raw)
        print(f"  Invalid input: {error}")


def _ask_simulation_number(field_name: str, default: float) -> float:
    label = SIMULATION_RANGES[field_name][2]
    while True:
        raw = _ask(label, str(default))
        error = check_value(field_name, raw)
        if error is None:
            return float(raw)
        print(f"  Invalid input: {error}")


def _parse_categories_text(text: str) -> Dict[str, float]:
    result: Dict[str, float] = {}
    for part in text.split(","):
        part = part.strip()
        if not part:
            continue
        pieces = part.replace("=", ":").split(":", 1)
        if len(pieces) != 2:
            raise ValueError(f"invalid category entry '{part}' (use name:ratio)")
        result[pieces[0].strip()] = float(pieces[1])
    if not result:
        raise ValueError("at least one category is required")
    if any(v < 0 for v in result.values()):
        raise ValueError("category ratios must not be negative")
    total = sum(result.values())
    if total <= 0:
        raise ValueError("category ratios must sum to a positive value")
    return result


def _ask_categories(default_text: str) -> Dict[str, float]:
    while True:
        raw = _ask("Category ratios (name:ratio, comma separated)", default_text)
        try:
            return _parse_categories_text(raw)
        except ValueError as exc:
            print(f"  Invalid input: {exc}")


def _print_warnings(project: Project) -> None:
    errors, warnings = check_project(project)
    for message in errors:
        print(f"  [ERROR] {message}")
    for message in warnings:
        print(f"  [WARNING] {message}")
    if not errors and not warnings:
        print("  Parameters pass range, consistency and benchmark checks.")


def create_project_interactive() -> Project:
    print("\n-- Create new project --")
    values: Dict[str, Any] = {}
    values["name"] = _ask("Project / store name", "Sample Store")
    values["city"] = _ask("City", "Shanghai")
    values["area"] = _ask("Region (area)", "Pudong")
    values["business_circle_type"] = _ask("Business circle type", "commercial")
    for field_name in NUMERIC_FIELDS:
        values[field_name] = _ask_number(field_name, DEFAULT_VALUES[field_name])
    values["categories"] = _ask_categories("Rice:0.5,Noodles:0.3,Drinks:0.2")
    project = Project(**values)
    _print_warnings(project)
    return project


def edit_parameter(project: Project) -> None:
    names = list(TEXT_FIELDS) + list(NUMERIC_FIELDS) + ["categories"]
    for index, name in enumerate(names, start=1):
        print(f"  {index:2d}. {name}")
    selection = _ask("Select parameter number")
    try:
        field_name = names[int(selection) - 1]
    except (ValueError, IndexError) as exc:
        raise ValueError("invalid selection") from exc

    if field_name == "categories":
        project.categories = _ask_categories(
            ",".join(f"{k}:{v:.2f}" for k, v in project.categories.items())
        )
    elif field_name in TEXT_FIELDS:
        setattr(project, field_name, _ask(field_name, str(getattr(project, field_name))))
    else:
        setattr(project, field_name, _ask_number(field_name, getattr(project, field_name)))
    _print_warnings(project)


def set_simulation(project: Project) -> None:
    current = project.get_simulation_params()
    print("\n-- Simulation parameters --")
    print(
        f"  Subsidy rate: {current['subsidy_rate']:.3f}  "
        f"Price elasticity: {current['price_elasticity']:.2f}  "
        f"Category influence: {current['category_influence']:.2f}"
    )
    subsidy = _ask_simulation_number("subsidy_rate", current["subsidy_rate"])
    elasticity = _ask_simulation_number("price_elasticity", current["price_elasticity"])
    influence = _ask_simulation_number("category_influence", current["category_influence"])
    project.set_simulation_params(
        subsidy_rate=subsidy, price_elasticity=elasticity, category_influence=influence
    )
    print("  Simulation parameters updated.")


def run_analysis(project: Project) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    prediction = predict_daily_orders(project)
    results = analyze_costs_and_profits(project, prediction)
    results.update(perform_sensitivity_analysis(project, results))
    return prediction, results


def print_kpis(project: Project) -> None:
    prediction, results = run_analysis(project)
    fluct = prediction["fluctuation"]
    payback = results["payback_period_months"]
    break_even = results["break_even_daily_orders"]
    payback_text = "Never pays back" if payback >= NEVER_PAYBACK_MONTHS else f"{payback:.1f} months"
    break_even_text = (
        "Unreachable" if break_even >= UNREACHABLE_BREAK_EVEN else f"{break_even:.1f} orders/day"
    )
    print(f"\n-- KPIs for '{project.name}' --")
    print(f"  Average daily orders      : {results['predicted_daily_orders']:.1f}")
    print(f"  Customer unit price       : {results['avg_item_price']:.2f} CNY")
    print(f"  Gross profit margin       : {results['gross_profit_margin']:.1f}%")
    print(f"  Net profit (monthly)      : {results['net_profit']:,.0f} CNY")
    print(f"  Payback period            : {payback_text}")
    print(f"  Break-even volume         : {break_even_text}")
    print("  Order fluctuation (orders/day):")
    print(f"    Weekdays {fluct['weekday_orders']:.1f} | Weekends {fluct['weekend_orders']:.1f} | "
          f"Holidays {fluct['holiday_orders']:.1f}")
    print("  Top sensitivity factors:")
    for name, delta in results["sensitivity_analysis"][:3]:
        print(f"    - {name}: {delta:+,.0f} CNY (10% change)")
    print("  Improvement suggestions:")
    for index, text in enumerate(results["suggestions"], start=1):
        print(f"    {index}. {text}")


def import_from_csv() -> Optional[Project]:
    print(f"\nImporting from template: {TEMPLATE_CSV}")
    projects, errors = import_projects_from_csv(TEMPLATE_CSV)
    for message in errors:
        print(f"  [ROW ERROR] {message}")
    if not projects:
        print("  No valid projects were imported.")
        return None
    print(f"  Imported {len(projects)} project(s):")
    for index, project in enumerate(projects, start=1):
        metrics = extract_key_metrics(project)
        print(
            f"  {index:2d}. {project.name} | price {metrics['avg_item_price']:.2f} | "
            f"customers {metrics['daily_customers']:.0f} | conversion {metrics['conversion_rate']:.1%}"
        )
    choice = _ask("Select project number to work on", "1")
    try:
        return projects[int(choice) - 1]
    except (ValueError, IndexError) as exc:
        raise ValueError("invalid selection") from exc


def main() -> int:
    project: Optional[Project] = None
    print(f"Evaluation output directory: {EVALUATION_DIR}")
    while True:
        print(MENU)
        if project is not None:
            print(f"Current project: {project.name}")
        try:
            choice = input("Select option: ").strip()
            if choice == "1":
                project = create_project_interactive()
            elif choice == "2":
                names = list_projects()
                if names:
                    print("Saved projects: " + ", ".join(names))
                name = _ask("Project name or JSON path")
                project = load_project(name)
                print(f"Loaded project '{project.name}'.")
            elif choice == "3":
                _require(project)
                print(f"Saved to {save_project(project)}")
            elif choice == "4":
                imported = import_from_csv()
                if imported is not None:
                    project = imported
                    print(f"Working project set to '{project.name}'.")
            elif choice == "5":
                _require(project)
                edit_parameter(project)
            elif choice == "6":
                _require(project)
                set_simulation(project)
            elif choice == "7":
                _require(project)
                print_kpis(project)
            elif choice == "8":
                _require(project)
                path = generate_md_report(project, run_analysis(project)[1])
                print(f"Feasibility report written to {path}")
            elif choice == "9":
                names = list_projects()
                print("Saved projects: " + (", ".join(names) if names else "(none)"))
            elif choice == "0":
                print("Goodbye.")
                return 0
            else:
                print("Unknown option.")
        except (EOFError, KeyboardInterrupt):
            print("\nExiting.")
            return 0
        except (ValueError, KeyError, FileNotFoundError, OSError) as exc:
            print(f"Error: {exc}")


def _require(project: Optional[Project]) -> None:
    if project is None:
        raise ValueError("no project is loaded; create, load or import one first")


if __name__ == "__main__":
    sys.exit(main())
