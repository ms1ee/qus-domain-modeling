"""Cost structure, contribution margin, profit, break-even and sensitivity analysis."""

from __future__ import annotations

import dataclasses
from typing import Dict, List, Mapping, Sequence, Tuple

from ..config import (
    BENCHMARKS,
    DAYS_PER_MONTH,
    DELIVERY_SUBSIDY_TIERS,
    DEPRECIATION_MONTHS,
    INGREDIENT_BULK_TIERS,
)
from ..core.project_models import Project
from .prediction_engine import predict_daily_orders

SENSITIVITY_FACTORS: Tuple[str, ...] = (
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

FACTOR_LABELS: Dict[str, str] = {
    "avg_item_price": "average item price",
    "daily_customers": "daily customer traffic",
    "conversion_rate": "in-store conversion rate",
    "ingredient_cost_ratio": "ingredient cost ratio",
    "packaging_cost_ratio": "packaging cost ratio",
    "monthly_rent": "monthly rent",
    "monthly_labor_cost": "monthly labor cost",
    "monthly_marketing_cost": "monthly marketing cost",
    "commission_rate": "commission rate",
    "platform_fee_rate": "platform fee rate",
    "initial_investment": "initial investment",
    "platform_subsidy_rate": "platform subsidy rate",
    "price_elasticity": "price elasticity coefficient",
    "category_influence_factor": "category influence factor",
}


def _tier_value(value: float, tiers: Sequence[Tuple[float, float]]) -> float:
    """Return the value of the highest tier whose threshold is reached."""
    result = 0.0
    for threshold, tier_value in tiers:
        if value >= threshold:
            result = tier_value
    return result


def compute_financials(project: Project, prediction_results: Mapping[str, object]) -> Dict[str, object]:
    """Core financial model shared by the analysis and sensitivity routines."""
    daily_orders = max(0.0, float(prediction_results["predicted_daily_orders"]))
    default_price = project.avg_item_price * (1.0 - project.platform_subsidy_rate)
    price = float(prediction_results.get("adjusted_unit_price", default_price))
    days = DAYS_PER_MONTH

    monthly_orders = daily_orders * days
    daily_revenue = daily_orders * price
    monthly_revenue = monthly_orders * price

    applied_tiers: List[str] = []
    ingredient_discount = _tier_value(monthly_revenue, INGREDIENT_BULK_TIERS)
    if ingredient_discount > 0:
        applied_tiers.append(f"Ingredient bulk-purchase discount {ingredient_discount:.0%}")
    platform_reduction = _tier_value(daily_orders, DELIVERY_SUBSIDY_TIERS)
    if platform_reduction > 0:
        applied_tiers.append(f"Delivery subsidy reduces platform fee by {platform_reduction:.1%}")

    ingredient_ratio = project.ingredient_cost_ratio * (1.0 - ingredient_discount)
    platform_fee_ratio = max(0.0, project.platform_fee_rate - platform_reduction)

    ingredient_unit = price * ingredient_ratio
    packaging_unit = price * project.packaging_cost_ratio
    commission_unit = price * project.commission_rate
    platform_unit = price * platform_fee_ratio
    cogs_unit = ingredient_unit + packaging_unit
    variable_unit = cogs_unit + commission_unit + platform_unit
    unit_contribution = price - variable_unit
    contribution_margin_rate = unit_contribution / price if price > 0 else 0.0

    monthly_cogs = cogs_unit * monthly_orders
    gross_profit = monthly_revenue - monthly_cogs
    gross_profit_margin = gross_profit / monthly_revenue if monthly_revenue > 0 else 0.0

    monthly_variable = variable_unit * monthly_orders
    equipment_depreciation = project.initial_investment / DEPRECIATION_MONTHS
    monthly_fixed = (
        project.monthly_rent
        + project.monthly_labor_cost
        + project.monthly_marketing_cost
        + equipment_depreciation
    )
    net_profit = monthly_revenue - monthly_variable - monthly_fixed

    if net_profit > 0:
        payback = project.initial_investment / net_profit if project.initial_investment > 0 else 0.0
    else:
        payback = -1.0

    if unit_contribution > 0 and price > 0:
        break_even_daily = monthly_fixed / (days * unit_contribution)
        break_even_revenue = break_even_daily * days * price
    else:
        break_even_daily = -1.0
        break_even_revenue = -1.0

    categories = project.normalized_categories()
    category_contributions = {
        name: share * monthly_orders * unit_contribution for name, share in categories.items()
    }

    return {
        "predicted_daily_orders": daily_orders,
        "avg_item_price": price,
        "gross_profit_margin": gross_profit_margin,
        "net_profit": net_profit,
        "payback_period_months": payback,
        "daily_revenue": daily_revenue,
        "monthly_revenue": monthly_revenue,
        "monthly_orders": monthly_orders,
        "gross_profit": gross_profit,
        "monthly_variable_costs": monthly_variable,
        "monthly_fixed_costs": monthly_fixed,
        "monthly_rent": project.monthly_rent,
        "monthly_labor_cost": project.monthly_labor_cost,
        "monthly_marketing_cost": project.monthly_marketing_cost,
        "equipment_depreciation": equipment_depreciation,
        "variable_cost_per_order": variable_unit,
        "ingredient_cost_per_order": ingredient_unit,
        "packaging_cost_per_order": packaging_unit,
        "commission_cost_per_order": commission_unit,
        "platform_fee_per_order": platform_unit,
        "unit_contribution": unit_contribution,
        "contribution_margin_rate": contribution_margin_rate,
        "break_even_daily_orders": break_even_daily,
        "break_even_revenue": break_even_revenue,
        "ingredient_cost_ratio_effective": ingredient_ratio,
        "platform_fee_rate_effective": platform_fee_ratio,
        "applied_tiers": applied_tiers,
        "category_contributions": category_contributions,
    }


def analyze_costs_and_profits(project: Project, prediction_results: Mapping[str, object]) -> Dict[str, object]:
    """Cost structure, contribution margin, profit and payback analysis."""
    return compute_financials(project, prediction_results)


def _with_value(project: Project, factor: str, value: float) -> Project:
    return dataclasses.replace(project, **{factor: value})


def _net_profit_for(project: Project) -> float:
    prediction = predict_daily_orders(project)
    return float(compute_financials(project, prediction)["net_profit"])


def perform_sensitivity_analysis(project: Project, analysis_results: Mapping[str, object]) -> Dict[str, object]:
    """Rank factors by net profit swing for a +/-10% change, and give suggestions."""
    if "net_profit" in analysis_results:
        base = dict(analysis_results)
    else:
        base = compute_financials(project, predict_daily_orders(project))

    scores: List[Tuple[str, float]] = []
    for factor in SENSITIVITY_FACTORS:
        value = float(getattr(project, factor))
        if value == 0:
            scores.append((factor, 0.0))
            continue
        low_net = _net_profit_for(_with_value(project, factor, value * 0.9))
        high_net = _net_profit_for(_with_value(project, factor, value * 1.1))
        score = abs(high_net - low_net) / 2.0
        scores.append((factor, round(score, 2)))
    scores.sort(key=lambda item: item[1], reverse=True)

    suggestions: List[str] = []
    net = float(base["net_profit"])
    payback = float(base["payback_period_months"])
    gross_margin = float(base["gross_profit_margin"])
    predicted = float(base["predicted_daily_orders"])
    break_even = float(base.get("break_even_daily_orders", -1.0))

    if net < 0:
        suggestions.append(
            f"Net profit is negative ({net:,.0f} CNY/month): revenue does not cover costs. "
            "Revisit pricing, cost structure or traffic assumptions before investing."
        )
    else:
        suggestions.append(
            f"Net profit is positive ({net:,.0f} CNY/month): the store is viable under the current assumptions."
        )
    if break_even > 0 and predicted < break_even:
        suggestions.append(
            f"Forecast orders ({predicted:.1f}/day) are below break-even ({break_even:.1f}/day): "
            "improve exposure, conversion or average ticket size."
        )
    elif break_even > 0:
        suggestions.append(
            f"Forecast orders ({predicted:.1f}/day) exceed break-even ({break_even:.1f}/day) "
            f"by {predicted - break_even:.1f} orders/day, giving a safety margin."
        )
    if gross_margin < BENCHMARKS["gross_profit_margin"][0]:
        suggestions.append(
            f"Gross profit margin {gross_margin:.1%} is below the {BENCHMARKS['gross_profit_margin'][0]:.0%} benchmark: "
            "negotiate ingredient purchasing or adjust menu pricing."
        )
    if payback < 0:
        suggestions.append("The investment does not pay back under the current assumptions.")
    elif payback > BENCHMARKS["payback_period_months"][0]:
        suggestions.append(
            f"Payback period {payback:.1f} months exceeds the {BENCHMARKS['payback_period_months'][0]:.0f}-month benchmark: "
            "consider reducing initial investment or fixed costs."
        )
    if project.ingredient_cost_ratio > BENCHMARKS["ingredient_cost_ratio"][0]:
        suggestions.append(
            f"Ingredient cost ratio {project.ingredient_cost_ratio:.0%} is above the "
            f"{BENCHMARKS['ingredient_cost_ratio'][0]:.0%} benchmark: review supplier contracts and portioning."
        )
    if project.packaging_cost_ratio > BENCHMARKS["packaging_cost_ratio"][0]:
        suggestions.append("Packaging cost ratio is above benchmark: consider lower-cost packaging suppliers.")
    if scores and scores[0][1] > 0:
        top_label = FACTOR_LABELS.get(scores[0][0], scores[0][0])
        suggestions.append(
            f"Most sensitive factor is the {top_label}: a 10% change moves net profit by about "
            f"{scores[0][1]:,.0f} CNY/month, so prioritize managing it."
        )
    if project.platform_subsidy_rate > 0.10:
        suggestions.append("Platform subsidy above 10% erodes unit price; keep subsidies targeted.")

    return {
        "suggestions": suggestions,
        "sensitivity_analysis": scores,
    }
