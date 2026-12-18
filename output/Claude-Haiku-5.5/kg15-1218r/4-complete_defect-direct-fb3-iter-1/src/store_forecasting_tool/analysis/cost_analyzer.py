"""Cost structure, contribution margin, profit, break-even and sensitivity analysis."""

from __future__ import annotations

from typing import Dict, List, Tuple

from ..core.project_models import Project
from ..core.validators import BENCHMARKS
from .prediction_engine import predict_daily_orders

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36
INGREDIENT_BULK_THRESHOLD = 300
INGREDIENT_BULK_DISCOUNT = 0.03
DELIVERY_SUBSIDY_THRESHOLD = 150
MONTHLY_DELIVERY_SUBSIDY = 1500.0
PAYBACK_CAP_MONTHS = 999.0
BREAK_EVEN_CAP = 99999.0
SENSITIVITY_SHOCK = 0.10
PAYBACK_GOOD_MONTHS = 36.0

SENSITIVITY_FACTORS: List[Tuple[str, str]] = [
    ("Average item price", "avg_item_price"),
    ("Daily passenger flow", "daily_customers"),
    ("Order conversion rate", "conversion_rate"),
    ("Ingredient cost ratio", "ingredient_cost_ratio"),
    ("Packaging cost ratio", "packaging_cost_ratio"),
    ("Commission rate", "commission_rate"),
    ("Platform fee rate", "platform_fee_rate"),
    ("Monthly rent", "monthly_rent"),
    ("Monthly labor cost", "monthly_labor_cost"),
    ("Monthly marketing cost", "monthly_marketing_cost"),
    ("Initial investment", "initial_investment"),
]


def _tiered_ingredient_ratio(project: Project, daily_orders: float) -> float:
    """Bulk purchasing tier: ingredient ratio is discounted at high volume."""
    ratio = project.ingredient_cost_ratio
    if daily_orders >= INGREDIENT_BULK_THRESHOLD:
        ratio *= 1.0 - INGREDIENT_BULK_DISCOUNT
    return ratio


def _monthly_delivery_subsidy(daily_orders: float) -> float:
    """Delivery subsidy tier: platform support once the volume threshold is reached."""
    return MONTHLY_DELIVERY_SUBSIDY if daily_orders >= DELIVERY_SUBSIDY_THRESHOLD else 0.0


def analyze_costs_and_profits(project: Project, prediction_results: dict) -> dict:
    """Compute KPIs, cost structure and break-even figures.

    Monetary profit figures are monthly. No returned value is None.
    """
    daily_orders = max(0.0, float(prediction_results["predicted_daily_orders"]))
    price = float(prediction_results.get("effective_unit_price", project.avg_item_price))

    ingredient_ratio = _tiered_ingredient_ratio(project, daily_orders)
    packaging_ratio = project.packaging_cost_ratio
    variable_ratio = (
        ingredient_ratio + packaging_ratio + project.commission_rate + project.platform_fee_rate
    )
    unit_contribution = price * (1.0 - variable_ratio)
    gross_profit_margin = (1.0 - ingredient_ratio - packaging_ratio) * 100.0

    depreciation = project.initial_investment / DEPRECIATION_MONTHS
    fixed_monthly = (
        project.monthly_rent
        + project.monthly_labor_cost
        + project.monthly_marketing_cost
        + depreciation
    )

    monthly_orders = daily_orders * DAYS_PER_MONTH
    subsidy_income = _monthly_delivery_subsidy(daily_orders)
    monthly_revenue = price * monthly_orders + subsidy_income
    net_profit = unit_contribution * monthly_orders + subsidy_income - fixed_monthly

    payback_achieved = net_profit > 0
    if project.initial_investment <= 0:
        payback_months = 0.0
        payback_achieved = True
    elif net_profit > 0:
        payback_months = min(project.initial_investment / net_profit, PAYBACK_CAP_MONTHS)
    else:
        payback_months = PAYBACK_CAP_MONTHS

    if unit_contribution > 0:
        break_even = (fixed_monthly - subsidy_income) / (unit_contribution * DAYS_PER_MONTH)
        break_even = min(max(break_even, 0.0), BREAK_EVEN_CAP)
    else:
        break_even = BREAK_EVEN_CAP

    category_contribution = {}
    total_share = sum(v for v in project.categories.values() if v > 0)
    for name, ratio in project.categories.items():
        share = (ratio / total_share) if total_share > 0 and ratio > 0 else 0.0
        category_contribution[name] = unit_contribution * monthly_orders * share

    return {
        "predicted_daily_orders": daily_orders,
        "avg_item_price": price,
        "gross_profit_margin": gross_profit_margin,
        "net_profit": net_profit,
        "payback_period_months": payback_months,
        "effective_unit_price": price,
        "payback_achieved": payback_achieved,
        "unit_contribution": unit_contribution,
        "variable_cost_ratio": variable_ratio,
        "ingredient_cost_ratio_applied": ingredient_ratio,
        "monthly_orders": monthly_orders,
        "monthly_revenue": monthly_revenue,
        "monthly_subsidy_income": subsidy_income,
        "monthly_depreciation": depreciation,
        "fixed_monthly_costs": fixed_monthly,
        "break_even_daily_orders": break_even,
        "monthly_contribution_by_category": category_contribution,
    }


