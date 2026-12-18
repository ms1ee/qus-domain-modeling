"""Cost structure, profit, break-even and sensitivity analysis."""

from __future__ import annotations

import copy
from typing import Dict, List, Tuple

from .prediction_engine import predict_daily_orders

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36
NEVER_PAYBACK_MONTHS = 999.0
NO_BREAK_EVEN_ORDERS = 9999.0
SENSITIVITY_STEP = 0.10
GROSS_MARGIN_BENCHMARK = 60.0
RENT_LABOR_SHARE_LIMIT = 0.35
MARKETING_SHARE_LIMIT = 0.06
PLATFORM_SHARE_LIMIT = 0.18
PAYBACK_TARGET_MONTHS = 24.0

# Factors used in the sensitivity analysis, in the order parameters are entered.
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
)

# (minimum monthly orders, ingredient discount, platform fee reduction)
TIER_RULES = (
    (9000, 0.08, 0.005),
    (6000, 0.05, 0.0),
    (0, 0.0, 0.0),
)

CATEGORY_COST_MULTIPLIER: Dict[str, float] = {
    "staple": 1.0,
    "main": 1.0,
    "snack": 0.9,
    "dessert": 0.9,
    "side": 0.95,
    "beverage": 0.6,
    "drink": 0.6,
}


def get_tier_discounts(monthly_orders: float) -> Tuple[float, float]:
    """Return (ingredient discount, platform fee reduction) for a monthly order volume."""
    for threshold, ingredient_discount, fee_cut in TIER_RULES:
        if monthly_orders >= threshold:
            return ingredient_discount, fee_cut
    return 0.0, 0.0


def _round_value(value):
    if isinstance(value, float):
        return round(value, 2)
    if isinstance(value, dict):
        return {k: _round_value(v) for k, v in value.items()}
    return value


