"""Cost structure analysis, profitability, break-even and sensitivity analysis."""

from __future__ import annotations

import copy
import math
from typing import Any, Dict, List, Tuple

from ..core.benchmarks import BENCHMARKS
from ..core.project_models import RATIO_FIELDS, SENSITIVITY_FACTORS, Project
from .prediction_engine import customer_unit_price, predict_daily_orders

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36
SENSITIVITY_CHANGE = 0.10
BREAK_EVEN_SCENARIO_FACTORS = (0.50, 0.75, 1.00, 1.25, 1.50)
# Tiered cost rules: (minimum daily orders, discount)
INGREDIENT_BULK_TIERS = ((500.0, 0.04), (300.0, 0.02))
DELIVERY_SUBSIDY_TIER = (400.0, 0.10)  # discount on platform fee once reached

GENERIC_SUGGESTIONS = [
    "Run weekly A/B tests on the platform subsidy rate to find the price point that maximises net profit.",
    "Schedule staffing around the weekday, weekend and holiday demand curve to cut idle labor hours.",
    "Expand high-margin categories to raise the contribution margin of the overall menu mix.",
    "Track break-even order volume every day and act early when orders fall below the break-even line.",
]


def _effective_rates(project: Project, daily_orders: float) -> Tuple[Dict[str, float], List[str]]:
    tiers: List[str] = []
    ingredient = project.ingredient_cost_ratio
    for threshold, discount in INGREDIENT_BULK_TIERS:
        if daily_orders >= threshold:
            ingredient *= 1.0 - discount
            tiers.append(
                f"Ingredient bulk purchasing discount of {discount:.0%} (>= {threshold:.0f} orders/day)"
            )
            break
    platform = project.platform_fee_rate
    threshold, discount = DELIVERY_SUBSIDY_TIER
    if daily_orders >= threshold:
        platform *= 1.0 - discount
        tiers.append(f"Delivery subsidy: platform fee reduced by {discount:.0%} (>= {threshold:.0f} orders/day)")
    rates = {
        "ingredient_cost_ratio": ingredient,
        "packaging_cost_ratio": project.packaging_cost_ratio,
        "commission_rate": project.commission_rate,
        "platform_fee_rate": platform,
    }
    return rates, tiers


def _payback_months(investment: float, net_profit: float) -> float:
    """Payback in months; float('inf') when the store never pays back."""
    if investment <= 0:
        return 0.0
    if net_profit <= 0:
        return float("inf")
    return investment / net_profit


