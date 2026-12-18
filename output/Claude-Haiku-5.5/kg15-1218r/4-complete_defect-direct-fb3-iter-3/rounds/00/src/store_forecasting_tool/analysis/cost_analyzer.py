"""Cost structure, contribution margin, break-even, profit and sensitivity analysis."""

from __future__ import annotations

import copy

from ..core.project_models import DAYS_PER_MONTH, INDUSTRY_BENCHMARKS, Project

DEPRECIATION_MONTHS = 36
MAX_PAYBACK_MONTHS = 999.0
UNREACHABLE_VALUE = 999999.0
SENSITIVITY_SHIFT = 0.10

# (monthly revenue threshold, ingredient discount) for bulk purchasing.
BULK_INGREDIENT_TIERS = ((500_000.0, 0.05), (250_000.0, 0.03))
# (monthly order threshold, platform fee relief) for delivery subsidy thresholds.
PLATFORM_FEE_RELIEF_TIERS = ((6_000.0, 0.10), (3_000.0, 0.05))
# Relative ingredient cost index by category.
CATEGORY_COST_INDEX = {"staple": 1.0, "side": 0.8, "beverage": 0.5}

SENSITIVITY_DRIVERS = (
    ("Daily order volume", None),
    ("Average item price", "avg_item_price"),
    ("Ingredient cost ratio", "ingredient_cost_ratio"),
    ("Packaging cost ratio", "packaging_cost_ratio"),
    ("Commission rate", "commission_rate"),
    ("Platform fee rate", "platform_fee_rate"),
    ("Monthly rent", "monthly_rent"),
    ("Monthly labor cost", "monthly_labor_cost"),
    ("Monthly marketing cost", "monthly_marketing_cost"),
)


def _tier_value(value: float, tiers) -> float:
    for threshold, rate in tiers:
        if value >= threshold:
            return rate
    return 0.0


def ingredient_discount(monthly_revenue: float) -> float:
    """Bulk purchasing discount on ingredient cost."""
    return _tier_value(monthly_revenue, BULK_INGREDIENT_TIERS)


def platform_fee_relief(monthly_orders: float) -> float:
    """Platform fee relief once order thresholds are reached."""
    return _tier_value(monthly_orders, PLATFORM_FEE_RELIEF_TIERS)


def _safe_div(numerator: float, denominator: float, default: float) -> float:
    if abs(denominator) < 1e-12:
        return default
    return numerator / denominator


def compute_monthly_structure(project: Project, daily_orders: float) -> dict:
    """Compute monthly revenue, fixed/variable costs, profit and break-even for a given daily order volume."""
    daily = max(float(daily_orders), 0.0)
    orders_month = daily * DAYS_PER_MONTH
    price = project.avg_item_price
    revenue = orders_month * price

    discount = ingredient_discount(revenue)
    relief = platform_fee_relief(orders_month)
    ingredient_ratio = project.ingredient_cost_ratio * (1.0 - discount)
    fee_ratio = project.platform_fee_rate * (1.0 - relief)

    ingredient_cost = revenue * ingredient_ratio
    packaging_cost = revenue * project.packaging_cost_ratio
    commission_cost = revenue * project.commission_rate
    platform_fee = revenue * fee_ratio
    variable_cost = ingredient_cost + packaging_cost + commission_cost + platform_fee

    depreciation = project.initial_investment / DEPRECIATION_MONTHS
    fixed_cost = (
        project.monthly_rent
        + project.monthly_labor_cost
        + project.monthly_marketing_cost
        + depreciation
    )

    gross_profit = revenue - variable_cost
    net_profit = gross_profit - fixed_cost
    gross_margin_pct = _safe_div(gross_profit, revenue, 0.0) * 100.0

    unit_contribution = price * (
        1.0
        - ingredient_ratio
        - project.packaging_cost_ratio
        - project.commission_rate
        - fee_ratio
    )
    breakeven_month_orders = _safe_div(fixed_cost, unit_contribution, UNREACHABLE_VALUE)
    if unit_contribution <= 0:
        breakeven_month_orders = UNREACHABLE_VALUE
    breakeven_daily = min(breakeven_month_orders / DAYS_PER_MONTH, UNREACHABLE_VALUE)

    return {
        "daily_orders": daily,
        "orders_per_month": orders_month,
        "revenue": revenue,
        "ingredient_cost": ingredient_cost,
        "packaging_cost": packaging_cost,
        "commission_cost": commission_cost,
        "platform_fee": platform_fee,
        "variable_cost": variable_cost,
        "rent": project.monthly_rent,
        "labor": project.monthly_labor_cost,
        "marketing": project.monthly_marketing_cost,
        "depreciation": depreciation,
        "fixed_cost": fixed_cost,
        "gross_profit": gross_profit,
        "gross_profit_margin": gross_margin_pct,
        "net_profit": net_profit,
        "unit_contribution": unit_contribution,
        "breakeven_daily_orders": breakeven_daily,
        "ingredient_discount": discount,
        "platform_fee_relief": relief,
    }


