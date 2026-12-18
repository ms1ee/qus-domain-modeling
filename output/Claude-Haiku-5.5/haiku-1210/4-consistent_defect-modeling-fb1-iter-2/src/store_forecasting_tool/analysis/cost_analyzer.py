"""Cost structure, contribution margin, profit, break-even and sensitivity analysis."""
from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple

from ..core.project_models import Project, TieredCostRule
from .prediction_engine import predict_daily_orders

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36
SENSITIVITY_STEP = 0.10
# Finite sentinel used when a target can never be reached (e.g. the store never pays back).
UNREACHABLE = 999999.0

TIERED_COST_RULES: List[TieredCostRule] = [
    TieredCostRule(6000, 0.03, "Ingredient bulk purchasing tier 1 (>= 6000 orders/month): 3% off", "ingredient"),
    TieredCostRule(9000, 0.06, "Ingredient bulk purchasing tier 2 (>= 9000 orders/month): 6% off", "ingredient"),
    TieredCostRule(4500, 0.10, "Delivery subsidy tier (>= 4500 orders/month): platform fee 10% off", "platform_fee"),
]

# Parameter entry order (used for the fixed order of key factors in reports).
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
    "platform_subsidy_rate",
    "price_elasticity_coefficient",
    "category_influence_factor",
)


def applicable_discount(
    cost_item: str,
    monthly_orders: float,
    rules: Optional[Sequence[TieredCostRule]] = None,
) -> float:
    """Largest tiered discount applicable to a cost item at the given monthly order volume."""
    rules = TIERED_COST_RULES if rules is None else rules
    discounts = [r.discount_rate for r in rules if r.cost_item == cost_item and r.applies(monthly_orders)]
    return max(discounts) if discounts else 0.0


def _safe_div(numerator: float, denominator: float) -> float:
    return numerator / denominator if denominator else 0.0


def analyze_costs_and_profits(project: Project, prediction_results: dict) -> dict:
    """Compute revenue, cost structure, profit KPIs and break-even figures.

    All returned values are finite numbers. Values that cannot be reached (e.g. payback
    when the store never makes a profit) are returned as UNREACHABLE.
    """
    orders = float(prediction_results["predicted_daily_orders"])
    price = float(project.avg_item_price)
    monthly_orders = orders * DAYS_PER_MONTH

    ingredient_discount = applicable_discount("ingredient", monthly_orders)
    platform_discount = applicable_discount("platform_fee", monthly_orders)

    ingredient_per_order = price * float(project.ingredient_cost_ratio) * (1.0 - ingredient_discount)
    packaging_per_order = price * float(project.packaging_cost_ratio)
    commission_per_order = price * float(project.commission_rate)
    platform_fee_per_order = price * float(project.platform_fee_rate) * (1.0 - platform_discount)
    variable_cost_per_order = (
        ingredient_per_order + packaging_per_order + commission_per_order + platform_fee_per_order
    )
    contribution_per_order = price - variable_cost_per_order
    contribution_margin_rate = _safe_div(contribution_per_order, price)

    monthly_revenue = orders * price * DAYS_PER_MONTH
    monthly_ingredient = ingredient_per_order * monthly_orders
    monthly_packaging = packaging_per_order * monthly_orders
    monthly_gross_profit = monthly_revenue - monthly_ingredient - monthly_packaging
    gross_profit_margin = _safe_div(monthly_gross_profit, monthly_revenue)

    depreciation = _safe_div(float(project.initial_investment), DEPRECIATION_MONTHS)
    rent = float(project.monthly_rent)
    labor = float(project.monthly_labor_cost)
    marketing = float(project.monthly_marketing_cost)
    fixed_costs_monthly = rent + labor + marketing + depreciation

    contribution_monthly = contribution_per_order * monthly_orders
    net_profit = contribution_monthly - fixed_costs_monthly
    net_profit_margin = _safe_div(net_profit, monthly_revenue)

    if net_profit > 0:
        payback_period_months = min(_safe_div(float(project.initial_investment), net_profit), UNREACHABLE)
    else:
        payback_period_months = UNREACHABLE

    if contribution_per_order > 0:
        break_even_daily_orders = min(
            fixed_costs_monthly / (contribution_per_order * DAYS_PER_MONTH), UNREACHABLE
        )
        break_even_revenue_monthly = min(
            break_even_daily_orders * price * DAYS_PER_MONTH, UNREACHABLE
        )
    else:
        break_even_daily_orders = UNREACHABLE
        break_even_revenue_monthly = UNREACHABLE

    return {
        "predicted_daily_orders": orders,
        "avg_item_price": price,
        "customer_unit_price": float(prediction_results.get("customer_unit_price", price)),
        "gross_profit_margin": float(gross_profit_margin),
        "net_profit": float(net_profit),
        "net_profit_margin": float(net_profit_margin),
        "payback_period_months": float(payback_period_months),
        "monthly_revenue": float(monthly_revenue),
        "monthly_gross_profit": float(monthly_gross_profit),
        "monthly_contribution": float(contribution_monthly),
        "variable_cost_per_order": float(variable_cost_per_order),
        "contribution_per_order": float(contribution_per_order),
        "contribution_margin_rate": float(contribution_margin_rate),
        "fixed_costs_monthly": float(fixed_costs_monthly),
        "fixed_cost_breakdown": {
            "rent": rent,
            "labor": labor,
            "marketing": marketing,
            "depreciation": float(depreciation),
        },
        "variable_cost_breakdown_per_order": {
            "ingredient": float(ingredient_per_order),
            "packaging": float(packaging_per_order),
            "commission": float(commission_per_order),
            "platform_fee": float(platform_fee_per_order),
        },
        "tier_discounts": {"ingredient": ingredient_discount, "platform_fee": platform_discount},
        "break_even_daily_orders": float(break_even_daily_orders),
        "break_even_revenue_monthly": float(break_even_revenue_monthly),
        "ingredient_cost_share": float(_safe_div(monthly_ingredient, monthly_revenue)),
        "labor_cost_share": float(_safe_div(labor, monthly_revenue)),
        "rent_cost_share": float(_safe_div(rent, monthly_revenue)),
        "order_volume_curves": prediction_results.get("order_volume_curves", {}),
    }


