"""Interactive command-line interface for the store forecasting tool."""

from __future__ import annotations

from typing import Any, Dict, Optional

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.csv_importer import import_projects_from_csv
from ..core.project_models import Project
from ..core.project_store import (
    PROJECTS_DIR,
    TEMPLATE_PATH,
    list_projects,
    load_project,
    save_project,
)
from ..core.validation import (
    VALIDATION_RULES,
    ValidationResult,
    benchmark_note,
    check_field,
    get_benchmark_text,
    validate_project,
)
from .report_generator import EVALUATION_DIR, generate_md_report

FIELD_LABELS: Dict[str, str] = {
    "name": "Project name",
    "city": "City",
    "area": "Region / area",
    "business_circle_type": "Business district type (CBD, university, residential, transit hub, street, ...)",
    "longitude": "Longitude",
    "latitude": "Latitude",
    "avg_item_price": "Average item price (CNY)",
    "daily_customers": "Daily exposure base (people/day)",
    "conversion_rate": "In-store conversion rate",
    "ingredient_cost_ratio": "Ingredient cost ratio",
    "packaging_cost_ratio": "Packaging cost ratio",
    "monthly_rent": "Monthly rent (CNY)",
    "monthly_labor_cost": "Monthly core labor cost (CNY)",
    "monthly_marketing_cost": "Monthly promotion cost (CNY)",
    "commission_rate": "Platform commission rate",
    "platform_fee_rate": "Platform service fee rate",
    "initial_investment": "Initial investment (CNY)",
    "subsidy_rate": "Platform subsidy rate",
    "price_elasticity": "Price elasticity coefficient",
    "category_influence_factor": "Category influence factor",
    "operating_days": "Operating days per month",
    "categories": "Category proportions",
}

DEFAULT_VALUES: Dict[str, float] = {
    "avg_item_price": 35.0,
    "daily_customers": 1000.0,
    "conversion_rate": 0.25,
    "ingredient_cost_ratio": 0.32,
    "packaging_cost_ratio": 0.05,
    "monthly_rent": 25000.0,
    "monthly_labor_cost": 45000.0,
    "monthly_marketing_cost": 6000.0,
    "commission_rate": 0.15,
    "platform_fee_rate": 0.006,
    "initial_investment": 600000.0,
    "subsidy_rate": 0.05,
    "price_elasticity": 1.5,
    "category_influence_factor": 1.0,
    "operating_days": 30.0,
}

NUMERIC_INPUT_FIELDS = tuple(DEFAULT_VALUES.keys())
TEXT_INPUT_FIELDS = ("name", "city", "area", "business_circle_type")
EDITABLE_FIELDS = TEXT_INPUT_FIELDS + ("longitude", "latitude", "categories") + NUMERIC_INPUT_FIELDS


def _input(prompt: str) -> str:
    try:
        return input(prompt).strip()
    except EOFError:
        print()
        raise SystemExit(0)


def _parse_number(raw: str) -> float:
    text = raw.strip().replace(",", "")
    if text.endswith("%"):
        return float(text[:-1]) / 100.0
    return float(text)


def ask_text(label: str, default: Optional[str] = None) -> str:
    while True:
        suffix = f" [{default}]" if default else ""
        raw = _input(f"{label}{suffix}: ")
        if raw:
            return raw
        if default is not None:
            return default
        print("  A value is required.")


def ask_number(field_name: str, default: Optional[float] = None) -> float:
    label = FIELD_LABELS.get(field_name, field_name)
    hint = get_benchmark_text(field_name)
    hint_text = f" ({hint})" if hint else ""
    while True:
        suffix = f" [{default:g}]" if default is not None else ""
        raw = _input(f"{label}{hint_text}{suffix}: ")
        if not raw and default is not None:
            return float(default)
        try:
            value = _parse_number(raw)
        except ValueError:
            print("  Please enter a valid number (percent such as 5% is accepted).")
            continue
        errors = check_field(field_name, value)
        if errors:
            for error in errors:
                print(f"  ! {error}")
            continue
        note = benchmark_note(field_name, value)
        if note:
            print(f"  note: {note}")
        return value


