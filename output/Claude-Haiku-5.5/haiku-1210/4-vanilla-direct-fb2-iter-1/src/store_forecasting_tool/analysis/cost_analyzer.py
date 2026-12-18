"""Cost structure analysis, profit forecasting, break-even and sensitivity analysis."""

from __future__ import annotations

from typing import Any, Dict, List, Tuple

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36
NEVER_PAYBACK_MONTHS = 999.0
UNREACHABLE_BREAK_EVEN = 999999.0
PAYBACK_BENCHMARK_MONTHS = 24.0
RENT_RATIO_BENCHMARK = 0.12
LABOR_RATIO_BENCHMARK = 0.25
CHANNEL_FEE_BENCHMARK = 0.15
PERTURBATION = 0.10

# Tiered cost structures: (threshold, discount)
INGREDIENT_BULK_TIERS = ((30000.0, 0.06), (15000.0, 0.03))  # monthly revenue -> ingredient discount
DELIVERY_SUBSIDY_TIERS = ((200.0, 0.15), (100.0, 0.05))  # daily orders -> platform fee relief

SENSITIVITY_FACTORS = (
    ("Average item price", "price"),
    ("Daily orders", "orders"),
    ("Ingredient cost ratio", "ingredient_ratio"),
    ("Packaging cost ratio", "packaging_ratio"),
    ("Commission rate", "commission_rate"),
    ("Platform fee rate", "platform_fee_rate"),
    ("Monthly rent", "monthly_rent"),
    ("Monthly labor cost", "monthly_labor_cost"),
    ("Monthly marketing cost", "monthly_marketing_cost"),
    ("Initial investment (depreciation)", "monthly_depreciation"),
)


def _tier_rate(value: float, tiers) -> float:
    for threshold, rate in tiers:
        if value >= threshold:
            return rate
    return 0.0


def compute_monthly_economics(
    orders: float,
    price: float,
    ingredient_ratio: float,
    packaging_ratio: float,
    commission_rate: float,
    platform_fee_rate: float,
    monthly_rent: float,
    monthly_labor_cost: float,
    monthly_marketing_cost: float,
    monthly_depreciation: float,
) -> Dict[str, Any]:
    """Compute monthly economics for given volume and unit price."""
    orders = max(0.0, float(orders))
    price = max(0.0, float(price))
    monthly_orders = orders * DAYS_PER_MONTH
    revenue = monthly_orders * price

    ingredient_discount = _tier_rate(revenue, INGREDIENT_BULK_TIERS)
    platform_relief = _tier_rate(orders, DELIVERY_SUBSIDY_TIERS)
    effective_ingredient = ingredient_ratio * (1.0 - ingredient_discount)
    effective_platform = platform_fee_rate * (1.0 - platform_relief)

    ingredient_cost = revenue * effective_ingredient
    packaging_cost = revenue * packaging_ratio
    commission_cost = revenue * commission_rate
    platform_cost = revenue * effective_platform
    variable_total = ingredient_cost + packaging_cost + commission_cost + platform_cost

    variable_per_order = price * (
        effective_ingredient + packaging_ratio + commission_rate + effective_platform
    )
    contribution_per_order = price - variable_per_order
    contribution_monthly = revenue - variable_total

    fixed_breakdown = {
        "rent": float(monthly_rent),
        "labor": float(monthly_labor_cost),
        "marketing": float(monthly_marketing_cost),
        "depreciation": float(monthly_depreciation),
    }
    fixed_total = sum(fixed_breakdown.values())
    net_profit = contribution_monthly - fixed_total

    gross_margin = (
        (revenue - ingredient_cost - packaging_cost) / revenue * 100.0 if revenue > 0 else 0.0
    )

    return {
        "monthly_orders": monthly_orders,
        "monthly_revenue": revenue,
        "ingredient_cost": ingredient_cost,
        "packaging_cost": packaging_cost,
        "commission_cost": commission_cost,
        "platform_fee_cost": platform_cost,
        "monthly_variable_costs": variable_total,
        "variable_cost_per_order": variable_per_order,
        "contribution_per_order": contribution_per_order,
        "contribution_margin_ratio": (contribution_per_order / price) if price > 0 else 0.0,
        "monthly_contribution": contribution_monthly,
        "monthly_fixed_costs": fixed_total,
        "fixed_cost_breakdown": fixed_breakdown,
        "net_profit_monthly": net_profit,
        "gross_profit_margin": gross_margin,
        "ingredient_discount": ingredient_discount,
        "platform_relief": platform_relief,
    }


