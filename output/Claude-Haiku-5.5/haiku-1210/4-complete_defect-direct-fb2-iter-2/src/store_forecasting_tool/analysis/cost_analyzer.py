"""Cost structure, contribution, break-even, profit and sensitivity analysis."""
from __future__ import annotations

from dataclasses import replace
from typing import Any, Dict, List, Tuple

from ..core.project_models import Project
from .prediction_engine import predict_daily_orders

DAYS_PER_MONTH = 30
NEVER_PAYBACK_MONTHS = 999.0
UNREACHABLE_BREAK_EVEN = 999999.0
INGREDIENT_TIERS = ((150000.0, 0.95), (80000.0, 0.97))  # (monthly revenue threshold, multiplier)
DELIVERY_SUBSIDY_ORDER_THRESHOLD = 6000  # monthly orders
DELIVERY_SUBSIDY_RATE = 0.01  # share of revenue received as delivery subsidy
SENSITIVITY_SHIFT = 0.10
SCENARIO_SCALES = (0.70, 0.85, 1.00, 1.15, 1.30)

GROSS_MARGIN_BENCHMARK = 0.60
RENT_RATIO_BENCHMARK = 0.15
LABOR_RATIO_BENCHMARK = 0.30
SAFETY_MARGIN_BENCHMARK = 0.15
PAYBACK_BENCHMARK_MONTHS = 36.0
INGREDIENT_RATIO_BENCHMARK = 0.35

SENSITIVITY_FACTORS = (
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
    "subsidy_rate",
    "price_elasticity",
    "category_influence_factor",
)


def ingredient_tier_multiplier(monthly_revenue: float) -> float:
    """Bulk-purchase ingredient discount based on monthly revenue tiers."""
    for threshold, multiplier in INGREDIENT_TIERS:
        if monthly_revenue >= threshold:
            return multiplier
    return 1.0


def compute_financials(project: Project, daily_orders: float, unit_price: float) -> Dict[str, Any]:
    """Monthly financial model for a given daily order volume and customer unit price."""
    monthly_orders = daily_orders * DAYS_PER_MONTH
    monthly_revenue = monthly_orders * unit_price
    tier = ingredient_tier_multiplier(monthly_revenue)

    ingredient_cost = monthly_revenue * project.ingredient_cost_ratio * tier
    packaging_cost = monthly_revenue * project.packaging_cost_ratio
    commission_cost = monthly_revenue * project.commission_rate
    platform_fee_cost = monthly_revenue * project.platform_fee_rate
    variable_total = ingredient_cost + packaging_cost + commission_cost + platform_fee_cost

    delivery_subsidy = (
        monthly_revenue * DELIVERY_SUBSIDY_RATE
        if monthly_orders >= DELIVERY_SUBSIDY_ORDER_THRESHOLD
        else 0.0
    )

    depreciation = project.initial_investment / max(project.depreciation_years * 12.0, 1e-9)
    fixed_costs = {
        "rent": project.monthly_rent,
        "labor": project.monthly_labor_cost,
        "marketing": project.monthly_marketing_cost,
        "depreciation": depreciation,
    }
    fixed_total = sum(fixed_costs.values())

    contribution = monthly_revenue - variable_total + delivery_subsidy
    gross_profit = monthly_revenue - ingredient_cost - packaging_cost
    gross_margin = gross_profit / monthly_revenue if monthly_revenue > 0 else 0.0
    net_profit = contribution - fixed_total

    return {
        "monthly_orders": monthly_orders,
        "monthly_revenue": monthly_revenue,
        "ingredient_tier": tier,
        "ingredient_cost": ingredient_cost,
        "packaging_cost": packaging_cost,
        "commission_cost": commission_cost,
        "platform_fee_cost": platform_fee_cost,
        "delivery_subsidy": delivery_subsidy,
        "variable_total": variable_total,
        "fixed_costs": fixed_costs,
        "fixed_total": fixed_total,
        "contribution": contribution,
        "gross_profit": gross_profit,
        "gross_profit_margin": gross_margin,
        "net_profit": net_profit,
    }


def _variable_cost_per_order(project: Project, unit_price: float, tier: float) -> float:
    return unit_price * (
        project.ingredient_cost_ratio * tier
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )


def analyze_costs_and_profits(project: Project, prediction_results: Dict[str, Any]) -> Dict[str, Any]:
    """Analyze cost structure, contribution margin, break-even and profitability."""
    daily_orders = float(prediction_results["predicted_daily_orders"])
    unit_price = float(
        prediction_results.get(
            "customer_unit_price", project.avg_item_price * (1.0 - project.subsidy_rate)
        )
    )

    fin = compute_financials(project, daily_orders, unit_price)
    net_profit = fin["net_profit"]
    investment = project.initial_investment

    if net_profit > 0:
        payback = investment / net_profit if investment > 0 else 0.0
        payback = min(payback, NEVER_PAYBACK_MONTHS)
    else:
        payback = NEVER_PAYBACK_MONTHS
    payback_achievable = net_profit > 0 and payback < NEVER_PAYBACK_MONTHS

    tier = fin["ingredient_tier"]
    variable_per_order = _variable_cost_per_order(project, unit_price, tier)
    contribution_per_order = unit_price - variable_per_order
    contribution_margin_ratio = contribution_per_order / unit_price if unit_price > 0 else 0.0

    if contribution_per_order > 0:
        break_even_monthly = min(fin["fixed_total"] / contribution_per_order, UNREACHABLE_BREAK_EVEN)
    else:
        break_even_monthly = UNREACHABLE_BREAK_EVEN
    break_even_daily = break_even_monthly / DAYS_PER_MONTH

    if break_even_monthly >= UNREACHABLE_BREAK_EVEN:
        safety_margin = -1.0
    elif fin["monthly_orders"] > 0:
        safety_margin = (fin["monthly_orders"] - break_even_monthly) / fin["monthly_orders"]
    else:
        safety_margin = 0.0

    shares = project.category_shares()
    category_contribution = {
        cat: contribution_per_order * share for cat, share in shares.items()
    }

    return {
        "predicted_daily_orders": daily_orders,
        "avg_item_price": unit_price,
        "original_item_price": project.avg_item_price,
        "monthly_orders": fin["monthly_orders"],
        "daily_revenue": unit_price * daily_orders,
        "monthly_revenue": fin["monthly_revenue"],
        "annual_revenue": fin["monthly_revenue"] * 12.0,
        "ingredient_tier": tier,
        "monthly_variable_costs": {
            "ingredient": fin["ingredient_cost"],
            "packaging": fin["packaging_cost"],
            "commission": fin["commission_cost"],
            "platform_fee": fin["platform_fee_cost"],
            "total": fin["variable_total"],
        },
        "monthly_delivery_subsidy_income": fin["delivery_subsidy"],
        "monthly_fixed_costs": {**fin["fixed_costs"], "total": fin["fixed_total"]},
        "monthly_fixed_cost_total": fin["fixed_total"],
        "cost_structure": {"fixed": fin["fixed_total"], "variable": fin["variable_total"]},
        "variable_cost_per_order": variable_per_order,
        "contribution_per_order": contribution_per_order,
        "contribution_margin_ratio": contribution_margin_ratio,
        "monthly_contribution": fin["contribution"],
        "category_unit_contribution": category_contribution,
        "monthly_gross_profit": fin["gross_profit"],
        "gross_profit_margin": fin["gross_profit_margin"],
        "net_profit": net_profit,
        "annual_net_profit": net_profit * 12.0,
        "initial_investment": investment,
        "payback_period_months": payback,
        "payback_achievable": payback_achievable,
        "break_even_daily_orders": break_even_daily,
        "break_even_monthly_orders": break_even_monthly,
        "safety_margin": safety_margin,
    }


def _evaluate_net_profit(project: Project) -> float:
    prediction = predict_daily_orders(project)
    return float(analyze_costs_and_profits(project, prediction)["net_profit"])


def perform_sensitivity_analysis(project: Project, analysis_results: Dict[str, Any]) -> Dict[str, Any]:
    """Rank factors by monthly net-profit swing when each is moved by +/-10%.

    Returns ``sensitivity_analysis`` (list of (factor name, swing) sorted by absolute
    swing, descending; swing = net profit at +10% minus net profit at -10%) and
    ``suggestions`` (list of key decision suggestions).
    """
    swings: List[Tuple[str, float]] = []
    for factor in SENSITIVITY_FACTORS:
        base_value = getattr(project, factor)
        up_project = replace(project, **{factor: base_value * (1.0 + SENSITIVITY_SHIFT)})
        down_project = replace(project, **{factor: base_value * (1.0 - SENSITIVITY_SHIFT)})
        swing = _evaluate_net_profit(up_project) - _evaluate_net_profit(down_project)
        swings.append((factor, float(round(swing, 2))))

    swings.sort(key=lambda item: abs(item[1]), reverse=True)
    suggestions = _build_suggestions(project, analysis_results or {}, swings)
    return {"sensitivity_analysis": swings, "suggestions": suggestions}


def _resolve_core_values(project: Project, results: Dict[str, Any]) -> Dict[str, Any]:
    """Get every value the suggestions need, deriving any that the caller did not supply."""
    unit_price = float(
        results.get("avg_item_price", project.avg_item_price * (1.0 - project.subsidy_rate))
    )
    daily = float(results.get("predicted_daily_orders", 0.0))
    monthly_orders = float(results.get("monthly_orders", daily * DAYS_PER_MONTH))
    fin = compute_financials(project, daily, unit_price)

    net_profit = float(results.get("net_profit", fin["net_profit"]))
    monthly_revenue = float(results.get("monthly_revenue", fin["monthly_revenue"]))
    gross_margin = float(results.get("gross_profit_margin", fin["gross_profit_margin"]))
    payback = float(results.get("payback_period_months", NEVER_PAYBACK_MONTHS))
    payback_achievable = bool(
        results.get("payback_achievable", net_profit > 0 and payback < NEVER_PAYBACK_MONTHS)
    )

    if "safety_margin" in results:
        safety = float(results["safety_margin"])
    else:
        cpo = unit_price - _variable_cost_per_order(project, unit_price, fin["ingredient_tier"])
        if cpo > 0 and monthly_orders > 0:
            break_even = fin["fixed_total"] / cpo
            safety = (monthly_orders - break_even) / monthly_orders
        else:
            safety = -1.0

    return {
        "net_profit": net_profit,
        "monthly_revenue": monthly_revenue,
        "gross_profit_margin": gross_margin,
        "payback": payback,
        "payback_achievable": payback_achievable,
        "safety_margin": safety,
    }


