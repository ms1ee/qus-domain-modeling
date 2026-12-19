"""Interactive command-line interface for the store forecasting tool."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.csv_importer import TEMPLATE_PATH, import_projects_from_csv
from ..core.project_models import PROJECTS_DIR, Project, list_projects
from ..core.validation import KNOWN_BUSINESS_CIRCLE_TYPES, validate_project
from .report_generator import EVALUATION_DIR, generate_md_report

MENU = """
==== Satellite Store Business Planning & Forecasting ====
 1. Create new project
 2. Load project
 3. Save current project
 4. Edit project parameters
 5. Import projects from CSV
 6. Run order forecast & cost analysis
 7. Show break-even & sensitivity
 8. Export feasibility report (Markdown)
 9. List saved projects
 0. Exit
"""

# (attribute, label, kind, default)
FIELD_SPECS: List[Tuple[str, str, str, Any]] = [
    ("name", "Store name", "text", "New Store"),
    ("city", "City", "text", "Shanghai"),
    ("area", "Region (area)", "text", "Pudong"),
    (
        "business_circle_type",
        "Business district type (" + "/".join(KNOWN_BUSINESS_CIRCLE_TYPES) + ")",
        "text",
        "commercial",
    ),
    ("longitude", "Longitude (-180..180)", "float", 121.5),
    ("latitude", "Latitude (-90..90)", "float", 31.2),
    ("categories", "Category proportions (e.g. Staple=0.4,Drinks=0.6)", "categories", {"Staple": 0.5, "Drinks": 0.5}),
    ("avg_item_price", "Average item price (CNY)", "float", 35.0),
    ("daily_customers", "Daily passing customers at location", "float", 1200.0),
    ("conversion_rate", "In-store conversion rate (0-1)", "float", 0.12),
    ("ingredient_cost_ratio", "Ingredient cost ratio (0-1)", "float", 0.32),
    ("packaging_cost_ratio", "Packaging cost ratio (0-1)", "float", 0.05),
    ("monthly_rent", "Monthly rent (CNY)", "float", 15000.0),
    ("monthly_labor_cost", "Monthly core personnel cost (CNY)", "float", 30000.0),
    ("monthly_marketing_cost", "Monthly promotional expense (CNY)", "float", 3000.0),
    ("commission_rate", "Delivery commission rate (0-1)", "float", 0.10),
    ("platform_fee_rate", "Platform fee rate (0-1)", "float", 0.06),
    ("initial_investment", "Initial investment (CNY)", "float", 300000.0),
    ("subsidy_rate", "Platform subsidy rate (0-1)", "float", 0.05),
    ("price_elasticity", "Price elasticity coefficient", "float", 1.5),
    ("category_influence", "Category influence factor", "float", 1.0),
]

FORECAST_ATTRS = ("subsidy_rate", "price_elasticity", "category_influence")


def _parse_categories(text: str) -> Dict[str, float]:
    result: Dict[str, float] = {}
    for part in text.split(","):
        part = part.strip()
        if not part:
            continue
        if "=" not in part:
            raise ValueError(f"'{part}' must be written as Name=ratio")
        name, ratio = part.split("=", 1)
        name = name.strip()
        if not name:
            raise ValueError("category name must not be empty")
        value = float(ratio.strip().rstrip("%"))
        if value > 1.0:
            value /= 100.0
        result[name] = value
    if not result:
        raise ValueError("at least one category is required")
    return result


def _format_categories(categories: Dict[str, float]) -> str:
    return ",".join(f"{k}={v}" for k, v in categories.items())


def _ask(prompt: str, default: Any = None, cast=str) -> Any:
    while True:
        suffix = f" [{_format_categories(default) if isinstance(default, dict) else default}]" if default is not None else ""
        raw = input(f"{prompt}{suffix}: ").strip()
        if raw == "":
            if default is not None:
                return default
            print("A value is required.")
            continue
        try:
            return cast(raw)
        except ValueError as exc:
            print(f"Invalid input: {exc}")


def _prompt_value(label: str, kind: str, default: Any) -> Any:
    if kind == "categories":
        while True:
            raw = input(f"{label} [{_format_categories(default)}]: ").strip()
            if raw == "":
                return dict(default)
            try:
                return _parse_categories(raw)
            except ValueError as exc:
                print(f"Invalid input: {exc}")
    if kind == "float":
        return _ask(label, float(default), float)
    return _ask(label, str(default), str)


def _print_messages(project: Project) -> None:
    messages = validate_project(project)
    if not messages:
        print("Validation: no issues found.")
        return
    print("Validation messages:")
    for message in messages:
        print(f"  {message}")


def _print_kpis(project: Project, prediction: Dict[str, Any], results: Dict[str, Any]) -> None:
    payback = results["payback_period_months"]
    payback_text = f"{payback:.1f} months" if payback != float("inf") else "never pays back"
    print("\n--- Key performance indicators ---")
    print(f"Average daily order volume : {results['predicted_daily_orders']:.1f}")
    print(f"Customer unit price        : {results['avg_item_price']:.2f} CNY (after {prediction['subsidy_rate']:.1%} subsidy)")
    print(f"Gross profit margin        : {results['gross_profit_margin']:.2%}")
    print(f"Net profit (monthly)       : {results['net_profit']:,.2f} CNY")
    print(f"Payback period             : {payback_text}")
    curves = prediction["volume_curves"]
    print("\n--- Volume fluctuation curves (orders/day) ---")
    print(f"Weekday: {curves['weekday']:.1f}  Weekend: {curves['weekend']:.1f}  Holiday: {curves['holiday']:.1f}")


def _print_break_even(results: Dict[str, Any]) -> None:
    be = results["break_even_orders_daily"]
    be_text = f"{be:.1f} orders/day" if be != float("inf") else "not reachable"
    print("\n--- Break-even analysis ---")
    print(f"Break-even orders          : {be_text}")
    print(f"Break-even revenue (daily) : {results['break_even_revenue_daily']:,.2f}"
          if results["break_even_revenue_daily"] != float("inf") else "Break-even revenue (daily) : not reachable")
    print("\n--- Sensitivity ranking (net profit change for +10%) ---")
    for rank, (name, value) in enumerate(results["sensitivity_analysis"], start=1):
        print(f"{rank:>2}. {name:<26} {value:>14,.2f}")
    print("\n--- Suggestions ---")
    for suggestion in results["suggestions"]:
        print(f"- {suggestion}")


class Session:
    """Holds the currently selected project and its latest analysis results."""

    def __init__(self) -> None:
        self.project: Optional[Project] = None
        self.results: Optional[Dict[str, Any]] = None
        self.prediction: Optional[Dict[str, Any]] = None

    def require_project(self) -> Optional[Project]:
        if self.project is None:
            print("No project is loaded. Create or load a project first.")
        return self.project

    def run_analysis(self) -> Dict[str, Any]:
        project = self.require_project()
        if project is None:
            raise RuntimeError("no project loaded")
        prediction = predict_daily_orders(project)
        results = analyze_costs_and_profits(project, prediction)
        sensitivity = perform_sensitivity_analysis(project, results)
        self.prediction = prediction
        self.results = {**results, **sensitivity}
        return self.results


def _create_project(session: Session) -> None:
    print("\nEnter the project parameters (press Enter to accept the default).")
    values: Dict[str, Any] = {}
    for attr, label, kind, default in FIELD_SPECS:
        values[attr] = _prompt_value(label, kind, default)
    forecast = {attr: values.pop(attr) for attr in FORECAST_ATTRS}
    project = Project(
        name=values.pop("name"),
        city=values.pop("city"),
        area=values.pop("area"),
        business_circle_type=str(values.pop("business_circle_type")).strip().lower(),
        longitude=values.pop("longitude"),
        latitude=values.pop("latitude"),
        categories=values.pop("categories"),
        avg_item_price=values.pop("avg_item_price"),
        daily_customers=values.pop("daily_customers"),
        conversion_rate=values.pop("conversion_rate"),
        ingredient_cost_ratio=values.pop("ingredient_cost_ratio"),
        packaging_cost_ratio=values.pop("packaging_cost_ratio"),
        monthly_rent=values.pop("monthly_rent"),
        monthly_labor_cost=values.pop("monthly_labor_cost"),
        monthly_marketing_cost=values.pop("monthly_marketing_cost"),
        commission_rate=values.pop("commission_rate"),
        platform_fee_rate=values.pop("platform_fee_rate"),
        initial_investment=values.pop("initial_investment"),
    )
    for attr, value in forecast.items():
        setattr(project, attr, float(value))
    session.project = project
    session.results = None
    _print_messages(project)
    print(f"Project '{project.name}' created. Use option 3 to save it.")


def _load_project(session: Session) -> None:
    files = list_projects()
    if not files:
        print(f"No saved projects found in {PROJECTS_DIR}.")
        raw = input("Enter a project file path (or press Enter to cancel): ").strip()
        if not raw:
            return
        path = raw
    else:
        for index, file in enumerate(files, start=1):
            print(f"{index:>3}. {file.name}")
        raw = input("Select a project number or enter a file path: ").strip()
        if not raw:
            return
        path = str(files[int(raw) - 1]) if raw.isdigit() and 1 <= int(raw) <= len(files) else raw
    session.project = Project.load(path)
    session.results = None
    session.prediction = None
    print(f"Loaded project '{session.project.name}'.")
    _print_messages(session.project)


def _save_project(session: Session) -> None:
    project = session.require_project()
    if project is None:
        return
    target = input("Save path (Enter for default src/data/projects/): ").strip()
    saved = project.save(target if target else None)
    print(f"Project saved to {saved}")


def _edit_project(session: Session) -> None:
    project = session.require_project()
    if project is None:
        return
    for index, (attr, label, _kind, _default) in enumerate(FIELD_SPECS, start=1):
        current = project.categories if attr == "categories" else getattr(project, attr)
        print(f"{index:>3}. {label}: {current}")
    raw = input("Select a parameter number to edit (Enter to cancel): ").strip()
    if not raw:
        return
    if not raw.isdigit() or not (1 <= int(raw) <= len(FIELD_SPECS)):
        print("Invalid selection.")
        return
    attr, label, kind, _default = FIELD_SPECS[int(raw) - 1]
    current = project.categories if attr == "categories" else getattr(project, attr)
    new_value = _prompt_value(label, kind, current)
    if kind == "text":
        new_value = str(new_value).strip()
        if attr == "business_circle_type":
            new_value = new_value.lower()
    setattr(project, attr, new_value)
    session.results = None
    _print_messages(project)


def _import_csv(session: Session) -> None:
    raw = input(f"CSV file path [{TEMPLATE_PATH}]: ").strip()
    path = raw or str(TEMPLATE_PATH)
    imported = import_projects_from_csv(path)
    if not imported:
        print("No rows were imported.")
        return
    for project in imported:
        saved = project.save()
        print(f"Imported and saved '{project.name}' -> {saved}")
    session.project = imported[0]
    session.results = None
    session.prediction = None
    print(f"Imported {len(imported)} project(s); '{imported[0].name}' is now active.")


def _forecast(session: Session) -> None:
    if session.require_project() is None:
        return
    session.run_analysis()
    _print_kpis(session.project, session.prediction, session.results)


def _break_even(session: Session) -> None:
    if session.require_project() is None:
        return
    if session.results is None:
        session.run_analysis()
    _print_break_even(session.results)
    print(f"\nBreak-even chart is written to {EVALUATION_DIR} when the report is exported.")


def _export_report(session: Session) -> None:
    if session.require_project() is None:
        return
    if session.results is None:
        session.run_analysis()
    path = generate_md_report(session.project, session.results)
    print(f"Feasibility report written to {path}")


def main() -> int:
    session = Session()
    while True:
        print(MENU)
        choice = input("Select an option: ").strip()
        try:
            if choice == "0":
                print("Goodbye.")
                return 0
            if choice == "1":
                _create_project(session)
            elif choice == "2":
                _load_project(session)
            elif choice == "3":
                _save_project(session)
            elif choice == "4":
                _edit_project(session)
            elif choice == "5":
                _import_csv(session)
            elif choice == "6":
                _forecast(session)
            elif choice == "7":
                _break_even(session)
            elif choice == "8":
                _export_report(session)
            elif choice == "9":
                files = list_projects()
                if not files:
                    print("No saved projects.")
                for file in files:
                    print(f" - {file}")
            else:
                print("Unknown option.")
        except (ValueError, OSError, KeyError, IndexError, FileNotFoundError) as exc:
            print(f"Error: {exc}")
        except KeyboardInterrupt:
            print("\nInterrupted. Goodbye.")
            return 0


if __name__ == "__main__":
    raise SystemExit(main())