def _cost_inputs(project) -> Dict[str, float]:
    return {
        "ingredient_ratio": float(project.ingredient_cost_ratio),
        "packaging_ratio": float(project.packaging_cost_ratio),
        "commission_rate": float(project.commission_rate),
        "platform_fee_rate": float(project.platform_fee_rate),
        "monthly_rent": float(project.monthly_rent),
        "monthly_labor_cost": float(project.monthly_labor_cost),
        "monthly_marketing_cost": float(project.monthly_marketing_cost),
        "monthly_depreciation": float(project.initial_investment) / DEPRECIATION_MONTHS,
    }


def _payback(initial_investment: float, net_profit: float) -> float:
    if initial_investment <= 0:
        return 0.0
    if net_profit <= 0:
        return NEVER_PAYBACK_MONTHS
    return min(initial_investment / net_profit, NEVER_PAYBACK_MONTHS)


def analyze_costs_and_profits(project, prediction_results: dict) -> dict:
    """Analyze cost structure and profitability for the predicted order volume."""
    orders = float(prediction_results.get("predicted_daily_orders", 0.0))
    price = float(prediction_results.get("effective_unit_price", project.avg_item_price))
    inputs = _cost_inputs(project)
    econ = compute_monthly_economics(orders=orders, price=price, **inputs)

    net_profit = econ["net_profit_monthly"]
    payback = _payback(float(project.initial_investment), net_profit)
    cpo = econ["contribution_per_order"]
    fixed_total = econ["monthly_fixed_costs"]
    if cpo > 0:
        break_even = fixed_total / (cpo * DAYS_PER_MONTH)
    else:
        break_even = UNREACHABLE_BREAK_EVEN

    categories = project.normalized_categories() or {"main": 1.0}
    category_contribution = {
        name: {
            "share": share,
            "unit_contribution": cpo,
            "monthly_contribution": econ["monthly_contribution"] * share,
        }
        for name, share in categories.items()
    }

    variable_breakdown = {
        "ingredient": econ["ingredient_cost"],
        "packaging": econ["packaging_cost"],
        "commission": econ["commission_cost"],
        "platform_fee": econ["platform_fee_cost"],
    }
    cost_classification = {
        "fixed": ["rent", "labor", "marketing", "depreciation"],
        "variable": ["ingredient", "packaging", "commission", "platform_fee"],
    }
    total_costs = fixed_total + econ["monthly_variable_costs"]

    return {
        "predicted_daily_orders": orders,
        "avg_item_price": price,
        "gross_profit_margin": econ["gross_profit_margin"],
        "net_profit": net_profit,
        "payback_period_months": payback,
        "monthly_revenue": econ["monthly_revenue"],
        "monthly_fixed_costs": fixed_total,
        "monthly_variable_costs": econ["monthly_variable_costs"],
        "variable_cost_per_order": econ["variable_cost_per_order"],
        "contribution_per_order": cpo,
        "contribution_margin_ratio": econ["contribution_margin_ratio"],
        "monthly_contribution": econ["monthly_contribution"],
        "break_even_daily_orders": break_even,
        "fixed_cost_breakdown": econ["fixed_cost_breakdown"],
        "variable_cost_breakdown": variable_breakdown,
        "cost_classification": cost_classification,
        "fixed_cost_share": (fixed_total / total_costs) if total_costs > 0 else 0.0,
        "tier_adjustments": {
            "ingredient_discount": econ["ingredient_discount"],
            "platform_relief": econ["platform_relief"],
        },
        "category_contribution": category_contribution,
        "initial_investment": float(project.initial_investment),
    }


