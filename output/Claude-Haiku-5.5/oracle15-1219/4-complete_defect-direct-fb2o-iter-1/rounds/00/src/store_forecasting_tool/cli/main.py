"""Interactive command-line interface for the store forecasting tool."""

from __future__ import annotations

from dataclasses import fields

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import (
    DEFAULT_CATEGORY_INFLUENCE,
    DEFAULT_PRICE_ELASTICITY,
    DEFAULT_SUBSIDY_RATE,
    predict_daily_orders,
)
from ..core.csv_import import TEMPLATE_PATH, extract_key_metrics, import_projects_from_csv
from ..core.project_io import list_projects, load_project, save_project
from ..core.project_models import NUMERIC_FIELDS, STRING_FIELDS, Project
from ..core.validators import BENCHMARKS, validate_project
from .report_generator import EVALUATION_DIR, generate_md_report

MENU = """
==== Satellite Store Business Planning & Forecasting ====
1. Create new project
2. Load project (JSON)
3. Save current project (JSON)
4. Import projects from CSV (template: src/data/template.csv)
5. Edit a parameter of current project
6. Run forecast & cost analysis (show KPIs)
7. Export feasibility report (Markdown + chart)
8. List saved projects
0. Exit
"""

PROMPTS = {
    "name": "Project name",
    "city": "City",
    "area": "Region / area",
    "business_circle_type": "Business district type (e.g. core_commercial, office, campus, residential, tourist, transport_hub)",
    "longitude": "Longitude (-180..180)",
    "latitude": "Latitude (-90..90)",
    "avg_item_price": "Average item price (currency units)",
    "daily_customers": "Daily customer traffic (persons/day)",
    "conversion_rate": "Conversion rate (0..1)",
    "ingredient_cost_ratio": "Ingredient cost ratio (0..1)",
    "packaging_cost_ratio": "Packaging cost ratio (0..1)",
    "monthly_rent": "Monthly rent",
    "monthly_labor_cost": "Monthly labor cost",
    "monthly_marketing_cost": "Monthly marketing cost",
    "commission_rate": "Platform commission rate (0..1)",
    "platform_fee_rate": "Platform service fee rate (0..1)",
    "initial_investment": "Initial investment",
}

NUMERIC_RANGES = {
    "longitude": (-180.0, 180.0),
    "latitude": (-90.0, 90.0),
    "conversion_rate": (0.0, 1.0),
    "ingredient_cost_ratio": (0.0, 1.0),
    "packaging_cost_ratio": (0.0, 1.0),
    "commission_rate": (0.0, 1.0),
    "platform_fee_rate": (0.0, 1.0),
}


def _ask(prompt: str, default=None) -> str:
    suffix = f" [{default}]" if default not in (None, "") else ""
    value = input(f"{prompt}{suffix}: ").strip()
    if value == "" and default is not None:
        return str(default)
    return value


def _ask_float(prompt: str, default=None, minimum=None, maximum=None) -> float:
    if minimum is None and field_range_hint(prompt) is not None:
        minimum, maximum = field_range_hint(prompt)
    while True:
        raw = _ask(prompt, default)
        try:
            value = float(raw)
        except ValueError:
            print("  Please enter a number.")
            continue
        if minimum is not None and value < minimum:
            print(f"  Value must be >= {minimum}.")
            continue
        if maximum is not None and value > maximum:
            print(f"  Value must be <= {maximum}.")
            continue
        return value


def field_range_hint(prompt: str):
    for field_name, bounds in NUMERIC_RANGES.items():
        if PROMPTS.get(field_name) == prompt:
            return bounds
    return None


def parse_categories(text: str) -> dict[str, float]:
    """Parse 'main=50,side=30,beverage=20' into ratios (percentages are normalized)."""
    result: dict[str, float] = {}
    for chunk in text.split(","):
        chunk = chunk.strip()
        if not chunk:
            continue
        if "=" not in chunk:
            raise ValueError(f"Invalid category entry '{chunk}', expected name=ratio.")
        name, value = chunk.split("=", 1)
        result[name.strip()] = float(value.strip())
    total = sum(result.values())
    if total > 1.5:
        result = {k: v / 100.0 for k, v in result.items()}
    return result


def _format_categories(categories: dict[str, float]) -> str:
    return ",".join(f"{k}={v}" for k, v in categories.items())


