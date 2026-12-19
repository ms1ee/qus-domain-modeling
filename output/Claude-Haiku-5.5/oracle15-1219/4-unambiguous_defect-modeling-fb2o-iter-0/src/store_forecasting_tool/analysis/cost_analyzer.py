"""Cost structure, contribution margin, break-even, profit and sensitivity analysis."""
from __future__ import annotations

from dataclasses import replace
from typing import Any, Dict, List, Optional, Tuple

from ..core.benchmarks import compare_with_benchmark
from ..core.project_models import Project
from .prediction_engine import predict_daily_orders

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36
MAX_PAYBACK_MONTHS = 999.0
MAX_BREAK_EVEN_ORDERS = 1_000_000.0
SENSITIVITY_PERTURBATION = 0.10

# Tiered cost structure: (minimum daily orders, rate, description)
INGREDIENT_BULK_TIERS: List[Tuple[float, float, str]] = [
    (200.0, 0.02, "Bulk ingredient tier 1: 2% ingredient discount at 200+ orders/day"),
    (300.0, 0.04, "Bulk ingredient tier 2: 4% ingredient discount at 300+ orders/day"),
    (450.0, 0.06, "Bulk ingredient tier 3: 6% ingredient discount at 450+ orders/day"),
]
DELIVERY_SUBSIDY_TIERS: List[Tuple[float, float, str]] = [
    (250.0, 0.01, "Delivery subsidy tier 1: platform fee reduced by 1 pp at 250+ orders/day"),
    (400.0, 0.02, "Delivery subsidy tier 2: platform fee reduced by 2 pp at 400+ orders/day"),
]

SENSITIVITY_FACTORS = (
    "avg_item_price",
    "daily_customers",
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
    "monthly_rent",
    "monthly_labor_cost",
    "monthly_marketing_cost",
    "platform_subsidy_rate",
    "price_elasticity_coefficient",
    "category_influence_factor",
)


def _select_tier(tiers: List[Tuple[float, float, str]], daily_orders: float) -> Optional[Tuple[float, str]]:
    chosen: Optional[Tuple[float, str]] = None
    for threshold, rate, description in tiers:
        if daily_orders >= threshold:
            chosen = (rate, description)
    return chosen


def _tiered_rates(project: Project, daily_orders: float) -> Tuple[float, float, List[str]]:
    """Apply bulk ingredient discounts and delivery subsidies based on order volume."""
    ingredient_ratio = float(project.ingredient_cost_ratio)
    platform_fee = float(project.platform_fee_rate)
    applied: List[str] = []

    ingredient_tier = _select_tier(INGREDIENT_BULK_TIERS, daily_orders)
    if ingredient_tier is not None:
        rate, description = ingredient_tier
        ingredient_ratio *= (1.0 - rate)
        applied.append(description)

    delivery_tier = _select_tier(DELIVERY_SUBSIDY_TIERS, daily_orders)
    if delivery_tier is not None:
        rate, description = delivery_tier
        platform_fee = max(0.0, platform_fee - rate)
        applied.append(description)

    return ingredient_ratio, platform_fee, applied


def _payback_months(initial_investment: float, monthly_net_profit: float) -> float:
    if initial_investment <= 0:
        return 0.0
    if monthly_net_profit <= 0:
        return MAX_PAYBACK_MONTHS
    return min(initial_investment / monthly_net_profit, MAX_PAYBACK_MONTHS)


