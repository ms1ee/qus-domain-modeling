"""Cost structure analysis, profitability KPIs, contribution margin and sensitivity."""

from __future__ import annotations

from typing import Dict, List, Tuple

from ..core.project_models import Project
from ..core.validation import BENCHMARKS
from .prediction_engine import predict_daily_orders

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36
PAYBACK_CAP_MONTHS = 999.0          # reported when the store never pays back
BREAK_EVEN_CAP_ORDERS = 99999.0     # reported when no break-even exists

# Tiered cost structures: (monthly revenue threshold, discount), highest first.
INGREDIENT_VOLUME_TIERS: Tuple[Tuple[float, float], ...] = ((150000.0, 0.08), (80000.0, 0.05))
PLATFORM_FEE_TIERS: Tuple[Tuple[float, float], ...] = ((90000.0, 0.10),)

SENSITIVITY_SHOCK = 0.10
SENSITIVITY_FACTORS: Tuple[str, ...] = (
    "avg_item_price",
    "daily_customers",
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
    "monthly_rent",
    "monthly_labor_cost",
    "monthly_marketing_cost",
)


def _tier_discount(revenue: float, tiers: Tuple[Tuple[float, float], ...]) -> float:
    for threshold, discount in tiers:
        if revenue >= threshold:
            return discount
    return 0.0


def compute_monthly_financials(project: Project, daily_orders: float) -> Dict[str, float]:
    """Monthly P&L components for a given average daily order volume."""
    daily = max(0.0, float(daily_orders))
    price = float(project.avg_item_price)
    monthly_orders = daily * DAYS_PER_MONTH
    revenue = monthly_orders * price

    ingredient_discount = _tier_discount(revenue, INGREDIENT_VOLUME_TIERS)
    platform_discount = _tier_discount(revenue, PLATFORM_FEE_TIERS)

    ingredient = revenue * project.ingredient_cost_ratio * (1.0 - ingredient_discount)
    packaging = revenue * project.packaging_cost_ratio
    cogs = ingredient + packaging
    gross_profit = revenue - cogs

    commission = revenue * project.commission_rate
    platform_fee = revenue * project.platform_fee_rate * (1.0 - platform_discount)
    selling_variable = commission + platform_fee
    contribution = gross_profit - selling_variable

    depreciation = project.initial_investment / DEPRECIATION_MONTHS
    rent = project.monthly_rent
    labor = project.monthly_labor_cost
    marketing = project.monthly_marketing_cost
    fixed_total = rent + labor + marketing + depreciation
    net_profit = contribution - fixed_total

    gross_margin = gross_profit / revenue * 100.0 if revenue > 0 else 0.0
    unit_contribution = contribution / monthly_orders if monthly_orders > 0 else 0.0

    return {
        "monthly_orders": monthly_orders,
        "monthly_revenue": revenue,
        "ingredient_cost": ingredient,
        "packaging_cost": packaging,
        "monthly_cogs": cogs,
        "monthly_gross_profit": gross_profit,
        "gross_profit_margin": gross_margin,
        "commission_cost": commission,
        "platform_fee_cost": platform_fee,
        "monthly_variable_selling_costs": selling_variable,
        "monthly_contribution": contribution,
        "unit_contribution": unit_contribution,
        "rent": rent,
        "labor": labor,
        "marketing": marketing,
        "depreciation": depreciation,
        "monthly_fixed_costs": fixed_total,
        "net_profit": net_profit,
        "ingredient_discount_rate": ingredient_discount,
        "platform_fee_discount_rate": platform_discount,
    }


