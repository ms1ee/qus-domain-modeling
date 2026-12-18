"""Cost structure, contribution margin, profit, break-even and sensitivity analysis."""

from __future__ import annotations

import copy
import math
from typing import Any, Dict, List, Mapping, Optional, Tuple

from ..core.project_models import DEFAULT_PLATFORM_SUBSIDY_RATE
from .prediction_engine import predict_daily_orders

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36
BREAK_EVEN_SCENARIO_COUNT = 10
SENSITIVITY_SHOCK = 0.10

# Tiered cost structures: (monthly order threshold, rate)
INGREDIENT_DISCOUNT_TIERS = ((6000.0, 0.08), (3000.0, 0.05), (1000.0, 0.02))
PLATFORM_FEE_REBATE_TIERS = ((4500.0, 0.01),)

# Entry order of the parameters used for sensitivity ranking.
SENSITIVITY_FACTORS = (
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
    "platform_subsidy_rate",
    "price_elasticity",
    "category_influence_factor",
)

FIXED_COST_ITEMS = ("rent", "labor", "marketing", "depreciation")
VARIABLE_COST_ITEMS = ("ingredient", "packaging", "commission", "platform_fee")


def _tier_rate(volume: float, tiers) -> float:
    for threshold, rate in sorted(tiers, key=lambda tier: tier[0], reverse=True):
        if volume >= threshold:
            return rate
    return 0.0


def _safe_ratio(numerator: float, denominator: float) -> float:
    return numerator / denominator if denominator > 0 else 0.0


def _financials(project: Any, daily_orders: float) -> Dict[str, float]:
    """Monthly financial model for a given average daily order volume."""
    price = float(project.avg_item_price)
    subsidy = float(getattr(project, "platform_subsidy_rate", DEFAULT_PLATFORM_SUBSIDY_RATE))
    customer_price = price * (1.0 - subsidy)

    daily = max(float(daily_orders), 0.0)
    monthly_orders = daily * DAYS_PER_MONTH

    ingredient_discount = _tier_rate(monthly_orders, INGREDIENT_DISCOUNT_TIERS)
    fee_rebate = _tier_rate(monthly_orders, PLATFORM_FEE_REBATE_TIERS)

    ingredient_per_order = price * float(project.ingredient_cost_ratio) * (1.0 - ingredient_discount)
    packaging_per_order = price * float(project.packaging_cost_ratio)
    commission_per_order = customer_price * float(project.commission_rate)
    platform_per_order = customer_price * max(float(project.platform_fee_rate) - fee_rebate, 0.0)
    variable_per_order = (ingredient_per_order + packaging_per_order
                          + commission_per_order + platform_per_order)
    contribution_per_order = customer_price - variable_per_order

    revenue = monthly_orders * customer_price
    ingredient_monthly = monthly_orders * ingredient_per_order
    packaging_monthly = monthly_orders * packaging_per_order
    commission_monthly = monthly_orders * commission_per_order
    platform_monthly = monthly_orders * platform_per_order
    variable_monthly = ingredient_monthly + packaging_monthly + commission_monthly + platform_monthly

    rent = float(project.monthly_rent)
    labor = float(project.monthly_labor_cost)
    marketing = float(project.monthly_marketing_cost)
    investment = float(project.initial_investment)
    depreciation = investment / DEPRECIATION_MONTHS
    fixed_monthly = rent + labor + marketing + depreciation

    gross_profit = revenue - ingredient_monthly - packaging_monthly
    gross_margin = _safe_ratio(gross_profit, revenue)
    net_profit = revenue - variable_monthly - fixed_monthly

    contribution_ratio = _safe_ratio(contribution_per_order, customer_price)
    if contribution_per_order > 0:
        break_even_monthly = fixed_monthly / contribution_per_order
    else:
        break_even_monthly = float("inf")
    break_even_daily = break_even_monthly / DAYS_PER_MONTH

    if investment <= 0:
        payback = 0.0
    elif net_profit > 0:
        payback = investment / net_profit
    else:
        payback = float("inf")

    return {
        "customer_unit_price": customer_price,
        "daily_orders": daily,
        "monthly_orders": monthly_orders,
        "monthly_revenue": revenue,
        "ingredient_cost_monthly": ingredient_monthly,
        "packaging_cost_monthly": packaging_monthly,
        "commission_monthly": commission_monthly,
        "platform_fee_monthly": platform_monthly,
        "variable_costs_monthly": variable_monthly,
        "rent_monthly": rent,
        "labor_monthly": labor,
        "marketing_monthly": marketing,
        "depreciation_monthly": depreciation,
        "fixed_costs_monthly": fixed_monthly,
        "gross_profit_monthly": gross_profit,
        "gross_profit_margin": gross_margin,
        "net_profit": net_profit,
        "contribution_per_order": contribution_per_order,
        "contribution_margin_ratio": contribution_ratio,
        "break_even_monthly_orders": break_even_monthly,
        "break_even_daily_orders": break_even_daily,
        "payback_period_months": payback,
        "ingredient_discount_rate": ingredient_discount,
        "platform_fee_rebate_rate": fee_rebate,
        "rent_to_revenue_ratio": _safe_ratio(rent, revenue),
        "labor_to_revenue_ratio": _safe_ratio(labor, revenue),
        "marketing_to_revenue_ratio": _safe_ratio(marketing, revenue),
        "platform_cost_to_revenue_ratio": _safe_ratio(commission_monthly + platform_monthly, revenue),
    }