def category_contributions(project: Project, structure: dict) -> dict:
    """Unit contribution per order for each category, scaled by a category cost index."""
    price = project.avg_item_price
    discount = structure.get("ingredient_discount", 0.0)
    relief = structure.get("platform_fee_relief", 0.0)
    result: dict[str, float] = {}
    for name in project.categories:
        index = CATEGORY_COST_INDEX.get(name.strip().lower(), 1.0)
        ingredient_ratio = project.ingredient_cost_ratio * (1.0 - discount) * index
        fee_ratio = project.platform_fee_rate * (1.0 - relief)
        contribution = price * (
            1.0 - ingredient_ratio - project.packaging_cost_ratio - project.commission_rate - fee_ratio
        )
        result[name] = round(contribution, 2)
    return result


def _payback_months(investment: float, net_profit: float) -> float:
    if investment <= 0:
        return 0.0
    if net_profit <= 0:
        return MAX_PAYBACK_MONTHS
    return min(investment / net_profit, MAX_PAYBACK_MONTHS)


def analyze_costs_and_profits(project: Project, prediction_results: dict) -> dict:
    """Produce KPIs: daily orders, price, gross margin, net profit and payback period."""
    daily_orders = max(float(prediction_results["predicted_daily_orders"]), 0.0)
    structure = compute_monthly_structure(project, daily_orders)
    payback = _payback_months(project.initial_investment, structure["net_profit"])
    customer_price = float(prediction_results.get("customer_unit_price", project.avg_item_price))

    return {
        "predicted_daily_orders": round(daily_orders, 2),
        "customer_unit_price": round(customer_price, 2),
        "avg_item_price": round(project.avg_item_price, 2),
        "gross_profit_margin": round(structure["gross_profit_margin"], 2),
        "net_profit": round(structure["net_profit"], 2),
        "payback_period_months": round(payback, 2),
        "pays_back": bool(payback < MAX_PAYBACK_MONTHS),
        "monthly_revenue": round(structure["revenue"], 2),
        "monthly_variable_cost": round(structure["variable_cost"], 2),
        "monthly_fixed_cost": round(structure["fixed_cost"], 2),
        "unit_contribution": round(structure["unit_contribution"], 2),
        "breakeven_daily_orders": round(structure["breakeven_daily_orders"], 2),
        "cost_structure": structure,
        "category_contributions": category_contributions(project, structure),
    }


def _net_profit_for(project: Project, daily: float, field: str | None = None, factor: float = 1.0) -> float:
    scenario = copy.copy(project)
    if field is not None:
        setattr(scenario, field, float(getattr(project, field)) * factor)
    return compute_monthly_structure(scenario, daily)["net_profit"]