def _run_analysis(project, prediction: dict) -> dict:
    """Core unrounded financial model. Keys match the public analysis output.

    Store revenue per order is the list price (avg_item_price). The platform
    subsidy is platform-funded and affects only order volume, which is already
    reflected in the predicted daily orders.
    """
    daily_orders = float(prediction["predicted_daily_orders"])
    subsidy = min(max(float(project.subsidy_rate), 0.0), 0.9)
    price = float(project.avg_item_price)

    monthly_orders = daily_orders * DAYS_PER_MONTH
    ingredient_discount, fee_cut = get_tier_discounts(monthly_orders)

    ingredient_ratio = float(project.ingredient_cost_ratio) * (1.0 - ingredient_discount)
    packaging_ratio = float(project.packaging_cost_ratio)
    commission_ratio = float(project.commission_rate)
    platform_ratio = max(0.0, float(project.platform_fee_rate) - fee_cut)

    variable_breakdown_per_order = {
        "ingredient": price * ingredient_ratio,
        "packaging": price * packaging_ratio,
        "commission": price * commission_ratio,
        "platform_fee": price * platform_ratio,
    }
    variable_cost_per_order = sum(variable_breakdown_per_order.values())
    contribution_per_order = price - variable_cost_per_order

    monthly_revenue = monthly_orders * price
    monthly_variable_cost = monthly_orders * variable_cost_per_order
    variable_breakdown_monthly = {
        k: monthly_orders * v for k, v in variable_breakdown_per_order.items()
    }

    depreciation = float(project.initial_investment) / DEPRECIATION_MONTHS
    fixed_breakdown = {
        "rent": float(project.monthly_rent),
        "labor": float(project.monthly_labor_cost),
        "marketing": float(project.monthly_marketing_cost),
        "depreciation": depreciation,
    }
    monthly_fixed_cost = sum(fixed_breakdown.values())

    gross_profit = monthly_revenue - variable_breakdown_monthly["ingredient"] - variable_breakdown_monthly["packaging"]
    gross_profit_margin = gross_profit / monthly_revenue * 100.0 if monthly_revenue > 0 else 0.0
    net_profit = monthly_revenue - monthly_variable_cost - monthly_fixed_cost

    investment = float(project.initial_investment)
    if net_profit > 0:
        payback = 0.0 if investment <= 0 else investment / net_profit
    else:
        payback = NEVER_PAYBACK_MONTHS

    if contribution_per_order > 0:
        break_even_daily = monthly_fixed_cost / (contribution_per_order * DAYS_PER_MONTH)
    else:
        break_even_daily = NO_BREAK_EVEN_ORDERS
    break_even_monthly = break_even_daily * DAYS_PER_MONTH

    if daily_orders > 0 and break_even_daily < NO_BREAK_EVEN_ORDERS:
        safety_margin = (daily_orders - break_even_daily) / daily_orders * 100.0
    else:
        safety_margin = 0.0

    contribution_margin = contribution_per_order / price * 100.0 if price > 0 else 0.0

    unit_contribution_by_category: Dict[str, float] = {}
    for name, ratio in project.categories.items():
        multiplier = CATEGORY_COST_MULTIPLIER.get(str(name).strip().lower(), 1.0)
        cost = price * (ingredient_ratio * multiplier + packaging_ratio + commission_ratio + platform_ratio)
        unit_contribution_by_category[str(name)] = price - cost

    return {
        "predicted_daily_orders": daily_orders,
        "avg_item_price": price,
        "gross_profit_margin": gross_profit_margin,
        "net_profit": net_profit,
        "payback_period_months": payback,
        "monthly_orders": monthly_orders,
        "monthly_revenue": monthly_revenue,
        "monthly_variable_cost": monthly_variable_cost,
        "monthly_fixed_cost": monthly_fixed_cost,
        "variable_cost_per_order": variable_cost_per_order,
        "variable_cost_breakdown": variable_breakdown_monthly,
        "fixed_cost_breakdown": fixed_breakdown,
        "contribution_per_order": contribution_per_order,
        "contribution_margin": contribution_margin,
        "break_even_daily_orders": break_even_daily,
        "break_even_monthly_orders": break_even_monthly,
        "safety_margin": safety_margin,
        "tier_ingredient_discount": ingredient_discount,
        "tier_platform_fee_cut": fee_cut,
        "unit_contribution_by_category": unit_contribution_by_category,
        "initial_investment": investment,
        "subsidy_rate": subsidy,
    }


def analyze_costs_and_profits(project, prediction_results) -> dict:
    """Analyse cost structure and profitability.

    Returns the required keys ``predicted_daily_orders``, ``avg_item_price``
    (list price per order), ``gross_profit_margin`` (percent), ``net_profit``
    (monthly), and ``payback_period_months``. A store that never pays back
    reports 999.0 months. Additional break-even and cost detail keys are also
    included. No value is None.
    """
    if prediction_results is None:
        prediction_results = predict_daily_orders(project)
    raw = _run_analysis(project, prediction_results)
    return _round_value(raw)


def _net_profit_for(project) -> float:
    prediction = predict_daily_orders(project)
    return _run_analysis(project, prediction)["net_profit"]


