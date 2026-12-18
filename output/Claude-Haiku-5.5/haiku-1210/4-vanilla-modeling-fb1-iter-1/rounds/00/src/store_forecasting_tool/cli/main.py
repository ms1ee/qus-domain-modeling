"""Interactive command-line interface for the store planning and forecasting tool."""
from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Optional

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..config import DEFAULT_CATEGORY_INFLUENCE, DEFAULT_PRICE_ELASTICITY, DEFAULT_SUBSIDY_RATE, TEMPLATE_PATH
from ..core.csv_importer import extract_key_metrics, import_projects_from_csv
from ..core.project_models import CostTier, Project, list_project_files
from ..core.validation import check_value, compare_with_benchmarks, validate_project
from .report_generator import EVALUATION_DIR, generate_md_report

MENU = """
==== Satellite Store Business Planning and Forecasting ====
1. Create a new project
2. Load a project
3. Save the current project
4. Import projects from CSV
5. Adjust key variables (subsidy, elasticity, category factor, category mix)
6. Run analysis and show KPIs
7. Export feasibility report (Markdown)
8. List saved projects
0. Exit
"""

NUMBER_PROMPTS = (
    ("longitude", "Longitude", 121.47),
    ("latitude", "Latitude", 31.23),
    ("avg_item_price", "Average item price", 30.0),
    ("daily_customers", "Daily passing customers in catchment", 400.0),
    ("conversion_rate", "In-store conversion rate (0-1)", 0.35),
    ("ingredient_cost_ratio", "Ingredient cost ratio (0-1 of revenue)", 0.30),
    ("packaging_cost_ratio", "Packaging cost ratio (0-1 of revenue)", 0.05),
    ("monthly_rent", "Monthly rent", 15000.0),
    ("monthly_labor_cost", "Monthly core labour cost", 20000.0),
    ("monthly_marketing_cost", "Monthly marketing cost", 3000.0),
    ("commission_rate", "Commission rate (0-1 of revenue)", 0.0),
    ("platform_fee_rate", "Platform fee rate (0-1 of revenue)", 0.18),
    ("initial_investment", "Initial investment", 300000.0),
)


def prompt(label: str, default: Optional[str] = None) -> str:
    suffix = f" [{default}]" if default not in (None, "") else ""
    answer = input(f"{label}{suffix}: ").strip()
    if answer == "" and default is not None:
        return str(default)
    return answer


def prompt_text(label: str, default: str = "", required: bool = False, forbid_slash: bool = False) -> str:
    while True:
        value = prompt(label, default if default else None)
        if required and not value:
            print("This field is required.")
            continue
        if forbid_slash and any(ch in value for ch in "/\\"):
            print("Slashes are not allowed in this field.")
            continue
        return value


def prompt_number(label: str, default: float, parameter: Optional[str] = None) -> float:
    while True:
        raw = prompt(label, f"{default:g}")
        try:
            value = float(raw)
        except ValueError:
            print("Please enter a number.")
            continue
        if parameter:
            error = check_value(parameter, value)
            if error:
                print(error)
                continue
        return value


def parse_categories(text: str) -> dict[str, float]:
    result: dict[str, float] = {}
    for part in text.split(","):
        part = part.strip()
        if not part:
            continue
        if ":" not in part:
            raise ValueError(f"Bad category entry '{part}', use Name:ratio")
        name, ratio = part.rsplit(":", 1)
        result[name.strip()] = float(ratio)
    if not result:
        raise ValueError("At least one category is required.")
    return result


def parse_tiers(text: str) -> list[CostTier]:
    tiers: list[CostTier] = []
    for part in text.split(","):
        part = part.strip()
        if not part:
            continue
        if ":" not in part:
            raise ValueError(f"Bad tier entry '{part}', use threshold:discount")
        threshold, discount = part.split(":", 1)
        tiers.append(CostTier(float(threshold), float(discount)))
    return tiers


