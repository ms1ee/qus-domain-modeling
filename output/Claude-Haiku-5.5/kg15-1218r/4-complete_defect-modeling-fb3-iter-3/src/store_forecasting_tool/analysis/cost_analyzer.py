"""Cost structure, contribution margin, break-even, payback and sensitivity analysis."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

from ..core.project_models import Project
from .prediction_engine import predict_daily_orders

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36
NEVER_PAYBACK_MONTHS = 999.0
NEVER_BREAK_EVEN_ORDERS = 1_000_000.0
SENSITIVITY_SHOCK = 0.10
PAYBACK_TARGET_MONTHS = 24.0
GROSS_MARGIN_TARGET_PCT = 60.0
LABOR_RATIO_CEILING_PCT = 25.0
RENT_RATIO_CEILING_PCT = 10.0
VARIABLE_RATIO_CEILING_PCT = 65.0
SUBSIDY_WARNING_RATE = 0.10

# Tiered cost structure: (monthly revenue threshold, ingredient discount rate, description)
INGREDIENT_COST_TIERS: Tuple[Tuple[float, float, str], ...] = (
    (0.0, 0.00, "Standard purchasing: no bulk discount"),
    (150_000.0, 0.03, "Bulk purchasing tier: 3% ingredient discount"),
    (300_000.0, 0.05, "Bulk purchasing tier: 5% ingredient discount"),
)

# (label, Project attribute, is_ratio)
SENSITIVITY_FACTORS: Tuple[Tuple[str, str, bool], ...] = (
    ("Customer unit price", "avg_item_price", False),
    ("Daily customer traffic", "daily_customers", False),
    ("In-store conversion rate", "conversion_rate", True),
    ("Ingredient cost ratio", "ingredient_cost_ratio", True),
    ("Packaging cost ratio", "packaging_cost_ratio", True),
    ("Delivery commission rate", "commission_rate", True),
    ("Platform fee rate", "platform_fee_rate", True),
    ("Monthly rent", "monthly_rent", False),
    ("Monthly labor cost", "monthly_labor_cost", False),
    ("Monthly marketing cost", "monthly_marketing_cost", False),
    ("Platform subsidy rate", "subsidy_rate", True),
    ("Category influence factor", "category_influence_factor", False),
)


def select_cost_tier(monthly_revenue: float) -> Tuple[float, float, str]:
    chosen = INGREDIENT_COST_TIERS[0]
    for tier in INGREDIENT_COST_TIERS:
        if monthly_revenue >= tier[0]:
            chosen = tier
    return chosen


def calculate_monthly_financials(project: Project, daily_orders: float, unit_price: float) -> Dict[str, Any]:
    """Monthly P&L for a given order volume and customer unit price."""
    monthly_revenue = max(0.0, float(daily_orders)) * float(unit_price) * DAYS_PER_MONTH
    threshold, discount, tier_description = select_cost_tier(monthly_revenue)

    ingredient_ratio = project.ingredient_cost_ratio * (1.0 - discount)
    ingredient_cost = monthly_revenue * ingredient_ratio
    packaging_cost = monthly_revenue * project.packaging_cost_ratio
    commission_cost = monthly_revenue * project.commission_rate
    platform_fee_cost = monthly_revenue * project.platform_fee_rate
    variable_cost = ingredient_cost + packaging_cost + commission_cost + platform_fee_cost

    depreciation = project.initial_investment / DEPRECIATION_MONTHS
    labor_cost = project.monthly_labor_cost
    rent_cost = project.monthly_rent
    marketing_cost = project.monthly_marketing_cost
    fixed_cost = rent_cost + labor_cost + marketing_cost + depreciation

    gross_profit = monthly_revenue - ingredient_cost - packaging_cost
    net_profit = monthly_revenue - variable_cost - fixed_cost
    return {
        "monthly_revenue": monthly_revenue,
        "ingredient_cost": ingredient_cost,
        "packaging_cost": packaging_cost,
        "commission_cost": commission_cost,
        "platform_fee_cost": platform_fee_cost,
        "variable_cost": variable_cost,
        "depreciation": depreciation,
        "labor_cost": labor_cost,
        "rent_cost": rent_cost,
        "marketing_cost": marketing_cost,
        "fixed_cost": fixed_cost,
        "gross_profit": gross_profit,
        "net_profit": net_profit,
        "tier_threshold": threshold,
        "tier_discount_rate": discount,
        "tier_description": tier_description,
        "effective_ingredient_ratio": ingredient_ratio,
    }


def calculate_monthly_net_profit(project: Project, daily_orders: float, unit_price: Optional[float] = None) -> float:
    price = project.avg_item_price * (1.0 - project.subsidy_rate) if unit_price is None else float(unit_price)
    return calculate_monthly_financials(project, daily_orders, price)["net_profit"]


def find_break_even_daily_orders(project: Project, unit_price: float) -> Tuple[float, bool]:
    """Return (break-even average daily orders, reachable flag) by bisection."""
    if calculate_monthly_net_profit(project, 0.0, unit_price) >= 0:
        return 0.0, True
    high = 1.0
    while calculate_monthly_net_profit(project, high, unit_price) < 0:
        high *= 2.0
        if high > NEVER_BREAK_EVEN_ORDERS:
            return NEVER_BREAK_EVEN_ORDERS, False
    low = 0.0
    for _ in range(100):
        mid = (low + high) / 2.0
        if calculate_monthly_net_profit(project, mid, unit_price) < 0:
            low = mid
        else:
            high = mid
    return high, True


def _payback_months(investment: float, monthly_net_profit: float) -> float:
    if investment <= 0:
        return 0.0
    if monthly_net_profit <= 0:
        return NEVER_PAYBACK_MONTHS
    return min(investment / monthly_net_profit, NEVER_PAYBACK_MONTHS)


def _build_cost_items(fin: Dict[str, Any]) -> List[Dict[str, Any]]:
    items = [
        ("Ingredients", "variable", "ingredient", fin["ingredient_cost"]),
        ("Packaging", "variable", "packaging", fin["packaging_cost"]),
        ("Delivery commission", "variable", "commission", fin["commission_cost"]),
        ("Platform fee", "variable", "platform_fee", fin["platform_fee_cost"]),
        ("Core personnel salaries", "fixed", "labor", fin["labor_cost"]),
        ("Rent", "fixed", "rent", fin["rent_cost"]),
        ("Promotional expenses", "fixed", "marketing", fin["marketing_cost"]),
        ("Equipment depreciation", "fixed", "depreciation", fin["depreciation"]),
    ]
    return [
        {"name": name, "cost_behavior": behavior, "expense_category": category, "amount": round(amount, 2)}
        for name, behavior, category, amount in items
    ]


def analyze_costs_and_profits(project: Project, prediction_results: dict) -> dict:
    """Cost structure, profitability, payback and break-even analysis for a forecast."""
    daily_orders = float(prediction_results["predicted_daily_orders"])
    unit_price = float(prediction_results.get(
        "customer_unit_price", project.avg_item_price * (1.0 - project.subsidy_rate)))
    fin = calculate_monthly_financials(project, daily_orders, unit_price)

    revenue = fin["monthly_revenue"]
    net_profit = fin["net_profit"]
    if revenue > 0:
        gross_margin_pct = fin["gross_profit"] / revenue * 100.0
        variable_pct = fin["variable_cost"] / revenue * 100.0
        labor_pct = fin["labor_cost"] / revenue * 100.0
        rent_pct = fin["rent_cost"] / revenue * 100.0
    else:
        gross_margin_pct = 0.0
        variable_pct = (project.ingredient_cost_ratio + project.packaging_cost_ratio
                        + project.commission_rate + project.platform_fee_rate) * 100.0
        labor_pct = 0.0
        rent_pct = 0.0

    payback = _payback_months(project.initial_investment, net_profit)
    break_even_orders, reachable = find_break_even_daily_orders(project, unit_price)
    unit_contribution = unit_price * (1.0 - variable_pct / 100.0)
    category_contribution = {
        name: round(unit_contribution * proportion, 4) for name, proportion in project.categories.items()
    }

    return {
        "predicted_daily_orders": round(daily_orders, 2),
        "avg_item_price": round(unit_price, 4),
        "gross_profit_margin": round(gross_margin_pct, 2),
        "net_profit": round(net_profit, 2),
        "payback_period_months": round(payback, 2),
        "monthly_revenue": round(revenue, 2),
        "monthly_gross_profit": round(fin["gross_profit"], 2),
        "monthly_variable_costs": round(fin["variable_cost"], 2),
        "fixed_monthly_costs": round(fin["fixed_cost"], 2),
        "variable_cost_pct": round(variable_pct, 2),
        "labor_cost_pct": round(labor_pct, 2),
        "rent_cost_pct": round(rent_pct, 2),
        "unit_contribution": round(unit_contribution, 4),
        "category_unit_contribution": category_contribution,
        "break_even_daily_orders": round(break_even_orders, 2),
        "break_even_reachable": reachable,
        "break_even_monthly_revenue": round(break_even_orders * unit_price * DAYS_PER_MONTH, 2),
        "tier_discount_rate": fin["tier_discount_rate"],
        "tier_description": fin["tier_description"],
        "cost_breakdown": _build_cost_items(fin),
        "daily_orders_by_period": dict(prediction_results.get("daily_orders_by_period", {})),
        "initial_investment": project.initial_investment,
    }


def _factor_net_profit(project: Project) -> float:
    prediction = predict_daily_orders(project)
    return analyze_costs_and_profits(project, prediction)["net_profit"]


def perform_sensitivity_analysis(project: Project, analysis_results: dict) -> dict:
    """Rank factors by the monthly net profit swing for a +/-10% shock and build suggestions."""
    ranking: List[Tuple[str, float]] = []
    for label, attribute, is_ratio in SENSITIVITY_FACTORS:
        base_value = float(getattr(project, attribute))
        high_value = base_value * (1.0 + SENSITIVITY_SHOCK)
        low_value = base_value * (1.0 - SENSITIVITY_SHOCK)
        if is_ratio:
            high_value = min(high_value, 1.0)
            low_value = min(low_value, 1.0)
        profit_high = _factor_net_profit(project.with_changes(**{attribute: high_value}))
        profit_low = _factor_net_profit(project.with_changes(**{attribute: low_value}))
        ranking.append((label, float(abs(profit_high - profit_low))))
    ranking.sort(key=lambda pair: pair[1], reverse=True)

    results = analysis_results
    suggestions: List[str] = []
    net_profit = float(results.get("net_profit", 0.0))
    payback = float(results.get("payback_period_months", 0.0))
    gross_margin = float(results.get("gross_profit_margin", 0.0))
    labor_pct = float(results.get("labor_cost_pct", 0.0))
    rent_pct = float(results.get("rent_cost_pct", 0.0))
    variable_pct = float(results.get("variable_cost_pct", 0.0))
    daily_orders = float(results.get("predicted_daily_orders", 0.0))
    break_even = float(results.get("break_even_daily_orders", 0.0))

    if net_profit < 0:
        suggestions.append("Monthly net profit is negative: raise order volume or cut fixed costs before expansion.")
    else:
        suggestions.append(f"Monthly net profit is positive ({net_profit:,.2f}); keep monitoring margins.")
    if payback >= NEVER_PAYBACK_MONTHS:
        suggestions.append("The initial investment is not recovered under current assumptions; review the business model.")
    elif payback > PAYBACK_TARGET_MONTHS:
        suggestions.append(f"Payback period of {payback:.1f} months exceeds the {PAYBACK_TARGET_MONTHS:.0f}-month target.")
    if gross_margin < GROSS_MARGIN_TARGET_PCT:
        suggestions.append(f"Gross profit margin {gross_margin:.1f}% is below the {GROSS_MARGIN_TARGET_PCT:.0f}% benchmark; negotiate ingredient prices or adjust the menu.")
    if variable_pct > VARIABLE_RATIO_CEILING_PCT:
        suggestions.append(f"Variable costs take {variable_pct:.1f}% of revenue; review delivery commissions and platform fees.")
    if labor_pct > LABOR_RATIO_CEILING_PCT:
        suggestions.append(f"Labor cost is {labor_pct:.1f}% of revenue; optimise staffing schedules.")
    if rent_pct > RENT_RATIO_CEILING_PCT:
        suggestions.append(f"Rent is {rent_pct:.1f}% of revenue; consider renegotiating the lease.")
    if break_even > 0 and daily_orders < break_even:
        gap = break_even - daily_orders
        suggestions.append(f"Average daily orders are {gap:.1f} below the break-even level of {break_even:.1f}.")
    if project.subsidy_rate > SUBSIDY_WARNING_RATE:
        suggestions.append(f"Platform subsidy of {project.subsidy_rate * 100:.1f}% erodes the customer price; limit subsidy depth.")
    if ranking and ranking[0][1] > 0:
        suggestions.append(f"Most sensitive factor: {ranking[0][0]}; prioritise managing it.")
    if len(suggestions) == 1 and net_profit >= 0:
        suggestions.append("Current operating parameters are within benchmark ranges.")

    return {"suggestions": suggestions, "sensitivity_analysis": ranking}
