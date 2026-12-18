"""Cost structure, contribution margin, break-even and sensitivity analysis."""
from __future__ import annotations

import math
from dataclasses import replace

from ..core.project_models import Project, FIELD_ORDER
from ..core.settings import FORECAST_SETTINGS
from .prediction_engine import predict_daily_orders

# (monthly revenue threshold, discount on ingredient cost ratio)
INGREDIENT_BULK_TIERS: tuple[tuple[float, float], ...] = (
    (0.0, 0.0),
    (150000.0, 0.03),
    (300000.0, 0.06),
)
DELIVERY_SUBSIDY_ORDER_THRESHOLD = 150.0   # daily orders needed for delivery subsidy
DELIVERY_SUBSIDY_FEE_REDUCTION = 0.02      # platform fee reduction when threshold reached

# (Project field, readable label) for sensitivity analysis
SENSITIVITY_FACTORS: tuple[tuple[str, str], ...] = (
    ("avg_item_price", "Average item price"),
    ("daily_customers", "Daily customer exposure"),
    ("conversion_rate", "In-store conversion rate"),
    ("ingredient_cost_ratio", "Ingredient cost ratio"),
    ("packaging_cost_ratio", "Packaging cost ratio"),
    ("commission_rate", "Commission rate"),
    ("platform_fee_rate", "Platform fee rate"),
    ("monthly_rent", "Monthly rent"),
    ("monthly_labor_cost", "Monthly labor cost"),
    ("monthly_marketing_cost", "Monthly marketing cost"),
)

SENSITIVITY_STEP = 0.10  # +/-10% perturbation

_GENERIC_SUGGESTIONS = (
    "Use the weekday, weekend and holiday fluctuation curves to schedule staff and stock.",
    "Review the platform subsidy rate against price elasticity to keep the customer price competitive.",
    "Track actual daily orders against break-even every month to trigger early corrective action.",
)


def _tier_discount(revenue: float) -> float:
    discount = 0.0
    for threshold, rate in INGREDIENT_BULK_TIERS:
        if revenue >= threshold:
            discount = rate
    return discount


def _compute_economics(project: Project, prediction: dict) -> dict:
    """Compute monthly economics for a project given its order forecast."""
    days = FORECAST_SETTINGS.days_per_month
    orders = float(prediction["predicted_daily_orders"])
    price = float(prediction["effective_unit_price"])

    monthly_orders = orders * days
    revenue = monthly_orders * price

    # Tiered cost structure
    bulk_discount = _tier_discount(revenue)
    ingredient_ratio = float(project.ingredient_cost_ratio) * (1.0 - bulk_discount)
    packaging_ratio = float(project.packaging_cost_ratio)
    commission_ratio = float(project.commission_rate)
    platform_ratio = float(project.platform_fee_rate)
    delivery_subsidy_applied = orders >= DELIVERY_SUBSIDY_ORDER_THRESHOLD
    if delivery_subsidy_applied:
        platform_ratio = max(0.0, platform_ratio - DELIVERY_SUBSIDY_FEE_REDUCTION)

    # Variable costs (proportional to revenue)
    ingredient_cost = revenue * ingredient_ratio
    packaging_cost = revenue * packaging_ratio
    commission_cost = revenue * commission_ratio
    platform_cost = revenue * platform_ratio
    variable_total = ingredient_cost + packaging_cost + commission_cost + platform_cost
    variable_ratio = ingredient_ratio + packaging_ratio + commission_ratio + platform_ratio
    cm_ratio = 1.0 - variable_ratio

    # Fixed costs (independent of volume)
    depreciation = max(float(project.initial_investment), 0.0) / FORECAST_SETTINGS.depreciation_months
    fixed_breakdown = {
        "rent": float(project.monthly_rent),
        "labor": float(project.monthly_labor_cost),
        "marketing": float(project.monthly_marketing_cost),
        "equipment_depreciation": depreciation,
    }
    fixed_total = sum(fixed_breakdown.values())

    variable_breakdown = {
        "ingredients": ingredient_cost,
        "packaging": packaging_cost,
        "commission": commission_cost,
        "platform_fee": platform_cost,
    }

    contribution = revenue - variable_total
    net_profit = contribution - fixed_total
    gross_profit = revenue - ingredient_cost - packaging_cost
    gross_margin = gross_profit / revenue if revenue > 0 else 0.0

    investment = float(project.initial_investment)
    if investment <= 0:
        payback = 0.0
    elif net_profit > 0:
        payback = investment / net_profit
    else:
        payback = math.inf

    unit_contribution = price * cm_ratio
    if unit_contribution > 0:
        break_even_daily = fixed_total / (unit_contribution * days)
    else:
        break_even_daily = math.inf

    total_share = sum(float(v) for v in project.categories.values() if float(v) > 0)
    category_unit_contribution: dict[str, float] = {}
    if total_share > 0:
        for name, share in project.categories.items():
            share = float(share)
            if share > 0:
                category_unit_contribution[name] = unit_contribution * (share / total_share)

    return {
        "predicted_daily_orders": orders,
        "avg_item_price": price,
        "monthly_revenue": revenue,
        "monthly_fixed_costs": fixed_total,
        "monthly_variable_costs": variable_total,
        "variable_cost_ratio": variable_ratio,
        "contribution_margin_ratio": cm_ratio,
        "unit_contribution": unit_contribution,
        "category_unit_contribution": category_unit_contribution,
        "gross_profit_margin": gross_margin,
        "net_profit": net_profit,
        "payback_period_months": payback,
        "break_even_daily_orders": break_even_daily,
        "ingredient_bulk_discount": bulk_discount,
        "delivery_subsidy_applied": delivery_subsidy_applied,
        "monthly_cost_breakdown": {
            **{f"fixed_{k}": v for k, v in fixed_breakdown.items()},
            **{f"variable_{k}": v for k, v in variable_breakdown.items()},
        },
    }


