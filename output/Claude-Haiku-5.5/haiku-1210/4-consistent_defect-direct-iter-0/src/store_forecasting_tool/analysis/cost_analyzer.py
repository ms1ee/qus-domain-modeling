"""Cost structure, contribution margin, break-even, payback and sensitivity analysis."""

from __future__ import annotations

import dataclasses
from typing import Any, Dict, List, Sequence, Tuple

from ..core.project_models import KEY_FACTOR_ORDER, Project
from .prediction_engine import predict_daily_orders

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36
NEVER_PAYBACK_MONTHS = 999.0
UNREACHABLE_BREAK_EVEN = 999999.0
SENSITIVITY_STEP = 0.10
TOP_FACTOR_COUNT = 5
MIN_SUGGESTIONS = 3
MAX_SUGGESTIONS = 5

INGREDIENT_TIERS = (
    (300000.0, 0.92, "Bulk purchase tier: ingredient cost x0.92 (monthly revenue >= 300000)"),
    (150000.0, 0.96, "Bulk purchase tier: ingredient cost x0.96 (monthly revenue >= 150000)"),
)
DELIVERY_SUBSIDY_ORDER_THRESHOLD = 150.0
DELIVERY_SUBSIDY_FEE_REDUCTION = 0.02

BENCHMARK_GROSS_MARGIN = 0.60
BENCHMARK_INGREDIENT_RATIO = 0.35
BENCHMARK_RENT_RATIO = 0.12
BENCHMARK_LABOR_RATIO = 0.25
BENCHMARK_CHANNEL_RATIO = 0.25
BENCHMARK_PAYBACK_MONTHS = 24.0

GENERIC_SUGGESTIONS = (
    "Track weekly order fluctuation and align staffing with the weekday, weekend and holiday curves.",
    "Review the category mix regularly and keep no single category dominating order volume.",
    "Monitor in-store conversion monthly and test promotions that lift conversion without eroding margin.",
    "Use the sensitivity ranking to focus cost negotiations on the highest-impact parameters.",
)


def _compute_financials(project: Project, prediction: Dict[str, Any]) -> Dict[str, Any]:
    """Core monthly financial model shared by analysis and sensitivity runs."""
    orders = float(prediction["predicted_daily_orders"])
    price = float(prediction["effective_unit_price"])
    applied: List[str] = []

    monthly_revenue = orders * price * DAYS_PER_MONTH

    ingredient_ratio = float(project.ingredient_cost_ratio)
    for threshold, multiplier, label in INGREDIENT_TIERS:
        if monthly_revenue >= threshold:
            ingredient_ratio *= multiplier
            applied.append(label)
            break

    platform_fee_ratio = float(project.platform_fee_rate)
    if orders >= DELIVERY_SUBSIDY_ORDER_THRESHOLD:
        platform_fee_ratio = max(0.0, platform_fee_ratio - DELIVERY_SUBSIDY_FEE_REDUCTION)
        applied.append(
            f"Delivery subsidy tier: platform fee reduced by "
            f"{DELIVERY_SUBSIDY_FEE_REDUCTION:.0%} (orders >= {DELIVERY_SUBSIDY_ORDER_THRESHOLD:.0f}/day)"
        )

    packaging_ratio = float(project.packaging_cost_ratio)
    commission_ratio = float(project.commission_rate)
    variable_ratio = ingredient_ratio + packaging_ratio + commission_ratio + platform_fee_ratio
    contribution_margin_ratio = 1.0 - variable_ratio
    contribution_per_order = price * contribution_margin_ratio

    monthly_ingredients = monthly_revenue * ingredient_ratio
    monthly_packaging = monthly_revenue * packaging_ratio
    monthly_commission = monthly_revenue * commission_ratio
    monthly_platform_fee = monthly_revenue * platform_fee_ratio
    monthly_variable = (
        monthly_ingredients + monthly_packaging + monthly_commission + monthly_platform_fee
    )

    monthly_rent = float(project.monthly_rent)
    monthly_labor = float(project.monthly_labor_cost)
    monthly_marketing = float(project.monthly_marketing_cost)
    monthly_depreciation = float(project.initial_investment) / DEPRECIATION_MONTHS
    monthly_fixed = monthly_rent + monthly_labor + monthly_marketing + monthly_depreciation

    monthly_contribution = monthly_revenue - monthly_variable
    net_profit = monthly_contribution - monthly_fixed
    gross_profit = monthly_revenue - monthly_ingredients - monthly_packaging
    gross_margin = gross_profit / monthly_revenue if monthly_revenue > 0 else 0.0

    if contribution_per_order > 0:
        break_even_daily = min(
            monthly_fixed / (DAYS_PER_MONTH * contribution_per_order), UNREACHABLE_BREAK_EVEN
        )
    else:
        break_even_daily = UNREACHABLE_BREAK_EVEN

    if contribution_margin_ratio > 0:
        break_even_revenue = min(monthly_fixed / contribution_margin_ratio, UNREACHABLE_BREAK_EVEN)
    else:
        break_even_revenue = UNREACHABLE_BREAK_EVEN

    initial = float(project.initial_investment)
    if initial <= 0:
        payback = 0.0
    elif net_profit > 0:
        payback = min(initial / net_profit, NEVER_PAYBACK_MONTHS)
    else:
        payback = NEVER_PAYBACK_MONTHS

    return {
        "orders": orders,
        "price": price,
        "applied": applied,
        "monthly_revenue": monthly_revenue,
        "ingredient_ratio": ingredient_ratio,
        "platform_fee_ratio": platform_fee_ratio,
        "variable_ratio": variable_ratio,
        "contribution_per_order": contribution_per_order,
        "contribution_margin_ratio": contribution_margin_ratio,
        "monthly_variable": monthly_variable,
        "monthly_fixed": monthly_fixed,
        "monthly_contribution": monthly_contribution,
        "net_profit": net_profit,
        "gross_margin": gross_margin,
        "break_even_daily": break_even_daily,
        "break_even_revenue": break_even_revenue,
        "payback": payback,
        "variable_costs": {
            "ingredients": monthly_ingredients,
            "packaging": monthly_packaging,
            "commission": monthly_commission,
            "platform_fee": monthly_platform_fee,
        },
        "fixed_costs": {
            "rent": monthly_rent,
            "labor": monthly_labor,
            "marketing": monthly_marketing,
            "equipment_depreciation": monthly_depreciation,
        },
    }


