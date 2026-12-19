"""Cost structure, profit, break-even, and sensitivity analysis."""

from __future__ import annotations

import copy

from .prediction_engine import predict_daily_orders

ORDER_DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36
PAYBACK_CAP_MONTHS = 999.0
UNREACHABLE_ORDERS = 99999.0
SENSITIVITY_STEP = 0.10

# (monthly order threshold, discount on ingredient cost ratio)
INGREDIENT_BULK_TIERS: tuple[tuple[float, float], ...] = (
    (0.0, 0.00),
    (6000.0, 0.03),
    (12000.0, 0.06),
    (20000.0, 0.10),
)
# (monthly order threshold, discount on platform fee rate: delivery subsidy)
DELIVERY_SUBSIDY_TIERS: tuple[tuple[float, float], ...] = (
    (0.0, 0.00),
    (3000.0, 0.10),
    (6000.0, 0.20),
)

SENSITIVITY_FACTORS: tuple[str, ...] = (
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
)

VARIABLE_COST_KEYS: tuple[str, ...] = ("ingredients", "packaging", "commission", "platform_fee")
FIXED_COST_KEYS: tuple[str, ...] = ("rent", "equipment_depreciation", "core_labor", "marketing")

CATEGORY_PRICE_WEIGHT: dict[str, float] = {"main": 1.0, "side": 0.45, "beverage": 0.35}
CATEGORY_COST_INTENSITY: dict[str, float] = {"main": 1.10, "side": 0.80, "beverage": 0.50}


def _tier_value(value: float, tiers: tuple[tuple[float, float], ...]) -> float:
    result = tiers[0][1]
    for threshold, discount in tiers:
        if value >= threshold:
            result = discount
    return result


def category_contribution_margins(project, unit_price: float, variable_ratio: float) -> list[dict]:
    """Unit contribution for each product category."""
    rows: list[dict] = []
    total_ratio = sum(float(r) for r in project.categories.values()) or 1.0
    for name, ratio in project.categories.items():
        key = str(name).strip().lower()
        item_price = unit_price * CATEGORY_PRICE_WEIGHT.get(key, 1.0)
        intensity = CATEGORY_COST_INTENSITY.get(key, 1.0)
        variable_cost = item_price * min(variable_ratio * intensity, 0.95)
        contribution = item_price - variable_cost
        rows.append(
            {
                "category": name,
                "mix_share": float(ratio) / total_ratio,
                "unit_price": item_price,
                "unit_variable_cost": variable_cost,
                "unit_contribution": contribution,
                "contribution_margin": contribution / item_price if item_price > 0 else 0.0,
            }
        )
    return rows


def analyze_costs_and_profits(project, prediction_results: dict) -> dict:
    """Compute monthly cost structure, profit, payback, and break-even results."""
    daily_orders = float(prediction_results["daily_orders"])
    unit_price = float(prediction_results.get("customer_unit_price", project.avg_item_price))
    monthly_orders = daily_orders * ORDER_DAYS_PER_MONTH
    monthly_revenue = monthly_orders * unit_price

    # Tiered cost structure: bulk ingredient discount and delivery subsidy.
    ingredient_ratio = project.ingredient_cost_ratio * (1.0 - _tier_value(monthly_orders, INGREDIENT_BULK_TIERS))
    platform_ratio = project.platform_fee_rate * (1.0 - _tier_value(monthly_orders, DELIVERY_SUBSIDY_TIERS))
    packaging_ratio = project.packaging_cost_ratio
    commission_ratio = project.commission_rate
    variable_ratio = ingredient_ratio + packaging_ratio + commission_ratio + platform_ratio

    ingredient_cost = monthly_revenue * ingredient_ratio
    packaging_cost = monthly_revenue * packaging_ratio
    commission_cost = monthly_revenue * commission_ratio
    platform_cost = monthly_revenue * platform_ratio
    variable_total = ingredient_cost + packaging_cost + commission_cost + platform_cost
    contribution_monthly = monthly_revenue - variable_total
    contribution_per_order = unit_price * (1.0 - variable_ratio)
    variable_cost_per_order = unit_price * variable_ratio

    fixed_costs = {
        "rent": float(project.monthly_rent),
        "equipment_depreciation": float(project.initial_investment) / DEPRECIATION_MONTHS,
        "core_labor": float(project.monthly_labor_cost),
        "marketing": float(project.monthly_marketing_cost),
    }
    fixed_total = sum(fixed_costs.values())

    gross_profit = monthly_revenue - ingredient_cost - packaging_cost
    gross_margin = gross_profit / monthly_revenue if monthly_revenue > 0 else 0.0
    net_monthly = contribution_monthly - fixed_total

    investment = float(project.initial_investment)
    if investment <= 0:
        payback_months, payback_reachable = 0.0, True
    elif net_monthly > 0:
        payback_months, payback_reachable = investment / net_monthly, True
    else:
        payback_months, payback_reachable = PAYBACK_CAP_MONTHS, False
    payback_months = min(payback_months, PAYBACK_CAP_MONTHS)

    if contribution_per_order > 0:
        break_even_daily = fixed_total / (contribution_per_order * ORDER_DAYS_PER_MONTH)
    else:
        break_even_daily = UNREACHABLE_ORDERS

    cost_breakdown = {
        "ingredients": ingredient_cost,
        "packaging": packaging_cost,
        "commission": commission_cost,
        "platform_fee": platform_cost,
        **fixed_costs,
    }

    return {
        "predicted_daily_orders": daily_orders,
        "avg_item_price": unit_price,
        "base_item_price": float(project.avg_item_price),
        "gross_profit_margin": gross_margin,
        "net_profit": net_monthly,
        "net_profit_annual": net_monthly * 12.0,
        "payback_period_months": payback_months,
        "payback_reachable": payback_reachable,
        "monthly_revenue": monthly_revenue,
        "monthly_orders": monthly_orders,
        "gross_profit": gross_profit,
        "variable_costs_monthly": variable_total,
        "fixed_costs_monthly": fixed_total,
        "contribution_margin_monthly": contribution_monthly,
        "contribution_per_order": contribution_per_order,
        "variable_cost_per_order": variable_cost_per_order,
        "break_even_daily_orders": break_even_daily,
        "ingredient_cost_ratio_effective": ingredient_ratio,
        "platform_fee_rate_effective": platform_ratio,
        "cost_breakdown": cost_breakdown,
        "category_contribution": category_contribution_margins(project, unit_price, variable_ratio),
    }


