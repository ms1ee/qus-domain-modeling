"""Cost structure, profitability, break-even and sensitivity analysis."""

from __future__ import annotations

import math
from typing import Any

from ..core.project_models import Project
from ..core.validators import BENCHMARKS

OPERATING_DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36
MAX_SUGGESTIONS = 3
SENSITIVITY_SHOCK = 0.10

# (minimum daily orders, discount applied to ingredient cost ratio)
INGREDIENT_BULK_TIERS: tuple[tuple[float, float], ...] = ((300, 0.05), (150, 0.03))
# (minimum daily orders, reduction in platform fee rate, percentage points as ratio)
DELIVERY_SUBSIDY_TIERS: tuple[tuple[float, float], ...] = ((200, 0.01), (100, 0.005))

COST_PARAM_NAMES: tuple[str, ...] = (
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
    "monthly_rent",
    "monthly_labor_cost",
    "monthly_marketing_cost",
    "initial_investment",
)

SENSITIVITY_FACTORS: tuple[str, ...] = (
    "daily_orders",
    "customer_unit_price",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
    "monthly_rent",
    "monthly_labor_cost",
    "monthly_marketing_cost",
)


def extract_cost_params(project: Project) -> dict[str, float]:
    """Return the cost parameters used by the financial model."""
    return {name: float(getattr(project, name)) for name in COST_PARAM_NAMES}


def _tier_discount(value: float, tiers: tuple[tuple[float, float], ...]) -> float:
    for threshold, discount in tiers:
        if value >= threshold:
            return discount
    return 0.0


def _share(part: float, revenue: float) -> float:
    return part / revenue if revenue > 0 else 0.0


def _payback(investment: float, net_profit: float) -> float:
    if investment <= 0:
        return 0.0
    if net_profit <= 0:
        return float("inf")
    return investment / net_profit


def compute_financials(daily_orders: float, unit_price: float, params: dict[str, float]) -> dict[str, Any]:
    """Compute monthly financials including tiered cost structures.

    Variable costs: ingredients, packaging, commissions, platform fees.
    Fixed costs: rent, core labor, marketing and equipment depreciation.
    """
    daily = max(float(daily_orders), 0.0)
    price = max(float(unit_price), 0.0)

    ingredient_ratio = params["ingredient_cost_ratio"] * (
        1.0 - _tier_discount(daily, INGREDIENT_BULK_TIERS)
    )
    packaging_ratio = params["packaging_cost_ratio"]
    commission_ratio = params["commission_rate"]
    platform_fee = max(
        params["platform_fee_rate"] - _tier_discount(daily, DELIVERY_SUBSIDY_TIERS), 0.0
    )

    monthly_orders = daily * OPERATING_DAYS_PER_MONTH
    revenue = monthly_orders * price

    ingredient = revenue * ingredient_ratio
    packaging = revenue * packaging_ratio
    commission = revenue * commission_ratio
    platform = revenue * platform_fee
    variable = ingredient + packaging + commission + platform
    gross_profit = revenue - ingredient - packaging

    depreciation = params["initial_investment"] / DEPRECIATION_MONTHS
    rent = params["monthly_rent"]
    labor = params["monthly_labor_cost"]
    marketing = params["monthly_marketing_cost"]
    fixed = rent + labor + marketing + depreciation

    net_profit = revenue - variable - fixed
    unit_contribution = price * (
        1.0 - ingredient_ratio - packaging_ratio - commission_ratio - platform_fee
    )

    return {
        "daily_orders": daily,
        "unit_price": price,
        "ingredient_cost_ratio": ingredient_ratio,
        "platform_fee_rate": platform_fee,
        "monthly_orders": monthly_orders,
        "monthly_revenue": revenue,
        "monthly_ingredient_cost": ingredient,
        "monthly_packaging_cost": packaging,
        "monthly_commission": commission,
        "monthly_platform_fee": platform,
        "monthly_variable_cost": variable,
        "monthly_gross_profit": gross_profit,
        "monthly_depreciation": depreciation,
        "monthly_rent": rent,
        "monthly_labor_cost": labor,
        "monthly_marketing_cost": marketing,
        "monthly_fixed_cost": fixed,
        "net_profit": net_profit,
        "unit_contribution": unit_contribution,
    }


