"""Interactive command-line interface for the store planning tool."""

from __future__ import annotations

from typing import Any, Optional

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.csv_importer import TEMPLATE_PATH, import_projects_from_csv
from ..core.project_models import Project, default_project
from ..core.project_storage import list_project_files, load_project, save_project
from ..core.validation import check_range, validate_project
from .report_generator import EVALUATION_DIR, generate_md_report

FIELD_SPECS: tuple[tuple[str, str, str], ...] = (
    ("city", "City", "text"),
    ("area", "Region (area)", "text"),
    ("business_circle_type", "Business district type (commercial/residential/office/tourist/transport/university/mixed)", "text"),
    ("longitude", "Longitude", "float"),
    ("latitude", "Latitude", "float"),
    ("categories", "Category mix (e.g. staple:0.4,light_meal:0.3,beverage:0.3)", "categories"),
    ("avg_item_price", "Average item price", "float"),
    ("daily_customers", "Daily passing customers", "float"),
    ("conversion_rate", "In-store conversion rate (0-1)", "float"),
    ("platform_subsidy_rate", "Platform subsidy rate (0-1)", "float"),
    ("price_elasticity_coefficient", "Price elasticity coefficient", "float"),
    ("category_influence_factor", "Category influence factor", "float"),
    ("ingredient_cost_ratio", "Ingredient cost ratio (0-1)", "float"),
    ("packaging_cost_ratio", "Packaging cost ratio (0-1)", "float"),
    ("monthly_rent", "Monthly rent", "float"),
    ("monthly_labor_cost", "Monthly labor cost", "float"),
    ("monthly_marketing_cost", "Monthly marketing cost", "float"),
    ("commission_rate", "Commission rate (0-1)", "float"),
    ("platform_fee_rate", "Platform fee rate (0-1)", "float"),
    ("initial_investment", "Initial investment", "float"),
)

MENU_LINES = (
    "1. Create new project",
    "2. Load project",
    "3. Save current project",
    "4. Edit a parameter",
    "5. Import projects from CSV",
    "6. Order volume forecast",
    "7. Cost and profit analysis (KPIs)",
    "8. Break-even and sensitivity analysis",
    "9. Export feasibility report (Markdown)",
    "0. Exit",
)


class Session:
    """Mutable state of one CLI session."""

    def __init__(self) -> None:
        self.project: Optional[Project] = None
        self.prediction: Optional[dict[str, Any]] = None
        self.analysis: Optional[dict[str, Any]] = None


def _input(prompt: str) -> str:
    return input(prompt).strip()


def _fmt_months(value: float) -> str:
    if value == float("inf"):
        return "Never"
    return f"{value:.1f} months"


def parse_categories(text: str) -> dict[str, float]:
    """Parse ``name:ratio,name:ratio`` into a dictionary."""
    result: dict[str, float] = {}
    for part in text.replace(";", ",").split(","):
        part = part.strip()
        if not part:
            continue
        if ":" not in part:
            raise ValueError(f"'{part}' must look like name:ratio")
        name, value = part.rsplit(":", 1)
        ratio = float(value)
        if ratio < 0 or ratio > 1:
            raise ValueError("Category ratios must be between 0 and 1.")
        result[name.strip()] = ratio
    if not result:
        raise ValueError("At least one category is required.")
    return result


def _format_categories(categories: dict[str, float]) -> str:
    return ",".join(f"{k}:{v:g}" for k, v in categories.items())


def _ask_text(label: str, default: Any) -> str:
    raw = _input(f"{label} [{default}]: ")
    return raw or str(default)


def _ask_float(attribute: str, label: str, default: float) -> float:
    while True:
        raw = _input(f"{label} [{default:g}]: ")
        if not raw:
            return float(default)
        try:
            value = float(raw)
        except ValueError:
            print("  Please enter a number.")
            continue
        message = check_range(attribute, value)
        if message:
            print(f"  {message}")
            continue
        return value


def _ask_categories(label: str, default: dict[str, float]) -> dict[str, float]:
    while True:
        raw = _input(f"{label} [{_format_categories(default)}]: ")
        if not raw:
            return dict(default)
        try:
            return parse_categories(raw)
        except ValueError as exc:
            print(f"  {exc}")


def _ask_value(attribute: str, label: str, kind: str, current: Any) -> Any:
    if kind == "text":
        return _ask_text(label, current)
    if kind == "float":
        return _ask_float(attribute, label, float(current))
    return _ask_categories(label, current)


