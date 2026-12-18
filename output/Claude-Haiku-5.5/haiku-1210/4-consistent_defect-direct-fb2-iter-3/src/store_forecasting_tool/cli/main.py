"""Interactive command-line interface for the store forecasting tool."""

from __future__ import annotations

import math
from typing import Dict, List, Optional

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.project_io import (
    TEMPLATE_PATH,
    import_projects_from_csv,
    list_projects,
    load_project,
    save_project,
)
from ..core.project_models import (
    FACTOR_LABELS,
    NUMERIC_FIELDS,
    RATIO_FIELDS,
    Project,
)
from ..core.validators import validate_project
from .report_generator import EVALUATION_DIR, generate_md_report

MENU = """
==== Satellite Store Business Planning and Forecasting ====
 1. Create new project
 2. Load project
 3. Save current project
 4. Import projects from CSV (bulk)
 5. Edit parameters (subsidy, elasticity, category influence, costs ...)
 6. Run analysis and show results
 7. Export Markdown feasibility report
 8. List saved projects
 0. Exit
"""


# ---------- input helpers ----------

def _ask(prompt: str, default: Optional[str] = None) -> str:
    suffix = f" [{default}]" if default not in (None, "") else ""
    raw = input(f"{prompt}{suffix}: ").strip()
    if raw == "" and default is not None:
        return str(default)
    return raw


def _ask_float(prompt: str, default: Optional[float] = None,
               low: Optional[float] = None, high: Optional[float] = None) -> float:
    while True:
        raw = _ask(prompt, None if default is None else f"{default}")
        try:
            value = float(raw)
        except ValueError:
            print("  Please enter a number.")
            continue
        if not math.isfinite(value):
            print("  Please enter a finite number.")
            continue
        if (low is not None and value < low) or (high is not None and value > high):
            print(f"  Value must be within [{low}, {high}].")
            continue
        return value


def _ask_ratio(prompt: str, default: Optional[float] = None) -> float:
    """Accept decimals (0.35), plain percentages (35) or '35%'."""
    while True:
        raw = _ask(prompt, None if default is None else f"{default}").strip()
        text = raw.rstrip("%").strip()
        try:
            value = float(text)
        except ValueError:
            print("  Please enter a ratio such as 0.35, 35 or 35%.")
            continue
        if raw.endswith("%") or value > 1.0:
            value /= 100.0
        if 0.0 <= value <= 1.0:
            return value
        print("  Ratio must be between 0% and 100%.")


def _ask_categories(default: Optional[Dict[str, float]] = None) -> Dict[str, float]:
    default_text = None
    if default:
        default_text = ",".join(f"{k}:{v}" for k, v in default.items())
    while True:
        raw = _ask(
            "Category composition (name:ratio, comma separated, e.g. Rice:0.4,Noodles:0.35,Drinks:0.25)",
            default_text,
        )
        categories: Dict[str, float] = {}
        ok = True
        for part in raw.split(","):
            part = part.strip()
            if not part:
                continue
            if ":" not in part:
                print("  Each item must look like name:ratio.")
                ok = False
                break
            name, value = part.rsplit(":", 1)
            try:
                ratio = float(value.strip().rstrip("%"))
            except ValueError:
                print(f"  Invalid ratio for '{name.strip()}'.")
                ok = False
                break
            if value.strip().endswith("%") or ratio > 1.0:
                ratio /= 100.0
            categories[name.strip()] = ratio
        if ok and categories:
            return categories
        if ok:
            print("  At least one category is required.")


def _confirm(prompt: str, default: bool = True) -> bool:
    hint = "Y/n" if default else "y/N"
    raw = input(f"{prompt} [{hint}]: ").strip().lower()
    if raw == "":
        return default
    return raw in ("y", "yes")


# ---------- display helpers ----------

def _print_validation(project: Project) -> bool:
    errors, warnings = validate_project(project)
    for message in errors:
        print(f"  [ERROR] {message}")
    for message in warnings:
        print(f"  [WARNING] {message}")
    if not errors and not warnings:
        print("  Validation passed with no warnings.")
    return not errors


