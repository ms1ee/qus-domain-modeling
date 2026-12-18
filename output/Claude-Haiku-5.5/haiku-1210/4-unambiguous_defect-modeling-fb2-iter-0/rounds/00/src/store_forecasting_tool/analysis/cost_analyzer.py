"""Cost structure, contribution margin, break-even, scenario and sensitivity analysis."""

from __future__ import annotations

import math
from typing import Dict, List, Tuple

from ..core.project_models import Project
from .prediction_engine import predict_daily_orders

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36
PAYBACK_BENCHMARK_MONTHS = 36.0
INGREDIENT_DISCOUNT_TIERS: Tuple[Tuple[float, float], ...] = ((400.0, 0.06), (200.0, 0.03))
PLATFORM_REBATE_TIERS: Tuple[Tuple[float, float], ...] = ((300.0, 0.20),)
SCENARIO_FACTORS: Tuple[float, ...] = (0.50, 0.75, 1.00, 1.25, 1.50)
SENSITIVITY_STEP = 0.10
SENSITIVITY_FACTORS: Tuple[Tuple[str, str], ...] = (
    ("Daily customers", "daily_customers"),
    ("Conversion rate", "conversion_rate"),
    ("Average item price", "avg_item_price"),
    ("Platform subsidy rate", "subsidy_rate"),
    ("Price elasticity", "price_elasticity"),
    ("Category influence factor", "category_influence_factor"),
    ("Ingredient cost ratio", "ingredient_cost_ratio"),
    ("Packaging cost ratio", "packaging_cost_ratio"),
    ("Monthly rent", "monthly_rent"),
    ("Monthly labor cost", "monthly_labor_cost"),
    ("Monthly marketing cost", "monthly_marketing_cost"),
    ("Commission rate", "commission_rate"),
    ("Platform fee rate", "platform_fee_rate"),
    ("Initial investment", "initial_investment"),
)

LABOR_RATIO_BENCHMARK = 0.25
RENT_RATIO_BENCHMARK = 0.12
MARKETING_RATIO_BENCHMARK = 0.05
DELIVERY_RATIO_BENCHMARK = 0.20
GROSS_MARGIN_BENCHMARK = 0.60
MARGIN_OF_SAFETY_BENCHMARK = 0.20
SUBSIDY_BENCHMARK = 0.10
MAX_SUGGESTIONS = 5


def ingredient_discount(daily_orders: float) -> float:
    """Bulk purchasing discount on ingredients for the reached volume tier."""
    for threshold, discount in INGREDIENT_DISCOUNT_TIERS:
        if daily_orders >= threshold:
            return discount
    return 0.0


def platform_rebate(daily_orders: float) -> float:
    """Delivery platform fee rebate for reaching a volume threshold."""
    for threshold, rebate in PLATFORM_REBATE_TIERS:
        if daily_orders >= threshold:
            return rebate
    return 0.0


