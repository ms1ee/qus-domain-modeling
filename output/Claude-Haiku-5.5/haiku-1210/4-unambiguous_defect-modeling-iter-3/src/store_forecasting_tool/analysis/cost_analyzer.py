"""Cost structure analysis, contribution margin, break-even and sensitivity analysis."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from ..core.project_models import (
    BENCHMARKS,
    EQUIPMENT_DEPRECIATION_MONTHS,
    NOT_PAID_BACK,
    OPERATING_DAYS_PER_MONTH,
    Project,
)
from .prediction_engine import predict_daily_orders

# Relative price index of typical category types (1.0 = average item price).
DEFAULT_CATEGORY_PRICE_INDEX: dict[str, float] = {
    "main": 1.1,
    "combo": 1.3,
    "drink": 0.6,
    "dessert": 0.7,
    "snack": 0.5,
    "side": 0.6,
}

SENSITIVITY_FACTORS: list[tuple[str, str]] = [
    ("avg_item_price", "Average item price"),
    ("daily_customers", "Daily passing customers"),
    ("conversion_rate", "Order conversion rate"),
    ("ingredient_cost_ratio", "Ingredient cost ratio"),
    ("packaging_cost_ratio", "Packaging cost ratio"),
    ("commission_rate", "Platform commission rate"),
    ("platform_fee_rate", "Platform fee rate"),
    ("monthly_rent", "Monthly rent"),
    ("monthly_labor_cost", "Monthly labor cost"),
    ("monthly_marketing_cost", "Monthly marketing cost"),
    ("subsidy_rate", "Platform subsidy rate"),
    ("price_elasticity", "Price elasticity coefficient"),
    ("category_influence", "Category influence factor"),
]
PERTURBATION = 0.10
MAX_SUGGESTIONS = 5
BREAK_EVEN_STEPS = 10


def ingredient_discount_rate(project: Project, monthly_revenue: float) -> float:
    """Tiered ingredient discount earned by bulk purchasing at the given monthly revenue."""
    rate = 0.0
    for tier in sorted(project.ingredient_tiers, key=lambda t: t.threshold):
        if monthly_revenue >= tier.threshold:
            rate = max(rate, float(tier.discount_rate))
    return rate


def fixed_cost_breakdown(project: Project) -> dict[str, float]:
    """Monthly fixed costs: rent, equipment depreciation, core labor and marketing."""
    return {
        "rent": float(project.monthly_rent),
        "equipment_depreciation": float(project.initial_investment) / EQUIPMENT_DEPRECIATION_MONTHS,
        "core_labor": float(project.monthly_labor_cost),
        "marketing": float(project.monthly_marketing_cost),
    }


def unit_variable_ratio(project: Project, discount: float) -> float:
    """Variable cost ratio of revenue (ingredients, packaging, commission, platform fee)."""
    return (project.ingredient_cost_ratio * (1.0 - discount)
            + project.packaging_cost_ratio
            + project.commission_rate
            + project.platform_fee_rate)


def unit_contribution(project: Project, unit_price: float, discount: float) -> float:
    """Contribution per order after variable costs."""
    return unit_price * (1.0 - unit_variable_ratio(project, discount))


def compute_monthly_financials(project: Project, daily_orders: float,
                               unit_price: float) -> dict[str, Any]:
    """Compute monthly revenue, fixed/variable costs, gross and net profit."""
    monthly_orders = max(0.0, float(daily_orders)) * OPERATING_DAYS_PER_MONTH
    revenue = monthly_orders * unit_price
    discount = ingredient_discount_rate(project, revenue)

    ingredients = revenue * project.ingredient_cost_ratio * (1.0 - discount)
    packaging = revenue * project.packaging_cost_ratio
    commission = revenue * project.commission_rate
    platform = revenue * project.platform_fee_rate
    variable_costs = {
        "ingredients": ingredients,
        "packaging": packaging,
        "commission": commission,
        "platform_fee": platform,
    }
    variable_total = sum(variable_costs.values())

    fixed_costs = fixed_cost_breakdown(project)
    fixed_total = sum(fixed_costs.values())

    gross_profit = revenue - ingredients - packaging
    gross_margin = gross_profit / revenue if revenue > 0 else 0.0
    net_profit = revenue - variable_total - fixed_total

    return {
        "monthly_orders": monthly_orders,
        "monthly_revenue": revenue,
        "ingredient_discount_rate": discount,
        "variable_costs": variable_costs,
        "variable_total": variable_total,
        "fixed_costs": fixed_costs,
        "fixed_total": fixed_total,
        "gross_profit": gross_profit,
        "gross_margin": gross_margin,
        "net_profit": net_profit,
    }


def category_contributions(project: Project, unit_price: float, discount: float) -> dict[str, float]:
    """Unit contribution per category, with category prices scaled so the mix averages to the unit price."""
    if not project.categories:
        return {}
    total_ratio = sum(max(0.0, float(r)) for r in project.categories.values())
    if total_ratio <= 0:
        return {}
    weighted_index = sum(
        max(0.0, float(r)) * DEFAULT_CATEGORY_PRICE_INDEX.get(name.lower(), 1.0)
        for name, r in project.categories.items()
    ) / total_ratio
    if weighted_index <= 0:
        return {}
    contributions: dict[str, float] = {}
    for name in project.categories:
        index = DEFAULT_CATEGORY_PRICE_INDEX.get(name.lower(), 1.0)
        category_price = unit_price * index / weighted_index
        contributions[name] = unit_contribution(project, category_price, discount)
    return contributions


def break_even_point(project: Project, unit_price: float, reference_daily_orders: float) -> dict[str, float]:
    """Break-even daily orders and monthly revenue. Returns NOT_PAID_BACK if contribution is not positive."""
    reference_revenue = max(0.0, reference_daily_orders) * OPERATING_DAYS_PER_MONTH * unit_price
    discount = ingredient_discount_rate(project, reference_revenue)
    contribution = unit_contribution(project, unit_price, discount)
    fixed_monthly = sum(fixed_cost_breakdown(project).values())
    if contribution <= 0 or unit_price <= 0:
        return {"break_even_daily_orders": NOT_PAID_BACK, "break_even_monthly_revenue": NOT_PAID_BACK}
    break_even_orders = fixed_monthly / (contribution * OPERATING_DAYS_PER_MONTH)
    return {
        "break_even_daily_orders": break_even_orders,
        "break_even_monthly_revenue": break_even_orders * OPERATING_DAYS_PER_MONTH * unit_price,
    }


def build_break_even_scenarios(project: Project, daily_orders: float,
                               unit_price: float) -> dict[str, Any]:
    """Monthly net profit under a range of daily order volumes, plus the break-even point."""
    be = break_even_point(project, unit_price, daily_orders)
    be_orders = be["break_even_daily_orders"]
    upper = max(float(daily_orders), 0.0) * 2.0
    if be_orders > 0:
        upper = max(upper, be_orders * 1.5)
    if upper <= 0:
        upper = 100.0
    scenarios: list[dict[str, float]] = []
    for step in range(BREAK_EVEN_STEPS + 1):
        orders = upper * step / BREAK_EVEN_STEPS
        financials = compute_monthly_financials(project, orders, unit_price)
        scenarios.append({"order_volume": round(orders, 2), "profit": round(financials["net_profit"], 2)})
    return {**be, "scenarios": scenarios}


def _profit_of(project: Project) -> float:
    prediction = predict_daily_orders(project)
    return float(analyze_costs_and_profits(project, prediction)["net_profit"])


def analyze_costs_and_profits(project: Project, prediction_results: dict[str, Any]) -> dict[str, Any]:
    """Analyze cost structure, margins, profit and payback for the predicted order volume.

    Returns:
        Dictionary with KPIs (no None values). ``payback_period_months`` equals
        NOT_PAID_BACK (-1.0) when the store never pays back under current assumptions.
    """
    orders = float(prediction_results.get("predicted_daily_orders", 0.0))
    unit_price = float(prediction_results.get(
        "customer_unit_price", project.avg_item_price * (1.0 - project.subsidy_rate)))

    financials = compute_monthly_financials(project, orders, unit_price)
    discount = financials["ingredient_discount_rate"]
    unit_contrib = unit_contribution(project, unit_price, discount)
    contribution_ratio = unit_contrib / unit_price if unit_price > 0 else 0.0

    net_profit = financials["net_profit"]
    if project.initial_investment <= 0:
        payback = 0.0
    elif net_profit > 0:
        payback = project.initial_investment / net_profit
    else:
        payback = NOT_PAID_BACK

    break_even = break_even_point(project, unit_price, orders)
    contributions = category_contributions(project, unit_price, discount)

    return {
        "predicted_daily_orders": round(orders, 2),
        "avg_item_price": round(unit_price, 2),
        "monthly_orders": round(financials["monthly_orders"], 2),
        "monthly_revenue": round(financials["monthly_revenue"], 2),
        "gross_profit_margin": round(financials["gross_margin"] * 100.0, 2),
        "net_profit": round(net_profit, 2),
        "payback_period_months": round(payback, 2),
        "unit_contribution": round(unit_contrib, 2),
        "contribution_margin_ratio": round(contribution_ratio * 100.0, 2),
        "ingredient_discount_rate": round(discount, 4),
        "fixed_costs": {k: round(v, 2) for k, v in financials["fixed_costs"].items()},
        "variable_costs": {k: round(v, 2) for k, v in financials["variable_costs"].items()},
        "category_contributions": {k: round(v, 2) for k, v in contributions.items()},
        "break_even_daily_orders": round(break_even["break_even_daily_orders"], 2),
        "break_even_monthly_revenue": round(break_even["break_even_monthly_revenue"], 2),
        "order_volume_curves": prediction_results.get("fluctuation_curves", {}),
    }


def _build_suggestions(project: Project, results: dict[str, Any],
                       impacts: list[tuple[str, float]]) -> list[str]:
    checks: list[str] = []
    revenue = float(results.get("monthly_revenue", 0.0))
    fixed = results.get("fixed_costs", {}) or {}
    gross_margin = float(results.get("gross_profit_margin", 0.0)) / 100.0
    payback = float(results.get("payback_period_months", NOT_PAID_BACK))

    ing_bench = BENCHMARKS["ingredient_cost_ratio"].value
    if project.ingredient_cost_ratio > ing_bench:
        checks.append(
            f"Ingredient cost ratio {project.ingredient_cost_ratio:.1%} exceeds the benchmark "
            f"{ing_bench:.1%}: tighten portioning, renegotiate supplier prices and reduce waste.")
    margin_bench = BENCHMARKS["gross_profit_margin"].value
    if gross_margin < margin_bench:
        checks.append(
            f"Gross profit margin {gross_margin:.1%} is below the benchmark {margin_bench:.1%}: "
            "review menu pricing and shift the product mix toward higher-contribution categories.")
    if revenue > 0:
        rent_share = float(fixed.get("rent", 0.0)) / revenue
        labor_share = float(fixed.get("core_labor", 0.0)) / revenue
        marketing_share = float(fixed.get("marketing", 0.0)) / revenue
        if rent_share > BENCHMARKS["rent_share"].value:
            checks.append(
                f"Rent takes {rent_share:.1%} of revenue (benchmark <= {BENCHMARKS['rent_share'].value:.0%}): "
                "renegotiate the lease or consider relocation.")
        if labor_share > BENCHMARKS["labor_share"].value:
            checks.append(
                f"Core labor takes {labor_share:.1%} of revenue (benchmark <= {BENCHMARKS['labor_share'].value:.0%}): "
                "optimize shift scheduling and labor productivity.")
        if marketing_share > BENCHMARKS["marketing_share"].value:
            checks.append(
                f"Marketing takes {marketing_share:.1%} of revenue (benchmark <= {BENCHMARKS['marketing_share'].value:.0%}): "
                "shift spending toward high-return promotions.")
    platform_share = project.commission_rate + project.platform_fee_rate
    if platform_share > 0.20:
        checks.append(
            f"Platform commission and fees total {platform_share:.1%} of order value: "
            "grow private-domain and self-ordering channels.")
    conv_bench = BENCHMARKS["conversion_rate"].value
    if project.conversion_rate < conv_bench:
        checks.append(
            f"Order conversion rate {project.conversion_rate:.1%} is below the benchmark {conv_bench:.1%}: "
            "improve storefront visibility, menu presentation and promotions.")
    if project.subsidy_rate > 0.10:
        checks.append(
            f"Platform subsidy rate {project.subsidy_rate:.1%} is high: "
            "limit subsidized items to protect margin.")
    if payback < 0:
        checks.append("The store does not pay back under current assumptions: "
                      "revisit the investment size or revenue assumptions.")
    elif payback > BENCHMARKS["payback_period_months"].value:
        checks.append(
            f"Payback period {payback:.1f} months exceeds the target "
            f"{BENCHMARKS['payback_period_months'].value:.0f} months: reduce capital expenditure or raise sales.")

    for label, impact in impacts[:2]:
        if abs(impact) > 0:
            checks.append(
                f"Key profit driver: {label} (a +10% change moves net profit by {impact:+.2f}%); "
                "monitor and manage it closely.")

    if not checks:
        return ["All key metrics are within benchmark ranges; keep monitoring monthly performance."]
    return checks[:MAX_SUGGESTIONS]


def perform_sensitivity_analysis(project: Project, analysis_results: dict[str, Any]) -> dict[str, Any]:
    """One-at-a-time sensitivity analysis and automatic improvement suggestions.

    Each factor is increased by 10%; the impact is the percentage change of monthly net profit
    relative to the baseline.

    Returns:
        {"suggestions": list[str], "sensitivity_analysis": list[(factor name, impact %)]}
        sorted by absolute impact, largest first.
    """
    base_net = analysis_results.get("net_profit")
    if base_net is None:
        base_net = _profit_of(project)
    base_net = float(base_net)
    scale = max(abs(base_net), 1.0)

    impacts: list[tuple[str, float]] = []
    for attribute, label in SENSITIVITY_FACTORS:
        value = float(getattr(project, attribute))
        if value == 0:
            impact = 0.0
        else:
            perturbed = replace(project, **{attribute: value * (1.0 + PERTURBATION)})
            impact = (_profit_of(perturbed) - base_net) / scale * 100.0
        impacts.append((label, round(impact, 2)))

    impacts.sort(key=lambda item: abs(item[1]), reverse=True)
    return {
        "suggestions": _build_suggestions(project, analysis_results, impacts),
        "sensitivity_analysis": impacts,
    }
