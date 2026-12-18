"""Cost structure, contribution margin, break-even and sensitivity analysis."""

from __future__ import annotations

from dataclasses import replace
from typing import Any, Dict, List, Tuple

from ..core.project_models import Project
from .prediction_engine import predict_daily_orders

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36
NEVER_PAYS_BACK = float("inf")

GROSS_MARGIN_BENCHMARK = 60.0       # percent
LABOR_RATIO_BENCHMARK = 0.30
RENT_RATIO_BENCHMARK = 0.12
MARKETING_RATIO_BENCHMARK = 0.05
PLATFORM_RATIO_BENCHMARK = 0.25
PAYBACK_BENCHMARK = 36.0            # months
SAFETY_MARGIN_BENCHMARK = 20.0      # percent above break-even

SENSITIVITY_STEP = 0.10
SENSITIVITY_FACTORS = (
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
)

# Tiered cost structures: (threshold, multiplier/reduction), highest threshold first.
INGREDIENT_TIERS = ((9000.0, 0.90), (6000.0, 0.95))          # monthly orders -> ingredient multiplier
DELIVERY_SUBSIDY_TIERS = ((500000.0, 0.005),)                # monthly revenue -> platform fee reduction


def _tier_multiplier(value: float, tiers: Tuple[Tuple[float, float], ...]) -> float:
    for threshold, multiplier in tiers:
        if value >= threshold:
            return multiplier
    return 1.0


def _tier_reduction(value: float, tiers: Tuple[Tuple[float, float], ...]) -> float:
    for threshold, reduction in tiers:
        if value >= threshold:
            return reduction
    return 0.0


def _payback(initial_investment: float, net_profit: float) -> float:
    if net_profit <= 0:
        return NEVER_PAYS_BACK
    if initial_investment <= 0:
        return 0.0
    return initial_investment / net_profit


def _unit_economics(project: Project, daily_orders: float) -> Dict[str, Any]:
    """Compute monthly economics for a given average daily order volume."""
    price = project.avg_item_price
    monthly_orders = daily_orders * DAYS_PER_MONTH
    monthly_revenue = monthly_orders * price

    ingredient_multiplier = _tier_multiplier(monthly_orders, INGREDIENT_TIERS)
    ingredient_ratio = project.ingredient_cost_ratio * ingredient_multiplier
    platform_fee_ratio = max(
        project.platform_fee_rate - _tier_reduction(monthly_revenue, DELIVERY_SUBSIDY_TIERS), 0.0
    )
    packaging_ratio = project.packaging_cost_ratio
    commission_ratio = project.commission_rate

    ingredient_per_order = price * ingredient_ratio
    packaging_per_order = price * packaging_ratio
    commission_per_order = price * commission_ratio
    platform_per_order = price * platform_fee_ratio
    variable_cost_per_order = ingredient_per_order + packaging_per_order + commission_per_order + platform_per_order
    contribution_per_order = price - variable_cost_per_order

    depreciation = project.initial_investment / DEPRECIATION_MONTHS
    fixed_breakdown = {
        "rent": project.monthly_rent,
        "core_labor": project.monthly_labor_cost,
        "marketing": project.monthly_marketing_cost,
        "equipment_depreciation": depreciation,
    }
    fixed_monthly = sum(fixed_breakdown.values())
    variable_monthly = variable_cost_per_order * monthly_orders
    total_monthly_cost = fixed_monthly + variable_monthly
    net_profit = monthly_revenue - total_monthly_cost

    cogs_ratio = ingredient_ratio + packaging_ratio
    gross_profit_margin = (1.0 - cogs_ratio) * 100.0 if price > 0 else 0.0

    if contribution_per_order > 0:
        break_even_daily = fixed_monthly / (contribution_per_order * DAYS_PER_MONTH)
    else:
        break_even_daily = NEVER_PAYS_BACK

    return {
        "monthly_orders": float(monthly_orders),
        "monthly_revenue": float(monthly_revenue),
        "ingredient_multiplier": float(ingredient_multiplier),
        "platform_fee_rate_effective": float(platform_fee_ratio),
        "variable_cost_per_order": float(variable_cost_per_order),
        "contribution_per_order": float(contribution_per_order),
        "variable_breakdown_per_order": {
            "ingredients": float(ingredient_per_order),
            "packaging": float(packaging_per_order),
            "commission": float(commission_per_order),
            "platform_fee": float(platform_per_order),
        },
        "fixed_breakdown_monthly": {key: float(value) for key, value in fixed_breakdown.items()},
        "fixed_monthly": float(fixed_monthly),
        "variable_monthly": float(variable_monthly),
        "total_monthly_cost": float(total_monthly_cost),
        "net_profit": float(net_profit),
        "gross_profit_margin": float(gross_profit_margin),
        "break_even_daily_orders": float(break_even_daily),
    }


