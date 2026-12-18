"""Interactive command-line interface.

Run from the task root with:
    python -m src.store_forecasting_tool.cli.main
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.csv_importer import import_projects_from_csv
from ..core.paths import TEMPLATE_CSV_PATH
from ..core.project_models import (
    DEFAULT_CATEGORY_INFLUENCE_FACTOR,
    DEFAULT_PRICE_ELASTICITY,
    DEFAULT_SUBSIDY_RATE,
    ENTRY_ORDER,
    Project,
    list_saved_projects,
    load_project,
    save_project,
)
from ..core.validation import BENCHMARKS, VALIDATION_RULES, benchmark_messages, check_range, validate_project
from .report_generator import EVALUATION_DIR, generate_md_report

MENU = """
==== Satellite Store Business Planning and Forecasting ====
 1. Create a new project
 2. Load a project
 3. Save current project
 4. Import projects from CSV (template: src/data/template.csv)
 5. Adjust simulation parameters (subsidy / elasticity / category factor / inputs)
 6. Validate current project and show benchmark comparison
 7. Run order forecast and cost analysis
 8. Export feasibility report (Markdown)
 0. Exit
"""

FIELD_LABELS = {
    "name": "Project name",
    "city": "City",
    "area": "Region (area)",
    "business_circle_type": "Business district type (e.g. commercial, office, residential, transport, campus, tourist, mixed)",
    "longitude": "Longitude",
    "latitude": "Latitude",
    "avg_item_price": "Average item price (CNY)",
    "daily_customers": "Daily exposed customers (passing traffic)",
    "conversion_rate": "Baseline in-store conversion rate (decimal, e.g. 0.30)",
    "ingredient_cost_ratio": "Ingredient cost ratio (decimal of revenue, e.g. 0.30)",
    "packaging_cost_ratio": "Packaging cost ratio (decimal of revenue, e.g. 0.04)",
    "monthly_rent": "Monthly rent (CNY)",
    "monthly_labor_cost": "Monthly core personnel salary (CNY)",
    "monthly_marketing_cost": "Monthly promotional expense (CNY)",
    "commission_rate": "Commission rate (decimal, e.g. 0.18)",
    "platform_fee_rate": "Platform fee rate (decimal, e.g. 0.06)",
    "initial_investment": "Initial investment (CNY)",
}


# ---------------------------------------------------------------- input helpers
def _ask(label: str, default: Optional[str] = None) -> str:
    suffix = f" [{default}]" if default not in (None, "") else ""
    raw = input(f"{label}{suffix}: ").strip()
    if raw == "" and default is not None:
        return default
    return raw


def _ask_text(label: str, default: Optional[str] = None) -> str:
    while True:
        value = _ask(label, default)
        if value:
            return value
        print("  Value must not be empty.")


def _ask_number(field: str, label: str, default: Optional[float] = None) -> float:
    rule = VALIDATION_RULES.get(field)
    hint = f" [range {rule.min_value:g} to {rule.max_value:g}]" if rule else ""
    bench = BENCHMARKS.get(field)
    bench_hint = f" (industry benchmark {bench.value:g})" if bench else ""
    default_text = None if default is None else f"{default:g}"
    while True:
        raw = _ask(f"{label}{hint}{bench_hint}", default_text)
        try:
            value = float(raw)
        except ValueError:
            print("  Please enter a number.")
            continue
        problem = check_range(field, value)
        if problem:
            print(f"  {problem}")
            continue
        return value


def _ask_categories(default: Optional[Dict[str, float]] = None) -> Dict[str, float]:
    default_text = ",".join(f"{k}:{v:g}" for k, v in default.items()) if default else None
    while True:
        raw = _ask("Category composition (name:proportion, comma separated, e.g. drink:0.3,staple:0.7)", default_text)
        try:
            categories: Dict[str, float] = {}
            for part in raw.split(","):
                name, value = part.split(":")
                number = float(value)
                if number > 1:
                    number /= 100.0
                if number < 0:
                    raise ValueError("negative proportion")
                categories[name.strip()] = number
            total = sum(categories.values())
            if not categories or total <= 0:
                raise ValueError("empty composition")
            return {k: v / total for k, v in categories.items()}
        except ValueError:
            print("  Invalid format. Example: drink:0.3,staple:0.7")


def _show_problems(project: Project) -> None:
    errors, prompts = validate_project(project)
    if not errors and not prompts:
        print("Validation passed with no warnings.")
    for message in errors:
        print(f"  [ERROR] {message}")
    for message in prompts:
        print(f"  [CHECK] {message}")


# ---------------------------------------------------------------- actions
def create_project_interactive() -> Project:
    print("\n== Create a new project ==")
    values: Dict[str, Any] = {}
    for field in ENTRY_ORDER:
        if field in ("name", "city", "area", "business_circle_type"):
            values[field] = _ask_text(FIELD_LABELS[field])
        elif field == "categories":
            values[field] = _ask_categories()
        else:
            values[field] = _ask_number(field, FIELD_LABELS[field])
    project = Project(**values)
    _show_problems(project)
    return project


def load_project_interactive() -> Optional[Project]:
    names = list_saved_projects()
    if names:
        print("Saved projects: " + ", ".join(names))
    else:
        print(f"No saved projects found under {EVALUATION_DIR.parent / 'src' / 'data' / 'projects'}.")
    name = _ask_text("Project name or file path to load")
    project = load_project(name)
    print(f"Loaded project '{project.name}' from {project.file_path}")
    return project


def save_current(project: Project) -> None:
    target = save_project(project)
    print(f"Project saved to {target}")


def import_csv_interactive() -> List[Project]:
    path = _ask("CSV file path", str(TEMPLATE_CSV_PATH))
    projects, errors = import_projects_from_csv(path)
    print(f"Imported {len(projects)} project(s); {len(errors)} row(s) rejected.")
    for message in errors:
        print(f"  [REJECTED] {message}")
    for project in projects:
        target = save_project(project)
        print(f"  saved '{project.name}' -> {target}")
    return projects


def adjust_parameters(project: Project) -> None:
    print("""
  a. Platform subsidy rate (default 0.05)
  b. Price elasticity coefficient (default 1.5)
  c. Category influence factor (default 1.0)
  d. Edit any input parameter