def _evaluate(project: Any) -> Dict[str, float]:
    prediction = predict_daily_orders(project)
    return _financials(project, prediction["predicted_daily_orders"])


def _break_even_scenarios(daily_orders: float, fin_break_even: float,
                          project: Any) -> List[Tuple[float, float]]:
    candidates = [daily_orders]
    if math.isfinite(fin_break_even):
        candidates.append(fin_break_even)
    upper = max(candidates) * 1.5
    if upper <= 0:
        upper = 100.0
    scenarios: List[Tuple[float, float]] = []
    count = BREAK_EVEN_SCENARIO_COUNT
    for i in range(count):
        volume = upper * i / (count - 1)
        profit = _financials(project, volume)["net_profit"]
        scenarios.append((float(volume), float(profit)))
    return scenarios


def analyze_costs_and_profits(project: Any, prediction_results: Optional[Mapping[str, Any]]) -> Dict[str, Any]:
    """Cost structure, profitability KPIs and break-even analysis."""
    if not prediction_results or "predicted_daily_orders" not in prediction_results:
        prediction_results = predict_daily_orders(project)
    daily = float(prediction_results["predicted_daily_orders"])
    fin = _financials(project, daily)

    result: Dict[str, Any] = {
        "predicted_daily_orders": daily,
        "avg_item_price": fin["customer_unit_price"],
        "gross_profit_margin": fin["gross_profit_margin"],
        "net_profit": fin["net_profit"],
        "payback_period_months": fin["payback_period_months"],
    }
    for key, value in fin.items():
        if key not in result:
            result[key] = value
    result["break_even_scenarios"] = _break_even_scenarios(
        daily, fin["break_even_daily_orders"], project)
    result["cost_classification"] = {
        "fixed": list(FIXED_COST_ITEMS),
        "variable": list(VARIABLE_COST_ITEMS),
    }
    return result


def _profit_with_factor(project: Any, attribute: str, multiplier: float) -> float:
    clone = copy.deepcopy(project)
    setattr(clone, attribute, float(getattr(clone, attribute)) * multiplier)
    return float(_evaluate(clone)["net_profit"])


def _factor_impact(project: Any, attribute: str) -> float:
    upside = _profit_with_factor(project, attribute, 1.0 + SENSITIVITY_SHOCK)
    downside = _profit_with_factor(project, attribute, 1.0 - SENSITIVITY_SHOCK)
    return abs(upside - downside)


