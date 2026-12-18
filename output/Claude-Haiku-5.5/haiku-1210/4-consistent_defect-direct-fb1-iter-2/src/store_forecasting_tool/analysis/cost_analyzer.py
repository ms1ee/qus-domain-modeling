"""Cost structure, contribution margin, break-even, sensitivity and suggestions."""

from __future__ import annotations

from dataclasses import replace
from typing import Any, Dict, List, Mapping, Tuple

from ..core.project_models import Project
from ..core.validation import BENCHMARKS

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36
NEVER_SENTINEL = 9999.0          # returned when payback/break-even is not reachable
BULK_TIER_ORDERS = 400           # daily orders needed for ingredient bulk discount
BULK_INGREDIENT_DISCOUNT = 0.05  # relative reduction of ingredient cost ratio
DELIVERY_TIER_ORDERS = 300       # daily orders needed for delivery subsidy
DELIVERY_FEE_REBATE = 0.02       # absolute reduction of platform fee rate
SENSITIVITY_SHIFT = 0.10
MAX_SUGGESTIONS = 5

COST_CLASSIFICATION: Dict[str, str] = {
    "Rent": "fixed",
    "Equipment depreciation": "fixed",
    "Core personnel salaries": "fixed",
    "Promotional expenses": "fixed",
    "Ingredients": "variable",
    "Packaging": "variable",
    "Commissions": "variable",
    "Platform delivery fees": "variable",
}

SENSITIVITY_FACTORS: Tuple[Tuple[str, str], ...] = (
    ("Customer unit price", "avg_item_price"),
    ("Daily order volume", "daily_customers"),
    ("Ingredient cost ratio", "ingredient_cost_ratio"),
    ("Packaging cost ratio", "packaging_cost_ratio"),
    ("Monthly rent", "monthly_rent"),
    ("Monthly labor cost", "monthly_labor_cost"),
    ("Monthly marketing cost", "monthly_marketing_cost"),
    ("Commission rate", "commission_rate"),
    ("Platform fee rate", "platform_fee_rate"),
)
FACTOR_FIELDS: Dict[str, str] = dict(SENSITIVITY_FACTORS)


def apply_tiered_rates(project: Project, daily_orders: float) -> Tuple[float, float, List[str]]:
    """Return (ingredient ratio, platform fee rate, applied tiers) for a volume level."""
    ingredient = float(project.ingredient_cost_ratio)
    platform_fee = float(project.platform_fee_rate)
    tiers: List[str] = []
    if daily_orders >= BULK_TIER_ORDERS:
        ingredient *= 1.0 - BULK_INGREDIENT_DISCOUNT
        tiers.append("bulk ingredient discount")
    if daily_orders >= DELIVERY_TIER_ORDERS:
        platform_fee = max(platform_fee - DELIVERY_FEE_REBATE, 0.0)
        tiers.append("delivery subsidy")
    return ingredient, platform_fee, tiers


