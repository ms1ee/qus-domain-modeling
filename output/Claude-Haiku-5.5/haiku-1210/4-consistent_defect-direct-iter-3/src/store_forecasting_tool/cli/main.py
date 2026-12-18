"""Interactive command-line interface."""

from __future__ import annotations

from dataclasses import dataclass
from dataclasses import replace as dc_replace
from typing import Any, Dict, List, Optional, Tuple

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.project_io import (
    TEMPLATE_CSV_PATH,
    import_projects_from_csv,
    list_projects,
    load_project,
    save_project,
)
from ..core.project_models import Project
from ..core.validators import RANGE_RULES, check_range, validate_project
from .report_generator import EVALUATION_DIR, generate_md_report

MENU = """
========== Satellite Store Planning & Forecasting ==========
1. Create a new project (interactive input)
2. Load a project from src/data/projects/
3. Import projects from CSV (template: src/data/template.csv)
4. Adjust operational variables (subsidy, elasticity, category factor)
5. Run forecast & cost analysis (show KPIs)
6. Save current project
7. Export feasibility report (Markdown)
8. Validate current project
0. Exit
"""

DEFAULT_FORM_VALUES: Dict[str, float] = {
    "longitude": 121.47,
    "latitude": 31.23,
    "avg_item_price": 35.0,
    "daily_customers": 800.0,
    "conversion_rate": 0.20,
    "ingredient_cost_ratio": 0.33,
    "packaging_cost_ratio": 0.05,
    "monthly_rent": 30000.0,
    "monthly_labor_cost": 40000.0,
    "monthly_marketing_cost": 5000.0,
    "commission_rate": 0.10,
    "platform_fee_rate": 0.02,
    "initial_investment": 600000.0,
    "platform_subsidy_rate": 0.05,
    "price_elasticity": 1.5,
    "category_influence_factor": 1.0,
}
DEFAULT_CATEGORIES_TEXT = "Rice bowls:0.5,Noodles:0.3,Drinks:0.2"


@dataclass
class Session:
    project: Optional[Project] = None
    prediction: Optional[Dict[str, Any]] = None
    analysis: Optional[Dict[str, Any]] = None

    def invalidate(self) -> None:
        self.prediction = None
        self.analysis = None


def _ask(label: str, default: Optional[str] = None) -> str:
    suffix = f" [{default}]" if default not in (None, "") else ""
    raw = input(f"{label}{suffix}: ").strip()
    if raw == "" and default is not None:
        return default
    return raw


def _ask_number(field_name: str, default: Optional[float] = None) -> float:
    label = RANGE_RULES[field_name][2]
    default_text = f"{default:g}" if default is not None else None
    while True:
        raw = _ask(label, default_text)
        try:
            value = float(raw)
        except ValueError:
            print("  Please enter a valid number.")
            continue
        message = check_range(field_name, value)
        if message:
            print(f"  {message} Please re-enter.")
            continue
        return value


def _ask_categories() -> Dict[str, float]:
    while True:
        raw = _ask(
            "Category composition as name:ratio pairs separated by commas",
            DEFAULT_CATEGORIES_TEXT,
        )
        categories: Dict[str, float] = {}
        try:
            for part in raw.split(","):
                if not part.strip():
                    continue
                name, ratio = part.split(":", 1)
                value = float(ratio)
                if value < 0:
                    raise ValueError("negative ratio")
                categories[name.strip()] = value
        except ValueError:
            print("  Invalid format. Example: Rice bowls:0.5,Noodles:0.3,Drinks:0.2")
            continue
        total = sum(categories.values())
        if not categories or total <= 0:
            print("  At least one category with a positive ratio is required.")
            continue
        return {name: value / total for name, value in categories.items()}


def _create_project_interactive() -> Project:
    print("\n-- New project input (press Enter to accept the default in brackets) --")
    name = ""
    while not name:
        name = _ask("Project name")
    city = _ask("City", "")
    area = _ask("Area / region", "")
    business_type = _ask(
        "Business district type (commercial, office, residential, campus, transport hub, tourist, ...)",
        "commercial",
    )
    longitude = _ask_number("longitude", DEFAULT_FORM_VALUES["longitude"])
    latitude = _ask_number("latitude", DEFAULT_FORM_VALUES["latitude"])
    categories = _ask_categories()
    numeric = {
        field: _ask_number(field, DEFAULT_FORM_VALUES[field])
        for field in (
            "avg_item_price",
            "daily_customers",
            "conversion_rate",
            "ingredient_cost_ratio",
            "packaging_cost_ratio",
            "monthly_rent",
            "monthly_labor_cost",
            "monthly_marketing_cost",
            "commission_rate",
            "platform_fee_rate",
            "initial_investment",
        )
    }
    print("-- Optional simulation parameters --")
    subsidy = _ask_number("platform_subsidy_rate", DEFAULT_FORM_VALUES["platform_subsidy_rate"])
    elasticity = _ask_number("price_elasticity", DEFAULT_FORM_VALUES["price_elasticity"])
    category_factor = _ask_number("category_influence_factor", DEFAULT_FORM_VALUES["category_influence_factor"])

    return Project(
        name=name,
        city=city,
        area=area,
        business_circle_type=business_type,
        longitude=longitude,
        latitude=latitude,
        categories=categories,
        platform_subsidy_rate=subsidy,
        price_elasticity=elasticity,
        category_influence_factor=category_factor,
        **numeric,
    )


def _run_full(project: Project) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    prediction = predict_daily_orders(project)
    analysis = analyze_costs_and_profits(project, prediction)
    sensitivity = perform_sensitivity_analysis(project, analysis)
    return prediction, {**analysis, **sensitivity}


def _format_months(value: float) -> str:
    return f"{value:.1f} months" if value != float("inf") else "never (does not pay back)"