def analyze_costs_and_profits(project: Project, prediction_results: Dict[str, Any]) -> Dict[str, Any]:
    """Compute cost structure, profitability, break-even and KPIs (monthly amounts in CNY)."""
    daily_orders = max(0.0, float(prediction_results["predicted_daily_orders"]))
    price = float(prediction_results.get("customer_unit_price", customer_unit_price(project)))
    rates, tiers = _effective_rates(project, daily_orders)

    # Unit economics
    unit_ingredient = price * rates["ingredient_cost_ratio"]
    unit_packaging = price * rates["packaging_cost_ratio"]
    unit_commission = price * rates["commission_rate"]
    unit_platform = price * rates["platform_fee_rate"]
    unit_variable = unit_ingredient + unit_packaging + unit_commission + unit_platform
    unit_contribution = price - unit_variable
    contribution_margin_rate = unit_contribution / price * 100.0 if price > 0 else 0.0

    # Monthly figures
    monthly_orders = daily_orders * DAYS_PER_MONTH
    monthly_revenue = monthly_orders * price
    monthly_ingredient = monthly_orders * unit_ingredient
    monthly_packaging = monthly_orders * unit_packaging
    monthly_commission = monthly_orders * unit_commission
    monthly_platform = monthly_orders * unit_platform
    monthly_variable = monthly_ingredient + monthly_packaging + monthly_commission + monthly_platform

    monthly_rent = project.monthly_rent
    monthly_labor = project.monthly_labor_cost
    monthly_marketing = project.monthly_marketing_cost
    monthly_depreciation = project.initial_investment / DEPRECIATION_MONTHS
    monthly_fixed = monthly_rent + monthly_labor + monthly_marketing + monthly_depreciation

    monthly_gross_profit = monthly_revenue - monthly_ingredient - monthly_packaging
    gross_profit_margin = monthly_gross_profit / monthly_revenue * 100.0 if monthly_revenue > 0 else 0.0
    net_profit = monthly_revenue - monthly_variable - monthly_fixed
    payback = _payback_months(project.initial_investment, net_profit)

    # Break-even analysis (daily basis)
    daily_fixed = monthly_fixed / DAYS_PER_MONTH
    if unit_contribution > 0:
        breakeven_orders = daily_fixed / unit_contribution
        breakeven_revenue = breakeven_orders * price
    else:
        breakeven_orders = float("inf")
        breakeven_revenue = float("inf")

    scenarios = []
    variable_per_order = unit_variable
    for factor in BREAK_EVEN_SCENARIO_FACTORS:
        volume = daily_orders * factor
        scenarios.append(
            {
                "order_volume": volume,
                "total_cost": daily_fixed + volume * variable_per_order,
                "total_revenue": volume * price,
            }
        )

    # Category contributions (assumes revenue share proportional to category proportion)
    positive_total = sum(v for v in project.categories.values() if v > 0)
    category_contributions: Dict[str, float] = {}
    for name, ratio in project.categories.items():
        share = ratio / positive_total if positive_total > 0 else 0.0
        category_contributions[name] = unit_contribution * share

    if monthly_revenue > 0:
        rent_to_revenue = monthly_rent / monthly_revenue
        labor_to_revenue = monthly_labor / monthly_revenue
    else:
        rent_to_revenue = float("inf") if monthly_rent > 0 else 0.0
        labor_to_revenue = float("inf") if monthly_labor > 0 else 0.0

    return {
        "predicted_daily_orders": daily_orders,
        "avg_item_price": price,
        "gross_profit_margin": gross_profit_margin,
        "net_profit": net_profit,
        "payback_period_months": payback,
        "monthly_revenue": monthly_revenue,
        "monthly_gross_profit": monthly_gross_profit,
        "monthly_variable_costs": monthly_variable,
        "monthly_fixed_costs": monthly_fixed,
        "cost_breakdown": {
            "ingredient": monthly_ingredient,
            "packaging": monthly_packaging,
            "commission": monthly_commission,
            "platform_fee": monthly_platform,
            "rent": monthly_rent,
            "labor": monthly_labor,
            "marketing": monthly_marketing,
            "depreciation": monthly_depreciation,
        },
        "effective_rates": rates,
        "applied_tiers": tiers,
        "unit_variable_cost": unit_variable,
        "unit_contribution": unit_contribution,
        "contribution_margin_rate": contribution_margin_rate,
        "category_contributions": category_contributions,
        "daily_fixed_cost": daily_fixed,
        "breakeven_daily_orders": breakeven_orders,
        "breakeven_daily_revenue": breakeven_revenue,
        "breakeven_scenarios": scenarios,
        "rent_to_revenue": rent_to_revenue,
        "labor_to_revenue": labor_to_revenue,
        "fluctuation_curves": prediction_results.get("fluctuation_curves", {}),
        "exposure_count": prediction_results.get("exposure_count", 0.0),
        "location_factor": prediction_results.get("location_factor", 1.0),
        "category_match": prediction_results.get("category_match", 1.0),
        "category_influence": prediction_results.get("category_influence", project.category_influence),
        "in_store_conversion_rate": prediction_results.get("in_store_conversion_rate", project.conversion_rate),
        "order_conversion_rate": prediction_results.get("order_conversion_rate", 0.0),
        "subsidy_rate": project.subsidy_rate,
        "price_elasticity": project.price_elasticity,
    }


def benchmark_values(project: Project, results: Dict[str, Any]) -> Dict[str, float]:
    """Effective metric values to compare against industry benchmarks."""
    rates = results["effective_rates"]
    return {
        "ingredient_cost_ratio": rates["ingredient_cost_ratio"],
        "packaging_cost_ratio": rates["packaging_cost_ratio"],
        "commission_rate": rates["commission_rate"],
        "platform_fee_rate": rates["platform_fee_rate"],
        "delivery_fee_total": rates["commission_rate"] + rates["platform_fee_rate"],
        "conversion_rate": project.conversion_rate,
        "rent_to_revenue": results["rent_to_revenue"],
        "labor_to_revenue": results["labor_to_revenue"],
        "gross_profit_margin": results["gross_profit_margin"],
        "payback_period_months": results["payback_period_months"],
    }


def _evaluate(project: Project) -> Dict[str, Any]:
    return analyze_costs_and_profits(project, predict_daily_orders(project))


def _fmt(value: float, digits: int = 1) -> str:
    if value is None or not math.isfinite(value):
        return "N/A"
    return f"{value:,.{digits}f}"


