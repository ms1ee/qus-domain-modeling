"""Interactive command-line interface."""

from __future__ import annotations

import json
import math
from typing import Dict, List, Optional

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.project_models import (
    PROJECTS_DIR,
    TEMPLATE_PATH,
    Project,
    import_projects_from_csv,
    list_project_files,
    load_project,
    save_project,
)
from ..core.validation import RANGE_RULES, compare_with_benchmarks, validate_project
from .report_generator import generate_md_report

MENU = """
==== Satellite Store Business Planning and Forecasting ====
 1. Create a new project
 2. Load a project (JSON)
 3. Save current project (JSON)
 4. Import projects from CSV (template)
 5. Adjust forecast parameters (subsidy, elasticity, category influence)
 6. Run forecast and show KPIs
 7. Export feasibility report (Markdown)
 8. Show current project summary
 0. Quit
"""


def _ask(prompt: str, default: Optional[str] = None) -> str:
    suffix = f" [{default}]" if default not in (None, "") else ""
    try:
        raw = input(f"{prompt}{suffix}: ").strip()
    except EOFError as exc:
        raise SystemExit("\nInput closed. Exiting.") from exc
    if raw == "" and default is not None:
        return str(default)
    return raw


def _ask_number(label: str, field: str, default: Optional[float] = None) -> float:
    low, high, message = RANGE_RULES[field]
    default_text = None if default is None else f"{default:g}"
    while True:
        raw = _ask(f"{label} ({low:g} to {high:g})", default_text)
        try:
            value = float(raw)
        except ValueError:
            print("  Please enter a number.")
            continue
        if not math.isfinite(value):
            print("  Please enter a finite number.")
            continue
        if low <= value <= high:
            return value
        print(f"  Out of range. {message}")


def _ask_categories() -> Dict[str, float]:
    print("Enter category names and their proportions (they must sum to 1.00).")
    print("Use three-level names such as 'Meals > Rice > Fried'. Leave the name empty to finish.")
    categories: Dict[str, float] = {}
    while True:
        total = sum(categories.values())
        name = _ask(f"Category name (running total {total:.2f})")
        if not name:
            if categories:
                break
            print("  At least one category is required.")
            continue
        while True:
            try:
                share = float(_ask(f"Proportion of '{name}' (0 to 1)"))
            except ValueError:
                print("  Please enter a number.")
                continue
            if 0.0 <= share <= 1.0:
                break
            print("  Proportion must be between 0 and 1.")
        categories[name] = share
        if sum(categories.values()) > 1.0 + 1e-9:
            print("  Warning: proportions now exceed 1.00.")
    return categories


def _collect_project() -> Project:
    print("\n-- Enter project data --")
    name = _ask("Store name") or "store"
    city = _ask("City")
    area = _ask("Region")
    business_circle_type = _ask("Business district type (e.g. commercial, office, residential, transport hub)")
    longitude = _ask_number("Longitude", "longitude")
    latitude = _ask_number("Latitude", "latitude")
    categories = _ask_categories()
    avg_item_price = _ask_number("Average item price (CNY)", "avg_item_price")
    daily_customers = _ask_number("Daily customer traffic", "daily_customers")
    conversion_rate = _ask_number("Order conversion rate (fraction)", "conversion_rate")
    ingredient = _ask_number("Ingredient cost ratio (fraction of revenue)", "ingredient_cost_ratio")
    packaging = _ask_number("Packaging cost ratio (fraction of revenue)", "packaging_cost_ratio")
    rent = _ask_number("Monthly rent (CNY)", "monthly_rent")
    labor = _ask_number("Monthly labor cost (CNY)", "monthly_labor_cost")
    marketing = _ask_number("Monthly marketing cost (CNY)", "monthly_marketing_cost")
    commission = _ask_number("Platform commission rate (fraction)", "commission_rate")
    platform_fee = _ask_number("Platform fee rate (fraction)", "platform_fee_rate")
    investment = _ask_number("Initial investment (CNY)", "initial_investment")
    subsidy = _ask_number("Platform subsidy rate (fraction)", "subsidy_rate", 0.05)
    elasticity = _ask_number("Price elasticity coefficient", "price_elasticity", 1.5)
    category_influence = _ask_number("Category influence factor", "category_influence", 1.0)
    return Project(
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
        ingredient_cost_ratio=ingredient,
        packaging_cost_ratio=packaging,
        monthly_rent=rent,
        monthly_labor_cost=labor,
        monthly_marketing_cost=marketing,
        commission_rate=commission,
        platform_fee_rate=platform_fee,
        initial_investment=investment,
        subsidy_rate=subsidy,
        price_elasticity=elasticity,
        category_influence=category_influence,
    )