def _net_profit_for(project, factor: str | None = None, multiplier: float = 1.0) -> float:
    variant = copy.deepcopy(project)
    if factor is not None:
        setattr(variant, factor, float(getattr(variant, factor)) * multiplier)
    prediction = predict_daily_orders(variant)
    return float(analyze_costs_and_profits(variant, prediction)["net_profit"])


def _build_suggestions(project, results: dict, ranking: list[tuple[str, float]]) -> list[str]:
    suggestions: list[str] = []
    revenue = float(results["monthly_revenue"])
    gross = float(results["gross_profit_margin"])
    if gross < 0.60:
        suggestions.append(
            f"Gross margin is {gross:.1%}, below the 60% benchmark: renegotiate ingredient "
            "purchasing and tighten portion control."
        )
    ingredient = float(results["ingredient_cost_ratio_effective"])
    if ingredient > 0.36:
        suggestions.append(
            f"Effective ingredient cost ratio is {ingredient:.1%}, above the 36% benchmark: "
            "reduce waste, standardize recipes, and reach higher bulk-purchasing tiers."
        )
    if revenue > 0:
        rent_ratio = project.monthly_rent / revenue
        labor_ratio = project.monthly_labor_cost / revenue
    else:
        rent_ratio, labor_ratio = 1.0, 1.0
    if rent_ratio > 0.12:
        suggestions.append(
            f"Rent takes {rent_ratio:.1%} of revenue (benchmark <= 12%): renegotiate the lease "
            "or favour sites with higher passing traffic."
        )
    if labor_ratio > 0.25:
        suggestions.append(
            f"Core labor takes {labor_ratio:.1%} of revenue (benchmark <= 25%): optimize shift "
            "scheduling against the weekday and weekend order curves."
        )
    if not results["payback_reachable"] or results["payback_period_months"] > 24:
        suggestions.append(
            "Payback exceeds 24 months: focus on volume growth, cost reduction, or a lower initial investment."
        )
    if float(project.conversion_rate) < 0.35:
        suggestions.append(
            f"Order conversion rate is {float(project.conversion_rate):.1%}, below the 35% "
            "reference: improve menu presentation, delivery ratings, and promotion targeting."
        )
    if ranking:
        top_name, top_impact = ranking[0]
        suggestions.append(
            f"Profit is most sensitive to '{top_name}' (impact {top_impact:+,.0f} CNY/month for a "
            f"+{SENSITIVITY_STEP:.0%} change): prioritize monitoring and management of this factor."
        )
    break_even = float(results["break_even_daily_orders"])
    predicted = float(results["predicted_daily_orders"])
    if break_even < UNREACHABLE_ORDERS and predicted < 1.2 * break_even:
        suggestions.append(
            f"Forecast volume ({predicted:.1f} orders/day) leaves less than 20% margin over the "
            f"break-even level ({break_even:.1f} orders/day): build a volume buffer before expansion."
        )

    fillers = [
        "Track daily order volume against the break-even level each week and adjust staffing to the weekday and weekend curves.",
        "Run platform subsidy campaigns only when the elasticity-driven volume gain exceeds the subsidy cost.",
        "Reach the bulk-purchasing and delivery-subsidy tiers to lower ingredient and platform costs.",
    ]
    result = suggestions[:5]
    for filler in fillers:
        if len(result) >= 3:
            break
        result.append(filler)
    return result


def perform_sensitivity_analysis(project, analysis_results: dict) -> dict:
    """Vary each factor by +10% and measure the change in monthly net profit.

    Returns:
        ``suggestions``: 3-5 improvement suggestions.
        ``sensitivity_analysis``: (factor name, impact) pairs sorted by degree of
        impact (largest absolute impact first); impact is the monthly net profit
        change in CNY for a +10% change in that factor.
        ``sensitivity_entry_order``: the same pairs in the fixed parameter entry order.
        ``sensitivity_ranking``: alias of ``sensitivity_analysis``.
    """
    if "net_profit" in analysis_results:
        base_net = float(analysis_results["net_profit"])
    else:
        base_net = _net_profit_for(project)

    entry_pairs: list[tuple[str, float]] = []
    for factor in SENSITIVITY_FACTORS:
        perturbed = _net_profit_for(project, factor, 1.0 + SENSITIVITY_STEP)
        entry_pairs.append((factor, float(perturbed - base_net)))

    ranking = sorted(entry_pairs, key=lambda item: abs(item[1]), reverse=True)
    suggestions = _build_suggestions(project, dict(analysis_results), ranking)
    return {
        "suggestions": suggestions,
        "sensitivity_analysis": ranking,
        "sensitivity_entry_order": entry_pairs,
        "sensitivity_ranking": ranking,
    }