def _net_profit_for(project: Project) -> float:
    prediction = predict_daily_orders(project)
    return float(analyze_costs_and_profits(project, prediction)["net_profit"])


def _is_reachable(value: float) -> bool:
    return not math.isnan(value) and value < UNREACHABLE


def _build_suggestions(
    project: Project,
    results: Dict[str, Any],
    impacts: List[Tuple[str, float]],
) -> List[str]:
    candidates: List[str] = []

    ranked = sorted(impacts, key=lambda item: item[1], reverse=True)
    if ranked and ranked[0][1] > 0:
        candidates.append(
            f"Most sensitive driver is '{ranked[0][0]}' (impact {ranked[0][1]:.2f}); "
            "focus management attention and control on this parameter first."
        )

    gross_margin = float(results["gross_profit_margin"])
    if gross_margin < 0.60:
        candidates.append(
            f"Gross profit margin is {gross_margin:.1%}, below the 60% benchmark: negotiate "
            "ingredient purchasing, tighten portioning and reduce packaging waste."
        )

    payback = float(results["payback_period_months"])
    if not _is_reachable(payback) or payback > 24:
        candidates.append(
            "Payback period exceeds 24 months: reduce initial investment, or lift order volume "
            "through exposure and conversion campaigns."
        )

    contribution_rate = float(results["contribution_margin_rate"])
    if contribution_rate < 0.45:
        candidates.append(
            f"Contribution margin rate is {contribution_rate:.1%}: review average item price and "
            "shift the product mix toward higher-margin categories."
        )

    orders = float(results["predicted_daily_orders"])
    break_even = float(results["break_even_daily_orders"])
    if not _is_reachable(break_even) or orders < break_even:
        candidates.append(
            "Predicted daily orders are below break-even: improve in-store conversion through "
            "menu optimisation and promotion of high-conversion categories."
        )

    rent_share = float(results["rent_cost_share"])
    if rent_share > 0.12:
        candidates.append(
            f"Rent accounts for {rent_share:.1%} of revenue: renegotiate the lease or consider a "
            "smaller footprint."
        )

    labor_share = float(results["labor_cost_share"])
    if labor_share > 0.25:
        candidates.append(
            f"Labor accounts for {labor_share:.1%} of revenue: align staffing with the weekday, "
            "weekend and holiday demand curves to reduce idle hours."
        )

    fee_burden = float(project.commission_rate) + float(project.platform_fee_rate)
    if fee_burden > 0.25:
        candidates.append(
            f"Delivery commission and platform fees total {fee_burden:.0%} of price: "
            "push direct ordering channels and reach higher delivery subsidy tiers."
        )

    padding = [
        "Review promotional spending against order uplift and cap marketing spend as a fixed share of revenue.",
        "Adjust the category mix toward higher-margin categories to lift overall contribution.",
        "Track monthly KPIs against industry benchmarks and re-run the forecast after each adjustment.",
        "Monitor the platform subsidy rate: keep it only where the order uplift covers its cost.",
    ]
    for text in padding:
        if len(candidates) >= 3:
            break
        candidates.append(text)

    return candidates[:5]


def perform_sensitivity_analysis(project: Project, analysis_results: dict) -> dict:
    """Measure how each parameter affects net profit and generate improvement suggestions.

    Each parameter is raised by SENSITIVITY_STEP (10%); the impact degree is the
    absolute change in monthly net profit relative to the base net profit.
    The "sensitivity_analysis" pairs are returned ranked by impact degree (descending).
    """
    base_net = float(analysis_results["net_profit"])
    impacts: List[Tuple[str, float]] = []
    for parameter in SENSITIVITY_PARAMETERS:
        current = getattr(project, parameter)
        if not current:
            impacts.append((parameter, 0.0))
            continue
        perturbed = project.copy_with(**{parameter: float(current) * (1.0 + SENSITIVITY_STEP)})
        new_net = _net_profit_for(perturbed)
        impact = abs(new_net - base_net) / max(abs(base_net), 1.0)
        impacts.append((parameter, float(impact)))

    suggestions = _build_suggestions(project, analysis_results, impacts)
    ranked_impacts = sorted(impacts, key=lambda item: item[1], reverse=True)
    return {"suggestions": suggestions, "sensitivity_analysis": ranked_impacts}