def _print_validation(project: Project) -> List[str]:
    report = validate_project(project)
    for err in report["errors"]:
        print(f"  ERROR: {err}")
    for warn in report["warnings"]:
        print(f"  WARNING: {warn}")
    return report["errors"]


def _create_project() -> Project:
    while True:
        project = _collect_project()
        print("\nValidating inputs ...")
        errors = _print_validation(project)
        if not errors:
            print("  Inputs are valid.")
            return project
        if _ask("Re-enter the project data? (y/n)", "y").lower().startswith("y"):
            continue
        print("  Keeping the project with validation errors; results may be unreliable.")
        return project


def _run_analysis(project: Project) -> Dict[str, object]:
    prediction = predict_daily_orders(project)
    analysis = analyze_costs_and_profits(project, prediction)
    analysis.update(perform_sensitivity_analysis(project, analysis))
    return analysis


def _fmt_months(value: float) -> str:
    return f"{value:.1f} months" if math.isfinite(value) else "never (no payback)"


def _print_kpis(project: Project) -> None:
    prediction = predict_daily_orders(project)
    analysis = _run_analysis(project)
    print(f"\n==== KPIs for '{project.name}' ====")
    print(f"  Average daily order volume : {analysis['predicted_daily_orders']:.1f} orders")
    print(f"  Customer unit price        : {analysis['avg_item_price']:.2f}")
    print(f"  Gross profit margin        : {analysis['gross_profit_margin']:.1%}")
    print(f"  Net profit (monthly)       : {analysis['net_profit']:,.0f}")
    print(f"  Payback period             : {_fmt_months(analysis['payback_period_months'])}")
    print(f"  Break-even volume          : {analysis['break_even_daily_orders']:.1f} orders/day"
          if math.isfinite(analysis["break_even_daily_orders"]) else "  Break-even volume          : n/a")
    print("\n  Order volume fluctuation curves:")
    for period, value in prediction["fluctuation_curves"].items():  # type: ignore[union-attr]
        print(f"    {period:<8}: {value:.1f} orders/day")
    print("\n  Sensitivity ranking (impact of +10% change on monthly net profit):")
    for rank, (name, impact) in enumerate(analysis["sensitivity_analysis"], start=1):  # type: ignore[union-attr]
        print(f"    {rank:>2}. {name:<30} {impact:,.0f}")
    print("\n  Benchmark comparison:")
    metrics = {
        "ingredient_cost_ratio": project.ingredient_cost_ratio,
        "packaging_cost_ratio": project.packaging_cost_ratio,
        "commission_rate": project.commission_rate,
        "platform_fee_rate": project.platform_fee_rate,
        "gross_profit_margin": analysis["gross_profit_margin"],
        "labor_cost_ratio": analysis["labor_cost_ratio"],
        "rent_cost_ratio": analysis["rent_cost_ratio"],
    }
    for row in compare_with_benchmarks(metrics):
        print(f"    {row['metric']:<24} {row['value']:.1%} vs {row['benchmark']:.1%} -> {row['status']}")
    print("\n  Improvement suggestions:")
    for i, tip in enumerate(analysis["suggestions"], start=1):  # type: ignore[union-attr]
        print(f"    {i}. {tip}")