def _net_profit_for(project: Project) -> float:
    prediction = predict_daily_orders(project)
    return float(analyze_costs_and_profits(project, prediction)["net_profit"])


def perform_sensitivity_analysis(project: Project, analysis_results: dict) -> dict:
    """Rank factors by their effect on monthly net profit for a ±10% change.

    sensitivity_analysis: list of (factor name, monthly net profit change per +10%),
    sorted by absolute impact (largest first).
    """
    rows: List[Tuple[str, float]] = []
    for label, attr in SENSITIVITY_FACTORS:
        base_value = float(getattr(project, attr))
        net_up = _net_profit_for(project.with_changes(**{attr: base_value * (1 + SENSITIVITY_SHOCK)}))
        net_down = _net_profit_for(project.with_changes(**{attr: base_value * (1 - SENSITIVITY_SHOCK)}))
        impact = (net_up - net_down) / 2.0
        rows.append((label, round(impact, 2)))
    rows.sort(key=lambda item: abs(item[1]), reverse=True)

    suggestions = _build_suggestions(project, analysis_results, rows)
    return {"suggestions": suggestions, "sensitivity_analysis": rows}


def _build_suggestions(project: Project, results: dict, ranking: List[Tuple[str, float]]) -> List[str]:
    suggestions: List[str] = []
    net = float(results["net_profit"])
    payback = float(results["payback_period_months"])
    orders = float(results["predicted_daily_orders"])
    break_even = float(results["break_even_daily_orders"])
    revenue = float(results.get("monthly_revenue", 0.0))

    if net < 0:
        suggestions.append(
            f"Monthly net profit is negative ({net:,.0f}); reduce fixed costs or raise order volume "
            f"to at least {break_even:,.1f} orders/day to break even."
        )
    elif payback > PAYBACK_GOOD_MONTHS:
        suggestions.append(
            f"Payback period is {payback:.1f} months, above the {PAYBACK_GOOD_MONTHS:.0f}-month target; "
            "consider lowering the initial investment or improving margins."
        )
    else:
        suggestions.append(
            f"The project is profitable with a payback period of {payback:.1f} months."
        )

    if orders < break_even:
        suggestions.append(
            f"Predicted orders ({orders:,.1f}/day) are below break-even ({break_even:,.1f}/day); "
            "focus on traffic exposure and conversion."
        )

    for name, value in ranking[:3]:
        direction = "increases" if value > 0 else "decreases"
        suggestions.append(
            f"Profit is highly sensitive to {name}: a 10% rise {direction} monthly net profit "
            f"by about {abs(value):,.0f}."
        )

    if revenue > 0 and project.monthly_rent / revenue > 0.15:
        suggestions.append(
            f"Rent accounts for {project.monthly_rent / revenue:.1%} of revenue (above 15%); "
            "renegotiate rent or seek a location with higher traffic."
        )

    for attr, (low, high) in BENCHMARKS.items():
        value = getattr(project, attr)
        if value > high:
            suggestions.append(
                f"{attr} ({value:.1%}) is above the industry benchmark of {high:.0%}; review this cost item."
            )
    return suggestions