def analyze_costs_and_profits(project: Project, prediction_results: dict) -> dict:
    """Compute KPIs, cost structure and break-even figures.

    No value in the returned dictionary is None; a store that never pays back
    reports ``PAYBACK_CAP_MONTHS``.
    """
    daily = float(prediction_results["predicted_daily_orders"])
    fin = compute_monthly_financials(project, daily)

    net = fin["net_profit"]
    if net > 0:
        payback = min(project.initial_investment / net, PAYBACK_CAP_MONTHS)
    else:
        payback = PAYBACK_CAP_MONTHS

    unit_contribution = fin["unit_contribution"]
    if unit_contribution > 0:
        break_even = min(
            fin["monthly_fixed_costs"] / (DAYS_PER_MONTH * unit_contribution),
            BREAK_EVEN_CAP_ORDERS,
        )
    else:
        break_even = BREAK_EVEN_CAP_ORDERS

    return {
        "predicted_daily_orders": daily,
        "avg_item_price": float(project.avg_item_price),
        "monthly_orders": fin["monthly_orders"],
        "monthly_revenue": fin["monthly_revenue"],
        "monthly_gross_profit": fin["monthly_gross_profit"],
        "gross_profit_margin": fin["gross_profit_margin"],
        "monthly_contribution": fin["monthly_contribution"],
        "unit_contribution": unit_contribution,
        "monthly_fixed_costs": fin["monthly_fixed_costs"],
        "net_profit": net,
        "annual_net_profit": net * 12.0,
        "payback_period_months": float(payback),
        "break_even_orders_per_day": float(break_even),
        "ingredient_discount_rate": fin["ingredient_discount_rate"],
        "platform_fee_discount_rate": fin["platform_fee_discount_rate"],
        "cost_breakdown": {
            "ingredient": fin["ingredient_cost"],
            "packaging": fin["packaging_cost"],
            "commission": fin["commission_cost"],
            "platform_fee": fin["platform_fee_cost"],
            "rent": fin["rent"],
            "labor": fin["labor"],
            "marketing": fin["marketing"],
            "depreciation": fin["depreciation"],
        },
    }


def _net_profit_for(project: Project) -> float:
    prediction = predict_daily_orders(project)
    return float(analyze_costs_and_profits(project, prediction)["net_profit"])


def perform_sensitivity_analysis(project: Project, analysis_results: dict) -> dict:
    """One-at-a-time sensitivity (+/-10%) on monthly net profit, plus suggestions."""
    swings: List[Tuple[str, float]] = []
    for factor in SENSITIVITY_FACTORS:
        base_value = float(getattr(project, factor))
        up = project.copy_with(**{factor: base_value * (1.0 + SENSITIVITY_SHOCK)})
        down = project.copy_with(**{factor: base_value * (1.0 - SENSITIVITY_SHOCK)})
        swing = abs(_net_profit_for(up) - _net_profit_for(down))
        swings.append((factor, round(swing, 2)))
    swings.sort(key=lambda item: item[1], reverse=True)

    suggestions = _build_suggestions(project, analysis_results, swings)
    return {"suggestions": suggestions, "sensitivity_analysis": swings}


def _build_suggestions(project: Project, results: dict, sensitivity: List[Tuple[str, float]]) -> List[str]:
    suggestions: List[str] = []
    revenue = float(results.get("monthly_revenue", 0.0))
    net = float(results.get("net_profit", 0.0))
    payback = float(results.get("payback_period_months", PAYBACK_CAP_MONTHS))
    gross_margin = float(results.get("gross_profit_margin", 0.0))

    if net < 0:
        suggestions.append(
            "Monthly net profit is negative: raise daily orders or average item price, or reduce fixed costs."
        )
    else:
        suggestions.append("Monthly net profit is positive under current assumptions.")

    benchmark_margin = BENCHMARKS["gross_profit_margin"].industry_value
    if gross_margin < benchmark_margin:
        suggestions.append(
            f"Gross profit margin {gross_margin:.1f}% is below the industry benchmark of {benchmark_margin:.0f}%: "
            "review ingredient purchasing and portion control."
        )

    if payback >= PAYBACK_CAP_MONTHS:
        suggestions.append("The initial investment is not recovered under current assumptions.")
    elif payback > BENCHMARKS["payback_period_months"].industry_value:
        suggestions.append(
            f"Payback period of {payback:.1f} months exceeds the benchmark of "
            f"{BENCHMARKS['payback_period_months'].industry_value:.0f} months."
        )

    if revenue > 0:
        rent_ratio = project.monthly_rent / revenue
        labor_ratio = project.monthly_labor_cost / revenue
        if rent_ratio > BENCHMARKS["rent_to_revenue"].industry_value:
            suggestions.append(
                f"Rent takes {rent_ratio:.1%} of revenue (benchmark 10%): consider renegotiating the lease or a smaller site."
            )
        if labor_ratio > BENCHMARKS["labor_to_revenue"].industry_value:
            suggestions.append(
                f"Labor takes {labor_ratio:.1%} of revenue (benchmark 25%): optimize shift scheduling."
            )

    if project.ingredient_cost_ratio > BENCHMARKS["ingredient_cost_ratio"].industry_value:
        suggestions.append("Ingredient cost ratio is above benchmark: negotiate bulk purchasing discounts.")

    if project.conversion_rate < BENCHMARKS["conversion_rate"].industry_value:
        suggestions.append("In-store conversion is below benchmark: improve exposure and menu-category match.")

    if sensitivity:
        suggestions.append(
            f"Net profit is most sensitive to '{sensitivity[0][0]}': prioritize managing this factor."
        )
    return suggestions
