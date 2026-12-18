"""Interactive command-line interface for the store forecasting tool."""

from __future__ import annotations

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import (
    DEFAULT_CATEGORY_FACTOR,
    DEFAULT_PRICE_ELASTICITY,
    DEFAULT_SUBSIDY_RATE,
    build_prediction,
)
from ..core.csv_importer import DEFAULT_TEMPLATE, import_projects_from_csv
from ..core.project_models import (
    INDUSTRY_BENCHMARKS,
    KNOWN_BUSINESS_CIRCLE_TYPES,
    NUMERIC_RANGES,
    Project,
    normalize_categories,
)
from ..core.project_storage import PROJECTS_DIR, list_projects, load_project, save_project
from .report_generator import generate_md_report

PROMPTS = [
    ("name", "Project name", "text"),
    ("city", "City", "text"),
    ("area", "Region / area", "text"),
    ("business_circle_type", "Business district type (" + "/".join(KNOWN_BUSINESS_CIRCLE_TYPES) + ")", "text"),
    ("longitude", "Longitude", "number"),
    ("latitude", "Latitude", "number"),
    ("avg_item_price", "Average item price", "number"),
    ("daily_customers", "Daily customer exposure (passers-by / visitors)", "number"),
    ("conversion_rate", "In-store conversion rate (0-1)", "number"),
    ("ingredient_cost_ratio", "Ingredient cost ratio (0-1)", "number"),
    ("packaging_cost_ratio", "Packaging cost ratio (0-1)", "number"),
    ("monthly_rent", "Monthly rent", "number"),
    ("monthly_labor_cost", "Monthly labor cost", "number"),
    ("monthly_marketing_cost", "Monthly marketing cost", "number"),
    ("commission_rate", "Platform commission rate (0-1)", "number"),
    ("platform_fee_rate", "Platform fee rate (0-1)", "number"),
    ("initial_investment", "Initial investment", "number"),
]

BENCHMARK_KEYS = {
    "avg_item_price": "avg_item_price",
    "conversion_rate": "conversion_rate",
    "ingredient_cost_ratio": "ingredient_cost_ratio",
    "packaging_cost_ratio": "packaging_cost_ratio",
    "commission_rate": "commission_rate",
    "platform_fee_rate": "platform_fee_rate",
}

MENU = """
==== Satellite Store Planning & Forecasting ====
 1. Create new project
 2. Load project
 3. Save current project
 4. Import projects from CSV
 5. Adjust forecasting parameters
 6. Run analysis and show KPIs
 7. Export feasibility report (Markdown)
 8. Show industry benchmarks
 0. Exit
"""


def _ask(prompt: str) -> str:
    return input(prompt).strip()


def _ask_text(label: str) -> str:
    while True:
        value = _ask(f"{label}: ")
        if value:
            return value
        print("A value is required.")


def _ask_number(label: str, low: float, high: float, benchmark: tuple | None = None) -> float:
    hint = f" [benchmark {benchmark[0]:g}-{benchmark[1]:g}]" if benchmark else ""
    while True:
        raw = _ask(f"{label} ({low:g} to {high:g}){hint}: ")
        try:
            value = float(raw)
        except ValueError:
            print("Please enter a number.")
            continue
        if low <= value <= high:
            return value
        print(f"Value must be between {low:g} and {high:g}.")


def _ask_categories() -> dict:
    while True:
        raw = _ask("Category composition as name=ratio pairs (e.g. staple=0.5,side=0.3,beverage=0.2): ")
        try:
            pairs = [item.strip() for item in raw.split(",") if item.strip()]
            parsed = {}
            for pair in pairs:
                name, ratio = pair.split("=")
                parsed[name.strip()] = float(ratio)
            categories = normalize_categories(parsed)
            if any(not (0.0 <= value <= 1.0) for value in categories.values()):
                print("Each ratio must be between 0 and 1.")
                continue
            return categories
        except ValueError:
            print("Invalid format. Use name=ratio pairs separated by commas.")


def _print_warnings(project: Project) -> None:
    warnings = project.consistency_warnings()
    if warnings:
        print("Consistency prompts:")
        for text in warnings:
            print(f"  ! {text}")
    else:
        print("No consistency issues detected.")


def create_project_interactively() -> Project | None:
    data: dict = {}
    for field_name, label, kind in PROMPTS:
        if kind == "text":
            data[field_name] = _ask_text(label)
        else:
            low, high = NUMERIC_RANGES[field_name]
            data[field_name] = _ask_number(label, low, high, INDUSTRY_BENCHMARKS.get(BENCHMARK_KEYS.get(field_name, "")))
    data["categories"] = _ask_categories()
    try:
        project = Project(**data)
    except ValueError as exc:
        print(f"Project rejected: {exc}")
        return None
    _print_warnings(project)
    return project


