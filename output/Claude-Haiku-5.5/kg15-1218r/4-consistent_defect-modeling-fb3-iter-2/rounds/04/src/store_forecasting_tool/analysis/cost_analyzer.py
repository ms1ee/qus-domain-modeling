"""Cost structure, contribution margin, break-even, sensitivity and improvement analysis."""

from __future__ import annotations

import math
from typing import Any, Dict, List, Mapping, Sequence, Tuple

from ..core.project_models import Project
from ..core.validation import get_benchmark
from .prediction_engine import predict_daily_orders

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36
SENSITIVITY_STEP = 0.10

# Tiered cost structures: (daily order threshold, discount rate).
INGREDIENT_BULK_TIERS: Tuple[Tuple[float, float], ...] = ((0.0, 0.0), (150.0, 0.03), (300.0, 0.06))
DELIVERY_SUBSIDY_TIERS: Tuple[Tuple[float, float], ...] = ((0.0, 0.0), (250.0, 0.20))

# Parameters entered by the user, in fixed input order, plus the adjustable factors.
FACTOR_PARAMETERS: Tuple[str, ...] = (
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


def _tier_discount(value: float, tiers: Sequence[Tuple[float, float]]) -> float:
    discount = 0.0
    for threshold, rate in tiers:
        if value >= threshold:
            discount = rate
    return discount


def analyze_costs_and_profits(project: Project, prediction_results: Mapping[str, Any]) -> Dict[str, Any]:
    """Compute revenue, cost structure, profit, payback and break-even figures.

    Monetary values are in the same currency unit as the input prices and costs.
    Profit figures are monthly. No returned value is None; a store that never
    pays back yields ``float('inf')`` for the payback period.
    """
    orders = max(0.0, float(prediction_results.get("predicted_daily_orders", 0.0)))
    subsidy_rate = float(getattr(project, "platform_subsidy_rate", 0.0))
    price = float(
        prediction_results.get("effective_price", project.avg_item_price * (1.0 - subsidy_rate))
    )

    ingredient_discount = _tier_discount(orders, INGREDIENT_BULK_TIERS)
    delivery_discount = _tier_discount(orders, DELIVERY_SUBSIDY_TIERS)

    ingredient_ratio = project.ingredient_cost_ratio * (1.0 - ingredient_discount)
    packaging_ratio = project.packaging_cost_ratio
    commission_ratio = project.commission_rate
    platform_fee_ratio = project.platform_fee_rate * (1.0 - delivery_discount)
    variable_ratio = ingredient_ratio + packaging_ratio + commission_ratio + platform_fee_ratio

    variable_cost_per_order = price * variable_ratio
    contribution_per_order = price - variable_cost_per_order
    contribution_margin_rate = contribution_per_order / price if price > 0 else 0.0

    monthly_orders = orders * DAYS_PER_MONTH
    monthly_revenue = monthly_orders * price
    monthly_variable_cost = monthly_orders * variable_cost_per_order
    monthly_gross_profit = monthly_revenue - monthly_variable_cost
    gross_profit_margin = monthly_gross_profit / monthly_revenue if monthly_revenue > 0 else 0.0

    monthly_depreciation = float(project.initial_investment) / DEPRECIATION_MONTHS
    monthly_rent = float(project.monthly_rent)
    monthly_labor = float(project.monthly_labor_cost)
    monthly_marketing = float(project.monthly_marketing_cost)
    monthly_fixed_cost = monthly_rent + monthly_labor + monthly_marketing + monthly_depreciation

    net_profit = monthly_gross_profit - monthly_fixed_cost

    if float(project.initial_investment) <= 0:
        payback_months = 0.0
    elif net_profit > 0:
        payback_months = float(project.initial_investment) / net_profit
    else:
        payback_months = math.inf

    if contribution_per_order > 0:
        break_even_daily_orders = monthly_fixed_cost / (DAYS_PER_MONTH * contribution_per_order)
        break_even_daily_revenue = break_even_daily_orders * price
    else:
        break_even_daily_orders = math.inf
        break_even_daily_revenue = math.inf

    rent_ratio = monthly_rent / monthly_revenue if monthly_revenue > 0 else 0.0
    labor_ratio = monthly_labor / monthly_revenue if monthly_revenue > 0 else 0.0

    total_category = sum(max(0.0, v) for v in project.categories.values())
    category_contribution = {}
    for name, value in project.categories.items():
        share = max(0.0, value) / total_category if total_category > 0 else 0.0
        category_contribution[name] = monthly_gross_profit * share

    cost_items: List[Dict[str, Any]] = [
        {"name": "rent", "cost_type": "fixed", "amount": monthly_rent},
        {"name": "equipment_depreciation", "cost_type": "fixed", "amount": monthly_depreciation},
        {"name": "core_personnel_salary", "cost_type": "fixed", "amount": monthly_labor},
        {"name": "promotion", "cost_type": "fixed", "amount": monthly_marketing},
        {"name": "ingredients", "cost_type": "variable", "amount": monthly_orders * price * ingredient_ratio},
        {"name": "packaging", "cost_type": "variable", "amount": monthly_orders * price * packaging_ratio},
        {"name": "commission", "cost_type": "variable", "amount": monthly_orders * price * commission_ratio},
        {"name": "platform_fee", "cost_type": "variable", "amount": monthly_orders * price * platform_fee_ratio},
    ]

    return {
        "predicted_daily_orders": orders,
        "avg_item_price": price,
        "gross_profit_margin": gross_profit_margin,
        "net_profit": net_profit,
        "payback_period_months": payback_months,
        "monthly_revenue": monthly_revenue,
        "monthly_variable_cost": monthly_variable_cost,
        "monthly_gross_profit": monthly_gross_profit,
        "monthly_fixed_cost": monthly_fixed_cost,
        "monthly_depreciation": monthly_depreciation,
        "variable_cost_per_order": variable_cost_per_order,
        "contribution_per_order": contribution_per_order,
        "contribution_margin_rate": contribution_margin_rate,
        "break_even_daily_orders": break_even_daily_orders,
        "break_even_daily_revenue": break_even_daily_revenue,
        "rent_ratio": rent_ratio,
        "labor_ratio": labor_ratio,
        "ingredient_discount": ingredient_discount,
        "delivery_fee_discount": delivery_discount,
        "cost_items": cost_items,
        "category_contribution": category_contribution,
    }


def _build_suggestions(project: Project, results: Mapping[str, Any]) -> List[str]:
    candidates: List[str] = []

    gpm = float(results["gross_profit_margin"])
    gpm_bench = get_benchmark("gross_profit_margin")
    if gpm_bench and gpm < gpm_bench.value:
        candidates.append(
            f"Gross profit margin is {gpm * 100:.1f}% against a benchmark of "
            f"{gpm_bench.value * 100:.0f}%: prioritise ingredient cost control "
            "(portion standards, bulk purchasing) and packaging spend."
        )

    ingredient_bench = get_benchmark("ingredient_cost_ratio")
    if ingredient_bench and project.ingredient_cost_ratio > ingredient_bench.value:
        candidates.append(
            f"Ingredient cost ratio is {project.ingredient_cost_ratio * 100:.1f}%, above the "
            f"{ingredient_bench.value * 100:.0f}% benchmark: renegotiate supplier prices and "
            "review the recipe cost of top-selling items."
        )

    channel_fee = project.commission_rate + project.platform_fee_rate
    if channel_fee > 0.25:
        candidates.append(
            f"Platform commission and delivery fees total {channel_fee * 100:.1f}% of price: "
            "shift repeat customers to self-ordering channels and negotiate fee tiers."
        )

    rent_bench = get_benchmark("rent_ratio")
    if rent_bench and float(results["rent_ratio"]) > rent_bench.value:
        candidates.append(
            f"Rent takes {results['rent_ratio'] * 100:.1f}% of revenue against a "
            f"{rent_bench.value * 100:.0f}% benchmark: renegotiate the lease or raise traffic."
        )

    conversion_bench = get_benchmark("conversion_rate")
    if conversion_bench and project.conversion_rate < conversion_bench.value:
        candidates.append(
            f"In-store conversion is {project.conversion_rate * 100:.1f}%, below the "
            f"{conversion_bench.value * 100:.0f}% benchmark: strengthen menu-category match "
            "and in-store promotion."
        )

    if float(results["net_profit"]) < 0:
        candidates.append(
            f"The store is loss-making at {results['predicted_daily_orders']:.1f} orders per day; "
            "it must reach the break-even volume to cover its fixed costs."
        )

    payback = float(results["payback_period_months"])
    payback_bench = get_benchmark("payback_period_months")
    if math.isfinite(payback) and payback_bench and payback > payback_bench.value:
        candidates.append(
            f"Payback period of {payback:.1f} months exceeds the {payback_bench.value:.0f}-month "
            "target: reduce the initial investment or raise order volume."
        )

    if project.categories:
        top_share = max(project.categories.values())
        if top_share > 0.6:
            candidates.append(
                f"One category accounts for {top_share * 100:.1f}% of the menu: diversify "
                "the category mix to reduce demand concentration risk."
            )

    fillers = [
        "Align staffing with the weekday, weekend and holiday volume curves to control labour cost.",
        "Review marketing spend against order growth every month and cut underperforming campaigns.",
        "Run a controlled price test to validate the assumed price elasticity before changing prices.",
        "Track the effect of platform subsidies on contribution margin before expanding subsidy campaigns.",
    ]
    selected = candidates[:5]
    index = 0
    while len(selected) < 3 and index < len(fillers):
        selected.append(fillers[index])
        index += 1
    return selected[:5]


def perform_sensitivity_analysis(project: Project, analysis_results: Mapping[str, Any]) -> Dict[str, Any]:
    """Run one-at-a-time sensitivity analysis and derive improvement suggestions.

    Each factor is increased by 10% and the absolute change in monthly net profit
    is measured. Returns:
        "sensitivity_analysis": list of (factor name, impact) pairs, most impactful first
        "key_factors": top factors as dicts with name, impact and input_order,
                       listed in fixed input order
        "suggestions": 3 to 5 improvement suggestion strings
    """
    base_net = float(analysis_results["net_profit"])

    impacts: List[Tuple[str, int, float]] = []
    for input_order, parameter in enumerate(FACTOR_PARAMETERS):
        if not hasattr(project, parameter):
            continue
        base_value = float(getattr(project, parameter))
        perturbed = project.clone_with(**{parameter: base_value * (1.0 + SENSITIVITY_STEP)})
        prediction = predict_daily_orders(perturbed)
        perturbed_results = analyze_costs_and_profits(perturbed, prediction)
        impact = abs(float(perturbed_results["net_profit"]) - base_net)
        impacts.append((parameter, input_order, float(impact)))

    ranked = sorted(impacts, key=lambda item: (-item[2], item[1]))
    sensitivity_analysis: List[Tuple[str, float]] = [(name, impact) for name, _, impact in ranked]

    top_factors = ranked[: max(3, min(5, len(ranked)))]
    key_factors = [
        {
            "name": name,
            "impact": impact,
            "input_order": input_order,
            "rank": rank,
        }
        for rank, (name, input_order, impact) in enumerate(
            sorted(ranked, key=lambda item: (-item[2], item[1])), start=1
        )
        if (name, input_order, impact) in top_factors
    ]
    key_factors.sort(key=lambda item: item["input_order"])

    suggestions = _build_suggestions(project, analysis_results)

    return {
        "sensitivity_analysis": sensitivity_analysis,
        "key_factors": key_factors,
        "suggestions": suggestions,
    }