def prompt_categories(default: str = "Main meal:0.5,Beverage:0.2,Snack:0.3") -> dict[str, float]:
    while True:
        try:
            return parse_categories(prompt("Category mix (Name:ratio, comma-separated)", default))
        except ValueError as exc:
            print(f"Invalid input: {exc}")


def prompt_tiers(label: str) -> list[CostTier]:
    while True:
        try:
            return parse_tiers(prompt(f"{label} (threshold:discount, optional)", ""))
        except ValueError as exc:
            print(f"Invalid input: {exc}")


def create_project_interactive() -> Project:
    print("\n-- Geographic details --")
    name = prompt_text("Store name", required=True, forbid_slash=True)
    city = prompt_text("City", required=True)
    area = prompt_text("Region / area", required=True)
    business_circle_type = prompt_text(
        "Business district type (commercial core / business district / office / university / "
        "tourist / residential / community / transport hub)",
        "commercial core",
    )

    print("\n-- Operating and cost parameters --")
    values: dict[str, float] = {}
    for parameter, label, default in NUMBER_PROMPTS:
        values[parameter] = prompt_number(label, default, parameter)

    print("\n-- Category composition --")
    categories = prompt_categories()

    print("\n-- Optional tiered cost structures --")
    ingredient_tiers = prompt_tiers("Ingredient discount tiers by daily orders")
    platform_tiers = prompt_tiers("Platform fee subsidy tiers by daily orders")

    project = Project(
        name=name,
        city=city,
        area=area,
        business_circle_type=business_circle_type,
        categories=categories,
        ingredient_cost_tiers=ingredient_tiers,
        platform_fee_tiers=platform_tiers,
        subsidy_rate=DEFAULT_SUBSIDY_RATE,
        price_elasticity=DEFAULT_PRICE_ELASTICITY,
        category_influence_factor=DEFAULT_CATEGORY_INFLUENCE,
        **values,
    )
    show_validation(project)
    return project


def show_validation(project: Project) -> None:
    issues = validate_project(project)
    if issues:
        print("Validation prompts:")
        for issue in issues:
            print(f"  - {issue}")
    else:
        print("Input validation passed.")


def load_project_interactive() -> Optional[Project]:
    files = list_project_files()
    if not files:
        print(f"No saved projects found in {files and files[0].parent or 'src/data/projects'}.")
        return None
    for index, path in enumerate(files, start=1):
        print(f"  {index}. {path.name}")
    choice = prompt("Select a project number or enter a file path", "")
    if not choice:
        return None
    path = files[int(choice) - 1] if choice.isdigit() else Path(choice)
    project = Project.load(path)
    print(f"Loaded project '{project.name}'.")
    return project


def import_csv_flow() -> list[Project]:
    path = prompt("CSV file path", str(TEMPLATE_PATH))
    projects = import_projects_from_csv(path)
    print(f"Imported {len(projects)} project(s):")
    print(extract_key_metrics(projects).to_string(index=False))
    for project in projects:
        for issue in validate_project(project):
            print(f"  [{project.name}] {issue}")
        saved = project.save()
        print(f"  Saved '{project.name}' to {saved}")
    return projects


def run_analysis(project: Project) -> dict:
    prediction = predict_daily_orders(project)
    results = analyze_costs_and_profits(project, prediction)
    results.update(perform_sensitivity_analysis(project, results))
    return results


