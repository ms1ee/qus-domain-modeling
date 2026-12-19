"""Interactive command-line interface."""

from __future__ import annotations

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.benchmarks import find_benchmark
from ..core.data_import import TEMPLATE_PATH, import_projects_from_csv
from ..core.project_models import (
    DEFAULT_CATEGORY_INFLUENCE_FACTOR,
    DEFAULT_PRICE_ELASTICITY,
    DEFAULT_SUBSIDY_RATE,
    PROJECTS_DIR,
    Project,
    list_project_files,
    load_project,
    save_project,
)
from ..core.validation import RULE_BY_NAME
from .report_generator import EVALUATION_DIR, generate_md_report

MENU = """
==== Satellite Store Business Planning and Forecasting ====
1. Create a new project
2. Load a project (JSON)
3. Save current project (JSON)
4. Import projects from CSV
5. Adjust forecast parameters
6. Run forecast and cost analysis
7. Export feasibility report (Markdown)
8. Show project summary
0. Exit
"""


def _input(prompt: str) -> str:
    return input(prompt).strip()


def _ask_text(label: str, default: str | None = None) -> str:
    while True:
        suffix = f" [{default}]" if default else ""
        raw = _input(f"{label}{suffix}: ")
        if raw:
            return raw
        if default:
            return default
        print("A value is required.")


def _ask_number(label: str, rule_name: str, default: float | None = None) -> float:
    rule = RULE_BY_NAME.get(rule_name)
    benchmark = find_benchmark(rule_name)
    if rule and rule.consistency_prompt:
        print(f"  Hint: {rule.consistency_prompt}")
    if benchmark:
        print(f"  Industry benchmark: {benchmark.industry_value} ({benchmark.description})")
    while True:
        suffix = f" [default {default}]" if default is not None else ""
        raw = _input(f"{label}{suffix}: ")
        if raw == "" and default is not None:
            return float(default)
        try:
            value = float(raw)
        except ValueError:
            print("Please enter a number.")
            continue
        if rule and not rule.min_value <= value <= rule.max_value:
            print(f"Value must be within [{rule.min_value}, {rule.max_value}].")
            continue
        return value


def _ask_categories() -> dict[str, float]:
    print("Enter category proportions as name:ratio pairs, e.g. Drinks:0.2,Main meals:0.6,Desserts:0.2")
    while True:
        raw = _input("Categories: ")
        categories: dict[str, float] = {}
        try:
            for part in filter(None, (p.strip() for p in raw.split(","))):
                name, ratio = part.split(":", 1)
                categories[name.strip()] = float(ratio)
        except ValueError:
            print("Invalid format. Use name:ratio pairs separated by commas.")
            continue
        if not categories:
            print("At least one category is required.")
            continue
        if any(not 0.0 <= r <= 1.0 for r in categories.values()):
            print("Each proportion must be between 0 and 1.")
            continue
        total = sum(categories.values())
        if abs(total - 1.0) > 0.01:
            print(f"Proportions sum to {total:.2f}; they must sum to 1.00.")
            continue
        return categories


def create_project_interactive() -> Project | None:
    """Collect project inputs in the fixed parameter entry order."""
    print("\n-- New project (parameters are entered in a fixed order) --")
    name = _ask_text("Store name")
    city = _ask_text("City")
    area = _ask_text("Area (region)")
    business_circle_type = _ask_text("Business circle type (e.g. commercial street, office, campus)")
    longitude = _ask_number("Longitude", "longitude")
    latitude = _ask_number("Latitude", "latitude")
    categories = _ask_categories()
    avg_item_price = _ask_number("Average item price", "avg_item_price")
    daily_customers = _ask_number("Daily customers (traffic)", "daily_customers")
    conversion_rate = _ask_number("In-store conversion rate (0-1)", "conversion_rate")
    ingredient_cost_ratio = _ask_number("Ingredient cost ratio (0-1)", "ingredient_cost_ratio")
    packaging_cost_ratio = _ask_number("Packaging cost ratio (0-1)", "packaging_cost_ratio")
    monthly_rent = _ask_number("Monthly rent", "monthly_rent")
    monthly_labor_cost = _ask_number("Monthly labor cost", "monthly_labor_cost")
    monthly_marketing_cost = _ask_number("Monthly marketing cost", "monthly_marketing_cost")
    commission_rate = _ask_number("Commission rate (0-1)", "commission_rate")
    platform_fee_rate = _ask_number("Platform fee rate (0-1)", "platform_fee_rate")
    initial_investment = _ask_number("Initial investment", "initial_investment")

    project = Project(
        name=name,
        city=city,
        area=area,
        business_circle_type=business_circle_type,
        longitude=longitude,
        latitude=latitude,
        categories=categories,
        avg_item_price=avg_item_price,
        daily_customers=daily_customers,
        conversion_rate=conversion_rate,
        ingredient_cost_ratio=ingredient_cost_ratio,
        packaging_cost_ratio=packaging_cost_ratio,
        monthly_rent=monthly_rent,
        monthly_labor_cost=monthly_labor_cost,
        monthly_marketing_cost=monthly_marketing_cost,
        commission_rate=commission_rate,
        platform_fee_rate=platform_fee_rate,
        initial_investment=initial_investment,
        subsidy_rate=DEFAULT_SUBSIDY_RATE,
        price_elasticity=DEFAULT_PRICE_ELASTICITY,
        category_influence_factor=DEFAULT_CATEGORY_INFLUENCE_FACTOR,
    )
    report = project.validate()
    for message in report["warnings"]:
        print(f"Warning: {message}")
    if report["errors"]:
        for message in report["errors"]:
            print(f"Error: {message}")
        print("The project was not created; please re-enter the parameters.")
        return None
    print(f"Project '{project.name}' created.")
    return project