def analyze_costs_and_profits(project: Project, prediction_results: dict) -> dict:
    """Analyze costs, profits, payback and break-even for a forecast."""
    daily = float(prediction_results["predicted_daily_orders"])
    price = float(prediction_results["avg_item_price"])
    params = extract_cost_params(project)
    fin = compute_financials(daily, price, params)

    revenue = fin["monthly_revenue"]
    net_profit = fin["net_profit"]
    gross_margin = _share(fin["monthly_gross_profit"], revenue) * 100.0
    payback = _payback(params["initial_investment"], net_profit)

    unit_contribution = fin["unit_contribution"]
    contribution_ratio = unit_contribution / price if price > 0 else 0.0
    fixed = fin["monthly_fixed_cost"]

    if unit_contribution > 0:
        break_even_daily = fixed / (OPERATING_DAYS_PER_MONTH * unit_contribution)
        break_even_revenue = break_even_daily * OPERATING_DAYS_PER_MONTH * price
    else:
        break_even_daily = float("inf")
        break_even_revenue = float("inf")

    if math.isfinite(break_even_daily) and daily > 0:
        safety_margin = (daily - break_even_daily) / daily * 100.0
    else:
        safety_margin = -100.0

    cost_ratios = {
        "ingredient_cost_ratio": fin["ingredient_cost_ratio"],
        "packaging_cost_ratio": params["packaging_cost_ratio"],
        "commission_rate": params["commission_rate"],
        "platform_fee_rate": fin["platform_fee_rate"],
        "rent_share": _share(fin["monthly_rent"], revenue),
        "labor_share": _share(fin["monthly_labor_cost"], revenue),
        "marketing_share": _share(fin["monthly_marketing_cost"], revenue),
    }

    return {
        "predicted_daily_orders": daily,
        "avg_item_price": price,
        "monthly_orders": fin["monthly_orders"],
        "monthly_revenue": revenue,
        "gross_profit": fin["monthly_gross_profit"],
        "gross_profit_margin": gross_margin,
        "net_profit": net_profit,
        "payback_period_months": payback,
        "monthly_variable_cost": fin["monthly_variable_cost"],
        "monthly_fixed_cost": fixed,
        "monthly_ingredient_cost": fin["monthly_ingredient_cost"],
        "monthly_packaging_cost": fin["monthly_packaging_cost"],
        "monthly_commission": fin["monthly_commission"],
        "monthly_platform_fee": fin["monthly_platform_fee"],
        "monthly_rent": fin["monthly_rent"],
        "monthly_labor_cost": fin["monthly_labor_cost"],
        "monthly_marketing_cost": fin["monthly_marketing_cost"],
        "monthly_depreciation": fin["monthly_depreciation"],
        "unit_contribution": unit_contribution,
        "contribution_margin_ratio": contribution_ratio,
        "break_even_daily_orders": break_even_daily,
        "break_even_monthly_revenue": break_even_revenue,
        "order_safety_margin": safety_margin,
        "cost_ratios": cost_ratios,
    }


