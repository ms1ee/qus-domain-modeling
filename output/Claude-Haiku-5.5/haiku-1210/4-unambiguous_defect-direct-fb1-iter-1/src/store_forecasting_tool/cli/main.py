"""Interactive command-line entry point.

Run from the task root with:
    python -m src.store_forecasting_tool.cli.main
"""

from __future__ import annotations

from ..analysis.cost_analyzer import (
    NEVER_PAYS_BACK_MONTHS,
    analyze_costs_and_profits,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import (
    DEFAULT_CATEGORY_INFLUENCE,
    DEFAULT_PRICE_ELASTICITY,
    DEFAULT_SUBSIDY_RATE,
    predict_daily_orders,
)
from ..cli.report_generator import generate_md_report
from ..core.csv_importer import import_project_from_csv
from ..core.project_models import (
    PROJECTS_DIR,
    TEMPLATE_CSV_PATH,
    Project,
    list_project_files,
    load_project,
    parse_categories,
    save_project,
    validate_project,
)

MENU = """
==== Satellite Store Business Planning & Forecasting ====
1. Create a new project (interactive)
2. Import project from CSV template (src/data/template.csv)
3. Load a project from src/data/projects/
4. Save current project
5. Adjust forecast settings (subsidy, elasticity, category influence)
6. Run forecast and cost / profit analysis
7. Export feasibility report (Markdown)
0. Exit
"""


def _ask(prompt: str, default: str | None = None) -> str:
    suffix = f" [{default}]" if default not in (None, "") else ""
    raw = input(f"{prompt}{suffix}: ").strip()
    if not raw and default is not None:
        return str(default)
    return raw


def _ask_float(prompt: str, low: float | None = None, high: float | None = None,
               default: float | None = None) -> float:
    while True:
        raw = _ask(prompt, None if default is None else f"{default}")
        try:
            value = float(raw)
        except ValueError:
            print("  Please enter a number.")
            continue
        if low is not None and value < low:
            print(f"  Value must be >= {low}.")
            continue
        if high is not None and value > high:
            print(f"  Value must be <= {high}.")
            continue
        return value


def _ask_categories() -> dict[str, float]:
    while True:
        text = _ask("Category ratios (e.g. staple:40%, main:35%, drink:25%)")
        try:
            categories = parse_categories(text)
        except ValueError as exc:
            print(f"  {exc}")
            continue
        if not categories:
            print("  At least one category is required.")
            continue
        return categories


def create_project_interactive() -> Project:
    """Prompt the user for every project input and return a Project."""
    print("\n-- Enter project parameters --")
    name = _ask("Project / store name")
    city = _ask("City")
    area = _ask("Region / area")
    circle = _ask("Business district type (e.g. core commercial, office, residential)", "other")
    longitude = _ask_float("Longitude", -180, 180)
    latitude = _ask_float("Latitude", -90, 90)
    categories = _ask_categories()
    avg_price = _ask_float("Average item price", 0.01)
    daily_customers = _ask_float("Daily customer exposure (people passing by)", 0)
    conversion = _ask_float("Conversion rate (0-1, e.g. 0.05)", 0.0001, 1.0)
    ingredient = _ask_float("Ingredient cost ratio (0-1)", 0, 1)
    packaging = _ask_float("Packaging cost ratio (0-1)", 0, 1)
    rent = _ask_float("Monthly rent", 0)
    labor = _ask_float("Monthly labor cost", 0)
    marketing = _ask_float("Monthly marketing cost", 0)
    commission = _ask_float("Commission rate (0-1)", 0, 1)
    platform_fee = _ask_float("Platform fee rate (0-1)", 0, 1)
    investment = _ask_float("Initial investment", 0)

    return Project(
        name=name or "unnamed_store",
        city=city,
        area=area,
        business_circle_type=circle,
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


def _show_warnings(project: Project) -> bool:
    """Run validation, print warnings and report whether hard errors exist."""
    try:
        warnings = validate_project(project)
    except ValueError as exc:
        print(f"Validation error: {exc}")
        return False
    if warnings:
        print("Consistency / benchmark prompts:")
        for w in warnings:
            print(f"  - {w}")
    else:
        print("Validation passed with no benchmark warnings.")
    return True


def _print_project_metrics(project: Project) -> None:
    print("\nKey metrics extracted:")
    print(f"  Name: {project.name} | City: {project.city} | Region: {project.area}")
    print(f"  Business district: {project.business_circle_type}")
    print(f"  Average item price: {project.avg_item_price:.2f}")
    print(f"  Daily exposure: {project.daily_customers:.0f} | Conversion rate: {project.conversion_rate:.3f}")
    print(f"  Initial investment: {project.initial_investment:.2f}")


def _run_analysis(project: Project, settings: dict) -> tuple[dict, dict]:
    prediction = predict_daily_orders(
        project,
        subsidy_rate=settings["subsidy_rate"],
        price_elasticity=settings["price_elasticity"],
        category_influence=settings["category_influence"],
    )
    results = analyze_costs_and_profits(project, prediction)
    sensitivity = perform_sensitivity_analysis(project, results)
    return prediction, {**results, **sensitivity}


def _print_results(prediction: dict, results: dict) -> None:
    print("\n==== Key Performance Indicators ====")
    print(f"  Average daily order volume : {results['predicted_daily_orders']:.1f}")
    print(f"  Customer unit price        : {results['avg_item_price']:.2f}")
    print(f"  Gross profit margin        : {results['gross_profit_margin'] * 100:.2f}%")
    print(f"  Monthly net profit         : {results['net_profit']:,.2f}")
    payback = results["payback_period_months"]
    payback_text = "never (within horizon)" if payback >= NEVER_PAYS_BACK_MONTHS else f"{payback:.1f} months"
    print(f"  Payback period             : {payback_text}")
    be = results["break_even_daily_orders"]
    be_text = "not reachable" if be >= NEVER_PAYS_BACK_MONTHS else f"{be:.1f} orders/day"
    print(f"  Break-even daily orders    : {be_text}")

    print("\n==== Order fluctuation curve (orders/day) ====")
    for label, value in prediction["fluctuation"]["daily_orders"].items():
        print(f"  {label}: {value:.1f}")
    for period, value in prediction["fluctuation"]["period_orders"].items():
        print(f"  {period.capitalize()} average: {value:.1f}")

    print("\n==== Sensitivity ranking (impact of +10% on monthly net profit) ====")
    for rank, (factor, impact) in enumerate(results["sensitivity_analysis"], start=1):
        print(f"  {rank}. {factor}: {impact:,.2f}")

    print("\n==== Suggestions ====")
    for suggestion in results["suggestions"]:
        print(f"  - {suggestion}")


def _choose_project_file() -> Project | None:
    files = list_project_files(PROJECTS_DIR)
    if not files:
        print(f"No project files found in {PROJECTS_DIR}")
        return None
    for idx, path in enumerate(files, start=1):
        print(f"  {idx}. {path.name}")
    choice = _ask_float("Select project number", 1, len(files))
    return load_project(files[int(choice) - 1])


def main() -> None:
    """Run the interactive command-line loop."""
    settings = {
        "subsidy_rate": DEFAULT_SUBSIDY_RATE,
        "price_elasticity": DEFAULT_PRICE_ELASTICITY,
        "category_influence": DEFAULT_CATEGORY_INFLUENCE,
    }
    project: Project | None = None
    results: dict | None = None
    prediction: dict | None = None

    while True:
        print(MENU)
        try:
            choice = _ask("Select an option", "0")
        except (EOFError, KeyboardInterrupt):
            print("\nExiting.")
            break

        try:
            if choice == "1":
                project = create_project_interactive()
                if _show_warnings(project):
                    print(f"Project '{project.name}' created.")
                results = prediction = None
            elif choice == "2":
                try:
                    project = import_project_from_csv(TEMPLATE_CSV_PATH, row_index=0)
                except (FileNotFoundError, ValueError) as exc:
                    print(f"Import failed: {exc}")
                    continue
                _print_project_metrics(project)
                _show_warnings(project)
                results = prediction = None
            elif choice == "3":
                loaded = _choose_project_file()
                if loaded is not None:
                    project = loaded
                    print(f"Loaded project '{project.name}'.")
                    _show_warnings(project)
                    results = prediction = None
            elif choice == "4":
                if project is None:
                    print("No project to save.")
                else:
                    path = save_project(project)
                    print(f"Project saved to {path}")
            elif choice == "5":
                settings["subsidy_rate"] = _ask_float("Platform subsidy rate (0-0.99)", 0.0, 0.99,
                                                      settings["subsidy_rate"])
                settings["price_elasticity"] = _ask_float("Price elasticity coefficient", 0.0, 10.0,
                                                          settings["price_elasticity"])
                settings["category_influence"] = _ask_float("Category influence factor", 0.0, 10.0,
                                                            settings["category_influence"])
                print("Settings updated.")
                results = prediction = None
            elif choice == "6":
                if project is None:
                    print("Create, import or load a project first.")
                else:
                    prediction, results = _run_analysis(project, settings)
                    _print_results(prediction, results)
            elif choice == "7":
                if project is None:
                    print("Create, import or load a project first.")
                else:
                    if results is None:
                        prediction, results = _run_analysis(project, settings)
                    path = generate_md_report(project, results)
                    print(f"Feasibility report written to: {path}")
            elif choice == "0":
                print("Goodbye.")
                break
            else:
                print("Unknown option, please try again.")
        except (EOFError, KeyboardInterrupt):
            print("\nExiting.")
            break
        except (ValueError, KeyError, FileNotFoundError) as exc:
            print(f"Error: {exc}")


if __name__ == "__main__":
    main()
