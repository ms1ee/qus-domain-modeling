"""Cost structure, profitability, break-even and sensitivity analysis."""

from __future__ import annotations

import copy
from dataclasses import dataclass
from typing import Any, Dict, List, Sequence, Tuple

from ..core.project_models import DAYS_PER_MONTH, DEPRECIATION_MONTHS, Project
from .prediction_engine import category_diversity, clamp, predict_daily_orders

PAYBACK_CAP_MONTHS = 999.0
BREAK_EVEN_CAP_ORDERS = 1_000_000.0
SENSITIVITY_STEP = 0.10


@dataclass(frozen=True)
class CostTier:
    """Tier: monthly order threshold and the discount applied once it is reached."""

    threshold: float
    discount_rate: float


# Bulk-purchasing ingredient discounts (monthly order volume tiers).
INGREDIENT_TIERS: Tuple[CostTier, ...] = (CostTier(6000.0, 0.05), CostTier(3000.0, 0.03))
# Delivery-platform subsidy thresholds: platform fee reduced once volume is reached.
PLATFORM_FEE_TIERS: Tuple[CostTier, ...] = (CostTier(4500.0, 0.30), CostTier(3000.0, 0.15))

CATEGORY_COST_INDEX: Dict[str, float] = {
    "seafood": 1.30,
    "beef": 1.30,
    "meat": 1.25,
    "hotpot": 1.20,
    "vegetable": 0.85,
    "staple": 0.80,
    "rice": 0.80,
    "dessert": 0.90,
    "drink": 0.60,
    "beverage": 0.60,
}

# Entry-order list of parameters used for sensitivity analysis.
SENSITIVITY_PARAMETERS: Tuple[str, ...] = (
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
    "subsidy_rate",
    "price_elasticity",
    "category_influence_factor",
)


def customer_unit_price(project: Project) -> float:
    """Price the customer effectively pays after the platform subsidy."""
    subsidy = clamp(project.subsidy_rate, 0.0, 0.95)
    return project.avg_item_price * (1.0 - subsidy)


def _tier_discount(volume: float, tiers: Sequence[CostTier]) -> float:
    for tier in sorted(tiers, key=lambda t: t.threshold, reverse=True):
        if volume >= tier.threshold:
            return tier.discount_rate
    return 0.0


def _ratio(numerator: float, denominator: float) -> float:
    return numerator / denominator if denominator > 0 else 0.0


def _payback_months(investment: float, monthly_cash_flow: float) -> Tuple[float, bool]:
    if investment <= 0:
        return 0.0, True
    if monthly_cash_flow <= 0:
        return PAYBACK_CAP_MONTHS, False
    months = investment / monthly_cash_flow
    if months > PAYBACK_CAP_MONTHS:
        return PAYBACK_CAP_MONTHS, False
    return months, True


def _break_even_orders(fixed_daily: float, contribution: float) -> float:
    if contribution <= 0:
        return BREAK_EVEN_CAP_ORDERS
    return min(fixed_daily / contribution, BREAK_EVEN_CAP_ORDERS)


def _unit_economics(project: Project, daily_orders: float) -> Dict[str, float]:
    unit_price = customer_unit_price(project)
    monthly_orders = daily_orders * DAYS_PER_MONTH
    ingredient_discount = _tier_discount(monthly_orders, INGREDIENT_TIERS)
    platform_discount = _tier_discount(monthly_orders, PLATFORM_FEE_TIERS)

    # Food and packaging costs are driven by the list price; commissions by the amount paid.
    ingredient = project.avg_item_price * project.ingredient_cost_ratio * (1.0 - ingredient_discount)
    packaging = project.avg_item_price * project.packaging_cost_ratio
    commission = unit_price * project.commission_rate
    platform = unit_price * project.platform_fee_rate * (1.0 - platform_discount)
    variable = ingredient + packaging + commission + platform
    return {
        "unit_price": unit_price,
        "ingredient": ingredient,
        "packaging": packaging,
        "commission": commission,
        "platform_fee": platform,
        "variable": variable,
        "contribution": unit_price - variable,
        "ingredient_discount_rate": ingredient_discount,
        "platform_discount_rate": platform_discount,
    }


def _category_cost_index(category_name: str) -> float:
    text = category_name.lower()
    for keyword, index in CATEGORY_COST_INDEX.items():
        if keyword in text:
            return index
    return 1.0