def analyze_costs_and_profits(project: Project, prediction_results: Dict[str, Any]) -> Dict[str, Any]:
    """Compute fixed/variable costs, contribution margin, break-even and profit KPIs."""
    daily_orders = float(prediction_results["predicted_daily_orders"])
    price = float(prediction_results["customer_unit_price"])
    list_price = float(project.avg_item_price)

    ingredient_ratio, platform_fee_rate, tiers_applied = _tiered_rates(project, daily_orders)
    packaging_ratio = float(project.packaging_cost_ratio)
    commission_rate = float(project.commission_rate)

    # Per-order variable costs (revenue-based).
    ingredient_per_order = price * ingredient_ratio
    packaging_per_order = price * packaging_ratio
    commission_per_order = price * commission_rate
    platform_per_order = price * platform_fee_rate
    cogs_per_order = ingredient_per_order + packaging_per_order
    variable_per_order = cogs_per_order + commission_per_order + platform_per_order
    unit_contribution = price - variable_per_order
    contribution_margin_ratio = unit_contribution / price if price > 0 else 0.0

    # Fixed costs (monthly), depreciation of initial investment over DEPRECIATION_MONTHS.
    initial_investment = float(project.initial_investment)
    monthly_depreciation = initial_investment / DEPRECIATION_MONTHS
    monthly_rent = float(project.monthly_rent)
    monthly_labor = float(project.monthly_labor_cost)
    monthly_marketing = float(project.monthly_marketing_cost)
    monthly_fixed = monthly_rent + monthly_labor + monthly_marketing + monthly_depreciation
    daily_fixed = monthly_fixed / DAYS_PER_MONTH

    # Monthly performance.
    daily_revenue = daily_orders * price
    monthly_revenue = daily_revenue * DAYS_PER_MONTH
    monthly_variable = daily_orders * variable_per_order * DAYS_PER_MONTH
    monthly_cogs = daily_orders * cogs_per_order * DAYS_PER_MONTH
    gross_profit = monthly_revenue - monthly_cogs
    gross_profit_margin = gross_profit / monthly_revenue if monthly_revenue > 0 else 0.0
    net_profit = monthly_revenue - monthly_variable - monthly_fixed
    net_profit_margin = net_profit / monthly_revenue if monthly_revenue > 0 else 0.0
    payback = _payback_months(initial_investment, net_profit)

    # Break-even analysis.
    if unit_contribution > 0:
        break_even_orders = min(daily_fixed / unit_contribution, MAX_BREAK_EVEN_ORDERS)
    else:
        break_even_orders = MAX_BREAK_EVEN_ORDERS
    break_even_revenue_daily = break_even_orders * price

    total_share = sum(float(v) for v in project.categories.values()) or 1.0
    contribution_by_category = {
        name: round(unit_contribution * float(share) / total_share, 4)
        for name, share in project.categories.items()
    }

    return {
        "predicted_daily_orders": daily_orders,
        "avg_item_price": list_price,
        "customer_unit_price": price,
        "daily_revenue": daily_revenue,
        "monthly_revenue": monthly_revenue,
        "monthly_variable_cost": monthly_variable,
        "monthly_fixed_cost": monthly_fixed,
        "fixed_cost_daily": daily_fixed,
        "variable_cost_per_order": variable_per_order,
        "unit_contribution": unit_contribution,
        "contribution_margin_ratio": contribution_margin_ratio,
        "contribution_by_category": contribution_by_category,
        "gross_profit_margin": gross_profit_margin,
        "net_profit": net_profit,
        "net_profit_margin": net_profit_margin,
        "payback_period_months": payback,
        "break_even_daily_orders": break_even_orders,
        "break_even_revenue_daily": break_even_revenue_daily,
        "cost_breakdown_monthly": {
            "rent": monthly_rent,
            "labor": monthly_labor,
            "marketing": monthly_marketing,
            "depreciation": monthly_depreciation,
            "ingredients": daily_orders * ingredient_per_order * DAYS_PER_MONTH,
            "packaging": daily_orders * packaging_per_order * DAYS_PER_MONTH,
            "commission": daily_orders * commission_per_order * DAYS_PER_MONTH,
            "platform_fee": daily_orders * platform_per_order * DAYS_PER_MONTH,
        },
        "tier_rules_applied": tiers_applied,
    }


def _run_scenario(project: Project) -> Dict[str, Any]:
    predictions = predict_daily_orders(project)
    return analyze_costs_and_profits(project, predictions)