def load_project_interactive() -> Project | None:
    files = list_project_files()
    if not files:
        print(f"No project files found in {PROJECTS_DIR}.")
        return None
    for index, path in enumerate(files, start=1):
        print(f"{index}. {path.name}")
    raw = _input("Select a project number: ")
    try:
        path = files[int(raw) - 1]
    except (ValueError, IndexError):
        print("Invalid selection.")
        return None
    project = load_project(path)
    print(f"Loaded '{project.name}' from {path}.")
    return project


def save_current(project: Project | None) -> None:
    if project is None:
        print("No project to save.")
        return
    path = save_project(project)
    print(f"Saved to {path}.")


def import_csv_interactive() -> Project | None:
    raw = _input(f"CSV path [{TEMPLATE_PATH}]: ")
    path = raw or str(TEMPLATE_PATH)
    try:
        projects = import_projects_from_csv(path)
    except (FileNotFoundError, ValueError) as exc:
        print(f"Import failed: {exc}")
        return None
    if not projects:
        print("No valid projects were found in the CSV file.")
        return None
    for project in projects:
        saved = save_project(project)
        print(f"Imported '{project.name}' -> {saved}")
    print(f"{len(projects)} project(s) imported.")
    return projects[0]


def adjust_parameters(project: Project) -> None:
    print("\n-- Adjust forecast parameters (press Enter to keep the current value) --")
    project.subsidy_rate = _ask_number("Platform subsidy rate", "subsidy_rate", project.subsidy_rate)
    project.price_elasticity = _ask_number("Price elasticity coefficient", "price_elasticity",
                                           project.price_elasticity)
    project.category_influence_factor = _ask_number("Category influence factor",
                                                    "category_influence_factor",
                                                    project.category_influence_factor)
    if _input("Update category proportions? (y/N): ").lower() == "y":
        print("Enter category proportions as name:ratio pairs, e.g. Drinks:0.2,Main meals:0.8")
        project.categories = _ask_categories()
    report = project.validate()
    for message in report["warnings"]:
        print(f"Warning: {message}")
    for message in report["errors"]:
        print(f"Error: {message}")


def run_analysis(project: Project) -> dict:
    prediction = predict_daily_orders(project)
    results = analyze_costs_and_profits(project, prediction)
    results.update(perform_sensitivity_analysis(project, results))
    results["_prediction"] = prediction

    print("\n-- Key performance indicators --")
    print(f"Average daily orders:      {prediction['average_daily_orders']:.1f}")
    print(f"Customer unit price:       {results['avg_item_price']:.2f}")
    print(f"Gross profit margin:       {results['gross_profit_margin']:.2%}")
    print(f"Net profit (monthly):      {results['net_profit']:,.2f}")
    payback = results["payback_period_months"]
    payback_text = f"{payback:.1f} months" if payback != float("inf") else "Not paid back"
    print(f"Payback period:            {payback_text}")
    be = results["break_even_daily_orders"]
    be_text = f"{be:.1f} orders/day" if be != float("inf") else "Not reachable"
    print(f"Break-even volume:         {be_text}")

    print("\n-- Sensitivity ranking (impact on net profit per 10% change) --")
    ranked = sorted(results["sensitivity_analysis"], key=lambda item: item[1], reverse=True)
    for rank, (name, value) in enumerate(ranked, start=1):
        print(f"{rank:>2}. {name:<26} {value:.2%}")

    print("\n-- Improvement suggestions --")
    for index, text in enumerate(results["suggestions"], start=1):
        print(f"{index}. {text}")
    return results


def export_report(project: Project) -> None:
    prediction = predict_daily_orders(project)
    results = analyze_costs_and_profits(project, prediction)
    path = generate_md_report(project, results)
    print(f"Report written to {path}")
    print(f"Break-even chart written to {EVALUATION_DIR / (project.name + '_break_even_chart.png')}")


def show_summary(project: Project) -> None:
    print(f"\nProject: {project.name}")
    print(f"City: {project.city} | Area: {project.area} | Circle: {project.business_circle_type}")
    print(f"Location: ({project.longitude}, {project.latitude})")
    print("Categories: " + ", ".join(f"{k}={v:.0%}" for k, v in project.categories.items()))
    print(f"Subsidy rate: {project.subsidy_rate:.2%} | Elasticity: {project.price_elasticity} | "
          f"Category influence: {project.category_influence_factor}")


def _need(project: Project | None) -> bool:
    if project is None:
        print("Create, load or import a project first.")
        return False
    return True


def main(argv: list[str] | None = None) -> int:
    project: Project | None = None
    while True:
        print(MENU)
        try:
            choice = _input("Select an option: ")
            if choice == "1":
                created = create_project_interactive()
                project = created or project
            elif choice == "2":
                loaded = load_project_interactive()
                project = loaded or project
            elif choice == "3":
                save_current(project)
            elif choice == "4":
                imported = import_csv_interactive()
                project = imported or project
            elif choice == "5":
                if _need(project):
                    adjust_parameters(project)
            elif choice == "6":
                if _need(project):
                    run_analysis(project)
            elif choice == "7":
                if _need(project):
                    export_report(project)
            elif choice == "8":
                if _need(project):
                    show_summary(project)
            elif choice == "0":
                print("Goodbye.")
                return 0
            else:
                print("Unknown option.")
        except (EOFError, KeyboardInterrupt):
            print()
            return 0


if __name__ == "__main__":
    raise SystemExit(main())