def print_kpis(project: Project, results: dict) -> None:
    print("\n==== Key Performance Indicators ====")
    print(f"Average daily orders : {results['predicted_daily_orders']:.1f} orders/day")
    print(f"Customer unit price  : {results['avg_item_price']:.2f}")
    print(f"Gross profit margin  : {results['gross_profit_margin']:.1%}")
    print(f"Net profit (monthly) : {results['net_profit']:,.2f}")
    payback = results["payback_period_months"]
    payback_text = "never pays back" if payback >= 9999.0 else f"{payback:.1f} months"
    print(f"Payback period       : {payback_text}")
    be = results["break_even_daily_orders"]
    be_text = "not reachable" if be >= 9999.0 else f"{be:.1f} orders/day"
    print(f"Break-even volume    : {be_text}")
    print(f"Safety margin        : {results['safety_margin']:.1%}")

    print("\n-- Sensitivity ranking (impact on monthly net profit) --")
    for rank, (name, impact) in enumerate(results.get("sensitivity_analysis", []), start=1):
        print(f"  {rank}. {name}: {impact:,.2f}")

    print("\n-- Improvement suggestions --")
    for index, suggestion in enumerate(results.get("suggestions", []), start=1):
        print(f"  {index}. {suggestion}")

    print("\n-- Benchmark comparison --")
    metrics = {
        "gross_profit_margin": results["gross_profit_margin"],
        "net_profit_margin": results["net_profit_margin"],
        "payback_period_months": min(results["payback_period_months"], 9999.0),
        "rent_ratio": results["rent_ratio"],
        "labor_ratio": results["labor_ratio"],
        "ingredient_cost_ratio": project.ingredient_cost_ratio,
        "conversion_rate": results["in_store_conversion_rate"],
        "avg_item_price": results["avg_item_price"],
    }
    for message in compare_with_benchmarks(metrics):
        print(f"  - {message}")


def adjust_variables(project: Project) -> Project:
    while True:
        print("\n-- Adjust key variables --")
        print(f"  1. Platform subsidy rate (current {project.subsidy_rate:.3f})")
        print(f"  2. Price elasticity coefficient (current {project.price_elasticity:.2f})")
        print(f"  3. Category influence factor (current {project.category_influence_factor:.2f})")
        print(f"  4. Category mix (current {', '.join(f'{k}:{v:g}' for k, v in project.categories.items())})")
        print("  0. Back")
        choice = prompt("Select", "0")
        if choice == "1":
            value = prompt_number("Platform subsidy rate (0-0.5)", project.subsidy_rate, "subsidy_rate")
            project = replace(project, subsidy_rate=value)
        elif choice == "2":
            value = prompt_number("Price elasticity coefficient (0-5)", project.price_elasticity, "price_elasticity")
            project = replace(project, price_elasticity=value)
        elif choice == "3":
            value = prompt_number("Category influence factor (0.1-3)", project.category_influence_factor,
                                  "category_influence_factor")
            project = replace(project, category_influence_factor=value)
        elif choice == "4":
            project = replace(project, categories=prompt_categories(
                ", ".join(f"{k}:{v:g}" for k, v in project.categories.items())))
        elif choice == "0":
            return project
        else:
            print("Unknown option.")


def list_projects() -> None:
    files = list_project_files()
    if not files:
        print("No saved projects.")
    for path in files:
        print(f"  - {path.name}")


def main() -> None:
    current: Optional[Project] = None
    results: Optional[dict] = None
    while True:
        print(MENU)
        if current is not None:
            print(f"Current project: {current.name}")
        choice = input("Select an option: ").strip()
        try:
            if choice == "1":
                current = create_project_interactive()
                results = None
            elif choice == "2":
                loaded = load_project_interactive()
                if loaded is not None:
                    current, results = loaded, None
            elif choice == "3":
                if current is None:
                    print("No project to save.")
                else:
                    print(f"Saved to {current.save()}")
            elif choice == "4":
                projects = import_csv_flow()
                if projects:
                    current, results = projects[0], None
            elif choice == "5":
                if current is None:
                    print("Create or load a project first.")
                else:
                    current = adjust_variables(current)
                    results = None
            elif choice == "6":
                if current is None:
                    print("Create or load a project first.")
                else:
                    results = run_analysis(current)
                    print_kpis(current, results)
            elif choice == "7":
                if current is None:
                    print("Create or load a project first.")
                else:
                    if results is None:
                        results = run_analysis(current)
                    path = generate_md_report(current, results)
                    print(f"Feasibility report written to {path}")
                    print(f"Charts are stored in {EVALUATION_DIR}")
            elif choice == "8":
                list_projects()
            elif choice == "0":
                print("Goodbye.")
                return
            else:
                print("Unknown option.")
        except (ValueError, OSError, KeyError, TypeError) as exc:
            print(f"Error: {exc}")