def create_project_interactive() -> Project:
    values: dict = {}
    values["name"] = _ask(PROMPTS["name"])
    values["city"] = _ask(PROMPTS["city"])
    values["area"] = _ask(PROMPTS["area"], "")
    values["business_circle_type"] = _ask(PROMPTS["business_circle_type"], "campus")
    for name in ("longitude", "latitude"):
        values[name] = _ask_float(PROMPTS[name], 0.0)
    while True:
        try:
            values["categories"] = parse_categories(
                _ask("Category ratios (e.g. main=50,side=25,beverage=25)", "main=50,side=25,beverage=25")
            )
            break
        except ValueError as exc:
            print(f"  {exc}")
    defaults = {
        "avg_item_price": 35.0,
        "daily_customers": 300.0,
        "conversion_rate": 0.35,
        "ingredient_cost_ratio": 0.32,
        "packaging_cost_ratio": 0.04,
        "monthly_rent": 15000.0,
        "monthly_labor_cost": 30000.0,
        "monthly_marketing_cost": 3000.0,
        "commission_rate": 0.18,
        "platform_fee_rate": 0.03,
        "initial_investment": 300000.0,
    }
    for name, default in defaults.items():
        values[name] = _ask_float(PROMPTS[name], default, minimum=0.0)
    return Project(**values)


def print_warnings_and_errors(project: Project) -> bool:
    errors, warnings = validate_project(project)
    for message in errors:
        print(f"  [ERROR] {message}")
    for message in warnings:
        print(f"  [WARNING] {message}")
    if not errors and not warnings:
        print("  Validation passed with no warnings.")
    return not errors


def print_kpis(prediction: dict, analysis: dict, sensitivity: dict) -> None:
    print("\n--- Order volume forecast ---")
    print(f"  Exposed customers       : {prediction['exposed_customers']:.1f}")
    print(f"  In-store conversion     : {prediction['in_store_conversion']:.2%}")
    print(f"  Order conversion        : {prediction['order_conversion']:.2%}")
    print(f"  Subsidy lift            : x{prediction['subsidy_lift']:.3f}")
    curves = prediction["fluctuation_curves"]
    print(f"  Weekday / weekend / holiday orders: {curves['weekday']:.1f} / {curves['weekend']:.1f} / {curves['holiday']:.1f}")
    print("\n--- Key performance indicators ---")
    print(f"  Average daily orders    : {analysis['predicted_daily_orders']:.1f}")
    print(f"  Customer unit price     : {analysis['avg_item_price']:.2f}")
    print(f"  Gross profit margin     : {analysis['gross_profit_margin']:.2%}")
    print(f"  Monthly net profit      : {analysis['net_profit']:,.2f}")
    payback = analysis["payback_period_months"]
    payback_text = "never pays back" if payback == float("inf") else f"{payback:.1f} months"
    print(f"  Payback period          : {payback_text}")
    be = analysis["break_even_daily_orders"]
    be_text = "N/A" if be == float("inf") else f"{be:.1f} orders/day"
    print(f"  Break-even volume       : {be_text}")
    print("\n--- Sensitivity ranking (impact on net profit for +10% change) ---")
    for rank, (factor, impact) in enumerate(sensitivity["sensitivity_analysis"], start=1):
        print(f"  {rank:>2}. {factor:<26} {impact:+.2f}%")
    print("\n--- Suggestions ---")
    for text in sensitivity["suggestions"]:
        print(f"  - {text}")


def _require_project(state: dict) -> Project | None:
    if state["project"] is None:
        print("No project is loaded. Create, load or import a project first.")
        return None
    return state["project"]


def _menu_create(state: dict) -> None:
    project = create_project_interactive()
    print_warnings_and_errors(project)
    state["project"] = project
    state["analysis"] = None
    print(f"Project '{project.name}' created (not yet saved).")


def _menu_load(state: dict) -> None:
    names = list_projects()
    if names:
        print("Saved projects: " + ", ".join(names))
    name = _ask("Project name or JSON file path")
    try:
        project = load_project(name)
    except (FileNotFoundError, ValueError) as exc:
        print(f"Load failed: {exc}")
        return
    state["project"] = project
    state["analysis"] = None
    print(f"Loaded project '{project.name}'.")
    print_warnings_and_errors(project)


def _menu_save(state: dict) -> None:
    project = _require_project(state)
    if project is None:
        return
    path = save_project(project)
    print(f"Project saved to {path}")


