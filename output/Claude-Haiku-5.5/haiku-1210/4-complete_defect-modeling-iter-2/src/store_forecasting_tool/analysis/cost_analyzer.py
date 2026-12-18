"""Cost structure, profitability, break-even, scenario and sensitivity analysis."""

from __future__ import annotations

import math
from typing import Any, Dict, List, Tuple

from ..core.benchmarks import get_benchmark
from ..core.constants import DAYS_PER_MONTH, DEPRECIATION_MONTHS
from ..core.cost_rules import DELIVERY_SUBSIDY_RULES, INGREDIENT_BULK_RULES, applicable_discount
from ..core.project_models import Project

SENSITIVITY_STEP = 0.10
SENSITIVITY_FACTORS: Tuple[Tuple[str, str], ...] = (
    ("Daily order volume", "daily_orders"),
    ("Average item price", "price"),
    ("Ingredient cost ratio", "ingredient_ratio"),
    ("Packaging cost ratio", "packaging_ratio"),
    ("Commission rate", "commission_rate"),
    ("Platform fee rate", "platform_fee_rate"),
    ("Monthly rent", "rent"),
    ("Monthly labor cost", "labor"),
    ("Monthly marketing cost", "marketing"),
    ("Initial investment", "investment"),
)
SCENARIO_FACTORS = (0.5, 0.8, 1.0, 1.2, 1.5)


def _base_cost_inputs(project: Project) -> Dict[str, float]:
    return {
        "price": float(project.avg_item_price),
        "ingredient_ratio": float(project.ingredient_cost_ratio),
        "packaging_ratio": float(project.packaging_cost_ratio),
        "commission_rate": float(project.commission_rate),
        "platform_fee_rate": float(project.platform_fee_rate),
        "rent": float(project.monthly_rent),
        "labor": float(project.monthly_labor_cost),
        "marketing": float(project.monthly_marketing_cost),
        "investment": float(project.initial_investment),
    }


def _unit_contribution(params: Dict[str, float]) -> float:
    """Contribution per order before fixed costs (no tiered discounts)."""
    ratios = params["ingredient_ratio"] + params["packaging_ratio"] + params["commission_rate"] + params["platform_fee_rate"]
    return params["price"] * (1.0 - ratios)


def _payback_months(investment: float, cash_flow: float) -> float:
    if investment <= 0:
        return 0.0
    if cash_flow <= 0:
        return math.inf
    return investment / cash_flow


def _financials(
    daily_orders: float,
    price: float,
    ingredient_ratio: float,
    packaging_ratio: float,
    commission_rate: float,
    platform_fee_rate: float,
    rent: float,
    labor: float,
    marketing: float,
    investment: float,
) -> Dict[str, float]:
    """Monthly financial model for a given order volume."""
    monthly_orders = max(float(daily_orders), 0.0) * DAYS_PER_MONTH
    revenue = monthly_orders * price

    ingredient_discount = applicable_discount(INGREDIENT_BULK_RULES, revenue)
    platform_discount = applicable_discount(DELIVERY_SUBSIDY_RULES, revenue)

    ingredient_cost = revenue * ingredient_ratio * (1.0 - ingredient_discount)
    packaging_cost = revenue * packaging_ratio
    commission_cost = revenue * commission_rate
    platform_cost = revenue * platform_fee_rate * (1.0 - platform_discount)
    variable_costs = ingredient_cost + packaging_cost + commission_cost + platform_cost

    gross_profit = revenue - ingredient_cost - packaging_cost
    gross_margin = gross_profit / revenue if revenue > 0 else 0.0

    depreciation = investment / DEPRECIATION_MONTHS
    operating_fixed = rent + labor + marketing
    fixed_costs = operating_fixed + depreciation
    net_profit = revenue - variable_costs - fixed_costs
    cash_flow = net_profit + depreciation

    return {
        "monthly_revenue": revenue,
        "ingredient_cost": ingredient_cost,
        "packaging_cost": packaging_cost,
        "commission_cost": commission_cost,
        "platform_fee_cost": platform_cost,
        "variable_costs": variable_costs,
        "gross_profit": gross_profit,
        "gross_profit_margin": gross_margin,
        "depreciation": depreciation,
        "operating_fixed_costs": operating_fixed,
        "fixed_costs": fixed_costs,
        "monthly_total_cost": variable_costs + fixed_costs,
        "net_profit": net_profit,
        "cash_flow": cash_flow,
        "payback_period_months": _payback_months(investment, cash_flow),
        "ingredient_discount": ingredient_discount,
        "platform_fee_discount": platform_discount,
    }


