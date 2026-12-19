"""Cost structure, contribution margin, break-even, profit and sensitivity analysis."""
from __future__ import annotations

import dataclasses

from ..core.project_models import Project

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36
INGREDIENT_BULK_MONTHLY_ORDERS = 6000
INGREDIENT_BULK_DISCOUNT = 0.05
DELIVERY_SUBSIDY_MONTHLY_REVENUE = 200_000.0
DELIVERY_SUBSIDY_COMMISSION_REDUCTION = 0.02
SENSITIVITY_PERTURBATION = 0.10
INF = float("inf")


def build_cost_model(project: Project, daily_orders: float, unit_price: float) -> dict:
    """Compute the full monthly financial model for given volume and unit price."""
    orders = max(0.0, float(daily_orders))
    price = max(0.0, float(unit_price))

    monthly_orders = orders * DAYS_PER_MONTH
    monthly_revenue = monthly_orders * price

    # Tiered cost structure
    ingredient_ratio = project.ingredient_cost_ratio
    if monthly_orders >= INGREDIENT_BULK_MONTHLY_ORDERS:
        ingredient_ratio *= (1.0 - INGREDIENT_BULK_DISCOUNT)
    commission_rate = project.commission_rate
    delivery_subsidy_applied = monthly_revenue >= DELIVERY_SUBSIDY_MONTHLY_REVENUE
    if delivery_subsidy_applied:
        commission_rate = max(0.0, commission_rate - DELIVERY_SUBSIDY_COMMISSION_REDUCTION)
    packaging_ratio = project.packaging_cost_ratio
    platform_rate = project.platform_fee_rate

    # Variable costs
    ingredient_cost = monthly_revenue * ingredient_ratio
    packaging_cost = monthly_revenue * packaging_ratio
    commission_cost = monthly_revenue * commission_rate
    platform_cost = monthly_revenue * platform_rate
    variable_total = ingredient_cost + packaging_cost + commission_cost + platform_cost
    variable_per_order = price * (ingredient_ratio + packaging_ratio + commission_rate + platform_rate)
    contribution_per_order = price - variable_per_order
    contribution_margin_ratio = contribution_per_order / price if price > 0 else 0.0

    # Fixed costs
    depreciation = project.initial_investment / DEPRECIATION_MONTHS
    rent = project.monthly_rent
    labor = project.monthly_labor_cost
    marketing = project.monthly_marketing_cost
    fixed_total = rent + labor + marketing + depreciation

    gross_profit = monthly_revenue - ingredient_cost - packaging_cost
    gross_margin = gross_profit / monthly_revenue if monthly_revenue > 0 else 0.0
    net_profit = monthly_revenue - variable_total - fixed_total

    if contribution_per_order > 0:
        break_even_daily_orders = fixed_total / (DAYS_PER_MONTH * contribution_per_order)
        break_even_monthly_revenue = break_even_daily_orders * DAYS_PER_MONTH * price
    else:
        break_even_daily_orders = INF
        break_even_monthly_revenue = INF

    if net_profit > 0:
        payback = project.initial_investment / net_profit
    else:
        payback = INF

    # Category contribution (uses the average cost structure for every category)
    positive = [max(0.0, float(v)) for v in project.categories.values()]
    total_share = sum(positive) or 1.0
    category_contribution = {}
    for (cat_name, value) in project.categories.items():
        share = max(0.0, float(value)) / total_share
        category_contribution[cat_name] = {
            "share": share,
            "unit_contribution": contribution_per_order,
            "monthly_contribution": contribution_per_order * monthly_orders * share,
        }

    return {
        "predicted_daily_orders": orders,
        "avg_item_price": price,
        "monthly_orders": monthly_orders,
        "monthly_revenue": monthly_revenue,
        "ingredient_ratio_applied": ingredient_ratio,
        "commission_rate_applied": commission_rate,
        "bulk_ingredient_discount_applied": monthly_orders >= INGREDIENT_BULK_MONTHLY_ORDERS,
        "delivery_subsidy_applied": delivery_subsidy_applied,
        "monthly_cost_breakdown": {
            "ingredients": ingredient_cost,
            "packaging": packaging_cost,
            "commissions": commission_cost,
            "platform_fees": platform_cost,
            "rent": rent,
            "core_labor": labor,
            "marketing": marketing,
            "equipment_depreciation": depreciation,
        },
        "monthly_variable_costs": variable_total,
        "monthly_fixed_costs": fixed_total,
        "variable_cost_per_order": variable_per_order,
        "contribution_per_order": contribution_per_order,
        "contribution_margin_ratio": contribution_margin_ratio,
        "gross_profit_margin": gross_margin,
        "net_profit": net_profit,
        "payback_period_months": payback,
        "break_even_daily_orders": break_even_daily_orders,
        "break_even_monthly_revenue": break_even_monthly_revenue,
        "category_contribution": category_contribution,
    }


