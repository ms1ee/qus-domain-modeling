"""Cost structure, profitability, break-even and sensitivity analysis."""

from __future__ import annotations

from dataclasses import replace
from typing import Dict, List, Tuple

from ..core.project_models import Project
from ..core.validation import BENCHMARKS_BY_NAME
from .prediction_engine import predict_daily_orders

DAYS_PER_MONTH = 30
EQUIPMENT_SHARE_OF_INVESTMENT = 0.6
EQUIPMENT_LIFE_MONTHS = 60
MAX_SUGGESTIONS = 5

# (threshold, discount) sorted by threshold descending.
INGREDIENT_BULK_DISCOUNT_TIERS: Tuple[Tuple[float, float], ...] = (
    (300000.0, 0.05),
    (150000.0, 0.02),
)
# (daily orders threshold, platform fee reduction) sorted descending.
DELIVERY_SUBSIDY_TIERS: Tuple[Tuple[float, float], ...] = (
    (300.0, 0.02),
    (150.0, 0.01),
)

CATEGORY_PRICE_INDEX: Dict[str, float] = {}
CATEGORY_COST_INDEX: Dict[str, float] = {}

SENSITIVITY_STEP = 0.10

# Parameters in the fixed order in which they are entered.
PARAMETER_ORDER = (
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
    "initial_investment",
)


def _tier_value(value: float, tiers: Tuple[Tuple[float, float], ...]) -> float:
    for threshold, rate in tiers:
        if value >= threshold:
            return rate
    return 0.0


def _financials(project: Project, prediction_results: dict) -> dict:
    orders_daily = max(0.0, float(prediction_results["predicted_daily_orders"]))
    price = float(prediction_results.get("customer_unit_price", project.avg_item_price))

    monthly_orders = orders_daily * DAYS_PER_MONTH
    revenue = monthly_orders * price

    ingredient_discount = _tier_value(revenue, INGREDIENT_BULK_DISCOUNT_TIERS)
    fee_reduction = _tier_value(orders_daily, DELIVERY_SUBSIDY_TIERS)
    platform_fee_rate = max(0.0, project.platform_fee_rate - fee_reduction)

    ingredient_rate = project.ingredient_cost_ratio * (1.0 - ingredient_discount)
    packaging_rate = project.packaging_cost_ratio
    commission_rate = project.commission_rate
    variable_rate = ingredient_rate + packaging_rate + commission_rate + platform_fee_rate

    variable_costs = {
        "ingredients": revenue * ingredient_rate,
        "packaging": revenue * packaging_rate,
        "commission": revenue * commission_rate,
        "platform_fees": revenue * platform_fee_rate,
    }
    depreciation = project.initial_investment * EQUIPMENT_SHARE_OF_INVESTMENT / EQUIPMENT_LIFE_MONTHS
    fixed_costs = {
        "rent": project.monthly_rent,
        "core_labor": project.monthly_labor_cost,
        "marketing": project.monthly_marketing_cost,
        "equipment_depreciation": depreciation,
    }
    variable_total = sum(variable_costs.values())
    fixed_total = sum(fixed_costs.values())

    gross_profit = revenue - variable_costs["ingredients"] - variable_costs["packaging"]
    gross_margin = gross_profit / revenue if revenue > 0 else 0.0
    net_profit = revenue - variable_total - fixed_total

    contribution_per_order = price * (1.0 - variable_rate)
    daily_fixed_cost = fixed_total / DAYS_PER_MONTH
    if contribution_per_order > 0:
        break_even_daily = daily_fixed_cost / contribution_per_order
        break_even_revenue = break_even_daily * DAYS_PER_MONTH * price
    else:
        break_even_daily = -1.0
        break_even_revenue = -1.0
    if break_even_daily >= 0 and orders_daily > 0:
        margin_of_safety = (orders_daily - break_even_daily) / orders_daily
    else:
        margin_of_safety = 0.0

    cash_flow = net_profit + depreciation
    if project.initial_investment <= 0:
        payback = 0.0
    elif cash_flow > 0:
        payback = project.initial_investment / cash_flow
    else:
        payback = -1.0

    categories_total = sum(project.categories.values()) or 1.0
    category_contributions: List[dict] = []
    for name, ratio in project.categories.items():
        cost_index = CATEGORY_COST_INDEX.get(name, 1.0)
        category_price = price * CATEGORY_PRICE_INDEX.get(name, 1.0)
        category_variable = min(0.999, variable_rate + ingredient_rate * (cost_index - 1.0))
        category_variable = max(0.0, category_variable)
        category_contributions.append(
            {
                "name": name,
                "share": ratio / categories_total,
                "unit_price": category_price,
                "unit_contribution": category_price * (1.0 - category_variable),
                "margin_rate": 1.0 - category_variable,
            }
        )

    return {
        "predicted_daily_orders": orders_daily,
        "avg_item_price": price,
        "list_item_price": float(project.avg_item_price),
        "monthly_orders": monthly_orders,
        "monthly_revenue": revenue,
        "gross_profit_margin": gross_margin,
        "gross_profit": gross_profit,
        "net_profit": net_profit,
        "payback_period_months": payback,
        "monthly_variable_cost": variable_total,
        "monthly_fixed_cost": fixed_total,
        "variable_cost_breakdown": variable_costs,
        "fixed_cost_breakdown": fixed_costs,
        "variable_cost_rate": variable_rate,
        "daily_fixed_cost": daily_fixed_cost,
        "contribution_per_order": contribution_per_order,
        "break_even_daily_orders": break_even_daily,
        "break_even_monthly_revenue": break_even_revenue,
        "margin_of_safety": margin_of_safety,
        "labor_cost_ratio": (fixed_costs["core_labor"] / revenue) if revenue > 0 else 0.0,
        "rent_cost_ratio": (fixed_costs["rent"] / revenue) if revenue > 0 else 0.0,
        "marketing_cost_ratio": (fixed_costs["marketing"] / revenue) if revenue > 0 else 0.0,
        "channel_cost_ratio": (variable_costs["commission"] + variable_costs["platform_fees"]) / revenue
        if revenue > 0
        else 0.0,
        "ingredient_discount_rate": ingredient_discount,
        "platform_fee_rate_effective": platform_fee_rate,
        "category_contributions": category_contributions,
    }