def _build_suggestions(project, raw: dict, sensitivity: List[Tuple[str, float]], analysis_results: dict) -> List[str]:
    def value(key):
        return float(analysis_results.get(key, raw[key]))

    conditional: List[str] = []
    gross_margin = value("gross_profit_margin")
    if gross_margin < GROSS_MARGIN_BENCHMARK:
        conditional.append(
            f"Gross profit margin is {gross_margin:.1f}%, below the {GROSS_MARGIN_BENCHMARK:.0f}% benchmark: "
            "renegotiate ingredient and packaging contracts, enforce portion standards and reduce waste."
        )

    revenue = raw["monthly_revenue"]
    fixed = raw["fixed_cost_breakdown"]
    if revenue > 0:
        rent_labor_share = (fixed["rent"] + fixed["labor"]) / revenue
        if rent_labor_share > RENT_LABOR_SHARE_LIMIT:
            conditional.append(
                f"Rent and labor absorb {rent_labor_share:.0%} of revenue (benchmark <= "
                f"{RENT_LABOR_SHARE_LIMIT:.0%}): align staffing with the weekday/weekend demand curve "
                "and seek lower rent or a smaller footprint."
            )
        marketing_share = fixed["marketing"] / revenue
        if marketing_share > MARKETING_SHARE_LIMIT:
            conditional.append(
                f"Marketing spend is {marketing_share:.0%} of revenue; shift budget toward "
                "measurable, high-conversion promotions."
            )

    payback = value("payback_period_months")
    if raw["net_profit"] <= 0 or payback > PAYBACK_TARGET_MONTHS:
        status = "not reached" if raw["net_profit"] <= 0 else f"{payback:.1f} months"
        conditional.append(
            f"Payback period is {status} "
            f"(target <= {PAYBACK_TARGET_MONTHS:.0f} months): cut fixed costs or raise order volume and price."
        )

    predicted = value("predicted_daily_orders")
    break_even = value("break_even_daily_orders")
    if break_even >= NO_BREAK_EVEN_ORDERS:
        conditional.append("Contribution per order is not positive; raise prices or reduce variable costs.")
    elif predicted > 0 and break_even / predicted > 0.7:
        conditional.append(
            f"Break-even needs {break_even:.1f} orders per day, {break_even / predicted:.0%} of the forecast "
            f"({predicted:.1f}); the safety margin is thin."
        )

    platform_share = float(project.commission_rate) + float(project.platform_fee_rate)
    if platform_share > PLATFORM_SHARE_LIMIT:
        conditional.append(
            f"Delivery commission and platform fees total {platform_share:.0%} of price: negotiate lower "
            "rates and grow private-domain or in-store traffic."
        )

    if sensitivity:
        top_factor = sensitivity[0][0]
        conditional.append(
            f"Net profit is most sensitive to '{top_factor}': assign an owner to monitor it weekly "
            "and prepare contingency actions."
        )

    if raw["monthly_orders"] < 6000:
        conditional.append(
            f"Monthly orders ({raw['monthly_orders']:,.0f}) are below the 6,000 tier; reaching it unlocks "
            "an ingredient purchasing discount."
        )

    generic = [
        "Review the category mix and feature high-contribution categories in the menu layout.",
        "Schedule staff against the weekday, weekend and holiday demand curves to cut idle labor hours.",
        "Use platform subsidies selectively; each subsidy point trades margin for volume at the modelled elasticity.",
        "Track actual order volume against the forecast monthly and re-run the model when the gap exceeds 10%.",
    ]

    suggestions = conditional[:5]
    for item in generic:
        if len(suggestions) >= 3:
            break
        suggestions.append(item)
    return suggestions


def perform_sensitivity_analysis(project, analysis_results) -> dict:
    """Rank factors by their impact on monthly net profit and produce improvement suggestions.

    Each factor in SENSITIVITY_FACTORS is increased by 10%; the impact is the
    absolute change in monthly net profit. ``sensitivity_analysis`` is sorted by impact
    (largest first) and contains (factor name, impact) pairs.
    """
    prediction = predict_daily_orders(project)
    raw = _run_analysis(project, prediction)
    base_net = raw["net_profit"]

    impacts: List[Tuple[str, float]] = []
    for factor in SENSITIVITY_FACTORS:
        value = float(getattr(project, factor))
        variant = copy.copy(project)
        setattr(variant, factor, value * (1.0 + SENSITIVITY_STEP))
        delta = _net_profit_for(variant) - base_net
        impacts.append((factor, round(abs(delta), 2)))
    impacts.sort(key=lambda item: item[1], reverse=True)

    suggestions = _build_suggestions(project, raw, impacts, analysis_results or {})
    return {
        "suggestions": suggestions,
        "sensitivity_analysis": impacts,
    }
