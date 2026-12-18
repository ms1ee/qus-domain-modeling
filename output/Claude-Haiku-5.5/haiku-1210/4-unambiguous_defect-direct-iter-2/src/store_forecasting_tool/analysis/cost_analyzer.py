"""Cost structure, contribution margin, break-even, profit and sensitivity analysis."""

from __future__ import annotations

from dataclasses import replace
from typing import Any, Dict, List, Tuple

from ..core.project_models import Project
from ..core.validators import BENCHMARKS
from .prediction_engine import DEFAULT_SUBSIDY_RATE

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36
PAYBACK_CAP_MONTHS = 999.0       # reported when the store never pays back
BREAK_EVEN_CAP = 99999.0         # reported when break-even is unreachable
MAX_SUGGESTIONS = 5
SENSITIVITY_STEP = 0.10
RENT_SHARE_LIMIT = 0.12
LABOR_SHARE_LIMIT = 0.30
MARKETING_SHARE_LIMIT = 0.05
CHANNEL_FEE_LIMIT = 0.25
CONVERSION_TARGET = 0.20
PAYBACK_TARGET_MONTHS = 24.0


def bulk_purchase_discount(monthly_orders: float) -> float:
    """Tiered ingredient discount for bulk purchasing."""
    if monthly_orders >= 8000:
        return 0.08
    if monthly_orders >= 4000:
        return 0.04
    return 0.0


def delivery_subsidy_per_order(monthly_orders: float) -> float:
    """Platform delivery subsidy per order once a monthly threshold is reached."""
    return 1.5 if monthly_orders >= 6000 else 0.0


def _economics(project: Project, daily_orders: float, unit_price: float) -> Dict[str, Any]:
    """Compute monthly economics for a given daily order volume and unit price."""
    daily_orders = max(float(daily_orders), 0.0)
    unit_price = max(float(unit_price), 0.0)
    monthly_orders = daily_orders * DAYS_PER_MONTH
    discount = bulk_purchase_discount(monthly_orders)
    subsidy_per_order = delivery_subsidy_per_order(monthly_orders)

    ingredient_per_order = unit_price * project.ingredient_cost_ratio * (1.0 - discount)
    packaging_per_order = unit_price * project.packaging_cost_ratio
    commission_per_order = unit_price * project.commission_rate
    platform_per_order = unit_price * project.platform_fee_rate
    variable_per_order = (
        ingredient_per_order
        + packaging_per_order
        + commission_per_order
        + platform_per_order
        - subsidy_per_order
    )
    contribution_per_order = unit_price - variable_per_order
    contribution_margin_ratio = contribution_per_order / unit_price if unit_price > 0 else 0.0

    monthly_revenue = monthly_orders * unit_price
    monthly_gross_profit = monthly_revenue - monthly_orders * (ingredient_per_order + packaging_per_order)
    gross_margin = monthly_gross_profit / monthly_revenue if monthly_revenue > 0 else 0.0

    depreciation = float(project.initial_investment) / DEPRECIATION_MONTHS
    fixed_costs = {
        "rent": float(project.monthly_rent),
        "labor": float(project.monthly_labor_cost),
        "marketing": float(project.monthly_marketing_cost),
        "depreciation": depreciation,
    }
    fixed_total = sum(fixed_costs.values())
    variable_costs = {
        "ingredient": monthly_orders * ingredient_per_order,
        "packaging": monthly_orders * packaging_per_order,
        "commission": monthly_orders * commission_per_order,
        "platform_fee": monthly_orders * platform_per_order,
        "delivery_subsidy": -monthly_orders * subsidy_per_order,
    }

    net_profit = monthly_orders * contribution_per_order - fixed_total
    daily_fixed = fixed_total / DAYS_PER_MONTH
    if contribution_per_order > 0:
        break_even = min(daily_fixed / contribution_per_order, BREAK_EVEN_CAP)
    else:
        break_even = BREAK_EVEN_CAP

    if net_profit > 0:
        if project.initial_investment <= 0:
            payback = 0.0
        else:
            payback = min(project.initial_investment / net_profit, PAYBACK_CAP_MONTHS)
    else:
        payback = PAYBACK_CAP_MONTHS

    return {
        "monthly_orders": monthly_orders,
        "monthly_revenue": monthly_revenue,
        "monthly_gross_profit": monthly_gross_profit,
        "gross_profit_margin": gross_margin,
        "variable_cost_per_order": variable_per_order,
        "contribution_per_order": contribution_per_order,
        "contribution_margin_ratio": contribution_margin_ratio,
        "monthly_fixed_costs": fixed_total,
        "daily_fixed_costs": daily_fixed,
        "break_even_daily_orders": break_even,
        "net_profit": net_profit,
        "payback_period_months": float(payback),
        "cost_breakdown": {
            "fixed": fixed_costs,
            "variable": variable_costs,
        },
    }


