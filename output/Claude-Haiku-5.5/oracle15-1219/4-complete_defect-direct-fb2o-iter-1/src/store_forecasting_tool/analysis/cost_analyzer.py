"""Cost structure, profitability, break-even and sensitivity analysis."""

from __future__ import annotations

import math
from dataclasses import replace

from ..core.project_models import Project
from ..core.validators import BENCHMARKS

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36
BULK_INGREDIENT_THRESHOLD = 300.0
BULK_INGREDIENT_DISCOUNT = 0.05
DELIVERY_SUBSIDY_THRESHOLD = 200.0
DELIVERY_SUBSIDY_RATE = 0.005
PAYBACK_TARGET_MONTHS = 24.0
GROSS_MARGIN_TARGET = 0.60
RENT_SHARE_TARGET = 0.15
SENSITIVITY_SHOCK = 0.10
INFINITE = float("inf")

COST_FACTORS: tuple[tuple[str, str], ...] = (
    ("ingredient cost ratio", "ingredient_cost_ratio"),
    ("packaging cost ratio", "packaging_cost_ratio"),
    ("commission rate", "commission_rate"),
    ("platform fee rate", "platform_fee_rate"),
    ("monthly rent", "monthly_rent"),
    ("monthly labor cost", "monthly_labor_cost"),
    ("monthly marketing cost", "monthly_marketing_cost"),
    ("initial investment", "initial_investment"),
)


def _effective_rates(project: Project, orders: float) -> tuple[float, float, float, float, dict]:
    """Apply tiered cost structures based on daily order volume."""
    ingredient = float(project.ingredient_cost_ratio)
    commission = float(project.commission_rate)
    tiers = {"bulk_ingredient_discount": False, "delivery_subsidy": False}
    if orders >= BULK_INGREDIENT_THRESHOLD:
        ingredient *= 1.0 - BULK_INGREDIENT_DISCOUNT
        tiers["bulk_ingredient_discount"] = True
    if orders >= DELIVERY_SUBSIDY_THRESHOLD:
        commission = max(0.0, commission - DELIVERY_SUBSIDY_RATE)
        tiers["delivery_subsidy"] = True
    return ingredient, float(project.packaging_cost_ratio), commission, float(project.platform_fee_rate), tiers


def compute_cost_structure(project: Project, orders: float, price: float) -> dict:
    """Compute monthly cost structure and profitability for a given volume and unit price.

    Ingredient, packaging, commission and platform fees are variable costs
    (percentages of revenue). Rent, labor, marketing and equipment
    depreciation (initial investment over DEPRECIATION_MONTHS) are fixed.
    """
    orders = max(0.0, float(orders))
    price = max(0.0, float(price))
    ingredient_rate, packaging_rate, commission_rate, platform_rate, tiers = _effective_rates(project, orders)
    variable_rate = ingredient_rate + packaging_rate + commission_rate + platform_rate

    monthly_revenue = orders * price * DAYS_PER_MONTH
    ingredient_cost = monthly_revenue * ingredient_rate
    packaging_cost = monthly_revenue * packaging_rate
    commission_cost = monthly_revenue * commission_rate
    platform_fee_cost = monthly_revenue * platform_rate
    variable_cost = ingredient_cost + packaging_cost + commission_cost + platform_fee_cost

    investment = max(0.0, float(project.initial_investment))
    depreciation = investment / DEPRECIATION_MONTHS
    rent = float(project.monthly_rent)
    labor = float(project.monthly_labor_cost)
    marketing = float(project.monthly_marketing_cost)
    fixed_costs = rent + labor + marketing + depreciation

    gross_profit = monthly_revenue - ingredient_cost - packaging_cost
    gross_margin = gross_profit / monthly_revenue if monthly_revenue > 0 else 0.0
    net_profit = monthly_revenue - variable_cost - fixed_costs
    cash_flow = net_profit + depreciation

    variable_cost_per_order = price * variable_rate
    contribution_per_order = price - variable_cost_per_order
    contribution_margin_ratio = contribution_per_order / price if price > 0 else 0.0

    if contribution_per_order > 0:
        break_even_orders = fixed_costs / (DAYS_PER_MONTH * contribution_per_order)
    else:
        break_even_orders = INFINITE

    if investment <= 0:
        payback_months = 0.0
    elif cash_flow > 0:
        payback_months = investment / cash_flow
    else:
        payback_months = INFINITE

    return {
        "orders": orders,
        "price": price,
        "tier_flags": tiers,
        "effective_rates": {
            "ingredient_cost_ratio": ingredient_rate,
            "packaging_cost_ratio": packaging_rate,
            "commission_rate": commission_rate,
            "platform_fee_rate": platform_rate,
        },
        "variable_rate": variable_rate,
        "monthly_revenue": monthly_revenue,
        "ingredient_cost": ingredient_cost,
        "packaging_cost": packaging_cost,
        "commission_cost": commission_cost,
        "platform_fee_cost": platform_fee_cost,
        "variable_cost": variable_cost,
        "rent": rent,
        "labor": labor,
        "marketing": marketing,
        "depreciation": depreciation,
        "fixed_costs": fixed_costs,
        "gross_profit": gross_profit,
        "gross_margin": gross_margin,
        "net_profit": net_profit,
        "cash_flow": cash_flow,
        "variable_cost_per_order": variable_cost_per_order,
        "contribution_per_order": contribution_per_order,
        "contribution_margin_ratio": contribution_margin_ratio,
        "break_even_daily_orders": break_even_orders,
        "payback_period_months": payback_months,
    }


