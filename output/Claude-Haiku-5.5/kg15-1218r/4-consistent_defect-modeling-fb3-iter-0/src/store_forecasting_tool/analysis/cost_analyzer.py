"""Cost structure, contribution margin, break-even, profit and sensitivity analysis."""

from __future__ import annotations

import copy
from dataclasses import dataclass
from typing import Any, Dict, List, Sequence, Tuple

from ..core.project_models import DEFAULT_SUBSIDY_RATE
from ..core.validation import BENCHMARKS

DAYS_PER_MONTH = 30
EQUIPMENT_SHARE_OF_INVESTMENT = 0.6
DEPRECIATION_MONTHS = 36
MERCHANT_SUBSIDY_SHARE = 0.5
SENSITIVITY_SHIFT = 0.10
TARGET_PAYBACK_MONTHS = 24.0
SAFETY_MARGIN_TARGET = 0.20


@dataclass(frozen=True)
class TieredCostRule:
    """A cost discount that applies once daily orders reach a threshold."""

    threshold_volume: int
    discount_rate: float
    description: str


INGREDIENT_TIERS: Tuple[TieredCostRule, ...] = (
    TieredCostRule(0, 0.0, "Standard ingredient pricing"),
    TieredCostRule(300, 0.03, "Bulk purchasing discount on ingredients at 300+ daily orders"),
    TieredCostRule(500, 0.06, "Bulk purchasing discount on ingredients at 500+ daily orders"),
)

DELIVERY_TIERS: Tuple[TieredCostRule, ...] = (
    TieredCostRule(0, 0.0, "Standard delivery platform commission"),
    TieredCostRule(400, 0.10, "Delivery subsidy: commission reduced by 10% at 400+ daily orders"),
)

# Sensitivity factors in the same order as the parameters are entered in the CLI.
SENSITIVITY_FACTORS: Tuple[str, ...] = (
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
)

FACTOR_LABELS: Dict[str, str] = {
    "avg_item_price": "Average item price",
    "daily_customers": "Daily exposure traffic",
    "conversion_rate": "Conversion rate",
    "ingredient_cost_ratio": "Ingredient cost ratio",
    "packaging_cost_ratio": "Packaging cost ratio",
    "commission_rate": "Platform commission rate",
    "platform_fee_rate": "Platform fee rate",
    "monthly_rent": "Monthly rent",
    "monthly_labor_cost": "Monthly labor cost",
    "monthly_marketing_cost": "Monthly marketing cost",
}


def select_tier(rules: Sequence[TieredCostRule], volume: float) -> TieredCostRule:
    """Return the highest tier whose threshold is reached by the volume."""
    chosen = rules[0]
    for rule in rules:
        if volume >= rule.threshold_volume:
            chosen = rule
    return chosen