def ask_categories(default: Optional[Dict[str, float]] = None) -> Dict[str, float]:
    default_text = ", ".join(f"{k}:{v:g}" for k, v in default.items()) if default else ""
    while True:
        suffix = f" [{default_text}]" if default_text else ""
        raw = _input(f"Category proportions e.g. 'main meal:0.6, drink:0.25, snack:0.15'{suffix}: ")
        if not raw and default:
            return dict(default)
        if not raw:
            print("  At least one category is required.")
            continue
        categories: Dict[str, float] = {}
        valid = True
        for part in raw.split(","):
            part = part.strip()
            if not part:
                continue
            if ":" not in part:
                print(f"  ! invalid entry '{part}', use name:ratio")
                valid = False
                break
            name, value = part.rsplit(":", 1)
            try:
                categories[name.strip()] = _parse_number(value)
            except ValueError:
                print(f"  ! invalid ratio in '{part}'")
                valid = False
                break
        if not valid or not categories:
            continue
        if any(v < 0 for v in categories.values()):
            print("  ! proportions must not be negative")
            continue
        total = sum(categories.values())
        if total <= 0:
            print("  ! proportions must sum to a positive value")
            continue
        if abs(total - 1.0) > 0.01:
            print(f"  note: proportions sum to {total:.2%}; normalized to 100%")
            categories = {k: v / total for k, v in categories.items()}
        return categories


def print_validation(result: ValidationResult) -> None:
    if not (result.errors or result.warnings or result.benchmarks):
        print("Validation passed with no warnings.")
        return
    for error in result.errors:
        print(f"  [ERROR] {error}")
    for warning in result.warnings:
        print(f"  [WARN] {warning}")
    for note in result.benchmarks:
        print(f"  [BENCHMARK] {note}")


def create_project_interactive() -> Project:
    print("\n--- Create new project ---")
    name = ask_text("Project name")
    city = ask_text("City")
    area = ask_text("Region / area")
    business_type = ask_text(FIELD_LABELS["business_circle_type"], default="street")
    longitude = ask_number("longitude", default=0.0)
    latitude = ask_number("latitude", default=0.0)
    categories = ask_categories(default={"main meal": 0.6, "drink": 0.25, "snack": 0.15})
    values = {field_name: ask_number(field_name, default=DEFAULT_VALUES[field_name])
              for field_name in NUMERIC_INPUT_FIELDS}
    operating_days = int(values.pop("operating_days"))
    project = Project(
        name=name,
        city=city,
        area=area,
        business_circle_type=business_type,
        longitude=longitude,
        latitude=latitude,
        categories=categories,
        operating_days=operating_days,
        **values,
    )
    print("\nValidation:")
    print_validation(validate_project(project))
    return project


def show_project(project: Project) -> None:
    print(f"\n--- Project: {project.name} ---")
    for field_name in EDITABLE_FIELDS:
        if field_name == "categories":
            text = ", ".join(f"{k}:{v:.2%}" for k, v in project.categories.items())
        else:
            text = str(getattr(project, field_name))
        print(f"  {FIELD_LABELS.get(field_name, field_name)}: {text}")


def edit_parameter(project: Project) -> Project:
    print("\nEditable parameters:")
    for index, field_name in enumerate(EDITABLE_FIELDS, start=1):
        print(f"  {index:2d}. {FIELD_LABELS.get(field_name, field_name)}")
    raw = _input("Select parameter number (Enter to cancel): ")
    if not raw:
        return project
    try:
        field_name = EDITABLE_FIELDS[int(raw) - 1]
    except (ValueError, IndexError):
        print("  Invalid selection.")
        return project

    if field_name in TEXT_INPUT_FIELDS:
        value: Any = ask_text(FIELD_LABELS[field_name], default=str(getattr(project, field_name)))
    elif field_name == "categories":
        value = ask_categories(default=project.categories)
    else:
        value = ask_number(field_name, default=float(getattr(project, field_name)))
        if field_name == "operating_days":
            value = int(value)

    updated = project.copy_with(**{field_name: value})
    print_validation(validate_project(updated))
    print("  Parameter updated.")
    return updated


def load_project_menu() -> Optional[Project]:
    files = list_projects()
    if files:
        print("\nSaved projects:")
        for index, path in enumerate(files, start=1):
            print(f"  {index}. {path.name}")
    else:
        print(f"\nNo saved projects in {PROJECTS_DIR}.")
    raw = _input("Select number or enter a project file path (Enter to cancel): ")
    if not raw:
        return None
    try:
        target = files[int(raw) - 1]
    except (ValueError, IndexError):
        target = raw
    try:
        project = load_project(target)
    except (FileNotFoundError, ValueError, KeyError, TypeError) as exc:
        print(f"  Failed to load project: {exc}")
        return None
    print(f"  Loaded project '{project.name}'.")
    return project