def analyze_costs_and_profits(project: Project, prediction_results: dict) -> dict:
    """Compute unit economics, fixed/variable costs, profit, payback and break-even.

    ``net_profit`` is the monthly net profit (CNY). ``avg_item_price`` is the
    customer unit price after the platform subsidy. Infinite values are used
    when a store never breaks even or never pays back.
    """
    orders = float(prediction_results["average_daily_orders"])
    price = float(project.avg_item_price)
    eff_price = price * (1.0 - project.subsidy_rate)

    discount = ingredient_discount(orders)
    rebate = platform_rebate(orders)

    ingredient_per_order = price * project.ingredient_cost_ratio * (1.0 - discount)
    packaging_per_order = price * project.packaging_cost_ratio
    commission_per_order = eff_price * project.commission_rate
    platform_per_order = eff_price * project.platform_fee_rate * (1.0 - rebate)
    variable_per_order = ingredient_per_order + packaging_per_order + commission_per_order + platform_per_order
    contribution_per_order = eff_price - variable_per_order
    cogs_per_order = ingredient_per_order + packaging_per_order

    gross_margin = (eff_price - cogs_per_order) / eff_price if eff_price > 0 else 0.0
    contribution_ratio = contribution_per_order / eff_price if eff_price > 0 else 0.0

    daily_revenue = orders * eff_price
    daily_variable = orders * variable_per_order
    depreciation_monthly = project.initial_investment / DEPRECIATION_MONTHS
    monthly_fixed = (
        project.monthly_rent
        + project.monthly_labor_cost
        + project.monthly_marketing_cost
        + depreciation_monthly
    )
    daily_fixed = monthly_fixed / DAYS_PER_MONTH
    monthly_revenue = daily_revenue * DAYS_PER_MONTH
    monthly_variable = daily_variable * DAYS_PER_MONTH
    net_profit = monthly_revenue - monthly_variable - monthly_fixed

    if project.initial_investment <= 0:
        payback = 0.0
    elif net_profit > 0:
        payback = project.initial_investment / net_profit
    else:
        payback = math.inf

    if contribution_per_order > 0:
        break_even_orders = daily_fixed / contribution_per_order
        break_even_revenue = break_even_orders * eff_price
    else:
        break_even_orders = math.inf
        break_even_revenue = math.inf

    if orders > 0 and math.isfinite(break_even_orders):
        margin_of_safety = (orders - break_even_orders) / orders
    else:
        margin_of_safety = 0.0

    category_contributions: Dict[str, Dict[str, float]] = {}
    for cat_name, share in project.categories.items():
        category_contributions[cat_name] = {
            "share": share,
            "unit_contribution": contribution_per_order,
            "daily_contribution": orders * share * contribution_per_order,
        }

    scenarios: List[Dict[str, object]] = []
    for factor in SCENARIO_FACTORS:
        volume = orders * factor
        revenue = volume * eff_price
        cost = daily_fixed + volume * variable_per_order
        scenarios.append(
            {
                "scenario": f"{int(round(factor * 100))}% of predicted volume",
                "daily_orders": volume,
                "daily_revenue": revenue,
                "daily_cost": cost,
                "daily_profit": revenue - cost,
            }
        )

    return {
        "predicted_daily_orders": orders,
        "avg_item_price": eff_price,
        "gross_profit_margin": gross_margin,
        "net_profit": net_profit,
        "payback_period_months": payback,
        "list_price": price,
        "subsidy_rate": project.subsidy_rate,
        "ingredient_discount": discount,
        "platform_rebate": rebate,
        "ingredient_cost_per_order": ingredient_per_order,
        "packaging_cost_per_order": packaging_per_order,
        "commission_per_order": commission_per_order,
        "platform_fee_per_order": platform_per_order,
        "variable_cost_per_order": variable_per_order,
        "contribution_per_order": contribution_per_order,
        "contribution_margin_ratio": contribution_ratio,
        "daily_revenue": daily_revenue,
        "daily_variable_cost": daily_variable,
        "daily_fixed_cost": daily_fixed,
        "monthly_fixed_cost": monthly_fixed,
        "monthly_revenue": monthly_revenue,
        "depreciation_monthly": depreciation_monthly,
        "break_even_orders": break_even_orders,
        "break_even_revenue": break_even_revenue,
        "margin_of_safety": margin_of_safety,
        "category_contributions": category_contributions,
        "scenarios": scenarios,
    }