def analyze_costs_and_profits(project: Project, prediction_results: dict) -> dict:
    """Compute monthly P&L, KPIs, payback and break-even figures.

    Monetary values are monthly unless the key says otherwise. A payback
    period of -1.0 means the store never pays back under current assumptions;
    a break-even value of -1.0 means contribution per order is not positive.
    """
    return _financials(project, prediction_results)


def build_break_even_curve(analysis_results: dict, max_daily_orders: float = None, points: int = 60) -> dict:
    """Daily revenue and total cost across a range of order volumes."""
    price = float(analysis_results["avg_item_price"])
    variable_rate = float(analysis_results["variable_cost_rate"])
    daily_fixed = float(analysis_results["daily_fixed_cost"])
    predicted = float(analysis_results["predicted_daily_orders"])
    break_even = float(analysis_results["break_even_daily_orders"])

    if max_daily_orders is None:
        candidates = [predicted * 1.5, 1.0]
        if break_even > 0:
            candidates.append(break_even * 1.5)
        max_daily_orders = max(candidates)

    points = max(2, int(points))
    step = max_daily_orders / (points - 1)
    orders = [i * step for i in range(points)]
    revenue = [x * price for x in orders]
    total_cost = [daily_fixed + r * variable_rate for r in revenue]
    return {
        "daily_orders": orders,
        "revenue": revenue,
        "total_cost": total_cost,
        "break_even_daily_orders": break_even,
    }


def _net_profit_for(project: Project) -> float:
    prediction = predict_daily_orders(project)
    return float(analyze_costs_and_profits(project, prediction)["net_profit"])


