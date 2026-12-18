"""Console wizard for creating and editing project inputs with benchmark defaults."""

from __future__ import annotations

from ..core.config import (
    BENCHMARKS,
    CATEGORY_TOLERANCE,
    DISTRICT_EXPOSURE,
    RATE_FIELDS,
)
from ..core.project_models import Project
from .input_handler import ask_choice, ask_float, ask_nonempty

METRIC_LABELS = {
    "longitude": "Longitude",
    "latitude": "Latitude",
    "avg_item_price": "Average item price (CNY)",
    "daily_customers": "Daily passing customers in catchment",
    "conversion_rate": "In-store conversion rate",
    "ingredient_cost_ratio": "Ingredient cost ratio",
    "packaging_cost_ratio": "Packaging cost ratio",
    "monthly_rent": "Monthly rent (CNY)",
    "monthly_labor_cost": "Monthly labor cost (CNY)",
    "monthly_marketing_cost": "Monthly marketing cost (CNY)",
    "commission_rate": "Platform commission rate",
    "platform_fee_rate": "Platform fee rate",
    "initial_investment": "Initial investment (CNY)",
}


def ask_percent(prompt: str, low: float, high: float, default: float | None) -> float:
    """Ask a percentage and return a decimal."""
    default_pct = None if default is None else round(default * 100, 4)
    pct = ask_float(f"{prompt} (%)", low * 100, high * 100, default_pct)
    return pct / 100.0


def ask_metric(metric: str, default: float | None = None) -> float:
    """Ask a value for a benchmarked metric, showing its valid range and benchmark."""
    low, high, benchmark = BENCHMARKS[metric]
    label = METRIC_LABELS.get(metric, metric)
    if default is None:
        default = benchmark
    if metric in RATE_FIELDS:
        return ask_percent(label, low, high, default)
    return ask_float(label, low, high, default)


def collect_categories(existing: dict | None = None) -> dict:
    """Collect category names and proportions; proportions must total 100%."""
    existing = existing or {}
    count = int(ask_float("Number of categories (1-10)", 1, 10, float(len(existing) or 3)))
    existing_items = list(existing.items())
    while True:
        pairs: list[tuple[str, float]] = []
        for index in range(count):
            if index < len(existing_items):
                default_name, default_ratio = existing_items[index]
                default_pct = round(default_ratio * 100, 4)
            else:
                default_name, default_pct = f"Category{index + 1}", round(100.0 / count, 4)
            name = ask_nonempty(f"Category {index + 1} name", default_name)
            pct = ask_float(f"Category {index + 1} share (%)", 0, 100, default_pct)
            pairs.append((name, pct / 100.0))
        names = [name for name, _ in pairs]
        total = sum(ratio for _, ratio in pairs)
        if len(set(names)) == len(names) and abs(total - 1.0) <= CATEGORY_TOLERANCE:
            return dict(pairs)
        print("  Category names must be unique and shares must total 100%. Please re-enter.")
        existing_items = pairs


def collect_project(existing: Project | None = None) -> Project:
    """Interactively collect all project inputs."""
    print("\n-- New project input (press Enter to accept defaults) --")
    name = ask_nonempty("Project (store) name", existing.name if existing else None)
    city = ask_nonempty("City", existing.city if existing else None)
    area = ask_nonempty("Region (area)", existing.area if existing else None)

    circle_options = sorted(DISTRICT_EXPOSURE)
    print("Business district type:")
    circle_index = ask_choice("Select business district type", circle_options)
    circle = circle_options[circle_index]

    categories = collect_categories(existing.categories if existing else None)

    longitude = ask_metric("longitude", existing.longitude if existing else 116.0)
    latitude = ask_metric("latitude", existing.latitude if existing else 39.9)
    avg_item_price = ask_metric("avg_item_price", existing.avg_item_price if existing else None)
    daily_customers = ask_metric("daily_customers", existing.daily_customers if existing else None)
    conversion_rate = ask_metric("conversion_rate", existing.conversion_rate if existing else None)
    ingredient_cost_ratio = ask_metric(
        "ingredient_cost_ratio", existing.ingredient_cost_ratio if existing else None
    )
    packaging_cost_ratio = ask_metric(
        "packaging_cost_ratio", existing.packaging_cost_ratio if existing else None
    )
    monthly_rent = ask_metric("monthly_rent", existing.monthly_rent if existing else None)
    monthly_labor_cost = ask_metric(
        "monthly_labor_cost", existing.monthly_labor_cost if existing else None
    )
    monthly_marketing_cost = ask_metric(
        "monthly_marketing_cost", existing.monthly_marketing_cost if existing else None
    )
    commission_rate = ask_metric("commission_rate", existing.commission_rate if existing else None)
    platform_fee_rate = ask_metric("platform_fee_rate", existing.platform_fee_rate if existing else None)
    initial_investment = ask_metric(
        "initial_investment", existing.initial_investment if existing else None
    )

    project = Project(
        name=name,
        city=city,
        area=area,
        business_circle_type=circle,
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
    if existing is not None:
        project.subsidy_rate = existing.subsidy_rate
        project.price_elasticity = existing.price_elasticity
        project.category_factor = existing.category_factor
    return project