def _category_contributions(project: Project, econ: Dict[str, float]) -> Dict[str, Dict[str, float]]:
    unit_price = econ["unit_price"]
    result: Dict[str, Dict[str, float]] = {}
    for name, proportion in project.categories.items():
        index = _category_cost_index(name)
        ingredient = project.avg_item_price * project.ingredient_cost_ratio * index * (
            1.0 - econ["ingredient_discount_rate"]
        )
        packaging = project.avg_item_price * project.packaging_cost_ratio * index
        commission = unit_price * project.commission_rate
        platform = unit_price * project.platform_fee_rate * (1.0 - econ["platform_discount_rate"])
        contribution = unit_price - (ingredient + packaging + commission + platform)
        result[name] = {
            "proportion": proportion,
            "unit_contribution": contribution,
            "margin_rate": _ratio(contribution, unit_price),
        }
    return result


def analyze_costs_and_profits(project: Project, prediction_results: Dict[str, Any]) -> Dict[str, Any]:
    """Compute unit economics, monthly profit, payback and break-even figures."""
    daily_orders = max(float(prediction_results["predicted_daily_orders"]), 0.0)
    econ = _unit_economics(project, daily_orders)
    unit_price = econ["unit_price"]
    contribution = econ["contribution"]

    depreciation_month = project.initial_investment / DEPRECIATION_MONTHS
    fixed_month = (
        project.monthly_rent
        + project.monthly_labor_cost
        + project.monthly_marketing_cost
        + depreciation_month
    )
    revenue_month = daily_orders * unit_price * DAYS_PER_MONTH
    variable_month = daily_orders * econ["variable"] * DAYS_PER_MONTH
    net_profit = revenue_month - variable_month - fixed_month

    cash_flow_month = net_profit + depreciation_month
    payback, achievable = _payback_months(project.initial_investment, cash_flow_month)

    gross_profit_margin = _ratio(unit_price - econ["ingredient"] - econ["packaging"], unit_price)
    fixed_daily = fixed_month / DAYS_PER_MONTH
    break_even_orders = _break_even_orders(fixed_daily, contribution)
    break_even_daily_revenue = break_even_orders * unit_price

    return {
        "predicted_daily_orders": daily_orders,
        "avg_item_price": project.avg_item_price,
        "customer_unit_price": unit_price,
        "gross_profit_margin": gross_profit_margin,
        "net_profit": net_profit,
        "payback_period_months": payback,
        "payback_achievable": achievable,
        "monthly_revenue": revenue_month,
        "monthly_variable_costs": variable_month,
        "monthly_fixed_costs": fixed_month,
        "monthly_depreciation": depreciation_month,
        "monthly_cash_flow": cash_flow_month,
        "variable_cost_per_order": econ["variable"],
        "contribution_per_order": contribution,
        "contribution_margin_rate": _ratio(contribution, unit_price),
        "ingredient_discount_rate": econ["ingredient_discount_rate"],
        "platform_discount_rate": econ["platform_discount_rate"],
        "cost_structure": {
            "fixed_monthly": {
                "rent": project.monthly_rent,
                "labor": project.monthly_labor_cost,
                "marketing": project.monthly_marketing_cost,
                "depreciation": depreciation_month,
            },
            "variable_per_order": {
                "ingredient": econ["ingredient"],
                "packaging": econ["packaging"],
                "commission": econ["commission"],
                "platform_fee": econ["platform_fee"],
            },
        },
        "labor_cost_ratio": _ratio(project.monthly_labor_cost, revenue_month),
        "rent_cost_ratio": _ratio(project.monthly_rent, revenue_month),
        "category_contribution": _category_contributions(project, econ),
        "break_even_daily_orders": break_even_orders,
        "break_even_daily_revenue": break_even_daily_revenue,
        "break_even_monthly_revenue": break_even_daily_revenue * DAYS_PER_MONTH,
        "margin_of_safety": _ratio(daily_orders - break_even_orders, daily_orders),
    }


def _net_profit_for(project: Project, parameter: str, value: float) -> float:
    variant = copy.copy(project)
    setattr(variant, parameter, value)
    prediction = predict_daily_orders(variant)
    return float(analyze_costs_and_profits(variant, prediction)["net_profit"])