def analyze_costs_and_profits(project: Project, prediction_results: dict) -> dict:
    """Analyze costs, profits and payback for the predicted order volume.

    Returns a dict with the keys "predicted_daily_orders", "avg_item_price",
    "gross_profit_margin", "net_profit" (monthly), "payback_period_months"
    and supporting cost and break-even figures. No value is None; a store
    that never pays back gets ``float('inf')`` for the payback period.
    """
    orders = float(prediction_results["predicted_daily_orders"])
    price = float(prediction_results.get("effective_item_price", project.avg_item_price))
    structure = compute_cost_structure(project, orders, price)

    total_weight = sum(max(0.0, float(v)) for v in project.categories.values())
    category_contributions: dict[str, dict[str, float]] = {}
    for name, ratio in project.categories.items():
        share = max(0.0, float(ratio)) / total_weight if total_weight > 0 else 0.0
        unit_revenue = price * share
        unit_contribution = unit_revenue * (1.0 - structure["variable_rate"])
        category_contributions[name] = {
            "share": round(share, 4),
            "unit_revenue": round(unit_revenue, 2),
            "unit_contribution": round(unit_contribution, 2),
        }

    return {
        "predicted_daily_orders": round(orders, 2),
        "avg_item_price": round(price, 2),
        "monthly_revenue": round(structure["monthly_revenue"], 2),
        "gross_profit": round(structure["gross_profit"], 2),
        "gross_profit_margin": round(structure["gross_margin"], 4),
        "net_profit": round(structure["net_profit"], 2),
        "monthly_cash_flow": round(structure["cash_flow"], 2),
        "payback_period_months": round(structure["payback_period_months"], 2),
        "fixed_monthly_costs": round(structure["fixed_costs"], 2),
        "depreciation_monthly": round(structure["depreciation"], 2),
        "variable_cost_per_order": round(structure["variable_cost_per_order"], 4),
        "contribution_per_order": round(structure["contribution_per_order"], 4),
        "contribution_margin_ratio": round(structure["contribution_margin_ratio"], 4),
        "break_even_daily_orders": round(structure["break_even_daily_orders"], 2),
        "cost_breakdown": {
            "ingredient_cost": round(structure["ingredient_cost"], 2),
            "packaging_cost": round(structure["packaging_cost"], 2),
            "commission_cost": round(structure["commission_cost"], 2),
            "platform_fee_cost": round(structure["platform_fee_cost"], 2),
            "monthly_rent": round(structure["rent"], 2),
            "monthly_labor_cost": round(structure["labor"], 2),
            "monthly_marketing_cost": round(structure["marketing"], 2),
            "equipment_depreciation": round(structure["depreciation"], 2),
        },
        "effective_rates": {k: round(v, 4) for k, v in structure["effective_rates"].items()},
        "tier_flags": structure["tier_flags"],
        "category_contributions": category_contributions,
    }