def _build_suggestions(fin: Mapping[str, float], sensitivity: List[Tuple[str, float]]) -> List[str]:
    triggered: List[str] = []

    margin = fin["gross_profit_margin"]
    if margin < 0.60:
        triggered.append(
            f"Gross profit margin is {margin:.1%} against a 60% benchmark: tighten ingredient "
            "portioning and negotiate bulk purchase discounts to cut the food cost ratio.")

    rent_ratio = fin["rent_to_revenue_ratio"]
    if rent_ratio > 0.10:
        triggered.append(
            f"Rent takes {rent_ratio:.1%} of revenue (benchmark 10%): renegotiate the lease or "
            "raise daily orders to dilute fixed rent.")

    labor_ratio = fin["labor_to_revenue_ratio"]
    if labor_ratio > 0.25:
        triggered.append(
            f"Labor cost is {labor_ratio:.1%} of revenue (benchmark 25%): align shift scheduling "
            "with the weekday and weekend demand curves to reduce idle staffing.")

    payback = fin["payback_period_months"]
    if not math.isfinite(payback):
        triggered.append("The store does not pay back its initial investment at the forecast "
                         "volume: reduce investment or raise monthly net profit.")
    elif payback > 24:
        triggered.append(
            f"Payback period is {payback:.1f} months (benchmark 24): reduce initial investment "
            "or lift monthly net profit.")

    if fin["platform_cost_to_revenue_ratio"] > 0.22:
        triggered.append(
            f"Commission and platform fees absorb {fin['platform_cost_to_revenue_ratio']:.1%} of "
            "revenue: shift traffic toward private-domain and membership channels.")

    if fin["marketing_to_revenue_ratio"] > 0.08:
        triggered.append(
            f"Marketing spend is {fin['marketing_to_revenue_ratio']:.1%} of revenue: focus on "
            "channels with the highest return per order.")

    if fin["contribution_margin_ratio"] < 0.40:
        triggered.append(
            f"Unit contribution margin is {fin['contribution_margin_ratio']:.1%}: raise the average "
            "item price or reduce variable costs per order.")

    if fin["net_profit"] < 0:
        be = fin["break_even_daily_orders"]
        be_text = f"{be:.1f} orders per day" if math.isfinite(be) else "an unreachable volume"
        triggered.append(f"The store is loss-making at the forecast volume; it must reach about "
                         f"{be_text} to break even.")

    if sensitivity:
        top_name, top_impact = max(sensitivity, key=lambda item: item[1])
        triggered.append(
            f"The most sensitive profit driver is {top_name} (swing of {top_impact:,.0f} CNY per "
            "month for a 10% change): place it at the top of the operating review.")

    suggestions = triggered[:5]
    fallbacks = (
        "Track daily orders against the break-even volume every week.",
        "Review the platform subsidy rate so that the volume uplift outweighs the price erosion.",
        "Use the weekday, weekend and holiday demand curves to plan inventory and promotions.",
    )
    for text in fallbacks:
        if len(suggestions) >= 3:
            break
        suggestions.append(text)
    return suggestions[:5]


def perform_sensitivity_analysis(project: Any, analysis_results: Optional[Mapping[str, Any]]) -> Dict[str, Any]:
    """Sensitivity of monthly net profit to each parameter (+/-10% swing), plus suggestions.

    ``sensitivity_analysis`` lists (factor name, impact) pairs in the fixed parameter entry
    order; the ranking by impact is produced by the report layer.
    """
    daily = None
    if analysis_results:
        daily = analysis_results.get("predicted_daily_orders")
    if daily is None:
        daily = predict_daily_orders(project)["predicted_daily_orders"]
    base_fin = _financials(project, float(daily))

    sensitivity: List[Tuple[str, float]] = []
    for attribute in SENSITIVITY_FACTORS:
        if not hasattr(project, attribute):
            continue
        sensitivity.append((attribute, float(_factor_impact(project, attribute))))

    return {
        "suggestions": _build_suggestions(base_fin, sensitivity),
        "sensitivity_analysis": sensitivity,
    }