def analyze_costs_and_profits(project: Project, prediction_results: Dict[str, Any]) -> Dict[str, Any]:
    """Compute profitability KPIs and cost structure for a project.

    All returned values are numeric (payback is ``float('inf')`` when the store
    never pays back); none are None.
    """
    daily_orders = float(prediction_results["predicted_daily_orders"])
    econ = _unit_economics(project, daily_orders)
    price = float(project.avg_item_price)
    customer_unit_price = float(
        prediction_results.get("customer_unit_price", price * (1.0 - project.platform_subsidy_rate))
    )
    payback = _payback(project.initial_investment, econ["net_profit"])

    break_even = econ["break_even_daily_orders"]
    if break_even != NEVER_PAYS_BACK and break_even > 0:
        safety_margin = (daily_orders - break_even) / break_even * 100.0
    else:
        safety_margin = 0.0

    contribution_rate = econ["contribution_per_order"] / price * 100.0 if price > 0 else 0.0

    return {
        "predicted_daily_orders": daily_orders,
        "avg_item_price": price,
        "customer_unit_price": customer_unit_price,
        "gross_profit_margin": econ["gross_profit_margin"],
        "net_profit": econ["net_profit"],
        "payback_period_months": float(payback),
        "monthly_orders": econ["monthly_orders"],
        "monthly_revenue": econ["monthly_revenue"],
        "monthly_total_cost": econ["total_monthly_cost"],
        "variable_cost_per_order": econ["variable_cost_per_order"],
        "variable_cost_breakdown_per_order": econ["variable_breakdown_per_order"],
        "contribution_per_order": econ["contribution_per_order"],
        "contribution_margin_rate": float(contribution_rate),
        "fixed_costs_monthly": econ["fixed_monthly"],
        "fixed_cost_breakdown": econ["fixed_breakdown_monthly"],
        "cost_classification": {
            "fixed": ["rent", "core_labor", "marketing", "equipment_depreciation"],
            "variable": ["ingredients", "packaging", "commission", "platform_fee"],
        },
        "ingredient_tier_multiplier": econ["ingredient_multiplier"],
        "platform_fee_rate_effective": econ["platform_fee_rate_effective"],
        "break_even_daily_orders": float(break_even),
        "safety_margin_percent": float(safety_margin),
    }


def break_even_scenarios(project: Project, analysis_results: Dict[str, Any], points: int = 40) -> Dict[str, Any]:
    """Revenue and total cost across a range of daily order volumes."""
    base_orders = float(analysis_results["predicted_daily_orders"])
    break_even = float(analysis_results.get("break_even_daily_orders", NEVER_PAYS_BACK))
    candidates = [base_orders * 2.0, 1.0]
    if break_even != NEVER_PAYS_BACK and break_even > 0:
        candidates.append(break_even * 1.5)
    upper = max(candidates)

    orders: List[float] = []
    revenue: List[float] = []
    cost: List[float] = []
    for i in range(points + 1):
        volume = upper * i / points
        econ = _unit_economics(project, volume)
        orders.append(volume)
        revenue.append(econ["monthly_revenue"])
        cost.append(econ["total_monthly_cost"])

    return {
        "orders": orders,
        "monthly_revenue": revenue,
        "monthly_total_cost": cost,
        "break_even_daily_orders": break_even,
        "predicted_daily_orders": base_orders,
    }


def _net_profit_for(project: Project) -> float:
    prediction = predict_daily_orders(project)
    return float(analyze_costs_and_profits(project, prediction)["net_profit"])


def _factor_swing(project: Project, factor: str) -> float:
    base_value = float(getattr(project, factor))
    up = replace(project, **{factor: base_value * (1.0 + SENSITIVITY_STEP)})
    down = replace(project, **{factor: base_value * (1.0 - SENSITIVITY_STEP)})
    return abs(_net_profit_for(up) - _net_profit_for(down))


