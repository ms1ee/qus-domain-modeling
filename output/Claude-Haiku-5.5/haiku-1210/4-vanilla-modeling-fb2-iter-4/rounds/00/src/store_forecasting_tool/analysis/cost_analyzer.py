"""Cost structure, profitability, break-even and sensitivity analysis."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Dict, List, Tuple

from .prediction_engine import predict_daily_orders

DAYS_PER_MONTH = 30
MONTHS_PER_YEAR = 12
DEPRECIATION_MONTHS = 36
GROSS_MARGIN_BENCHMARK = 0.65
RENT_SHARE_LIMIT = 0.15
LABOR_SHARE_LIMIT = 0.25
CHANNEL_SHARE_LIMIT = 0.25
SENSITIVITY_SHIFT = 0.10
COST_INGREDIENT = "ingredient"
COST_PLATFORM_FEE = "platform_fee"
SCENARIO_FACTORS = (0.0, 0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 1.75, 2.0)

SENSITIVITY_FACTORS = (
    ("avg_item_price", "Average item price"),
    ("daily_customers", "Daily passenger flow"),
    ("conversion_rate", "Order conversion rate"),
    ("platform_subsidy_rate", "Platform subsidy rate"),
    ("price_elasticity", "Price elasticity coefficient"),
    ("ingredient_cost_ratio", "Ingredient cost ratio"),
    ("packaging_cost_ratio", "Packaging cost ratio"),
    ("commission_rate", "Commission rate"),
    ("platform_fee_rate", "Platform fee rate"),
    ("monthly_rent", "Monthly rent"),
    ("monthly_labor_cost", "Monthly labor cost"),
    ("monthly_marketing_cost", "Monthly marketing cost"),
    ("initial_investment", "Initial investment"),
)
SENSITIVITY_LABELS = dict(SENSITIVITY_FACTORS)


@dataclass(frozen=True)
class TieredCostRule:
    threshold_volume: int          # monthly orders needed to unlock the tier
    discount_rate: float
    description: str
    cost_target: str               # COST_INGREDIENT or COST_PLATFORM_FEE
    discount_mode: str             # "relative" (share of rate) or "absolute" (points)


TIERED_COST_RULES = (
    TieredCostRule(3000, 0.03, "Bulk ingredient purchasing discount: 3% (>=3,000 orders/month)",
                   COST_INGREDIENT, "relative"),
    TieredCostRule(6000, 0.06, "Bulk ingredient purchasing discount: 6% (>=6,000 orders/month)",
                   COST_INGREDIENT, "relative"),
    TieredCostRule(4000, 0.01, "Delivery subsidy: platform fee cut by 1 point (>=4,000 orders/month)",
                   COST_PLATFORM_FEE, "absolute"),
    TieredCostRule(8000, 0.02, "Delivery subsidy: platform fee cut by 2 points (>=8,000 orders/month)",
                   COST_PLATFORM_FEE, "absolute"),
)


def applicable_rule(monthly_orders: float, cost_target: str):
    best = None
    for rule in TIERED_COST_RULES:
        if rule.cost_target == cost_target and monthly_orders >= rule.threshold_volume:
            if best is None or rule.threshold_volume > best.threshold_volume:
                best = rule
    return best


def effective_cost_rate(base_rate: float, monthly_orders: float, cost_target: str) -> Tuple[float, str]:
    rule = applicable_rule(monthly_orders, cost_target)
    if rule is None:
        return base_rate, ""
    if rule.discount_mode == "relative":
        rate = base_rate * (1.0 - rule.discount_rate)
    else:
        rate = max(0.0, base_rate - rule.discount_rate)
    return rate, rule.description


def _monthly_financials(project, daily_orders: float, price: float) -> Dict[str, Any]:
    daily_orders = max(0.0, float(daily_orders))
    monthly_orders = daily_orders * DAYS_PER_MONTH
    ingredient_rate, ingredient_tier = effective_cost_rate(
        float(project.ingredient_cost_ratio), monthly_orders, COST_INGREDIENT
    )
    platform_rate, platform_tier = effective_cost_rate(
        float(project.platform_fee_rate), monthly_orders, COST_PLATFORM_FEE
    )
    revenue = monthly_orders * price
    ingredient = revenue * ingredient_rate
    packaging = revenue * float(project.packaging_cost_ratio)
    commission = revenue * float(project.commission_rate)
    platform = revenue * platform_rate
    variable = ingredient + packaging + commission + platform
    depreciation = float(project.initial_investment) / DEPRECIATION_MONTHS
    rent = float(project.monthly_rent)
    labor = float(project.monthly_labor_cost)
    marketing = float(project.monthly_marketing_cost)
    fixed = rent + labor + marketing + depreciation
    total_cost = variable + fixed
    profit = revenue - total_cost
    gross_profit = revenue - ingredient - packaging
    return {
        "monthly_orders": monthly_orders,
        "revenue": revenue,
        "ingredient": ingredient,
        "packaging": packaging,
        "commission": commission,
        "platform_fee": platform,
        "variable_cost": variable,
        "depreciation": depreciation,
        "rent": rent,
        "labor": labor,
        "marketing": marketing,
        "fixed_cost": fixed,
        "total_cost": total_cost,
        "profit": profit,
        "gross_profit": gross_profit,
        "cash_profit": profit + depreciation,
        "ingredient_rate": ingredient_rate,
        "platform_rate": platform_rate,
        "applied_tiers": [tier for tier in (ingredient_tier, platform_tier) if tier],
    }


def analyze_costs_and_profits(project, prediction_results) -> Dict[str, Any]:
    """Compute monthly cost structure, KPIs, payback and break-even scenarios.

    Monetary values are monthly unless the key says otherwise. Payback uses
    cash profit (net profit plus depreciation); a store that never pays back
    reports ``float('inf')``.
    """
    daily_orders = max(0.0, float(prediction_results["predicted_daily_orders"]))
    subsidy = float(getattr(project, "platform_subsidy_rate", 0.0))
    price = float(prediction_results.get("customer_unit_price", project.avg_item_price * (1.0 - subsidy)))

    fin = _monthly_financials(project, daily_orders, price)
    revenue = fin["revenue"]
    gross_margin = fin["gross_profit"] / revenue if revenue > 0 else 0.0

    unit_contribution = price * (
        1.0
        - fin["ingredient_rate"]
        - float(project.packaging_cost_ratio)
        - float(project.commission_rate)
        - fin["platform_rate"]
    )
    contribution_ratio = unit_contribution / price if price > 0 else 0.0
    fixed = fin["fixed_cost"]
    if unit_contribution > 0:
        break_even_monthly = fixed / unit_contribution
    else:
        break_even_monthly = float("inf")
    break_even_daily = break_even_monthly / DAYS_PER_MONTH
    break_even_revenue = break_even_monthly * price

    if float(project.initial_investment) <= 0:
        payback = 0.0
    elif fin["cash_profit"] > 0:
        payback = float(project.initial_investment) / fin["cash_profit"]
    else:
        payback = float("inf")

    scenarios: List[Dict[str, Any]] = []
    for factor in SCENARIO_FACTORS:
        volume = int(round(daily_orders * factor))
        scenario = _monthly_financials(project, volume, price)
        scenarios.append({
            "order_volume": volume,
            "total_revenue": scenario["revenue"],
            "total_cost": scenario["total_cost"],
            "profit": scenario["profit"],
        })

    return {
        "predicted_daily_orders": daily_orders,
        "avg_item_price": float(project.avg_item_price),
        "customer_unit_price": price,
        "gross_profit_margin": gross_margin,
        "net_profit": fin["profit"],
        "annual_net_profit": fin["profit"] * MONTHS_PER_YEAR,
        "payback_period_months": payback,
        "monthly_revenue": revenue,
        "monthly_gross_profit": fin["gross_profit"],
        "monthly_variable_cost": fin["variable_cost"],
        "monthly_fixed_cost": fixed,
        "total_variable_cost": fin["variable_cost"],
        "total_fixed_cost": fixed,
        "cost_breakdown": {
            "ingredient": fin["ingredient"],
            "packaging": fin["packaging"],
            "commission": fin["commission"],
            "platform_fee": fin["platform_fee"],
            "rent": fin["rent"],
            "labor": fin["labor"],
            "marketing": fin["marketing"],
            "depreciation": fin["depreciation"],
        },
        "unit_contribution": unit_contribution,
        "contribution_margin_ratio": contribution_ratio,
        "break_even_monthly_orders": break_even_monthly,
        "break_even_daily_orders": break_even_daily,
        "break_even_revenue": break_even_revenue,
        "break_even_scenarios": scenarios,
        "applied_tiers": fin["applied_tiers"],
        "ingredient_cost_ratio_effective": fin["ingredient_rate"],
        "platform_fee_rate_effective": fin["platform_rate"],
        "location_factor": prediction_results.get("location_factor", 1.0),
        "exposure": prediction_results.get("exposure", 0.0),
        "category_match": prediction_results.get("category_match", 1.0),
        "in_store_conversion_rate": prediction_results.get("in_store_conversion_rate", 0.0),
        "order_conversion_rate": prediction_results.get("order_conversion_rate", float(project.conversion_rate)),
        "subsidy_demand_multiplier": prediction_results.get("subsidy_demand_multiplier", 1.0),
        "time_period_coefficients": prediction_results.get("time_period_coefficients", {}),
        "time_period_orders": prediction_results.get("time_period_orders", {}),
        "weekly_labels": prediction_results.get("weekly_labels", []),
        "weekly_fluctuation_curve": prediction_results.get("weekly_fluctuation_curve", []),
        "categories": dict(project.categories),
        "platform_subsidy_rate": subsidy,
        "price_elasticity": float(project.price_elasticity),
    }


def _net_profit_for(project) -> float:
    prediction = predict_daily_orders(project)
    return float(analyze_costs_and_profits(project, prediction)["net_profit"])


def perform_sensitivity_analysis(project, analysis_results) -> Dict[str, Any]:
    """Shift each driver by +10% and measure the change in monthly net profit.

    Returns ``sensitivity_analysis`` as (factor label, absolute monthly profit
    impact) pairs sorted by impact (largest first), and actionable ``suggestions``.
    """
    base_profit = float(analysis_results["net_profit"])
    impacts: List[Tuple[str, float]] = []
    for attr, label in SENSITIVITY_FACTORS:
        scenario = project.copy()
        original = float(getattr(scenario, attr))
        setattr(scenario, attr, original * (1.0 + SENSITIVITY_SHIFT))
        shifted_profit = _net_profit_for(scenario)
        impacts.append((label, abs(shifted_profit - base_profit)))
    impacts.sort(key=lambda item: item[1], reverse=True)
    suggestions = _build_suggestions(project, analysis_results, impacts)
    return {"suggestions": suggestions, "sensitivity_analysis": impacts}


def _build_suggestions(project, results: Dict[str, Any], ranking: List[Tuple[str, float]]) -> List[str]:
    candidates: List[str] = []
    revenue = float(results["monthly_revenue"])
    breakdown = results["cost_breakdown"]

    def share(amount: float) -> float:
        return amount / revenue if revenue > 0 else 0.0

    gross_margin = float(results["gross_profit_margin"])
    payback = float(results["payback_period_months"])
    if float(results["net_profit"]) < 0:
        candidates.append(
            "Monthly net profit is negative: raise daily orders (traffic and conversion) "
            "or reduce fixed costs such as rent and labour."
        )
    if gross_margin < GROSS_MARGIN_BENCHMARK:
        candidates.append(
            f"Gross profit margin is {gross_margin:.1%}, below the {GROSS_MARGIN_BENCHMARK:.0%} benchmark: "
            "tighten ingredient purchasing, standardise portions and reprice low-margin items."
        )
    if share(breakdown["rent"]) > RENT_SHARE_LIMIT:
        candidates.append(
            f"Rent takes {share(breakdown['rent']):.1%} of revenue (limit {RENT_SHARE_LIMIT:.0%}): "
            "renegotiate the lease or test a lower-rent location."
        )
    if share(breakdown["labor"]) > LABOR_SHARE_LIMIT:
        candidates.append(
            f"Labour takes {share(breakdown['labor']):.1%} of revenue (limit {LABOR_SHARE_LIMIT:.0%}): "
            "align shifts with the weekly fluctuation curve and cross-train staff."
        )
    channel_share = share(breakdown["commission"] + breakdown["platform_fee"])
    if channel_share > CHANNEL_SHARE_LIMIT:
        candidates.append(
            f"Commissions and platform fees take {channel_share:.1%} of revenue: shift part of the "
            "delivery traffic to private channels such as membership and mini-programs."
        )
    if payback == float("inf") or payback > 36:
        candidates.append(
            "Payback period exceeds three years: reconsider the initial investment or improve "
            "unit economics before committing capital."
        )
    if float(results["order_conversion_rate"]) < 0.30:
        candidates.append(
            "Order conversion is below 30%: improve menu presentation, recommended combos and "
            "in-store promotion to convert more visitors."
        )
    if ranking:
        top_label, top_impact = ranking[0]
        candidates.append(
            f"'{top_label}' is the most sensitive profit driver (about {top_impact:,.0f} CNY per month "
            "for a 10% change): manage it closely and build contingency plans."
        )
    if float(project.platform_subsidy_rate) > 0:
        candidates.append(
            f"Platform subsidy of {float(project.platform_subsidy_rate):.1%} lowers unit revenue; "
            "review whether the extra order volume justifies the subsidy budget."
        )

    padding = [
        "Introduce peak-hour combo offers to lift average order value.",
        "Align weekday and weekend staffing with the forecast fluctuation curve to reduce idle labour.",
        "Negotiate bulk purchasing with suppliers to unlock the ingredient discount tiers.",
        "Review the category mix against influence factors and expand the best-matching categories.",
    ]
    for item in padding:
        if len(candidates) >= 3:
            break
        if item not in candidates:
            candidates.append(item)
    return candidates[:5]