def _build_suggestions(project: Project, analysis_results: dict, ranking: list) -> list[str]:
    daily = float(analysis_results["predicted_daily_orders"])
    structure = analysis_results.get("cost_structure") or compute_monthly_structure(project, daily)
    suggestions: list[str] = []

    net = float(analysis_results.get("net_profit", structure["net_profit"]))
    if net <= 0:
        suggestions.append(
            "Monthly net profit is negative: reassess rent, labor and marketing budgets, "
            "or raise order volume before committing capital."
        )

    payback = float(analysis_results.get("payback_period_months", MAX_PAYBACK_MONTHS))
    if payback >= MAX_PAYBACK_MONTHS:
        suggestions.append(
            "The initial investment is not recovered under current assumptions; "
            "renegotiate the lease or reduce the investment scope."
        )
    elif payback > 24:
        suggestions.append(
            f"Payback period of {payback:.1f} months exceeds the 24-month target; "
            "consider cutting fixed costs or lifting conversion."
        )

    revenue = structure["revenue"]
    if revenue > 0:
        low, high = INDUSTRY_BENCHMARKS["rent_cost_ratio"]
        rent_ratio = project.monthly_rent / revenue
        if rent_ratio > high:
            suggestions.append(
                f"Rent is {rent_ratio:.1%} of revenue (benchmark <= {high:.0%}); "
                "negotiate rent or seek a lower-cost location."
            )
        low, high = INDUSTRY_BENCHMARKS["labor_cost_ratio"]
        labor_ratio = project.monthly_labor_cost / revenue
        if labor_ratio > high:
            suggestions.append(
                f"Labor is {labor_ratio:.1%} of revenue (benchmark <= {high:.0%}); "
                "optimize staffing schedules and peak-hour coverage."
            )

    low, high = INDUSTRY_BENCHMARKS["ingredient_cost_ratio"]
    if project.ingredient_cost_ratio > high:
        suggestions.append(
            f"Ingredient cost ratio {project.ingredient_cost_ratio:.0%} is above the benchmark "
            f"({high:.0%}); pursue bulk purchasing and tighter portion control."
        )
    low, high = INDUSTRY_BENCHMARKS["conversion_rate"]
    if project.conversion_rate < low:
        suggestions.append(
            f"Conversion rate {project.conversion_rate:.0%} is below the benchmark ({low:.0%}); "
            "improve menu presentation and storefront visibility."
        )
    if structure["breakeven_daily_orders"] >= UNREACHABLE_VALUE:
        suggestions.append("Break-even is unreachable with the current unit contribution; revisit pricing.")
    elif structure["breakeven_daily_orders"] > daily > 0:
        suggestions.append(
            f"Predicted orders ({daily:.1f}/day) are below break-even "
            f"({structure['breakeven_daily_orders']:.1f}/day)."
        )

    if ranking:
        suggestions.append(
            f"Most sensitive driver: {ranking[0][0]}; monitor and manage it closely."
        )
    if not suggestions:
        suggestions.append("Operating indicators are within benchmark ranges.")
    return suggestions


def perform_sensitivity_analysis(project: Project, analysis_results: dict) -> dict:
    """Rank drivers by monthly net profit swing under a +/-10% change, and generate suggestions."""
    daily = max(float(analysis_results["predicted_daily_orders"]), 0.0)
    ranking: list[tuple[str, float]] = []
    for label, field in SENSITIVITY_DRIVERS:
        if field is None:
            up = _net_profit_for(project, daily * (1.0 + SENSITIVITY_SHIFT))
            down = _net_profit_for(project, daily * (1.0 - SENSITIVITY_SHIFT))
        else:
            up = _net_profit_for(project, daily, field, 1.0 + SENSITIVITY_SHIFT)
            down = _net_profit_for(project, daily, field, 1.0 - SENSITIVITY_SHIFT)
        ranking.append((label, float(round(abs(up - down), 2))))
    ranking.sort(key=lambda item: item[1], reverse=True)

    return {
        "suggestions": _build_suggestions(project, analysis_results, ranking),
        "sensitivity_analysis": ranking,
    }