def _print_kpis(prediction: dict, analysis: dict) -> None:
    payback = analysis["payback_period_months"]
    payback_text = "not achieved" if not analysis["pays_back"] else f"{payback:.2f}"
    rows = [
        ("Average daily orders", f"{analysis['predicted_daily_orders']:.2f}"),
        ("Customer unit price (after subsidy)", f"{prediction['customer_unit_price']:.2f}"),
        ("Merchant average item price", f"{analysis['avg_item_price']:.2f}"),
        ("Gross profit margin (%)", f"{analysis['gross_profit_margin']:.2f}"),
        ("Monthly net profit", f"{analysis['net_profit']:,.2f}"),
        ("Payback period (months)", payback_text),
        ("Break-even daily orders", f"{analysis['breakeven_daily_orders']:.2f}"),
    ]
    width = max(len(label) for label, _ in rows)
    print("\n--- Key performance indicators ---")
    for label, value in rows:
        print(f"{label.ljust(width)} : {value}")


def _run_analysis(state: dict) -> None:
    project = state["project"]
    if project is None:
        print("No active project. Create, load or import one first.")
        return
    prediction = build_prediction(project, **state["params"])
    analysis = analyze_costs_and_profits(project, prediction)
    analysis.update(perform_sensitivity_analysis(project, analysis))
    state["prediction"] = prediction
    state["analysis"] = analysis
    _print_kpis(prediction, analysis)
    print("\nTop sensitivity drivers:")
    for name, value in analysis["sensitivity_analysis"][:5]:
        print(f"  - {name}: {value:,.2f}")
    print("\nSuggestions:")
    for text in analysis["suggestions"]:
        print(f"  * {text}")


def _load_interactively(state: dict) -> None:
    names = list_projects()
    if names:
        print("Saved projects: " + ", ".join(names))
    else:
        print(f"No saved projects in {PROJECTS_DIR}.")
    target = _ask("Project name or JSON path: ")
    if not target:
        return
    try:
        state["project"] = load_project(target)
        state["analysis"] = None
        print(f"Loaded project '{state['project'].name}'.")
    except (FileNotFoundError, ValueError) as exc:
        print(f"Load failed: {exc}")


def _save_current(state: dict) -> None:
    if state["project"] is None:
        print("No active project to save.")
        return
    path = save_project(state["project"])
    print(f"Saved to {path}")


def _import_csv(state: dict) -> None:
    raw = _ask(f"CSV path [{DEFAULT_TEMPLATE}]: ")
    path = raw or str(DEFAULT_TEMPLATE)
    try:
        projects = import_projects_from_csv(path)
    except (FileNotFoundError, OSError) as exc:
        print(f"Import failed: {exc}")
        return
    if not projects:
        print("No valid project rows were imported.")
        return
    for project in projects:
        save_project(project)
        print(f"Imported '{project.name}': estimated monthly revenue {project.monthly_revenue_estimate():,.2f}")
    state["project"] = projects[0]
    state["analysis"] = None
    print(f"Saved {len(projects)} project(s). Active project: '{projects[0].name}'.")


def _adjust_parameters(state: dict) -> None:
    params = state["params"]
    print("Press Enter to keep the current value.")
    for key, label, low, high in (
        ("subsidy_rate", "Platform subsidy rate", 0.0, 0.5),
        ("elasticity", "Price elasticity coefficient", 0.0, 5.0),
        ("category_factor", "Category influence factor", 0.0, 5.0),
    ):
        while True:
            raw = _ask(f"{label} [{params[key]}] ({low} to {high}): ")
            if not raw:
                break
            try:
                value = float(raw)
            except ValueError:
                print("Please enter a number.")
                continue
            if low <= value <= high:
                params[key] = value
                break
            print(f"Value must be between {low} and {high}.")
    state["analysis"] = None
    print(f"Parameters: {params}")


def _show_benchmarks() -> None:
    print("\n--- Industry benchmarks ---")
    for key, (low, high) in INDUSTRY_BENCHMARKS.items():
        print(f"{key.ljust(24)} : {low:g} - {high:g}")


def _export_report(state: dict) -> None:
    if state["project"] is None:
        print("No active project.")
        return
    if state.get("analysis") is None:
        _run_analysis(state)
        if state.get("analysis") is None:
            return
    path = generate_md_report(state["project"], state["analysis"])
    print(f"Feasibility report written to {path}")


def main(argv: list[str] | None = None) -> int:
    state = {
        "project": None,
        "analysis": None,
        "prediction": None,
        "params": {
            "subsidy_rate": DEFAULT_SUBSIDY_RATE,
            "elasticity": DEFAULT_PRICE_ELASTICITY,
            "category_factor": DEFAULT_CATEGORY_FACTOR,
        },
    }
    try:
        while True:
            print(MENU)
            if state["project"] is not None:
                print(f"Active project: {state['project'].name}")
            choice = _ask("Select option: ")
            if choice == "1":
                project = create_project_interactively()
                if project is not None:
                    state["project"] = project
                    state["analysis"] = None
                    print(f"Project '{project.name}' created.")
            elif choice == "2":
                _load_interactively(state)
            elif choice == "3":
                _save_current(state)
            elif choice == "4":
                _import_csv(state)
            elif choice == "5":
                _adjust_parameters(state)
            elif choice == "6":
                _run_analysis(state)
            elif choice == "7":
                _export_report(state)
            elif choice == "8":
                _show_benchmarks()
            elif choice == "0":
                print("Goodbye.")
                return 0
            else:
                print("Unknown option.")
    except (EOFError, KeyboardInterrupt):
        print("\nExiting.")
        return 0