def perform_sensitivity_analysis(project: Project, analysis_results: dict) -> dict:
    """Measure the impact of a 10% change of each parameter on monthly net profit.

    ``sensitivity_analysis`` is returned as (parameter name, impact) pairs
    ranked by degree of impact (largest first). Impact is
    |change in net profit| divided by max(|baseline net profit|, 1).
    """
    baseline = analyze_costs_and_profits(project, predict_daily_orders(project))
    base_net = float(baseline["net_profit"])
    denominator = max(abs(base_net), 1.0)

    sensitivity: List[Tuple[str, float]] = []
    for name in PARAMETER_ORDER:
        original = float(getattr(project, name))
        if original == 0:
            sensitivity.append((name, 0.0))
            continue
        changed = replace(project, **{name: original * (1.0 + SENSITIVITY_STEP)})
        delta = _net_profit_for(changed) - base_net
        sensitivity.append((name, abs(delta) / denominator))

    metrics = dict(baseline)
    metrics.update(analysis_results)
    ranking = sorted(sensitivity, key=lambda item: item[1], reverse=True)
    suggestions = _build_suggestions(metrics, ranking)

    return {
        "suggestions": suggestions,
        "sensitivity_analysis": ranking,
    }


def _build_suggestions(metrics: dict, ranking: List[Tuple[str, float]]) -> List[str]:
    issues: List[str] = []

    gross_margin = float(metrics["gross_profit_margin"])
    gross_bench = BENCHMARKS_BY_NAME["gross_profit_margin"].industry_value
    if gross_margin < gross_bench:
        issues.append(
            f"Gross margin is {gross_margin:.1%}, below the {gross_bench:.0%} benchmark: renegotiate "
            "ingredient and packaging supply, expand bulk-purchasing tiers and tighten portion control."
        )

    rent_ratio = float(metrics.get("rent_cost_ratio", 0.0))
    rent_bench = BENCHMARKS_BY_NAME["rent_cost_ratio"].industry_value
    if rent_ratio > rent_bench:
        issues.append(
            f"Rent takes {rent_ratio:.1%} of revenue (benchmark {rent_bench:.0%}): renegotiate the lease "
            "or raise sales density to dilute occupancy cost."
        )

    labor_ratio = float(metrics.get("labor_cost_ratio", 0.0))
    labor_bench = BENCHMARKS_BY_NAME["labor_cost_ratio"].industry_value
    if labor_ratio > labor_bench:
        issues.append(
            f"Core labour costs are {labor_ratio:.1%} of revenue (benchmark {labor_bench:.0%}): schedule "
            "shifts against the weekday/weekend/holiday demand curve to reduce idle hours."
        )

    channel_ratio = float(metrics.get("channel_cost_ratio", 0.0))
    if channel_ratio > 0.25:
        issues.append(
            f"Commission and platform fees absorb {channel_ratio:.1%} of revenue: push direct ordering "
            "channels and negotiate lower platform commission."
        )

    break_even = float(metrics["break_even_daily_orders"])
    predicted = float(metrics["predicted_daily_orders"])
    if break_even < 0:
        issues.append(
            "Contribution per order is not positive: revise pricing or reduce variable cost ratios "
            "before expanding volume."
        )
    elif predicted < break_even:
        issues.append(
            f"Forecast of {predicted:.1f} orders/day is below break-even of {break_even:.1f} orders/day: "
            "invest in traffic and conversion to close the gap."
        )
    elif float(metrics.get("margin_of_safety", 0.0)) < 0.2:
        issues.append(
            f"Margin of safety is only {float(metrics.get('margin_of_safety', 0.0)):.1%}: build "
            "contingency plans for order volume shortfalls."
        )

    payback = float(metrics["payback_period_months"])
    if payback < 0 or payback > 36:
        issues.append(
            "Investment payback exceeds 36 months or is not recovered: reduce initial investment "
            "or improve monthly cash flow."
        )

    if ranking:
        top_name, top_impact = ranking[0]
        issues.append(
            f"Prioritise management of '{top_name}', the most sensitive profitability driver "
            f"(impact {top_impact:.1%} for a 10% change)."
        )

    generic = [
        "Use the weekday, weekend and holiday volume curves to plan staffing and ingredient purchasing.",
        "Review the category mix and shift proportions toward higher-margin categories.",
        "Track the demand lift from platform subsidies against the price reduction to keep subsidised campaigns profitable.",
    ]

    suggestions = issues + generic
    return suggestions[:MAX_SUGGESTIONS]