def _subsidy_decision(project: Project, net_profit: float) -> str:
    """Compare current net profit with a no-subsidy scenario to make the subsidy decision."""
    if project.subsidy_rate <= 0:
        return "Platform subsidy is off; keep it off unless it measurably lifts net profit."
    no_subsidy = replace(project, subsidy_rate=0.0)
    net_without = _evaluate_net_profit(no_subsidy)
    if net_without > net_profit:
        return (
            f"Subsidy decision: reduce or drop the {project.subsidy_rate:.1%} platform subsidy; "
            f"net profit would be {net_without - net_profit:,.2f} per month higher without it."
        )
    return (
        f"Subsidy decision: keep the {project.subsidy_rate:.1%} platform subsidy; it adds "
        f"{net_profit - net_without:,.2f} per month of net profit through higher order volume."
    )


def _build_suggestions(
    project: Project, results: Dict[str, Any], sensitivity: List[Tuple[str, float]]
) -> List[str]:
    values = _resolve_core_values(project, results)
    suggestions: List[str] = []

    net_profit = values["net_profit"]
    gross_margin = values["gross_profit_margin"]
    payback = values["payback"]
    payback_ok = values["payback_achievable"] and payback <= PAYBACK_BENCHMARK_MONTHS
    safety = values["safety_margin"]

    # Overall investment decision.
    if net_profit > 0 and payback_ok and safety >= SAFETY_MARGIN_BENCHMARK:
        suggestions.append("Recommendation: proceed with the investment; the project meets profit, payback and safety benchmarks.")
    elif net_profit > 0 and values["payback_achievable"]:
        suggestions.append(
            "Recommendation: conditional approval; the store is profitable but payback or safety margin "
            "falls short of benchmarks, so improve these before committing."
        )
    else:
        suggestions.append(
            "Recommendation: do not invest under current assumptions; the store does not generate "
            "positive net profit or pay back the investment."
        )

    if net_profit <= 0:
        suggestions.append(
            "Volume decision: raise order volume through higher exposure or conversion, or reduce "
            "rent, labor and marketing costs, until monthly net profit turns positive."
        )

    suggestions.append(_subsidy_decision(project, net_profit))

    if gross_margin < GROSS_MARGIN_BENCHMARK:
        suggestions.append(
            f"Pricing decision: gross profit margin {gross_margin:.1%} is below the "
            f"{GROSS_MARGIN_BENCHMARK:.0%} benchmark; review menu pricing and ingredient procurement."
        )

    if project.ingredient_cost_ratio > INGREDIENT_RATIO_BENCHMARK:
        suggestions.append(
            "Cost decision: ingredient cost ratio exceeds the 35% benchmark; negotiate bulk purchasing "
            "to reach the discount tiers."
        )

    if not values["payback_achievable"]:
        suggestions.append("Payback decision: the investment does not pay back under current assumptions.")
    elif payback > PAYBACK_BENCHMARK_MONTHS:
        suggestions.append(
            f"Payback decision: payback period {payback:.1f} months exceeds the "
            f"{PAYBACK_BENCHMARK_MONTHS:.0f}-month benchmark; reduce the initial investment or raise profit."
        )

    if safety < SAFETY_MARGIN_BENCHMARK:
        suggestions.append(
            f"Risk decision: safety margin {safety:.1%} is low; orders can fall only a little before losses start."
        )

    monthly_revenue = values["monthly_revenue"]
    if monthly_revenue > 0:
        rent_ratio = project.monthly_rent / monthly_revenue
        labor_ratio = project.monthly_labor_cost / monthly_revenue
        if rent_ratio > RENT_RATIO_BENCHMARK:
            suggestions.append(
                f"Cost decision: rent takes {rent_ratio:.1%} of revenue (benchmark {RENT_RATIO_BENCHMARK:.0%}); "
                "consider renegotiating the lease."
            )
        if labor_ratio > LABOR_RATIO_BENCHMARK:
            suggestions.append(
                f"Cost decision: labor takes {labor_ratio:.1%} of revenue (benchmark {LABOR_RATIO_BENCHMARK:.0%}); "
                "optimize staffing schedules."
            )

    if sensitivity:
        top_factor, top_swing = sensitivity[0]
        suggestions.append(
            f"Priority decision: most sensitive factor is {top_factor} (net profit swing {top_swing:,.2f} per month "
            "for a 10% change); focus management effort there."
        )

    if len(suggestions) == 1:
        suggestions.append("All key metrics are within industry benchmarks.")
    return suggestions
