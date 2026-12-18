"""Interactive command-line interface for the store planning tool."""

from __future__ import annotations

from typing import Any, Callable

from ..analysis.cost_analyzer import (
    PAYBACK_NOT_REACHED,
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
from ..core.paths import PROJECTS_DIR, TEMPLATE_CSV_PATH
from ..core.project_models import NUMERIC_FIELDS, PROJECT_FIELDS, Project
from ..core.project_storage import list_project_files, load_project, save_project
from ..core.validation import FIELD_RANGES, validate_project
from .report_generator import generate_md_report

FIELD_PROMPTS: dict[str, str] = {
    "longitude": "Longitude",
    "latitude": "Latitude",
    "avg_item_price": "Average item price (customer unit price)",
    "daily_customers": "Daily passing customers around the store",
    "conversion_rate": "In-store conversion rate (0.01-1.0)",
    "ingredient_cost_ratio": "Ingredient cost ratio of revenue (e.g. 0.33)",
    "packaging_cost_ratio": "Packaging cost ratio of revenue (e.g. 0.05)",
    "monthly_rent": "Monthly rent",
    "monthly_labor_cost": "Monthly labor cost",
    "monthly_marketing_cost": "Monthly marketing cost",
    "commission_rate": "Commission rate (e.g. 0.05)",
    "platform_fee_rate": "Platform fee rate (e.g. 0.08)",
    "initial_investment": "Initial investment",
}

TEXT_PROMPTS: dict[str, str] = {
    "name": "Project name",
    "city": "City",
    "area": "Region (area)",
    "business_circle_type": "Business district type (e.g. commercial, office, university)",
}


def _ask(prompt: str, default: str | None = None) -> str:
    suffix = f" [{default}]" if default not in (None, "") else ""
    raw = input(f"{prompt}{suffix}: ").strip()
    if raw == "" and default is not None:
        return default
    return raw


def _ask_float(prompt: str, default: float | None = None) -> float:
    field_range = None
    while True:
        raw = _ask(prompt, None if default is None else f"{default:g}")
        try:
            value = float(raw)
        except ValueError:
            print("  Please enter a number.")
            continue
        if field_range is None:
            field_range = True
        return value


def _ask_ranged(field: str, default: float | None = None) -> float:
    low, high = FIELD_RANGES[field]
    prompt = f"{FIELD_PROMPTS[field]} [{low:g} to {high:g}]"
    while True:
        value = _ask_float(prompt, default)
        if low <= value <= high:
            return value
        print(f"  Value must be between {low:g} and {high:g}.")


def _ask_categories(default: dict[str, float] | None = None) -> dict[str, float]:
    default_text = ",".join(f"{k}:{v:g}" for k, v in default.items()) if default else None
    while True:
        raw = _ask(
            "Category proportions as name:ratio, comma-separated (e.g. main:0.6,side:0.2,drink:0.2)",
            default_text,
        )
        try:
            categories: dict[str, float] = {}
            for part in raw.split(","):
                if not part.strip():
                    continue
                name, value = part.split(":", 1)
                ratio = float(value)
                if ratio > 1.0:
                    ratio /= 100.0
                if not 0.0 <= ratio <= 1.0:
                    raise ValueError(f"ratio for '{name.strip()}' must be between 0 and 1")
                categories[name.strip()] = ratio
            if not categories:
                raise ValueError("at least one category is required")
            total = sum(categories.values())
            if abs(total - 1.0) > 0.01:
                print(f"  Note: proportions sum to {total:.2f}; expected 1.00.")
            return categories
        except ValueError as exc:
            print(f"  Invalid input: {exc}")


def _print_messages(errors: list[str], warnings: list[str]) -> None:
    for message in errors:
        print(f"  [ERROR] {message}")
    for message in warnings:
        print(f"  [WARNING] {message}")


def _require_project(state: dict[str, Any]) -> Project:
    project = state["project"]
    if project is None:
        raise ValueError("no project loaded; create, load or import a project first")
    return project


def _run_analysis(project: Project, settings: dict[str, float]) -> dict[str, Any]:
    prediction = predict_daily_orders(
        project,
        subsidy_rate=settings["subsidy_rate"],
        category_influence=settings["category_influence"],
        price_elasticity=settings["price_elasticity"],
    )
    results = analyze_costs_and_profits(project, prediction)
    sensitivity = perform_sensitivity_analysis(project, results)
    return {**results, **sensitivity}


def _print_results(project: Project, results: dict[str, Any]) -> None:
    payback = results["payback_period_months"]
    payback_text = (
        "not reached under current assumptions"
        if payback == PAYBACK_NOT_REACHED
        else f"{payback:.1f} months"
    )
    print(f"\n=== Results for '{project.name}' ===")
    print(f"Average daily orders : {results['predicted_daily_orders']:.1f}")
    print(f"Customer unit price  : {results['avg_item_price']:.2f}")
    print(f"Gross profit margin  : {results['gross_profit_margin']:.2%}")
    print(f"Net profit (monthly) : {results['net_profit']:,.2f}")
    print(f"Payback period       : {payback_text}")
    be = results["break_even_daily_orders"]
    print(
        "Break-even orders/day: "
        + ("not reachable" if be < 0 else f"{be:.1f}")
    )
    print("\nSensitivity ranking (monthly net profit swing for +/-10%):")
    for rank, (factor, value) in enumerate(results["sensitivity_analysis"], start=1):
        print(f"  {rank}. {factor:<24} {value:,.2f}")
    print("\nOptimization suggestions:")
    for number, suggestion in enumerate(results["suggestions"], start=1):
        print(f"  {number}. {suggestion}")


def _create_project() -> Project | None:
    print("\n--- Create a new project ---")
    values: dict[str, Any] = {}
    for field in ("name", "city", "area"):
        values[field] = _ask(TEXT_PROMPTS[field])
        if not values[field]:
            print("  This field is required.")
            return None
    values["business_circle_type"] = _ask(TEXT_PROMPTS["business_circle_type"], "commercial")
    values["longitude"] = _ask_ranged("longitude")
    values["latitude"] = _ask_ranged("latitude")
    values["categories"] = _ask_categories()
    for field in NUMERIC_FIELDS:
        if field in ("longitude", "latitude"):
            continue
        values[field] = _ask_ranged(field)
    return Project(**values)


def handle_create(state: dict[str, Any]) -> None:
    project = _create_project()
    if project is None:
        return
    errors, warnings = validate_project(project)
    _print_messages(errors, warnings)
    if errors:
        print("Project not created. Please correct the errors and try again.")
        return
    state["project"] = project
    print(f"Project '{project.name}' created (not yet saved).")


def handle_load(state: dict[str, Any]) -> None:
    files = list_project_files()
    if files:
        print(f"Available projects in {PROJECTS_DIR}:")
        for index, path in enumerate(files, start=1):
            print(f"  {index}. {path.name}")
    else:
        print(f"No project files found in {PROJECTS_DIR}.")
    choice = _ask("Enter a number, project name or file path")
    if not choice:
        return
    target: str = choice
    if choice.isdigit() and files and 1 <= int(choice) <= len(files):
        target = str(files[int(choice) - 1])
    project = load_project(target)
    errors, warnings = validate_project(project)
    _print_messages(errors, warnings)
    state["project"] = project
    print(f"Loaded project '{project.name}'.")


def handle_save(state: dict[str, Any]) -> None:
    project = _require_project(state)
    errors, warnings = validate_project(project)
    _print_messages(errors, warnings)
    if errors:
        print("Project has errors and was not saved.")
        return
    path = save_project(project)
    print(f"Saved to {path}")


def handle_edit(state: dict[str, Any]) -> None:
    project = _require_project(state)
    editable = list(PROJECT_FIELDS[1:])
    print("\nEditable parameters:")
    for index, field in enumerate(editable, start=1):
        print(f"  {index:>2}. {field} = {getattr(project, field)}")
    choice = _ask("Enter the parameter number to edit")
    if not choice.isdigit() or not 1 <= int(choice) <= len(editable):
        print("Invalid choice.")
        return
    field = editable[int(choice) - 1]
    if field == "categories":
        new_value: Any = _ask_categories(project.categories)
    elif field in FIELD_RANGES:
        new_value = _ask_ranged(field, float(getattr(project, field)))
    else:
        new_value = _ask(TEXT_PROMPTS.get(field, field), str(getattr(project, field)))
    candidate = project.copy_with(**{field: new_value})
    errors, warnings = validate_project(candidate)
    _print_messages(errors, warnings)
    if errors:
        print("Change rejected.")
        return
    state["project"] = candidate
    print("Parameter updated.")


def handle_settings(state: dict[str, Any]) -> None:
    settings = state["settings"]
    print("\nForecast settings (press Enter to keep current value):")
    settings["subsidy_rate"] = _ask_bounded(
        "Platform subsidy rate (0-0.5)", settings["subsidy_rate"], 0.0, 0.5
    )
    settings["price_elasticity"] = _ask_bounded(
        "Price elasticity coefficient (0-5)", settings["price_elasticity"], 0.0, 5.0
    )
    settings["category_influence"] = _ask_bounded(
        "Category influence factor (0.5-1.5)", settings["category_influence"], 0.5, 1.5
    )
    print("Settings updated.")


def _ask_bounded(prompt: str, default: float, low: float, high: float) -> float:
    while True:
        value = _ask_float(prompt, default)
        if low <= value <= high:
            return value
        print(f"  Value must be between {low:g} and {high:g}.")


def handle_analyze(state: dict[str, Any]) -> None:
    project = _require_project(state)
    results = _run_analysis(project, state["settings"])
    state["results"] = results
    _print_results(project, results)


def handle_import(state: dict[str, Any]) -> None:
    path = _ask("CSV file path", str(TEMPLATE_CSV_PATH))
    projects, messages = import_projects_from_csv(path)
    for message in messages:
        print(f"  [SKIPPED] {message}")
    print(f"Imported {len(projects)} valid project(s).")
    for project in projects:
        results = _run_analysis(project, state["settings"])
        print(
            f"  - {project.name}: orders/day={results['predicted_daily_orders']:.1f}, "
            f"unit price={results['avg_item_price']:.2f}, "
            f"gross margin={results['gross_profit_margin']:.2%}, "
            f"net profit={results['net_profit']:,.2f}"
        )
    if not projects:
        return
    if _ask("Save all imported projects to src/data/projects? (y/n)", "y").lower().startswith("y"):
        for project in projects:
            save_project(project)
        print(f"Saved {len(projects)} project(s).")
    state["project"] = projects[0]
    print(f"Current project set to '{projects[0].name}'.")


def handle_export(state: dict[str, Any]) -> None:
    project = _require_project(state)
    results = _run_analysis(project, state["settings"])
    path = generate_md_report(project, results)
    print(f"Feasibility report written to {path}")


def _print_menu(state: dict[str, Any]) -> None:
    project = state["project"]
    current = project.name if project else "(none)"
    print(f"\n==== Satellite Store Planning Tool | current project: {current} ====")
    print(" 1. Create new project")
    print(" 2. Load project")
    print(" 3. Save current project")
    print(" 4. Edit project parameters")
    print(" 5. Forecast settings (subsidy, elasticity, category influence)")
    print(" 6. Run analysis and show KPIs")
    print(" 7. Import projects from CSV (bulk)")
    print(" 8. Export feasibility report (Markdown)")
    print(" 0. Exit")


HANDLERS: dict[str, Callable[[dict[str, Any]], None]] = {
    "1": handle_create,
    "2": handle_load,
    "3": handle_save,
    "4": handle_edit,
    "5": handle_settings,
    "6": handle_analyze,
    "7": handle_import,
    "8": handle_export,
}


def main(argv: list[str] | None = None) -> int:
    """Run the interactive menu loop. Returns the process exit code."""
    state: dict[str, Any] = {
        "project": None,
        "results": None,
        "settings": {
            "subsidy_rate": DEFAULT_SUBSIDY_RATE,
            "price_elasticity": DEFAULT_PRICE_ELASTICITY,
            "category_influence": DEFAULT_CATEGORY_INFLUENCE,
        },
    }
    while True:
        try:
            _print_menu(state)
            choice = _ask("Select an option")
            if choice == "0":
                print("Goodbye.")
                return 0
            handler = HANDLERS.get(choice)
            if handler is None:
                print("Unknown option.")
                continue
            handler(state)
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        except (ValueError, KeyError, FileNotFoundError, OSError) as exc:
            print(f"Error: {exc}")


if __name__ == "__main__":
    raise SystemExit(main())