def build_cost_structure(project, daily_orders: float, subsidy_rate: float = None) -> Dict[str, Any]:
    """Compute the monthly cost structure and profitability for a daily order volume."""
    if subsidy_rate is None:
        subsidy_rate = float(getattr(project, "subsidy_rate", DEFAULT_SUBSIDY_RATE))
    daily_orders = float(daily_orders)
    price = float(project.avg_item_price)

    ingredient_tier = select_tier(INGREDIENT_TIERS, daily_orders)
    delivery_tier = select_tier(DELIVERY_TIERS, daily_orders)

    ingredient_ratio = float(project.ingredient_cost_ratio) * (1.0 - ingredient_tier.discount_rate)
    packaging_ratio = float(project.packaging_cost_ratio)
    commission_ratio = float(project.commission_rate) * (1.0 - delivery_tier.discount_rate)
    platform_ratio = float(project.platform_fee_rate)
    subsidy_ratio = float(subsidy_rate) * MERCHANT_SUBSIDY_SHARE

    variable_ratio = ingredient_ratio + packaging_ratio + commission_ratio + platform_ratio + subsidy_ratio
    unit_contribution = price * (1.0 - variable_ratio)
    contribution_margin_ratio = 1.0 - variable_ratio
    gross_profit_margin = 1.0 - ingredient_ratio - packaging_ratio

    monthly_orders = daily_orders * DAYS_PER_MONTH
    monthly_revenue = monthly_orders * price
    depreciation = float(project.initial_investment) * EQUIPMENT_SHARE_OF_INVESTMENT / DEPRECIATION_MONTHS
    fixed_costs = (
        float(project.monthly_rent)
        + float(project.monthly_labor_cost)
        + float(project.monthly_marketing_cost)
        + depreciation
    )
    variable_costs = monthly_revenue * variable_ratio
    monthly_net_profit = monthly_revenue - variable_costs - fixed_costs

    if unit_contribution > 0:
        break_even_monthly_orders = fixed_costs / unit_contribution
        break_even_daily_orders = break_even_monthly_orders / DAYS_PER_MONTH
        break_even_revenue = break_even_monthly_orders * price
    else:
        break_even_monthly_orders = -1.0
        break_even_daily_orders = -1.0
        break_even_revenue = -1.0

    investment = float(project.initial_investment)
    if investment <= 0:
        payback = 0.0
    elif monthly_net_profit > 0:
        payback = investment / monthly_net_profit
    else:
        payback = -1.0

    if daily_orders > 0 and break_even_daily_orders >= 0:
        margin_of_safety = (daily_orders - break_even_daily_orders) / daily_orders
    else:
        margin_of_safety = -1.0

    cost_breakdown = {
        "ingredient": round(monthly_revenue * ingredient_ratio, 2),
        "packaging": round(monthly_revenue * packaging_ratio, 2),
        "commission": round(monthly_revenue * commission_ratio, 2),
        "platform_fee": round(monthly_revenue * platform_ratio, 2),
        "platform_subsidy_share": round(monthly_revenue * subsidy_ratio, 2),
        "rent": round(float(project.monthly_rent), 2),
        "labor": round(float(project.monthly_labor_cost), 2),
        "marketing": round(float(project.monthly_marketing_cost), 2),
        "equipment_depreciation": round(depreciation, 2),
    }

    category_contributions = {
        str(name): round(float(share) * unit_contribution, 2)
        for name, share in project.categories.items()
    }

    return {
        "daily_orders": daily_orders,
        "subsidy_rate": float(subsidy_rate),
        "avg_item_price": price,
        "adjusted_unit_price": round(price * (1.0 - float(subsidy_rate)), 2),
        "variable_cost_ratio": variable_ratio,
        "unit_contribution": round(unit_contribution, 2),
        "contribution_margin_ratio": round(contribution_margin_ratio, 4),
        "gross_profit_margin": round(gross_profit_margin, 4),
        "monthly_orders": monthly_orders,
        "monthly_revenue": round(monthly_revenue, 2),
        "monthly_variable_costs": round(variable_costs, 2),
        "monthly_fixed_costs": round(fixed_costs, 2),
        "monthly_net_profit": round(monthly_net_profit, 2),
        "payback_period_months": round(payback, 2),
        "break_even_daily_orders": round(break_even_daily_orders, 2),
        "break_even_monthly_orders": round(break_even_monthly_orders, 2),
        "break_even_monthly_revenue": round(break_even_revenue, 2),
        "margin_of_safety": round(margin_of_safety, 4),
        "cost_breakdown": cost_breakdown,
        "category_contributions": category_contributions,
        "tier_notes": [ingredient_tier.description, delivery_tier.description],
    }


def analyze_costs_and_profits(project, prediction_results: Dict[str, Any]) -> Dict[str, Any]:
    """Analyse costs and profits for the predicted order volume."""
    daily = float(prediction_results["predicted_daily_orders"])
    subsidy_rate = float(
        prediction_results.get("subsidy_rate", getattr(project, "subsidy_rate", DEFAULT_SUBSIDY_RATE))
    )
    structure = build_cost_structure(project, daily, subsidy_rate)

    result: Dict[str, Any] = {
        "predicted_daily_orders": round(daily, 2),
        "avg_item_price": round(float(project.avg_item_price), 2),
        "gross_profit_margin": structure["gross_profit_margin"],
        "net_profit": structure["monthly_net_profit"],
        "payback_period_months": structure["payback_period_months"],
    }
    for key, value in structure.items():
        if key not in result:
            result[key] = value
    return result