def _money(value: float) -> str:
    return f"{value:,.2f}" if math.isfinite(value) else "N/A"


def _months(value: float) -> str:
    return f"{value:.1f} months" if math.isfinite(value) else "never pays back"


def _run_analysis(project: Project) -> Dict[str, object]:
    prediction = predict_daily_orders(project)
    return analyze_costs_and_profits(project, prediction), prediction


def _print_summary(project: Project, analysis: Dict[str, object]) -> None:
    print(f"  Average daily orders : {analysis['predicted_daily_orders']:,.1f}")
    print(f"  Customer unit price  : {_money(float(analysis['avg_item_price']))}")
    print(f"  Gross profit margin  : {float(analysis['gross_profit_margin']):.2%}")
    print(f"  Monthly net profit   : {_money(float(analysis['net_profit']))}")
    print(f"  Payback period       : {_months(float(analysis['payback_period_months']))}")


# ---------- menu actions ----------

def _create_project() -> Optional[Project]:
    print("\n--- New project ---")
    name = _ask("Project name")
    city = _ask("City")
    area = _ask("Region / district")
    business_type = _ask(
        "Business district type (commercial, university, office, residential, transport, tourist, community)"
    )
    longitude = _ask_float("Longitude", low=-180, high=180)
    latitude = _ask_float("Latitude", low=-90, high=90)
    categories = _ask_categories()
    price = _ask_float("Average item price", low=0.01)
    customers = _ask_float("Daily customer flow", low=0)
    conversion = _ask_ratio("Order conversion rate (e.g. 35 or 0.35)")
    ingredient = _ask_ratio("Ingredient cost ratio (e.g. 33 or 0.33)")
    packaging = _ask_ratio("Packaging cost ratio (e.g. 3 or 0.03)")
    rent = _ask_float("Monthly rent", low=0)
    labor = _ask_float("Monthly core personnel salaries", low=0)
    marketing = _ask_float("Monthly promotional expenses", low=0)
    commission = _ask_ratio("Commission rate (e.g. 6 or 0.06)")
    platform = _ask_ratio("Platform fee rate (e.g. 4 or 0.04)")
    investment = _ask_float("Initial investment", low=0)

    project = Project(
        name=name,
        city=city,
        area=area,
        business_circle_type=business_type,
        longitude=longitude,
        latitude=latitude,
        categories=categories,
        avg_item_price=price,
        daily_customers=customers,
        conversion_rate=conversion,
        ingredient_cost_ratio=ingredient,
        packaging_cost_ratio=packaging,
        monthly_rent=rent,
        monthly_labor_cost=labor,
        monthly_marketing_cost=marketing,
        commission_rate=commission,
        platform_fee_rate=platform,
        initial_investment=investment,
    )
    print("\nValidation:")
    if not _print_validation(project):
        print("Project has errors and was not accepted. Please try again.")
        return None
    if _confirm("Save this project to src/data/projects/?"):
        path = save_project(project)
        print(f"Saved to {path}")
    return project


def _load_project() -> Optional[Project]:
    names = list_projects()
    if names:
        print("Saved projects: " + ", ".join(names))
    else:
        print("No saved projects yet.")
    target = _ask("Project name or JSON file path")
    if not target:
        return None
    project = load_project(target)
    print(f"Loaded project '{project.name}'.")
    _print_validation(project)
    return project


def _save_project(project: Optional[Project]) -> None:
    if project is None:
        print("No project is loaded.")
        return
    path = save_project(project)
    print(f"Saved to {path}")


def _import_csv() -> Optional[Project]:
    path = _ask("CSV file path", str(TEMPLATE_PATH))
    projects = import_projects_from_csv(path)
    if not projects:
        print("No data rows found in the CSV file.")
        return None
    print(f"Imported {len(projects)} project(s). Key metrics:")
    for project in projects:
        analysis, _ = _run_analysis(project)
        print(f"\n* {project.name} ({project.city} / {project.area})")
        _print_summary(project, analysis)
        _print_validation(project)
    if _confirm(f"Save the {len(projects)} imported project(s) to src/data/projects/?"):
        for project in projects:
            save_project(project)
        print("Imported projects saved.")
    return projects[0]