def _impact_percent(base: float, new: float) -> float:
    if abs(base) < 1e-9:
        return round(new - base, 2)
    return round((new - base) / abs(base) * 100.0, 2)


def perform_sensitivity_analysis(project: Project, analysis_results: dict) -> dict:
    """Rank the drivers of monthly net profit and generate improvement suggestions.

    Each factor is shocked by +10%; the impact is the percentage change in
    monthly net profit. Returns:
        {"suggestions": [str, ...],
         "sensitivity_analysis": [(factor name, impact %), ...]}  sorted by |impact| descending
    """
    orders = float(analysis_results["predicted_daily_orders"])
    price = float(analysis_results["avg_item_price"])
    base = compute_cost_structure(project, orders, price)
    base_net = base["net_profit"]
    shock = 1.0 + SENSITIVITY_SHOCK

    impacts: list[tuple[str, float]] = []
    orders_net = compute_cost_structure(project, orders * shock, price)["net_profit"]
    impacts.append(("daily order volume", _impact_percent(base_net, orders_net)))
    price_net = compute_cost_structure(project, orders, price * shock)["net_profit"]
    impacts.append(("average item price", _impact_percent(base_net, price_net)))

    for label, attr in COST_FACTORS:
        original = float(getattr(project, attr))
        shocked_project = replace(project, **{attr: original * shock})
        shocked_net = compute_cost_structure(shocked_project, orders, price)["net_profit"]
        impacts.append((label, _impact_percent(base_net, shocked_net)))

    impacts.sort(key=lambda item: abs(item[1]), reverse=True)

    suggestions: list[str] = []
    break_even = base["break_even_daily_orders"]
    payback = base["payback_period_months"]
    gross_margin = base["gross_margin"]

    if base_net <= 0:
        suggestions.append(
            f"Monthly net profit is negative ({base_net:,.0f}); the store does not cover its "
            "costs at the predicted order volume."
        )
    if math.isfinite(break_even):
        if orders < break_even:
            suggestions.append(
                f"Predicted orders ({orders:.1f}/day) are below break-even ({break_even:.1f}/day); "
                f"about {break_even - orders:.1f} extra orders/day are needed."
            )
    else:
        suggestions.append(
            "Contribution per order is not positive; raise the average item price or cut variable cost ratios."
        )
    if not math.isfinite(payback):
        suggestions.append("The investment never pays back under current assumptions; reconsider the site or cost base.")
    elif payback > PAYBACK_TARGET_MONTHS:
        suggestions.append(
            f"Payback period is {payback:.1f} months, above the {PAYBACK_TARGET_MONTHS:.0f}-month target."
        )
    if gross_margin < GROSS_MARGIN_TARGET:
        suggestions.append(
            f"Gross profit margin is {gross_margin:.1%}, below the {GROSS_MARGIN_TARGET:.0%} target; "
            "review menu pricing and ingredient purchasing."
        )

    ing_low, ing_high = BENCHMARKS["ingredient_cost_ratio"]
    if project.ingredient_cost_ratio > ing_high:
        suggestions.append(
            "Ingredient cost ratio is above the industry benchmark; negotiate bulk purchasing discounts."
        )
    comm_low, comm_high = BENCHMARKS["commission_rate"]
    if project.commission_rate > comm_high:
        suggestions.append(
            "Platform commission is above the benchmark; push direct ordering channels and negotiate delivery subsidies."
        )
    revenue = base["monthly_revenue"]
    if revenue > 0 and project.monthly_rent > RENT_SHARE_TARGET * revenue:
        suggestions.append(
            "Rent exceeds 15% of monthly revenue; consider a lower-rent site or a smaller footprint."
        )

    if impacts:
        top_name, top_impact = impacts[0]
        suggestions.append(
            f"Most sensitive driver: {top_name} ({top_impact:+.2f}% net profit for a 10% change); "
            "prioritise managing it."
        )

    if not suggestions:
        suggestions.append("The project is financially healthy under current assumptions.")

    return {"suggestions": suggestions, "sensitivity_analysis": impacts}