def _build_suggestions(project: Project, results: Dict[str, Any], ranking: List[Tuple[str, float]]) -> List[str]:
    def bench(metric: str) -> float:
        return float(BENCHMARKS[metric]["value"])

    candidates: List[str] = []
    net = results["net_profit"]
    payback = results["payback_period_months"]
    gpm = results["gross_profit_margin"]
    rates = results["effective_rates"]

    if net <= 0:
        candidates.append(
            f"The store is loss-making at {_fmt(results['predicted_daily_orders'])} orders/day "
            f"(monthly net profit {net:,.0f} CNY). Lift daily orders above the break-even level of "
            f"{_fmt(results['breakeven_daily_orders'])} orders/day or reduce fixed costs."
        )
    if not math.isfinite(payback) or payback > bench("payback_period_months"):
        payback_text = "never pays back" if not math.isfinite(payback) else f"{payback:.1f} months"
        candidates.append(
            f"Payback period is {payback_text}, above the {bench('payback_period_months'):.0f}-month benchmark. "
            "Lower the initial investment (e.g. equipment leasing) or improve monthly net profit."
        )
    if gpm < bench("gross_profit_margin"):
        candidates.append(
            f"Gross profit margin is {gpm:.1f}%, below the {bench('gross_profit_margin'):.0f}% benchmark. "
            "Tighten ingredient portioning and renegotiate supplier prices."
        )
    if rates["ingredient_cost_ratio"] > bench("ingredient_cost_ratio"):
        candidates.append(
            f"Ingredient cost ratio is {rates['ingredient_cost_ratio']:.1%} versus the "
            f"{bench('ingredient_cost_ratio'):.0%} benchmark. Consolidate bulk purchasing and standardise recipes."
        )
    delivery_total = rates["commission_rate"] + rates["platform_fee_rate"]
    if delivery_total > bench("delivery_fee_total"):
        candidates.append(
            f"Commission and platform fees total {delivery_total:.1%} of price. Shift part of the order flow "
            "to in-store and self-pickup channels and negotiate lower commission tiers."
        )
    if rates["packaging_cost_ratio"] > bench("packaging_cost_ratio"):
        candidates.append(
            f"Packaging cost ratio is {rates['packaging_cost_ratio']:.1%}, above the "
            f"{bench('packaging_cost_ratio'):.0%} benchmark. Switch to lower-cost, standardised packaging."
        )
    if results["rent_to_revenue"] > bench("rent_to_revenue"):
        candidates.append(
            f"Rent is {results['rent_to_revenue']:.1%} of revenue, above the {bench('rent_to_revenue'):.0%} benchmark. "
            "Review lease terms or prioritise sites with higher traffic."
        )
    if results["labor_to_revenue"] > bench("labor_to_revenue"):
        candidates.append(
            f"Labor cost is {results['labor_to_revenue']:.1%} of revenue, above the "
            f"{bench('labor_to_revenue'):.0%} benchmark. Align shift scheduling with the demand curve."
        )
    if project.conversion_rate < bench("conversion_rate"):
        candidates.append(
            f"In-store conversion of {project.conversion_rate:.1%} is below the {bench('conversion_rate'):.0%} "
            "benchmark. Improve storefront visibility, menu presentation and combo offers."
        )
    if ranking and ranking[0][1] > 0:
        top_name, top_impact = ranking[0]
        candidates.append(
            f"Monthly net profit is most sensitive to '{top_name}' (about {top_impact:,.0f} CNY per 10% change); "
            "treat it as the primary control variable and review it weekly."
        )

    for text in GENERIC_SUGGESTIONS:
        if len(candidates) >= 3:
            break
        if text not in candidates:
            candidates.append(text)
    return candidates[:5]


def perform_sensitivity_analysis(project: Project, analysis_results: Dict[str, Any]) -> Dict[str, Any]:
    """Rank factors by impact on monthly net profit of a 10% change, and build suggestions."""
    baseline = _evaluate(project)
    base_net = baseline["net_profit"]

    ranking: List[Tuple[str, float]] = []
    for factor in SENSITIVITY_FACTORS:
        value = float(getattr(project, factor))
        if value == 0.0:
            impact = 0.0
        else:
            variant = copy.deepcopy(project)
            new_value = value * (1.0 + SENSITIVITY_CHANGE)
            if factor in RATIO_FIELDS:
                new_value = min(new_value, 1.0)
            setattr(variant, factor, new_value)
            impact = abs(_evaluate(variant)["net_profit"] - base_net)
        ranking.append((factor, float(impact)))
    ranking.sort(key=lambda item: item[1], reverse=True)

    results = dict(baseline)
    results.update(analysis_results or {})
    suggestions = _build_suggestions(project, results, ranking)
    return {"suggestions": suggestions, "sensitivity_analysis": ranking}
