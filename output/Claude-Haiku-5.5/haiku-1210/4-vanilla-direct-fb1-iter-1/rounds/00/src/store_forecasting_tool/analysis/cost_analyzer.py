"""Cost structure, contribution margin, break-even, profitability and sensitivity analysis."""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, Dict, List, Tuple

if TYPE_CHECKING:
    from ..core.project_models import Project

OPERATING_DAYS_PER_MONTH = 30
EQUIPMENT_SHARE_OF_INVESTMENT = 0.40
DEPRECIATION_MONTHS = 60
# Tiered cost structures: (threshold, rate); ordered from highest threshold down.
INGREDIENT_BULK_TIERS: Tuple[Tuple[float, float], ...] = ((9000.0, 0.10), (6000.0, 0.05))
DELIVERY_SUBSIDY_TIERS: Tuple[Tuple[float, float], ...] = ((300.0, 0.20), (150.0, 0.10))
SENSITIVITY_SHIFT = 0.10
PAYBACK_TARGET_MONTHS = 36.0
INF = float("inf")


def _tier_rate(value: float, tiers: Tuple[Tuple[float, float], ...]) -> float:
    for threshold, rate in tiers:
        if value >= threshold:
            return rate
    return 0.0


def _base_parameters(project: "Project", orders: float, price: float) -> Dict[str, float]:
    return {
        "orders": float(orders),
        "price": float(price),
        "ingredient_ratio": float(project.ingredient_cost_ratio),
        "packaging_ratio": float(project.packaging_cost_ratio),
        "commission_rate": float(project.commission_rate),
        "platform_fee_rate": float(project.platform_fee_rate),
        "rent": float(project.monthly_rent),
        "labor": float(project.monthly_labor_cost),
        "marketing": float(project.monthly_marketing_cost),
        "investment": float(project.initial_investment),
    }


def _evaluate(p: Dict[str, float]) -> Dict[str, object]:
    """Monetary model: revenue, variable and fixed costs, profit, payback and break-even."""
    daily = max(float(p["orders"]), 0.0)
    price = max(float(p["price"]), 0.0)
    monthly_orders = daily * OPERATING_DAYS_PER_MONTH

    ingredient_discount = _tier_rate(monthly_orders, INGREDIENT_BULK_TIERS)
    delivery_rebate = _tier_rate(daily, DELIVERY_SUBSIDY_TIERS)

    ingredient_per_order = price * p["ingredient_ratio"] * (1.0 - ingredient_discount)
    packaging_per_order = price * p["packaging_ratio"]
    commission_per_order = price * p["commission_rate"]
    platform_per_order = price * p["platform_fee_rate"] * (1.0 - delivery_rebate)
    variable_per_order = (
        ingredient_per_order + packaging_per_order + commission_per_order + platform_per_order
    )
    contribution_per_order = price - variable_per_order
    contribution_ratio = contribution_per_order / price if price > 0 else 0.0

    revenue = monthly_orders * price
    investment = float(p["investment"])
    depreciation = investment * EQUIPMENT_SHARE_OF_INVESTMENT / DEPRECIATION_MONTHS
    fixed_breakdown = {
        "rent": float(p["rent"]),
        "labor": float(p["labor"]),
        "marketing": float(p["marketing"]),
        "depreciation": depreciation,
    }
    fixed_total = sum(fixed_breakdown.values())

    variable_breakdown = {
        "ingredients": monthly_orders * ingredient_per_order,
        "packaging": monthly_orders * packaging_per_order,
        "commission": monthly_orders * commission_per_order,
        "platform_fee": monthly_orders * platform_per_order,
    }
    variable_total = sum(variable_breakdown.values())

    gross_profit = revenue - variable_breakdown["ingredients"] - variable_breakdown["packaging"]
    gross_margin = gross_profit / revenue if revenue > 0 else 0.0
    net_profit = revenue - variable_total - fixed_total

    cash_flow = net_profit + depreciation
    if investment <= 0:
        payback = 0.0
    elif cash_flow > 0:
        payback = investment / cash_flow
    else:
        payback = INF

    if contribution_per_order > 0:
        break_even_monthly = fixed_total / contribution_per_order
    else:
        break_even_monthly = INF

    return {
        "monthly_orders": monthly_orders,
        "monthly_revenue": revenue,
        "monthly_variable_cost": variable_total,
        "variable_cost_breakdown": variable_breakdown,
        "variable_cost_per_order": variable_per_order,
        "contribution_per_order": contribution_per_order,
        "contribution_margin_ratio": contribution_ratio,
        "monthly_gross_profit": gross_profit,
        "gross_profit_margin": gross_margin,
        "monthly_fixed_cost": fixed_total,
        "fixed_cost_breakdown": fixed_breakdown,
        "net_profit": net_profit,
        "monthly_cash_flow": cash_flow,
        "payback_period_months": payback,
        "break_even_monthly_orders": break_even_monthly,
        "break_even_daily_orders": break_even_monthly / OPERATING_DAYS_PER_MONTH,
        "ingredient_discount": ingredient_discount,
        "delivery_rebate": delivery_rebate,
    }


