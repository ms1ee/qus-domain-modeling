"""Cost structure, profitability, break-even and sensitivity analysis."""

from __future__ import annotations

from typing import Any, Dict, List, Tuple

from ..core.defaults import (
    BENCHMARKS,
    DAYS_PER_MONTH,
    DELIVERY_SUBSIDY_ORDER_THRESHOLD,
    DELIVERY_SUBSIDY_PLATFORM_FEE_MULTIPLIER,
    DEPRECIATION_MONTHS,
    INGREDIENT_TIERS,
    MAX_BREAK_EVEN_DAILY_ORDERS,
    MAX_PAYBACK_MONTHS,
    SENSITIVITY_DELTA,
    SENSITIVITY_FACTORS,
)
from ..core.project_models import Project
from .prediction_engine import predict_daily_orders


def monthly_depreciation(project: Project) -> float:
    """Monthly equipment depreciation derived from the initial investment."""
    return max(project.initial_investment, 0.0) / DEPRECIATION_MONTHS


def monthly_fixed_costs(project: Project) -> float:
    """Fixed monthly costs: rent, core labor, marketing and depreciation."""
    return (project.monthly_rent + project.monthly_labor_cost
            + project.monthly_marketing_cost + monthly_depreciation(project))


def base_variable_ratio(project: Project) -> float:
    """Variable cost ratio before tier discounts."""
    return (project.ingredient_cost_ratio + project.packaging_cost_ratio
            + project.commission_rate + project.platform_fee_rate)


def unit_contribution(project: Project, unit_price: float) -> float:
    """Contribution margin per order (before tier discounts)."""
    return unit_price * (1.0 - base_variable_ratio(project))


def break_even_daily_orders(project: Project, unit_price: float) -> float:
    """Daily orders needed to cover fixed costs."""
    contribution = unit_contribution(project, unit_price)
    if contribution <= 0:
        return MAX_BREAK_EVEN_DAILY_ORDERS
    return monthly_fixed_costs(project) / (contribution * DAYS_PER_MONTH)


def tiered_ratios(project: Project, monthly_revenue: float,
                  monthly_orders: float) -> Tuple[float, float, List[str]]:
    """Apply tiered cost structures (bulk ingredient discount, delivery subsidy)."""
    ingredient = project.ingredient_cost_ratio
    platform = project.platform_fee_rate
    notes: List[str] = []
    for threshold, multiplier in INGREDIENT_TIERS:
        if monthly_revenue >= threshold:
            ingredient *= multiplier
            notes.append(f"Ingredient bulk-purchase discount x{multiplier:.2f} "
                         f"(monthly revenue >= {threshold:,.0f})")
            break
    if monthly_orders >= DELIVERY_SUBSIDY_ORDER_THRESHOLD:
        platform *= DELIVERY_SUBSIDY_PLATFORM_FEE_MULTIPLIER
        notes.append(f"Delivery subsidy platform fee x{DELIVERY_SUBSIDY_PLATFORM_FEE_MULTIPLIER:.2f} "
                     f"(monthly orders >= {DELIVERY_SUBSIDY_ORDER_THRESHOLD})")
    return ingredient, platform, notes


def _payback(initial_investment: float, cash_flow: float) -> float:
    if initial_investment <= 0:
        return 0.0
    if cash_flow <= 0:
        return MAX_PAYBACK_MONTHS
    return min(initial_investment / cash_flow, MAX_PAYBACK_MONTHS)