def _break_even_daily(params: Dict[str, float]) -> float:
    contribution = _unit_contribution(params)
    fixed = params["rent"] + params["labor"] + params["marketing"] + params["investment"] / DEPRECIATION_MONTHS
    if contribution <= 0:
        return math.inf
    return fixed / (contribution * DAYS_PER_MONTH)


def _r(value: float, digits: int = 2) -> float:
    return round(value, digits) if math.isfinite(value) else value


def analyze_costs_and_profits(project: Project, prediction_results: dict) -> dict:
    """Cost structure, profit, payback and break-even analysis for the forecast."""
    params = _base_cost_inputs(project)
    daily = float(prediction_results["predicted_daily_orders"])
    fin = _financials(daily_orders=daily, **params)
    unit = _unit_contribution(params)
    break_even_daily = _break_even_daily(params)
    break_even_revenue = (
        break_even_daily * DAYS_PER_MONTH * params["price"] if math.isfinite(break_even_daily) else math.inf
    )

    monthly_contribution = unit * daily * DAYS_PER_MONTH
    category_contribution: Dict[str, Dict[str, float]] = {}
    for name, share in project.categories.items():
        category_contribution[name] = {
            "proportion": round(float(share), 4),
            "unit_contribution": round(unit, 2),
            "monthly_contribution": round(monthly_contribution * float(share), 2),
        }

    return {
        "predicted_daily_orders": _r(daily),
        "avg_item_price": float(project.avg_item_price),
        "gross_profit_margin": fin["gross_profit_margin"],
        "net_profit": _r(fin["net_profit"]),
        "payback_period_months": _r(fin["payback_period_months"]),
        "monthly_revenue": _r(fin["monthly_revenue"]),
        "monthly_gross_profit": _r(fin["gross_profit"]),
        "monthly_variable_costs": _r(fin["variable_costs"]),
        "monthly_operating_fixed_costs": _r(fin["operating_fixed_costs"]),
        "monthly_fixed_costs": _r(fin["fixed_costs"]),
        "depreciation_monthly": _r(fin["depreciation"]),
        "cash_flow_monthly": _r(fin["cash_flow"]),
        "unit_contribution": _r(unit),
        "break_even_daily_orders": _r(break_even_daily),
        "break_even_monthly_revenue": _r(break_even_revenue),
        "ingredient_discount": fin["ingredient_discount"],
        "platform_fee_discount": fin["platform_fee_discount"],
        "category_contribution": category_contribution,
        "fluctuation_curves": prediction_results.get("fluctuation_curves", {}),
    }


def compute_break_even_curve(project: Project, analysis_results: dict, points: int = 40) -> dict:
    """Revenue and total cost curves over a range of daily order volumes."""
    params = _base_cost_inputs(project)
    predicted = float(analysis_results["predicted_daily_orders"])
    break_even = _break_even_daily(params)

    upper = max(predicted * 2.0, 10.0)
    if math.isfinite(break_even):
        upper = max(upper, break_even * 1.5)

    orders: List[float] = []
    revenue: List[float] = []
    cost: List[float] = []
    for i in range(points + 1):
        volume = upper * i / points
        fin = _financials(daily_orders=volume, **params)
        orders.append(round(volume, 2))
        revenue.append(round(fin["monthly_revenue"], 2))
        cost.append(round(fin["monthly_total_cost"], 2))

    return {
        "daily_orders": orders,
        "monthly_revenue": revenue,
        "monthly_total_cost": cost,
        "break_even_daily_orders": _r(break_even),
        "predicted_daily_orders": predicted,
    }


def build_scenarios(project: Project, analysis_results: dict) -> List[Dict[str, Any]]:
    """Break-even style scenarios at different order volumes."""
    params = _base_cost_inputs(project)
    predicted = float(analysis_results["predicted_daily_orders"])
    scenarios: List[Dict[str, Any]] = []
    for factor in SCENARIO_FACTORS:
        volume = predicted * factor
        fin = _financials(daily_orders=volume, **params)
        scenarios.append({
            "label": f"{int(round(factor * 100))}% of forecast",
            "daily_orders": _r(volume),
            "monthly_revenue": _r(fin["monthly_revenue"]),
            "net_profit": _r(fin["net_profit"]),
            "payback_period_months": _r(fin["payback_period_months"]),
        })
    return scenarios