def analyze_costs_and_profits(project: Project, prediction_results: dict) -> dict:
    """Analyse costs, margins, net profit and payback for a project.

    Args:
        project: the project to analyse.
        prediction_results: output of predict_daily_orders(project).

    Returns:
        dict with the required keys "predicted_daily_orders", "avg_item_price"
        (customer unit price after subsidy), "gross_profit_margin", "net_profit"
        and "payback_period_months" plus further economic detail. No value is None;
        a store that never pays back reports payback as math.inf.
    """
    if prediction_results is None or "effective_unit_price" not in prediction_results:
        prediction_results = predict_daily_orders(project)
    econ = _compute_economics(project, prediction_results)
    econ["fixed_cost_items"] = sorted(
        k.replace("fixed_", "") for k in econ["monthly_cost_breakdown"] if k.startswith("fixed_")
    )
    return econ


def _net_profit_for(project: Project) -> float:
    prediction = predict_daily_orders(project)
    return float(_compute_economics(project, prediction)["net_profit"])


def perform_sensitivity_analysis(project: Project, analysis_results: dict) -> dict:
    """Rank the impact of each parameter on monthly net profit.

    Each factor is moved -10% and +10% and the absolute half-range change in
    monthly net profit is recorded as its impact (CNY per month).

    Returns:
        {
          "sensitivity_analysis": [(factor label, impact), ...] sorted by impact desc,
          "suggestions": [3-5 actionable improvement suggestions],
        }
    """
    impacts: list[tuple[str, float]] = []
    for field_name, label in SENSITIVITY_FACTORS:
        base = float(getattr(project, field_name))
        if base == 0:
            impacts.append((label, 0.0))
            continue
        low_project = replace(project, **{field_name: base * (1.0 - SENSITIVITY_STEP)})
        high_project = replace(project, **{field_name: base * (1.0 + SENSITIVITY_STEP)})
        impact = abs(_net_profit_for(high_project) - _net_profit_for(low_project)) / 2.0
        impacts.append((label, float(impact)))
    impacts.sort(key=lambda item: item[1], reverse=True)

    suggestions = _build_suggestions(project, analysis_results or {}, impacts)
    return {"sensitivity_analysis": impacts, "suggestions": suggestions}


def _build_suggestions(project: Project, analysis: dict, impacts: list[tuple[str, float]]) -> list[str]:
    suggestions: list[str] = []
    revenue = float(analysis.get("monthly_revenue", 0.0))
    net = float(analysis.get("net_profit", 0.0))
    payback = float(analysis.get("payback_period_months", math.inf))
    break_even = float(analysis.get("break_even_daily_orders", math.inf))
    orders = float(analysis.get("predicted_daily_orders", 0.0))

    if net < 0:
        if math.isfinite(break_even):
            suggestions.append(
                f"Net profit is negative; raise daily orders from {orders:.1f} to above the "
                f"break-even level of {break_even:.1f} orders/day or reduce fixed costs."
            )
        else:
            suggestions.append(
                "Contribution margin is not positive; revisit pricing, ingredient cost and "
                "commission structure first."
            )

    if revenue > 0:
        labor_ratio = float(project.monthly_labor_cost) / revenue
        rent_ratio = float(project.monthly_rent) / revenue
        if labor_ratio > 0.30:
            suggestions.append(
                f"Labor cost is {labor_ratio * 100:.1f}% of revenue (benchmark below 30%); "
                "optimise shift scheduling around peak hours."
            )
        if rent_ratio > 0.15:
            suggestions.append(
                f"Rent is {rent_ratio * 100:.1f}% of revenue (benchmark below 15%); "
                "negotiate rent or pursue higher-traffic sites."
            )

    if float(project.ingredient_cost_ratio) > 0.35:
        suggestions.append(
            f"Ingredient cost ratio is {project.ingredient_cost_ratio * 100:.1f}% (above 35%); "
            "negotiate bulk purchasing and engineer the menu for better food margins."
        )

    channel_ratio = float(project.commission_rate) + float(project.platform_fee_rate)
    if channel_ratio > 0.22:
        suggestions.append(
            f"Commission and platform fees take {channel_ratio * 100:.1f}% of revenue; shift part "
            "of demand to in-store and private-domain channels."
        )

    if math.isfinite(payback) and payback > 24:
        suggestions.append(
            f"Payback of {payback:.1f} months exceeds 24 months; consider a lower initial investment "
            "or a higher-volume location."
        )

    if float(project.conversion_rate) < 0.25:
        suggestions.append(
            f"In-store conversion of {project.conversion_rate * 100:.1f}% is below 25%; improve "
            "category balance and menu presentation."
        )

    if impacts:
        suggestions.append(
            f"'{impacts[0][0]}' has the largest effect on net profit; monitor and manage it closely."
        )

    for extra in _GENERIC_SUGGESTIONS:
        if len(suggestions) >= 3:
            break
        if extra not in suggestions:
            suggestions.append(extra)

    return suggestions[:5]