def compute_financials(project: Project, daily_orders: float, unit_price: float) -> Dict[str, Any]:
    """Monthly financial model for a given daily order volume and unit price."""
    daily_orders = max(float(daily_orders), 0.0)
    unit_price = max(float(unit_price), 0.0)
    orders_m = daily_orders * DAYS_PER_MONTH

    ingredient_ratio, platform_fee, tiers = apply_tiered_rates(project, daily_orders)
    variable_breakdown = {
        "Ingredients": unit_price * ingredient_ratio,
        "Packaging": unit_price * float(project.packaging_cost_ratio),
        "Commissions": unit_price * float(project.commission_rate),
        "Platform delivery fees": unit_price * platform_fee,
    }
    variable_pu = sum(variable_breakdown.values())
    contribution_pu = unit_price - variable_pu

    revenue_m = orders_m * unit_price
    cogs_pu = variable_breakdown["Ingredients"] + variable_breakdown["Packaging"]
    gross_m = revenue_m - orders_m * cogs_pu
    gross_margin = gross_m / revenue_m if revenue_m > 0 else 0.0

    fixed_breakdown = {
        "Rent": float(project.monthly_rent),
        "Equipment depreciation": float(project.initial_investment) / DEPRECIATION_MONTHS,
        "Core personnel salaries": float(project.monthly_labor_cost),
        "Promotional expenses": float(project.monthly_marketing_cost),
    }
    fixed_m = sum(fixed_breakdown.values())
    variable_m = orders_m * variable_pu
    total_cost_m = fixed_m + variable_m
    net_m = revenue_m - total_cost_m

    if fixed_m <= 0:
        break_even = 0.0
    elif contribution_pu > 0:
        break_even = min(fixed_m / (contribution_pu * DAYS_PER_MONTH), NEVER_SENTINEL)
    else:
        break_even = NEVER_SENTINEL

    investment = float(project.initial_investment)
    if investment <= 0:
        payback = 0.0
    elif net_m > 0:
        payback = min(investment / net_m, NEVER_SENTINEL)
    else:
        payback = NEVER_SENTINEL

    contribution_ratio = contribution_pu / unit_price if unit_price > 0 else 0.0

    return {
        "daily_orders": daily_orders,
        "unit_price": unit_price,
        "monthly_revenue": revenue_m,
        "monthly_gross_profit": gross_m,
        "gross_profit_margin": gross_margin,
        "monthly_variable_costs": variable_m,
        "monthly_fixed_costs": fixed_m,
        "fixed_cost_breakdown": fixed_breakdown,
        "variable_cost_breakdown": variable_breakdown,
        "monthly_total_cost": total_cost_m,
        "variable_cost_per_order": variable_pu,
        "contribution_per_order": contribution_pu,
        "contribution_margin_ratio": contribution_ratio,
        "net_profit": net_m,
        "payback_period_months": payback,
        "break_even_daily_orders": break_even,
        "applied_tiers": tiers,
    }


def _category_contribution(project: Project, daily: float, contribution_pu: float) -> Dict[str, Dict[str, float]]:
    total = sum(float(v) for v in project.categories.values()) or 1.0
    result: Dict[str, Dict[str, float]] = {}
    for name, ratio in project.categories.items():
        share = float(ratio) / total
        cat_orders = daily * share
        result[name] = {
            "share": round(share, 4),
            "daily_orders": round(cat_orders, 2),
            "unit_contribution": round(contribution_pu, 2),
            "monthly_contribution": round(cat_orders * DAYS_PER_MONTH * contribution_pu, 2),
        }
    return result


def analyze_costs_and_profits(project: Project, prediction_results: Mapping[str, Any]) -> Dict[str, Any]:
    """Cost structure and profitability analysis for a forecast.

    avg_item_price is the project's item price; customer_unit_price is the
    price after the platform subsidy, which drives revenue and profit.
    """
    daily = float(prediction_results["predicted_daily_orders"])
    customer_price = float(prediction_results.get("effective_unit_price", project.avg_item_price))
    fin = compute_financials(project, daily, customer_price)

    result: Dict[str, Any] = dict(fin)
    result.update(
        {
            "predicted_daily_orders": round(daily, 2),
            "avg_item_price": round(float(project.avg_item_price), 2),
            "customer_unit_price": round(customer_price, 2),
            "gross_profit_margin": round(fin["gross_profit_margin"], 4),
            "net_profit": round(fin["net_profit"], 2),
            "payback_period_months": round(fin["payback_period_months"], 2),
            "break_even_daily_orders": round(fin["break_even_daily_orders"], 2),
            "category_contribution": _category_contribution(
                project, daily, fin["contribution_per_order"]
            ),
            "cost_classification": dict(COST_CLASSIFICATION),
        }
    )
    return result


def _net_profit_when(project: Project, orders: float, price: float, factor: str, scale: float) -> float:
    if factor == "Daily order volume":
        return compute_financials(project, orders * scale, price)["net_profit"]
    if factor == "Customer unit price":
        return compute_financials(project, orders, price * scale)["net_profit"]
    field = FACTOR_FIELDS[factor]
    changed = replace(project, **{field: float(getattr(project, field)) * scale})
    return compute_financials(changed, orders, price)["net_profit"]