def _build_suggestions(project: Project, results: dict, ranking: List[Tuple[str, float]]) -> List[str]:
    """Create prioritised improvement suggestions; the count is driven by detected issues."""
    issues: List[Tuple[float, str]] = []
    revenue = float(results["monthly_revenue"])

    if revenue > 0:
        labor_ratio = project.monthly_labor_cost / revenue
        if labor_ratio > LABOR_RATIO_BENCHMARK:
            issues.append((
                labor_ratio / LABOR_RATIO_BENCHMARK - 1.0,
                f"Labor cost is {labor_ratio:.1%} of revenue (benchmark {LABOR_RATIO_BENCHMARK:.0%}): "
                "optimise shift scheduling and cross-train staff for peak hours.",
            ))
        rent_ratio = project.monthly_rent / revenue
        if rent_ratio > RENT_RATIO_BENCHMARK:
            issues.append((
                rent_ratio / RENT_RATIO_BENCHMARK - 1.0,
                f"Rent is {rent_ratio:.1%} of revenue (benchmark {RENT_RATIO_BENCHMARK:.0%}): "
                "renegotiate the lease or consider a smaller footprint.",
            ))
        marketing_ratio = project.monthly_marketing_cost / revenue
        if marketing_ratio > MARKETING_RATIO_BENCHMARK:
            issues.append((
                marketing_ratio / MARKETING_RATIO_BENCHMARK - 1.0,
                f"Marketing spend is {marketing_ratio:.1%} of revenue (benchmark "
                f"{MARKETING_RATIO_BENCHMARK:.0%}): focus promotions on high-conversion channels.",
            ))

    delivery_ratio = project.commission_rate + project.platform_fee_rate
    if delivery_ratio > DELIVERY_RATIO_BENCHMARK:
        issues.append((
            delivery_ratio / DELIVERY_RATIO_BENCHMARK - 1.0,
            f"Platform commission and fees total {delivery_ratio:.1%} of price (benchmark "
            f"{DELIVERY_RATIO_BENCHMARK:.0%}): negotiate platform rates and grow direct in-store sales.",
        ))

    gross_margin = float(results["gross_profit_margin"])
    if gross_margin < GROSS_MARGIN_BENCHMARK:
        issues.append((
            (GROSS_MARGIN_BENCHMARK - gross_margin) / GROSS_MARGIN_BENCHMARK,
            f"Gross profit margin is {gross_margin:.1%} (benchmark {GROSS_MARGIN_BENCHMARK:.0%}): "
            "reduce ingredient waste, tighten portion control or buy in bulk.",
        ))

    payback = float(results["payback_period_months"])
    if not math.isfinite(payback):
        issues.append((1.0, "The store never pays back its investment at current volume: "
                            "raise order volume or reduce fixed costs."))
    elif payback > PAYBACK_BENCHMARK_MONTHS:
        issues.append((
            payback / PAYBACK_BENCHMARK_MONTHS - 1.0,
            f"Payback period is {payback:.1f} months (benchmark {PAYBACK_BENCHMARK_MONTHS:.0f}): "
            "review investment size and improve profitability.",
        ))

    margin_of_safety = float(results["margin_of_safety"])
    if margin_of_safety < MARGIN_OF_SAFETY_BENCHMARK:
        issues.append((
            (MARGIN_OF_SAFETY_BENCHMARK - margin_of_safety) / MARGIN_OF_SAFETY_BENCHMARK,
            f"Margin of safety is {margin_of_safety:.1%} (benchmark {MARGIN_OF_SAFETY_BENCHMARK:.0%}): "
            "invest in traffic and in-store conversion to widen the buffer above break-even.",
        ))

    if float(results["net_profit"]) <= 0:
        issues.append((2.0, "The store is loss-making at current volume: reduce fixed costs "
                            "or increase daily orders."))

    if project.subsidy_rate > SUBSIDY_BENCHMARK:
        issues.append((
            project.subsidy_rate / SUBSIDY_BENCHMARK - 1.0,
            f"Platform subsidy of {project.subsidy_rate:.1%} erodes unit price: "
            "limit subsidised campaigns to peak periods.",
        ))

    if ranking:
        top_name, top_impact = ranking[0]
        issues.append((
            abs(top_impact),
            f"The most sensitive driver is '{top_name}' ({top_impact:+.1%} net profit change "
            "for a +10% change): prioritise it in planning.",
        ))

    if not issues:
        return ["No critical issues detected; maintain current operating parameters and review monthly."]

    issues.sort(key=lambda item: item[0], reverse=True)
    count = min(len(issues), MAX_SUGGESTIONS)
    return [text for _, text in issues[:count]]


def perform_sensitivity_analysis(project: Project, analysis_results: dict) -> dict:
    """Rank factors by their effect on monthly net profit and build improvement suggestions.

    Each factor is raised by 10% in turn; ``sensitivity_analysis`` holds
    ``(factor name, relative net profit change)`` pairs sorted by absolute impact.
    """
    base_results = analyze_costs_and_profits(project, predict_daily_orders(project))
    base_profit = float(base_results["net_profit"])

    ranking: List[Tuple[str, float]] = []
    for label, attr in SENSITIVITY_FACTORS:
        original = float(getattr(project, attr))
        changed = project.copy_with(**{attr: original * (1.0 + SENSITIVITY_STEP)})
        changed_results = analyze_costs_and_profits(changed, predict_daily_orders(changed))
        delta = float(changed_results["net_profit"]) - base_profit
        impact = delta / abs(base_profit) if abs(base_profit) > 1e-9 else delta
        ranking.append((label, round(float(impact), 4)))
    ranking.sort(key=lambda item: abs(item[1]), reverse=True)

    source = analysis_results if "monthly_revenue" in analysis_results else base_results
    suggestions = _build_suggestions(project, source, ranking)
    return {"suggestions": suggestions, "sensitivity_analysis": ranking}