def import_csv_menu() -> Optional[Project]:
    raw = _input(f"CSV file path [{TEMPLATE_PATH}]: ") or str(TEMPLATE_PATH)
    try:
        result = import_projects_from_csv(raw)
    except (FileNotFoundError, ValueError) as exc:
        print(f"  Import failed: {exc}")
        return None

    print(f"  Imported {result.record_count} record(s) from {result.file_path} at {result.imported_at}")
    for warning in result.warnings:
        print(f"  [WARN] {warning}")
    for skipped in result.skipped_rows:
        print(f"  [SKIPPED] {skipped}")
    if not result.projects:
        return None

    for index, project in enumerate(result.projects, start=1):
        print(
            f"  {index}. {project.name} | {project.city} {project.area} | "
            f"price {project.avg_item_price:g} | customers {project.daily_customers:g} | "
            f"investment {project.initial_investment:g}"
        )
    choice = _input("Select record number to work on (Enter = 1, 's' = save all to projects folder): ")
    if choice.lower() == "s":
        for project in result.projects:
            path = save_project(project)
            print(f"  Saved {path}")
        return result.projects[0]
    if not choice:
        return result.projects[0]
    try:
        return result.projects[int(choice) - 1]
    except (ValueError, IndexError):
        print("  Invalid selection; using record 1.")
        return result.projects[0]


def run_analysis(project: Project) -> Dict[str, Any]:
    prediction = predict_daily_orders(project)
    analysis = analyze_costs_and_profits(project, prediction)
    sensitivity = perform_sensitivity_analysis(project, analysis)
    results: Dict[str, Any] = {**analysis, **sensitivity}

    print(f"\n--- Performance indicators: {project.name} ---")
    print(f"  Average daily order volume : {prediction['predicted_daily_orders']:.1f}")
    print(f"  Customer unit price        : {analysis['avg_item_price']:.2f} CNY")
    print(f"  Gross profit margin        : {analysis['gross_profit_margin']:.2%}")
    print(f"  Monthly net profit         : {analysis['net_profit']:,.2f} CNY")
    payback = analysis["payback_period_months"]
    payback_text = f"{payback:.1f} months" if payback != float("inf") else "never pays back"
    print(f"  Payback period             : {payback_text}")

    print("\n--- Break-even analysis ---")
    be_orders = analysis["break_even_daily_orders"]
    be_text = f"{be_orders:.1f} orders/day" if be_orders != float("inf") else "N/A"
    print(f"  Break-even daily orders    : {be_text}")
    print(f"  Monthly fixed costs        : {analysis['monthly_fixed_costs']:,.2f} CNY")
    print(f"  Unit contribution          : {analysis['unit_contribution']:.2f} CNY/order")

    print("\n--- Sensitivity ranking (net profit swing for +/-10%) ---")
    for rank, (name, impact) in enumerate(sensitivity["sensitivity_analysis"], start=1):
        print(f"  {rank:2d}. {name:<28} {impact:,.2f} CNY/month")

    print("\n--- Suggestions ---")
    for suggestion in sensitivity["suggestions"]:
        print(f"  - {suggestion}")
    return results


def main() -> None:
    """Run the interactive command-line session."""
    print("=" * 64)
    print(" Satellite Store Business Planning and Forecasting System")
    print("=" * 64)

    current: Optional[Project] = None
    results: Optional[Dict[str, Any]] = None

    while True:
        current_name = current.name if current else "(none)"
        print(f"\nCurrent project: {current_name}")
        print("  1. Create new project")
        print("  2. Load project (JSON)")
        print("  3. Save current project")
        print("  4. Show / edit parameters")
        print("  5. Bulk import from CSV")
        print("  6. Validate current project")
        print("  7. Run forecast, cost and break-even analysis")
        print("  8. Export feasibility report (Markdown)")
        print("  0. Exit")
        choice = _input("Select: ")

        if choice == "1":
            current = create_project_interactive()
            results = None
        elif choice == "2":
            loaded = load_project_menu()
            if loaded is not None:
                current = loaded
                results = None
        elif choice == "3":
            if current is None:
                print("  No project to save.")
            else:
                print(f"  Saved to {save_project(current)}")
        elif choice == "4":
            if current is None:
                print("  No project loaded.")
            else:
                show_project(current)
                current = edit_parameter(current)
                results = None
        elif choice == "5":
            imported = import_csv_menu()
            if imported is not None:
                current = imported
                results = None
        elif choice == "6":
            if current is None:
                print("  No project loaded.")
            else:
                print_validation(validate_project(current))
        elif choice == "7":
            if current is None:
                print("  No project loaded.")
            else:
                results = run_analysis(current)
        elif choice == "8":
            if current is None:
                print("  No project loaded.")
            else:
                if results is None:
                    results = run_analysis(current)
                path = generate_md_report(current, results)
                print(f"  Feasibility report written to {path}")
                print(f"  Break-even chart written to {EVALUATION_DIR}")
        elif choice == "0":
            print("Goodbye.")
            break
        else:
            print("  Unknown option.")


if __name__ == "__main__":
    main()