def analyze_costs_and_profits(project: "Project", prediction_results: Dict[str, object]) -> Dict[str, object]:
    """Cost structure, profitability, payback and break-even analysis.

    Every returned numeric value is a real float (infinity is used only where a
    quantity is mathematically unbounded, e.g. the payback of a loss-making store).
    """
    daily = float(prediction_results.get("daily_orders", prediction_results.get("predicted_daily_orders", 0.0)))
    price = float(prediction_results.get("customer_unit_price", project.avg_item_price))

    ev = _evaluate(_base_parameters(project, daily, price))
    monthly_orders = float(ev["monthly_orders"])  # type: ignore[arg-type]
    break_even = float(ev["break_even_monthly_orders"])  # type: ignore[arg-type]
    fixed_total = float(ev["monthly_fixed_cost"])  # type: ignore[arg-type]
    variable_total = float(ev["monthly_variable_cost"])  # type: ignore[arg-type]

    margin_of_safety = 1.0 - break_even / monthly_orders if (math.isfinite(break_even) and monthly_orders > 0) else 0.0

    total_cost = fixed_total + variable_total
    fixed_share = fixed_total / total_cost if total_cost > 0 else 0.0

    tier_notes: List[str] = []
    if ev["ingredient_discount"]:
        tier_notes.append(
            f"Ingredient bulk-purchase discount of {float(ev['ingredient_discount']):.0%} applied "
            f"(monthly orders {monthly_orders:,.0f})."
        )
    else:
        lowest = min(t for t, _ in INGREDIENT_BULK_TIERS)
        tier_notes.append(
            f"No ingredient bulk discount: monthly orders {monthly_orders:,.0f} are below the "
            f"{lowest:,.0f} first-tier threshold."
        )
    if ev["delivery_rebate"]:
        tier_notes.append(
            f"Delivery subsidy rebate of {float(ev['delivery_rebate']):.0%} on platform fees applied "
            f"(daily orders {daily:,.1f})."
        )
    else:
        lowest = min(t for t, _ in DELIVERY_SUBSIDY_TIERS)
        tier_notes.append(
            f"No delivery subsidy rebate: daily orders {daily:,.1f} are below the {lowest:,.0f} threshold."
        )

    contribution = float(ev["contribution_per_order"])  # type: ignore[arg-type]
    category_contribution = {
        category: contribution * float(ratio) for category, ratio in project.categories.items()
    }

    result: Dict[str, object] = {
        "predicted_daily_orders": daily,
        "avg_item_price": price,
        "list_item_price": float(project.avg_item_price),
        "margin_of_safety": margin_of_safety,
        "cost_structure": {
            "fixed_cost_share": fixed_share,
            "variable_cost_share": (1.0 - fixed_share) if total_cost > 0 else 0.0,
            "operating_days_per_month": OPERATING_DAYS_PER_MONTH,
        },
        "tier_adjustments": tier_notes,
        "category_contribution": category_contribution,
    }
    result.update(ev)
    return result