def _show_validation(project: Project) -> bool:
    result = validate_project(project)
    for error in result["errors"]:
        print(f"  [ERROR] {error}")
    for warning in result["warnings"]:
        print(f"  [WARN]  {warning}")
    if not result["errors"] and not result["warnings"]:
        print("  Validation passed.")
    return not result["errors"]


def _require_project(session: Session) -> Optional[Project]:
    if session.project is None:
        print("No project is loaded. Create, load or import a project first.")
        return None
    return session.project


def _ensure_prediction(session: Session) -> dict[str, Any]:
    if session.prediction is None or session.analysis is None:
        session.prediction = predict_daily_orders(session.project)
    return session.prediction


def _ensure_analysis(session: Session) -> dict[str, Any]:
    prediction = _ensure_prediction(session)
    if session.analysis is None:
        session.analysis = analyze_costs_and_profits(session.project, prediction)
    return session.analysis


def _collect_project(base: Project) -> Project:
    print("Enter values; press Enter to keep the shown default.")
    name = _ask_text("Project (store) name", base.name)
    data = base.to_dict()
    for attribute, label, kind in FIELD_SPECS:
        data[attribute] = _ask_value(attribute, label, kind, getattr(base, attribute))
    data["name"] = name
    if name != base.name:
        data["file_path"] = ""
    return Project.from_dict(data)


def _cmd_new(session: Session) -> None:
    name = _ask_text("Project (store) name", "New Store")
    project = _collect_project(default_project(name))
    if not _show_validation(project):
        if _input("Validation errors found. Save anyway? (y/N): ").lower() != "y":
            print("Project discarded.")
            return
    session.project = project
    session.prediction = None
    session.analysis = None
    path = save_project(project)
    print(f"Project created and saved to {path}")


def _cmd_load(session: Session) -> None:
    files = list_project_files()
    if files:
        print("Available project files:")
        for index, path in enumerate(files, start=1):
            print(f"  {index}. {path.name}")
    else:
        print("No project files found in the projects directory.")
    choice = _input("Select a number or enter a file path (blank to cancel): ")
    if not choice:
        return
    target = files[int(choice) - 1] if choice.isdigit() and 0 < int(choice) <= len(files) else choice
    session.project = load_project(target)
    session.prediction = None
    session.analysis = None
    print(f"Loaded project '{session.project.name}' from {session.project.file_path}")
    _show_validation(session.project)


def _cmd_save(session: Session) -> None:
    project = _require_project(session)
    if project is None:
        return
    path = save_project(project)
    print(f"Project saved to {path}")


def _cmd_edit(session: Session) -> None:
    project = _require_project(session)
    if project is None:
        return
    for index, (attribute, label, _kind) in enumerate(FIELD_SPECS, start=1):
        print(f"  {index:2d}. {label} ({attribute}) = {getattr(project, attribute)}")
    choice = _input("Select parameter number (blank to cancel): ")
    if not choice.isdigit() or not 0 < int(choice) <= len(FIELD_SPECS):
        return
    attribute, label, kind = FIELD_SPECS[int(choice) - 1]
    new_value = _ask_value(attribute, label, kind, getattr(project, attribute))
    setattr(project, attribute, new_value)
    project = Project.from_dict(project.to_dict())
    session.project = project
    session.prediction = None
    session.analysis = None
    _show_validation(project)
    save_project(project)
    print("Parameter updated and project saved.")


def _cmd_import(session: Session) -> None:
    path = _ask_text("CSV file path", str(TEMPLATE_PATH))
    projects, record = import_projects_from_csv(path, TEMPLATE_PATH)
    print(f"Imported {record.record_count} record(s); skipped {record.skipped_rows} blank row(s).")
    if record.missing_columns:
        print(f"Columns not found (defaults used): {', '.join(record.missing_columns)}")
    if not projects:
        return
    for project in projects:
        saved = save_project(project)
        print(f"  Saved {project.name} -> {saved}")
    session.project = projects[0]
    session.prediction = None
    session.analysis = None
    print(f"Current project set to '{projects[0].name}'.")