def _category_contributions(project: Project, econ: Dict[str, Any]) -> Dict[str, Dict[str, float]]:
    """Unit contribution and contribution pool per category (share-weighted)."""
    positive = {k: v for k, v in project.categories.items() if v > 0}
    total = sum(positive.values())
    if total <= 0:
        return {}
    result: Dict[str, Dict[str, float]] = {}
    for name, ratio in positive.items():
        share = ratio / total
        result[name] = {
            "share": share,
            "unit_contribution": econ["contribution_per_order"],
            "monthly_contribution_pool": econ["monthly_orders"] * share * econ["contribution_per_order"],
        }
    return result


def analyze_costs_and_profits(project: Project, prediction_results: dict) -> dict:
    """Analyse costs, margins, break-even and payback for the predicted volume."""
    daily = float(prediction_results["predicted_daily_orders"])
    default_price = float(project.avg_item_price) * (1.0 - DEFAULT_SUBSIDY_RATE)
    unit_price = float(prediction_results.get("subsidized_unit_price", default_price))
    econ = _economics(project, daily, unit_price)

    margin_of_safety = (daily - econ["break_even_daily_orders"]) / daily if daily > 0 else 0.0

    return {
        "predicted_daily_orders": daily,
        "avg_item_price": unit_price,
        "list_item_price": float(project.avg_item_price),
        "gross_profit_margin": econ["gross_profit_margin"],
        "net_profit": econ["net_profit"],
        "payback_period_months": econ["payback_period_months"],
        "monthly_orders": econ["monthly_orders"],
        "monthly_revenue": econ["monthly_revenue"],
        "monthly_gross_profit": econ["monthly_gross_profit"],
        "variable_cost_per_order": econ["variable_cost_per_order"],
        "contribution_per_order": econ["contribution_per_order"],
        "contribution_margin_ratio": econ["contribution_margin_ratio"],
        "monthly_fixed_costs": econ["monthly_fixed_costs"],
        "daily_fixed_costs": econ["daily_fixed_costs"],
        "break_even_daily_orders": econ["break_even_daily_orders"],
        "margin_of_safety": margin_of_safety,
        "cost_breakdown": econ["cost_breakdown"],
        "category_contributions": _category_contributions(project, econ),
    }


def _scaled(project: Project, field: str) -> Dict[str, float]:
    return {field: float(getattr(project, field)) * (1.0 + SENSITIVITY_STEP)}


def perform_sensitivity_analysis(project: Project, analysis_results: dict) -> dict:
    """Rank factors by their impact on monthly net profit for a +10% change.

    Returns {'suggestions': [...], 'sensitivity_analysis': [(factor, impact), ...]}
    where impact is the change in monthly net profit (currency) and the list is
    sorted by absolute impact, largest first.
    """
    daily = float(analysis_results["predicted_daily_orders"])
    price = float(analysis_results["avg_item_price"])
    base = _economics(project, daily, price)["net_profit"]
    s = 1.0 + SENSITIVITY_STEP

    specs: List[Tuple[str, Dict[str, float], float, float]] = [
        ("daily_orders", {}, s, 1.0),
        ("unit_price", {}, 1.0, s),
        ("ingredient_cost_ratio", _scaled(project, "ingredient_cost_ratio"), 1.0, 1.0),
        ("packaging_cost_ratio", _scaled(project, "packaging_cost_ratio"), 1.0, 1.0),
        ("commission_rate", _scaled(project, "commission_rate"), 1.0, 1.0),
        ("platform_fee_rate", _scaled(project, "platform_fee_rate"), 1.0, 1.0),
        ("monthly_rent", _scaled(project, "monthly_rent"), 1.0, 1.0),
        ("monthly_labor_cost", _scaled(project, "monthly_labor_cost"), 1.0, 1.0),
        ("monthly_marketing_cost", _scaled(project, "monthly_marketing_cost"), 1.0, 1.0),
    ]

    impacts: List[Tuple[str, float]] = []
    for name, changes, daily_mult, price_mult in specs:
        variant = replace(project, **changes) if changes else project
        net_after = _economics(variant, daily * daily_mult, price * price_mult)["net_profit"]
        impacts.append((name, round(net_after - base, 2)))
    impacts.sort(key=lambda item: abs(item[1]), reverse=True)

    suggestions = _build_suggestions(project, analysis_results, impacts)
    return {
        "suggestions": suggestions,
        "sensitivity_analysis": impacts,
    }