def _build_suggestions(
    project: Project,
    analysis_results: Dict[str, Any],
    sensitivity: List[Tuple[str, float]],
) -> List[str]:
    candidates: List[str] = []

    ingredient_ratio = project.ingredient_cost_ratio
    if ingredient_ratio > 0.36:
        candidates.append(
            f"Ingredient cost ratio is {ingredient_ratio:.1%}, above the 36% benchmark: renegotiate "
            "supplier prices, tighten portion control and re-engineer high-cost dishes."
        )

    gross_margin = float(analysis_results["gross_profit_margin"])
    if gross_margin < 0.55:
        candidates.append(
            f"Gross profit margin is {gross_margin:.1%}, which is thin: review pricing of low-margin "
            "items and bundle high-margin products."
        )

    labor_ratio = float(analysis_results["labor_cost_ratio"])
    if labor_ratio > 0.25:
        candidates.append(
            f"Labor cost is {labor_ratio:.1%} of revenue: align shift scheduling with the weekday, "
            "weekend and holiday volume curves."
        )

    rent_ratio = float(analysis_results["rent_cost_ratio"])
    if rent_ratio > 0.12:
        candidates.append(
            f"Rent is {rent_ratio:.1%} of revenue: negotiate lease terms or improve traffic to "
            "dilute the rent burden."
        )

    payback = float(analysis_results["payback_period_months"])
    if not analysis_results.get("payback_achievable", True) or payback > 24:
        candidates.append(
            "Payback period is long or not reached: reduce the initial investment, cut fixed costs "
            "or raise order volume."
        )

    predicted = float(analysis_results["predicted_daily_orders"])
    break_even = float(analysis_results["break_even_daily_orders"])
    if predicted <= break_even * 1.2:
        candidates.append(
            f"Forecast volume ({predicted:.1f}/day) has little margin over break-even "
            f"({break_even:.1f}/day): invest in traffic acquisition and conversion campaigns."
        )

    platform_share = project.commission_rate + project.platform_fee_rate
    if platform_share > 0.25:
        candidates.append(
            f"Platform commission and fees total {platform_share:.1%}: grow direct-ordering and "
            "membership channels to reduce platform dependence."
        )

    if project.subsidy_rate > 0.08:
        candidates.append(
            f"Platform subsidy of {project.subsidy_rate:.1%} is a large share of price support: "
            "plan a path to reduce subsidy dependence."
        )

    if sensitivity:
        top_name, _ = max(sensitivity, key=lambda pair: abs(pair[1]))
        candidates.append(
            f"The most profit-sensitive factor is '{top_name}': give it priority in monthly "
            "monitoring and control."
        )

    if category_diversity(project.categories) < 0.5:
        candidates.append(
            "Category mix is concentrated: add complementary categories to lift in-store "
            "conversion and reduce single-category risk."
        )

    generic = [
        "Track conversion rate weekly by time period (weekday, weekend, holiday) and adjust promotions.",
        "Plan staffing peaks on weekends and holidays using the seasonal volume curves.",
        "Review marketing spend effectiveness monthly against order growth.",
    ]
    suggestions = candidates[:5]
    for item in generic:
        if len(suggestions) >= 3:
            break
        suggestions.append(item)
    return suggestions


def perform_sensitivity_analysis(project: Project, analysis_results: Dict[str, Any]) -> Dict[str, Any]:
    """Vary each parameter by +/-10% and measure the swing in monthly net profit.

    Returns:
        "sensitivity_analysis": list of (parameter name, profit swing) in entry order.
        "suggestions": 3-5 improvement suggestions.
    """
    sensitivity: List[Tuple[str, float]] = []
    for parameter in SENSITIVITY_PARAMETERS:
        base = float(getattr(project, parameter))
        if base != 0:
            low_value, high_value = base * (1.0 - SENSITIVITY_STEP), base * (1.0 + SENSITIVITY_STEP)
        else:
            low_value, high_value = 0.0, SENSITIVITY_STEP
        low_profit = _net_profit_for(project, parameter, low_value)
        high_profit = _net_profit_for(project, parameter, high_value)
        sensitivity.append((parameter, float(abs(high_profit - low_profit))))

    suggestions = _build_suggestions(project, analysis_results, sensitivity)
    return {"suggestions": suggestions, "sensitivity_analysis": sensitivity}