def _build_suggestions(project: Project, r: Mapping[str, Any], ranked: List[Tuple[str, float]]) -> List[str]:
    found: List[str] = []
    revenue = float(r.get("monthly_revenue", 0.0))
    orders = float(r.get("predicted_daily_orders", 0.0))
    margin = float(r.get("gross_profit_margin", 0.0))
    break_even = float(r.get("break_even_daily_orders", NEVER_SENTINEL))
    payback = float(r.get("payback_period_months", NEVER_SENTINEL))

    margin_low = BENCHMARKS["gross_margin"][0]
    if margin < margin_low:
        found.append(
            f"Gross profit margin is {margin:.1%}, below the {margin_low:.0%} benchmark. Renegotiate "
            f"ingredient supply terms and tighten portion control to lower the ingredient cost ratio "
            f"({project.ingredient_cost_ratio:.1%} of price)."
        )
    if revenue > 0:
        labor_ratio = project.monthly_labor_cost / revenue
        if labor_ratio > BENCHMARKS["labor_ratio"][1]:
            found.append(
                f"Labor costs equal {labor_ratio:.1%} of revenue (benchmark <= "
                f"{BENCHMARKS['labor_ratio'][1]:.0%}). Align shift schedules with the weekday, weekend and "
                f"holiday demand curves and cross-train staff to reduce fixed payroll."
            )
        rent_ratio = project.monthly_rent / revenue
        if rent_ratio > BENCHMARKS["rent_ratio"][1]:
            found.append(
                f"Rent equals {rent_ratio:.1%} of revenue (benchmark <= {BENCHMARKS['rent_ratio'][1]:.0%}). "
                f"Negotiate lease terms or review whether a smaller footprint would suffice."
            )
        marketing_ratio = project.monthly_marketing_cost / revenue
        if marketing_ratio > BENCHMARKS["marketing_ratio"][1]:
            found.append(
                f"Promotional spend is {marketing_ratio:.1%} of revenue (benchmark <= "
                f"{BENCHMARKS['marketing_ratio'][1]:.0%}). Shift spend toward channels with measurable order lift."
            )
    platform_ratio = project.commission_rate + project.platform_fee_rate
    if platform_ratio > BENCHMARKS["platform_ratio"][1]:
        found.append(
            f"Commissions and delivery fees total {platform_ratio:.1%} of price (benchmark <= "
            f"{BENCHMARKS['platform_ratio'][1]:.0%}). Push direct-ordering channels to reduce platform dependence."
        )
    if break_even < NEVER_SENTINEL and orders < break_even * 1.2:
        found.append(
            f"Forecast orders ({orders:,.0f}/day) leave a thin margin above break-even "
            f"({break_even:,.0f}/day). Grow traffic through local promotions, delivery-platform visibility "
            f"and off-peak campaigns."
        )
    if payback > BENCHMARKS["payback_months"][1]:
        found.append(
            f"Payback of {payback:.1f} months exceeds the {BENCHMARKS['payback_months'][1]:.0f}-month target. "
            f"Reduce the initial investment or raise contribution per order."
        )
    if ranked:
        top_name, top_swing = ranked[0]
        found.append(
            f"'{top_name}' has the largest profit swing (+/-10% moves monthly net profit by "
            f"{top_swing:,.0f}); put the strongest controls on this factor first."
        )

    fillers = [
        "Plan staffing and inventory around the weekday, weekend and holiday demand curves to avoid "
        "peak-hour shortages and idle capacity.",
        "Review the category mix and prioritize higher-margin categories in promotions to lift "
        "contribution per order.",
        f"Target {BULK_TIER_ORDERS} average daily orders to unlock the bulk ingredient discount tier, "
        f"and {DELIVERY_TIER_ORDERS} orders for the delivery subsidy tier.",
        "Pilot subsidy-rate changes before scaling: subsidies lower the unit price but lift orders "
        "through price elasticity, so test the net profit effect.",
    ]
    return (found + fillers)[:MAX_SUGGESTIONS]


def perform_sensitivity_analysis(project: Project, analysis_results: Mapping[str, Any]) -> Dict[str, Any]:
    """Rank factors by impact on monthly net profit (+/-10% perturbation) and build suggestions."""
    orders = float(analysis_results["predicted_daily_orders"])
    price = float(analysis_results.get("customer_unit_price", analysis_results["avg_item_price"]))
    impacts: List[Tuple[str, float]] = []
    for factor_name, _field in SENSITIVITY_FACTORS:
        low = _net_profit_when(project, orders, price, factor_name, 1.0 - SENSITIVITY_SHIFT)
        high = _net_profit_when(project, orders, price, factor_name, 1.0 + SENSITIVITY_SHIFT)
        impacts.append((factor_name, round(abs(high - low), 2)))
    ranked = sorted(impacts, key=lambda item: item[1], reverse=True)
    return {
        "sensitivity_analysis": ranked,
        "suggestions": _build_suggestions(project, analysis_results, ranked),
    }