def _build_suggestions(
    project: Project,
    analysis: Dict[str, Any],
    ranked: List[Tuple[str, float]],
) -> List[str]:
    issues: List[str] = []
    orders = float(analysis["predicted_daily_orders"])
    break_even = float(analysis["break_even_daily_orders"])
    monthly_revenue = float(analysis["monthly_revenue"])
    gross_margin = float(analysis["gross_profit_margin"])
    payback = float(analysis["payback_period_months"])
    net_profit = float(analysis["net_profit"])

    if net_profit <= 0:
        issues.append(
            "The store is loss-making under current assumptions; prioritise cost reduction "
            "and revenue growth before expansion."
        )
    if orders < break_even:
        issues.append(
            f"Daily orders ({orders:.0f}) fall short of break-even ({break_even:.0f}); "
            "raise traffic through exposure and marketing, and improve in-store conversion."
        )
    if gross_margin < 0.60:
        issues.append(
            f"Gross profit margin is {gross_margin:.1%}, below the 60% benchmark; review "
            "ingredient and packaging costs or revise pricing."
        )
    if monthly_revenue > 0:
        rent_ratio = float(project.monthly_rent) / monthly_revenue
        labor_ratio = float(project.monthly_labor_cost) / monthly_revenue
        if rent_ratio > 0.12:
            issues.append(
                f"Rent takes {rent_ratio:.1%} of revenue (benchmark <= 12%); negotiate lease "
                "terms or improve sales density."
            )
        if labor_ratio > 0.30:
            issues.append(
                f"Labor takes {labor_ratio:.1%} of revenue (benchmark <= 30%); optimise shift "
                "scheduling and core staffing."
            )
    channel_costs = float(project.commission_rate) + float(project.platform_fee_rate)
    if channel_costs > 0.25:
        issues.append(
            f"Platform commission and fees total {channel_costs:.1%}; negotiate rates or grow "
            "private-domain orders."
        )
    if float(project.platform_subsidy_rate) > 0.08:
        issues.append(
            f"Platform subsidy of {float(project.platform_subsidy_rate):.1%} erodes unit price; "
            "limit subsidy campaigns to peak periods."
        )
    if payback > 24:
        issues.append(
            f"Payback period of {payback:.1f} months exceeds 24 months; consider reducing "
            "initial investment or improving net margin."
        )

    if ranked:
        issues.append(
            f"Most sensitive driver is '{ranked[0][0]}'; monitor and manage it closely."
        )

    if not issues:
        return ["Current assumptions are healthy; maintain operations and monitor the top sensitivity driver."]
    return issues[:5]


def perform_sensitivity_analysis(project: Project, analysis_results: Dict[str, Any]) -> Dict[str, Any]:
    """Rank key factors by the impact of a +10% change on monthly net profit.

    Returns {"suggestions": [...], "sensitivity_analysis": [(factor, score), ...]}
    where scores are sorted from most to least sensitive.
    """
    base_net = float(analysis_results["net_profit"])
    denominator = max(abs(base_net), 1.0)

    scored: List[Tuple[str, float]] = []
    for factor in SENSITIVITY_FACTORS:
        original = float(getattr(project, factor))
        changed = replace(project, **{factor: original * (1.0 + SENSITIVITY_PERTURBATION)})
        scenario = _run_scenario(changed)
        delta = float(scenario["net_profit"]) - base_net
        scored.append((factor, round(abs(delta) / denominator, 4)))

    ranked = sorted(scored, key=lambda item: item[1], reverse=True)
    suggestions = _build_suggestions(project, analysis_results, ranked)
    return {"suggestions": suggestions, "sensitivity_analysis": ranked}


def benchmark_status(analysis: Dict[str, Any], project: Project) -> Dict[str, str]:
    """Compare key metrics with industry benchmarks."""
    monthly_revenue = float(analysis["monthly_revenue"])
    status: Dict[str, str] = {}
    status["gross_profit_margin"] = compare_with_benchmark(
        "gross_profit_margin", float(analysis["gross_profit_margin"])
    )
    status["net_profit_margin"] = compare_with_benchmark(
        "net_profit_margin", float(analysis["net_profit_margin"])
    )
    status["ingredient_cost_ratio"] = compare_with_benchmark(
        "ingredient_cost_ratio", float(project.ingredient_cost_ratio)
    )
    status["packaging_cost_ratio"] = compare_with_benchmark(
        "packaging_cost_ratio", float(project.packaging_cost_ratio)
    )
    status["conversion_rate"] = compare_with_benchmark(
        "conversion_rate", float(project.conversion_rate)
    )
    status["payback_period_months"] = compare_with_benchmark(
        "payback_period_months", float(analysis["payback_period_months"])
    )
    if monthly_revenue > 0:
        status["rent_ratio"] = compare_with_benchmark(
            "rent_ratio", float(project.monthly_rent) / monthly_revenue
        )
        status["labor_ratio"] = compare_with_benchmark(
            "labor_ratio", float(project.monthly_labor_cost) / monthly_revenue
        )
    return status