def _print_kpis(analysis: Dict[str, Any]) -> None:
    print("\n---------- Key Performance Indicators ----------")
    print(f"Average daily orders          : {analysis['predicted_daily_orders']:.1f}")
    print(f"Customer unit price (after subsidy): {analysis['avg_item_price']:.2f} CNY")
    print(f"Monthly revenue               : {analysis['monthly_revenue']:,.2f} CNY")
    print(f"Gross profit margin           : {analysis['gross_profit_margin']:.2f}%")
    print(f"Monthly net profit            : {analysis['net_profit']:,.2f} CNY")
    print(f"Payback period                : {_format_months(analysis['payback_period_months'])}")
    be = analysis["break_even_daily_orders"]
    print(f"Break-even daily orders       : {be:.1f}" if be != float("inf") else "Break-even daily orders       : not reachable")


def _print_sensitivity(analysis: Dict[str, Any]) -> None:
    print("\n---------- Sensitivity ranking (10% change) ----------")
    for rank, (name, impact) in enumerate(analysis.get("sensitivity_analysis", []), start=1):
        print(f"{rank:>2}. {name:<32} {impact:6.2f}% net profit impact")
    print("\n---------- Improvement suggestions ----------")
    for index, text in enumerate(analysis.get("suggestions", []), start=1):
        print(f"{index}. {text}")


def _require_project(session: Session) -> Optional[Project]:
    if session.project is None:
        print("No project loaded. Create, load or import a project first.")
        return None
    return session.project


def _action_create(session: Session) -> None:
    project = _create_project_interactive()
    errors, warnings = validate_project(project)
    _print_validation(errors, warnings)
    session.project = project
    session.invalidate()
    if _ask("Save this project now? (y/n)", "y").lower().startswith("y"):
        path = save_project(project)
        print(f"Saved to {path}")


def _action_load(session: Session) -> None:
    names = list_projects()
    print("Saved projects:" if names else "No saved projects found.")
    for name in names:
        print(f"  - {name}")
    target = _ask("Project name or JSON path")
    if not target:
        return
    session.project = load_project(target)
    session.invalidate()
    print(f"Loaded project '{session.project.name}'.")


def _action_import(session: Session) -> None:
    path = _ask("CSV path", str(TEMPLATE_CSV_PATH))
    projects = import_projects_from_csv(path)
    if not projects:
        print("No project rows found in the CSV.")
        return
    print(f"Imported {len(projects)} project(s). Key metrics:")
    for project in projects:
        prediction, analysis = _run_full(project)
        payback = _format_months(analysis["payback_period_months"])
        print(
            f"  - {project.name}: orders/day {analysis['predicted_daily_orders']:.1f}, "
            f"gross margin {analysis['gross_profit_margin']:.1f}%, "
            f"net profit {analysis['net_profit']:,.0f} CNY/month, payback {payback}"
        )
    if _ask("Save all imported projects to src/data/projects/? (y/n)", "y").lower().startswith("y"):
        for project in projects:
            save_project(project)
        print("Projects saved.")
    session.project = projects[0]
    session.invalidate()
    print(f"Current project set to '{session.project.name}'.")


def _action_adjust(session: Session) -> None:
    project = _require_project(session)
    if project is None:
        return
    subsidy = _ask_number("platform_subsidy_rate", project.platform_subsidy_rate)
    elasticity = _ask_number("price_elasticity", project.price_elasticity)
    category_factor = _ask_number("category_influence_factor", project.category_influence_factor)
    session.project = dc_replace(
        project,
        platform_subsidy_rate=subsidy,
        price_elasticity=elasticity,
        category_influence_factor=category_factor,
    )
    session.invalidate()
    print("Variables updated. Run the analysis again to see the new results.")


def _action_run(session: Session) -> None:
    project = _require_project(session)
    if project is None:
        return
    prediction, analysis = _run_full(project)
    session.prediction = prediction
    session.analysis = analysis
    _print_kpis(analysis)
    _print_sensitivity(analysis)


def _action_save(session: Session) -> None:
    project = _require_project(session)
    if project is None:
        return
    path = save_project(project)
    print(f"Project saved to {path}")


def _action_report(session: Session) -> None:
    project = _require_project(session)
    if project is None:
        return
    if session.analysis is None:
        session.prediction, session.analysis = _run_full(project)
    report_path = generate_md_report(project, session.analysis)
    print(f"Feasibility report written to {report_path}")
    print(f"Break-even chart written to {EVALUATION_DIR / f'{project.name}_break_even_chart.png'}")


def _print_validation(errors: List[str], warnings: List[str]) -> None:
    if not errors and not warnings:
        print("Validation passed: no issues found.")
    for message in errors:
        print(f"ERROR: {message}")
    for message in warnings:
        print(f"WARNING: {message}")


def _action_validate(session: Session) -> None:
    project = _require_project(session)
    if project is None:
        return
    errors, warnings = validate_project(project)
    _print_validation(errors, warnings)


def main(argv: Optional[List[str]] = None) -> int:
    session = Session()
    actions = {
        "1": _action_create,
        "2": _action_load,
        "3": _action_import,
        "4": _action_adjust,
        "5": _action_run,
        "6": _action_save,
        "7": _action_report,
        "8": _action_validate,
    }
    while True:
        print(MENU)
        try:
            choice = input("Select an option: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        if choice == "0":
            print("Goodbye.")
            return 0
        action = actions.get(choice)
        if action is None:
            print("Unknown option, please try again.")
            continue
        try:
            action(session)
        except (OSError, ValueError, KeyError, TypeError, ZeroDivisionError) as exc:
            print(f"Error: {exc}")


if __name__ == "__main__":
    raise SystemExit(main())