def _build_suggestions(project: "Project", results: Dict[str, object], impacts: List[Tuple[str, float]]) -> List[str]:
    candidates: List[str] = []
    revenue = float(results.get("monthly_revenue", 0.0))  # type: ignore[arg-type]
    gross_margin = float(results.get("gross_profit_margin", 0.0))  # type: ignore[arg-type]
    payback = float(results.get("payback_period_months", INF))  # type: ignore[arg-type]

    if gross_margin < 0.60:
        candidates.append(
            f"Gross profit margin is {gross_margin:.1%}; renegotiate ingredient purchasing, tighten "
            "portion control and redesign high-cost menu items to move it toward 60% or more."
        )

    channel_ratio = project.commission_rate + project.platform_fee_rate
    if channel_ratio > 0.15:
        candidates.append(
            f"Channel costs (commission plus platform fee) reach {channel_ratio:.1%} of price; "
            "negotiate lower commissions, grow direct and private-domain orders, and use platform rebates."
        )

    if revenue > 0:
        labor_ratio = project.monthly_labor_cost / revenue
        if labor_ratio > 0.25:
            candidates.append(
                f"Labor cost is {labor_ratio:.1%} of revenue; align shift scheduling with the weekday and "
                "weekend demand curve to reduce idle staffing."
            )
        rent_ratio = project.monthly_rent / revenue
        if rent_ratio > 0.12:
            candidates.append(
                f"Rent is {rent_ratio:.1%} of revenue; renegotiate the lease or evaluate a location with "
                "higher traffic to dilute fixed occupancy costs."
            )

    if payback > PAYBACK_TARGET_MONTHS:
        candidates.append(
            "Payback period exceeds the 36-month target"
            + (" (cash flow is non-positive)" if math.isinf(payback) else f" ({payback:.1f} months)")
            + "; reduce initial investment or raise daily orders through promotions and delivery coverage."
        )

    if project.conversion_rate < 0.20:
        candidates.append(
            f"Base conversion rate is {project.conversion_rate:.1%}, below the typical 20% level; "
            "improve menu presentation, combo offers and in-store service to lift conversion."
        )

    if project.platform_subsidy_rate > 0:
        candidates.append(
            f"A platform subsidy of {project.platform_subsidy_rate:.0%} lowers the customer unit price; "
            "test lower subsidy levels and confirm the order gain offsets the price reduction."
        )

    if impacts:
        candidates.append(
            f"Profit is most sensitive to '{impacts[0][0]}'; monitor this driver weekly and prepare "
            "contingency plans for adverse movements."
        )

    generic = [
        "Review the category mix and focus promotion on the categories with the highest contribution.",
        "Run promotions only where contribution per order stays positive after promotional expense.",
        "Track daily orders against the break-even volume and adjust staffing when volume trends below it.",
    ]
    while len(candidates) < 3 and generic:
        candidates.append(generic.pop(0))
    return candidates[:5]


def perform_sensitivity_analysis(project: "Project", analysis_results: Dict[str, object]) -> Dict[str, object]:
    """One-at-a-time sensitivity of monthly net profit (+/-10% on each driver).

    Returns ``sensitivity_analysis``: list of (factor name, impact) pairs sorted by
    impact (absolute change in monthly net profit across the +/-10% range), and
    ``suggestions``: 3-5 data-driven improvement recommendations.
    """
    base_orders = float(analysis_results.get("predicted_daily_orders", 0.0))  # type: ignore[arg-type]
    base_price = float(analysis_results.get("avg_item_price", project.avg_item_price))  # type: ignore[arg-type]
    base = _base_parameters(project, base_orders, base_price)

    factors = [
        ("daily_orders", "orders"),
        ("customer_unit_price", "price"),
        ("ingredient_cost_ratio", "ingredient_ratio"),
        ("packaging_cost_ratio", "packaging_ratio"),
        ("commission_rate", "commission_rate"),
        ("platform_fee_rate", "platform_fee_rate"),
        ("monthly_rent", "rent"),
        ("monthly_labor_cost", "labor"),
        ("monthly_marketing_cost", "marketing"),
        ("initial_investment", "investment"),
    ]

    impacts: List[Tuple[str, float]] = []
    for label, key in factors:
        low = dict(base)
        high = dict(base)
        low[key] = base[key] * (1.0 - SENSITIVITY_SHIFT)
        high[key] = base[key] * (1.0 + SENSITIVITY_SHIFT)
        net_low = float(_evaluate(low)["net_profit"])  # type: ignore[arg-type]
        net_high = float(_evaluate(high)["net_profit"])  # type: ignore[arg-type]
        impacts.append((label, float(abs(net_high - net_low))))

    impacts.sort(key=lambda item: item[1], reverse=True)
    suggestions = _build_suggestions(project, analysis_results, impacts)
    return {"sensitivity_analysis": impacts, "suggestions": suggestions}
