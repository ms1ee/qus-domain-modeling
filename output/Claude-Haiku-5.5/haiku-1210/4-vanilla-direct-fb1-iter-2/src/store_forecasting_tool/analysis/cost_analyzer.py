"""Cost structure, contribution margin, break-even, profit and sensitivity analysis."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from ..core.project_models import Project
from .prediction_engine import predict_daily_orders

DAYS_PER_MONTH = 30
EQUIPMENT_SHARE_OF_INVESTMENT = 0.4
DEPRECIATION_MONTHS = 60
# (monthly revenue threshold, ingredient discount rate) for bulk purchasing tiers
INGREDIENT_DISCOUNT_TIERS: tuple[tuple[float, float], ...] = (
    (0.0, 0.0),
    (150_000.0, 0.03),
    (300_000.0, 0.06),
)
# Delivery subsidy reward: earned when daily orders reach the threshold
DELIVERY_SUBSIDY_THRESHOLD_ORDERS = 150
DELIVERY_SUBSIDY_PER_ORDER = 1.5
PAYBACK_CAP_MONTHS = 999.0
BREAK_EVEN_CAP_ORDERS = 999_999.0
SENSITIVITY_SHIFT = 0.10
BENCHMARK_RENT_RATIO = 0.12
BENCHMARK_LABOR_RATIO = 0.30
BENCHMARK_MARKETING_RATIO = 0.06
BENCHMARK_PLATFORM_RATIO = 0.20
BENCHMARK_GROSS_MARGIN = 0.55
BENCHMARK_PAYBACK_MONTHS = 36.0

CATEGORY_PRICE_MULTIPLIERS: dict[str, float] = {
    "staple": 1.0,
    "main": 1.0,
    "set": 1.3,
    "combo": 1.3,
    "snack": 0.6,
    "drink": 0.5,
    "beverage": 0.5,
    "dessert": 0.8,
}

# Sensitivity factors: (display name, Project fields scaled together)
SENSITIVITY_FACTORS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("Average item price", ("avg_item_price",)),
    ("Daily customer exposure", ("daily_customers",)),
    ("In-store conversion rate", ("conversion_rate",)),
    ("Ingredient cost ratio", ("ingredient_cost_ratio",)),
    ("Packaging cost ratio", ("packaging_cost_ratio",)),
    ("Monthly rent", ("monthly_rent",)),
    ("Monthly labor cost", ("monthly_labor_cost",)),
    ("Monthly marketing cost", ("monthly_marketing_cost",)),
    ("Platform commission rate", ("commission_rate",)),
    ("Platform fee rate", ("platform_fee_rate",)),
    ("Platform subsidy rate", ("platform_subsidy_rate",)),
    ("Price elasticity", ("price_elasticity",)),
    ("Category influence factor", ("category_influence_factor",)),
)


def _lookup(table: dict[str, float], name: Any, default: float) -> float:
    key = str(name or "").strip().lower()
    if key in table:
        return table[key]
    for known, value in table.items():
        if known in key:
            return value
    return default


def _safe_float(value: Any, default: float = 0.0) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    return number if number == number else default  # NaN guard


def _ingredient_discount(monthly_revenue: float) -> float:
    discount = 0.0
    for threshold, rate in INGREDIENT_DISCOUNT_TIERS:
        if monthly_revenue >= threshold:
            discount = rate
    return discount


def calculate_monthly_financials(project: Project, daily_orders: float) -> dict[str, float]:
    """Compute the monthly revenue, fixed/variable costs and profit for a daily order volume."""
    orders = max(_safe_float(daily_orders), 0.0)
    price = max(_safe_float(project.avg_item_price), 0.0)

    daily_revenue = orders * price
    monthly_revenue = daily_revenue * DAYS_PER_MONTH

    discount = _ingredient_discount(monthly_revenue)
    ingredient = monthly_revenue * _safe_float(project.ingredient_cost_ratio) * (1.0 - discount)
    packaging = monthly_revenue * _safe_float(project.packaging_cost_ratio)
    commission = monthly_revenue * _safe_float(project.commission_rate)
    platform_fee = monthly_revenue * _safe_float(project.platform_fee_rate)
    variable_cost = ingredient + packaging + commission + platform_fee

    subsidy_income = 0.0
    if orders >= DELIVERY_SUBSIDY_THRESHOLD_ORDERS:
        subsidy_income = orders * DAYS_PER_MONTH * DELIVERY_SUBSIDY_PER_ORDER

    investment = max(_safe_float(project.initial_investment), 0.0)
    depreciation = investment * EQUIPMENT_SHARE_OF_INVESTMENT / DEPRECIATION_MONTHS
    rent = _safe_float(project.monthly_rent)
    labor = _safe_float(project.monthly_labor_cost)
    marketing = _safe_float(project.monthly_marketing_cost)
    fixed_cost = rent + labor + marketing + depreciation

    gross_profit = monthly_revenue - ingredient - packaging
    gross_margin = gross_profit / monthly_revenue if monthly_revenue > 0 else 0.0
    contribution = monthly_revenue - variable_cost
    net_profit = contribution + subsidy_income - fixed_cost
    total_cost = variable_cost + fixed_cost - subsidy_income

    return {
        "daily_orders": orders,
        "daily_revenue": daily_revenue,
        "monthly_revenue": monthly_revenue,
        "ingredient_discount": discount,
        "ingredient_cost": ingredient,
        "packaging_cost": packaging,
        "commission_cost": commission,
        "platform_fee": platform_fee,
        "variable_cost": variable_cost,
        "rent": rent,
        "labor": labor,
        "marketing": marketing,
        "depreciation": depreciation,
        "fixed_cost": fixed_cost,
        "delivery_subsidy_income": subsidy_income,
        "gross_profit": gross_profit,
        "gross_profit_margin": gross_margin,
        "contribution_margin": contribution,
        "net_profit": net_profit,
        "total_cost": total_cost,
    }


def _break_even_orders(project: Project, reference_orders: float) -> float:
    """Smallest daily order volume at which monthly net profit becomes non-negative."""
    limit = max(reference_orders * 4.0, 500.0)
    step = 0.5
    volume = 0.0
    while volume <= limit:
        if volume > 0 and calculate_monthly_financials(project, volume)["net_profit"] >= 0:
            return round(volume, 2)
        volume += step
    return BREAK_EVEN_CAP_ORDERS


def _payback_months(investment: float, net_profit: float) -> float:
    if investment <= 0:
        return 0.0
    if net_profit <= 0:
        return PAYBACK_CAP_MONTHS
    return min(investment / net_profit, PAYBACK_CAP_MONTHS)


def _category_unit_contributions(
    project: Project, unit_variable_cost: float
) -> dict[str, float]:
    categories = project.categories or {}
    price = max(_safe_float(project.avg_item_price), 0.0)
    total = sum(max(0.0, _safe_float(ratio)) for ratio in categories.values())
    if total <= 0 or price <= 0:
        return {}
    weighted_multiplier = sum(
        max(0.0, _safe_float(ratio)) * _lookup(CATEGORY_PRICE_MULTIPLIERS, name, 1.0)
        for name, ratio in categories.items()
    ) / total
    variable_ratio = unit_variable_cost / price
    contributions: dict[str, float] = {}
    for name in categories:
        multiplier = _lookup(CATEGORY_PRICE_MULTIPLIERS, name, 1.0)
        category_price = price * multiplier / weighted_multiplier
        contributions[name] = round(category_price * (1.0 - variable_ratio), 2)
    return contributions


def analyze_costs_and_profits(project: Project, prediction_results: dict) -> dict:
    """Analyse cost structure and profitability for the predicted order volume."""
    daily_orders = _safe_float(prediction_results.get("predicted_daily_orders"), 0.0)
    financials = calculate_monthly_financials(project, daily_orders)

    price = max(_safe_float(project.avg_item_price), 0.0)
    subsidy_rate = _safe_float(project.platform_subsidy_rate)
    monthly_orders = daily_orders * DAYS_PER_MONTH
    monthly_revenue = financials["monthly_revenue"]

    unit_variable = financials["variable_cost"] / monthly_orders if monthly_orders > 0 else 0.0
    unit_contribution = price - unit_variable
    contribution_ratio = (
        financials["contribution_margin"] / monthly_revenue if monthly_revenue > 0 else 0.0
    )
    net_profit = financials["net_profit"]
    payback = _payback_months(_safe_float(project.initial_investment), net_profit)
    break_even = _break_even_orders(project, daily_orders)
    safety_margin = (
        (daily_orders - break_even) / daily_orders
        if daily_orders > 0 and break_even < BREAK_EVEN_CAP_ORDERS
        else 0.0
    )

    return {
        "predicted_daily_orders": round(daily_orders, 2),
        "avg_item_price": round(price, 2),
        "customer_unit_price": round(price * (1.0 - subsidy_rate), 2),
        "gross_profit_margin": round(financials["gross_profit_margin"], 4),
        "net_profit": round(net_profit, 2),
        "payback_period_months": round(payback, 2),
        "monthly_revenue": round(monthly_revenue, 2),
        "monthly_variable_cost": round(financials["variable_cost"], 2),
        "monthly_fixed_cost": round(financials["fixed_cost"], 2),
        "monthly_gross_profit": round(financials["gross_profit"], 2),
        "monthly_delivery_subsidy_income": round(financials["delivery_subsidy_income"], 2),
        "monthly_contribution_margin": round(financials["contribution_margin"], 2),
        "contribution_margin_ratio": round(contribution_ratio, 4),
        "unit_variable_cost": round(unit_variable, 2),
        "unit_contribution": round(unit_contribution, 2),
        "break_even_daily_orders": round(break_even, 2),
        "safety_margin_ratio": round(safety_margin, 4),
        "ingredient_discount": financials["ingredient_discount"],
        "category_contribution": _category_unit_contributions(project, unit_variable),
        "cost_breakdown": {
            "fixed": {
                "rent": round(financials["rent"], 2),
                "labor": round(financials["labor"], 2),
                "marketing": round(financials["marketing"], 2),
                "equipment_depreciation": round(financials["depreciation"], 2),
            },
            "variable": {
                "ingredient": round(financials["ingredient_cost"], 2),
                "packaging": round(financials["packaging_cost"], 2),
                "platform_commission": round(financials["commission_cost"], 2),
                "platform_fee": round(financials["platform_fee"], 2),
            },
        },
    }


def _project_net_profit(project: Project) -> float:
    orders = predict_daily_orders(project)["predicted_daily_orders"]
    return calculate_monthly_financials(project, orders)["net_profit"]


def _scaled_project(project: Project, fields: tuple[str, ...], factor: float) -> Project:
    changes = {}
    for field_name in fields:
        changes[field_name] = float(getattr(project, field_name)) * factor
    return replace(project, **changes)


def _build_suggestions(
    project: Project, analysis: dict, ranking: list[tuple[str, float]]
) -> list[str]:
    candidates: list[tuple[float, str]] = []
    revenue = _safe_float(analysis.get("monthly_revenue"))
    net = _safe_float(analysis.get("net_profit"))
    payback = _safe_float(analysis.get("payback_period_months"))
    gross_margin = _safe_float(analysis.get("gross_profit_margin"))
    safety = _safe_float(analysis.get("safety_margin_ratio"))
    orders = _safe_float(analysis.get("predicted_daily_orders"))
    break_even = _safe_float(analysis.get("break_even_daily_orders"), BREAK_EVEN_CAP_ORDERS)

    if net < 0:
        candidates.append((100.0, (
            f"Monthly net profit is negative ({net:,.0f}). Prioritise raising daily order volume "
            "and in-store conversion, and cut fixed costs before expanding."
        )))
    if payback >= BENCHMARK_PAYBACK_MONTHS:
        candidates.append((80.0, (
            f"Payback period of {payback:.1f} months exceeds the {BENCHMARK_PAYBACK_MONTHS:.0f}-month "
            "benchmark. Review the initial investment (equipment scope) or raise contribution margin."
        )))
    if orders > 0 and break_even < BREAK_EVEN_CAP_ORDERS and safety < 0.2:
        candidates.append((70.0, (
            f"Forecast volume is only {safety:.0%} above break-even ({break_even:.1f} orders/day). "
            "Invest in exposure (delivery-platform visibility, local promotions) to widen the buffer."
        )))
    if revenue > 0:
        labor_ratio = project.monthly_labor_cost / revenue
        rent_ratio = project.monthly_rent / revenue
        marketing_ratio = project.monthly_marketing_cost / revenue
        platform_ratio = project.commission_rate + project.platform_fee_rate
        if labor_ratio > BENCHMARK_LABOR_RATIO:
            candidates.append((65.0, (
                f"Labor cost is {labor_ratio:.0%} of revenue (benchmark {BENCHMARK_LABOR_RATIO:.0%}). "
                "Align shift scheduling with the weekday, weekend and holiday order curves."
            )))
        if rent_ratio > BENCHMARK_RENT_RATIO:
            candidates.append((60.0, (
                f"Rent is {rent_ratio:.0%} of revenue (benchmark {BENCHMARK_RENT_RATIO:.0%}). "
                "Renegotiate the lease or consider a smaller unit with comparable traffic."
            )))
        if platform_ratio > BENCHMARK_PLATFORM_RATIO:
            candidates.append((55.0, (
                f"Platform commission and fees take {platform_ratio:.0%} of revenue. "
                "Grow private-domain ordering and self-delivery channels."
            )))
        if marketing_ratio > BENCHMARK_MARKETING_RATIO:
            candidates.append((50.0, (
                f"Marketing spend is {marketing_ratio:.0%} of revenue (benchmark {BENCHMARK_MARKETING_RATIO:.0%}). "
                "Track ROI per campaign and reallocate budget to the best performers."
            )))
    if gross_margin < BENCHMARK_GROSS_MARGIN:
        candidates.append((58.0, (
            f"Gross profit margin is {gross_margin:.0%}, below the {BENCHMARK_GROSS_MARGIN:.0%} benchmark. "
            "Negotiate bulk ingredient purchasing to reach the next discount tier and reduce waste."
        )))
    if ranking:
        top_name, top_value = ranking[0]
        candidates.append((45.0, (
            f"'{top_name}' is the most sensitive profit driver (swing {top_value:,.0f}/month for +/-10%). "
            "Place it under the closest monitoring."
        )))
    categories = analysis.get("category_contribution") or {}
    if len(categories) > 1:
        weakest = min(categories, key=lambda key: categories[key])
        candidates.append((40.0, (
            f"Category '{weakest}' has the lowest unit contribution ({categories[weakest]:.2f}). "
            "Review its pricing or reduce its share of the menu mix."
        )))

    fallbacks = [
        (10.0, "Plan staffing and inventory around the weekend and holiday demand peaks shown in the time-period curves."),
        (9.0, "Review the platform subsidy rate regularly: the price-elasticity model shows how each subsidy point changes demand."),
        (8.0, "Set up monthly tracking of order volume, unit price and gross margin against the forecast to detect deviations early."),
        (7.0, "Use the bulk-purchase and delivery-subsidy thresholds as operating targets for the store team."),
    ]
    candidates.extend(fallbacks)
    candidates.sort(key=lambda item: item[0], reverse=True)
    return [text for _, text in candidates[:5]]


def perform_sensitivity_analysis(project: Project, analysis_results: dict) -> dict:
    """Rank profit drivers by impact and generate improvement suggestions.

    Returns:
      "sensitivity_analysis": list of (factor name, impact) pairs sorted by impact (descending),
                              where impact is the net profit swing for a +/-10% change.
      "suggestions": 3-5 actionable improvement suggestions.
    """
    full = {
        **analyze_costs_and_profits(project, predict_daily_orders(project)),
        **(analysis_results or {}),
    }

    ranking: list[tuple[str, float]] = []
    for display_name, fields in SENSITIVITY_FACTORS:
        high = _project_net_profit(_scaled_project(project, fields, 1.0 + SENSITIVITY_SHIFT))
        low = _project_net_profit(_scaled_project(project, fields, 1.0 - SENSITIVITY_SHIFT))
        ranking.append((display_name, round(abs(high - low), 2)))
    ranking.sort(key=lambda item: item[1], reverse=True)

    suggestions = _build_suggestions(project, full, ranking)
    return {
        "sensitivity_analysis": ranking,
        "suggestions": suggestions,
    }
