"""Cost structure, contribution margin, break-even, payback and sensitivity analysis."""

from __future__ import annotations

import math
from dataclasses import replace

from ..core.project_models import Project
from .prediction_engine import predict_daily_orders

OPERATING_DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36
# (monthly order threshold, ingredient discount) — bulk purchasing tiers.
INGREDIENT_DISCOUNT_TIERS = ((6000.0, 0.05), (3000.0, 0.02))
# (monthly order threshold, platform delivery subsidy income per order).
DELIVERY_SUBSIDY_TIERS = ((4500.0, 1.5), (2000.0, 0.5))

GROSS_MARGIN_BENCHMARK = 55.0  # percent
FOOD_COST_LIMIT = 0.38
CONVERSION_FLOOR = 0.15
LABOR_RATIO_LIMIT = 0.25
RENT_RATIO_LIMIT = 0.12
MARKETING_RATIO_LIMIT = 0.08
PLATFORM_RATIO_LIMIT = 0.20
SENSITIVITY_STEP = 0.10

SENSITIVITY_FACTORS = (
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

COST_CLASSIFICATION = {
    "fixed": ("rent", "labor", "marketing", "depreciation"),
    "variable": ("ingredient", "packaging", "commission", "platform_fee"),
    "income": ("delivery_subsidy_income",),
}

_REQUIRED_ANALYSIS_KEYS = (
    "gross_profit_margin",
    "net_profit",
    "monthly_revenue",
    "break_even_daily_orders",
    "predicted_daily_orders",
)


def _tier_value(monthly_orders: float, tiers: tuple[tuple[float, float], ...]) -> float:
    for threshold, value in tiers:
        if monthly_orders >= threshold:
            return value
    return 0.0


def compute_monthly_economics(project: Project, daily_orders: float, unit_price: float) -> dict:
    """Compute monthly economics for a given daily order volume and unit price."""
    price = float(unit_price)
    monthly_orders = max(0.0, float(daily_orders)) * OPERATING_DAYS_PER_MONTH

    discount = _tier_value(monthly_orders, INGREDIENT_DISCOUNT_TIERS)
    subsidy_per_order = _tier_value(monthly_orders, DELIVERY_SUBSIDY_TIERS)

    ingredient_rate = float(project.ingredient_cost_ratio) * (1.0 - discount)
    packaging_rate = float(project.packaging_cost_ratio)
    commission_rate = float(project.commission_rate)
    platform_rate = float(project.platform_fee_rate)

    ingredient_per_order = price * ingredient_rate
    packaging_per_order = price * packaging_rate
    commission_per_order = price * commission_rate
    platform_per_order = price * platform_rate

    variable_per_order = (
        ingredient_per_order
        + packaging_per_order
        + commission_per_order
        + platform_per_order
        - subsidy_per_order
    )
    contribution_per_order = price - variable_per_order

    depreciation = float(project.initial_investment) / DEPRECIATION_MONTHS
    rent = float(project.monthly_rent)
    labor = float(project.monthly_labor_cost)
    marketing = float(project.monthly_marketing_cost)
    fixed_total = rent + labor + marketing + depreciation

    revenue = monthly_orders * price
    gross_profit = (
        revenue
        - monthly_orders * (ingredient_per_order + packaging_per_order)
        + monthly_orders * subsidy_per_order
    )
    gross_margin = gross_profit / revenue * 100.0 if revenue > 0 else 0.0
    net_profit = monthly_orders * contribution_per_order - fixed_total

    if contribution_per_order > 0:
        break_even_monthly = fixed_total / contribution_per_order
        break_even_daily = break_even_monthly / OPERATING_DAYS_PER_MONTH
    else:
        break_even_monthly = float("inf")
        break_even_daily = float("inf")

    cost_breakdown = {
        "ingredient": monthly_orders * ingredient_per_order,
        "packaging": monthly_orders * packaging_per_order,
        "commission": monthly_orders * commission_per_order,
        "platform_fee": monthly_orders * platform_per_order,
        "delivery_subsidy_income": monthly_orders * subsidy_per_order,
        "rent": rent,
        "labor": labor,
        "marketing": marketing,
        "depreciation": depreciation,
    }

    tier_notes: list[str] = []
    if discount > 0:
        tier_notes.append(f"Bulk ingredient discount of {discount:.0%} applied at current volume.")
    if subsidy_per_order > 0:
        tier_notes.append(
            f"Delivery subsidy of {subsidy_per_order:.2f} per order applied at current volume."
        )
    if not tier_notes:
        tier_notes.append("No volume tier reached; standard cost rates apply.")

    return {
        "monthly_orders": monthly_orders,
        "monthly_revenue": revenue,
        "monthly_gross_profit": gross_profit,
        "gross_profit_margin": gross_margin,
        "net_profit": net_profit,
        "depreciation_monthly": depreciation,
        "fixed_costs_monthly": fixed_total,
        "variable_cost_per_order": variable_per_order,
        "contribution_per_order": contribution_per_order,
        "break_even_monthly_orders": break_even_monthly,
        "break_even_daily_orders": break_even_daily,
        "cost_breakdown": cost_breakdown,
        "cost_classification": {k: list(v) for k, v in COST_CLASSIFICATION.items()},
        "tier_notes": tier_notes,
    }


def analyze_costs_and_profits(project: Project, prediction_results: dict) -> dict:
    """Analyse costs and profits for the predicted order volume.

    All returned numeric values are finite floats except break-even and payback
    values, which are ``float('inf')`` when the store never breaks even or pays back.
    """
    daily_orders = float(prediction_results["predicted_daily_orders"])
    unit_price = float(prediction_results.get("customer_unit_price", project.avg_item_price))

    econ = compute_monthly_economics(project, daily_orders, unit_price)

    cash_flow_monthly = econ["net_profit"] + econ["depreciation_monthly"]
    investment = float(project.initial_investment)
    if investment <= 0:
        payback = 0.0
    elif cash_flow_monthly > 0:
        payback = investment / cash_flow_monthly
    else:
        payback = float("inf")

    shares = project.normalized_categories()
    category_contribution = {
        name: econ["monthly_orders"] * econ["contribution_per_order"] * share
        for name, share in shares.items()
    }

    return {
        "predicted_daily_orders": daily_orders,
        "avg_item_price": unit_price,
        "gross_profit_margin": float(econ["gross_profit_margin"]),
        "net_profit": float(econ["net_profit"]),
        "payback_period_months": float(payback),
        "monthly_orders": float(econ["monthly_orders"]),
        "monthly_revenue": float(econ["monthly_revenue"]),
        "monthly_gross_profit": float(econ["monthly_gross_profit"]),
        "fixed_costs_monthly": float(econ["fixed_costs_monthly"]),
        "depreciation_monthly": float(econ["depreciation_monthly"]),
        "variable_cost_per_order": float(econ["variable_cost_per_order"]),
        "contribution_per_order": float(econ["contribution_per_order"]),
        "break_even_monthly_orders": float(econ["break_even_monthly_orders"]),
        "break_even_daily_orders": float(econ["break_even_daily_orders"]),
        "cost_breakdown": {k: float(v) for k, v in econ["cost_breakdown"].items()},
        "cost_classification": econ["cost_classification"],
        "category_contribution": {k: float(v) for k, v in category_contribution.items()},
        "tier_notes": list(econ["tier_notes"]),
    }


def _net_profit_for(project: Project) -> float:
    prediction = predict_daily_orders(project)
    return float(analyze_costs_and_profits(project, prediction)["net_profit"])


def _build_suggestions(project: Project, analysis: dict, impacts: list[tuple[str, float]]) -> list[str]:
    """Rank data-driven improvement areas and return a sensible number of them."""
    candidates: list[tuple[float, str]] = []
    revenue = float(analysis.get("monthly_revenue", 0.0))
    gross_margin = float(analysis.get("gross_profit_margin", 0.0))
    predicted = float(analysis.get("predicted_daily_orders", 0.0))
    breakeven = float(analysis.get("break_even_daily_orders", float("inf")))
    net_profit = float(analysis.get("net_profit", 0.0))

    if gross_margin < GROSS_MARGIN_BENCHMARK:
        candidates.append((
            GROSS_MARGIN_BENCHMARK - gross_margin,
            f"Gross margin {gross_margin:.1f}% is below the {GROSS_MARGIN_BENCHMARK:.0f}% benchmark: "
            "tighten ingredient portioning and packaging spend, or revisit menu pricing.",
        ))

    food_ratio = float(project.ingredient_cost_ratio)
    if food_ratio > FOOD_COST_LIMIT:
        candidates.append((
            (food_ratio - FOOD_COST_LIMIT) * 100.0,
            f"Ingredient cost ratio {food_ratio:.0%} exceeds {FOOD_COST_LIMIT:.0%}: "
            "negotiate bulk purchasing and reduce recipe waste.",
        ))

    if revenue > 0:
        labor_ratio = float(project.monthly_labor_cost) / revenue
        if labor_ratio > LABOR_RATIO_LIMIT:
            candidates.append((
                (labor_ratio - LABOR_RATIO_LIMIT) * 100.0,
                f"Labor cost is {labor_ratio:.0%} of revenue (limit {LABOR_RATIO_LIMIT:.0%}): "
                "optimise shift scheduling and peak-hour staffing.",
            ))
        rent_ratio = float(project.monthly_rent) / revenue
        if rent_ratio > RENT_RATIO_LIMIT:
            candidates.append((
                (rent_ratio - RENT_RATIO_LIMIT) * 100.0,
                f"Rent is {rent_ratio:.0%} of revenue (limit {RENT_RATIO_LIMIT:.0%}): "
                "renegotiate the lease or relocate to a higher-traffic site.",
            ))
        marketing_ratio = float(project.monthly_marketing_cost) / revenue
        if marketing_ratio > MARKETING_RATIO_LIMIT:
            candidates.append((
                (marketing_ratio - MARKETING_RATIO_LIMIT) * 100.0,
                f"Marketing spend is {marketing_ratio:.0%} of revenue (limit {MARKETING_RATIO_LIMIT:.0%}): "
                "shift promotions toward higher-return channels.",
            ))
        platform_ratio = float(project.commission_rate) + float(project.platform_fee_rate)
        if platform_ratio > PLATFORM_RATIO_LIMIT:
            candidates.append((
                (platform_ratio - PLATFORM_RATIO_LIMIT) * 100.0,
                f"Platform commission and fees total {platform_ratio:.0%}: "
                "grow direct ordering channels to reduce platform dependence.",
            ))

    conversion = float(project.conversion_rate)
    if conversion < CONVERSION_FLOOR:
        candidates.append((
            (CONVERSION_FLOOR - conversion) * 100.0,
            f"Conversion rate {conversion:.0%} is below {CONVERSION_FLOOR:.0%}: "
            "improve storefront listing, photos and reviews.",
        ))

    if math.isfinite(breakeven):
        if predicted < breakeven:
            gap = (breakeven - predicted) / breakeven * 100.0
            candidates.append((
                gap,
                f"Predicted orders ({predicted:.0f}/day) are {gap:.0f}% below break-even "
                f"({breakeven:.0f}/day): focus on raising order volume.",
            ))
    else:
        candidates.append((
            100.0,
            "Contribution per order is non-positive: revise pricing or variable cost ratios.",
        ))

    if impacts:
        top_name, top_value = impacts[0]
        if abs(top_value) > 0:
            candidates.append((
                abs(top_value) / 10.0,
                f"Net profit is most sensitive to {top_name} ({top_value:+.1f}% per 10% change): "
                "monitor and control this driver closely.",
            ))

    if not candidates:
        return [
            "All key indicators are within benchmark ranges; maintain the current operating strategy and review monthly."
        ]

    candidates.sort(key=lambda item: item[0], reverse=True)
    limit = 5 if net_profit < 0 else 3
    return [text for _, text in candidates[:limit]]


def perform_sensitivity_analysis(project: Project, analysis_results: dict) -> dict:
    """Rank how net profit responds to a +10% change in each key factor, and build suggestions.

    Returns ``{"suggestions": [...], "sensitivity_analysis": [(factor, impact_percent), ...]}``
    where the impact is the percentage change in monthly net profit (relative to
    the base case, or to 1.0 currency unit when the base is near zero), sorted by
    absolute magnitude.
    """
    base_prediction = predict_daily_orders(project)
    base_analysis = analyze_costs_and_profits(project, base_prediction)
    if analysis_results and all(k in analysis_results for k in _REQUIRED_ANALYSIS_KEYS):
        analysis = dict(analysis_results)
    else:
        analysis = base_analysis
    base_net = float(base_analysis["net_profit"])
    denominator = max(abs(base_net), 1.0)

    impacts: list[tuple[str, float]] = []
    for factor in SENSITIVITY_FACTORS:
        original = float(getattr(project, factor))
        variant = replace(project, **{factor: original * (1.0 + SENSITIVITY_STEP)})
        net_up = _net_profit_for(variant)
        impact = (net_up - base_net) / denominator * 100.0
        impacts.append((factor, round(impact, 2)))
    impacts.sort(key=lambda item: abs(item[1]), reverse=True)

    suggestions = _build_suggestions(project, analysis, impacts)
    return {
        "suggestions": suggestions,
        "sensitivity_analysis": impacts,
    }