def _cmd_forecast(session: Session) -> None:
    project = _require_project(session)
    if project is None:
        return
    prediction = predict_daily_orders(project)
    session.prediction = prediction
    session.analysis = None
    print("\nOrder volume forecast")
    print(f"  Exposure rate            : {prediction['exposure_rate'] * 100:.1f}%")
    print(f"  Exposed customers/day    : {prediction['exposed_customers']:.1f}")
    print(f"  In-store conversion rate : {prediction['in_store_conversion_rate'] * 100:.1f}%")
    print(f"  Order conversion rate    : {prediction['order_conversion_rate'] * 100:.1f}%")
    print(f"  Category influence factor: {prediction['category_influence_factor']:.2f}")
    print(f"  Platform subsidy rate    : {prediction['platform_subsidy_rate'] * 100:.1f}%")
    print(f"  Customer unit price      : {prediction['adjusted_avg_item_price']:.2f}")
    print(f"  Predicted daily orders   : {prediction['predicted_daily_orders']:.1f}")
    averages = prediction["period_averages"]
    print(f"  Weekday average orders   : {averages['weekday']:.1f}")
    print(f"  Weekend average orders   : {averages['weekend']:.1f}")
    print(f"  Holiday average orders   : {averages['holiday']:.1f}")
    print("  First 7 forecast days:")
    for curve in prediction["volume_curves"][:7]:
        print(f"    {curve['date']} {curve['periodType']:<8} {curve['orderVolume']:.1f}")


def _cmd_analysis(session: Session) -> None:
    project = _require_project(session)
    if project is None:
        return
    prediction = predict_daily_orders(project)
    session.prediction = prediction
    session.analysis = analyze_costs_and_profits(project, prediction)
    results = session.analysis
    print("\nKey performance indicators")
    print(f"  Average daily orders : {results['predicted_daily_orders']:.1f}")
    print(f"  Customer unit price  : {results['avg_item_price']:.2f}")
    print(f"  Gross profit margin  : {results['gross_profit_margin'] * 100:.1f}%")
    print(f"  Monthly net profit   : {results['net_profit']:,.2f}")
    print(f"  Payback period       : {_fmt_months(results['payback_period_months'])}")
    print(f"  Monthly revenue      : {results['monthly_revenue']:,.2f}")
    print(f"  Monthly fixed cost   : {results['monthly_fixed_cost']:,.2f}")
    print(f"  Monthly variable cost: {results['monthly_variable_cost']:,.2f}")


def _cmd_break_even(session: Session) -> None:
    project = _require_project(session)
    if project is None:
        return
    results = dict(_ensure_analysis(session))
    results.update(perform_sensitivity_analysis(project, results))
    session.analysis = results
    be_orders = results["break_even_daily_orders"]
    be_text = f"{be_orders:.1f} orders/day" if be_orders != float("inf") else "not reachable"
    print("\nBreak-even analysis")
    print(f"  Unit contribution     : {results['unit_contribution']:.2f}")
    print(f"  Break-even volume     : {be_text}")
    print(f"  Predicted volume      : {results['predicted_daily_orders']:.1f} orders/day")
    print("\nSensitivity ranking (net profit change for +10% in each factor)")
    for rank, (factor, score) in enumerate(results["sensitivity_analysis"], start=1):
        print(f"  {rank:2d}. {factor:<30} {score:+.2f}%")
    print("\nSuggestions")
    for suggestion in results["suggestions"]:
        print(f"  - {suggestion}")


def _cmd_export(session: Session) -> None:
    project = _require_project(session)
    if project is None:
        return
    results = _ensure_analysis(session)
    path = generate_md_report(project, results)
    print(f"Feasibility report written to {path}")
    print(f"Break-even chart written to {EVALUATION_DIR / (project.name + '_break_even_chart.png')}")


ACTIONS = {
    "1": _cmd_new,
    "2": _cmd_load,
    "3": _cmd_save,
    "4": _cmd_edit,
    "5": _cmd_import,
    "6": _cmd_forecast,
    "7": _cmd_analysis,
    "8": _cmd_break_even,
    "9": _cmd_export,
}


def _print_menu(session: Session) -> None:
    current = session.project.name if session.project else "none"
    print(f"\n=== Satellite Store Business Planning System (current project: {current}) ===")
    for line in MENU_LINES:
        print(line)


def main(argv: Optional[list[str]] = None) -> int:
    """Run the interactive menu loop. Returns the process exit code."""
    session = Session()
    while True:
        _print_menu(session)
        try:
            choice = _input("Select an option: ")
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        if choice == "0":
            return 0
        action = ACTIONS.get(choice)
        if action is None:
            print("Unknown option, please try again.")
            continue
        try:
            action(session)
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        except (ValueError, OSError, KeyError, IndexError) as exc:
            print(f"Error: {exc}")
