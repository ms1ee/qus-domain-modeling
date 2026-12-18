"""Interactive input helpers with validation for the command-line interface."""

from __future__ import annotations

from typing import Dict, Optional

from ..core.project_models import Project
from ..core.validation import NAME_PATTERN, parse_number


class InputCancelled(Exception):
    """Raised when standard input is closed."""


def read_line(prompt: str) -> str:
    try:
        return input(prompt)
    except EOFError as exc:
        raise InputCancelled("Input stream closed.") from exc


def ask_text(
    prompt: str,
    default: Optional[str] = None,
    required: bool = True,
    pattern=None,
    pattern_hint: str = "",
) -> str:
    while True:
        hint = f" [{default}]" if default not in (None, "") else ""
        raw = read_line(f"{prompt}{hint}: ").strip()
        if not raw and default not in (None, ""):
            raw = str(default)
        if not raw:
            if required:
                print("  This field is required.")
                continue
            return ""
        if pattern is not None and not pattern.match(raw):
            print(f"  Invalid value. {pattern_hint}")
            continue
        return raw


def ask_number(
    prompt: str,
    default: Optional[float] = None,
    lo: Optional[float] = None,
    hi: Optional[float] = None,
) -> float:
    """Ask for a number; accepts plain numbers or percentages such as '35%'."""
    while True:
        hint = f" [{default:g}]" if default is not None else ""
        raw = read_line(f"{prompt}{hint}: ").strip()
        if not raw:
            if default is not None:
                return float(default)
            print("  A value is required.")
            continue
        try:
            value = parse_number(raw)
        except ValueError:
            print("  Please enter a number (percentages such as 35% are accepted).")
            continue
        if lo is not None and value < lo:
            print(f"  Value must be at least {lo:g}.")
            continue
        if hi is not None and value > hi:
            print(f"  Value must be at most {hi:g}.")
            continue
        return value


def ask_categories() -> Dict[str, float]:
    """Collect category names and shares; shares must total 100%."""
    print("Enter category names and their share of sales (e.g. 60% or 0.6).")
    print("Leave the category name blank to finish.")
    while True:
        categories: Dict[str, float] = {}
        while True:
            name = read_line("  Category name (blank to finish): ").strip()
            if not name:
                break
            if name in categories:
                print("  Category already entered.")
                continue
            try:
                share = parse_number(read_line("  Share: "))
            except ValueError:
                print("  Please enter a number.")
                continue
            if not (0.0 < share <= 1.0):
                print("  Share must be greater than 0 and at most 100%.")
                continue
            categories[name] = share
        if not categories:
            print("  At least one category is required.")
            continue
        total = sum(categories.values())
        if abs(total - 1.0) > 0.01:
            print(f"  Shares total {total:.1%}; they must total 100%. Please re-enter.")
            continue
        return categories


def create_project_interactively() -> Project:
    """Prompt for all project inputs and return a Project."""
    print("\n--- Create a new project ---")
    name = ask_text(
        "Project name (letters, digits, spaces, _ or -)",
        pattern=NAME_PATTERN,
        pattern_hint="Use letters, digits, spaces, '_' or '-' only.",
    )
    print("\n[Geographic details]")
    city = ask_text("City")
    area = ask_text("Region / district")
    business_circle_type = ask_text(
        "Business district type (e.g. core commercial, office, university, tourist, residential, suburban)"
    )
    longitude = ask_number("Longitude", lo=-180, hi=180)
    latitude = ask_number("Latitude", lo=-90, hi=90)

    print("\n[Category composition]")
    categories = ask_categories()

    print("\n[Sales and demand]")
    avg_item_price = ask_number("Average item price", default=35.0, lo=5, hi=500)
    daily_customers = ask_number("Daily customers exposed to the store", default=800, lo=10, hi=50000)
    conversion_rate = ask_number("Order conversion rate (e.g. 45%)", default=0.45, lo=0.01, hi=1.0)

    print("\n[Cost parameters]")
    ingredient_cost_ratio = ask_number("Ingredient cost ratio (e.g. 33%)", default=0.33, lo=0.10, hi=0.60)
    packaging_cost_ratio = ask_number("Packaging cost ratio (e.g. 4%)", default=0.04, lo=0.0, hi=0.20)
    monthly_rent = ask_number("Monthly rent", default=20000, lo=0, hi=1000000)
    monthly_labor_cost = ask_number("Monthly core personnel salaries", default=30000, lo=0, hi=1000000)
    monthly_marketing_cost = ask_number("Monthly promotional expenses", default=3000, lo=0, hi=500000)
    commission_rate = ask_number("Commission rate (e.g. 2%)", default=0.02, lo=0.0, hi=0.30)
    platform_fee_rate = ask_number("Delivery platform fee rate (e.g. 10%)", default=0.10, lo=0.0, hi=0.30)
    initial_investment = ask_number("Initial investment", default=300000, lo=0, hi=100000000)

    print("\n[Simulation parameters]")
    platform_subsidy_rate = ask_number("Platform subsidy rate", default=0.05, lo=0.0, hi=0.50)
    price_elasticity = ask_number("Price elasticity coefficient", default=1.5, lo=0.1, hi=5.0)
    category_influence_factor = ask_number("Category influence factor", default=1.0, lo=0.5, hi=1.5)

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
        ingredient_cost_ratio=ingredient_cost_ratio,
        packaging_cost_ratio=packaging_cost_ratio,
        monthly_rent=monthly_rent,
        monthly_labor_cost=monthly_labor_cost,
        monthly_marketing_cost=monthly_marketing_cost,
        commission_rate=commission_rate,
        platform_fee_rate=platform_fee_rate,
        initial_investment=initial_investment,
        platform_subsidy_rate=platform_subsidy_rate,
        price_elasticity=price_elasticity,
        category_influence_factor=category_influence_factor,
    )
