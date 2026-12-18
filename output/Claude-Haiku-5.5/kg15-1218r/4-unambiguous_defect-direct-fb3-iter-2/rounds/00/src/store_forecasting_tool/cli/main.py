"""Interactive command-line interface."""

from __future__ import annotations

from dataclasses import replace
from typing import Dict, Mapping, Optional, Tuple

from ..analysis.cost_analyzer import (
    MAX_PAYBACK_MONTHS,
    UNBOUNDED_VALUE,
    analyze_costs_and_profits,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import predict_daily_orders
from ..core.project_io import (
    TEMPLATE_PATH,
    import_projects_from_csv,
    list_projects,
    load_project,
    save_project,
)
from ..core.project_models import Project
from ..core.validators import FIELD_RANGES, normalize_categories, validate_project
from .report_generator import generate_md_report

BASIC_FIELDS = [
    ("name", "Project (store) name", "Store-001", None, None),
    ("city", "City", "Shanghai", None, None),
    ("area", "Region / district", "Pudong", None, None),
    ("business_circle_type",
     "Business district type (commercial/office/residential/community/university/tourist/transport_hub/mixed)",
     "commercial", None, None),
    ("longitude", "Longitude", 121.5, -180.0, 180.0),
    ("latitude", "Latitude", 31.2, -90.0, 90.0),
    ("avg_item_price", "Average item price (customer unit price, CNY)", 35.0, 1.0, 1000.0),
    ("daily_customers", "Daily passing customers (exposure)", 800.0, 0.0, 50000.0),
    ("conversion_rate", "In-store conversion rate (0-1)", 0.35, 0.01, 0.95),
    ("ingredient_cost_ratio", "Ingredient cost ratio (0-1)", 0.32, 0.05, 0.70),
    ("packaging_cost_ratio", "Packaging cost ratio (0-1)", 0.05, 0.0, 0.25),
    ("monthly_rent", "Monthly rent (CNY)", 30000.0, 0.0, 1_000_000.0),
    ("monthly_labor_cost", "Monthly labor cost (CNY)", 60000.0, 0.0, 2_000_000.0),
    ("monthly_marketing_cost", "Monthly marketing cost (CNY)", 8000.0, 0.0, 1_000_000.0),
    ("commission_rate", "Delivery commission rate (0-1)", 0.10, 0.0, 0.40),
    ("platform_fee_rate", "Platform fee rate (0-1)", 0.05, 0.0, 0.30),
    ("initial_investment", "Initial investment (CNY)", 800000.0, 0.0, 50_000_000.0),
]

OPTIONAL_FIELDS = [
    ("subsidy_rate", "Platform subsidy rate (0-1)", 0.05, 0.0, 0.5),
    ("price_elasticity", "Price elasticity coefficient", 1.5, 0.0, 5.0),
    ("category_influence", "Category influence factor", 1.0, 0.1, 3.0),
]

EDITABLE_FIELDS = [
    "avg_item_price", "daily_customers", "conversion_rate", "ingredient_cost_ratio",
    "packaging_cost_ratio", "monthly_rent", "monthly_labor_cost", "monthly_marketing_cost",
    "commission_rate", "platform_fee_rate", "initial_investment", "subsidy_rate",
    "price_elasticity", "category_influence", "categories",
]

MENU = """
==== Satellite Store Business Planning & Forecasting ====
1. Create new project
2. Load saved project
3. Save current project
4. Import projects from CSV (bulk, template: src/data/template.csv)
5. Adjust operational parameters
6. Validate current project
7. Run forecast and show KPIs
8. Export Markdown feasibility report
9. List saved projects
0. Exit
"""


class SessionState:
    def __init__(self) -> None:
        self.project: Optional[Project] = None


def _ask_value(label: str, default, low: Optional[float] = None, high: Optional[float] = None):
    while True:
        raw = input(f"{label} [{default}]: ").strip()
        if raw == "":
            return default
        if isinstance(default, str):
            return raw
        try:
            value = float(raw)
        except ValueError:
            print("Please enter a number.")
            continue
        if (low is not None and value < low) or (high is not None and value > high):
            print(f"Value must be between {low} and {high}.")
            continue
        return value


def _parse_categories(raw: str) -> Dict[str, float]:
    parsed: Dict[str, float] = {}
    for part in raw.split(","):
        if not part.strip():
            continue
        key, value = part.split("=")
        parsed[key.strip()] = float(value)
    if not parsed:
        raise ValueError("no categories given")
    if any(v < 0 for v in parsed.values()):
        raise ValueError("ratios must be non-negative")
    return normalize_categories(parsed)


def _ask_categories(default: str = "staple=0.5,beverage=0.2,snack=0.3") -> Dict[str, float]:
    while True:
        raw = input(f"Category ratios name=ratio, comma separated [{default}]: ").strip() or default
        try:
            return _parse_categories(raw)
        except ValueError as exc:
            print(f"Invalid input: {exc}")


def create_project_interactive() -> Project:
    values: Dict[str, object] = {}
    for field_name, label, default, low, high in BASIC_FIELDS:
        values[field_name] = _ask_value(label, default, low, high)
    values["categories"] = _ask_categories()
    for field_name, label, default, low, high in OPTIONAL_FIELDS:
        values[field_name] = _ask_value(label, default, low, high)
    return Project(**values)  # type: ignore[arg-type]


def run_full_analysis(project: Project) -> Dict[str, object]:
    """Run prediction, cost analysis and sensitivity analysis; return merged results."""
    prediction = predict_daily_orders(project)
    results = analyze_costs_and_profits(project, prediction)
    sensitivity = perform_sensitivity_analysis(project, results)
    merged: Dict[str, object] = dict(results)
    merged.update(sensitivity)
    merged["prediction"] = prediction
    return merged


def _fmt_payback(value: float) -> str:
    return "never within horizon" if value >= MAX_PAYBACK_MONTHS else f"{value:.1f} months"


def _fmt_break_even(value: float) -> str:
    return "not reachable" if value >= UNBOUNDED_VALUE else f"{value:.1f} orders/day"


def print_kpis(project: Project, result: Mapping[str, object]) -> None:
    print(f"\n--- Key performance indicators: {project.name} ---")
    rows = [
        ("Average daily orders", f"{float(result['predicted_daily_orders']):.1f}"),
        ("Customer unit price (after subsidy)", f"{float(result['avg_item_price']):.2f}"),
        ("Gross profit margin", f"{float(result['gross_profit_margin']) * 100:.1f}%"),
        ("Contribution margin", f"{float(result['contribution_margin']) * 100:.1f}%"),
        ("Monthly revenue", f"{float(result['monthly_revenue']):,.0f}"),
        ("Fixed costs (monthly)", f"{float(result['fixed_costs_monthly']):,.0f}"),
        ("Net profit (monthly)", f"{float(result['net_profit']):,.0f}"),
        ("Break-even daily orders", _fmt_break_even(float(result["break_even_daily_orders"]))),
        ("Payback period", _fmt_payback(float(result["payback_period_months"]))),
    ]
    for label, value in rows:
        print(f"{label:<40}{value}")

    prediction = result.get("prediction", {})
    period = prediction.get("period_orders") if isinstance(prediction, Mapping) else None
    if isinstance(period, Mapping):
        print(f"{'Weekday / weekend / holiday orders':<40}"
              f"{period['weekday']} / {period['weekend']} / {period['holiday']}")

    ranking = result.get("sensitivity_analysis", [])
    if ranking:
        print("\nTop sensitivity factors (net profit elasticity):")
        for factor, value in list(ranking)[:5]:  # type: ignore[arg-type]
            print(f"  {factor:<28}{float(value):+.4f}")

    suggestions = result.get("suggestions", [])
    if suggestions:
        print("\nOptimization suggestions:")
        for idx, text in enumerate(suggestions, start=1):  # type: ignore[arg-type]
            print(f"  {idx}. {text}")


def _show_validation(project: Project) -> None:
    errors, warnings_list = validate_project(project)
    if not errors and not warnings_list:
        print("Validation passed with no issues.")
        return
    for msg in errors:
        print(f"[ERROR] {msg}")
    for msg in warnings_list:
        print(f"[WARN]  {msg}")


def _require_project(state: SessionState) -> Project:
    if state.project is None:
        raise ValueError("no project loaded; create, load or import a project first")
    return state.project


def _adjust_parameters(state: SessionState) -> None:
    project = _require_project(state)
    for idx, field_name in enumerate(EDITABLE_FIELDS, start=1):
        print(f"{idx:>2}. {field_name} = {getattr(project, field_name)}")
    choice = input("Select parameter number: ").strip()
    try:
        index = int(choice)
    except ValueError as exc:
        raise ValueError("invalid selection") from exc
    if not 1 <= index <= len(EDITABLE_FIELDS):
        raise ValueError("selection out of range")
    field_name = EDITABLE_FIELDS[index - 1]

    if field_name == "categories":
        current = ",".join(f"{k}={v:.4f}" for k, v in project.categories.items())
        new_value: object = _ask_categories(default=current)
    else:
        low, high = FIELD_RANGES[field_name]
        new_value = _ask_value(f"New value for {field_name}", getattr(project, field_name), low, high)

    state.project = replace(project, **{field_name: new_value})
    print(f"{field_name} updated.")
    _show_validation(state.project)


def _import_csv(state: SessionState) -> None:
    path = _ask_value("CSV path", str(TEMPLATE_PATH))
    projects = import_projects_from_csv(str(path))
    if not projects:
        print("No valid projects found in the CSV file.")
        return
    for item in projects:
        saved = save_project(item)
        print(f"Saved {item.name} -> {saved}")
    state.project = projects[0]
    print(f"Imported {len(projects)} project(s); current project set to {projects[0].name}.")


def _dispatch(choice: str, state: SessionState) -> bool:
    """Handle one menu choice. Returns False when the program should exit."""
    if choice == "0":
        return False
    if choice == "1":
        state.project = create_project_interactive()
        print("Project created.")
        _show_validation(state.project)
    elif choice == "2":
        names = list_projects()
        if not names:
            print("No saved projects found.")
            return True
        print("Saved projects: " + ", ".join(names))
        name = str(_ask_value("Project name to load", names[0]))
        state.project = load_project(name)
        print(f"Loaded project {state.project.name}.")
    elif choice == "3":
        project = _require_project(state)
        print(f"Saved to {save_project(project)}")
    elif choice == "4":
        _import_csv(state)
    elif choice == "5":
        _adjust_parameters(state)
    elif choice == "6":
        _show_validation(_require_project(state))
    elif choice == "7":
        project = _require_project(state)
        print_kpis(project, run_full_analysis(project))
    elif choice == "8":
        project = _require_project(state)
        path = generate_md_report(project, run_full_analysis(project))
        print(f"Feasibility report written to {path}")
    elif choice == "9":
        names = list_projects()
        print("No saved projects." if not names else "\n".join(names))
    else:
        print("Unknown option.")
    return True


def main() -> int:
    state = SessionState()
    while True:
        print(MENU)
        try:
            choice = input("Select an option: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        try:
            if not _dispatch(choice, state):
                print("Goodbye.")
                return 0
        except (ValueError, KeyError, OSError) as exc:
            print(f"Error: {exc}")


if __name__ == "__main__":
    raise SystemExit(main())