def monthly_figures(project: Project, daily_orders: float,
                    unit_price: float) -> Dict[str, Any]:
    """Compute monthly revenue, costs, profit and payback for a volume scenario."""
    daily = max(float(daily_orders), 0.0)
    monthly_orders = daily * DAYS_PER_MONTH
    revenue = monthly_orders * unit_price

    ingredient_ratio, platform_ratio, tiers = tiered_ratios(project, revenue, monthly_orders)
    ingredient = revenue * ingredient_ratio
    packaging = revenue * project.packaging_cost_ratio
    commission = revenue * project.commission_rate
    platform = revenue * platform_ratio
    variable = {
        "ingredient": ingredient,
        "packaging": packaging,
        "commission": commission,
        "platform_fee": platform,
    }

    depreciation = monthly_depreciation(project)
    fixed = {
        "rent": project.monthly_rent,
        "labor": project.monthly_labor_cost,
        "marketing": project.monthly_marketing_cost,
        "depreciation": depreciation,
    }
    variable_total = sum(variable.values())
    fixed_total = sum(fixed.values())

    gross_profit = revenue - ingredient - packaging
    net_profit = revenue - variable_total - fixed_total
    cash_flow = net_profit + depreciation
    gross_margin = gross_profit / revenue if revenue > 0 else 0.0

    return {
        "monthly_orders": monthly_orders,
        "monthly_revenue": revenue,
        "variable_costs": variable,
        "fixed_costs": fixed,
        "monthly_variable_costs": variable_total,
        "monthly_fixed_costs": fixed_total,
        "gross_profit": gross_profit,
        "gross_profit_margin": gross_margin,
        "net_profit": net_profit,
        "cash_flow": cash_flow,
        "payback_period_months": _payback(project.initial_investment, cash_flow),
        "tier_discounts": tiers,
    }


def contribution_by_category(project: Project, unit_price: float,
                             monthly_orders: float) -> Dict[str, Dict[str, float]]:
    """Unit and monthly contribution per category (uniform category price assumed)."""
    per_unit = unit_contribution(project, unit_price)
    result: Dict[str, Dict[str, float]] = {}
    for name, share in project.categories.items():
        result[name] = {
            "share": float(share),
            "unit_contribution": per_unit,
            "monthly_contribution": per_unit * monthly_orders * float(share),
        }
    return result


def break_even_curve(project: Project, unit_price: float, max_daily_orders: float,
                     points: int = 60) -> Dict[str, List[float]]:
    """Revenue and total-cost curves against daily order volume."""
    limit = max(float(max_daily_orders), 1.0)
    steps = max(points, 2)
    xs = [limit * i / (steps - 1) for i in range(steps)]
    revenue: List[float] = []
    total_cost: List[float] = []
    for x in xs:
        figures = monthly_figures(project, x, unit_price)
        revenue.append(figures["monthly_revenue"])
        total_cost.append(figures["monthly_variable_costs"] + figures["monthly_fixed_costs"])
    return {"daily_orders": xs, "monthly_revenue": revenue, "monthly_total_cost": total_cost}


def analyze_costs_and_profits(project: Project,
                              prediction_results: Dict[str, Any]) -> Dict[str, Any]:
    """Analyze costs and profits for the predicted order volume."""
    daily = float(prediction_results["predicted_daily_orders"])
    unit_price = float(prediction_results.get(
        "effective_unit_price", project.avg_item_price * (1.0 - project.subsidy_rate)))

    figures = monthly_figures(project, daily, unit_price)
    contribution = unit_contribution(project, unit_price)
    break_even = break_even_daily_orders(project, unit_price)

    return {
        "predicted_daily_orders": daily,
        "avg_item_price": unit_price,
        "gross_profit_margin": float(figures["gross_profit_margin"]),
        "net_profit": float(figures["net_profit"]),
        "payback_period_months": float(figures["payback_period_months"]),
        "monthly_orders": float(figures["monthly_orders"]),
        "monthly_revenue": float(figures["monthly_revenue"]),
        "monthly_fixed_costs": float(figures["monthly_fixed_costs"]),
        "monthly_variable_costs": float(figures["monthly_variable_costs"]),
        "fixed_costs": {k: float(v) for k, v in figures["fixed_costs"].items()},
        "variable_costs": {k: float(v) for k, v in figures["variable_costs"].items()},
        "unit_contribution": float(contribution),
        "contribution_margin_ratio": float(contribution / unit_price) if unit_price > 0 else 0.0,
        "break_even_daily_orders": float(break_even),
        "tier_discounts": list(figures["tier_discounts"]),
        "contribution_by_category": contribution_by_category(
            project, unit_price, float(figures["monthly_orders"])),
    }


def _evaluate_net_profit(project: Project) -> float:
    prediction = predict_daily_orders(project)
    return float(analyze_costs_and_profits(project, prediction)["net_profit"])