def _menu_import(state: dict) -> None:
    path = _ask("CSV path", str(TEMPLATE_PATH))
    try:
        projects = import_projects_from_csv(path)
    except (FileNotFoundError, ValueError) as exc:
        print(f"Import failed: {exc}")
        return
    if not projects:
        print("No valid projects were imported (see warnings above).")
        return
    for project in projects:
        metrics = extract_key_metrics(project)
        print(
            f"  {metrics['name']}: price={metrics['avg_item_price']}, "
            f"traffic={metrics['daily_customers']}, conversion={metrics['conversion_rate']}, "
            f"fixed cost est.={metrics['monthly_fixed_cost_estimate']}"
        )
        save_project(project)
    state["project"] = projects[0]
    state["analysis"] = None
    print(f"Imported {len(projects)} project(s); the first one is now active and all were saved.")


EDITABLE_FIELDS = tuple(STRING_FIELDS[1:]) + tuple(NUMERIC_FIELDS) + ("categories",)


def _menu_edit(state: dict) -> None:
    project = _require_project(state)
    if project is None:
        return
    print("Editable fields: " + ", ".join(EDITABLE_FIELDS))
    field_name = _ask("Field to edit")
    if field_name not in EDITABLE_FIELDS:
        print("Unknown field.")
        return
    if field_name == "categories":
        try:
            project.categories = parse_categories(_ask("New category ratios", _format_categories(project.categories)))
        except ValueError as exc:
            print(f"  {exc}")
            return
    elif field_name in NUMERIC_FIELDS:
        bounds = NUMERIC_RANGES.get(field_name, (0.0, None))
        value = _ask_float(PROMPTS[field_name], getattr(project, field_name), minimum=bounds[0], maximum=bounds[1])
        setattr(project, field_name, value)
    else:
        setattr(project, field_name, _ask(PROMPTS[field_name], getattr(project, field_name)))
    state["analysis"] = None
    print_warnings_and_errors(project)


def _menu_analyze(state: dict) -> dict | None:
    project = _require_project(state)
    if project is None:
        return None
    if not print_warnings_and_errors(project):
        print("Fix the errors above before running the analysis.")
        return None
    subsidy = _ask_float("Platform subsidy rate", DEFAULT_SUBSIDY_RATE, minimum=0.0, maximum=0.99)
    elasticity = _ask_float("Price elasticity coefficient", DEFAULT_PRICE_ELASTICITY, minimum=0.0)
    category_influence = _ask_float("Category influence factor", DEFAULT_CATEGORY_INFLUENCE, minimum=0.0)

    prediction = predict_daily_orders(
        project,
        subsidy_rate=subsidy,
        price_elasticity=elasticity,
        category_influence=category_influence,
    )
    analysis = analyze_costs_and_profits(project, prediction)
    sensitivity = perform_sensitivity_analysis(project, analysis)
    merged = {**analysis, **sensitivity, "fluctuation_curves": prediction["fluctuation_curves"]}
    state["analysis"] = merged
    state["prediction"] = prediction
    print_kpis(prediction, analysis, sensitivity)
    return merged


def _menu_report(state: dict) -> None:
    project = _require_project(state)
    if project is None:
        return
    analysis = state.get("analysis")
    if analysis is None:
        analysis = _menu_analyze(state)
        if analysis is None:
            return
    path = generate_md_report(project, analysis)
    print(f"Report written to {path}")
    print(f"Charts directory: {EVALUATION_DIR}")


def _menu_list(_: dict) -> None:
    names = list_projects()
    if not names:
        print("No saved projects.")
    for name in names:
        print(f"  - {name}")


def main(argv=None) -> int:
    """Run the interactive menu loop. Returns the process exit code."""
    state: dict = {"project": None, "analysis": None, "prediction": None}
    handlers = {
        "1": _menu_create,
        "2": _menu_load,
        "3": _menu_save,
        "4": _menu_import,
        "5": _menu_edit,
        "6": _menu_analyze,
        "7": _menu_report,
        "8": _menu_list,
    }
    print(MENU)
    while True:
        try:
            choice = _ask("Select an option").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        if choice == "0":
            print("Goodbye.")
            return 0
        handler = handlers.get(choice)
        if handler is None:
            print("Invalid option.")
            continue
        try:
            handler(state)
        except (ValueError, KeyError, FileNotFoundError) as exc:
            print(f"Operation failed: {exc}")
