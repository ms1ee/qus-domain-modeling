"""Interactive input helpers for project creation and parameter adjustment."""

from __future__ import annotations

from typing import Dict, Optional

from ..core.project_models import Project
from ..core.validation import VALIDATION_RULES, validate_project


def prompt_text(label: str, default: Optional[str] = None) -> str:
    """Prompt for a non-empty text value."""
    while True:
        suffix = f" [{default}]" if default else ""
        raw = input(f"{label}{suffix}: ").strip()
        if raw:
            return raw
        if default is not None:
            return default
        print("This field is required.")


def prompt_yes_no(label: str, default: bool = False) -> bool:
    """Prompt for a yes/no answer."""
    hint = "Y/n" if default else "y/N"
    while True:
        raw = input(f"{label} ({hint}): ").strip().lower()
        if raw == "":
            return default
        if raw in ("y", "yes"):
            return True
        if raw in ("n", "no"):
            return False
        print("Please answer y or n.")


def prompt_number(
    label: str,
    rule: Optional[str] = None,
    default: Optional[float] = None,
    percent: bool = False,
) -> float:
    """Prompt for a number, optionally as a percentage, and range-check it.

    When ``percent`` is True the user types a percentage (e.g. 35) and the
    returned value is a fraction (0.35). Defaults are shown in the same units
    the user types.
    """
    unit = " (%)" if percent else ""
    while True:
        suffix = f" [{default}]" if default is not None else ""
        raw = input(f"{label}{unit}{suffix}: ").strip()
        if raw == "" and default is not None:
            return default / 100.0 if percent else float(default)
        try:
            value = float(raw.replace(",", ""))
        except ValueError:
            print("Please enter a valid number.")
            continue
        if percent:
            value = value / 100.0
        if rule is not None and rule in VALIDATION_RULES:
            checker = VALIDATION_RULES[rule]
            if checker.min_value is not None and value < checker.min_value:
                print(f"Value must be at least {checker.min_value}. {checker.consistency_prompt}")
                continue
            if checker.max_value is not None and value > checker.max_value:
                print(f"Value must be at most {checker.max_value}. {checker.consistency_prompt}")
                continue
        return value


def prompt_categories() -> Dict[str, float]:
    """Prompt for category names and proportions until a blank name is entered."""
    while True:
        print("Enter the category composition. Leave the name blank to finish.")
        categories: Dict[str, float] = {}
        while True:
            name = input("Category name (blank to finish): ").strip()
            if not name:
                break
            if name in categories:
                print("This category has already been entered.")
                continue
            categories[name] = prompt_number(f"Sales proportion of '{name}'", percent=True)
        if not categories:
            print("At least one category is required.")
            continue
        total = sum(categories.values())
        if abs(total - 1.0) > 0.005:
            print(f"Warning: category proportions total {total * 100:.1f}%.")
            if prompt_yes_no("Normalise the proportions to 100%?", True):
                categories = {key: value / total for key, value in categories.items()}
        return categories


def _print_review(report: Dict[str, list]) -> None:
    for message in report["errors"]:
        print(f"ERROR: {message}")
    for message in report["warnings"]:
        print(f"WARNING: {message}")
    for message in report["benchmarks"]:
        print(f"BENCHMARK: {message}")


def create_project_interactively() -> Project:
    """Collect all project inputs in the fixed input order and validate them."""
    print("\n--- New store project ---")
    name = prompt_text("Store name")
    city = prompt_text("City")
    area = prompt_text("Region / area")
    business_circle_type = prompt_text(
        "Business district type (e.g. office, mall, residential, school, street, scenic, transport)"
    )
    longitude = prompt_number("Longitude", "longitude", default=0.0)
    latitude = prompt_number("Latitude", "latitude", default=0.0)
    categories = prompt_categories()
    avg_item_price = prompt_number("Average item price (CNY)", "avg_item_price")
    daily_customers = prompt_number("Daily exposed customers (traffic)", "daily_customers")
    conversion_rate = prompt_number("Order conversion rate", "conversion_rate", percent=True)
    ingredient_cost_ratio = prompt_number(
        "Ingredient cost ratio (% of revenue)", "ingredient_cost_ratio", percent=True
    )
    packaging_cost_ratio = prompt_number(
        "Packaging cost ratio (% of revenue)", "packaging_cost_ratio", percent=True
    )
    monthly_rent = prompt_number("Monthly rent (CNY)", "monthly_rent")
    monthly_labor_cost = prompt_number("Monthly labor cost (CNY)", "monthly_labor_cost")
    monthly_marketing_cost = prompt_number(
        "Monthly marketing cost (CNY)", "monthly_marketing_cost"
    )
    commission_rate = prompt_number(
        "Platform commission rate (% of revenue)", "commission_rate", percent=True
    )
    platform_fee_rate = prompt_number(
        "Platform fee rate (% of revenue)", "platform_fee_rate", percent=True
    )
    initial_investment = prompt_number("Initial investment (CNY)", "initial_investment")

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
    )

    report = validate_project(project)
    print("\n--- Validation review ---")
    _print_review(report)
    if not report["errors"] and not report["warnings"]:
        print("No validation issues found.")
    if report["errors"]:
        if prompt_yes_no("Errors were found. Re-enter the whole project?", True):
            return create_project_interactively()
    return project


def adjust_simulation_parameters(project: Project) -> None:
    """Adjust subsidy rate, price elasticity and category influence factors."""
    print("\n--- Simulation parameters ---")
    print(f"Platform subsidy rate: {project.subsidy_rate * 100:.2f}%")
    print(f"Price elasticity coefficient: {project.price_elasticity:.2f}")
    project.subsidy_rate = prompt_number(
        "Platform subsidy rate", "subsidy_rate", default=round(project.subsidy_rate * 100, 4), percent=True
    )
    project.price_elasticity = prompt_number(
        "Price elasticity coefficient", "price_elasticity", default=project.price_elasticity
    )
    if not project.categories:
        print("No categories defined; category influence factors are not applicable.")
        return
    for name in project.categories:
        current = project.category_influence.get(name, 1.0)
        project.category_influence[name] = prompt_number(
            f"Category influence factor for '{name}'", default=current
        )
