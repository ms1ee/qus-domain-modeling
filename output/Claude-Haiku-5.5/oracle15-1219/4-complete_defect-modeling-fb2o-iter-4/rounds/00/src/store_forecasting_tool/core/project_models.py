"""Domain data models for store projects."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict


@dataclass
class ForecastModel:
    """Adjustable parameters of the order volume forecasting engine."""

    platform_subsidy_rate: float = 0.05
    price_elasticity_coefficient: float = 1.5
    category_influence_factor: float = 1.0


@dataclass
class TieredCostRule:
    """A volume-based cost rule, e.g. bulk ingredient discounts.

    rule_type is either "ingredient_bulk" (discountRate is a relative discount
    applied to the ingredient cost ratio) or "delivery_subsidy" (discountRate is
    an absolute reduction applied to the commission rate).
    """

    threshold_volume: float
    discount_rate: float
    rule_type: str


@dataclass
class Project:
    """A chain store project with location, category, cost and investment data."""

    name: str
    city: str
    area: str
    business_circle_type: str
    longitude: float
    latitude: float
    categories: Dict[str, float]
    avg_item_price: float
    daily_customers: float
    conversion_rate: float
    ingredient_cost_ratio: float
    packaging_cost_ratio: float
    monthly_rent: float
    monthly_labor_cost: float
    monthly_marketing_cost: float
    commission_rate: float
    platform_fee_rate: float
    initial_investment: float
    forecast_model: ForecastModel = field(default_factory=ForecastModel)
    file_path: str = ""
    created_at: str = ""
    updated_at: str = ""


def parse_category_text(text: str) -> Dict[str, float]:
    """Parse ``"Rice:0.5,Noodles:0.3;Drinks:0.2"`` into a category ratio dict."""
    normalised = str(text).replace(";", ",").replace("|", ",")
    result: Dict[str, float] = {}
    for part in normalised.split(","):
        part = part.strip()
        if not part:
            continue
        if ":" not in part:
            raise ValueError(f"category '{part}' must use the name:ratio format")
        name, ratio_text = part.rsplit(":", 1)
        name = name.strip()
        if not name:
            raise ValueError(f"category '{part}' has an empty name")
        try:
            ratio = float(ratio_text)
        except ValueError as exc:
            raise ValueError(f"category '{part}' has an invalid ratio") from exc
        result[name] = ratio
    if not result:
        raise ValueError("at least one category is required")
    return result
