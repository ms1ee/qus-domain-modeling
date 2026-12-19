"""Interactive command-line interface."""

from __future__ import annotations

from dataclasses import replace

from ..analysis.cost_analyzer import (
    PAYBACK_CAP_MONTHS,
    analyze_costs_and_profits,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import (
    DEFAULT_CATEGORY_INFLUENCE,
    DEFAULT_PRICE_ELASTICITY,
    DEFAULT_SUBSIDY_RATE,
    predict_daily_orders,
)
from ..core.csv_importer import import_projects_from_csv
from ..core.project_models import (
    TEMPLATE_CSV_PATH,
    Project,
    list_project_names,
    load_project,
    save_project,
)
from ..core.validators import validate_project
from .report_generator import EVALUATION_DIR, generate_md_report

BUSINESS_TYPES = (
    "commercial, office, university, residential, community, "
    "transport hub, tourist, mixed"
)

# (field, label, kind, low, high)
FIELD_SPECS = (
    ("name", "Store name", "text", None, None),
    ("city", "City", "text", None, None),
    ("area", "Region / area", "text", None, None),
    ("business_circle_type", f"Business district type ({BUSINESS_TYPES})", "text", None, None),
    ("longitude", "Longitude", "float", -180.0, 180.0),
    ("latitude", "Latitude", "float", -90.0, 90.0),
    ("categories", "Category proportions (e.g. main=0.5,drink=0.3,side=0.2)", "categories", None, None),
    ("avg_item_price", "Average item price (CNY)", "float", 0.01, 1000.0),
    ("daily_customers", "Daily customers (passing exposure)", "float", 0.0, 1_000_000.0),
    ("conversion_rate", "In-store conversion rate (0-1)", "float", 0.0, 1.0),
    ("ingredient_cost_ratio", "Ingredient cost ratio (0-1)", "float", 0.0, 1.0),
    ("packaging_cost_ratio", "Packaging cost ratio (0-1)", "float", 0.0, 1.0),
    ("monthly_rent", "Monthly rent (CNY)", "float", 0.0, 100_000_000.0),
    ("monthly_labor_cost", "Monthly labor cost (CNY)", "float", 0.0, 100_000_000.0),
    ("monthly_marketing_cost", "Monthly marketing cost (CNY)", "float", 0.0, 100_000_000.0),
    ("commission_rate", "Commission rate (0-1)", "float", 0.0, 1.0),
    ("platform_fee_rate", "Platform fee rate (0-1)", "float", 0.0, 1.0),
    ("initial_investment", "Initial investment (CNY)", "float", 0.0, 1_000_000_000.0),
)


# ---------- input helpers ----------

def _parse_categories(text: str) -> dict:
    result: dict[str, float] = {}
    for part in text.split(","):
        part = part.strip()
        if not part:
            continue
        if "=" not in part:
            raise ValueError(f"invalid entry '{part}', expected name=ratio")
        name, value = part.split("=", 1)
        ratio = float(value.strip())
        if ratio < 0 or ratio > 1:
            raise ValueError("category ratios must be between 0 and 1")
        result[name.strip()] = ratio
    if not result:
        raise ValueError("at least one category is required")
    total = sum(result.values())
    if abs(total - 1.0) > 0.02:
        raise ValueError(f"category ratios must sum to 1 (got {total:.2f})")
    return result


def _parse_value(kind: str, low, high, raw: str):
    if kind == "text":
        if not raw.strip():
            raise ValueError("value cannot be empty")
        return raw.strip()
    if kind == "categories":
        return _parse_categories(raw)
    value = float(raw.strip())
    if low is not None and value < low:
        raise ValueError(f"must be >= {low:g}")
    if high is not None and value > high:
        raise ValueError(f"must be <= {high:g}")
    return value


def _ask_value(label: str, kind: str, low, high, default=None):
    suffix = f" [{default}]" if default is not None else ""
    while True:
        raw = input(f"{label}{suffix}: ")
        if raw.strip() == "" and default is not None:
            return default
        try:
            return _parse_value(kind, low, high, raw)
        except ValueError as exc:
            print(f"  Invalid input: {exc}")


def _ask_yes_no(prompt: str) -> bool:
    return input(f"{prompt} [y/N]: ").strip().lower().startswith("y")


def _print_messages(errors: list[str], warnings: list[str]) -> None:
    for message in errors:
        print(f"  ERROR: {message}")
    for message in warnings:
        print(f"  WARNING: {message}")


def _check_project(project: Project) -> bool:
    """Validate and prompt for confirmation when only warnings are present."""
    errors, warnings = validate_project(project)
    _print_messages(errors, warnings)
    if errors:
        return False
    if warnings:
        return _ask_yes_no("Keep these values despite the warnings?")
    return True


# ---------- project operations ----------

def create_project_interactive() -> Project | None:
    print("\n-- Create project --")
    values: dict = {}
    for field, label, kind, low, high in FIELD_SPECS:
        values[field] = _ask_value(label, kind, low, high)
    project = Project(**values)
    if not _check_project(project):
        print("Project not created; please correct the values.")
        return None
    return project


def edit_parameter(project: Project) -> Project:
    print("\n-- Edit parameter --")
    for idx, (field, label, *_rest) in enumerate(FIELD_SPECS, start=1):
        print(f"  {idx:2d}. {label}")
    raw = input("Select parameter number (blank to cancel): ").strip()
    if not raw:
        return project
    try:
        spec = FIELD_SPECS[int(raw) - 1]
    except (ValueError, IndexError):
        print("  Invalid selection.")
        return project
    field, label, kind, low, high = spec
    current = getattr(project, field)
    print(f"  Current value: {current}")
    new_value = _ask_value(label, kind, low, high)
    candidate = replace(project, **{field: new_value})
    if _check_project(candidate):
        print("  Parameter updated.")
        return candidate
    print("  Change rejected; project unchanged.")
    return project


def run_analysis(project: Project, state: dict) -> tuple[dict, dict, dict]:
    prediction = predict_daily_orders(
        project,
        subsidy_rate=state["subsidy_rate"],
        price_elasticity=state["price_elasticity"],
        category_influence=state["category_influence"],
    )
    analysis = analyze_costs_and_profits(project, prediction)
    sensitivity = perform_sensitivity_analysis(project, analysis)
    return prediction, analysis, sensitivity


def show_kpis(analysis: dict) -> None:
    payback = analysis["payback_period_months"]
    payback_text = (
        "not recovered within horizon"
        if payback >= PAYBACK_CAP_MONTHS
        else f"{payback:.1f} months"
    )
    print("\n-- Key performance indicators --")
    print(f"  Average daily orders : {analysis['predicted_daily_orders']:,.1f}")
    print(f"  Customer unit price  : {analysis['customer_unit_price']:,.2f} CNY")
    print(f"  Gross profit margin  : {analysis['gross_profit_margin'] * 100:.2f}%")
    print(f"  Net profit (monthly) : {analysis['net_profit']:,.2f} CNY")
    print(f"  Payback period       : {payback_text}")


def show_break_even_and_sensitivity(analysis: dict, sensitivity: dict) -> None:
    print("\n-- Break-even analysis --")
    print(f"  Break-even daily orders : {analysis['break_even_daily_orders']:,.1f}")
    print(f"  Break-even monthly rev. : {analysis['break_even_monthly_revenue']:,.2f} CNY")
    print("\n-- Sensitivity ranking (impact on monthly net profit, +/-10%) --")
    for rank, (name, impact) in enumerate(sensitivity["sensitivity_analysis"], start=1):
        print(f"  {rank}. {name:<24} {impact:,.2f} CNY")
    print("\n-- Improvement suggestions --")
    for idx, text in enumerate(sensitivity["suggestions"], start=1):
        print(f"  {idx}. {text}")


def import_csv_interactive() -> list[Project]:
    print("\n-- Bulk CSV import --")
    print(f"  Template: {TEMPLATE_CSV_PATH}")
    raw = input("CSV path (blank for template): ").strip()
    path = raw or str(TEMPLATE_CSV_PATH)
    try:
        projects = import_projects_from_csv(path)
    except (OSError, ValueError) as exc:
        print(f"  Import failed: {exc}")
        return []
    state = _default_state()
    print(f"  Imported {len(projects)} project(s).")
    print(
        f"  {'Store':<20}{'Orders/day':>12}{'Unit price':>12}"
        f"{'GM %':>8}{'Net profit':>16}{'Payback':>12}"
    )
    for project in projects:
        _, analysis, _ = run_analysis(project, state)
        payback = analysis["payback_period_months"]
        payback_text = "n/a" if payback >= PAYBACK_CAP_MONTHS else f"{payback:.1f}"
        print(
            f"  {project.name[:20]:<20}{analysis['predicted_daily_orders']:>12,.1f}"
            f"{analysis['customer_unit_price']:>12,.2f}"
            f"{analysis['gross_profit_margin'] * 100:>8.2f}"
            f"{analysis['net_profit']:>16,.2f}{payback_text:>12}"
        )
    if projects and _ask_yes_no("Save all imported projects as JSON?"):
        for project in projects:
            path_saved = save_project(project)
            print(f"  Saved {path_saved}")
    return projects


def _default_state() -> dict:
    return {
        "subsidy_rate": DEFAULT_SUBSIDY_RATE,
        "price_elasticity": DEFAULT_PRICE_ELASTICITY,
        "category_influence": DEFAULT_CATEGORY_INFLUENCE,
    }


def adjust_forecast_parameters(state: dict) -> None:
    print("\n-- Forecast parameters --")
    print(f"  Platform subsidy rate : {state['subsidy_rate']:.2%} (default 5%)")
    print(f"  Price elasticity      : {state['price_elasticity']} (default 1.5)")
    print(f"  Category influence    : {state['category_influence']} (default 1.0)")
    state["subsidy_rate"] = _ask_value(
        "Platform subsidy rate (0-0.5, e.g. 0.05)", "float", 0.0, 0.5, state["subsidy_rate"]
    )
    state["price_elasticity"] = _ask_value(
        "Price elasticity coefficient (>0)", "float", 0.01, 10.0, state["price_elasticity"]
    )
    state["category_influence"] = _ask_value(
        "Category influence factor (>=0)", "float", 0.0, 10.0, state["category_influence"]
    )


def print_menu(current: Project | None) -> None:
    label = current.name if current else "none"
    print(f"\n=== Satellite Store Planning | current project: {label} ===")
    print(" 1. Create project")
    print(" 2. Load project")
    print(" 3. Save current project")
    print(" 4. Edit a parameter")
    print(" 5. Bulk import from CSV")
    print(" 6. Run analysis (KPIs)")
    print(" 7. Break-even & sensitivity")
    print(" 8. Adjust forecast parameters")
    print(" 9. Export Markdown feasibility report")
    print(" 10. List saved projects")
    print(" 0. Exit")


def _require_project(current: Project | None) -> Project | None:
    if current is None:
        print("No project selected. Create or load a project first.")
    return current


def main() -> None:
    current: Project | None = None
    state = _default_state()
    while True:
        print_menu(current)
        choice = input("Select an option: ").strip()
        try:
            if choice == "1":
                created = create_project_interactive()
                if created is not None:
                    current = created
            elif choice == "2":
                names = list_project_names()
                if not names:
                    print("No saved projects found.")
                    continue
                print("Saved projects: " + ", ".join(names))
                name = input("Project name: ").strip()
                current = load_project(name)
                print(f"Loaded project '{current.name}'.")
            elif choice == "3":
                if _require_project(current):
                    print(f"Saved to {save_project(current)}")
            elif choice == "4":
                if _require_project(current):
                    current = edit_parameter(current)
            elif choice == "5":
                imported = import_csv_interactive()
                if imported:
                    current = imported[0]
                    print(f"Current project set to '{current.name}'.")
            elif choice == "6":
                if _require_project(current):
                    _, analysis, _ = run_analysis(current, state)
                    show_kpis(analysis)
            elif choice == "7":
                if _require_project(current):
                    _, analysis, sensitivity = run_analysis(current, state)
                    show_break_even_and_sensitivity(analysis, sensitivity)
            elif choice == "8":
                adjust_forecast_parameters(state)
            elif choice == "9":
                if _require_project(current):
                    _, analysis, sensitivity = run_analysis(current, state)
                    merged = {**analysis, **sensitivity}
                    report_path = generate_md_report(current, merged)
                    print(f"Report written to {report_path}")
                    print(f"Chart written to {EVALUATION_DIR}")
            elif choice == "10":
                names = list_project_names()
                print("Saved projects: " + (", ".join(names) if names else "(none)"))
            elif choice == "0":
                print("Goodbye.")
                break
            else:
                print("Unknown option.")
        except (FileNotFoundError, ValueError, KeyError) as exc:
            print(f"Error: {exc}")