def analyze_costs_and_profits(project: Project, prediction_results: dict) -> dict:
    """Analyse cost structure, margins, break-even and payback for a project.

    ``avg_item_price`` in the result is the realised customer unit price after
    the platform subsidy; ``list_item_price`` is the original menu price.
    Payback is capped at 999 months when the store never pays back.
    """
    fin = _compute_financials(project, prediction_results)

    category_contribution: Dict[str, Dict[str, float]] = {}
    for cat_name, ratio in project.categories.items():
        cat_orders = fin["orders"] * ratio
        category_contribution[cat_name] = {
            "share": round(ratio, 4),
            "daily_orders": round(cat_orders, 2),
            "unit_contribution": round(fin["contribution_per_order"], 2),
            "monthly_contribution": round(
                cat_orders * DAYS_PER_MONTH * fin["contribution_per_order"], 2
            ),
        }

    return {
        "predicted_daily_orders": round(fin["orders"], 2),
        "avg_item_price": round(fin["price"], 2),
        "list_item_price": round(project.avg_item_price, 2),
        "gross_profit_margin": round(fin["gross_margin"], 4),
        "net_profit": round(fin["net_profit"], 2),
        "payback_period_months": round(fin["payback"], 2),
        "monthly_revenue": round(fin["monthly_revenue"], 2),
        "monthly_variable_costs": round(fin["monthly_variable"], 2),
        "monthly_fixed_costs": round(fin["monthly_fixed"], 2),
        "monthly_contribution": round(fin["monthly_contribution"], 2),
        "contribution_per_order": round(fin["contribution_per_order"], 2),
        "contribution_margin_ratio": round(fin["contribution_margin_ratio"], 4),
        "break_even_daily_orders": round(fin["break_even_daily"], 2),
        "break_even_monthly_revenue": round(fin["break_even_revenue"], 2),
        "variable_costs": {k: round(v, 2) for k, v in fin["variable_costs"].items()},
        "fixed_costs": {k: round(v, 2) for k, v in fin["fixed_costs"].items()},
        "category_contribution": category_contribution,
        "applied_tiers": list(fin["applied"]),
        "fluctuation_curves": prediction_results["fluctuation_curves"],
        "subsidy_rate": project.subsidy_rate,
        "price_elasticity": project.price_elasticity,
        "category_influence_factor": project.category_influence_factor,
    }


def _net_profit_for(project: Project, factor: str, value: float) -> float:
    modified = dataclasses.replace(project, **{factor: value})
    prediction = predict_daily_orders(modified)
    return _compute_financials(modified, prediction)["net_profit"]


def select_key_factors(
    sensitivity_pairs: Sequence[Tuple[str, float]], count: int = TOP_FACTOR_COUNT
) -> List[str]:
    """Pick the top-impact factors, then list them in the fixed parameter entry order."""
    ranked = sorted(sensitivity_pairs, key=lambda pair: pair[1], reverse=True)
    top = {name for name, _ in ranked[:count]}
    return [factor for factor in KEY_FACTOR_ORDER if factor in top]