def _generate_suggestions(project: Project, results: Dict[str, Any],
                          impacts: List[Tuple[str, float]]) -> List[str]:
    revenue = float(results.get("monthly_revenue", 0.0))

    def share(amount: float) -> float:
        return amount / revenue if revenue > 0 else 0.0

    candidates: List[str] = []
    net_profit = float(results.get("net_profit", 0.0))
    if net_profit < 0:
        candidates.append("Net profit is negative: cut fixed costs (rent, labor scheduling) "
                          "or lift order volume before committing to expansion.")

    labor_share = share(project.monthly_labor_cost)
    if labor_share > 0.25:
        candidates.append(f"Labor cost is {labor_share:.0%} of revenue (benchmark about 20-25%): "
                          "align shift scheduling with the weekday/weekend demand curve.")

    rent_share = share(project.monthly_rent)
    if rent_share > 0.12:
        candidates.append(f"Rent is {rent_share:.0%} of revenue (target below 12%): "
                          "renegotiate the lease or relocate to a lower-cost frontage.")

    ing_low, ing_high = BENCHMARKS["ingredient_cost_ratio"]
    if project.ingredient_cost_ratio > ing_high:
        candidates.append(f"Ingredient cost ratio {project.ingredient_cost_ratio:.0%} exceeds the "
                          f"{ing_high:.0%} benchmark: negotiate bulk purchasing and tighten portion control.")

    pack_low, pack_high = BENCHMARKS["packaging_cost_ratio"]
    if project.packaging_cost_ratio > pack_high:
        candidates.append(f"Packaging cost ratio {project.packaging_cost_ratio:.0%} is above the "
                          f"{pack_high:.0%} benchmark: standardize packaging specifications.")

    conv_low, _ = BENCHMARKS["conversion_rate"]
    if project.conversion_rate < conv_low:
        candidates.append(f"In-store conversion {project.conversion_rate:.0%} is below the "
                          f"{conv_low:.0%} benchmark: improve menu category balance and promotions.")

    if project.commission_rate + project.platform_fee_rate > 0.20:
        candidates.append("Commission and platform fees exceed 20% of sales: shift part of the "
                          "order mix to owned app and direct-ordering channels.")

    if project.subsidy_rate > BENCHMARKS["subsidy_rate"][1]:
        candidates.append(f"Platform subsidy rate {project.subsidy_rate:.0%} is high: test a lower "
                          "subsidy to protect customer unit price.")

    if impacts:
        candidates.append(f"Profit is most sensitive to '{impacts[0][0]}': monitor and manage this "
                          "driver first.")

    generic = [
        "Track weekday, weekend and holiday order fluctuations weekly and adjust inventory accordingly.",
        "Review the category structure regularly to keep category diversity high.",
        "Benchmark monthly break-even volume against actual orders to keep a safety margin.",
        "Reassess the price elasticity assumption after each promotion campaign.",
    ]

    selected: List[str] = []
    for item in candidates + generic:
        if item not in selected:
            selected.append(item)
        if len(selected) == 5:
            break
    return selected


def perform_sensitivity_analysis(project: Project,
                                 analysis_results: Dict[str, Any]) -> Dict[str, Any]:
    """Rank factors by net-profit impact of a +/-10% change, and suggest improvements."""
    impacts: List[Tuple[str, float]] = []
    for factor in SENSITIVITY_FACTORS:
        base_value = float(getattr(project, factor))
        if base_value == 0:
            impacts.append((factor, 0.0))
            continue
        low_project = project.copy_with(**{factor: base_value * (1.0 - SENSITIVITY_DELTA)})
        high_project = project.copy_with(**{factor: base_value * (1.0 + SENSITIVITY_DELTA)})
        impact = abs(_evaluate_net_profit(high_project) - _evaluate_net_profit(low_project))
        impacts.append((factor, round(float(impact), 2)))
    impacts.sort(key=lambda item: item[1], reverse=True)

    suggestions = _generate_suggestions(project, analysis_results, impacts)
    return {"suggestions": suggestions, "sensitivity_analysis": impacts}
