"""Interactive command-line interface for the planning and forecasting system."""

from __future__ import annotations

from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence

from ..analysis.cost_analyzer import (
    MAX_BREAK_EVEN_DAILY_ORDERS,
    analyze_costs_and_profits,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import predict_daily_orders
from ..core.benchmarks import BENCHMARKS
from ..core.csv_importer import TEMPLATE_PATH, import_projects_from_csv
from ..core.project_models import NUMERIC_FIELDS, Project
from ..core.project_storage import list_projects, load_project, save_project
from ..core.validation import CATEGORY_SUM_TOLERANCE, check_value, validate_project
from .report_generator import generate_md_report

PROMPTS: Dict[str, str] = {
    "name": "Project name",
    "city": "City",
    "area": "Region (area)",
    "business_circle_type": "Business district type (e.g. CBD, residential, campus, mall, transit hub)",
    "longitude": "Longitude",
    "latitude": "Latitude",
    "avg_item_price": "Average item price (currency)",
    "daily_customers": "Daily customer flow (people/day)",
    "conversion_rate": "In-store conversion rate (0-1)",
    "ingredient_cost_ratio": "Ingredient cost ratio (fraction of item price)",
    "packaging_cost_ratio": "Packaging cost ratio (fraction of item price)",
    "monthly_rent": "Monthly rent",
    "monthly_labor_cost": "Monthly labor cost",
    "monthly_marketing_cost": "Monthly marketing cost",
    "commission_rate": "Platform commission rate (fraction of revenue)",
    "platform_fee_rate": "Platform service fee rate (fraction of revenue)",
    "initial_investment": "Initial investment",
}

MENU = (
    ("1", "Create a new project"),
    ("2", "Load a project"),
    ("3", "Save current project"),
    ("4", "Import projects from CSV"),
    ("5", "Adjust forecast parameters"),
    ("6", "Edit category proportions"),
    ("7", "Show current project"),
    ("8", "Run analysis"),
    ("9", "Export Markdown feasibility report"),
    ("0", "Exit"),
)


class CliSession:
    """Holds the currently active project and the last analysis result."""

    def __init__(self) -> None:
        self.project: Optional[Project] = None
        self.analysis: Optional[Dict[str, object]] = None


def _ask(prompt: str, default: Optional[str] = None) -> str:
    suffix = f" [{default}]" if default not in (None, "") else ""
    answer = input(f"{prompt}{suffix}: ").strip()
    if not answer and default is not None:
        return default
    return answer


def _ask_text(label: str, default: Optional[str] = None) -> str:
    while True:
        value = _ask(label, default)
        if value:
            return value
        print("A value is required.")


def _ask_number(label: str, field_name: str, default: Optional[float] = None) -> float:
    hint = BENCHMARKS.get(field_name)
    extra = f" (benchmark {hint.benchmark_value:g}, {hint.industry})" if hint else ""
    default_text = None if default is None else f"{default:g}"
    while True:
        text = _ask(f"{label}{extra}", default_text)
        try:
            value = float(text.replace(",", ""))
        except ValueError:
            print("Please enter a number.")
            continue
        message = check_value(field_name, value)
        if message:
            print(f"Invalid input: {message}")
            continue
        return value


def parse_category_text(text: str) -> Dict[str, float]:
    """Parse 'Name:ratio, Name:ratio' into a dictionary."""
    result: Dict[str, float] = {}
    for part in text.replace(";", ",").split(","):
        part = part.strip()
        if not part:
            continue
        if ":" not in part:
            raise ValueError(f"'{part}' must look like name:ratio")
        name, ratio = part.rsplit(":", 1)
        result[name.strip()] = float(ratio)
    if not result:
        raise ValueError("no categories given")
    return result


def _ask_categories(default: Optional[Dict[str, float]] = None) -> Dict[str, float]:
    default_text = None
    if default:
        default_text = ", ".join(f"{k}:{v:g}" for k, v in default.items())
    print("Enter category proportions as name:ratio pairs, e.g. Rice:0.4,Noodles:0.3,Drinks:0.3")
    while True:
        try:
            categories = parse_category_text(_ask("Categories", default_text))
        except ValueError as exc:
            print(f"Invalid input: {exc}")
            continue
        total = sum(categories.values())
        if any(v < 0 or v > 1 for v in categories.values()):
            print("Each proportion must be between 0 and 1.")
            continue
        if abs(total - 1.0) > CATEGORY_SUM_TOLERANCE:
            print(f"Proportions sum to {total:.3f}; they must sum to 1.00.")
            continue
        return categories


def _print_table(headers: List[str], rows: List[List[str]]) -> None:
    widths = [len(h) for h in headers]
    for row in rows:
        for index, cell in enumerate(row):
            widths[index] = max(widths[index], len(cell))
    line = "  ".join(h.ljust(widths[i]) for i, h in enumerate(headers))
    print(line)
    print("-" * len(line))
    for row in rows:
        print("  ".join(cell.ljust(widths[i]) for i, cell in enumerate(row)))


def _require_project(session: CliSession) -> Optional[Project]:
    if session.project is None:
        print("No active project. Create, load or import a project first.")
    return session.project


def create_project_interactive() -> Optional[Project]:
    """Prompt for all project inputs, validate, and return the project if valid."""
    values: Dict[str, object] = {}
    values["name"] = _ask_text(PROMPTS["name"])
    values["city"] = _ask_text(PROMPTS["city"])
    values["area"] = _ask_text(PROMPTS["area"])
    values["business_circle_type"] = _ask_text(PROMPTS["business_circle_type"])
    for field_name in NUMERIC_FIELDS:
        values[field_name] = _ask_number(PROMPTS[field_name], field_name)
    values["categories"] = _ask_categories()

    project = Project(**values)  # type: ignore[arg-type]
    errors, warnings = validate_project(project)
    for message in warnings:
        print(f"Warning: {message}")
    if errors:
        for message in errors:
            print(f"Error: {message}")
        print("Project was not created because of validation errors.")
        return None
    print("Project created.")
    return project


def _action_create(session: CliSession) -> None:
    project = create_project_interactive()
    if project is not None:
        session.project = project
        session.analysis = None


def _action_load(session: CliSession) -> None:
    files = list_projects()
    if not files:
        print("No saved projects found.")
        return
    for index, path in enumerate(files, start=1):
        print(f"{index}. {path.name}")
    choice = _ask("Select project number")
    if not choice.isdigit() or not (1 <= int(choice) <= len(files)):
        print("Invalid selection.")
        return
    session.project = load_project(files[int(choice) - 1])
    session.analysis = None
    print(f"Loaded project '{session.project.name}'.")


def _action_save(session: CliSession) -> None:
    project = _require_project(session)
    if project is None:
        return
    path = save_project(project)
    print(f"Saved to {path}")


def _action_import(session: CliSession) -> None:
    source = _ask("CSV file path", str(TEMPLATE_PATH))
    result = import_projects_from_csv(Path(source), TEMPLATE_PATH)
    print(f"Imported {result.record_count} record(s).")
    for message in result.warnings:
        print(f"Warning: {message}")
    for message in result.errors:
        print(f"Error: {message}")
    if not result.projects:
        return
    _print_table(
        ["Name", "Orders/day", "Unit price", "Gross margin", "Net profit", "Payback (months)"],
        [
            [
                str(m["name"]),
                f"{m['predicted_daily_orders']:.1f}",
                f"{m['customer_unit_price']:.2f}",
                f"{m['gross_profit_margin'] * 100:.1f}%",
                f"{m['net_profit']:.2f}",
                f"{m['payback_period_months']:.1f}",
            ]
            for m in result.key_metrics
        ],
    )
    if _ask("Save imported projects to the projects folder? (y/n)", "y").lower().startswith("y"):
        for project in result.projects:
            save_project(project)
        print("Imported projects saved.")
    if session.project is None:
        session.project = result.projects[0]
        session.analysis = None
        print(f"Active project set to '{session.project.name}'.")


def _action_adjust_forecast(session: CliSession) -> None:
    project = _require_project(session)
    if project is None:
        return
    project.platform_subsidy_rate = _ask_number(
        "Platform subsidy rate (0-1)", "platform_subsidy_rate", project.platform_subsidy_rate)
    project.price_elasticity_coefficient = _ask_number(
        "Price elasticity coefficient", "price_elasticity_coefficient", project.price_elasticity_coefficient)
    project.category_influence_factor = _ask_number(
        "Category influence factor", "category_influence_factor", project.category_influence_factor)
    project.touch()
    session.analysis = None
    print("Forecast parameters updated.")


def _action_edit_categories(session: CliSession) -> None:
    project = _require_project(session)
    if project is None:
        return
    project.categories = _ask_categories(project.categories)
    project.touch()
    session.analysis = None
    print("Category proportions updated.")


def _action_show(session: CliSession) -> None:
    project = _require_project(session)
    if project is None:
        return
    rows = [
        ["Name", project.name],
        ["City", project.city],
        ["Region", project.area],
        ["Business district type", project.business_circle_type],
        ["Coordinates", f"{project.latitude}, {project.longitude}"],
        ["Categories", ", ".join(f"{k}:{v:g}" for k, v in project.categories.items())],
        ["Average item price", f"{project.avg_item_price:g}"],
        ["Daily customer flow", f"{project.daily_customers:g}"],
        ["In-store conversion rate", f"{project.conversion_rate:g}"],
        ["Ingredient cost ratio", f"{project.ingredient_cost_ratio:g}"],
        ["Packaging cost ratio", f"{project.packaging_cost_ratio:g}"],
        ["Monthly rent", f"{project.monthly_rent:g}"],
        ["Monthly labor cost", f"{project.monthly_labor_cost:g}"],
        ["Monthly marketing cost", f"{project.monthly_marketing_cost:g}"],
        ["Commission rate", f"{project.commission_rate:g}"],
        ["Platform fee rate", f"{project.platform_fee_rate:g}"],
        ["Initial investment", f"{project.initial_investment:g}"],
        ["Platform subsidy rate", f"{project.platform_subsidy_rate:g}"],
        ["Price elasticity coefficient", f"{project.price_elasticity_coefficient:g}"],
        ["Category influence factor", f"{project.category_influence_factor:g}"],
    ]
    _print_table(["Parameter", "Value"], rows)


def _run_analysis(session: CliSession) -> Optional[Dict[str, object]]:
    project = _require_project(session)
    if project is None:
        return None
    prediction = predict_daily_orders(project)
    analysis: Dict[str, object] = dict(analyze_costs_and_profits(project, prediction))
    analysis.update(perform_sensitivity_analysis(project, analysis))
    session.analysis = analysis

    print("\n=== Key Performance Indicators ===")
    print(f"Average daily orders : {analysis['predicted_daily_orders']:.2f}")
    print(f"Customer unit price  : {analysis['customer_unit_price']:.2f}")
    print(f"Gross profit margin  : {analysis['gross_profit_margin'] * 100:.2f}%")
    print(f"Net profit (monthly) : {analysis['net_profit']:.2f}")
    print(f"Payback period       : {analysis['payback_period_months']:.1f} months")
    print(f"Payback status       : {analysis['payback_status']}")

    print("\n=== Order Volume Curves ===")
    _print_table(
        ["Period", "Daily orders"],
        [[name, f"{values['daily_order_volume']:.2f}"]
         for name, values in prediction["order_volume_curves"].items()],
    )

    print("\n=== Break-even ===")
    be = float(analysis["break_even_daily_orders"])
    if be < MAX_BREAK_EVEN_DAILY_ORDERS:
        print(f"Break-even orders/day: {be:.2f} (safety margin {analysis['safety_margin_ratio'] * 100:.1f}%)")
    else:
        print("Break-even is not reachable under current assumptions.")

    print("\n=== Sensitivity Ranking (monthly net profit swing) ===")
    _print_table(
        ["Rank", "Factor", "Swing"],
        [[str(i), name, f"{value:.2f}"]
         for i, (name, value) in enumerate(analysis["sensitivity_analysis"], start=1)],
    )

    print("\n=== Improvement Suggestions ===")
    for index, suggestion in enumerate(analysis["suggestions"], start=1):
        print(f"{index}. {suggestion}")
    return analysis


def _action_run(session: CliSession) -> None:
    _run_analysis(session)


def _action_export(session: CliSession) -> None:
    project = _require_project(session)
    if project is None:
        return
    analysis = session.analysis
    if analysis is None:
        analysis = _run_analysis(session)
        if analysis is None:
            return
    path = generate_md_report(project, analysis)
    print(f"Feasibility report written to: {path}")


HANDLERS: Dict[str, Callable[[CliSession], None]] = {
    "1": _action_create,
    "2": _action_load,
    "3": _action_save,
    "4": _action_import,
    "5": _action_adjust_forecast,
    "6": _action_edit_categories,
    "7": _action_show,
    "8": _action_run,
    "9": _action_export,
}


def _print_menu(session: CliSession) -> None:
    print("\n==== Satellite Store Business Planning and Forecasting ====")
    if session.project is not None:
        print(f"Active project: {session.project.name}")
    for key, label in MENU:
        print(f"  {key}. {label}")


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Run the interactive command-line loop. Returns the process exit code."""
    del argv  # The tool is driven interactively.
    session = CliSession()
    print("Satellite Store Business Planning and Forecasting System")
    try:
        while True:
            _print_menu(session)
            choice = _ask("Select an option")
            if choice == "0":
                print("Goodbye.")
                return 0
            handler = HANDLERS.get(choice)
            if handler is None:
                print("Unknown option, please try again.")
                continue
            try:
                handler(session)
            except (OSError, ValueError) as exc:
                print(f"Error: {exc}")
    except (EOFError, KeyboardInterrupt):
        print()
        return 0