def _build_suggestions(project: Project, results: dict, impacts: list[tuple[str, float]]) -> list[str]:
    """Rank improvement areas by how far they exceed benchmarks and keep the top few."""
    issues: list[tuple[float, str]] = []
    ratios = results.get("cost_ratios", {})

    area_labels = {
        "ingredient_cost_ratio": (
            "Ingredient cost ratio",
            "Negotiate bulk purchasing and tighten recipe portioning.",
        ),
        "packaging_cost_ratio": (
            "Packaging cost ratio",
            "Consolidate packaging suppliers and standardize specifications.",
        ),
        "commission_rate": (
            "Platform commission",
            "Shift part of the orders to direct channels or renegotiate commission tiers.",
        ),
        "platform_fee_rate": (
            "Platform fees",
            "Reach platform delivery subsidy thresholds to reduce the fee burden.",
        ),
        "rent_share": (
            "Rent burden",
            "Review lease terms or raise revenue density to bring rent under the benchmark.",
        ),
        "labor_share": (
            "Labor cost share",
            "Align staffing with peak periods to reduce idle labor hours.",
        ),
        "marketing_share": (
            "Marketing spend",
            "Focus promotions on high-contribution categories and track their returns.",
        ),
    }

    for key, (label, action) in area_labels.items():
        _, high = BENCHMARKS[key]
        value = float(ratios.get(key, 0.0))
        if value > high:
            gap = (value - high) / max(high, 1e-9)
            issues.append(
                (
                    gap,
                    f"{label} is {value * 100:.1f}% against a benchmark ceiling of "
                    f"{high * 100:.0f}%. {action}",
                )
            )

    conversion_low, _ = BENCHMARKS["conversion_rate"]
    conversion = float(project.conversion_rate)
    if conversion < conversion_low:
        gap = (conversion_low - conversion) / conversion_low
        issues.append(
            (
                gap,
                f"Order conversion rate is {conversion * 100:.1f}%, below the "
                f"{conversion_low * 100:.0f}% benchmark. Improve menu-category match and "
                "price perception to lift conversion.",
            )
        )

    payback = float(results.get("payback_period_months", 0.0))
    _, payback_max = BENCHMARKS["payback_months"]
    if math.isinf(payback):
        issues.append(
            (
                1.0,
                "The store does not pay back its investment under current assumptions. "
                "Raise daily orders or reduce fixed costs.",
            )
        )
    elif payback > payback_max:
        gap = (payback - payback_max) / payback_max
        issues.append(
            (
                gap,
                f"Payback period is {payback:.1f} months, above the {payback_max:.0f}-month "
                "benchmark. Accelerate volume growth or reduce the investment.",
            )
        )

    net_profit = float(results.get("net_profit", 0.0))
    if net_profit <= 0:
        issues.append(
            (
                10.0,
                "Monthly net profit is negative. Restructure costs and volume targets "
                "before expansion.",
            )
        )

    break_even = float(results.get("break_even_daily_orders", float("inf")))
    daily = float(results.get("predicted_daily_orders", 0.0))
    if math.isinf(break_even):
        issues.append(
            (
                5.0,
                "Contribution per order is non-positive; no volume reaches break-even. "
                "Revisit pricing and variable cost ratios.",
            )
        )
    elif break_even > daily:
        gap = (break_even - daily) / max(break_even, 1e-9)
        issues.append(
            (
                gap,
                f"Forecast orders ({daily:.1f}/day) fall short of break-even "
                f"({break_even:.1f}/day). Increase traffic conversion or average spend.",
            )
        )

    issues.sort(key=lambda item: item[0], reverse=True)
    suggestions = [message for _, message in issues[:MAX_SUGGESTIONS]]
    if not suggestions:
        suggestions.append(
            "All monitored cost and profitability indicators are within industry benchmarks; "
            "maintain current operations and monitor the key sensitivity drivers."
        )
    return suggestions


def perform_sensitivity_analysis(project: Project, analysis_results: dict) -> dict:
    """Rank factors by their impact on monthly net profit for a +10% shock.

    Returns:
        suggestions: list of actionable improvement suggestions (top areas only)
        sensitivity_analysis: list of (factor name, net profit change) tuples,
            sorted by absolute impact in descending order
    """
    daily = float(analysis_results["predicted_daily_orders"])
    price = float(analysis_results["avg_item_price"])
    params = extract_cost_params(project)
    base_net = compute_financials(daily, price, params)["net_profit"]

    impacts: list[tuple[str, float]] = []
    for factor in SENSITIVITY_FACTORS:
        shocked_daily, shocked_price, shocked_params = daily, price, dict(params)
        if factor == "daily_orders":
            shocked_daily = daily * (1.0 + SENSITIVITY_SHOCK)
        elif factor == "customer_unit_price":
            shocked_price = price * (1.0 + SENSITIVITY_SHOCK)
        else:
            shocked_params[factor] = params[factor] * (1.0 + SENSITIVITY_SHOCK)
        shocked_net = compute_financials(shocked_daily, shocked_price, shocked_params)["net_profit"]
        impacts.append((factor, round(shocked_net - base_net, 2)))

    impacts.sort(key=lambda item: abs(item[1]), reverse=True)
    suggestions = _build_suggestions(project, analysis_results, impacts)
    return {"suggestions": suggestions, "sensitivity_analysis": impacts}