def _build_suggestions(project, structure: Dict[str, Any], ranked: List[Tuple[str, float]]) -> List[str]:
    candidates: List[str] = []
    revenue = float(structure["monthly_revenue"])

    if revenue > 0:
        labor_ratio = float(project.monthly_labor_cost) / revenue
        rent_ratio = float(project.monthly_rent) / revenue
        labor_bm = BENCHMARKS["labor_cost_ratio"].industry_value
        rent_bm = BENCHMARKS["rent_cost_ratio"].industry_value
        if labor_ratio > labor_bm:
            candidates.append(
                f"Labor cost is {labor_ratio * 100:.1f}% of revenue against a {labor_bm * 100:.0f}% benchmark; "
                "optimise shift scheduling and cross-train core staff."
            )
        if rent_ratio > rent_bm:
            candidates.append(
                f"Rent is {rent_ratio * 100:.1f}% of revenue against a {rent_bm * 100:.0f}% benchmark; "
                "renegotiate the lease or consider a smaller footprint."
            )

    ing_bm = BENCHMARKS["ingredient_cost_ratio"].industry_value
    if float(project.ingredient_cost_ratio) > ing_bm:
        candidates.append(
            f"Ingredient cost ratio is {project.ingredient_cost_ratio * 100:.1f}% against a "
            f"{ing_bm * 100:.0f}% benchmark; standardise recipes, tender suppliers and use bulk purchasing tiers."
        )

    com_bm = BENCHMARKS["commission_rate"].industry_value
    if float(project.commission_rate) > com_bm:
        candidates.append(
            f"Platform commission is {project.commission_rate * 100:.1f}% against a "
            f"{com_bm * 100:.0f}% benchmark; shift more orders to self-operated channels and private traffic."
        )

    conv_bm = BENCHMARKS["conversion_rate"].industry_value
    if float(project.conversion_rate) < conv_bm:
        candidates.append(
            f"Conversion rate is {project.conversion_rate * 100:.1f}% against a "
            f"{conv_bm * 100:.0f}% benchmark; improve conversion with menu bundles and a better category mix."
        )

    payback = float(structure["payback_period_months"])
    if payback < 0 or payback > TARGET_PAYBACK_MONTHS:
        candidates.append(
            "Payback period exceeds the 24-month target or is not recoverable; "
            "reduce fixed costs or raise order volume."
        )

    margin = float(structure["margin_of_safety"])
    if margin < SAFETY_MARGIN_TARGET:
        candidates.append(
            f"Margin of safety is {margin * 100:.1f}%, below the {SAFETY_MARGIN_TARGET * 100:.0f}% target; "
            "build volume through promotions and loyalty programmes."
        )

    if ranked:
        top_name = ranked[0][0]
        candidates.append(
            f"{FACTOR_LABELS.get(top_name, top_name)} is the most sensitive profit driver; "
            "monitor it weekly and set a control range."
        )

    if float(structure["subsidy_rate"]) > 0:
        candidates.append(
            f"Platform subsidy of {structure['subsidy_rate'] * 100:.1f}% lowers the customer price; "
            "review promotion return on investment regularly."
        )

    fallbacks = [
        "Track weekly KPIs (orders, unit price, conversion) against the forecast and adjust staffing accordingly.",
        "Review the menu price architecture to protect the average item price.",
        "Benchmark cost ratios against peer stores every quarter.",
    ]

    suggestions: List[str] = []
    for text in candidates:
        if text not in suggestions:
            suggestions.append(text)
        if len(suggestions) == 5:
            break
    for text in fallbacks:
        if len(suggestions) >= 3:
            break
        if text not in suggestions:
            suggestions.append(text)
    return suggestions[:5]


def perform_sensitivity_analysis(project, analysis_results: Dict[str, Any]) -> Dict[str, Any]:
    """Rank profit drivers by impact and generate improvement suggestions.

    Each factor is moved by +/-10%; the impact is half the spread of monthly
    net profit between the two scenarios. Traffic and conversion also move
    the forecast order volume proportionally.
    """
    daily = float(analysis_results["predicted_daily_orders"])
    subsidy_rate = float(
        analysis_results.get("subsidy_rate", getattr(project, "subsidy_rate", DEFAULT_SUBSIDY_RATE))
    )
    base_structure = build_cost_structure(project, daily, subsidy_rate)

    impacts: List[Tuple[str, float]] = []
    for attribute in SENSITIVITY_FACTORS:
        base_value = float(getattr(project, attribute))
        nets: Dict[str, float] = {}
        for direction, multiplier in (("up", 1.0 + SENSITIVITY_SHIFT), ("down", 1.0 - SENSITIVITY_SHIFT)):
            clone = copy.copy(project)
            setattr(clone, attribute, base_value * multiplier)
            orders = daily
            if attribute in ("daily_customers", "conversion_rate"):
                orders = daily * multiplier
            nets[direction] = build_cost_structure(clone, orders, subsidy_rate)["monthly_net_profit"]
        impacts.append((attribute, abs(nets["up"] - nets["down"]) / 2.0))

    ranked = sorted(impacts, key=lambda item: item[1], reverse=True)
    sensitivity = [(name, round(value, 2)) for name, value in ranked]
    suggestions = _build_suggestions(project, base_structure, ranked)
    return {"suggestions": suggestions, "sensitivity_analysis": sensitivity}