def analyze_costs_and_profits(project: Project, prediction_results: dict) -> dict:
    """Analyze costs and profits for the predicted order volume.

    Returns a dict with predicted_daily_orders, avg_item_price (customer unit
    price after platform subsidy), gross_profit_margin, net_profit and
    payback_period_months (float('inf') when the store never pays back), plus
    the full cost model.
    """
    orders = max(0.0, float(prediction_results["predicted_daily_orders"]))
    price = float(prediction_results.get("effective_price", project.avg_item_price))
    model = build_cost_model(project, orders, price)
    result = dict(model)
    result["predicted_daily_orders"] = orders
    result["avg_item_price"] = price
    return result


def perform_sensitivity_analysis(project: Project, analysis_results: dict) -> dict:
    """Rank factors by net profit swing for a +/-10% change and suggest improvements."""
    orders = float(analysis_results["predicted_daily_orders"])
    price = float(analysis_results["avg_item_price"])
    base = build_cost_model(project, orders, price)
    delta = SENSITIVITY_PERTURBATION

    def net_with(target: str, factor: float) -> float:
        o, pr, proj = orders, price, project
        if target == "__orders__":
            o = orders * factor
        elif target == "__price__":
            pr = price * factor
        else:
            current = getattr(project, target)
            proj = dataclasses.replace(project, **{target: current * factor})
        return build_cost_model(proj, o, pr)["net_profit"]

    factors = [
        ("Daily order volume", "__orders__"),
        ("Customer unit price", "__price__"),
        ("Ingredient cost ratio", "ingredient_cost_ratio"),
        ("Packaging cost ratio", "packaging_cost_ratio"),
        ("Monthly rent", "monthly_rent"),
        ("Monthly labor cost", "monthly_labor_cost"),
        ("Monthly marketing cost", "monthly_marketing_cost"),
        ("Platform commission rate", "commission_rate"),
        ("Platform fee rate", "platform_fee_rate"),
    ]
    sensitivity = []
    for label, target in factors:
        up = net_with(target, 1.0 + delta)
        down = net_with(target, 1.0 - delta)
        sensitivity.append((label, float(abs(up - down))))
    sensitivity.sort(key=lambda item: item[1], reverse=True)

    suggestions = _build_suggestions(project, base)
    return {"suggestions": suggestions, "sensitivity_analysis": sensitivity}


def _build_suggestions(project: Project, model: dict) -> list[str]:
    issues: list[tuple[float, str]] = []
    revenue = model["monthly_revenue"]
    orders = model["predicted_daily_orders"]

    if revenue > 0:
        labor_ratio = project.monthly_labor_cost / revenue
        if labor_ratio > 0.30:
            issues.append((
                (labor_ratio - 0.30) / 0.30,
                f"Labor cost is {labor_ratio:.0%} of revenue (benchmark <= 30%): "
                "optimize shift scheduling and core-staff allocation.",
            ))
        rent_ratio = project.monthly_rent / revenue
        if rent_ratio > 0.12:
            issues.append((
                (rent_ratio - 0.12) / 0.12,
                f"Rent is {rent_ratio:.0%} of revenue (benchmark <= 12%): "
                "renegotiate the lease or relocate to a lower-cost site.",
            ))
        marketing_ratio = project.monthly_marketing_cost / revenue
        if marketing_ratio > 0.05:
            issues.append((
                (marketing_ratio - 0.05) / 0.05,
                f"Marketing spend is {marketing_ratio:.0%} of revenue (benchmark <= 5%): "
                "shift promotion budget toward high-return channels.",
            ))
        platform_ratio = project.commission_rate + project.platform_fee_rate
        if platform_ratio > 0.25:
            issues.append((
                (platform_ratio - 0.25) / 0.25,
                f"Platform commission and fees total {platform_ratio:.0%}: "
                "push private-domain ordering and negotiate delivery subsidies.",
            ))
        if project.ingredient_cost_ratio > 0.35:
            issues.append((
                (project.ingredient_cost_ratio - 0.35) / 0.35,
                f"Ingredient cost ratio is {project.ingredient_cost_ratio:.0%} (benchmark <= 35%): "
                "tighten portioning and seek bulk purchasing discounts.",
            ))
    if project.conversion_rate < 0.20:
        issues.append((
            (0.20 - project.conversion_rate) / 0.20,
            f"In-store conversion rate is {project.conversion_rate:.0%} (benchmark >= 20%): "
            "improve menu presentation and category mix.",
        ))

    if model["net_profit"] <= 0:
        issues.append((
            2.0,
            "The store is loss-making at the forecast volume: raise daily orders or price "
            "before committing investment.",
        ))
    be = model["break_even_daily_orders"]
    if orders > 0 and be != INF and be / orders > 0.8:
        issues.append((
            (be / orders - 0.8),
            f"Safety margin is thin: break-even is {be:.1f} orders/day against a forecast of "
            f"{orders:.1f}. Build volume buffers through promotions and peak-hour capacity.",
        ))
    payback = model["payback_period_months"]
    if payback != INF and payback > 36:
        issues.append((
            (payback - 36) / 36,
            f"Payback period is {payback:.1f} months (benchmark <= 36): "
            "reduce initial investment or raise contribution per order.",
        ))

    issues.sort(key=lambda item: item[0], reverse=True)
    selected = [text for _, text in issues[:5]]
    if not selected:
        selected = [
            "Key ratios are within industry benchmarks; focus on sustaining order volume "
            "through repeat-customer programs and category optimization."
        ]
    return selected