def _print_summary(project: Project) -> None:
    print(f"\nProject: {project.name} ({project.city}, {project.area}, {project.business_circle_type})")
    print(f"  Location: lat {project.latitude}, lon {project.longitude}")
    print(f"  Categories: {json.dumps(project.categories, ensure_ascii=False)}")
    print(f"  Avg price {project.avg_item_price}, traffic {project.daily_customers}, "
          f"conversion {project.conversion_rate:.1%}")
    print(f"  Subsidy {project.subsidy_rate:.1%}, elasticity {project.price_elasticity}, "
          f"category influence {project.category_influence}")
    print(f"  File: {project.file_path or '(not saved)'}")


def _require(project: Optional[Project]) -> Project:
    if project is None:
        raise ValueError("No project loaded. Create, load or import a project first.")
    return project


def _load_action() -> Optional[Project]:
    files = list_project_files()
    if files:
        print("Saved projects:")
        for i, path in enumerate(files, start=1):
            print(f"  {i}. {path.name}")
    choice = _ask("Enter a project number or file path")
    if not choice:
        return None
    if choice.isdigit() and files and 1 <= int(choice) <= len(files):
        path = files[int(choice) - 1]
    else:
        path = choice
    project = load_project(path)
    print(f"Loaded project '{project.name}' from {project.file_path}")
    return project


def _import_action() -> Optional[Project]:
    path = _ask("CSV file path", str(TEMPLATE_PATH))
    projects = import_projects_from_csv(path)
    if not projects:
        print("No project rows found in the CSV file.")
        return None
    print(f"Imported {len(projects)} project(s). Extracted key metrics:")
    for project in projects:
        errors = validate_project(project)["errors"]
        status = "OK" if not errors else f"{len(errors)} validation issue(s)"
        print(f"  - {project.name}: price {project.avg_item_price:.2f}, "
              f"traffic {project.daily_customers:.0f}, conversion {project.conversion_rate:.1%}, "
              f"ingredient {project.ingredient_cost_ratio:.1%}, investment {project.initial_investment:,.0f} "
              f"[{status}]")
        save_project(project)
    print(f"Projects saved under {PROJECTS_DIR}")
    return projects[0]


def _adjust_action(project: Project) -> None:
    project.subsidy_rate = _ask_number("Platform subsidy rate", "subsidy_rate", project.subsidy_rate)
    project.price_elasticity = _ask_number("Price elasticity coefficient", "price_elasticity",
                                           project.price_elasticity)
    project.category_influence = _ask_number("Category influence factor", "category_influence",
                                             project.category_influence)
    print("Forecast parameters updated.")


def _export_action(project: Project) -> None:
    analysis = _run_analysis(project)
    path = generate_md_report(project, analysis)
    print(f"Feasibility report written to: {path}")


def main(argv: Optional[List[str]] = None) -> int:
    current: Optional[Project] = None
    while True:
        print(MENU)
        try:
            choice = _ask("Select an option", "")
            if choice in ("0", "q", "Q", "quit", "exit"):
                print("Goodbye.")
                return 0
            if choice == "1":
                current = _create_project()
                print(f"Project '{current.name}' created. Save it with option 3 if needed.")
            elif choice == "2":
                loaded = _load_action()
                current = loaded or current
            elif choice == "3":
                project = _require(current)
                path = save_project(project)
                print(f"Project saved to {path}")
            elif choice == "4":
                imported = _import_action()
                current = imported or current
            elif choice == "5":
                _adjust_action(_require(current))
            elif choice == "6":
                _print_kpis(_require(current))
            elif choice == "7":
                _export_action(_require(current))
            elif choice == "8":
                _print_summary(_require(current))
            else:
                print("Unknown option.")
        except SystemExit:
            raise
        except KeyboardInterrupt:
            print("\nInterrupted.")
            return 130
        except (ValueError, FileNotFoundError, KeyError, json.JSONDecodeError, OSError) as exc:
            print(f"Error: {exc}")