def _build_suggestions(project: Project, results: dict, ranking: List[Tuple[str, float]]) -> List[str]:
    suggestions: List[str] = []

    margin = float(results["gross_profit_margin"])
    bench_margin = get_benchmark("gross_profit_margin")
    if margin < bench_margin.industry_value:
        suggestions.append(
            f"Gross profit margin {margin * 100:.1f}% is below the industry benchmark "
            f"{bench_margin.industry_value * 100:.0f}%; review ingredient and packaging costs or menu pricing."
        )
    else:
        suggestions.append(
            f"Gross profit margin {margin * 100:.1f}% meets the industry benchmark; keep current cost control."
        )

    bench_ing = get_benchmark("ingredient_cost_ratio")
    if float(project.ingredient_cost_ratio) > bench_ing.industry_value:
        suggestions.append(
            f"Ingredient cost ratio {project.ingredient_cost_ratio * 100:.1f}% exceeds the industry value "
            f"{bench_ing.industry_value * 100:.0f}%; negotiate bulk purchasing to reach the discount tiers."
        )

    bench_fee = get_benchmark("platform_fee_rate")
    bench_comm = get_benchmark("commission_rate")
    if float(project.commission_rate) > bench_comm.industry_value or float(project.platform_fee_rate) > bench_fee.industry_value:
        suggestions.append(
            "Commission or platform fee rates are above industry levels; renegotiate platform terms "
            "or use delivery subsidy thresholds."
        )

    bench_conv = get_benchmark("conversion_rate")
    if float(project.conversion_rate) < bench_conv.industry_value:
        suggestions.append(
            f"Order conversion rate {project.conversion_rate * 100:.1f}% is below the industry value "
            f"{bench_conv.industry_value * 100:.0f}%; invest in product display and promotions."
        )

    payback = float(results["payback_period_months"])
    bench_payback = get_benchmark("payback_period_months")
    if not math.isfinite(payback):
        suggestions.append("The store does not recover its initial investment under current assumptions.")
    elif payback > bench_payback.industry_value:
        suggestions.append(
            f"Payback period of {payback:.1f} months exceeds the {bench_payback.industry_value:.0f}-month "
            "industry benchmark; consider reducing the initial investment or fixed costs."
        )

    break_even = float(results["break_even_daily_orders"])
    predicted = float(results["predicted_daily_orders"])
    if math.isfinite(break_even):
        if break_even > predicted:
            suggestions.append(
                f"Forecast orders ({predicted:.1f}/day) are below break-even ({break_even:.1f}/day); "
                "increase traffic or reduce fixed costs."
            )
        else:
            suggestions.append(
                f"Forecast orders ({predicted:.1f}/day) exceed break-even ({break_even:.1f}/day) "
                f"by {predicted - break_even:.1f} orders per day."
            )

    if ranking:
        top = [name for name, _ in ranking[:3]]
        suggestions.append(
            "Most sensitive factors (in order): " + ", ".join(top) + "; prioritize managing them closely."
        )

    if float(project.platform_fee_rate) > 0 and float(results.get("platform_fee_discount", 0.0)) == 0.0:
        suggestions.append(
            "Monthly revenue has not reached the delivery subsidy threshold; increasing platform orders may lower fees."
        )

    return suggestions


def perform_sensitivity_analysis(project: Project, analysis_results: dict) -> dict:
    """Rank factors by their impact on monthly net profit and build suggestions.

    Each factor is moved by +/-10%; the impact score is the average absolute
    change in monthly net profit between the two perturbed scenarios.
    """
    params = _base_cost_inputs(project)
    base = {"daily_orders": float(analysis_results["predicted_daily_orders"])}
    base.update(params)

    ranking: List[Tuple[str, float]] = []
    for label, key in SENSITIVITY_FACTORS:
        up = dict(base)
        down = dict(base)
        up[key] = base[key] * (1.0 + SENSITIVITY_STEP)
        down[key] = base[key] * (1.0 - SENSITIVITY_STEP)
        net_up = _financials(**up)["net_profit"]
        net_down = _financials(**down)["net_profit"]
        impact = abs(net_up - net_down) / 2.0
        ranking.append((label, round(impact, 2)))

    ranking.sort(key=lambda item: item[1], reverse=True)
    suggestions = _build_suggestions(project, analysis_results, ranking)
    return {"suggestions": suggestions, "sensitivity_analysis": ranking}