def _build_suggestions(
    project: Project, analysis: Dict[str, Any], ranked: Sequence[Tuple[str, float]]
) -> List[str]:
    candidates: List[str] = []
    revenue = float(analysis["monthly_revenue"])
    gross_margin = float(analysis["gross_profit_margin"])

    if revenue > 0:
        if gross_margin < BENCHMARK_GROSS_MARGIN:
            candidates.append(
                f"Gross profit margin is {gross_margin:.1%}, below the {BENCHMARK_GROSS_MARGIN:.0%} "
                "benchmark: renegotiate ingredient and packaging suppliers and tighten portion control."
            )
        if project.ingredient_cost_ratio > BENCHMARK_INGREDIENT_RATIO:
            candidates.append(
                f"Ingredient cost ratio is {project.ingredient_cost_ratio:.1%} (benchmark <= "
                f"{BENCHMARK_INGREDIENT_RATIO:.0%}): use bulk purchasing tiers and reduce food waste."
            )
        rent_ratio = project.monthly_rent / revenue
        if rent_ratio > BENCHMARK_RENT_RATIO:
            candidates.append(
                f"Rent is {rent_ratio:.1%} of revenue (benchmark <= {BENCHMARK_RENT_RATIO:.0%}): "
                "seek a rent reduction or evaluate a lower-cost location."
            )
        labor_ratio = project.monthly_labor_cost / revenue
        if labor_ratio > BENCHMARK_LABOR_RATIO:
            candidates.append(
                f"Labor cost is {labor_ratio:.1%} of revenue (benchmark <= {BENCHMARK_LABOR_RATIO:.0%}): "
                "optimise shift scheduling against the order fluctuation curves."
            )
        channel_ratio = project.commission_rate + project.platform_fee_rate
        if channel_ratio > BENCHMARK_CHANNEL_RATIO:
            candidates.append(
                f"Platform commission and fees total {channel_ratio:.1%} of revenue: grow private "
                "traffic and negotiate commission tiers with the platform."
            )

    orders = float(analysis["predicted_daily_orders"])
    break_even = float(analysis["break_even_daily_orders"])
    if break_even < UNREACHABLE_BREAK_EVEN and orders < break_even:
        candidates.append(
            f"Predicted {orders:.1f} orders/day is below the break-even of {break_even:.1f}: "
            "raise exposure or in-store conversion through local marketing and product mix."
        )

    payback = float(analysis["payback_period_months"])
    if payback > BENCHMARK_PAYBACK_MONTHS:
        if payback >= NEVER_PAYBACK_MONTHS:
            candidates.append(
                "The store does not pay back its investment under current assumptions: "
                "reduce fixed costs or raise order volume before committing capital."
            )
        else:
            candidates.append(
                f"Payback period is {payback:.1f} months (benchmark <= {BENCHMARK_PAYBACK_MONTHS:.0f}): "
                "consider lower initial investment or stronger early-stage volume."
            )

    curves = analysis.get("fluctuation_curves", {})
    weekday = float(curves.get("weekday", 0.0))
    weekend = float(curves.get("weekend", 0.0))
    if weekday > 0 and weekend / weekday > 1.15:
        candidates.append(
            f"Weekend orders run {weekend / weekday - 1:.0%} above weekdays: shift labor hours and "
            "stock toward weekends and holidays."
        )

    if project.categories:
        total = sum(project.categories.values())
        if total > 0:
            top_name, top_share = max(project.categories.items(), key=lambda kv: kv[1])
            if top_share / total > 0.5:
                candidates.append(
                    f"Category '{top_name}' supplies {top_share / total:.0%} of demand: "
                    "diversify the category mix to reduce concentration risk."
                )

    if ranked:
        top_factor, top_impact = ranked[0]
        candidates.append(
            f"'{top_factor}' has the largest effect on monthly net profit (spread {top_impact:,.2f}); "
            "prioritise it in supplier talks and monitoring."
        )

    for generic in GENERIC_SUGGESTIONS:
        if len(candidates) >= MIN_SUGGESTIONS:
            break
        if generic not in candidates:
            candidates.append(generic)

    return candidates[:MAX_SUGGESTIONS]


def perform_sensitivity_analysis(project: Project, analysis_results: dict) -> dict:
    """Vary each key parameter by +/-10% and rank them by impact on monthly net profit.

    Returns:
        suggestions:          3-5 data-driven improvement suggestions
        sensitivity_analysis: (factor, impact) pairs sorted by impact, largest first
        key_factors:          top-impact factors listed in the fixed parameter entry order
    """
    impacts: List[Tuple[str, float]] = []
    for factor in KEY_FACTOR_ORDER:
        base_value = float(getattr(project, factor))
        if base_value != 0.0:
            low_value = base_value * (1.0 - SENSITIVITY_STEP)
            high_value = base_value * (1.0 + SENSITIVITY_STEP)
        else:
            low_value = 0.0
            high_value = SENSITIVITY_STEP
        low_net = _net_profit_for(project, factor, low_value)
        high_net = _net_profit_for(project, factor, high_value)
        impacts.append((factor, round(abs(high_net - low_net), 2)))

    ranked = sorted(impacts, key=lambda pair: pair[1], reverse=True)
    suggestions = _build_suggestions(project, analysis_results, ranked)

    return {
        "suggestions": suggestions,
        "sensitivity_analysis": ranked,
        "key_factors": select_key_factors(ranked),
    }