def perform_sensitivity_analysis(project, analysis_results: dict) -> dict:
    """Rank factors by impact on monthly net profit and generate improvement suggestions."""
    orders = float(analysis_results["predicted_daily_orders"])
    price = float(analysis_results["avg_item_price"])
    base_inputs = _cost_inputs(project)

    def net_for(o: float, p: float, inputs: Dict[str, float]) -> float:
        return compute_monthly_economics(orders=o, price=p, **inputs)["net_profit_monthly"]

    base_net = net_for(orders, price, base_inputs)
    ranking: List[Tuple[str, float]] = []
    for label, key in SENSITIVITY_FACTORS:
        o, p, inputs = orders, price, dict(base_inputs)
        if key == "orders":
            o = orders * (1.0 + PERTURBATION)
        elif key == "price":
            p = price * (1.0 + PERTURBATION)
        else:
            inputs[key] = inputs[key] * (1.0 + PERTURBATION)
        delta = net_for(o, p, inputs) - base_net
        ranking.append((label, round(delta, 2)))
    ranking.sort(key=lambda item: abs(item[1]), reverse=True)

    suggestions: List[str] = []
    ingredient_ratio = float(project.ingredient_cost_ratio)
    if ingredient_ratio > 0.35:
        suggestions.append(
            f"Ingredient cost ratio {ingredient_ratio:.1%} exceeds the 35% benchmark: renegotiate "
            "supplier prices, standardize portions, and consolidate purchasing to reach bulk discount tiers."
        )

    channel_fees = float(project.commission_rate) + float(project.platform_fee_rate)
    if channel_fees > CHANNEL_FEE_BENCHMARK:
        suggestions.append(
            f"Channel fees (commission + platform fee) total {channel_fees:.1%}: negotiate commission "
            "terms and grow private-domain repeat orders to reduce platform dependence."
        )

    revenue = float(analysis_results.get("monthly_revenue", 0.0))
    rent = float(project.monthly_rent)
    labor = float(project.monthly_labor_cost)
    if revenue > 0:
        rent_ratio = rent / revenue
        labor_ratio = labor / revenue
        if rent_ratio > RENT_RATIO_BENCHMARK:
            suggestions.append(
                f"Rent takes {rent_ratio:.1%} of revenue (benchmark {RENT_RATIO_BENCHMARK:.0%}): "
                "review lease terms or relocate to a lower-cost frontage."
            )
        if labor_ratio > LABOR_RATIO_BENCHMARK:
            suggestions.append(
                f"Labor cost takes {labor_ratio:.1%} of revenue (benchmark {LABOR_RATIO_BENCHMARK:.0%}): "
                "align shift scheduling with the weekday/weekend demand curve."
            )

    payback = float(analysis_results.get("payback_period_months", NEVER_PAYBACK_MONTHS))
    if payback > PAYBACK_BENCHMARK_MONTHS:
        suggestions.append(
            f"Payback period is {payback:.1f} months (target {PAYBACK_BENCHMARK_MONTHS:.0f}): "
            "consider lowering initial fit-out investment or raising order volume."
        )

    break_even = float(analysis_results.get("break_even_daily_orders", UNREACHABLE_BREAK_EVEN))
    if break_even < UNREACHABLE_BREAK_EVEN and orders < break_even * 1.2:
        suggestions.append(
            f"Forecast orders ({orders:.0f}/day) leave less than 20% margin over break-even "
            f"({break_even:.0f}/day): prioritize traffic acquisition and conversion campaigns."
        )

    if ranking:
        top_name, top_delta = ranking[0]
        suggestions.append(
            f"Monitor '{top_name}' closely: a 10% change moves monthly net profit by "
            f"{top_delta:+,.0f} CNY."
        )

    fallback = [
        "Use the weekday/weekend fluctuation curves to schedule staff and ingredient purchasing.",
        "Test subsidy rates near the 5% default and track demand uplift against the elasticity assumption.",
        "Balance the category mix to raise category match and in-store conversion.",
    ]
    for item in fallback:
        if len(suggestions) >= 3:
            break
        suggestions.append(item)

    return {
        "suggestions": suggestions[:5],
        "sensitivity_analysis": ranking,
    }