def _build_suggestions(
    project: Project,
    analysis_results: Dict[str, Any],
    ranking: List[Tuple[str, float]],
) -> List[str]:
    candidates: List[str] = []
    monthly_revenue = float(analysis_results.get("monthly_revenue", 0.0))
    gross_margin = float(analysis_results["gross_profit_margin"])
    payback = float(analysis_results["payback_period_months"])
    break_even = float(analysis_results.get("break_even_daily_orders", NEVER_PAYS_BACK))
    predicted = float(analysis_results["predicted_daily_orders"])

    if gross_margin < GROSS_MARGIN_BENCHMARK:
        candidates.append(
            f"Gross profit margin is {gross_margin:.1f}%, below the {GROSS_MARGIN_BENCHMARK:.0f}% benchmark; "
            f"tighten portion control and renegotiate ingredient purchasing "
            f"(ingredient ratio {project.ingredient_cost_ratio:.0%})."
        )

    if monthly_revenue > 0:
        labor_ratio = project.monthly_labor_cost / monthly_revenue
        if labor_ratio > LABOR_RATIO_BENCHMARK:
            candidates.append(
                f"Core labor takes {labor_ratio:.0%} of revenue (benchmark <= {LABOR_RATIO_BENCHMARK:.0%}); "
                f"align shift schedules with the weekday/weekend demand curves to cut idle hours."
            )
        rent_ratio = project.monthly_rent / monthly_revenue
        if rent_ratio > RENT_RATIO_BENCHMARK:
            candidates.append(
                f"Rent takes {rent_ratio:.0%} of revenue (benchmark <= {RENT_RATIO_BENCHMARK:.0%}); "
                f"renegotiate the lease or evaluate a location with higher traffic."
            )
        marketing_ratio = project.monthly_marketing_cost / monthly_revenue
        if marketing_ratio > MARKETING_RATIO_BENCHMARK:
            candidates.append(
                f"Marketing takes {marketing_ratio:.0%} of revenue (benchmark <= {MARKETING_RATIO_BENCHMARK:.0%}); "
                f"shift promotional spend toward high-conversion channels."
            )

    platform_ratio = project.commission_rate + project.platform_fee_rate
    if platform_ratio > PLATFORM_RATIO_BENCHMARK:
        candidates.append(
            f"Platform commission and fees total {platform_ratio:.0%} of price; grow direct-channel orders "
            f"and negotiate fee tiers with platforms."
        )

    if payback == NEVER_PAYS_BACK or payback > PAYBACK_BENCHMARK:
        payback_text = "never pays back" if payback == NEVER_PAYS_BACK else f"is {payback:.1f} months"
        candidates.append(
            f"Payback period {payback_text} (benchmark <= {PAYBACK_BENCHMARK:.0f} months); "
            f"reduce the initial investment or raise average daily orders."
        )

    if break_even != NEVER_PAYS_BACK and break_even > 0 and predicted > 0:
        margin = (predicted - break_even) / break_even * 100.0
        if margin < SAFETY_MARGIN_BENCHMARK:
            candidates.append(
                f"Predicted {predicted:.0f} orders/day is only {margin:.0f}% above the break-even "
                f"of {break_even:.0f} orders/day; prioritize traffic growth and conversion."
            )

    if ranking:
        top_factor, top_swing = ranking[0]
        candidates.append(
            f"The most sensitive driver is '{top_factor}' (net profit swing {top_swing:.0f} for a "
            f"{SENSITIVITY_STEP:.0%} change); assign an owner and monitor it weekly."
        )

    generic = [
        "Review the category mix: raise the share of high-margin beverages and combos to lift contribution per order.",
        "Test the platform subsidy rate against its price elasticity to find the volume-maximizing setting.",
        "Align staffing and inventory with the weekday, weekend and holiday demand curves.",
    ]
    for text in generic:
        if len(candidates) >= 5:
            break
        candidates.append(text)

    return candidates[:5]


def perform_sensitivity_analysis(project: Project, analysis_results: Dict[str, Any]) -> Dict[str, Any]:
    """Rank factors by impact on net profit and generate improvement suggestions.

    Returns ``{"suggestions": [...], "sensitivity_analysis": [(factor, swing), ...]}``
    where swing is the absolute net profit change between a +10% and a -10%
    change of the factor; the list is sorted by impact (largest first).
    """
    ranking: List[Tuple[str, float]] = [
        (factor, round(_factor_swing(project, factor), 2)) for factor in SENSITIVITY_FACTORS
    ]
    ranking.sort(key=lambda item: item[1], reverse=True)
    suggestions = _build_suggestions(project, analysis_results, ranking)
    return {"suggestions": suggestions, "sensitivity_analysis": ranking}
