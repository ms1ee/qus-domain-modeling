"""Cost structure analysis, profit forecasting, break-even and sensitivity analysis."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Tuple

from .prediction_engine import predict_daily_orders

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 60
NEVER_PAYBACK_MONTHS = 999.0
UNREACHABLE_VALUE = 999999.0
PERTURBATION = 0.10

SENSITIVITY_PARAMETERS = (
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


@dataclass(frozen=True)
class TieredCostRule:
    """Tiered cost rule: a discount applies once monthly revenue reaches the threshold."""

    threshold: float
    discount_rate: float
    description: str


TIERED_INGREDIENT_RULES = (
    TieredCostRule(100000.0, 0.03, "Monthly revenue >= 100k: 3% ingredient bulk-purchase discount"),
    TieredCostRule(200000.0, 0.06, "Monthly revenue >= 200k: 6% ingredient bulk-purchase discount"),
)


def ingredient_discount(monthly_revenue: float) -> float:
    """Return the highest ingredient discount whose threshold is reached."""
    discount = 0.0
    for rule in sorted(TIERED_INGREDIENT_RULES, key=lambda r: r.threshold):
        if monthly_revenue >= rule.threshold:
            discount = rule.discount_rate
    return discount


def analyze_costs_and_profits(project, prediction_results) -> dict:
    """Compute monthly revenue, cost structure, profit, payback and break-even figures."""
    daily_orders = max(0.0, float(prediction_results["average_daily_orders"]))
    price = float(prediction_results.get("customer_unit_price", project.avg_item_price))

    monthly_orders = daily_orders * DAYS_PER_MONTH
    monthly_revenue = monthly_orders * price

    discount = ingredient_discount(monthly_revenue)
    ingredient_ratio = project.ingredient_cost_ratio * (1.0 - discount)
    packaging_ratio = project.packaging_cost_ratio
    commission_ratio = project.commission_rate
    platform_ratio = project.platform_fee_rate
    variable_ratio = ingredient_ratio + packaging_ratio + commission_ratio + platform_ratio

    variable_cost_per_order = price * variable_ratio
    contribution_per_order = price - variable_cost_per_order
    contribution_margin_rate = contribution_per_order / price if price > 0 else 0.0

    gross_profit_margin = 1.0 - ingredient_ratio - packaging_ratio

    ingredient_monthly = monthly_revenue * ingredient_ratio
    packaging_monthly = monthly_revenue * packaging_ratio
    commission_monthly = monthly_revenue * commission_ratio
    platform_monthly = monthly_revenue * platform_ratio
    variable_monthly = ingredient_monthly + packaging_monthly + commission_monthly + platform_monthly

    depreciation_monthly = project.initial_investment / DEPRECIATION_MONTHS
    rent_monthly = project.monthly_rent
    labor_monthly = project.monthly_labor_cost
    marketing_monthly = project.monthly_marketing_cost
    fixed_monthly = rent_monthly + labor_monthly + marketing_monthly + depreciation_monthly

    net_profit = monthly_revenue - variable_monthly - fixed_monthly
    net_margin = net_profit / monthly_revenue if monthly_revenue > 0 else 0.0

    if net_profit > 0:
        payback = project.initial_investment / net_profit
    else:
        payback = NEVER_PAYBACK_MONTHS

    if contribution_per_order > 0:
        break_even_daily = fixed_monthly / (contribution_per_order * DAYS_PER_MONTH)
    else:
        break_even_daily = UNREACHABLE_VALUE
    if contribution_margin_rate > 0:
        break_even_revenue = fixed_monthly / contribution_margin_rate
    else:
        break_even_revenue = UNREACHABLE_VALUE

    if daily_orders > 0 and break_even_daily < UNREACHABLE_VALUE:
        margin_of_safety = max(0.0, (daily_orders - break_even_daily) / daily_orders)
    else:
        margin_of_safety = 0.0

    categories = project.categories or {"General": 1.0}
    total_ratio = sum(categories.values()) or 1.0
    category_contribution = {
        name: round(contribution_per_order * ratio / total_ratio, 4) for name, ratio in categories.items()
    }

    return {
        "predicted_daily_orders": daily_orders,
        "avg_item_price": price,
        "gross_profit_margin": gross_profit_margin,
        "net_profit": net_profit,
        "payback_period_months": payback,
        "monthly_orders": monthly_orders,
        "monthly_revenue": monthly_revenue,
        "tier_discount": discount,
        "effective_ingredient_cost_ratio": ingredient_ratio,
        "variable_cost_per_order": variable_cost_per_order,
        "contribution_per_order": contribution_per_order,
        "contribution_margin_rate": contribution_margin_rate,
        "variable_cost_monthly": variable_monthly,
        "fixed_costs_monthly": fixed_monthly,
        "net_margin": net_margin,
        "labor_cost_ratio": (labor_monthly / monthly_revenue) if monthly_revenue > 0 else 0.0,
        "rent_cost_ratio": (rent_monthly / monthly_revenue) if monthly_revenue > 0 else 0.0,
        "channel_cost_ratio": commission_ratio + platform_ratio,
        "break_even_daily_orders": break_even_daily,
        "break_even_revenue_monthly": break_even_revenue,
        "margin_of_safety": margin_of_safety,
        "category_unit_contribution": category_contribution,
        "cost_breakdown": {
            "ingredient_monthly": ingredient_monthly,
            "packaging_monthly": packaging_monthly,
            "commission_monthly": commission_monthly,
            "platform_fee_monthly": platform_monthly,
            "rent_monthly": rent_monthly,
            "labor_monthly": labor_monthly,
            "marketing_monthly": marketing_monthly,
            "depreciation_monthly": depreciation_monthly,
        },
    }


def _net_profit_with(project, parameter: str, factor: float) -> float:
    clone = project.copy_with(**{parameter: float(getattr(project, parameter)) * factor})
    prediction = predict_daily_orders(clone)
    return float(analyze_costs_and_profits(clone, prediction)["net_profit"])


def perform_sensitivity_analysis(project, analysis_results) -> dict:
    """Rank parameters by impact on net profit and generate improvement suggestions."""
    ranking: List[Tuple[str, float]] = []
    for parameter in SENSITIVITY_PARAMETERS:
        base_value = float(getattr(project, parameter))
        if base_value == 0.0:
            continue
        high_profit = _net_profit_with(project, parameter, 1.0 + PERTURBATION)
        low_profit = _net_profit_with(project, parameter, 1.0 - PERTURBATION)
        impact = abs(high_profit - low_profit)
        ranking.append((parameter, round(impact, 2)))
    ranking.sort(key=lambda item: item[1], reverse=True)

    suggestions = _build_suggestions(project, analysis_results, ranking)
    return {"suggestions": suggestions, "sensitivity_analysis": ranking}


def _build_suggestions(project, results, ranking) -> List[str]:
    candidates: List[str] = []
    net_profit = float(results.get("net_profit", 0.0))
    break_even = float(results.get("break_even_daily_orders", UNREACHABLE_VALUE))
    payback = float(results.get("payback_period_months", NEVER_PAYBACK_MONTHS))
    eff_ingredient = float(results.get("effective_ingredient_cost_ratio", project.ingredient_cost_ratio))
    labor_ratio = float(results.get("labor_cost_ratio", 0.0))
    rent_ratio = float(results.get("rent_cost_ratio", 0.0))
    channel_ratio = float(results.get("channel_cost_ratio", project.commission_rate + project.platform_fee_rate))

    if net_profit <= 0:
        target = f"{break_even:.0f} orders/day" if break_even < UNREACHABLE_VALUE else "a viable price-cost structure"
        candidates.append(
            f"[Operations] Monthly net profit is negative; cut fixed costs or lift volume toward {target}."
        )
    if eff_ingredient > 0.35:
        candidates.append(
            f"[Procurement] Ingredient cost ratio is {eff_ingredient:.1%}, above the 35% benchmark; "
            "negotiate supplier prices and consolidate purchases to reach the bulk-discount tiers."
        )
    if labor_ratio > 0.30:
        candidates.append(
            f"[Staffing] Labor cost is {labor_ratio:.1%} of revenue (benchmark <= 30%); optimize shift "
            "scheduling against the weekday/weekend demand curves."
        )
    if rent_ratio > 0.12:
        candidates.append(
            f"[Real estate] Rent is {rent_ratio:.1%} of revenue (benchmark <= 12%); review lease terms or "
            "relocation options."
        )
    if channel_ratio > 0.25:
        candidates.append(
            f"[Channels] Commission plus platform fees consume {channel_ratio:.1%} of item price; shift "
            "part of the traffic to direct ordering channels."
        )
    if float(project.conversion_rate) < 0.30:
        candidates.append(
            f"[Marketing] In-store conversion of {project.conversion_rate:.1%} is below 30%; improve menu "
            "merchandising and promotions."
        )
    if net_profit > 0 and payback > 24:
        candidates.append(
            f"[Investment] Payback period is {payback:.1f} months (above 24); review the initial investment "
            "or the fixed-cost base."
        )
    if ranking:
        top_name = ranking[0][0]
        candidates.append(
            f"[Sensitivity] '{top_name}' has the largest impact on net profit; monitor it weekly."
        )

    fillers = [
        "[Demand] Tune the platform subsidy rate and track the price-elasticity response every week.",
        "[Scheduling] Align staffing and inventory to the weekday, weekend and holiday volume curves.",
        "[Category mix] Review category influence factors to favour high-contribution categories.",
    ]
    for filler in fillers:
        if len(candidates) >= 3:
            break
        candidates.append(filler)

    return candidates[:5]