def _edit_parameters(project: Optional[Project]) -> None:
    if project is None:
        print("No project is loaded. Create or load a project first.")
        return
    print("\nEditable parameters:")
    for index, field in enumerate(NUMERIC_FIELDS, start=1):
        label = FACTOR_LABELS.get(field, field)
        print(f"  {index:>2}. {field} ({label}) = {getattr(project, field)}")
    print("  c. categories")
    print("   0. back")
    choice = _ask("Select a parameter")
    if choice == "0" or choice == "":
        return
    if choice.lower() == "c":
        project.categories = _ask_categories(project.categories)
        print("Categories updated.")
    else:
        try:
            field = NUMERIC_FIELDS[int(choice) - 1]
        except (ValueError, IndexError):
            print("Unknown selection.")
            return
        if field in RATIO_FIELDS:
            value = _ask_ratio(f"New value for {field}", getattr(project, field))
        else:
            value = _ask_float(f"New value for {field}", getattr(project, field))
        setattr(project, field, value)
        print(f"{field} set to {value}.")
    _print_validation(project)


def _show_analysis(project: Optional[Project]) -> None:
    if project is None:
        print("No project is loaded.")
        return
    analysis, prediction = _run_analysis(project)
    sensitivity = perform_sensitivity_analysis(project, analysis)

    print(f"\n=== Results: {project.name} ===")
    _print_summary(project, analysis)

    print("\nOrder volume fluctuation (average daily orders):")
    curves = prediction["fluctuation_curves"]
    print(f"  Weekday: {curves['weekday']:,.1f}   Weekend: {curves['weekend']:,.1f}   "
          f"Holiday: {curves['holiday']:,.1f}")

    print("\nBreak-even analysis:")
    be = float(analysis["break_even_orders_per_day"])
    print(f"  Break-even orders/day : {be:,.1f}" if math.isfinite(be)
          else "  Break-even orders/day : N/A (no positive contribution)")
    print(f"  Contribution per order: {_money(float(analysis['contribution_per_order']))}")

    print("\nSensitivity ranking (impact of +10% on monthly net profit):")
    for rank, (factor, impact) in enumerate(sensitivity["sensitivity_analysis"][:6], start=1):
        print(f"  {rank}. {FACTOR_LABELS.get(factor, factor)}: {float(impact):,.2f}")

    print("\nOptimisation suggestions:")
    for index, suggestion in enumerate(sensitivity["suggestions"], start=1):
        print(f"  {index}. {suggestion}")


def _export_report(project: Optional[Project]) -> None:
    if project is None:
        print("No project is loaded.")
        return
    analysis, _ = _run_analysis(project)
    analysis.update(perform_sensitivity_analysis(project, analysis))
    md_path = generate_md_report(project, analysis)
    print(f"Markdown report written to: {md_path}")
    print(f"Break-even chart written to: {EVALUATION_DIR / f'{project.name}_break_even_chart.png'}")


def run(argv: Optional[List[str]] = None) -> int:
    """Run the interactive menu loop. Returns the process exit code."""
    project: Optional[Project] = None
    while True:
        print(MENU)
        try:
            choice = _ask("Select an option")
            if choice == "1":
                project = _create_project() or project
            elif choice == "2":
                project = _load_project() or project
            elif choice == "3":
                _save_project(project)
            elif choice == "4":
                project = _import_csv() or project
            elif choice == "5":
                _edit_parameters(project)
            elif choice == "6":
                _show_analysis(project)
            elif choice == "7":
                _export_report(project)
            elif choice == "8":
                names = list_projects()
                print("Saved projects: " + (", ".join(names) if names else "(none)"))
            elif choice in ("0", "q", "Q"):
                print("Goodbye.")
                return 0
            else:
                print("Unknown option, please try again.")
        except (ValueError, KeyError, OSError) as exc:
            print(f"Error: {exc}")
        except (EOFError, KeyboardInterrupt):
            print("\nGoodbye.")
            return 0


def main() -> int:
    return run()


if __name__ == "__main__":
    raise SystemExit(run())