def _build_suggestions(
    project: Project, results: dict, impacts: List[Tuple[str, float]]
) -> List[str]:
    """Select the most severe improvement areas (at most MAX_SUGGESTIONS)."""
    issues: List[Tuple[float, str]] = []
    revenue = float(results.get("monthly_revenue", 0.0))

    ingredient_hi = BENCHMARKS["ingredient_cost_ratio"][1]
    if project.ingredient_cost_ratio > ingredient_hi:
        issues.append((
            project.ingredient_cost_ratio / ingredient_hi - 1.0,
            f"Reduce the food cost ratio from {project.ingredient_cost_ratio:.1%} toward "
            f"{ingredient_hi:.0%}: negotiate bulk purchase discounts, tighten portion control and "
            "review high-cost menu items.",
        ))

    packaging_hi = BENCHMARKS["packaging_cost_ratio"][1]
    if project.packaging_cost_ratio > packaging_hi:
        issues.append((
            project.packaging_cost_ratio / packaging_hi - 1.0,
            f"Lower the packaging cost ratio from {project.packaging_cost_ratio:.1%} toward "
            f"{packaging_hi:.0%} by standardising packaging and sourcing in bulk.",
        ))

    channel_fees = project.commission_rate + project.platform_fee_rate
    if channel_fees > CHANNEL_FEE_LIMIT:
        issues.append((
            channel_fees / CHANNEL_FEE_LIMIT - 1.0,
            f"Channel fees total {channel_fees:.1%} of price; renegotiate platform terms and "
            "grow private-domain or direct ordering to cut commissions.",
        ))

    if revenue > 0:
        rent_share = project.monthly_rent / revenue
        if rent_share > RENT_SHARE_LIMIT:
            issues.append((
                rent_share / RENT_SHARE_LIMIT - 1.0,
                f"Rent takes {rent_share:.1%} of revenue (benchmark <= {RENT_SHARE_LIMIT:.0%}); "
                "consider a smaller footprint, rent renegotiation or higher-traffic sites.",
            ))
        labor_share = project.monthly_labor_cost / revenue
        if labor_share > LABOR_SHARE_LIMIT:
            issues.append((
                labor_share / LABOR_SHARE_LIMIT - 1.0,
                f"Labor takes {labor_share:.1%} of revenue (benchmark <= {LABOR_SHARE_LIMIT:.0%}); "
                "improve scheduling against the weekday/weekend demand curve.",
            ))
        marketing_share = project.monthly_marketing_cost / revenue
        if marketing_share > MARKETING_SHARE_LIMIT:
            issues.append((
                marketing_share / MARKETING_SHARE_LIMIT - 1.0,
                f"Promotional spend is {marketing_share:.1%} of revenue (benchmark <= "
                f"{MARKETING_SHARE_LIMIT:.0%}); focus promotions on measurable returns.",
            ))

    if project.conversion_rate < CONVERSION_TARGET:
        issues.append((
            (CONVERSION_TARGET - project.conversion_rate) / CONVERSION_TARGET,
            f"In-store conversion of {project.conversion_rate:.1%} is below {CONVERSION_TARGET:.0%}; "
            "improve storefront appeal, menu clarity and category mix.",
        ))

    payback = float(results.get("payback_period_months", PAYBACK_CAP_MONTHS))
    if payback >= PAYBACK_CAP_MONTHS:
        issues.append((
            2.0,
            "The store does not pay back its investment under current assumptions; "
            "revisit volume, pricing and cost structure before committing capital.",
        ))
    elif payback > PAYBACK_TARGET_MONTHS:
        issues.append((
            payback / PAYBACK_TARGET_MONTHS - 1.0,
            f"Payback of {payback:.1f} months exceeds the {PAYBACK_TARGET_MONTHS:.0f}-month target; "
            "accelerate profit growth or reduce the initial investment.",
        ))

    if float(results.get("net_profit", 0.0)) < 0:
        issues.append((3.0, "The store is loss-making at the forecast volume; prioritise volume and cost recovery."))

    if impacts:
        top_name, top_value = impacts[0]
        issues.append((
            0.5,
            f"The most sensitive driver is {top_name.replace('_', ' ')} (a 10% change moves monthly "
            f"net profit by {top_value:+,.0f}); put monitoring and controls on it.",
        ))

    issues.sort(key=lambda item: item[0], reverse=True)
    suggestions = [text for _, text in issues[:MAX_SUGGESTIONS]]
    if not suggestions:
        suggestions = [
            "No critical issues were detected against industry benchmarks; keep monitoring "
            "order volume and cost ratios monthly."
        ]
    return suggestions