""")
    choice = _ask("Choose a/b/c/d", "a").lower()
    if choice == "a":
        project.subsidy_rate = _ask_number("subsidy_rate", "Platform subsidy rate (decimal)", project.subsidy_rate)
    elif choice == "b":
        project.price_elasticity = _ask_number("price_elasticity", "Price elasticity coefficient", project.price_elasticity)
    elif choice == "c":
        project.category_influence_factor = _ask_number(
            "category_influence_factor", "Category influence factor", project.category_influence_factor)
    elif choice == "d":
        field = _ask("Parameter name (e.g. avg_item_price)")
        if field not in ENTRY_ORDER or field in ("name", "categories"):
            print("  Unknown or non-editable parameter.")
            return
        if field in ("city", "area", "business_circle_type"):
            setattr(project, field, _ask_text(FIELD_LABELS[field], getattr(project, field)))
        else:
            setattr(project, field, _ask_number(field, FIELD_LABELS[field], float(getattr(project, field))))
    else:
        print("  Unknown choice.")
        return
    project.touch()
    print("  Parameter updated.")


def run_analysis(project: Project) -> Dict[str, Any]:
    prediction = predict_daily_orders(project)
    analysis = analyze_costs_and_profits(project, prediction)
    analysis.update(perform_sensitivity_analysis(project, analysis))
    return analysis


def _payback_text(months: float) -> str:
    if months < 0:
        return "not paid back under current assumptions"
    return f"{months:.1f} months"


def print_summary(project: Project, analysis: Dict[str, Any]) -> None:
    print(f"\n==== Results for '{project.name}' ====")
    print(f"Average daily order volume : {analysis['predicted_daily_orders']:,.1f} orders/day")
    print(f"Customer unit price        : {analysis['customer_unit_price']:,.2f} CNY")
    print(f"Gross profit margin        : {analysis['gross_profit_margin']:.2%}")
    print(f"Monthly net profit         : {analysis['net_profit']:,.2f} CNY")
    print(f"Payback period             : {_payback_text(analysis['payback_period_months'])}")
    be = analysis["break_even_daily_orders"]
    print(f"Break-even daily orders    : {'not reachable' if be < 0 else f'{be:,.1f}'}")
    print("\nTop sensitivity factors (impact on monthly net profit):")
    for name, value in analysis["sensitivity_analysis"][:5]:
        print(f"  {name:<28} {value:,.2f} CNY")
    print("\nImprovement suggestions:")
    for i, text in enumerate(analysis["suggestions"], start=1):
        print(f"  {i}. {text}")


# ---------------------------------------------------------------- main loop
def run_cli() -> int:
    current: Optional[Project] = None
    while True:
        print(MENU)
        choice = _ask("Select an option", "0")
        try:
            if choice == "0":
                print("Goodbye.")
                return 0
            if choice == "1":
                current = create_project_interactive()
            elif choice == "2":
                loaded = load_project_interactive()
                current = loaded
            elif choice == "4":
                imported = import_csv_interactive()
                if imported:
                    current = imported[0]
                    print(f"Current project set to '{current.name}'.")
            elif current is None:
                print("No project selected. Create, load or import a project first.")
            elif choice == "3":
                save_current(current)
            elif choice == "5":
                adjust_parameters(current)
            elif choice == "6":
                _show_problems(current)
                for line in benchmark_messages(current):
                    print(f"  - {line}")
            elif choice == "7":
                print_summary(current, run_analysis(current))
            elif choice == "8":
                analysis = run_analysis(current)
                path = generate_md_report(current, analysis)
                print(f"Feasibility report written to {path}")
                print(f"Break-even chart written to {EVALUATION_DIR / (current.name + '_break_even_chart.png')}")
            else:
                print("Unknown option.")
        except (ValueError, FileNotFoundError, KeyError, AttributeError) as exc:
            print(f"Error: {exc}")


def main() -> int:
    try:
        return run_cli()
    except (EOFError, KeyboardInterrupt):
        print("\nExiting.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
